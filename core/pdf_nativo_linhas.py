"""
As linhas e os parágrafos da camada do PDF: os glifos montados em linhas, as colunas e as
faixas, as métricas da coluna, o recuo e o salto que abrem parágrafo, o título pela forma, a
seção e o capítulo, e os trechos em negrito.

Saiu do `core/pdf_nativo.py` na PD-35, quando ele, com 3.223 linhas, foi repartido por
assunto. O `pdf_nativo.py` reexporta cada nome daqui, e quem os importava de lá (o
AbbyChessCraft entre eles) continua importando. O que os testes e as medidas trocam no
`pdf_nativo` (e quem chama isso) ficou lá, porque a troca vale só para quem busca o nome nele.
"""

from __future__ import annotations

import collections
import statistics
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from core import lexico
from core.box_model import BoxEntry
from core.pagina import MARGEM_DE_PAGINA, SALTO_DE_PARAGRAFO, Paragrafo, _coluna_de
from core.pdf_nativo_fontes import (_FIGURINA_DA_LETRA, EQUIVALENTES, FIGURINAS_SKAKNEW, _de_xadrez, mapa_de_diagrama,
                                    mapa_de_figurina)
from core.pdf_nativo_tabuleiros import _Glifo

# ----------------------------------------------------------------------
# As linhas de texto
# ----------------------------------------------------------------------

@dataclass(eq=False)
class _Linha:
    glifos: List[_Glifo]
    texto: str = ""
    #: `negrito[i]` diz se o caractere `texto[i]` está impresso em negrito.
    negrito: List[bool] = field(default_factory=list)
    coluna: int = 0
    x0: float = 0.0
    y0: float = 0.0
    x1: float = 0.0
    y1: float = 0.0
    base: float = 0.0
    tamanho: float = 0.0
    #: `italico[i]` diz se `texto[i]` está impresso em itálico (PD-06).
    italico: List[bool] = field(default_factory=list)

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def todo_negrito(self) -> bool:
        cheios = [n for c, n in zip(self.texto, self.negrito) if not c.isspace()]
        return bool(cheios) and all(cheios)


#: O vão entre dois glifos que vale espaço, em corpos da letra, quando o PDF
#: não pôs o espaço como caractere. O Dvoretsky põe; há compositor que não.
VAO_DE_ESPACO = 0.25


#: O vão, em corpos, a partir do qual dois pedaços na mesma altura não são a
#: mesma linha — é a calha entre duas colunas.
VAO_DE_COLUNA = 2.0


#: O vão mínimo, em corpos, para partir a linha **onde as colunas mudam**. A calha
#: das newsletters da Quality Chess é 1,3 corpo; o espaço da linha justificada que
#: atravessa a página raramente passa de 0,6, e cair no meio da calha não a parte.
VAO_DA_CALHA = 0.9


def _caractere(g: _Glifo, seguinte: Optional[_Glifo] = None) -> str:
    """O que o glifo quer dizer no texto corrido.

    `seguinte` é o glifo logo depois, na linha: na fonte em que a letra de coluna é
    também um símbolo (a `SkakNew-Figurine`, onde o `f` é `⩲`), a letra seguida de
    dígito é casa, e fica letra (`f3`, nunca `⩲3`)."""
    mapa = mapa_de_figurina(g.fonte)
    if mapa is not None:
        if (mapa is FIGURINAS_SKAKNEW and g.c in "abcdefgh" and seguinte is not None
                and seguinte.c in "12345678"):
            return g.c
        return mapa.get(g.c, g.c)
    diagrama = mapa_de_diagrama(g.fonte)
    # A fonte de diagrama que também escreve texto (o ChessBase põe `White to
    # play` e o nome dos jogadores nela) fica com a letra: `play` saía `♙♗ay`.
    if diagrama is not None and g.c in diagrama.casas and not diagrama.solto_e_texto:
        letra = diagrama.casas[g.c][0]
        return _FIGURINA_DA_LETRA.get((letra or "").upper(), g.c)
    return EQUIVALENTES.get(g.c, g.c)


