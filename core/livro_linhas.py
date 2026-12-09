"""
As linhas lidas, juntas em parágrafos na extração do livro: a tabela achada pelas réguas, a
`Linha` com as métricas por coluna, a palavra partida no hífen (F115), o título confirmado
pela altura, o vocabulário das páginas e o cabeçalho e o rodapé retirados da prosa (F109).

Saiu do `core/livro.py` na PD-35, quando ele, com 4.580 linhas, foi repartido por assunto. O
`livro.py` reexporta cada nome daqui, e quem os importava de lá continua importando. O que os
testes trocam por `monkeypatch` no `livro` (e quem chama isso) ficou lá, porque a troca vale só
para quem busca o nome no `livro`.
"""

from __future__ import annotations

import collections
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import numpy as np

from core import lexico, negrito, notacao
from core.box_model import BoxEntry
from core.leitura_comum import _assinatura, _candidato_a_cabecalho
from core.pagina import MARGEM_DE_PAGINA, PAGINAS_DE_CABECALHO, PaginaExtraida, Paragrafo

#: Quantas alturas de glifo mede um passo de linha, quando não há passo medido.
#:
#: Só serve à coluna de uma linha só, que não tem vão nenhum para medir — e
#: onde, por definição, não há segunda linha para abrir parágrafo. É a mediana
#: das medianas dos seis livros (1,91 a 2,74), e está aqui para o cálculo nunca
#: dividir por zero, não para decidir coisa alguma.
PASSO_POR_ALTURA = 2.4


#: Quanto da faixa uma régua de tabela precisa atravessar para ser régua (F72).
#:
#: A moldura é o que dá a grade, e a grade é o que separa célula de célula. Não
#: dá para tirá-la dos boxes: o `trama.aplicar` troca o bloco pelo que há dentro
#: dele, e a moldura não sobrevive à troca — vai-se buscá-la na imagem, onde ela
#: continua desenhada.
#:
#: Medido na tabela da página 236 do Nunn, que tem 4 colunas: a 0,6 aparecem 4
#: divisórias verticais e falta uma (a tabela sairia com 3 colunas); a 0,5 e a
#: 0,4 aparecem as 5 certas; a 0,3 entra uma sexta que não existe, na borda de
#: uma coluna de texto. O limiar fica no meio do vão.
REGUA_DA_TABELA = 0.5


#: Quanto do lado a régua precisa atravessar. Ver `REGUA_DA_TABELA`.


def _faixas_de_tinta(perfil: np.ndarray, minimo: float) -> List[Tuple[int, int]]:
    """Os trechos contíguos em que o perfil passa do mínimo."""
    faixas, inicio = [], None
    for i, v in enumerate(perfil):
        if v >= minimo:
            if inicio is None:
                inicio = i
        elif inicio is not None:
            faixas.append((inicio, i - 1))
            inicio = None
    if inicio is not None:
        faixas.append((inicio, len(perfil) - 1))
    return faixas


#: Quanto a moldura pode invadir o retângulo do texto, em frações dele.
#:
#: **Não é margem de segurança inventada: um pedaço da moldura vira glifo.** O
#: `trama.glifos` lê o que há dentro do bloco, e um trecho de borda partido pelo
#: scan tem tamanho de caractere. Medido na página 236 do Nunn, o texto começa
#: em x=156 e a régua esquerda em x=159 — a moldura fica *dentro* do retângulo
#: do texto, e a régua que a fecha seria descartada por não vir antes dele.
TOLERANCIA_DA_MOLDURA = 0.02


