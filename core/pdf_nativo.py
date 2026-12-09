"""
O texto e os diagramas que o PDF já traz, lidos do próprio arquivo (F110).

**Por que existe.** `core/livro.py` lê toda página como imagem, e diz por quê
na letra: nos livros digitalizados deste corpus a camada de texto é o OCR de
fábrica do Acrobat, que erra a notação inteira (`•. hb7 2.hb7 l2Jd7` onde o
livro imprime `1...♗xb7 2.♗xb7 ♘d7`). Isso vale para as digitalizações, e só
para elas. O Dvoretsky de 2025 é outra coisa: um PDF nascido digital, com Times
New Roman de verdade no texto, as figurinas numa fonte própria (`SemFigNormal`,
em que o `K` *é* o rei) e **cada diagrama composto em Chess-Merida, uma casa
por glifo** — `*` é a casa clara vazia, `+` a escura, `l` o rei preto em casa
clara. Lido como imagem, ele custa segundos por página e perde letra e peça;
lido daqui, o livro inteiro sai em segundos, com o texto que o autor escreveu e
o FEN exato de cada diagrama — não há o que reconhecer, só o que decodificar.

**A régua decide por página** (`avaliar_pagina`), e o erro dela é assimétrico
de propósito: recusar uma página boa custa o OCR de sempre, que é o que o
projeto já fazia; aceitar uma ruim põe no livro o lixo que o `livro.py` existe
para evitar. Por isso ela não julga a *qualidade* do texto — o ClearScan
escreve prosa quase limpa e notação ilegível, e uma régua de dicionário o
aprovaria —, e sim o que o OCR de fábrica deixa no arquivo: texto invisível por
cima da imagem, fonte sintetizada pelo ClearScan (`Fd350139`), glifo sem
Unicode, produtor que é programa de OCR, página girada, texto sobre a imagem da
página inteira. E o que o arquivo **não** tem: a figurina composta como imagem
no meio da frase, que o calibre faz (`_imagens_na_linha`).

**O que sai daqui é o mesmo intermediário do OCR** — `PaginaExtraida`,
com `Paragrafo` e `Figura` —, e por isso o EPUB e o DOCX (`exportar.py`), o
documento editorial e o editor não mudam uma linha. O diagrama sai `render`,
desenhado do FEN como o que o porteiro da F58 aprova; o texto sai com as
figurinas em Unicode, o negrito da fonte e o título pelo corpo da letra — que é
o capítulo que a F111 deixou para cá, porque aqui ele é exato.

**O que se perde, dito em voz alta** (F110): a procedência por caractere. A
página lida daqui não tem box, não tem confiança por glifo, não alimenta a
coleta de treino e não enfileira linha na fila de revisão.
`PaginaExtraida.leitura` diz `"camada"`, e o relatório da exportação conta
quantas páginas vieram de cada caminho.

**Os módulos da camada (PD-35).** Com 3.223 linhas, o módulo foi repartido por
assunto: `pdf_nativo_fontes` (vocabulário, fontes e mapas de figurina e
diagrama), `pdf_nativo_tabuleiros` (tabuleiros compostos em fonte e rótulos),
`pdf_nativo_linhas` (linhas, colunas, parágrafos e títulos), `pdf_nativo_figuras`
(cabeçalho, legenda e figuras) e `pdf_nativo_livro` (o livro inteiro: legendas,
mobília, junção, lado a jogar). Este módulo reexporta todos os nomes deles e
guarda a régua, os glifos da página, a página inteira e o `extrair`: o que os
testes e as medidas trocam aqui precisa ser buscado aqui.
"""

from __future__ import annotations

import collections
import io
import os
import re
from array import array
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import fitz

from core import lado_a_jogar as lado_jogar
from core import render_diagrama
from core.alfabeto import idioma_normalizado
from core.log import logger
from core.pagina import COMO_NO_LIVRO, DPI_FIGURA, MODOS_DE_DIAGRAMA, Figura, PaginaExtraida, Paragrafo, _coluna_de
from core.services.task_service import Cancelled

#: O número do diagrama (`1-7`, `12-42`, `(9-220)`, `1-99*`, `Diagram 23`, `(23)`) e o do exercício
#: que o Dvoretsky põe entre ele e a letra do lado (`1/4` é o quarto exercício do capítulo 1): moram
#: em `core.estrutura.exercicios` desde a ME-06 do motor de estrutura (M-17), com a gramática única
#: dos rótulos, e se reexportam aqui sem mudar — são a régua da legenda estrita.
from core.estrutura.exercicios import _NUMERO_DO_DIAGRAMA, _NUMERO_DO_EXERCICIO  # noqa: F401 (reexportados)
from core.pdf_nativo_fontes import (  # noqa: F401 (reexportados)
    CARACTERES_MINIMOS, COBERTURA_DE_DIGITALIZACAO, EQUIVALENTES, FIGURINA_EM_IMAGEM, FIGURINAS_CHESSBASE,
    FIGURINAS_CHESSBASE_SP, FIGURINAS_SIMPLES, FIGURINAS_SKAKNEW, FLAGS_DO_TEXTO, fonte_de_ocr, FONTES_DE_DIAGRAMA,
    FONTES_DE_FIGURINA, FONTES_DE_OCR, FONTES_SO_DE_LEITURA, GLIFOS_DE_FONTE_SEM_MAPA, IMAGENS_NA_LINHA,
    LARGURA_DA_FIGURINA, LEITURA_CAMADA, LEITURA_IMAGEM, LIMITE_DE_GIRADOS, LIMITE_DE_OCR, mapa_de_diagrama,
    mapa_de_figurina, MapaDeDiagrama, MODOS, MOTIVO_CLEARSCAN, PALAVRAS_DE_FONTE_DE_XADREZ, produtor, produtor_de_ocr,
    PRODUTORES_DE_OCR, TAMANHO_MINIMO, texto_do_nome_de_glifo, _CASAS_A_MAIS, _chave, _CLEARSCAN, _de_xadrez,
    _FIGURINA_DA_LETRA, _fonte_de_xadrez_sem_mapa, _imagens_na_linha, _LIGADURAS, _mapa_chessbase_tt, _mapa_de_leitura,
    _mapas, _MARCAS, _mtime, _sem_simbolo, _SUBCONJUNTO)
from core.pdf_nativo_tabuleiros import (  # noqa: F401 (reexportados)
    ALCANCE_DO_ROTULO, CASAS_MINIMAS, VIZINHANCA, _COLUNAS, _componentes, _Conjuntos, _FILAS, _Glifo, _grade,
    _juntar_fundos, _orientacao_dos_votos, _passo_das_filas, _peca_solta, _rotulos, _solto_e_texto, _Tabuleiro,
    _tabuleiros)