def _montar(glifos: List[_Glifo]) -> _Linha:
    """
    Texto, negrito e medidas de uma linha, com o espaço que o vão pede.

    **A figurina não diz se o lance é negrito.** O Dvoretsky compõe `1...♔c7!`
    em Times negrito com o rei na `SemFigNormal` — a fonte de figurina tem os
    dois pesos, e o compositor nem sempre escolhe o certo —, e o lance saía
    `<strong>1...</strong>♔<strong>c7!</strong>`. O glifo de fonte de xadrez
    fica com o negrito dos vizinhos quando os dois concordam. O itálico (PD-06)
    anda junto, pelas mesmas regras: a figurina não o diz, o espaço o tem
    quando os dois lados o têm.
    """
    glifos = sorted(glifos, key=lambda o: o.x0)
    texto: List[str] = []
    negrito: List[bool] = []
    italico: List[bool] = []
    neutros: List[int] = []
    anterior: Optional[_Glifo] = None
    for indice, g in enumerate(glifos):
        if (anterior is not None and not g.c.isspace() and not anterior.c.isspace()
                and g.x0 - anterior.x1 > VAO_DE_ESPACO * max(g.tamanho, anterior.tamanho)
                and texto and texto[-1] != " "):
            texto.append(" ")
            negrito.append(anterior.negrito and g.negrito)
            italico.append(anterior.italico and g.italico)
        seguinte = glifos[indice + 1] if indice + 1 < len(glifos) else None
        pedaco = " " if g.c.isspace() else _caractere(g, seguinte)
        xadrez = not g.c.isspace() and _de_xadrez(g.fonte)
        for c in pedaco:
            if c == " " and (not texto or texto[-1] == " "):
                continue
            if xadrez:
                neutros.append(len(texto))
            texto.append(c)
            negrito.append(g.negrito)
            italico.append(g.italico)
        anterior = g
    while texto and texto[-1] == " ":
        texto.pop()
        negrito.pop()
        italico.pop()
    de_xadrez = set(neutros)
    for marcas in (negrito, italico):
        for i in neutros:
            if i >= len(texto):
                continue
            antes = next((marcas[k] for k in range(i - 1, -1, -1)
                          if k not in de_xadrez and not texto[k].isspace()), None)
            depois = next((marcas[k] for k in range(i + 1, len(texto))
                           if k not in de_xadrez and not texto[k].isspace()), None)
            if antes is not None and antes == depois:
                marcas[i] = antes
    cheios = [g for g in glifos if not g.c.isspace()] or glifos
    return _Linha(glifos, "".join(texto), negrito,
                  x0=min(g.x0 for g in cheios), y0=min(g.y0 for g in cheios),
                  x1=max(g.x1 for g in cheios), y1=max(g.y1 for g in cheios),
                  base=statistics.median(g.base for g in cheios),
                  tamanho=statistics.median(g.tamanho for g in cheios),
                  italico=italico)


def _linhas(glifos: Sequence[_Glifo], colunas: Sequence[Tuple[int, int]] = (),
            escala: float = 1.0) -> List[_Linha]:
    """
    Os glifos de texto em linhas, e cada linha com o seu texto.

    Parte da linha do MuPDF, que já junta o que está na mesma altura, e corrige
    os dois defeitos dela: a linha que atravessa a calha (dois pedaços longe
    demais para serem a mesma frase) e a mesma linha impressa partida em duas.

    **Com as `colunas` da página (em pixels a `escala`), a calha é a das
    colunas, e não só a distância.** A calha das newsletters da Quality Chess é
    de 14 pt num corpo de 11 — 1,3 corpo, abaixo do `VAO_DE_COLUNA` — e as duas
    linhas na mesma altura viravam uma só: `However, at this point he
    completely missed fantastic: the chance…`, com a palavra da outra coluna no
    meio da frase. Dois pedaços de colunas diferentes não se juntam, e um
    pedaço que passa de uma coluna à outra num vão maior que o espaço parte ali.
    """
    def coluna(x: float) -> int:
        return _coluna_de(x * escala, colunas) if colunas else 0

    por_linha: Dict[Tuple[int, int], List[_Glifo]] = collections.defaultdict(list)
    for g in glifos:
        por_linha[g.linha].append(g)

    pedacos: List[_Linha] = []
    for membros in por_linha.values():
        membros.sort(key=lambda o: o.x0)
        atual = [membros[0]]
        for g in membros[1:]:
            corpo = max(g.tamanho, atual[-1].tamanho)
            vao = g.x0 - atual[-1].x1
            if vao > VAO_DE_COLUNA * corpo or (
                    vao > VAO_DA_CALHA * corpo and coluna(g.cx) != coluna(atual[-1].cx)):
                pedacos.append(_montar(atual))
                atual = []
            atual.append(g)
        pedacos.append(_montar(atual))

    pedacos.sort(key=lambda p: (p.base, p.x0))
    juntos: List[_Linha] = []
    for pedaco in pedacos:
        for alvo in reversed(juntos[-6:]):
            corpo = max(pedaco.tamanho, alvo.tamanho)
            if (abs(pedaco.base - alvo.base) <= 0.35 * corpo
                    and 0 <= pedaco.x0 - alvo.x1 <= VAO_DE_COLUNA * corpo
                    and coluna(pedaco.cx) == coluna(alvo.cx)):
                indice = juntos.index(alvo)
                juntos[indice] = _montar(alvo.glifos + pedaco.glifos)
                break
        else:
            juntos.append(pedaco)
    return [linha for linha in juntos if linha.texto.strip()]


