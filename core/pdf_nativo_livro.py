"""
O livro inteiro pela camada do PDF: o `Veredito` da régua e a `Extracao`, as legendas ligadas
às figuras, a mobília de página retirada, a falha marcada, o parágrafo que continua de verdade
na página seguinte e o lado a jogar trocado.

Saiu do `core/pdf_nativo.py` na PD-35, quando ele, com 3.223 linhas, foi repartido por
assunto. O `pdf_nativo.py` reexporta cada nome daqui, e quem os importava de lá (o
AbbyChessCraft entre eles) continua importando. O que os testes e as medidas trocam no
`pdf_nativo` (e quem chama isso) ficou lá, porque a troca vale só para quem busca o nome nele.
"""

from __future__ import annotations

import collections
import re
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from core import lado_a_jogar as lado_jogar
from core import lexico, render_diagrama
from core.alfabeto import idioma_normalizado
from core.estrutura.exercicios import _NUMERO_DO_DIAGRAMA
from core.leitura_comum import _assinatura, _candidato_a_cabecalho
from core.pagina import MARGEM_DE_PAGINA, PAGINAS_DE_CABECALHO, Figura, PaginaExtraida, Paragrafo
from core.pdf_nativo_figuras import CARACTERES_DE_COMPLEMENTO, LINHAS_DE_LEGENDA, _lado, legenda_estrita
from core.pdf_nativo_fontes import CARACTERES_MINIMOS, LEITURA_CAMADA, LEITURA_IMAGEM, MOTIVO_CLEARSCAN

# ----------------------------------------------------------------------
# A régua: esta camada merece ser lida?
# ----------------------------------------------------------------------

@dataclass(frozen=True)
class Veredito:
    """O que a régua decidiu sobre uma página, e por quê."""

    numero: int
    aceita: bool
    motivo: str
    #: Caracteres visíveis que não são espaço.
    caracteres: int = 0
    #: As fontes da página, da que mais escreve para a que menos.
    fontes: Tuple[str, ...] = ()
    #: O texto da página é tipografia — o que o compositor escreveu, e não o
    #: que um OCR achou —, mesmo que a página tenha sido recusada por outro
    #: motivo (a figurina em imagem do Khenkin). Numa página assim, a imagem
    #: embutida é figura de verdade, e não o resto da digitalização
    #: (`livro._imagens_do_pdf`).
    tipografica: bool = False

    @property
    def tem_texto(self) -> bool:
        return self.caracteres >= CARACTERES_MINIMOS

    @property
    def leitura(self) -> str:
        return LEITURA_CAMADA if self.aceita else LEITURA_IMAGEM

    @property
    def clearscan(self) -> bool:
        """A página foi recusada por ser o texto que o ClearScan achou (PD-14):
        prosa quase limpa, notação ilegível. É a camada que `livro` usa para
        consertar a palavra de prosa que o OCR não acertou."""
        return not self.aceita and self.motivo.startswith(MOTIVO_CLEARSCAN)


# ----------------------------------------------------------------------
# O livro
# ----------------------------------------------------------------------