def _cercam(reguas: Sequence[Tuple[int, int]], inicio: int, fim: int
            ) -> List[Tuple[int, int]]:
    """
    As réguas que fecham o texto entre `inicio` e `fim`, e as de dentro.

    **É o que dispensa uma folga arbitrária.** Sabe-se onde está o texto, não
    onde está a moldura — ela não sobrevive à troca do bloco pelo conteúdo
    (F71). Procurar "a régua a tantos pixels" erra assim que a célula tem mais
    respiro: medido, o texto começa a 7 px da régua na tabela do Nunn e a 130 px
    na montagem do `test_f72`. Procurar a **última antes** e a **primeira
    depois** não depende de distância nenhuma.
    """
    tol = max(2, int((fim - inicio) * TOLERANCIA_DA_MOLDURA))
    antes = [r for r in reguas if r[1] <= inicio + tol]
    depois = [r for r in reguas if r[0] >= fim - tol]
    if not antes or not depois:
        return []
    topo, base = antes[-1], depois[0]
    return [r for r in reguas if topo[0] <= r[0] and r[1] <= base[1]]


def _grade(img: np.ndarray, regiao: Tuple[int, int, int, int]
           ) -> Tuple[List[Tuple[int, int]], List[Tuple[int, int]]]:
    """
    As réguas da moldura: `(horizontais, verticais)`, em coordenadas da página.

    Cada eixo é projetado na **extensão inteira da página**, e não numa janela
    em volta do texto: a régua se acha por onde ela está, e o `_cercam` escolhe
    as que pertencem a esta moldura. O que passa por régua tem de atravessar
    metade da faixa, e linha de texto não atravessa.

    **As verticais são medidas só no miolo**, entre a primeira e a última
    horizontal. Medi-las na altura toda mistura a divisória da tabela com o vão
    entre as colunas do texto que vem antes e depois dela, e foi assim que a
    divisória mais fraca da página 236 se perdeu.
    """
    x1, y1, x2, y2 = regiao
    if x2 <= x1 or y2 <= y1:
        return [], []

    escuro = img < 128
    largura = escuro[:, x1:x2 + 1]
    horizontais = _cercam(
        _faixas_de_tinta(largura.sum(axis=1) / largura.shape[1],
                         REGUA_DA_TABELA), y1, y2)
    if len(horizontais) < 2:
        return [], []

    miolo = escuro[horizontais[0][1]:horizontais[-1][0] + 1, :]
    if miolo.size == 0:
        return [], []
    verticais = _cercam(
        _faixas_de_tinta(miolo.sum(axis=0) / miolo.shape[0],
                         REGUA_DA_TABELA), x1, x2)
    return horizontais, verticais


def _celulas(cortes: Sequence[Tuple[int, int]]) -> List[Tuple[int, int]]:
    """Os vãos **entre** réguas consecutivas — é onde mora o conteúdo."""
    return [(cortes[i][1] + 1, cortes[i + 1][0] - 1)
            for i in range(len(cortes) - 1)
            if cortes[i + 1][0] - cortes[i][1] > 2]


def _em_cima_da_regua(b: BoxEntry, horizontais: Sequence[Tuple[int, int]],
                      verticais: Sequence[Tuple[int, int]], tipica: float) -> bool:
    """O box que é um pedaço da régua da moldura, e não conteúdo da célula.

    A divisória vertical da tabela do Nunn (p. 237) sobrevive ao `trama.aplicar`
    em pedaços de 4–8 × 107–178 px, um por fila — 19 na página —, todos com
    o centro a 3 px da régua que `_grade` achou. Dentro da célula, um deles
    esticava a linha `W:Win(1 ♖e1!)` até a fila de baixo (y 427–583), e a
    linha casava o registro errado do motor e perdia a faixa; fora dela, os
    das bordas saíam depois da tabela como parágrafos `H l`, `u l u`, `ll`.
    O pedaço é mais alto que duas alturas de glifo e mais estreito que meia,
    e tem o centro a menos de meia altura da régua; o `l` e o `|` de verdade
    têm uma altura só. O mesmo, deitado, para a régua horizontal.
    """
    largura, altura = b.x2 - b.x1, b.y2 - b.y1
    cx, cy = (b.x1 + b.x2) / 2, (b.y1 + b.y2) / 2
    folga = tipica / 2
    if altura >= 2 * tipica and largura <= folga:
        return any(abs(cx - (r0 + r1) / 2) <= folga for r0, r1 in verticais)
    if largura >= 2 * tipica and altura <= folga:
        return any(abs(cy - (r0 + r1) / 2) <= folga for r0, r1 in horizontais)
    return False