from core.pdf_nativo_linhas import (  # noqa: F401 (reexportados)
    CARACTERES_DE_LINHA_CHEIA, FOLGA_DA_LINHA_CHEIA, FRACAO_JUSTIFICADA, FRACAO_QUE_ATRAVESSA, LINHAS_DE_TITULO,
    PALAVRAS_DE_TITULO, RECUO_DE_PARAGRAFO, TITULO_POR_CORPO, VAO_DA_CALHA, VAO_DE_COLUNA,
    VAO_DE_ESPACO, _abre_paragrafo, _capitulo, _caractere, _centrada_na_coluna, _colunas, _colunas_dos_glifos,
    _continua_na_coluna, _continua_titulo, _faixas, _FIM_DE_FRASE, _forma_de_titulo, _HIFEN_BRANDO, _HIFENS, _juntar,
    _Linha, _linhas, _Metricas, _metricas, _montar, _paragrafos, _peso, _secao, _soltos_nas_margens, _tipografia,
    _trechos_negritos)
from core.pdf_nativo_figuras import (  # noqa: F401 (reexportados)
    ALCANCE_DA_LEGENDA, ALCANCE_DO_CABECALHO, AREA_MINIMA_DE_IMAGEM, CARACTERES_DE_COMPLEMENTO, CARACTERES_DE_LEGENDA,
    DESVIO_DO_CENTRO, legenda_estrita, LINHAS_DE_LEGENDA, MARCAS_DO_LADO, NUMERO_COLADO, _cabecalho, _centrada,
    _desenhada, _do_seguinte, _figura_da_imagem, _figura_de_pedaco, _figura_do_tabuleiro, _lado, _lado_a_lado,
    _lado_da_marca, _legenda, _MARCA_DO_LADO, _nome_da_casa, _NUMERO_SOLTO, _Opcoes, _png, _png_da_regiao, _posicao,
    _sob_outro)
from core.pdf_nativo_livro import (  # noqa: F401 (reexportados)
    Extracao, ligar_legendas, PALAVRAS_CURTAS, PARAGRAFOS_DE_LANCE, retirar_mobilia, trocar_lado, Veredito, _com_falha,
    _continua_de_verdade, _FOLIO, _soltos_na_margem)

log = logger(__name__)


#: `(arquivo, mtime, páginas, xref)` → os nomes dos glifos da fonte embutida, ou `None`.
#: O `mtime` entra porque o PDF regravado no mesmo caminho é outro PDF (RG-16, R-25): os
#: nomes do anterior davam a letra errada em silêncio.
_nomes_de_glifo: Dict[Tuple[str, int, int, int], Optional[List[str]]] = {}


def _nomes_da_fonte(doc: fitz.Document, xref: int) -> Optional[List[str]]:
    """A ordem dos glifos da fonte embutida — o gid vira nome. Só TrueType/OpenType
    (o que o fontTools abre); a CFF nua e a fonte sem nomes (`post` 3) dão `None`
    ou `glyphNNNNN`, que `texto_do_nome_de_glifo` recusa."""
    arquivo = str(doc.name or "")
    chave = (arquivo, _mtime(arquivo), len(doc), int(xref))
    if chave[0] and chave in _nomes_de_glifo:
        return _nomes_de_glifo[chave]
    nomes: Optional[List[str]] = None
    try:
        from fontTools.ttLib import TTFont

        dados = doc.extract_font(xref)[3]
        if dados:
            nomes = list(TTFont(io.BytesIO(dados), lazy=True).getGlyphOrder())
    # O fontTools levanta de tudo numa fonte que não entende (struct.error,
    # KeyError, TTLibError...); qualquer um deles quer dizer "sem nome", e a
    # página vai ao OCR pela régua.
    except Exception:  # noqa: BLE001
        nomes = None
    if chave[0]:
        if len(_nomes_de_glifo) > 256:
            _nomes_de_glifo.clear()
        _nomes_de_glifo[chave] = nomes
    return nomes


class _PeloNome:
    """O texto de cada `(fonte, gid)` sem Unicode de uma página, pelo nome do glifo."""

    def __init__(self, page: fitz.Page):
        self.page = page
        self.lidos: Dict[Tuple[str, int], Optional[str]] = {}
        self._xrefs: Optional[Dict[str, List[int]]] = None

    def __call__(self, fonte: str, gid: int) -> Optional[str]:
        chave = (fonte, int(gid))
        if chave not in self.lidos:
            self.lidos[chave] = self._ler(*chave)
        return self.lidos[chave]

    def _ler(self, fonte: str, gid: int) -> Optional[str]:
        if self._xrefs is None:
            self._xrefs = collections.defaultdict(list)
            for item in self.page.get_fonts():
                self._xrefs[_SUBCONJUNTO.sub("", str(item[3] or ""))].append(int(item[0]))
        # Duas fontes embutidas com o mesmo nome: não há como saber de qual é o gid.
        xrefs = self._xrefs.get(_SUBCONJUNTO.sub("", fonte), [])
        if len(xrefs) != 1 or gid < 0:
            return None
        nomes = _nomes_da_fonte(self.page.parent, xrefs[0])
        if not nomes or gid >= len(nomes):
            return None
        return texto_do_nome_de_glifo(nomes[gid])


def _pela_origem(page: fitz.Page) -> Dict[Tuple[float, float], str]:
    """O texto de cada glifo sem Unicode que o nome resolve, pela origem dele.

    O `rawdict` que `_glifos` lê não traz o gid; o `get_texttrace` traz, e os
    dois dão a mesma origem ao mesmo glifo."""
    pelo_nome = _PeloNome(page)
    saida: Dict[Tuple[float, float], str] = {}
    for traco in page.get_texttrace():
        fonte = str(traco.get("font") or "")
        for item in traco.get("chars") or ():
            if item[0] != 0xFFFD:
                continue
            texto = pelo_nome(fonte, item[1])
            if texto:
                saida[(round(float(item[2][0]), 1), round(float(item[2][1]), 1))] = texto
    return saida


_ESPACOS = frozenset({9, 10, 13, 32, 0xA0})


def _fora_da_pagina(page: fitz.Page) -> Tuple[int, int]:
    """`(letras com o centro fora da página, letras)` no `rawdict`."""
    retangulo = page.rect
    fora = lidas = 0
    for bloco in page.get_text("rawdict", flags=FLAGS_DO_TEXTO).get("blocks", ()):
        for linha in bloco.get("lines", ()):
            for span in linha.get("spans", ()):
                for ch in span.get("chars", ()):
                    if (ch.get("c") or " ").isspace():
                        continue
                    lidas += 1
                    x0, y0, x1, y1 = ch["bbox"]
                    if not retangulo.contains(fitz.Point((x0 + x1) / 2, (y0 + y1) / 2)):
                        fora += 1
    return fora, lidas