def ligar_legendas(paginas: Sequence["PaginaExtraida"], *, idioma: str = "en",
                   lado_do_diagrama: int = render_diagrama.LADO_PADRAO,
                   moldura=render_diagrama.MOLDURA_PADRAO,
                   cantos: str = render_diagrama.CANTO_PADRAO) -> int:
    """
    A legenda que a paginação mandou para a página seguinte volta ao diagrama dela.

    **Medido no Dvoretsky**: 25 dos 1.273 diagramas fecham a página, e o número
    e a letra de lado deles abrem a seguinte — o `16-2` e o `W?` no alto da
    p. 29 são do último diagrama da p. 28. Página a página esses diagramas
    saíam sem legenda e com o lado por convenção, e a legenda solta virava
    parágrafo no começo da página seguinte. É passada de livro pela mesma razão
    que o cabeçalho corrente é: numa página só, a legenda da outra não existe.

    **Tem de correr antes de `livro.retirar_cabecalhos`**: `16-2` e `W?` no alto
    de vinte e cinco páginas têm a forma e a repetição de um cabeçalho corrente
    (a assinatura de `16-2` é a mesma de um número de página), e sairiam do
    livro como tal. Levada para baixo da figura, a legenda não tem mais altura
    na página, e aquela régua não a vê.

    A legenda também pode partir no meio — o `1-135` fecha a página e o `B`
    abre a seguinte —, e aí o pedaço de cima completa a legenda que já está
    embaixo da figura; um segundo número de diagrama, não: ele é de outro.

    Só entre páginas da camada, seguidas, e só a sequência que **começa** pelo
    número do diagrama, pelo do exercício ou pela letra de lado. Devolve
    quantas legendas voltaram.
    """
    idioma = idioma_normalizado(idioma) or "en"
    religadas = 0
    for atual, seguinte in zip(paginas, paginas[1:]):
        if (getattr(atual, "leitura", "") != LEITURA_CAMADA
                or getattr(seguinte, "leitura", "") != LEITURA_CAMADA
                or seguinte.numero != atual.numero + 1 or not atual.blocos):
            continue
        existente: Optional[Paragrafo] = None
        figura = atual.blocos[-1]
        if (isinstance(figura, Paragrafo) and figura.topo is None
                and not figura.titulo and len(atual.blocos) >= 2):
            existente, figura = figura, atual.blocos[-2]
        if not (isinstance(figura, Figura) and figura.fen
                and figura.origem in ("render", "recorte")):
            continue
        ja_numerada = existente is not None and any(
            _NUMERO_DO_DIAGRAMA.match(pedaco) for pedaco in existente.texto.split())
        levadas: List[Paragrafo] = []
        for bloco in seguinte.blocos:
            if (not isinstance(bloco, Paragrafo) or bloco.titulo
                    or len(levadas) >= LINHAS_DE_LEGENDA or len(bloco.inicios) > 1):
                break
            texto = bloco.texto.strip()
            if ja_numerada and _NUMERO_DO_DIAGRAMA.match(texto):
                break
            if not (legenda_estrita(texto, idioma)
                    or (levadas and len(texto) <= CARACTERES_DE_COMPLEMENTO)):
                break
            levadas.append(bloco)
        if not levadas or not legenda_estrita(levadas[0].texto, idioma):
            continue
        textos = [bloco.texto.strip() for bloco in levadas]
        seguinte.blocos = seguinte.blocos[len(levadas):]
        seguinte.caracteres -= sum(len(bloco.texto) for bloco in levadas)
        novos = " ".join(textos)
        if existente is not None:
            existente.texto = f"{existente.texto} {novos}"
            atual.caracteres += len(novos) + 1
            textos = existente.texto.split()
        else:
            atual.blocos.append(Paragrafo(novos))
            atual.caracteres += len(novos)
        lado = _lado("", textos, idioma)
        if lado and lado != figura.lado_a_jogar:
            trocar_lado(figura, lado, lado_do_diagrama, moldura, cantos)
        religadas += 1
    return religadas


#: O número de página: `37`, `- 12 -`, `xiv` — o romano só na forma de romano,
#: para `civil` ou `mild` soltos na margem não passarem por fólio.
_FOLIO = re.compile(
    r"^[\W_]*(?:\d{1,4}|(?=[ivxlcdm])m{0,3}(?:cm|cd|d?c{0,3})(?:xc|xl|l?x{0,3})"
    r"(?:ix|iv|v?i{0,3}))[\W_]*$", re.I)