def _colunas(linhas: Sequence[_Linha], escala: float) -> List[Tuple[int, int]]:
    """As colunas da página pelas linhas já montadas; ver `_colunas_dos_glifos`."""
    return _colunas_dos_glifos([g for linha in linhas for g in linha.glifos], escala)


def _colunas_dos_glifos(glifos: Sequence[_Glifo], escala: float) -> List[Tuple[int, int]]:
    """
    As colunas da página, em pixels, pela mesma régua que o OCR usa.

    `BoxService.detectar_colunas` projeta as caixas de caractere e procura a
    calha; aqui as caixas vêm da camada em vez da segmentação, e a pergunta é a
    mesma. Uma régua só para os dois caminhos é o que faz a página de duas
    colunas sair em duas colunas pelos dois. Ela agrupa as caixas em linhas
    por conta própria, e por isso responde antes de `_linhas` — que precisa da
    resposta para não juntar as duas colunas.
    """
    from core.services.box_service import BoxService

    caixas = []
    for g in glifos:
        if g.c.isspace():
            continue
        x0, y0 = int(g.x0 * escala), int(g.y0 * escala)
        caixas.append(BoxEntry(g.c, x0, y0, max(x0 + 1, int(g.x1 * escala)),
                               max(y0 + 1, int(g.y1 * escala))))
    if not caixas:
        return []
    return BoxService.detectar_colunas(caixas)


#: Quanto de uma coluna um elemento tem de cobrir para contar como dentro dela,
#: ao decidir se ele atravessa a página. O título centrado "Games" das
#: newsletters cobre 22% de cada coluna; o lance que transborda para a calha
#: não chega à coluna vizinha.
FRACAO_QUE_ATRAVESSA = 0.10


def _faixas(elementos: Sequence[Tuple[int, float, int, object]],
            caixas: Dict[int, Tuple[float, float, float, float]],
            colunas: Sequence[Tuple[int, int]], escala: float,
            altura: float = 0.0) -> Dict[int, int]:
    """
    A faixa horizontal de cada elemento: o que atravessa as colunas parte a página.

    Coluna por coluna só é a ordem de leitura entre dois elementos que
    atravessam a página. O título centrado em cima das duas colunas caía na
    coluna do centro dele e saía no meio do texto — depois de toda a coluna da
    esquerda —, e não antes dela. Aqui o elemento que cobre duas colunas ou
    mais é uma faixa sozinho, e os outros ficam na faixa entre os dois que
    atravessam acima e abaixo deles; a ordem é faixa, coluna, altura.

    **A linha solta no alto também é uma faixa**, antes de tudo: o cabeçalho
    corrente `Games` · `7` não atravessa nada — o título cai numa coluna e o
    número na outra —, e no fluxo da coluna da direita ele ficava entre `But
    this is not` e `easy to work out`, a frase que passa de uma coluna para a
    outra. `retirar_mobilia` o tira depois; aqui ele só sai do meio do caminho.
    """
    if len(colunas) < 2:
        return {id(e[3]): 0 for e in elementos}
    margens = _soltos_nas_margens(elementos, caixas, altura)

    def atravessa(item: object) -> bool:
        x0, _y0, x1, _y1 = caixas.get(id(item), (0.0, 0.0, 0.0, 0.0))
        a, z = x0 * escala, x1 * escala
        cobertas = sum(1 for c0, c1 in colunas
                       if min(z, c1) - max(a, c0) > FRACAO_QUE_ATRAVESSA * max(1, c1 - c0))
        return cobertas >= 2

    largos = sorted((e[1], id(e[3])) for e in elementos
                    if id(e[3]) not in margens and atravessa(e[3]))
    faixa: Dict[int, int] = {}
    for _coluna, y, _tipo, item in elementos:
        if id(item) in margens:
            faixa[id(item)] = -1
            continue
        acima = sum(1 for y_largo, chave in largos if chave != id(item) and y_largo <= y)
        faixa[id(item)] = 2 * acima + (1 if any(chave == id(item) for _y, chave in largos) else 0)
    return faixa