@dataclass
class Linha:
    """Uma linha de texto lida, com o lugar dela na página."""

    topo: int
    esquerda: int
    altura: int
    texto: str
    #: Em qual das faixas de `detectar_colunas` esta linha está. Zero na página
    #: de coluna única, que é o caso em que tudo isto some.
    coluna: int = 0
    #: A espessura do traço de cada caractere do `texto` (F105), como sai do
    #: `_texto_da_linha`. `None` é a linha que veio de outro lugar que não a
    #: página — as dos testes, e as que se montam à mão.
    pesos: Optional[List[Optional[float]]] = None
    #: A lacuna antes de cada caractere do `texto`, em larguras medianas da
    #: linha (F115). É o que `lexico.partir_colada` precisa para achar onde
    #: faltou um espaço, e vem do mesmo lugar e pelo mesmo motivo que `pesos`:
    #: é aqui que o box e o caractere que ele virou existem lado a lado.
    lacunas: Optional[List[Optional[float]]] = None
    #: O domínio que `_dominio_da_linha` viu na âncora, e quem escreveu o
    #: `texto`: `glyph` (a cadeia própria), `fusao` (lance da âncora, prosa do
    #: motor) ou `line` (a linha do motor com as figurinas repostas). É o que o
    #: A/B separa para medir prosa e notação cada uma por si.
    dominio: str = "prose"
    fonte: str = "glyph"
    #: O índice do registro desta linha em `PaginaExtraida.roteamento`, para
    #: o parágrafo que ela vai formar guardar de onde veio (`Paragrafo.
    #: registros`). `None` na linha que não passou pelo roteador.
    registro: Optional[int] = None