def retirar_mobilia(paginas: Sequence["PaginaExtraida"]) -> "collections.Counter[str]":
    """
    O cabeçalho corrente e o número de página das páginas da **camada**.

    **É a mesma pergunta de `livro.retirar_cabecalhos`, com uma prova que só a
    camada dá.** Aquela régua olha a primeira e a última linha impressa de cada
    página e confirma pela repetição da assinatura sem dígitos — e a assinatura
    vazia é a de todo número de página, mas também a de `2019.`, de `1977` e de
    `1-17`. Medido no Dvoretsky, que não imprime cabeçalho nem número de página
    na camada: ela apagava 16 linhas de conteúdo, porque bastam três páginas
    terminando num ano para a assinatura vazia "se repetir". Aqui a linha só é
    candidata se estiver **solta**: um parágrafo de uma linha só, na margem, com
    um vão até o resto da página de pelo menos 0,8 da altura dela — e o `2019.`
    que fecha um parágrafo está colado nele. O número de página solto sai sem
    esperar repetição (é o que ele é); o texto solto sai quando se repete na
    mesma margem em `PAGINAS_DE_CABECALHO` páginas.

    **O texto que divide a linha com o número de página sai com ele**, sem
    esperar repetição: `Games` e `7` no alto da p. 7 do Odds & Ends são um
    cabeçalho só, impresso em dois pedaços — o título no meio e o número no
    canto. Exportando quatro páginas, `Games` aparece uma vez e não se repetia.
    """
    candidatas = []
    vistos: "collections.Counter[Tuple[str, str]]" = collections.Counter()
    com_folio: set = set()
    for pagina in paginas:
        if getattr(pagina, "leitura", "") != LEITURA_CAMADA or not pagina.altura:
            continue
        for margem, bloco in _soltos_na_margem(pagina):
            texto = bloco.texto.strip()
            chave = (margem, _assinatura(texto))
            vistos[chave] += 1
            candidatas.append((pagina, bloco, chave, texto))
            if _FOLIO.match(texto):
                com_folio.add((id(pagina), margem))
    retirados: "collections.Counter[str]" = collections.Counter()
    for pagina, bloco, chave, texto in candidatas:
        if not (_FOLIO.match(texto) or (id(pagina), chave[0]) in com_folio
                or (chave[1] and vistos[chave] >= PAGINAS_DE_CABECALHO)):
            continue
        pagina.blocos = [b for b in pagina.blocos if b is not bloco]
        pagina.cabecalhos.append(texto)
        pagina.caracteres -= len(bloco.texto)
        retirados[texto] += 1
    return retirados


def _soltos_na_margem(pagina: "PaginaExtraida"
                      ) -> List[Tuple[str, "Paragrafo"]]:
    """
    Os parágrafos de uma linha que abrem (ou fecham) a página, soltos do resto.

    A primeira (ou a última) **linha impressa**, e não só o primeiro bloco: o
    cabeçalho em dois pedaços na mesma altura — o título no meio e o número no
    canto — são dois blocos, e os dois são candidatos.
    """
    topos = []
    for bloco in pagina.blocos:
        if isinstance(bloco, Paragrafo) and bloco.topo is not None:
            topos.append((bloco.topo, bloco.pe if bloco.pe is not None else bloco.topo, bloco))
        elif isinstance(bloco, Figura) and bloco.caixa:
            topos.append((bloco.caixa[1], bloco.caixa[3], bloco))
    if len(topos) < 2:
        return []
    saida = []
    for margem in ("alto", "baixo"):
        if margem == "alto":
            ref = min(topos, key=lambda t: t[0])
        else:
            ref = max(topos, key=lambda t: t[1])
        # A linha da referência: o que se sobrepõe a ela na altura.
        mesma = [t for t in topos if t[0] <= ref[1] and t[1] >= ref[0]]
        resto = [t for t in topos if all(t[2] is not m[2] for m in mesma)]
        if not resto:
            continue
        topo, pe = min(t[0] for t in mesma), max(t[1] for t in mesma)
        altura = max(1, pe - topo)
        if margem == "alto":
            na_margem = topo <= pagina.altura * MARGEM_DE_PAGINA
            vao = min(t for t, _p, _b in resto) - pe
        else:
            na_margem = pe >= pagina.altura * (1 - MARGEM_DE_PAGINA)
            vao = topo - max(p for _t, p, _b in resto)
        if not (na_margem and vao >= 0.8 * altura):
            continue
        for _t, _p, bloco in mesma:
            if (isinstance(bloco, Paragrafo) and not bloco.titulo
                    and len(bloco.inicios) == 1
                    and _candidato_a_cabecalho(bloco.texto.strip())):
                saida.append((margem, bloco))
    return saida