def _soltos_nas_margens(elementos: Sequence[Tuple[int, float, int, object]],
                        caixas: Dict[int, Tuple[float, float, float, float]],
                        altura: float) -> Dict[int, str]:
    """
    `{id do elemento: "alto"}` da primeira linha impressa, quando ela está na
    margem de cima e solta do resto — a mesma régua de `_soltos_na_margem`,
    sobre os elementos da página em vez dos parágrafos.

    **Só linhas de texto, e só no alto.** No pé da página a última linha é,
    muitas vezes, a legenda do diagrama de baixo (`1-40` no Dvoretsky), e
    tirá-la do fluxo a separava do tabuleiro; e a linha de cima que fica logo
    acima de um tabuleiro é o cabeçalho dele, e não o da página.
    """
    if not altura or len(elementos) < 2:
        return {}
    todos = [(caixas.get(id(e[3]), (0.0, e[1], 0.0, e[1])), id(e[3]), e[3]) for e in elementos]
    ref = min(todos, key=lambda t: t[0][1])[0]
    mesma = [t for t in todos if t[0][1] <= ref[3] and t[0][3] >= ref[1]]
    resto = [t for t in todos if all(t[1] != m[1] for m in mesma)]
    if not resto or not all(isinstance(t[2], _Linha) for t in mesma):
        return {}
    topo = min(t[0][1] for t in mesma)
    pe = max(t[0][3] for t in mesma)
    abaixo = min(resto, key=lambda t: t[0][1])
    if isinstance(abaixo[2], tuple) and abaixo[2][0] == "t":
        return {}
    vao = abaixo[0][1] - pe
    if pe <= altura * MARGEM_DE_PAGINA and vao >= 0.8 * max(1.0, pe - topo):
        return {t[1]: "alto" for t in mesma}
    return {}


# ----------------------------------------------------------------------
# Parágrafos e títulos
# ----------------------------------------------------------------------

#: O recuo que abre parágrafo, em corpos da letra. O do Dvoretsky é 10,9 pt
#: num corpo de 14,6 (0,75); a régua fica na metade, longe do alinhamento
#: justificado, que não recua nada.
RECUO_DE_PARAGRAFO = 0.35


#: O salto que abre parágrafo, em passos de linha além do passo — o mesmo
#: número do OCR (`SALTO_DE_PARAGRAFO`), porque é a mesma pergunta.
SALTO_DE_PARAGRAFO = SALTO_DE_PARAGRAFO


#: Quanto o corpo de uma linha precisa passar o do texto para ela ser título
#: de capítulo. O Dvoretsky compõe o texto a 14,6 pt e os títulos a 18,9 (1,29).
TITULO_POR_CORPO = 1.2


#: O título de seção é negrito, curto e sem pontuação de frase no fim.
PALAVRAS_DE_TITULO = 10


_FIM_DE_FRASE = tuple(".,;:!?")


#: Os hífens de fim de linha — o mesmo conjunto que o léxico junta.
_HIFENS = lexico.HIFENS


#: O hífen brando (U+00AD), escrito por código: literal, ele some da tela.
_HIFEN_BRANDO = chr(0xAD)


@dataclass
class _Metricas:
    margem: Dict[int, float]
    #: Onde as linhas da coluna acabam — a mais comprida, que no texto
    #: alinhado só à esquerda (o Dvoretsky) é a borda da coluna.
    direita: Dict[int, float]
    passo: Dict[int, float]
    corpo: float
    #: O recuo de parágrafo da coluna, quando ela tem um: a moda dos recuos
    #: pequenos (10,9 pt no Dvoretsky).
    recuo: Dict[int, float] = field(default_factory=dict)
    #: A borda direita da coluna **justificada** — onde a maioria das linhas
    #: acaba —, e só dela: no texto alinhado à esquerda (o Dvoretsky) a linha
    #: curta não diz nada, e a coluna não entra aqui.
    borda: Dict[int, float] = field(default_factory=dict)


#: A fração das linhas compridas que tem de acabar na mesma borda (com 1 pt de
#: folga) para a coluna ser justificada.
FRACAO_JUSTIFICADA = 0.5


#: Linhas compridas, em caracteres, para medir a justificação: a última linha
#: de um parágrafo, curta, não conta.
CARACTERES_DE_LINHA_CHEIA = 20


#: Quanto antes da borda (em corpos) a linha de uma coluna justificada ainda é
#: cheia. O espaço que a justificação não conseguiu esticar não passa disto.
FOLGA_DA_LINHA_CHEIA = 0.6