def avaliar_pagina(page: fitz.Page, *, numero: Optional[int] = None,
                   produtor: str = "") -> Veredito:
    """
    A camada desta página é o texto que o livro imprimiu?

    Lê o `get_texttrace`, que é o único lugar em que o PyMuPDF diz se o texto
    está **visível**: a camada de OCR do Paper Capture e do ABBYY é texto de
    verdade no arquivo, com posição e fonte, e só o modo de renderização 3
    (invisível) a separa do texto impresso. Medido nos livros de `PDF/`: o
    Darcy Lima e a amostra do ABBYY têm todos os caracteres invisíveis; os três
    ClearScan (Yusupov, Nunn, Aagaard), quase todos em fontes `Fd`; o
    Dvoretsky, nenhum dos dois.
    """
    numero = page.number if numero is None else numero
    total = invisiveis = de_ocr = sem_unicode = girados = perdidos = 0
    por_fonte: "collections.Counter[str]" = collections.Counter()
    sem_mapa: "collections.Counter[str]" = collections.Counter()
    pelo_nome = _PeloNome(page)
    #: A caixa e o corpo de cada letra visível, para achar a figurina em imagem.
    letras: List[Tuple[Tuple[float, ...], float]] = []
    for traco in page.get_texttrace():
        nome = str(traco.get("font") or "")
        caracteres = traco.get("chars") or ()
        uteis = sum(1 for item in caracteres if item[0] not in _ESPACOS)
        if not uteis:
            continue
        total += uteis
        por_fonte[nome] += uteis
        if traco.get("type") == 3 or float(traco.get("opacity", 1.0) or 0.0) <= 0.0:
            invisiveis += uteis
        if fonte_de_ocr(nome):
            de_ocr += uteis
        if _fonte_de_xadrez_sem_mapa(nome):
            sem_mapa[nome] += uteis
        direcao = traco.get("dir") or (1.0, 0.0)
        if abs(float(direcao[1])) > 0.1:
            girados += uteis

        if not _de_xadrez(nome):
            # O U+FFFD que o nome do glifo resolve (a ligadura do calibre) não
            # é letra perdida: `_glifos` o lê pelo nome.
            sem_nome = sum(1 for item in caracteres
                           if item[0] == 0xFFFD and not pelo_nome(nome, item[1]))
            perdidos += sem_nome
            sem_unicode += sem_nome + sum(1 for item in caracteres
                                          if 0xE000 <= item[0] <= 0xF8FF)
        tamanho = float(traco.get("size") or 0.0)
        if tamanho >= TAMANHO_MINIMO and traco.get("type") != 3:
            letras.extend((tuple(item[3]), tamanho) for item in caracteres
                          if item[0] not in _ESPACOS)
    fontes = tuple(nome for nome, _n in por_fonte.most_common())
    programa = produtor_de_ocr(produtor)
    area = abs(page.rect) or 1.0
    digitalizada = any(
        abs(fitz.Rect(info.get("bbox") or (0, 0, 0, 0)) & page.rect)
        >= COBERTURA_DE_DIGITALIZACAO * area for info in page.get_image_info())
    # O que o OCR de fábrica deixa no arquivo, e nada mais: a página recusada
    # por figurina em imagem, glifo sem nome ou fonte de xadrez sem mapa
    # continua sendo tipografia (`Veredito.tipografica`).
    tipografica = not (page.rotation % 360 or total < CARACTERES_MINIMOS
                       or invisiveis > LIMITE_DE_OCR * total
                       or de_ocr > LIMITE_DE_OCR * total
                       or sem_unicode > LIMITE_DE_OCR * total
                       or programa or digitalizada)

    def recusa(motivo: str) -> Veredito:
        return Veredito(numero, False, motivo, total, fontes, tipografica)

    if page.rotation % 360:
        return recusa(f"página girada ({page.rotation}°)")
    if total < CARACTERES_MINIMOS:
        return recusa("sem camada de texto")
    if invisiveis > LIMITE_DE_OCR * total:
        return recusa(f"texto invisível sobre a imagem ({invisiveis} de {total} "
                      "caracteres): é camada de OCR")
    if de_ocr > LIMITE_DE_OCR * total:
        return recusa(f"{MOTIVO_CLEARSCAN} ({de_ocr} de {total} caracteres "
                      "em fontes como Fd…): é o texto que o ClearScan achou")
    if sem_unicode > LIMITE_DE_OCR * total:
        return recusa(f"glifos sem Unicode ({sem_unicode} de {total}): a fonte "
                      "não diz que letra desenha")
    # O limite acima é para a fonte inteira sem Unicode. Abaixo dele, o U+FFFD
    # que o nome do glifo não resolve é letra que some da palavra — as três
    # ligaduras da p. 20 do Khenkin eram 0,4% da página e passavam.
    if perdidos:
        return recusa(f"glifos sem Unicode nem nome que se leia ({perdidos} de "
                      f"{total}): a letra sumiria da palavra")
    na_linha = _imagens_na_linha(page, letras)
    if na_linha >= IMAGENS_NA_LINHA:
        return recusa(f"figurina em imagem ({na_linha} imagens do tamanho da letra "
                      "dentro da linha): a camada de texto não as tem")
    desconhecida = next((nome for nome, n in sem_mapa.most_common()
                         if n >= GLIFOS_DE_FONTE_SEM_MAPA), None)
    if desconhecida:
        return recusa(f"fonte de xadrez sem mapa ({desconhecida}): o diagrama "
                      "dela não se decodifica, e vai à imagem")
    if programa:
        return recusa(f"o PDF foi carimbado por um programa de OCR ({programa})")
    if girados > LIMITE_DE_GIRADOS * total:
        return recusa(f"texto fora da horizontal ({girados} de {total})")
    # O ChessBase, nas páginas do Puzzle Section do Odds & Ends, escreve o
    # texto com uma matriz que a camada não desfaz: as letras saem acima da
    # página (y negativo), com corpo de 100 pt, e a página inteira viraria uma
    # linha só. O `get_texttrace` nem as vê; o `rawdict`, que é o que
    # `_glifos` lê, as põe fora da página.
    fora, lidas = _fora_da_pagina(page)
    if fora > LIMITE_DE_OCR * max(lidas, 1):
        return recusa(f"texto fora da página na camada ({fora} de {lidas}): "
                      "a posição das letras não é a impressa")
    if digitalizada:
        return recusa("texto sobre a imagem da página inteira: é digitalização")
    return Veredito(numero, True, "camada tipográfica", total, fontes, tipografica)