def _com_falha(pagina) -> bool:
    """A página que não se leu (RG-14): o que ela tem no lugar do texto não continua nada."""
    return bool(getattr(pagina, "falha", ""))


#: As palavras de uma e duas letras que abrem a continuação de uma frase, em inglês e em
#: português.
PALAVRAS_CURTAS = frozenset(
    "a an as at be by do go he if in is it me my no of on or so to up us we "
    "e o é à ao da de em eu já me na os se só te um".split())


def _continua_de_verdade(antes: "Paragrafo", depois: "Paragrafo", lex) -> bool:
    """O parágrafo lido da **imagem** continua o da página anterior: o de antes é texto
    corrido — duas linhas impressas ou mais —, e o de depois abre por palavra do dicionário.

    A legenda de uma linha que fecha a página não é o fim da frase: no *A Estratégia no
    Xadrez*, `Cavalo bloqueia Rei bloqueia` recebia o `este recurso, veja o capítulo` que
    era de outro parágrafo.

    No OCR a minúscula que abre a página pode ser o título sem a inicial: no Yusupov
    inteiro, as quatro junções que a régua da minúscula fazia eram `olutions`, `xercises`
    (duas) e `nn` — nenhuma continuação de frase. A palavra de uma ou duas letras sai da
    lista, e não do dicionário, que tem `nn` e `ng`."""
    if len(antes.inicios) < 2:
        return False
    nucleo, _inicio = lexico.nucleo((depois.texto.split() or [""])[0])
    return nucleo in PALAVRAS_CURTAS if len(nucleo) < 3 else lex.conhece(nucleo)


#: Quantos parágrafos de lances, antes do diagrama, `lados_pelos_lances` tenta.
PARAGRAFOS_DE_LANCE = 3


def trocar_lado(figura: "Figura", lado: str, lado_do_diagrama: int,
                 moldura, cantos: str, origem: str = "legenda") -> None:
    """O lado que a legenda da página seguinte (ou o lance) disse, no FEN e no desenho."""
    figura.fen = lado_jogar.com_lado(figura.fen, lado)
    figura.lado_a_jogar, figura.lado_origem = lado, origem
    if figura.origem != "render":
        return
    try:
        png, largura, altura = render_diagrama.desenhar(
            figura.fen, fonte=figura.fonte or render_diagrama.FONTE_PADRAO,
            lado_px=lado_do_diagrama, coordenadas=figura.coordenadas, moldura=moldura,
            cantos=cantos, orientacao=figura.orientacao, lado_a_jogar=lado,
            marcas=figura.marcas)
    except (render_diagrama.FonteDesconhecida, render_diagrama.FonteIncompleta):
        # O desenho de antes fica, sem o indicador: o FEN já diz o lado, e a
        # figura que não se redesenha não pode derrubar o livro.
        return
    figura.png, figura.largura, figura.altura = png, largura, altura
    figura.casas_de_largura = largura * 8.0 / render_diagrama.lado_efetivo(lado_do_diagrama)


@dataclass
class Extracao:
    """O que `extrair` leu, e o que ele deixou para o OCR."""

    #: As páginas lidas da camada, na ordem pedida.
    paginas: List["PaginaExtraida"]
    #: O veredito de cada página pedida, na mesma ordem.
    vereditos: List[Veredito]

    @property
    def recusadas(self) -> List[Veredito]:
        """As páginas que a régua mandou para o OCR — e por quê."""
        return [v for v in self.vereditos if not v.aceita]

    def resumo(self) -> str:
        motivos = collections.Counter(v.motivo.split(" (")[0] for v in self.recusadas)
        linhas = [f"{len(self.paginas)} de {len(self.vereditos)} página(s) lidas da camada"]
        linhas += [f"  {n} recusada(s): {motivo}" for motivo, n in motivos.most_common()]
        return "\n".join(linhas)