def _metricas(linhas: Sequence[_Linha]) -> _Metricas:
    """
    Margem, borda e passo de cada coluna, e o corpo do texto da página.

    A margem é a **moda** das esquerdas, e não a mediana: no Dvoretsky um
    quinto das linhas abre parágrafo com recuo, e numa coluna curta a mediana
    cairia no recuo. O corpo é o que escreve mais caracteres na página.
    """
    por_coluna: Dict[int, List[_Linha]] = collections.defaultdict(list)
    for linha in linhas:
        por_coluna[linha.coluna].append(linha)
    margem: Dict[int, float] = {}
    direita: Dict[int, float] = {}
    passo: Dict[int, float] = {}
    recuo: Dict[int, float] = {}
    for coluna, desta in por_coluna.items():
        esquerdas = collections.Counter(round(linha.x0) for linha in desta)
        maximo = max(esquerdas.values())
        margem[coluna] = float(min(x for x, n in esquerdas.items() if n == maximo))
        direita[coluna] = max(linha.x1 for linha in desta)
        bases = sorted(linha.base for linha in desta)
        corpo = statistics.median(linha.tamanho for linha in desta)
        saltos = [b - a for a, b in zip(bases, bases[1:])
                  if 0.5 * corpo < b - a < 2.5 * corpo]
        passo[coluna] = statistics.median(saltos) if saltos else 1.2 * corpo
        recuos = collections.Counter(
            round((linha.x0 - margem[coluna]) * 2) / 2 for linha in desta
            if RECUO_DE_PARAGRAFO * linha.tamanho < linha.x0 - margem[coluna]
            < 3 * linha.tamanho)
        if recuos:
            recuo[coluna] = recuos.most_common(1)[0][0]
    borda: Dict[int, float] = {}
    for coluna, desta in por_coluna.items():
        finais = collections.Counter(round(linha.x1) for linha in desta
                                     if len(linha.texto) >= CARACTERES_DE_LINHA_CHEIA)
        if not finais:
            continue
        moda = max(finais, key=lambda x: (finais[x], x))
        cheias = sum(n for x, n in finais.items() if abs(x - moda) <= 1)
        if cheias >= 3 and cheias >= FRACAO_JUSTIFICADA * sum(finais.values()):
            borda[coluna] = float(moda)
    pesos: "collections.Counter[float]" = collections.Counter()
    for linha in linhas:
        pesos[round(linha.tamanho, 1)] += len(linha.texto)
    corpo = pesos.most_common(1)[0][0] if pesos else 10.0
    return _Metricas(margem, direita, passo, corpo, recuo, borda)


def _peso(linha: _Linha) -> str:
    """`negrito`, `normal` ou `misto`: o peso dos caracteres impressos da linha."""
    cheios = [n for c, n in zip(linha.texto, linha.negrito) if not c.isspace()]
    if not cheios:
        return ""
    if all(cheios):
        return "negrito"
    return "misto" if any(cheios) else "normal"


def _continua_na_coluna(linha: _Linha, anterior: _Linha, m: _Metricas) -> bool:
    """
    A linha que abre uma coluna continua a frase que fechou a anterior?

    Só na coluna justificada, onde a linha cheia diz que a frase não acabou: a
    de cima tem de ir até a borda e não terminar em pontuação de fim, e a de
    baixo tem de começar na margem, sem recuo, com minúscula, e no mesmo corpo,
    e **mais alta** que a de cima (é o começo da coluna seguinte). O número de
    página no canto também vai até a borda: sem a altura e o comprimento, o `9`
    do cabeçalho grudava em `has read the GM Repertoire books`.
    """
    if (linha.base >= anterior.base
            or len(anterior.texto.strip()) < CARACTERES_DE_LINHA_CHEIA):
        return False
    borda = m.borda.get(anterior.coluna)
    if borda is None or anterior.x1 < borda - FOLGA_DA_LINHA_CHEIA * anterior.tamanho:
        return False
    if anterior.texto.rstrip()[-1:] in tuple(".!?:;") or not linha.texto[:1].islower():
        return False
    if abs(linha.tamanho - anterior.tamanho) > 0.15 * m.corpo:
        return False
    margem = m.margem.get(linha.coluna, linha.x0)
    return linha.x0 - margem <= RECUO_DE_PARAGRAFO * linha.tamanho


def _abre_paragrafo(linha: _Linha, anterior: Optional[_Linha], m: _Metricas) -> bool:
    """
    Recuo, salto, troca de coluna ou de corpo — as regras do OCR, medidas aqui
    em pontos e sobre a linha que o arquivo diz, e não sobre a que a
    segmentação achou.

    E três regras do livro de partidas comentadas (as newsletters e os livros
    da Quality Chess), medidas no Odds & Ends:

    - **A troca de peso abre parágrafo.** A linha principal é um parágrafo em
      negrito e o comentário um parágrafo em redondo, sem salto nem recuo
      entre os dois: `18.♕d4! would have won a piece.` e, na linha de baixo,
      `15...♕xh3 16.♘f2` em negrito. Só a linha inteira de um peso depois da
      linha inteira do outro conta — a prosa com um lance em negrito no meio
      (`misto`) não parte nada.
    - **Na coluna justificada, a linha curta fecha o parágrafo.** A variante
      de uma linha só, recuada (`21...♔b8 22.e6 bxc6 23.e7±`), é seguida da
      continuação do parágrafo de antes, na margem — sem recuo que a abra.
    - **O bloco recuado continua.** A variante longa vem recuada inteira,
      linha por linha; cada linha tinha recuo e virava um parágrafo de uma
      linha. Depois de uma linha cheia, a linha com o mesmo recuo é a
      continuação dela.
    - **A frase que passa para a outra coluna continua.** `But this is not`
      fecha a coluna da esquerda e `easy to work out.` abre a da direita, na
      margem, em minúscula: é o mesmo parágrafo (`_continua_na_coluna`).
    """
    if anterior is not None and linha.coluna != anterior.coluna:
        return not _continua_na_coluna(linha, anterior, m)
    if anterior is None:
        return True
    if linha.base <= anterior.base:
        return True
    if abs(linha.tamanho - anterior.tamanho) > 0.15 * m.corpo:
        return True
    passo = m.passo.get(linha.coluna, 1.2 * m.corpo)
    if linha.base - anterior.base > passo * (1 + SALTO_DE_PARAGRAFO):
        return True
    if {_peso(linha), _peso(anterior)} == {"negrito", "normal"}:
        return True
    margem = m.margem.get(linha.coluna, linha.x0)
    recuada = linha.x0 - margem > RECUO_DE_PARAGRAFO * linha.tamanho
    borda = m.borda.get(linha.coluna)
    if borda is not None:
        if anterior.x1 < borda - FOLGA_DA_LINHA_CHEIA * anterior.tamanho:
            return True
        if (recuada and anterior.x0 - margem > RECUO_DE_PARAGRAFO * anterior.tamanho
                and abs(linha.x0 - anterior.x0) <= 0.2 * linha.tamanho):
            return False
    return recuada