def _metricas_por_coluna(linhas: Sequence[Linha]) -> dict:
    """
    {coluna: (margem esquerda, altura de glifo, passo de linha)}, da página.

    **A margem é por coluna, e sem isso a de duas colunas sai despedaçada**
    (F61). A mediana das esquerdas de uma página de duas colunas não é margem
    nenhuma: metade das linhas começa em 122 e metade em 893, e a mediana cai
    num dos dois. Com ela, ou a coluna da direita inteira parece recuada — cada
    linha vira um parágrafo — ou a da esquerda perde todos os recuos que tem.

    **O passo é por coluna pelo mesmo motivo, e é ele que decide** (F103). O vão
    entre uma linha e a seguinte só quer dizer alguma coisa comparado com o vão
    normal daquela coluna; comparado com a altura dos glifos, não quer dizer
    nada — ver `SALTO_DE_PARAGRAFO`.

    **E é da página, não do trecho.** Estas medidas são medianas, e a mediana
    de cinco linhas entre dois diagramas não diz onde fica a margem da coluna.

    O passo sai dos vãos entre linhas **ordenadas pelo topo**, e não pela ordem
    da lista: a mediana é robusta ao vão grande que um diagrama no meio da
    coluna abre, mas não a um vão negativo, que é o que a ordem de leitura
    produz na virada de coluna.
    """
    por_coluna = {}
    for linha in linhas:
        por_coluna.setdefault(linha.coluna, []).append(linha)

    metricas, vaos_da_pagina = {}, []
    for coluna, desta in por_coluna.items():
        esquerdas = sorted(linha.esquerda for linha in desta)
        alturas = sorted(linha.altura for linha in desta)
        topos = sorted(linha.topo for linha in desta)
        vaos = sorted(b - a for a, b in zip(topos, topos[1:]) if b > a)
        vaos_da_pagina.extend(vaos)
        metricas[coluna] = (esquerdas[len(esquerdas) // 2],
                            alturas[len(alturas) // 2] or 1,
                            vaos[len(vaos) // 2] if vaos else 0)

    # A coluna de uma linha só não tem vão para medir. Cai para o passo da
    # página, e na falta dele para a altura de glifo — onde, de todo modo, não
    # há segunda linha para abrir parágrafo.
    da_pagina = (vaos_da_pagina[len(vaos_da_pagina) // 2]
                 if vaos_da_pagina else 0)
    return {coluna: (margem, altura,
                     passo or da_pagina or max(1, int(altura * PASSO_POR_ALTURA)))
            for coluna, (margem, altura, passo) in metricas.items()}


def _juntar_no_hifen(textos: List[str], pesos: List[List[Optional[float]]],
                     lacunas: List[List[Optional[float]]],
                     lex: Optional["lexico.Lexico"]) -> List[bool]:
    """
    Remonta a palavra partida no fim da linha — texto e espessuras juntos (F115).

    Devolve um booleano por linha: `juntas[i]` verdadeiro quer dizer que a linha
    `i` continua na `i + 1` **sem espaço no meio**.

    **`lexico.juntar_hifenizadas` existe desde a F9.1, com teste e com medição,
    e não tinha um chamador em produção** — a F104 mediu que ela juntaria 490
    palavras no Nunn, e as 490 continuavam saindo partidas no arquivo. Ela
    *propõe* e não altera nada, e é este o lugar de aplicar: aqui as linhas do
    parágrafo já estão juntas, que é a única altura em que a palavra existe
    inteira. Por linha, como a F108 fazia com a caixa, o `com-` e o `promised`
    nunca se veem.

    A remontagem é a do léxico — o hífen sai, e o resto dos dois pedaços fica.
    A direita entra a partir do **núcleo**: pontuação abrindo a linha seguinte é
    borda, e não faz parte da palavra que se remonta.

    **O vetor de espessuras anda junto, e é por isso que esta função mexe nos
    dois** (F105). Cada caractere que sai do texto sai também do vetor, e o
    espaço que deixa de separar as duas linhas leva o `None` dele — senão a
    marcação de negrito do resto do parágrafo anda uma casa por junção.
    """
    juntas = [False] * len(textos)
    if lex is None or lex.vazio:
        return juntas
    for juncao in lexico.juntar_hifenizadas([t.split(" ") for t in textos],
                                            lex):
        k = juncao.linha
        sem_hifen = textos[k].rstrip(lexico.HIFENS)
        del pesos[k][len(sem_hifen):]
        del lacunas[k][len(sem_hifen):]
        textos[k] = sem_hifen
        _nuc, ini = lexico.nucleo(textos[k + 1].split(" ")[0])
        if ini:
            textos[k + 1] = textos[k + 1][ini:]
            del pesos[k + 1][:ini]
            del lacunas[k + 1][:ini]
        # A lacuna do primeiro caractere da linha de baixo já era `None` — não
        # há caixa anterior nela —, e continua sendo depois da junção: o vão
        # entre as duas metades da palavra atravessa uma quebra de linha e não
        # é distância nenhuma. É o que faz `_partir_coladas` recusar a palavra
        # remontada, que é o certo: ela acabou de ser afirmada pelo dicionário.
        juntas[k] = True
    return juntas


#: Quantas vezes a altura de glifo de uma linha tem de passar a da coluna para
#: ela ser título de capítulo (F111).
#:
#: A altura de uma `Linha` é a mediana das caixas dela; numa linha de prosa a
#: mediana é a minúscula, e num título em corpo maior é a maiúscula de um corpo
#: maior — o dobro, tipicamente. O 1,7 fica abaixo disso e acima do que uma
#: linha de notação alcança: ela é de dígito e figurina, que são altos, e mede
#: 1,3 a 1,5 alturas de minúscula. A régua de lance é a outra metade da
#: defesa.
TITULO_POR_ALTURA = 1.7


#: Fração da página, de cima para baixo, em que um título de capítulo começa.
#:
#: Medido no Yusupov: a régua da altura sozinha achava 60 "títulos", e metade
#: era o número de página em corpo grande ou a caixa de pontuação dos
#: exercícios ("If you scored less than 11 points…"), que é prosa em corpo
#: maior no pé da página. O capítulo abre no alto.
TOPO_DE_TITULO = 0.4


#: Letras entre os caracteres que não são espaço, no mínimo. O `gH♗` e o
#: `S .` que a altura pega são pedaço de diagrama e de ornamento, não título.
LETRAS_DE_TITULO = 0.7


def _e_titulo(linhas: Sequence[Linha], altura_de_referencia: Optional[float]
              ) -> bool:
    """
    Uma linha só, alta contra a coluna, curta, de letras e sem lance (F111).

    A posição na página é a outra régua, e ela fica em `extrair_pagina`
    (`_confirmar_titulos`): aqui não se sabe a altura da página.
    """
    if len(linhas) != 1 or not altura_de_referencia:
        return False
    linha = linhas[0]
    if linha.altura < TITULO_POR_ALTURA * altura_de_referencia:
        return False
    cheio = linha.texto.replace(" ", "")
    letras = sum(c.isalpha() for c in cheio)
    if letras < 3 or letras < LETRAS_DE_TITULO * len(cheio):
        return False
    return _candidato_a_cabecalho(linha.texto)


def _confirmar_titulos(pagina: PaginaExtraida) -> None:
    """O título de capítulo abre no alto da página; o que a altura achou
    abaixo de `TOPO_DE_TITULO` volta a ser parágrafo."""
    if not pagina.altura:
        return
    for b in pagina.blocos:
        if (isinstance(b, Paragrafo) and b.titulo and b.nivel == 1
                and b.topo is not None
                and b.topo > pagina.altura * TOPO_DE_TITULO):
            b.titulo, b.nivel = False, 2


#: Quantas vezes uma palavra precisa aparecer **sozinha** no material para
#: poder ser metade de um corte (F115).
#:
#: **Não é gosto: sem ele o reparo parte lixo em lixo.** `lexico.partir_colada`
#: exige que as duas metades estejam no dicionário, e o dicionário deste projeto
#: tem 310.465 palavras — nele existem `ng`, `fm`, `nt`, `er` e `feri`. Medido em
#: 200 páginas do Nunn e do Yusupov, o reparo solto dá 148 cortes e erra ~29:
#: `fering` vira `feri ng`, `fmnt` vira `fm nt`, `Bemer` vira `Bem er`. É o
#: mesmo perigo que `medir_lexico._parte_em_palavras` documenta — *"contra a
#: lista grande esta função mentia: `Benko` decompõe em `ben`+`ko`"* — e o
#: remédio é o dele: **o vocabulário do próprio material**.
#:
#: Exigir que as duas metades tenham sido vistas soltas duas vezes deixa 117 dos
#: 148 cortes e mata dois terços do erro. Uma vez só não separa: a metade
#: espúria costuma aparecer uma vez, dentro da própria palavra colada de outra
#: página.
VISTAS_PARA_CORTAR = 2


def vocabulario(paginas: Sequence["PaginaExtraida"],
                lex: "lexico.Lexico") -> dict:
    """
    {palavra: quantas vezes ela apareceu **sozinha**}, das páginas dadas.

    Só palavra que o dicionário conhece e que não é lance: é a lista de quem
    pode ser metade de um corte, e ela sai do próprio livro porque é a única
    fonte de frequência que este repositório tem (a mesma escolha que o
    `medir_confusao_no_livro` faz para o prior dele).
    """
    conta: dict = {}
    for pagina in paginas:
        for bloco in pagina.blocos:
            if not isinstance(bloco, Paragrafo):
                continue
            for pedaco in bloco.texto.split():
                if notacao.parece_lance(pedaco):
                    continue
                nuc, _i = lexico.nucleo(pedaco)
                if nuc and lex.conhece(nuc):
                    chave = nuc.lower()
                    conta[chave] = conta.get(chave, 0) + 1
    return conta


def _empurrado(indice: int, cortes: Sequence[int]) -> int:
    """O índice depois de um espaço entrar em cada um de `cortes`."""
    return indice + sum(1 for corte in cortes if corte <= indice)


def _linha_da_margem(p: Paragrafo, margem: str) -> Tuple[int, int]:
    """
    `(início, fim)` no `texto` da linha impressa que encosta na margem —
    a primeira para `"alto"`, a última para `"baixo"`.

    O corte leva o espaço que a junta ao resto, para o parágrafo que sobra
    não começar nem acabar em espaço; e leva o **fim** do texto quando o
    parágrafo tem uma linha só.
    """
    if len(p.inicios) <= 1:
        return 0, len(p.texto)
    if margem == "alto":
        return 0, p.inicios[1]
    inicio = p.inicios[-1]
    if p.texto[inicio - 1:inicio] == " ":
        inicio -= 1
    return inicio, len(p.texto)


def _nas_margens(pagina: PaginaExtraida) -> List[Tuple[str, Paragrafo]]:
    """`[("alto", p), ("baixo", p)]` — o parágrafo de cada margem, se há."""
    paragrafos = [b for b in pagina.blocos
                  if isinstance(b, Paragrafo) and b.topo is not None
                  and b.inicios and not b.titulo]
    if not paragrafos or not pagina.altura:
        return []
    saida = []
    limite_alto = pagina.altura * MARGEM_DE_PAGINA
    altos = [p for p in paragrafos if p.topo <= limite_alto]
    # Em duas colunas, cada coluna pode trazer o próprio running head no alto.
    # Escolher só o parágrafo mais alto deixava o segundo cabeçalho colado à
    # primeira linha da prosa daquela coluna.
    saida.extend(("alto", p) for p in altos)
    limite_baixo = pagina.altura * (1 - MARGEM_DE_PAGINA)
    baixos = [p for p in paragrafos
              if (p.pe if p.pe is not None else p.topo) >= limite_baixo]
    saida.extend(("baixo", p) for p in baixos
                 if not (id(p) in {id(alto) for alto in altos}
                         and len(p.inicios) == 1))
    return saida


def _cortar(p: Paragrafo, inicio: int, fim: int) -> None:
    """
    Tira `texto[inicio:fim]` do parágrafo, com os vetores no mesmo passo.

    Os vetores da F105 e da F115 andam caractere a caractere com o texto, e
    um corte fora de passo desligaria o negrito em silêncio — `negrito.marcar`
    pula o parágrafo cujo vetor não bate. `inicios` anda junto, e as fatias
    de negrito que o corte alcança saem: quem remarca com o livro inteiro as
    refaz.
    """
    p.texto = p.texto[:inicio] + p.texto[fim:]
    # `array`, e não `ndarray`: é o tipo do campo, e `pdf_nativo.juntar_entre_paginas`
    # soma os vetores de dois parágrafos (RG-14).
    if p.pesos is not None:
        p.pesos = negrito.vetor([*p.pesos[:inicio], *p.pesos[fim:]])
    if p.lacunas is not None:
        p.lacunas = negrito.vetor([*p.lacunas[:inicio], *p.lacunas[fim:]])
    tamanho = fim - inicio
    # `registros` anda em paralelo a `inicios`: a linha que sai leva o
    # registro dela junto, senão o parágrafo apontaria para a linha errada.
    if len(p.registros) == len(p.inicios):
        p.registros = [r for i, r in zip(p.inicios, p.registros)
                       if not inicio <= i < fim]
    p.inicios = [i if i < inicio else i - tamanho
                 for i in p.inicios if not inicio <= i < fim]
    p.negrito = [(a if a < inicio else a - tamanho,
                  b if b <= inicio else b - tamanho)
                 for a, b in p.negrito if b <= inicio or a >= fim]
    p.italico = [(a if a < inicio else a - tamanho,
                  b if b <= inicio else b - tamanho)
                 for a, b in p.italico if b <= inicio or a >= fim]


def retirar_cabecalhos(paginas: Sequence[PaginaExtraida]
                       ) -> "collections.Counter":
    """
    Tira o cabeçalho e o rodapé de página da prosa (F109 §5).

    **O sinal é o do livro inteiro, e por isso é uma passada à parte**, no molde
    de `partir_coladas`: o mesmo texto, na mesma margem, em página atrás de
    página. Numa página só o cabeçalho é uma linha curta como outra qualquer.

    A F104 mediu que ele é o maior contribuinte de erro de três dos seis
    livros — não porque seja mal lido, mas porque um erro nele se multiplica
    por centenas de páginas: `Attacking Manual - Volume 1` no alto de toda
    página par. E ele não é prosa: no arquivo exportado não há página, e um
    `Chapter 3` solto a cada trinta linhas é só ruído no meio do texto.

    **Olha a linha impressa, e não o parágrafo.** No Aagaard o cabeçalho
    está colado ao primeiro parágrafo em quase toda página — a régua do
    salto (F103) não o separa —, e uma passada por parágrafo tirava 12 em
    263 páginas. `Paragrafo.inicios` é o que permite achar a primeira linha
    dentro do parágrafo, e `_cortar` a tira com os vetores no mesmo passo.

    Quatro réguas, e a repetição sozinha não basta: a linha tem de estar na
    margem (`MARGEM_DE_PAGINA`), ser curta, ter letra ou número e não ter
    lance — a abertura `1.e4 c5 2.♘f3` que abre três páginas seguidas não é
    cabeçalho. Devolve `{texto: páginas}` do que saiu, e cada página guarda
    o dela em `cabecalhos`.
    """
    vistos: "collections.Counter" = collections.Counter()
    por_pagina = []
    for pagina in paginas:
        candidatos = []
        # A página lida da camada do PDF tem régua própria, com a prova do vão
        # que esta não tem (`pdf_nativo.retirar_mobilia`, F110): aqui, a
        # assinatura vazia de `2019.` e de `1-17` se somava à dos números de
        # página, e três delas bastavam para apagar conteúdo.
        if getattr(pagina, "leitura", "imagem") == "camada":
            por_pagina.append(candidatos)
            continue
        for margem, p in _nas_margens(pagina):
            inicio, fim = _linha_da_margem(p, margem)
            linha = p.texto[inicio:fim].strip()
            if _candidato_a_cabecalho(linha):
                chave = (margem, _assinatura(linha))
                vistos[chave] += 1
                candidatos.append((chave, p, margem, linha))
        por_pagina.append(candidatos)

    retirados: "collections.Counter" = collections.Counter()
    for pagina, candidatos in zip(paginas, por_pagina):
        for chave, p, margem, linha in candidatos:
            if vistos[chave] < PAGINAS_DE_CABECALHO:
                continue
            # A posição é refeita na hora do corte: o "alto" e o "baixo" do
            # mesmo parágrafo mudam o texto um do outro.
            inicio, fim = _linha_da_margem(p, margem)
            if p.texto[inicio:fim].strip() != linha:
                continue
            if len(p.inicios) <= 1:
                pagina.blocos = [b for b in pagina.blocos if b is not p]
            else:
                _cortar(p, inicio, fim)
            pagina.cabecalhos.append(linha)
            retirados[linha] += 1
    return retirados