def avaliar(caminho: str, paginas: Optional[Sequence[int]] = None) -> List[Veredito]:
    """O veredito de cada página pedida (todas, sem `paginas`)."""
    with fitz.open(caminho) as doc:
        carimbo = produtor(doc)
        numeros = range(len(doc)) if paginas is None else paginas
        return [avaliar_pagina(doc[n], numero=n, produtor=carimbo) for n in numeros]


def amostrar(caminho: str, paginas: int = 40) -> Tuple[int, int]:
    """
    `(aceitas, amostradas)`: a régua em páginas espalhadas pelo livro.

    É o que a caixa de exportação mostra antes de ler — a mesma amostra de
    `idioma_do_pdf`, e pelo mesmo motivo: as primeiras páginas são capa
    e rosto, e não dizem como é o livro.
    """
    with fitz.open(caminho) as doc:
        total = len(doc)
        # O passo arredonda para cima, e a amostra cabe em `paginas` sem corte (RG-16,
        # R-25): para baixo, o livro de 41 a 79 páginas tinha passo 1, e o corte tirava
        # o fim dele inteiro da amostra.
        passo = max(1, -(-total // max(1, paginas)))
        numeros = list(range(0, total, passo))
        carimbo = produtor(doc)
        aceitas = sum(1 for n in numeros
                      if avaliar_pagina(doc[n], numero=n, produtor=carimbo).aceita)
    return aceitas, len(numeros)


_NEGRITO_NO_NOME = ("bold", "black", "heavy", "semibold", "demi")


def _e_negrito(nome: str, flags: int) -> bool:
    """O span é negrito pela bandeira ou pelo nome — a `TimesNewRomanPS-BoldMT`
    do Dvoretsky não liga a bandeira 16, e o nome é o que o compositor escolheu."""
    chave = _chave(nome)
    return bool(flags & 16) or any(p in chave for p in _NEGRITO_NO_NOME)


#: O sufixo que o compositor usa para o itálico no nome da fonte, fora
#: `Italic` e `Oblique` por extenso: `MinionPro-It`, `MinionPro-BoldIt`,
#: `TimesNewRomanPS-ItalicMT` (esse já pelo extenso).
_ITALICO_NO_NOME = re.compile(r"(italic|oblique|kursiv|[-_,](bold|semibold|medium)?it(mt)?$)")


def _e_italico(nome: str, flags: int) -> bool:
    """O span é itálico pela bandeira (`TEXT_FONT_ITALIC`, 2) ou pelo nome
    (PD-06). O molde é o `_e_negrito`: onde o compositor não ligou a bandeira,
    o nome da fonte é o que ele escolheu."""
    base = _SUBCONJUNTO.sub("", str(nome or "")).lower()
    return bool(flags & 2) or bool(_ITALICO_NO_NOME.search(base))


def _glifos(page: fitz.Page, flags: int = FLAGS_DO_TEXTO) -> List[_Glifo]:
    """Todo glifo horizontal e de corpo legível da página, na ordem do MuPDF.

    `flags` é o do `rawdict`; a verdade do corpus por construção (ME-02a do motor de estrutura) pede a
    ligadura como a fonte a compõe, com o `TEXT_PRESERVE_LIGATURES` a mais."""
    saida: List[_Glifo] = []
    #: O glifo sem Unicode que o nome resolve (`_pela_origem`), montado na
    #: primeira vez que aparece um — quase toda página não tem nenhum.
    pelo_nome: Optional[Dict[Tuple[float, float], str]] = None
    bruto = page.get_text("rawdict", flags=flags)
    for b, bloco in enumerate(bruto.get("blocks", ())):
        if bloco.get("type", 0) != 0:
            continue
        for k, linha in enumerate(bloco.get("lines", ())):
            direcao = linha.get("dir") or (1.0, 0.0)
            if abs(float(direcao[1])) > 0.1:
                continue
            for span in linha.get("spans", ()):
                tamanho = float(span.get("size") or 0.0)
                if tamanho < TAMANHO_MINIMO:
                    continue
                fonte = str(span.get("font") or "")
                xadrez = _de_xadrez(fonte)
                negrito = _e_negrito(fonte, int(span.get("flags") or 0))
                # A fonte de xadrez não diz se o lance é itálico, como não diz
                # se é negrito — `_montar` a faz herdar dos vizinhos.
                italico = _e_italico(fonte, int(span.get("flags") or 0))
                for ch in span.get("chars", ()):
                    c = ch.get("c") or ""
                    if not c:
                        continue
                    if xadrez:
                        c = _sem_simbolo(c)
                    x0, y0, x1, y1 = (float(v) for v in ch["bbox"])
                    origem = ch.get("origin") or (x0, y1)
                    if c == "\ufffd" and not xadrez:
                        if pelo_nome is None:
                            pelo_nome = _pela_origem(page)
                        # `fi` inteiro no lugar do glifo: `_montar` escreve
                        # caractere a caractere o que `_caractere` devolve.
                        c = pelo_nome.get((round(float(origem[0]), 1),
                                           round(float(origem[1]), 1)), c)
                    saida.append(_Glifo(c, x0, y0, x1, y1, float(origem[1]),
                                        tamanho, fonte, negrito, (b, k), italico))
    return saida


# ----------------------------------------------------------------------
# Cabeçalho e legenda do diagrama
# ----------------------------------------------------------------------


# ----------------------------------------------------------------------
# A página inteira
# ----------------------------------------------------------------------

def extrair_pagina(page: fitz.Page, *, numero: Optional[int] = None,
                   dpi: int = 300, dpi_figura: int = DPI_FIGURA,
                   idioma: str = "en", lex=None, diagramas: str = "render",
                   coordenadas=False,
                   fonte: str = render_diagrama.FONTE_PADRAO,
                   lado_do_diagrama: int = render_diagrama.LADO_PADRAO,
                   moldura=render_diagrama.MOLDURA_PADRAO,
                   cantos: str = render_diagrama.CANTO_PADRAO,
                   leitura_candidata: bool = False
                   ) -> "PaginaExtraida":
    """
    Uma página do PDF vira parágrafos e figuras, **lendo a camada**.

    As medidas saem em pixels a `dpi`, como as do OCR — `Paragrafo.topo`/`pe`,
    `Figura.caixa`, `PaginaExtraida.altura` —, e é isso que deixa o
    `retirar_cabecalhos`, a fila de revisão e o PDF pesquisável tratarem as
    duas páginas do mesmo jeito. Quem chama decide se a camada merece ser lida
    (`avaliar_pagina`); esta função lê o que houver.

    Os argumentos de diagrama são os de `livro.extrair_pagina`, e querem dizer o
    mesmo — `diagramas="recorte"` tira o tabuleiro do próprio PDF em vez de
    desenhá-lo, e o FEN vai junto; `idioma` decide a letra do lado a jogar
    (`MARCAS_DO_LADO`) e `lex` o hífen de fim de linha (`_juntar`).
    """
    if diagramas not in MODOS_DE_DIAGRAMA:
        raise ValueError(f"modo de diagrama inválido: {diagramas!r} "
                         f"(use um de {MODOS_DE_DIAGRAMA})")
    if coordenadas not in (True, False, COMO_NO_LIVRO):
        raise ValueError(f"coordenadas inválidas: {coordenadas!r} "
                         f"(use True, False ou {COMO_NO_LIVRO!r})")
    numero = page.number if numero is None else numero
    o = _Opcoes(dpi, dpi_figura, diagramas, coordenadas, fonte, lado_do_diagrama,
                moldura, cantos, idioma_normalizado(idioma) or "en", lex, leitura_candidata)

    glifos = _glifos(page)
    tabuleiros, pedacos, soltos = _tabuleiros(glifos)
    consumidos = {id(g) for t in tabuleiros for g in t.glifos}
    consumidos |= {id(g) for p in pedacos for g in p}
    # Do glifo de diagrama solto, só a peça fica no texto — é a figurina que o
    # livro compôs na fonte do diagrama. A casa vazia, a marca e o pedaço de
    # moldura soltos não dizem nada em prosa, e sairiam `*`, `+` ou `x` no meio
    # da frase.
    consumidos |= {id(g) for g in soltos if not _peca_solta(g) and not _solto_e_texto(g)}
    restantes = [g for g in glifos if id(g) not in consumidos]

    # Os rótulos saem do texto, e dizem a orientação de cada tabuleiro.
    linhas_do_mupdf: Dict[Tuple[int, int], List[_Glifo]] = collections.defaultdict(list)
    for g in restantes:
        linhas_do_mupdf[g.linha].append(g)
    orientacoes: List[Optional[str]] = []
    rotulados: List[bool] = []
    for tabuleiro in tabuleiros:
        usados, pelos_rotulos = _rotulos(tabuleiro, restantes, linhas_do_mupdf)
        consumidos |= {id(g) for g in usados}
        orientacoes.append(tabuleiro.orientacao_da_moldura or pelos_rotulos)
        rotulados.append(bool(usados) or tabuleiro.orientacao_da_moldura is not None)
    texto = [g for g in restantes if id(g) not in consumidos]
    colunas = _colunas_dos_glifos(texto, o.escala)
    linhas = _linhas(texto, colunas, o.escala)

    area = abs(page.rect) or 1.0
    imagens = []
    for info in page.get_image_info():
        caixa = fitz.Rect(info.get("bbox") or (0, 0, 0, 0)) & page.rect
        if abs(caixa) >= AREA_MINIMA_DE_IMAGEM * area:
            imagens.append(caixa)

    for linha in linhas:
        linha.coluna = _coluna_de(linha.cx * o.escala, colunas)
    m = _metricas(linhas)

    # A ordem de leitura: coluna por coluna, de cima para baixo — a mesma do
    # OCR. O que não é linha entra pela coluna do centro dele.
    elementos: List[Tuple[int, float, int, object]] = []
    #: A caixa de cada elemento, para achar o que atravessa as colunas e o que
    #: está solto na margem.
    caixas: Dict[int, Tuple[float, float, float, float]] = {}
    for linha in linhas:
        elementos.append((linha.coluna, linha.y0, 1, linha))
        caixas[id(linha)] = (linha.x0, linha.y0, linha.x1, linha.y1)

    def coluna_de(x0: float, x1: float) -> int:
        return _coluna_de((x0 + x1) / 2 * o.escala, colunas)

    for i, tabuleiro in enumerate(tabuleiros):
        x0, y0, x1, y1 = tabuleiro.caixa
        elementos.append((coluna_de(x0, x1), y0, 0, ("t", i, tabuleiro)))
        caixas[id(elementos[-1][3])] = (x0, y0, x1, y1)
    for i, pedaco in enumerate(pedacos):
        x0, x1 = min(g.x0 for g in pedaco), max(g.x1 for g in pedaco)
        y0, y1 = min(g.y0 for g in pedaco), max(g.y1 for g in pedaco)
        elementos.append((coluna_de(x0, x1), y0, 0, ("p", i, None)))
        caixas[id(elementos[-1][3])] = (x0, y0, x1, y1)
    for i, caixa in enumerate(imagens):
        # A imagem entra pelo **meio** da altura, e não pelo topo: a foto do
        # autor ao lado do título da p. 12 começa um ponto abaixo da primeira
        # linha dele, e pelo topo partia o título em dois.
        elementos.append((coluna_de(caixa.x0, caixa.x1), (caixa.y0 + caixa.y1) / 2, 0,
                          ("i", i, None)))
        caixas[id(elementos[-1][3])] = (caixa.x0, caixa.y0, caixa.x1, caixa.y1)
    faixa = _faixas(elementos, caixas, colunas, o.escala, page.rect.height)
    elementos.sort(key=lambda e: (faixa[id(e[3])], e[0], e[1], e[2]))
    fluxo = [e[3] for e in elementos]

    # Primeiro, de cada tabuleiro, o cabeçalho de cima e a legenda de baixo —
    # antes de montar qualquer bloco, porque a legenda é quem diz o lado.
    cabecalhos: Dict[int, List[_Linha]] = {}
    legendas: Dict[int, List[_Linha]] = {}
    tomadas: set = set()
    for posicao, item in enumerate(fluxo):
        if isinstance(item, tuple) and item[0] == "t":
            i = item[1]
            coluna = elementos[posicao][0]
            vizinhos = [t for t in tabuleiros if _lado_a_lado(t, tabuleiros[i])]
            # Os de baixo, na mesma faixa horizontal: o cabeçalho deles não é
            # legenda deste (`_legenda`).
            x0, _y0, x1, fundo = tabuleiros[i].caixa
            seguintes = [t for t in tabuleiros if t is not tabuleiros[i]
                         and t.caixa[1] >= fundo
                         and min(x1, t.caixa[2]) - max(x0, t.caixa[0]) > 0]
            cabecalhos[i] = _cabecalho(fluxo, posicao, coluna, tabuleiros[i], tomadas,
                                       vizinhos)
            tomadas |= {id(linha) for linha in cabecalhos[i]}
            legendas[i] = _legenda(fluxo, posicao, coluna, tabuleiros[i], tomadas,
                                   o.idioma, vizinhos, seguintes)
            tomadas |= {id(linha) for linha in legendas[i]}

    blocos: List[object] = []
    corrente: List[_Linha] = []
    #: As imagens que esperam o parágrafo em curso acabar (ver abaixo).
    pendentes: List[Figura] = []
    diagramas = 0

    def despejar() -> None:
        nonlocal corrente
        if corrente:
            blocos.extend(_paragrafos(corrente, m, o.escala, o.lex))
            corrente = []
        blocos.extend(pendentes)
        pendentes.clear()

    for item in fluxo:
        if isinstance(item, _Linha):
            if id(item) in tomadas:
                continue
            if pendentes and corrente and _abre_paragrafo(item, corrente[-1], m):
                despejar()
            corrente.append(item)
            continue
        tipo, i, _tabuleiro = item
        if tipo == "i":
            # **A imagem espera o parágrafo acabar**, e o tabuleiro não: a foto
            # que o livro põe ao lado do texto (a do autor, na p. 12) tem
            # linhas de um mesmo parágrafo acima e abaixo do meio dela, e entrar
            # ali o partia em dois. O tabuleiro ocupa a coluna — não há texto do
            # lado dele para esperar.
            figura = _figura_da_imagem(page, imagens[i], o)
            if figura.origem != "pagina":
                diagramas += 1
            pendentes.append(figura)
            if not corrente:
                despejar()
            continue
        despejar()
        if tipo == "t":
            diagramas += 1
            cabecalho = " ".join(linha.texto for linha in cabecalhos[i])
            legenda = " ".join(linha.texto for linha in legendas[i])
            if cabecalho:
                blocos.append(Paragrafo(cabecalho, titulo=True))
            blocos.append(_figura_do_tabuleiro(
                page, tabuleiros[i], orientacao=orientacoes[i], rotulado=rotulados[i],
                lado=_lado(cabecalho, [linha.texto for linha in legendas[i]], o.idioma),
                o=o))
            if legenda:
                # Depois da figura, e sem ser título — é onde ela está impressa
                # e o que ela é, como a legenda do OCR (`livro.extrair_pagina`).
                blocos.append(Paragrafo(legenda))
        else:
            diagramas += 1
            blocos.append(_figura_de_pedaco(page, pedacos[i], o))
    despejar()

    resultado = PaginaExtraida(
        numero=numero, blocos=blocos, diagramas=diagramas,
        colunas=max(1, len(colunas)), altura=int(round(page.rect.height * o.escala)),
        largura=int(round(page.rect.width * o.escala)), dpi=int(dpi),
        leitura=LEITURA_CAMADA)
    resultado.caracteres = sum(
        len(b.texto) for b in blocos if isinstance(b, Paragrafo))
    resultado.diagramas_desenhados = sum(
        1 for b in blocos if isinstance(b, Figura) and b.origem == "render")
    return resultado


def juntar_entre_paginas(paginas: Sequence["PaginaExtraida"], *, lex=None) -> int:
    """
    O parágrafo que a paginação partiu volta a ser um só, na página onde começa.

    `here is a game by Dutch GM Reinderman, who clearly` fecha a p. 8 do Odds &
    Ends e a frase continua no alto da p. 9; no EPUB, página por página, ela
    saía em dois parágrafos, o segundo começando em minúscula. Junta quando o
    último bloco de uma página é um parágrafo sem pontuação de fim e o
    primeiro da seguinte começa em minúscula — nenhum dos dois título, as
    páginas seguidas. A palavra partida por hífen no fim da página fica como
    está: sem o dicionário, juntar `well-` com `known` ou tirar o hífen de
    `counter-` seria chute. Vale para a camada e para o OCR, que montam o
    mesmo `Paragrafo`. Devolve quantos parágrafos voltaram.

    Com `lex`, a página lida da imagem só continua a anterior com a prova de
    `_continua_de_verdade`; sem ele, vale a régua da letra.
    """
    juntados = 0
    for atual, seguinte in zip(paginas, paginas[1:]):
        if seguinte.numero != atual.numero + 1 or not atual.blocos or not seguinte.blocos:
            continue
        if _com_falha(atual) or _com_falha(seguinte):
            continue
        antes, depois = atual.blocos[-1], seguinte.blocos[0]
        if not (isinstance(antes, Paragrafo) and isinstance(depois, Paragrafo)
                and not antes.titulo and not depois.titulo):
            continue
        fim, comeco = antes.texto.rstrip(), depois.texto.lstrip()
        if not fim or not comeco[:1].islower() or fim[-1] in ".!?:;-":
            continue
        if (lex is not None and getattr(seguinte, "leitura", LEITURA_IMAGEM) == LEITURA_IMAGEM
                and not _continua_de_verdade(antes, depois, lex)):
            continue
        # As marcas de `depois` contam do texto dele com o espaço da esquerda.
        deslocamento = len(fim) + 1 - (len(depois.texto) - len(comeco))
        antes.negrito = list(antes.negrito) + [(a + deslocamento, z + deslocamento)
                                               for a, z in depois.negrito]
        antes.italico = list(antes.italico) + [(a + deslocamento, z + deslocamento)
                                               for a, z in depois.italico]
        if antes.inicios and depois.inicios:
            antes.inicios = list(antes.inicios) + [i + deslocamento for i in depois.inicios]
            # O registro indexa o roteamento da **própria** página: o que vem da
            # seguinte não aponta linha nenhuma desta (RG-14, R-20).
            antes.registros = list(antes.registros) + [-1] * len(depois.registros)
        for nome in ("pesos", "lacunas"):
            a, b = getattr(antes, nome), getattr(depois, nome)
            if (a is not None and b is not None and len(a) == len(antes.texto)
                    and len(b) == len(depois.texto) and fim == antes.texto
                    and comeco == depois.texto):
                setattr(antes, nome, array("f", [*a, float("nan"), *b]))
            else:
                setattr(antes, nome, None)
        antes.texto = f"{fim} {comeco}"
        # Onde a página seguinte começa no texto juntado (M-19): a âncora de um lance depois daqui
        # é da página seguinte. Uma por parágrafo: a página que fica sem blocos não junta de novo.
        antes.juncoes = list(getattr(antes, "juncoes", None) or []) + [
            (len(fim) + 1, seguinte.numero, len(antes.texto))]
        seguinte.blocos = seguinte.blocos[1:]
        atual.caracteres += len(comeco) + 1
        seguinte.caracteres -= len(depois.texto)
        juntados += 1
    return juntados


def lados_pelos_lances(paginas: Sequence["PaginaExtraida"], *,
                       lado_do_diagrama: int = render_diagrama.LADO_PADRAO,
                       moldura=render_diagrama.MOLDURA_PADRAO,
                       cantos: str = render_diagrama.CANTO_PADRAO) -> int:
    """
    O lado a jogar dos diagramas que a página não disse, pelo lance antes deles.

    Passada de livro, e não de página: o diagrama que abre a p. 7 do Odds &
    Ends mostra a posição depois de `13.♕b3 0–0–0`, o último parágrafo da p. 6.
    Vale para os dois caminhos — a camada e o OCR — porque só pede o texto dos
    parágrafos e o FEN da figura (`lado_a_jogar.pelo_lance`, que confere o
    lance no tabuleiro). A figura cujo lado já foi lido (legenda, revisão) não
    muda; a sequência recomeça quando as páginas não são seguidas. Devolve
    quantos diagramas ganharam o lado.

    O parágrafo de lances mais próximo nem sempre leva ao diagrama: a p. 8
    abre com a posição depois de `24.♗e3`, e o último parágrafo da p. 7 é a
    variante `24.♔h1 ♖xg2 …`. Por isso os `PARAGRAFOS_DE_LANCE` mais recentes
    são tentados, do mais novo ao mais velho, e vale o primeiro cujo lance a
    posição confirma **e o texto de depois continua** (`pelo_lance` com o
    primeiro parágrafo de lances depois da figura). Sem lance depois, nada se
    diz: medido no Dvoretsky, o lance de um exemplo anterior conferia por
    coincidência num diagrama "White to move".
    """
    # Os blocos em sequência, partidos onde as páginas deixam de ser seguidas.
    trechos: List[List[object]] = []
    anterior: Optional[int] = None
    for pagina in paginas:
        # A página que não se leu pode ter o lance que faltava: a sequência
        # recomeça depois dela, como na página que não foi pedida.
        if anterior is None or pagina.numero != anterior + 1 or _com_falha(pagina):
            trechos.append([])
        anterior = None if _com_falha(pagina) else pagina.numero
        trechos[-1].extend(pagina.blocos)
    achados = 0
    for blocos in trechos:
        recentes: List[str] = []
        for posicao, bloco in enumerate(blocos):
            if isinstance(bloco, Paragrafo):
                if lado_jogar.tem_lance(bloco.texto):
                    recentes = (recentes + [bloco.texto])[-PARAGRAFOS_DE_LANCE:]
                continue
            if not (isinstance(bloco, Figura) and bloco.fen and recentes
                    and (bloco.lado_origem or "convencao") == "convencao"):
                continue
            seguinte = next((b.texto for b in blocos[posicao + 1:]
                             if isinstance(b, Paragrafo) and lado_jogar.tem_lance(b.texto)),
                            None)
            if seguinte is None:
                continue
            lado = next((achado for achado in (lado_jogar.pelo_lance(texto, bloco.fen, seguinte)
                                               for texto in reversed(recentes)) if achado),
                        None)
            if lado:
                trocar_lado(bloco, lado, lado_do_diagrama, moldura, cantos, origem="lance")
                achados += 1
    return achados


def passadas_de_livro(paginas: Sequence["PaginaExtraida"], *, idioma: str = "en",
                      lado_do_diagrama: int = render_diagrama.LADO_PADRAO,
                      moldura=render_diagrama.MOLDURA_PADRAO,
                      cantos: str = render_diagrama.CANTO_PADRAO, lex=None,
                      da_imagem: Optional[Callable] = None) -> None:
    """
    As passadas que só o livro inteiro responde, na ordem em que valem (RG-14, R-20).

    **Um lugar só, para os dois caminhos** — `extrair`, aqui, e `livro.extrair`. Até a
    RG-14 cada um tinha a sua lista, e `juntar_entre_paginas` e `lados_pelos_lances`,
    que servem aos dois, só rodavam no caminho sem OCR.

    1. a legenda que a paginação separou volta ao diagrama (`ligar_legendas`), antes de
       qualquer passada de cabeçalho — `16-2` no alto da página tem a forma de um;
    2. a mobília da camada sai pela régua do vão (`retirar_mobilia`); as duas só olham
       as páginas da camada;
    3. `da_imagem(paginas)`, as passadas de quem leu a imagem (cabeçalhos, coladas,
       negrito), que medem o caractere e moram em `core/livro.py`;
    4. por fim o parágrafo partido entre páginas e o lado pelos lances: já sem o
       cabeçalho entre o fim de uma página e o começo da outra, e com o negrito de cada
       página marcado. A página da imagem só se junta com a prova de `lex`.
    """
    ligar_legendas(paginas, idioma=idioma, lado_do_diagrama=lado_do_diagrama,
                   moldura=moldura, cantos=cantos)
    retirar_mobilia(paginas)
    if da_imagem is not None:
        da_imagem(paginas)
    juntar_entre_paginas(paginas, lex=lex)
    lados_pelos_lances(paginas, lado_do_diagrama=lado_do_diagrama, moldura=moldura,
                       cantos=cantos)


# ----------------------------------------------------------------------
# O idioma pela camada de texto (F109). Morava em `core/livro.py`, que o
# reexporta; é a camada que responde, e por isso mora aqui (PD-22).
# ----------------------------------------------------------------------

#: Palavras que só um dos dois idiomas escreve, para `idioma_do_pdf`.
#:
#: Curtas e frequentes, e **nenhuma dos dois lados**: `a` e `as` são artigo em
#: português e palavra comum em inglês, e ficaram de fora por isso. Bastam
#: porque a pergunta é grosseira — o livro é de um idioma só, e o texto de
#: quarenta páginas responde por centenas de ocorrências.
PALAVRAS_DE_IDIOMA = {
    "en": frozenset("the and of to is with that this white black it on by "
                    "after not for".split()),
    "pt": frozenset("de que o e os com não para um uma das dos mais também "
                    "ou brancas pretas".split()),
}

#: Ocorrências abaixo das quais `idioma_do_pdf` não responde.
OCORRENCIAS_DE_IDIOMA = 50

#: Quantas vezes o idioma vencedor tem de bater o outro.
VANTAGEM_DE_IDIOMA = 3.0

def idioma_do_pdf(caminho: str, paginas: int = 40) -> Optional[str]:
    """
    `"en"`, `"pt"`, ou `None` quando a camada de texto do PDF não diz (F109).

    **Lê a camada de texto, e não a imagem**, porque é barato e porque está lá
    em 72% das páginas do corpus (F110). Onde não está — o Seirawan e o
    Razuvaev, que são digitalizações de verdade — sai `None`, e quem chama
    pergunta ao usuário. Nunca chuta: o idioma liga a máscara de alfabeto
    (`core.alfabeto`), e a máscara errada apaga o `ç` de um livro inteiro.

    As páginas são espalhadas pelo livro, e não as primeiras: as primeiras são
    o frontispício e o sumário, que num livro traduzido ainda trazem o nome
    original.
    """
    doc = fitz.open(caminho)
    try:
        total = len(doc)
        passo = max(1, total // max(1, paginas))
        conta: "collections.Counter" = collections.Counter()
        for numero in range(0, total, passo):
            texto = doc[numero].get_text().lower()
            for palavra in re.findall(r"[a-záàâãéêíóôõúüç]+", texto):
                for idioma, lista in PALAVRAS_DE_IDIOMA.items():
                    if palavra in lista:
                        conta[idioma] += 1
    finally:
        doc.close()
    if sum(conta.values()) < OCORRENCIAS_DE_IDIOMA:
        return None
    # Um PDF escaneado pode não ter nenhuma palavra reconhecível. Ainda assim
    # a detecção precisa devolver ``None`` para que a UI pergunte o idioma,
    # em vez de tentar desempacotar uma lista curta e levantar IndexError.
    (primeiro, n1), (_segundo, n2) = (
        conta.most_common(2) + [("", 0), ("", 0)]
    )[:2]
    return primeiro if n1 >= VANTAGEM_DE_IDIOMA * max(1, n2) else None


def paginas_pedidas(total: int, paginas: Optional[Sequence[int]]) -> List[int]:
    """Os índices a ler — todos, se `paginas` é `None`. O índice fora do livro levanta
    `ValueError` aqui, antes da primeira página (RG-16, R-25): o grande levantava no meio,
    depois de lidas as outras, e o negativo lia do fim, calado."""
    if paginas is None:
        return list(range(total))
    numeros = [int(n) for n in paginas]
    fora = [n for n in numeros if not 0 <= n < total]
    if fora:
        raise ValueError(f"página fora do livro, que tem {total}: "
                         f"{', '.join(str(n + 1) for n in fora[:5])}")
    return numeros


def avaliar_com_guarda(page, *, numero: int, produtor: str) -> Veredito:
    """`avaliar_pagina`, com a página que levanta recusada: ela vai ao OCR, e não derruba
    o livro (RG-14, R-20)."""
    try:
        return avaliar_pagina(page, numero=numero, produtor=produtor)
    except Cancelled:
        raise
    except Exception as erro:  # noqa: BLE001 — a página vai ao OCR, e não o livro
        log.warning("Página %d: a régua da camada falhou (%s: %s); vai ao OCR.",
                    numero + 1, type(erro).__name__, erro)
        return Veredito(numero, False, f"a régua da camada falhou: {erro}")


def extrair(caminho: str, paginas: Optional[Sequence[int]] = None, *,
            dpi: int = 300, dpi_figura: int = DPI_FIGURA,
            idioma: Optional[str] = None, lex=None, diagramas: str = "render",
            coordenadas=False,
            fonte: str = render_diagrama.FONTE_PADRAO,
            lado_do_diagrama: int = render_diagrama.LADO_PADRAO,
            moldura=render_diagrama.MOLDURA_PADRAO,
            cantos: str = render_diagrama.CANTO_PADRAO,
            forcar: bool = False,
            progress_callback: Optional[Callable[[int, int], None]] = None,
            leitura_candidata: bool = False
            ) -> Extracao:
    """
    O texto e os diagramas do PDF, **sem OCR**: as páginas que a régua aceita.

    É a porta de quem quer o livro nascido digital e não tem — ou não quer
    carregar — o modelo de glifos e o Tesseract. A página recusada não sai
    vazia e calada: ela fica em `Extracao.recusadas`, com o motivo, para quem
    chama mandá-la ao OCR (`livro.extrair(..., camada="auto")` faz as duas
    coisas de uma vez). `forcar=True` lê da camada toda página que tem texto,
    inclusive a que a régua recusou — é a mão do usuário sobre a régua.

    `idioma` `None` pergunta ao PDF (`idioma_do_pdf`), e cai no inglês.
    """
    if not os.path.exists(caminho):
        raise FileNotFoundError(f"Arquivo não encontrado: {caminho}")
    if idioma is None:
        idioma = idioma_do_pdf(caminho) or "en"
    lidas: List[PaginaExtraida] = []
    vereditos: List[Veredito] = []
    with fitz.open(caminho) as doc:
        carimbo = produtor(doc)
        numeros = paginas_pedidas(len(doc), paginas)
        for i, numero in enumerate(numeros):
            if progress_callback:
                progress_callback(i, len(numeros))
            page = doc[numero]
            veredito = avaliar_com_guarda(page, numero=numero, produtor=carimbo)
            if veredito.aceita or (forcar and veredito.tem_texto):
                try:
                    lidas.append(extrair_pagina(
                        page, numero=numero, dpi=dpi, dpi_figura=dpi_figura,
                        idioma=idioma, lex=lex, diagramas=diagramas,
                        coordenadas=coordenadas, fonte=fonte,
                        lado_do_diagrama=lado_do_diagrama, moldura=moldura,
                        cantos=cantos, leitura_candidata=leitura_candidata))
                except Cancelled:
                    raise
                except Exception as erro:  # noqa: BLE001 — a página vai ao OCR, e não o livro
                    # Uma página que a camada não monta não derruba o livro: ela
                    # sai recusada, com o motivo, e quem chama a manda ao OCR.
                    log.warning("Página %d: a leitura da camada falhou (%s: %s); vai ao OCR.",
                                numero + 1, type(erro).__name__, erro)
                    veredito = Veredito(numero, False, f"a leitura da camada falhou: {erro}",
                                        veredito.caracteres, veredito.fontes,
                                        veredito.tipografica)
            vereditos.append(veredito)
        if progress_callback:
            progress_callback(len(numeros), len(numeros))
    passadas_de_livro(lidas, idioma=idioma, lado_do_diagrama=lado_do_diagrama,
                      moldura=moldura, cantos=cantos)
    return Extracao(lidas, vereditos)


def contar_leituras(paginas: Iterable["PaginaExtraida"]) -> Dict[str, int]:
    """`{"camada": n, "imagem": m}` — quantas páginas vieram de cada caminho."""
    conta = collections.Counter(getattr(p, "leitura", LEITURA_IMAGEM) or LEITURA_IMAGEM
                                for p in paginas)
    return {LEITURA_CAMADA: conta.get(LEITURA_CAMADA, 0),
            LEITURA_IMAGEM: conta.get(LEITURA_IMAGEM, 0)}