def _forma_de_titulo(linha: _Linha, *, ultima: bool = True) -> bool:
    """
    Uma linha toda em negrito, curta, de letras e sem lance — e, se é a última
    do título, sem fim de frase.

    É o `The Rule of the Square`, o `Exercises` e o `Tragicomedies` do
    Dvoretsky. O `1...♔c7!` em negrito que abre a análise tem lance, e o `1-7`
    da legenda não tem letra — nenhum dos dois é título. Ter a forma não
    basta: ver `_secao`.
    """
    from core.notacao import e_token_de_notacao

    texto = linha.texto.strip()
    fim = texto.rstrip("”’\"')]» ")
    if not texto or not linha.todo_negrito or (ultima and fim.endswith(_FIM_DE_FRASE)):
        return False
    palavras = texto.split()
    if len(palavras) > PALAVRAS_DE_TITULO or sum(c.isalpha() for c in texto) < 2:
        return False
    return not any(e_token_de_notacao(p) for p in palavras)


def _centrada_na_coluna(linha: _Linha, m: _Metricas) -> bool:
    """
    Recuada dos dois lados, e pelo mesmo tanto — a linha de título.

    A folga é de um corpo, ou 8% da coluna. **E a linha que começa exatamente
    no recuo de parágrafo não é centrada**, por mais que acabe perto da borda:
    é a primeira linha de um parágrafo — no Dvoretsky, a de todo quadro em
    negrito itálico, que por isso saía título.
    """
    esquerda = m.margem.get(linha.coluna, linha.x0)
    direita = m.direita.get(linha.coluna, linha.x1)
    antes, depois = linha.x0 - esquerda, direita - linha.x1
    recuo = RECUO_DE_PARAGRAFO * linha.tamanho
    tipico = m.recuo.get(linha.coluna)
    if tipico is not None and abs(antes - tipico) <= 1.0:
        return False
    return (antes > recuo and depois > recuo
            and abs(antes - depois) <= max(0.08 * (direita - esquerda), linha.tamanho))


#: Linhas de um título de seção, no máximo.
LINHAS_DE_TITULO = 3


def _continua_titulo(grupo: Sequence[_Linha], linha: _Linha, m: _Metricas) -> bool:
    """
    A linha é a continuação de um título de seção em várias linhas?

    `The Rook Is in Front of the Pawn and` / `the Pawn Is on the Seventh Rank`
    é um título só: a segunda linha é centrada — e por isso "recuada", o que
    abriria parágrafo —, está no mesmo negrito, no mesmo corpo e no passo
    normal da coluna, sem o respiro que separa um título do que vem depois.
    """
    if len(grupo) >= LINHAS_DE_TITULO or not all(
            _forma_de_titulo(anterior, ultima=False) for anterior in grupo):
        return False
    ultima = grupo[-1]
    passo = m.passo.get(linha.coluna, 1.2 * m.corpo)
    return (linha.coluna == ultima.coluna
            and _forma_de_titulo(linha, ultima=False)
            and _centrada_na_coluna(linha, m)
            and abs(linha.tamanho - ultima.tamanho) < 0.5
            and 0 < linha.base - ultima.base <= 1.1 * passo)


def _secao(grupo: Sequence[_Linha], antes: Optional[_Linha], depois: Optional[_Linha],
           m: _Metricas) -> bool:
    """
    O título de seção: a forma de `_forma_de_titulo` **e** isolado na coluna.

    **A forma sozinha disparava em cascata.** O Dvoretsky compõe parágrafos
    inteiros em negrito itálico — a definição de "casas-chave" da p. 18, a
    frase que continua da página anterior —, e cada linha deles tem a forma de
    título: toda em negrito, curta, sem ponto no fim. Com a forma sozinha, o
    parágrafo saía como uma escada de `<h2>`, uma linha por degrau. O título de
    verdade está isolado — centrado na coluna, ou com um salto antes ou depois
    — e não é o começo de uma frase: a linha que o segue e começa em minúscula,
    sem abrir parágrafo, continua a frase que ele começou.
    """
    if len(grupo) > LINHAS_DE_TITULO or not all(
            _forma_de_titulo(linha, ultima=i == len(grupo) - 1)
            for i, linha in enumerate(grupo)):
        return False
    primeira, ultima = grupo[0], grupo[-1]
    if (depois is not None and depois.texto[:1].islower()
            and not _abre_paragrafo(depois, ultima, m)):
        return False
    centradas = [_centrada_na_coluna(linha, m) for linha in grupo]
    if len(grupo) > 1:
        # Título de várias linhas só existe com as de baixo centradas, que é
        # como `_continua_titulo` o monta — a primeira pode encher a coluna
        # (`The Rook Is in Front of the Pawn and`). Linhas em negrito que seguem
        # a primeira desde a margem são um parágrafo em negrito, e o Dvoretsky
        # tem dezenas: a primeira linha deles, com o recuo de parágrafo e o fim
        # perto da borda, passa por centrada.
        return all(centradas[1:])
    if centradas[0]:
        return True
    passo = m.passo.get(primeira.coluna, 1.2 * m.corpo) * (1 + SALTO_DE_PARAGRAFO)
    return ((antes is not None and antes.coluna == primeira.coluna
             and primeira.base - antes.base > passo)
            or (depois is not None and depois.coluna == ultima.coluna
                and depois.base - ultima.base > passo))


def _juntar(linhas: Sequence[_Linha], lex
            ) -> Tuple[str, List[bool], List[int], List[bool]]:
    """
    As linhas de um parágrafo num texto só, com o negrito, o começo de cada
    linha e o itálico (PD-06, por último para não mexer no que já se lia).

    **O hífen do fim da linha fica, a não ser que o dicionário diga que era
    quebra.** O Dvoretsky não hifeniza palavra: os 567 hífens de fim de linha
    dele são `f-`+`file`, `German-`+`English`, `diagram 1-`+`17` — hífen de
    verdade, e juntar sem ele daria `ffile`. Quem decide que um `outflank-`+
    `ing` era quebra é o mesmo `lexico.juntar_hifenizadas` do OCR; sem léxico o
    hífen fica, e a palavra continua inteira, sem espaço no meio. O hífen
    brando (U+00AD) é quebra por definição: some do texto, e o que ele fechava
    no fim da linha junta com a seguinte sem espaço.
    """
    juntas: set = set()
    if lex is not None and not lex.vazio:
        palavras = [linha.texto.split(" ") for linha in linhas]
        juntas = {juncao.linha for juncao in lexico.juntar_hifenizadas(palavras, lex)}

    texto = ""
    negrito: List[bool] = []
    italico: List[bool] = []
    inicios: List[int] = []
    branda = False
    for i, linha in enumerate(linhas):
        pedaco, marcas = linha.texto, list(linha.negrito)
        # A linha montada à mão (os testes) pode vir sem itálico.
        inclinadas = (list(linha.italico) if len(linha.italico) == len(pedaco)
                      else [False] * len(pedaco))
        termina_branda = pedaco.endswith(_HIFEN_BRANDO)
        if _HIFEN_BRANDO in pedaco:
            mantidos = [(c, n, t) for c, n, t in zip(pedaco, marcas, inclinadas)
                        if c != _HIFEN_BRANDO]
            pedaco = "".join(c for c, _n, _t in mantidos)
            marcas = [n for _c, n, _t in mantidos]
            inclinadas = [t for _c, _n, t in mantidos]
        if i:
            anterior = linhas[i - 1].texto
            if branda:
                pass
            elif i - 1 in juntas:
                corte = len(texto.rstrip(_HIFENS))
                texto, negrito = texto[:corte], negrito[:corte]
                italico = italico[:corte]
            elif not (anterior.endswith(tuple(_HIFENS)) and len(anterior) > 1
                      and anterior[-2].isalnum() and pedaco[:1].isalnum()):
                texto += " "
                negrito.append(bool(negrito and negrito[-1] and marcas and marcas[0]))
                italico.append(bool(italico and italico[-1]
                                    and inclinadas and inclinadas[0]))
        inicios.append(len(texto))
        texto += pedaco
        negrito.extend(marcas)
        italico.extend(inclinadas)
        branda = termina_branda
    return texto, negrito, inicios, italico


def _trechos_negritos(texto: str, negrito: Sequence[bool]) -> List[Tuple[int, int]]:
    """As fatias `(início, fim)` em negrito, sem espaço nas pontas."""
    trechos: List[Tuple[int, int]] = []
    inicio = None
    for i, (c, n) in enumerate(zip(texto, negrito)):
        if n and inicio is None and not c.isspace():
            inicio = i
        elif not n and inicio is not None:
            trechos.append((inicio, i))
            inicio = None
    if inicio is not None:
        trechos.append((inicio, len(texto)))
    saida = []
    for a, b in trechos:
        while b > a and texto[b - 1].isspace():
            b -= 1
        if b > a:
            saida.append((a, b))
    return saida


def _capitulo(grupo: Sequence[_Linha], m: _Metricas) -> bool:
    return statistics.median(linha.tamanho for linha in grupo) >= TITULO_POR_CORPO * m.corpo


def _paragrafos(linhas: Sequence[_Linha], m: _Metricas, escala: float, lex
                ) -> List["Paragrafo"]:
    """
    Linhas → parágrafos, e o título de cada nível.

    Dois ajustes sobre o agrupamento: o título de seção isolado (`_secao`)
    fecha o parágrafo dele — a linha que vem depois não herda o `<h2>`, mesmo
    sem recuo —, e o título de capítulo em duas linhas centradas — `Chapter 1`
    / `Pawn Endgames` — volta a ser um só: a segunda linha abre parágrafo pelo
    recuo, e dois `<h1>` seguidos poriam dois capítulos no sumário onde o livro
    tem um.
    """
    grupos: List[List[_Linha]] = []
    antes_do_grupo: List[Optional[_Linha]] = []
    for k, linha in enumerate(linhas):
        anterior = linhas[k - 1] if k else None
        if grupos and _continua_titulo(grupos[-1], linha, m):
            grupos[-1].append(linha)
            continue
        abre = _abre_paragrafo(linha, anterior, m)
        if not abre and grupos and len(grupos[-1]) <= LINHAS_DE_TITULO:
            abre = _secao(grupos[-1], antes_do_grupo[-1], linha, m)
        if abre:
            grupos.append([])
            antes_do_grupo.append(anterior)
        grupos[-1].append(linha)

    fundidos: List[List[_Linha]] = []
    for grupo in grupos:
        if fundidos:
            ultimo = fundidos[-1]
            if (_capitulo(ultimo, m) and _capitulo(grupo, m)
                    and abs(ultimo[-1].tamanho - grupo[0].tamanho) < 0.5
                    and grupo[0].y0 - ultimo[-1].y1 <= grupo[0].tamanho):
                ultimo.extend(grupo)
                continue
        fundidos.append(list(grupo))

    saida = []
    for indice, grupo in enumerate(fundidos):
        texto, negrito, inicios, italico = _juntar(grupo, lex)
        capitulo = _capitulo(grupo, m)
        antes = fundidos[indice - 1][-1] if indice else None
        depois = fundidos[indice + 1][0] if indice + 1 < len(fundidos) else None
        titulo = capitulo or _secao(grupo, antes, depois, m)
        saida.append(Paragrafo(
            texto, titulo=titulo, nivel=1 if capitulo else 2,
            # Título não leva marca: o `<h1>`/`<h2>` já desenha negrito, e o
            # OCR também não marca título (`negrito.marcar`).
            negrito=[] if titulo else _trechos_negritos(texto, negrito),
            # O itálico (PD-06) pela mesma régua de fatias; o título também
            # não o leva, pelo mesmo motivo.
            italico=[] if titulo else _trechos_negritos(texto, italico),
            topo=int(min(linha.y0 for linha in grupo) * escala),
            pe=int(round(max(linha.y1 for linha in grupo) * escala)),
            inicios=inicios, registros=[], **_tipografia(grupo[0], m)))
    return saida


def _tipografia(linha: _Linha, m: _Metricas) -> Dict[str, object]:
    """
    O corpo, o recuo e a fonte da primeira linha de um parágrafo (ME-06 do
    motor de estrutura, M-14): o corpo em pontos; o recuo em corpos da própria
    linha, a partir da margem da coluna (`_Metricas.margem`), para que a página
    par e a ímpar se comparem; a fonte que escreve mais caracteres da linha,
    sem o prefixo de subconjunto (`ABCDEF+`). Arredondados, para o IR sair
    igual em duas leituras do mesmo PDF.
    """
    corpo = float(linha.tamanho) if linha.tamanho > 0 else None
    margem = m.margem.get(linha.coluna, linha.x0)
    recuo = round((linha.x0 - margem) / corpo, 2) if corpo else None
    fontes = collections.Counter(g.fonte.split("+", 1)[-1] for g in linha.glifos
                                 if g.fonte and not g.c.isspace())
    fonte = max(fontes, key=lambda f: (fontes[f], f)) if fontes else ""
    return {"corpo": round(corpo, 2) if corpo else None, "recuo": recuo, "fonte": fonte}
