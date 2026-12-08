"""O corpus por construção: a página de um PDF nascido digital, degradada em níveis fixos e lida pelo
OCR de produção, contra a verdade da camada (ME-02a do motor de estrutura: M-03, M-09, M-69).

**Por que existe.** O corpus real são 4 páginas com referência humana: decide se uma mudança piora,
mas não tem tamanho para dizer se ela melhora. O Dvoretsky, aceito inteiro pela camada, tem a verdade
de cada caractere no próprio PDF; rasterizado e degradado como um livro digitalizado, vira centenas de
páginas com gabarito. Este módulo é a parte sem Tk e sem medida da régua:

- os **níveis** da M-03 (`NIVEIS`, `degradar`): giro → desfoque → ruído → trama → binarização → JPEG,
  em Pillow e com o gerador PCG64 semeado pelo SHA-256 de (semente, página, nível) — nunca `hash()`,
  que muda de um processo a outro — e a afim do giro, que leva as caixas da verdade junto;
- a **verdade da camada** (`verdade_da_pagina`): as linhas da `rawdict`, montadas pelo `pdf_nativo`
  com o mapa de cada fonte (`EQUIVALENTES`, as figurinas), **sem** desfazer a ligadura nem passar o
  NFKC — o que a fonte prova, e nunca a função do parágrafo (`CAMPOS_PROVADOS`); a página com glifo
  fora do mapa sai, com o motivo;
- o **casamento** das linhas lidas com as da verdade (`casar`): húngaro pelo IoU ≥ 0,5, com o 1:n
  quando a união das lidas passa de 0,5; o que sobra vai aos baldes `sem_linha` e `linha_espuria`;
- o **depósito de predições** (`Deposito`, M-69): a leitura de uma imagem degradada guardada pela
  chave (SHA da imagem, versões, hash dos arquivos da leitura), e a medida que para quando a imagem
  regenerada não tem o SHA do manifesto;
- a **trava das versões** (`conferir_versoes`): as imagens só saem iguais com as versões do
  `constraints.txt`.

As medidas (`scripts/medidas/medir_por_construcao.py`, `medir_simbolos.py`) importam daqui; a
produção não importa este módulo.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageFilter

from core.escrita_atomica import gravar_atomico
from core.log import logger

log = logger(__name__)

#: A resolução da página limpa, a mesma do `livro.extrair` (`dpi=300`).
DPI = 300


# ----------------------------------------------------------------------
# Os níveis (M-03)
# ----------------------------------------------------------------------

@dataclass(frozen=True)
class Nivel:
    """Um ponto da tabela fechada da M-03. A ordem dos passos é fixa (`degradar`)."""

    nome: str
    #: Graus; o sentido sai da semente.
    giro: float = 0.0
    #: O desvio do desfoque gaussiano, em pixels a 300 dpi.
    sigma: float = 0.0
    #: O desvio do ruído gaussiano, em níveis de 0 a 255 (6/255 da M-03 é 6).
    ruido: float = 0.0
    #: A trama AM de 133 lpi a 45°, com 15% de contraste, só onde a página tem tarja.
    trama: bool = False
    #: Otsu: o corpus real é de 1 bit.
    binarizar: bool = False
    #: Ganho ou perda de tinta de 1 px depois do Otsu, pela semente.
    tinta: bool = False
    #: A qualidade do JPEG, ou `None`.
    jpeg: Optional[int] = None
    #: O "nativo" (N4): reduzir a este dpi, Otsu, reampliar.
    nativo: Optional[int] = None


#: Os cinco níveis da M-03, com o N4 nos dois pontos (o Aagaard p30 a 150 dpi, a Nunn p237 a 134).
NIVEIS: Dict[str, Nivel] = {n.nome: n for n in (
    Nivel("N0"),
    Nivel("N1", sigma=0.5, binarizar=True, jpeg=85),
    Nivel("N2", giro=1.0, sigma=1.0, ruido=6.0, binarizar=True, tinta=True, jpeg=70),
    Nivel("N3", giro=2.0, sigma=1.5, ruido=10.0, trama=True, binarizar=True, tinta=True, jpeg=50),
    Nivel("N4_150", nativo=150, binarizar=True, jpeg=85),
    Nivel("N4_134", nativo=134, binarizar=True, jpeg=85),
)}

#: A trama: 133 linhas por polegada, a 45°, com 15% de contraste.
LPI_DA_TRAMA = 133
ANGULO_DA_TRAMA = 45.0
CONTRASTE_DA_TRAMA = 0.15


def semente_de(semente: int, pagina: object, nivel: str) -> int:
    """A semente do gerador de uma página num nível: o SHA-256, nunca o `hash()` do processo."""
    texto = f"{int(semente)}|{pagina}|{nivel}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(texto).digest()[:8], "big")


def gerador(semente: int, pagina: object, nivel: str) -> np.random.Generator:
    return np.random.Generator(np.random.PCG64(semente_de(semente, pagina, nivel)))


def limiar_de_otsu(cinza: np.ndarray) -> int:
    """O limiar de Otsu de uma imagem de 8 bits (o maior entre os empates)."""
    hist = np.bincount(cinza.ravel(), minlength=256).astype(np.float64)
    total = hist.sum()
    if total == 0:
        return 128
    pesos = np.cumsum(hist)
    somas = np.cumsum(hist * np.arange(256))
    media_total = somas[-1]
    w0 = pesos
    w1 = total - pesos
    with np.errstate(divide="ignore", invalid="ignore"):
        m0 = somas / w0
        m1 = (media_total - somas) / w1
        entre = w0 * w1 * (m0 - m1) ** 2
    entre = np.nan_to_num(entre, nan=-1.0)
    return int(np.flatnonzero(entre == entre.max())[-1])


def _binarizar(img: Image.Image) -> Image.Image:
    cinza = np.asarray(img, dtype=np.uint8)
    t = limiar_de_otsu(cinza)
    return Image.fromarray(np.where(cinza > t, 255, 0).astype(np.uint8), "L")


def _jpeg(img: Image.Image, qualidade: int) -> Image.Image:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=int(qualidade))
    buf.seek(0)
    return Image.open(buf).convert("L")


def afim_do_giro(graus: float, largura: int, altura: int) -> np.ndarray:
    """A afim 2×3 que leva um ponto da página limpa ao da girada pelo `Image.rotate` do Pillow.

    O Pillow gira no sentido anti-horário para o ângulo positivo, em volta do centro, e a imagem tem
    o y para baixo: o ponto à direita do centro sobe."""
    t = math.radians(graus)
    cx, cy = largura / 2.0, altura / 2.0
    c, s = math.cos(t), math.sin(t)
    return np.array([[c, s, cx - c * cx - s * cy],
                     [-s, c, cy + s * cx - c * cy]], dtype=np.float64)


def aplicar_afim(afim: np.ndarray, caixa: Sequence[float]) -> Tuple[float, float, float, float]:
    """A caixa `(x0, y0, x1, y1)` levada pela afim: a caixa alinhada que cobre os quatro cantos."""
    x0, y0, x1, y1 = (float(v) for v in caixa)
    cantos = np.array([[x0, y0, 1.0], [x1, y0, 1.0], [x0, y1, 1.0], [x1, y1, 1.0]])
    levados = cantos @ afim.T
    return (float(levados[:, 0].min()), float(levados[:, 1].min()),
            float(levados[:, 0].max()), float(levados[:, 1].max()))


def _trama(cinza: np.ndarray, mascara: np.ndarray) -> np.ndarray:
    """A trama AM de 133 lpi a 45° nos pixels da máscara: pontos escuros de 15% de contraste."""
    saida = cinza.copy()
    ys, xs = np.nonzero(mascara)
    if not len(ys):
        return saida
    periodo = DPI / LPI_DA_TRAMA
    a = math.radians(ANGULO_DA_TRAMA)
    # Só a caixa da máscara: a página inteira custava 4 s por imagem.
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float64)
    u = xx * math.cos(a) + yy * math.sin(a)
    v = -xx * math.sin(a) + yy * math.cos(a)
    pontos = (1.0 + np.cos(2 * math.pi * u / periodo) * np.cos(2 * math.pi * v / periodo)) / 2.0
    recorte = saida[y0:y1, x0:x1].astype(np.float64)
    dentro = mascara[y0:y1, x0:x1]
    recorte[dentro] -= CONTRASTE_DA_TRAMA * 255.0 * pontos[dentro]
    saida[y0:y1, x0:x1] = np.clip(np.rint(recorte), 0, 255).astype(np.uint8)
    return saida


def giro_do_nivel(nivel: str, semente: int, pagina: object) -> float:
    """O giro, em graus com sinal, que `degradar` aplica: o primeiro número do gerador da página."""
    n = NIVEIS[nivel]
    if n.nativo or not n.giro:
        return 0.0
    rng = gerador(semente, pagina, nivel)
    return n.giro * (1.0 if rng.integers(0, 2) else -1.0)


def afim_do_nivel(nivel: str, semente: int, pagina: object, forma: Tuple[int, int]) -> np.ndarray:
    """A afim que `degradar` devolveria, sem degradar: para levar a verdade sem regerar a imagem."""
    graus = giro_do_nivel(nivel, semente, pagina)
    if not graus:
        return np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    return afim_do_giro(graus, forma[1], forma[0])


def degradar(cinza: np.ndarray, nivel: str, semente: int, pagina: object, *,
             mascara_da_trama: Optional[np.ndarray] = None) -> Tuple[np.ndarray, np.ndarray]:
    """A página limpa (8 bits, 300 dpi) degradada no `nivel`, e a afim que leva as caixas junto.

    A ordem é a da M-03: giro → desfoque → ruído → trama → binarização (com o ganho ou a perda de
    tinta) → JPEG; o N4 reduz, binariza e reamplia em vez dos quatro primeiros. A mesma
    (semente, página, nível) dá os mesmos bytes, com as versões do `constraints.txt`.
    """
    n = NIVEIS[nivel]
    rng = gerador(semente, pagina, nivel)
    altura, largura = cinza.shape
    afim = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    img = Image.fromarray(np.asarray(cinza, dtype=np.uint8), "L")
    if n.nativo:
        pequena = img.resize((max(1, round(largura * n.nativo / DPI)),
                              max(1, round(altura * n.nativo / DPI))), Image.Resampling.BOX)
        img = _binarizar(pequena).resize((largura, altura), Image.Resampling.BICUBIC)
    else:
        if n.giro:
            graus = n.giro * (1.0 if rng.integers(0, 2) else -1.0)
            img = img.rotate(graus, resample=Image.Resampling.BICUBIC, expand=False, fillcolor=255)
            afim = afim_do_giro(graus, largura, altura)
        if n.sigma:
            img = img.filter(ImageFilter.GaussianBlur(radius=n.sigma))
        if n.ruido:
            arr = np.asarray(img, dtype=np.float64) + rng.normal(0.0, n.ruido, size=(altura, largura))
            img = Image.fromarray(np.clip(np.rint(arr), 0, 255).astype(np.uint8), "L")
        if n.trama and mascara_da_trama is not None and mascara_da_trama.any():
            mascara = mascara_da_trama
            if n.giro:
                mascara = np.asarray(Image.fromarray(mascara.astype(np.uint8) * 255, "L").rotate(
                    graus, resample=Image.Resampling.NEAREST, expand=False, fillcolor=0)) > 0
            img = Image.fromarray(_trama(np.asarray(img, dtype=np.uint8), mascara), "L")
        if n.binarizar:
            img = _binarizar(img)
            if n.tinta:
                # A tinta é o escuro: o mínimo a espalha (ganho), o máximo a come (perda).
                img = img.filter(ImageFilter.MinFilter(3) if rng.integers(0, 2)
                                 else ImageFilter.MaxFilter(3))
    if n.jpeg:
        img = _jpeg(img, n.jpeg)
    return np.asarray(img, dtype=np.uint8).copy(), afim


def sha_da_imagem(img: np.ndarray) -> str:
    """O SHA-256 dos pixels e da forma: a identidade da imagem degradada no manifesto e no depósito."""
    h = hashlib.sha256(f"{img.shape[0]}x{img.shape[1]}|".encode("ascii"))
    h.update(np.ascontiguousarray(img, dtype=np.uint8).tobytes())
    return h.hexdigest()


def pagina_limpa(page, dpi: int = DPI) -> np.ndarray:
    """A página rasterizada em cinza, como o `livro` a rasteriza (`_pagina_cinza`)."""
    import fitz
    pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width).copy()


def mascara_da_trama(page, forma: Tuple[int, int], dpi: int = DPI) -> np.ndarray:
    """Onde a página tem tarja: os retângulos preenchidos de cinza (nem branco nem preto) do desenho.

    É onde o livro impresso teria a retícula; no resto da página a M-03 não põe trama."""
    altura, largura = forma
    mascara = np.zeros((altura, largura), dtype=bool)
    escala = dpi / 72.0
    for desenho in page.get_drawings():
        cor = desenho.get("fill")
        if cor is None:
            continue
        tom = float(np.mean(cor))
        if not 0.05 < tom < 0.95:
            continue
        r = desenho.get("rect")
        if r is None:
            continue
        x0, y0 = max(0, int(r.x0 * escala)), max(0, int(r.y0 * escala))
        x1, y1 = min(largura, int(math.ceil(r.x1 * escala))), min(altura, int(math.ceil(r.y1 * escala)))
        if x1 - x0 >= 4 and y1 - y0 >= 4:
            mascara[y0:y1, x0:x1] = True
    return mascara


def pagina_de_imagem(img: np.ndarray, dpi: int = DPI):
    """Um PDF de uma página com a imagem dela, no tamanho em que o `livro` a rasteriza 1:1.

    É o que o corpus real é: uma digitalização por página. A imagem vai em PNG (sem perda) — o JPEG
    do nível já está nos pixels."""
    import fitz
    altura, largura = img.shape
    doc = fitz.open()
    page = doc.new_page(width=largura * 72.0 / dpi, height=altura * 72.0 / dpi)
    buf = io.BytesIO()
    Image.fromarray(img, "L").save(buf, "PNG")
    page.insert_image(page.rect, stream=buf.getvalue())
    return doc


# ----------------------------------------------------------------------
# A verdade da camada (M-09)
# ----------------------------------------------------------------------

#: O que a verdade da camada diz: só o que a fonte prova. A função do parágrafo (título, legenda,
#: enunciado…) é regra do extrator, não glifo, e não é verdade (M-09).
CAMPOS_PROVADOS = frozenset({"texto", "caixa", "coluna", "glifos", "fen"})

#: As letras que uma fonte de figurina escreve como texto sem estarem no mapa dela: a de coluna e a
#: da captura. Outra letra fora do mapa é um glifo que o mapa não decifra; o algarismo, o espaço, a
#: pontuação e os traços (`–` do `+–` na `SemFig`) passam como texto, como no `pdf_nativo`.
_LETRAS_DA_FIGURINA = frozenset("abcdefghx")


class CampoNaoProvado(ValueError):
    """Pediu-se à verdade da camada um campo que a fonte não prova (M-09)."""


def exigir_campo_provado(campo: str) -> None:
    if campo not in CAMPOS_PROVADOS:
        raise CampoNaoProvado(f"a verdade da camada não prova {campo!r}: só {sorted(CAMPOS_PROVADOS)}")


@dataclass
class GlifoDaVerdade:
    """Um glifo da camada já pelo mapa da fonte, com a caixa em pixels da página limpa."""

    texto: str
    caixa: Tuple[float, float, float, float]


@dataclass
class LinhaDaVerdade:
    texto: str
    caixa: Tuple[float, float, float, float]
    coluna: int = 0
    glifos: List[GlifoDaVerdade] = field(default_factory=list)


@dataclass
class VerdadeDaPagina:
    """A verdade de uma página: as linhas de texto e o FEN dos diagramas compostos em fonte."""

    linhas: List[LinhaDaVerdade]
    fens: List[Tuple[str, Tuple[float, float, float, float]]] = field(default_factory=list)
    #: Por que a página sai do conjunto (`None` quando entra).
    fora: Optional[str] = None

    def levada(self, afim: np.ndarray) -> "VerdadeDaPagina":
        """A mesma verdade com as caixas levadas pela afim da degradação."""
        return VerdadeDaPagina(
            linhas=[LinhaDaVerdade(ln.texto, aplicar_afim(afim, ln.caixa), ln.coluna,
                                   [GlifoDaVerdade(g.texto, aplicar_afim(afim, g.caixa)) for g in ln.glifos])
                    for ln in self.linhas],
            fens=[(fen, aplicar_afim(afim, cx)) for fen, cx in self.fens], fora=self.fora)


def _fora_do_mapa(g) -> Optional[str]:
    """Por que o glifo não tem leitura provada, ou `None`."""
    from core import pdf_nativo

    codigo = ord(g.c[0]) if g.c else 0
    if g.c == "�":
        return "glifo sem Unicode (U+FFFD)"
    if 0xE000 <= codigo <= 0xF8FF:
        return f"glifo na área privada (U+{codigo:04X}, fonte {g.fonte})"
    mapa = pdf_nativo.mapa_de_figurina(g.fonte)
    if (mapa is not None and g.c not in mapa and g.c.isascii() and g.c.isalpha()
            and g.c not in _LETRAS_DA_FIGURINA):
        return f"glifo {g.c!r} fora do mapa da fonte {g.fonte}"
    if mapa is None and pdf_nativo.mapa_de_diagrama(g.fonte) is None and \
            pdf_nativo._fonte_de_xadrez_sem_mapa(g.fonte):
        return f"fonte de xadrez sem mapa ({g.fonte})"
    return None


def verdade_da_pagina(page, dpi: int = DPI) -> VerdadeDaPagina:
    """As linhas de texto da camada, como o `pdf_nativo` as monta, sem ligadura desfeita nem NFKC.

    Os tabuleiros compostos em fonte saem do texto (e o FEN deles vai à parte), como no
    `pdf_nativo.extrair_pagina`; os rótulos de casa também. As caixas vão a pixels a `dpi`.
    """
    import fitz
    from core import pdf_nativo

    escala = dpi / 72.0
    glifos = pdf_nativo._glifos(page, flags=pdf_nativo.FLAGS_DO_TEXTO | fitz.TEXT_PRESERVE_LIGATURES)
    for g in glifos:
        motivo = _fora_do_mapa(g)
        if motivo:
            return VerdadeDaPagina(linhas=[], fora=motivo)
    tabuleiros, pedacos, soltos = pdf_nativo._tabuleiros(glifos)
    consumidos = {id(g) for t in tabuleiros for g in t.glifos}
    consumidos |= {id(g) for p in pedacos for g in p}
    consumidos |= {id(g) for g in soltos
                   if not pdf_nativo._peca_solta(g) and not pdf_nativo._solto_e_texto(g)}
    restantes = [g for g in glifos if id(g) not in consumidos]
    por_linha: Dict[Tuple[int, int], list] = {}
    for g in restantes:
        por_linha.setdefault(g.linha, []).append(g)
    fens = []
    for tabuleiro in tabuleiros:
        usados, pelos_rotulos = pdf_nativo._rotulos(tabuleiro, restantes, por_linha)
        consumidos |= {id(g) for g in usados}
        orientacao = tabuleiro.orientacao_da_moldura or pelos_rotulos or "branca"
        x0, y0, x1, y1 = tabuleiro.caixa
        fens.append((pdf_nativo._posicao(tabuleiro.impresso, orientacao),
                     (x0 * escala, y0 * escala, x1 * escala, y1 * escala)))
    texto = [g for g in restantes if id(g) not in consumidos]
    colunas = pdf_nativo._colunas_dos_glifos(texto, escala)
    linhas = []
    for ln in pdf_nativo._linhas(texto, colunas, escala):
        if not ln.texto.strip():
            continue
        coluna = pdf_nativo._coluna_de(ln.cx * escala, colunas)
        caixa = (ln.x0 * escala, ln.y0 * escala, ln.x1 * escala, ln.y1 * escala)
        ordenados = sorted(ln.glifos, key=lambda o: o.x0)
        glifos_da_linha = []
        for i, g in enumerate(ordenados):
            if g.c.isspace():
                continue
            seguinte = ordenados[i + 1] if i + 1 < len(ordenados) else None
            glifos_da_linha.append(GlifoDaVerdade(
                pdf_nativo._caractere(g, seguinte),
                (g.x0 * escala, g.y0 * escala, g.x1 * escala, g.y1 * escala)))
        linhas.append(LinhaDaVerdade(ln.texto, caixa, coluna, glifos_da_linha))
    # A ordem de leitura, a mesma do OCR: coluna por coluna, de cima para baixo (o τ da M-09 é contra ela).
    linhas.sort(key=lambda ln: (ln.coluna, ln.caixa[1], ln.caixa[0]))
    return VerdadeDaPagina(linhas=linhas, fens=fens)


# ----------------------------------------------------------------------
# O casamento das linhas (M-09)
# ----------------------------------------------------------------------

IOU_MINIMO = 0.5


def iou(a: Sequence[float], b: Sequence[float]) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    area = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / area if area > 0 else 0.0


def uniao(caixas: Iterable[Sequence[float]]) -> Tuple[float, float, float, float]:
    caixas = list(caixas)
    return (min(c[0] for c in caixas), min(c[1] for c in caixas),
            max(c[2] for c in caixas), max(c[3] for c in caixas))


def hungaro(custo: np.ndarray) -> List[Tuple[int, int]]:
    """A atribuição de custo mínimo de uma matriz retangular (Kuhn–Munkres, O(n³)).

    Devolve os pares `(linha, coluna)`; com mais linhas que colunas (ou o contrário), as que sobram
    ficam sem par. Sem o `scipy`, que não é dependência do projeto."""
    custo = np.asarray(custo, dtype=np.float64)
    n_lin, n_col = custo.shape
    transposta = n_lin > n_col
    if transposta:
        custo = custo.T
        n_lin, n_col = n_col, n_lin
    if n_lin == 0:
        return []
    inf = float("inf")
    u = np.zeros(n_lin + 1)
    v = np.zeros(n_col + 1)
    p = np.zeros(n_col + 1, dtype=int)
    caminho = np.zeros(n_col + 1, dtype=int)
    for i in range(1, n_lin + 1):
        p[0] = i
        j0 = 0
        minv = np.full(n_col + 1, inf)
        usado = np.zeros(n_col + 1, dtype=bool)
        while True:
            usado[j0] = True
            i0 = p[j0]
            delta, j1 = inf, 0
            for j in range(1, n_col + 1):
                if not usado[j]:
                    atual = custo[i0 - 1, j - 1] - u[i0] - v[j]
                    if atual < minv[j]:
                        minv[j], caminho[j] = atual, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(n_col + 1):
                if usado[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = caminho[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    pares = [(int(p[j]) - 1, j - 1) for j in range(1, n_col + 1) if p[j] != 0]
    return [(b, a) for a, b in pares] if transposta else pares


@dataclass
class Casamento:
    """O par da verdade (um índice) com as lidas (um ou mais índices, na ordem da leitura)."""

    verdade: int
    lidas: List[int]


@dataclass
class ResultadoDoCasamento:
    pares: List[Casamento]
    sem_linha: List[int]
    linha_espuria: List[int]


def casar(verdade: Sequence[Sequence[float]], lidas: Sequence[Sequence[float]],
          minimo: float = IOU_MINIMO) -> ResultadoDoCasamento:
    """As linhas lidas casadas com as da verdade pelas caixas (M-09).

    Primeiro o húngaro sobre 1 − IoU, aceitando o par com IoU ≥ `minimo`. Depois o 1:n: a verdade
    que ficou sem par (ou com par) junta as lidas que sobraram e caem dentro dela, quando a união
    delas — com o par, se houver — passa de `minimo`. A verdade sem par vai ao `sem_linha`, a lida
    sem par ao `linha_espuria`; os dois ficam fora do CER."""
    nv, nl = len(verdade), len(lidas)
    custo = np.ones((nv, nl))
    for i, a in enumerate(verdade):
        for j, b in enumerate(lidas):
            custo[i, j] = 1.0 - iou(a, b)
    grupos: Dict[int, List[int]] = {}
    usadas = set()
    for i, j in hungaro(custo) if nv and nl else []:
        if 1.0 - custo[i, j] >= minimo:
            grupos[i] = [j]
            usadas.add(j)
    for i, a in enumerate(verdade):
        dentro = [j for j in range(nl) if j not in usadas and _contida(lidas[j], a)]
        if not dentro:
            continue
        candidatas = grupos.get(i, []) + dentro
        if iou(uniao(lidas[j] for j in candidatas), a) >= minimo and \
                iou(uniao(lidas[j] for j in candidatas), a) > (iou(lidas[grupos[i][0]], a) if i in grupos else 0):
            grupos[i] = sorted(candidatas, key=lambda j: (lidas[j][0], lidas[j][1]))
            usadas.update(dentro)
    pares = [Casamento(i, grupos[i]) for i in sorted(grupos)]
    return ResultadoDoCasamento(pares=pares,
                                sem_linha=[i for i in range(nv) if i not in grupos],
                                linha_espuria=[j for j in range(nl) if j not in usadas])


def _contida(menor: Sequence[float], maior: Sequence[float], fracao: float = 0.5) -> bool:
    """Metade ou mais da área de `menor` cai dentro de `maior`."""
    ix = max(0.0, min(menor[2], maior[2]) - max(menor[0], maior[0]))
    iy = max(0.0, min(menor[3], maior[3]) - max(menor[1], maior[1]))
    area = (menor[2] - menor[0]) * (menor[3] - menor[1])
    return area > 0 and ix * iy / area >= fracao


def tau_de_kendall(ordem: Sequence[int]) -> float:
    """O τ de Kendall entre a ordem lida e a ordem certa (0, 1, 2…): 1 é a mesma ordem."""
    n = len(ordem)
    if n < 2:
        return 1.0
    concordantes = discordantes = 0
    for i in range(n):
        for j in range(i + 1, n):
            if ordem[i] < ordem[j]:
                concordantes += 1
            elif ordem[i] > ordem[j]:
                discordantes += 1
    return (concordantes - discordantes) / (n * (n - 1) / 2)


# ----------------------------------------------------------------------
# A medida fim a fim (M-09 (c)) e os pares de confusão (L-09, o pareto)
# ----------------------------------------------------------------------

def texto_pelas_passadas(verdade: VerdadeDaPagina, idioma: str = "en") -> str:
    """O texto da página que a verdade daria se passasse pelas **mesmas** passadas da leitura.

    As linhas da verdade viram `Linha` e vão ao `_agrupar_em_paragrafos` do `livro`, na ordem da
    leitura, e a página ao `_confirmar_titulos`; o léxico fica de fora, como na régua. Sem isso, a
    medida fim a fim cobraria como erro de leitura o hífen que a passada junta e o parágrafo que ela
    monta (M-09 (c)).
    """
    from core import livro
    from core.pagina import PaginaExtraida

    linhas = [livro.Linha(topo=int(round(ln.caixa[1])), esquerda=int(round(ln.caixa[0])),
                          altura=max(1, int(round(ln.caixa[3] - ln.caixa[1]))), texto=ln.texto,
                          coluna=ln.coluna, dominio=livro._dominio_da_linha(ln.texto))
              for ln in verdade.linhas]
    pagina = PaginaExtraida(numero=0)
    pagina.blocos.extend(livro._agrupar_em_paragrafos(linhas, livro._metricas_por_coluna(linhas),
                                                      None, idioma))
    livro._confirmar_titulos(pagina)
    return pagina.texto


_FIGURINAS = frozenset("♔♕♖♗♘♙♚♛♜♝♞♟")


def classe_do_caractere(c: str) -> str:
    if c.isspace():
        return "espaço"
    if c in _FIGURINAS:
        return "figurina"
    if c.isdigit():
        return "algarismo"
    if c.isalpha():
        return "letra"
    if c in ".,;:!?'\"()[]-–—…/":
        return "pontuação"
    return "símbolo"


def pares_de_confusao(referencia: str, predicao: str) -> List[Tuple[str, str]]:
    """Os pares `(certo, lido)` do alinhamento por caractere, depois da tipografia normalizada.

    A troca de mesmo tamanho sai caractere a caractere; a de tamanhos diferentes sai como um par de
    trechos (`"rn" → "m"`); a inserção tem o certo vazio, e a exclusão, o lido vazio.
    """
    from difflib import SequenceMatcher

    from core.ocr_ab import normalizar_tipografia

    # O espaço em branco vira um espaço só, como o CER por tokens o trata: a quebra de linha da página
    # inteira contra o espaço do parágrafo é layout, não confusão.
    ref = " ".join(normalizar_tipografia(referencia).split())
    pred = " ".join(normalizar_tipografia(predicao).split())
    pares: List[Tuple[str, str]] = []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, ref, pred, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        a, b = ref[i1:i2], pred[j1:j2]
        if op == "replace" and len(a) == len(b):
            pares.extend(zip(a, b))
        else:
            pares.append((a, b))
    return pares


def causa_do_par(certo: str, lido: str) -> str:
    """A causa de um par de confusão, para o pareto: a classe do que se perdeu ou se trocou."""
    if not lido:
        return "falta " + ("espaço" if certo.isspace() else classe_do_caractere(certo[0]))
    if not certo:
        return "sobra " + ("espaço" if lido.isspace() else classe_do_caractere(lido[0]))
    if len(certo) != 1 or len(lido) != 1:
        return "segmentação (" + ("junta" if len(certo) > len(lido) else "parte") + ")"
    a, b = classe_do_caractere(certo), classe_do_caractere(lido)
    if a == b == "letra" and certo.lower() == lido.lower():
        return "caixa da letra"
    return a if a == b else f"{a} → {b}"


# ----------------------------------------------------------------------
# O depósito de predições (M-69)
# ----------------------------------------------------------------------

class ShaDivergente(RuntimeError):
    """A imagem regenerada pela semente não tem o SHA do manifesto: a medida para (M-69)."""


def conferir_sha(esperado: Optional[str], img: np.ndarray, rotulo: str = "") -> str:
    """O SHA da imagem; diverge do `esperado` (quando há um) e a medida para."""
    obtido = sha_da_imagem(img)
    if esperado and obtido != esperado:
        raise ShaDivergente(f"a imagem {rotulo} regenerada tem o SHA {obtido[:12]}…, o manifesto diz "
                            f"{esperado[:12]}…: a degradação mudou (versões? código?), e a medida para")
    return obtido


#: Os arquivos cuja mudança muda a leitura de uma imagem: o código do OCR e os pesos.
ARQUIVOS_DA_LEITURA = ("core/*.py", "core/services/*.py", "core/dados/*.pth", "core/dados/*.json")
#: O que fica de fora: este módulo é o medidor, não o leitor; a degradação que ele faz muda o SHA da
#: imagem, e a verdade não vai ao depósito.
FORA_DA_LEITURA = frozenset({"core/por_construcao.py"})


def hash_dos_arquivos_da_leitura(raiz: Optional[Path] = None,
                                 padroes: Sequence[str] = ARQUIVOS_DA_LEITURA) -> str:
    """O SHA-256 dos arquivos da leitura, pelo caminho relativo e pelos bytes, em ordem."""
    from config.paths import projeto_dir

    raiz = Path(raiz) if raiz is not None else projeto_dir()
    h = hashlib.sha256()
    for padrao in padroes:
        for arquivo in sorted(raiz.glob(padrao)):
            if arquivo.is_file() and arquivo.relative_to(raiz).as_posix() not in FORA_DA_LEITURA:
                h.update(arquivo.relative_to(raiz).as_posix().encode("utf-8") + b"\0")
                h.update(hashlib.sha256(arquivo.read_bytes()).digest())
    return h.hexdigest()


def impressao_da_base_de_treino(pasta: Optional[Path] = None) -> Optional[str]:
    """O SHA-256 do cache do k-NN da base de treino (`.learner_cache.npz`), ou `None` sem ele.

    A leitura consulta o k-NN, e o cache dele muda quando a base muda: medido na ME-16, um caractere
    a mais ou a menos na catraca do AbbyChessCraft entre duas medidas do mesmo código. Por isso entra
    na chave do depósito."""
    from config.paths import pasta_de_treino
    from core.learner import NOME_DO_CACHE

    arquivo = (Path(pasta) if pasta is not None else pasta_de_treino()) / NOME_DO_CACHE
    if not arquivo.is_file():
        return None
    h = hashlib.sha256()
    with open(arquivo, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def versoes_da_chave(versoes: dict) -> dict:
    """As versões da M-25 que entram na chave: sem o commit (que muda a cada commit sem mudar a
    leitura — o hash dos arquivos cobre o código) e sem o caminho do interpretador."""
    saida = {k: v for k, v in versoes.items() if k not in ("commit", "mudancas_sem_commit")}
    if isinstance(saida.get("python"), dict):
        saida["python"] = {"versao": saida["python"].get("versao")}
    return saida


def chave_do_deposito(sha_imagem: str, versoes: dict, hash_da_leitura: str, braco: str = "") -> str:
    corpo = json.dumps({"imagem": sha_imagem, "versoes": versoes_da_chave(versoes),
                        "leitura": hash_da_leitura, "braco": braco},
                       sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(corpo.encode("utf-8")).hexdigest()


class Deposito:
    """As predições guardadas por chave, uma por arquivo JSON, fora do repositório (M-69)."""

    def __init__(self, pasta: Optional[Path] = None):
        from config.paths import deposito_de_predicoes

        self.pasta = Path(pasta) if pasta is not None else deposito_de_predicoes()
        self.lidas = 0
        self.reaproveitadas = 0

    def _arquivo(self, chave: str) -> Path:
        return self.pasta / chave[:2] / f"{chave}.json"

    def obter(self, chave: str) -> Optional[dict]:
        arquivo = self._arquivo(chave)
        if not arquivo.is_file():
            return None
        with open(arquivo, encoding="utf-8") as f:
            return json.load(f)

    def guardar(self, chave: str, predicao: dict) -> None:
        gravar_atomico(self._arquivo(chave), json.dumps(predicao, ensure_ascii=False, sort_keys=True))

    def ler(self, chave: str, ler: Callable[[], dict]) -> dict:
        """A predição da chave: do depósito, se já há; senão `ler()`, guardada."""
        achada = self.obter(chave)
        if achada is not None:
            self.reaproveitadas += 1
            return achada
        predicao = ler()
        self.guardar(chave, predicao)
        self.lidas += 1
        return predicao


# ----------------------------------------------------------------------
# A trava das versões (§4.6b)
# ----------------------------------------------------------------------

#: Os pacotes de que os pixels da degradação dependem.
PACOTES_DA_IMAGEM = {"Pillow": "PIL", "numpy": "numpy", "PyMuPDF": "fitz"}


class VersaoForaDoConstraints(RuntimeError):
    """As imagens não sairiam iguais: a versão instalada não é a do `constraints.txt`."""


def versoes_do_constraints(caminho: Optional[Path] = None) -> Dict[str, str]:
    from config.paths import projeto_dir

    caminho = Path(caminho) if caminho is not None else projeto_dir() / "constraints.txt"
    fixadas = {}
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.split("#", 1)[0].strip()
        if "==" in linha:
            nome, versao = linha.split("==", 1)
            fixadas[nome.strip().lower()] = versao.strip()
    return fixadas


def conferir_versoes(caminho: Optional[Path] = None) -> Dict[str, str]:
    """As versões instaladas dos pacotes da imagem, se são as do `constraints.txt`; senão, recusa."""
    from importlib.metadata import version

    fixadas = versoes_do_constraints(caminho)
    instaladas, erradas = {}, []
    for pacote in PACOTES_DA_IMAGEM:
        instalada = version(pacote)
        instaladas[pacote] = instalada
        fixada = fixadas.get(pacote.lower())
        if fixada is not None and instalada != fixada:
            erradas.append(f"{pacote} {instalada} (o constraints.txt fixa {fixada})")
    if erradas:
        raise VersaoForaDoConstraints("as imagens degradadas não sairiam iguais: " + "; ".join(erradas)
                                      + " — rode com o .venv do projeto")
    return instaladas


# ----------------------------------------------------------------------
# A fonte vista (ME-02b do motor de estrutura, M-51)
# ----------------------------------------------------------------------
#
# A proveniência não prova que uma fonte ficou fora do treino (58% da base tem nome sem origem, e a
# fonte proibida é feita de duas do repositório). A prova é por medida: as variantes de cada glifo da
# fonte, reduzidas aos 32×32 que a rede recebe, contra a base inteira da mesma classe, pelo pHash.

#: Os corpos das variantes, em pontos a 300 dpi; com os 6 níveis da M-03, 24 variantes por glifo.
CORPOS_DAS_VARIANTES = (8, 9, 10, 11)

#: A distância de Hamming (em 64 bits) até a qual dois pHash são gêmeos.
RAIO_DO_GEMEO = 4

#: A fração de variantes com gêmeo a partir da qual o par (fonte, classe) é visto.
FRACAO_DA_VISTA = 0.5

#: A fração das classes `a`–`z` em que a Times tem de sair vista para a régua valer.
CALIBRACAO_MINIMA = 0.9

VISTA = "vista"
NAO_VISTA = "nao_vista"
DESCONHECIDA = "desconhecida"


def phash(img: np.ndarray) -> int:
    """O pHash de 64 bits: a DCT 8×8 de baixa frequência dos 32×32, cada coeficiente contra a mediana."""
    import cv2

    a = np.asarray(img, dtype=np.float32)
    if a.shape != (32, 32):
        a = cv2.resize(a, (32, 32), interpolation=cv2.INTER_AREA)
    baixa = cv2.dct(a)[:8, :8].flatten()
    bits = baixa > np.median(baixa[1:])
    return int(np.packbits(bits.astype(np.uint8)).view(">u8")[0])


def distancias(h: int, base: np.ndarray) -> np.ndarray:
    """A distância de Hamming de `h` a cada pHash de `base` (`uint64`)."""
    x = np.bitwise_xor(np.asarray(base, dtype=np.uint64), np.uint64(h))
    return np.unpackbits(x.view(np.uint8).reshape(-1, 8), axis=1).sum(axis=1)


def fracao_com_gemeo(variantes: Sequence[int], base: np.ndarray, raio: int = RAIO_DO_GEMEO) -> float:
    """A fração das variantes com algum gêmeo na base a Hamming ≤ `raio`; 0 sem base."""
    if not len(variantes):
        return 0.0
    if base is None or not len(base):
        return 0.0
    return float(np.mean([bool((distancias(h, base) <= raio).any()) for h in variantes]))


def classe_da_fonte(fracao: float) -> str:
    """`nao_vista` sem gêmeo nenhum; `vista` com gêmeo em metade das variantes ou mais; senão `desconhecida`."""
    if fracao <= 0.0:
        return NAO_VISTA
    if fracao >= FRACAO_DA_VISTA:
        return VISTA
    return DESCONHECIDA


def calibracao_vale(fracoes_da_times: Dict[str, float]) -> bool:
    """A régua só vale se a Times, que se sabe vista, sai `vista` em ≥ 90% das classes `a`–`z`."""
    letras = [c for c in "abcdefghijklmnopqrstuvwxyz" if c in fracoes_da_times]
    if len(letras) < 26:
        return False
    vistas = sum(classe_da_fonte(fracoes_da_times[c]) == VISTA for c in letras)
    return vistas / len(letras) >= CALIBRACAO_MINIMA


def classificar_fontes(fracoes: Dict[str, Dict[str, float]], fonte_da_calibracao: str) -> Dict[str, Dict[str, str]]:
    """{fonte: {classe: vista|nao_vista|desconhecida}}; tudo `desconhecida` se a calibração não vale."""
    vale = calibracao_vale(fracoes.get(fonte_da_calibracao, {}))
    if not vale:
        log.info("a calibração na %s não vale: todo par fica desconhecido", fonte_da_calibracao)
    return {fonte: {c: (classe_da_fonte(f) if vale else DESCONHECIDA) for c, f in por_classe.items()}
            for fonte, por_classe in fracoes.items()}


def tinta_recortada(img: np.ndarray, janela: Tuple[int, int, int, int], limiar: int = 128) -> Optional[np.ndarray]:
    """O recorte justo da tinta (pixels < `limiar`) dentro da janela; `None` se a janela ficou em branco."""
    x0, y0, x1, y1 = (max(0, int(v)) for v in janela)
    parte = img[y0:y1, x0:x1]
    ys, xs = np.nonzero(parte < limiar)
    if not len(ys):
        return None
    return parte[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def variantes_do_glifo(fonte, texto: str, semente: int = 2, rotulo: str = "",
                       corpos: Sequence[int] = CORPOS_DAS_VARIANTES,
                       niveis: Sequence[str] = tuple(NIVEIS)) -> List[np.ndarray]:
    """Os recortes de 32×32 do `texto` desenhado na `fonte` em cada corpo e em cada nível da M-03.

    `fonte` é `(caminho, índice da face)`. O glifo vai ao meio de uma folha branca a 300 dpi, a folha
    passa pelo `degradar` (a semente é a de (`semente`, `rotulo`/corpo, nível)), e o recorte é a tinta
    dentro da caixa do glifo levada pela afim, com folga. A variante em que a degradação apagou o glifo
    não entra.
    """
    import cv2
    from PIL import ImageDraw, ImageFont

    caminho, indice = fonte
    saida: List[np.ndarray] = []
    for corpo in corpos:
        px = max(1, round(corpo * DPI / 72))
        try:
            face = ImageFont.truetype(str(caminho), px, index=int(indice))
        except OSError:
            log.debug("a fonte %s (face %s) não abriu no corpo %s", caminho, indice, corpo)
            continue
        largura, altura = px * (2 + len(texto)), px * 3
        folha = Image.new("L", (largura, altura), 255)
        x, y = px, px
        ImageDraw.Draw(folha).text((x, y), texto, font=face, fill=0)
        caixa = face.getbbox(texto)
        caixa = (x + caixa[0], y + caixa[1], x + caixa[2], y + caixa[3])
        limpa = np.asarray(folha, dtype=np.uint8)
        for nivel in niveis:
            img, afim = degradar(limpa, nivel, semente, f"{rotulo}|{corpo}")
            levada = aplicar_afim(afim, caixa)
            folga = max(2, px // 10)
            recorte = tinta_recortada(img, (levada[0] - folga, levada[1] - folga,
                                            levada[2] + folga, levada[3] + folga))
            if recorte is not None:
                saida.append(cv2.resize(recorte, (32, 32)))
    return saida


# ----------------------------------------------------------------------
# Os diagramas por construção (ME-02b, M-60)
# ----------------------------------------------------------------------

#: Os estratos por número de peças: (nome, mínimo, máximo). O Dvoretsky tem mediana de 7 peças, e
#: um livro de meio-jogo, outra mistura; o FEN exato e o τ da M-70 se decidem por estrato.
ESTRATOS_DE_PECAS = (("ate_8", 2, 8), ("9_a_16", 9, 16), ("17_a_24", 17, 24), ("25_a_32", 25, 32))
#: Cada cela (peça × cor da casa) com pelo menos isto em cada estrato.
COTA_POR_CELA = 50
#: Posições por estrato, no máximo, quando a cota não fecha antes.
TETO_DE_POSICOES = 2000
PECAS_DO_DIAGRAMA = "KQRBNPkqrbnp"
CORES_DA_CASA = ("clara", "escura")
#: O lado do tabuleiro desenhado, o da `ida_e_volta` do `medir_fonte_diagrama`.
LADO_DO_DIAGRAMA = 352


class FonteVistaNoTreino(ValueError):
    """A fonte de diagrama não está provada fora do treino (`fora_do_treino` não é `true`)."""


def _filas(fen: str) -> List[str]:
    filas = str(fen).split()[0].split("/")
    if len(filas) != 8:
        raise ValueError(f"FEN com {len(filas)} filas: {fen!r}")
    return filas


def celas_do_fen(fen: str) -> Dict[Tuple[str, str], int]:
    """{(peça, cor da casa): quantas} — a8 é clara, como em `render_diagrama.cor_da_casa`."""
    saida: Dict[Tuple[str, str], int] = {}
    for linha, fila in enumerate(_filas(fen)):
        coluna = 0
        for ch in fila:
            if ch.isdigit():
                coluna += int(ch)
                continue
            cor = CORES_DA_CASA[(linha + coluna) % 2]
            saida[(ch, cor)] = saida.get((ch, cor), 0) + 1
            coluna += 1
    return saida


def pecas_do_fen(fen: str) -> int:
    return sum(celas_do_fen(fen).values())


def com_os_dois_reis(fen: str) -> bool:
    celas = celas_do_fen(fen)
    return all(sum(celas.get((rei, cor), 0) for cor in CORES_DA_CASA) == 1 for rei in "Kk")


def estrato_do_fen(fen: str) -> Optional[str]:
    n = pecas_do_fen(fen)
    for nome, minimo, maximo in ESTRATOS_DE_PECAS:
        if minimo <= n <= maximo:
            return nome
    return None


def sortear_por_estrato(fens: Iterable[str], estratos: Optional[Sequence[str]] = None, *,
                        semente: int = 2, cota: int = COTA_POR_CELA,
                        teto: int = TETO_DE_POSICOES) -> Dict[str, dict]:
    """As posições de cada estrato, sorteadas pela `semente` até toda cela ter `cota`, ou até o `teto`.

    Os FEN sem os dois reis não entram, e a mesma disposição de peças entra uma vez. `estratos`
    limita os estratos que esta fonte de posições preenche (o Dvoretsky, os dois baixos; o Kasparov,
    os dois altos). Cada estrato sai com as posições, a contagem das 24 celas, as candidatas e se a
    cota fechou."""
    import random

    nomes = [e[0] for e in ESTRATOS_DE_PECAS] if estratos is None else list(estratos)
    candidatas: Dict[str, Dict[str, str]] = {nome: {} for nome in nomes}
    for fen in fens:
        if not com_os_dois_reis(fen):
            continue
        estrato = estrato_do_fen(fen)
        if estrato in candidatas:
            candidatas[estrato].setdefault(str(fen).split()[0], str(fen))
    saida: Dict[str, dict] = {}
    for nome in nomes:
        ordem = sorted(candidatas[nome].values())
        random.Random(f"{semente}|{nome}").shuffle(ordem)
        celas = {(p, c): 0 for p in PECAS_DO_DIAGRAMA for c in CORES_DA_CASA}
        escolhidas: List[str] = []
        for fen in ordem:
            if len(escolhidas) >= teto or min(celas.values()) >= cota:
                break
            escolhidas.append(fen)
            for chave, n in celas_do_fen(fen).items():
                celas[chave] += n
        saida[nome] = {"fens": escolhidas, "candidatas": len(ordem),
                       "celas": {f"{p}|{c}": n for (p, c), n in celas.items()},
                       "cota_cumprida": min(celas.values()) >= cota}
    return saida


def fontes_fora_do_treino(caminho: Optional[Path] = None) -> List[str]:
    """As fontes do `fontes_de_diagrama.json` com `fora_do_treino: true` (a M-51 aplicada às casas)."""
    caminho = caminho or Path(__file__).resolve().parent / "dados" / "fontes_de_diagrama.json"
    with open(caminho, encoding="utf-8") as f:
        fontes = json.load(f)["fontes"]
    return sorted(nome for nome, dado in fontes.items() if dado.get("fora_do_treino") is True)


def diagrama_por_construcao(fen: str, fonte: str, nivel: str, semente: int = 2,
                            lado_px: int = LADO_DO_DIAGRAMA) -> Tuple[np.ndarray, str]:
    """(a imagem, o FEN dela): a posição desenhada na `fonte`, com a hachura dela, e degradada pelo
    `nivel` da M-03 (o giro vem do nível). Recusa a fonte que não está provada fora do treino."""
    from core import render_diagrama as rd

    if fonte not in fontes_fora_do_treino():
        raise FonteVistaNoTreino(f"a fonte {fonte!r} não está provada fora do treino (M-60)")
    png, _l, _a = rd.desenhar(fen, fonte=fonte, lado_px=lado_px, moldura=False, coordenadas=False)
    limpa = np.asarray(Image.open(io.BytesIO(png)).convert("L"), dtype=np.uint8)
    img, _afim = degradar(limpa, nivel, semente, f"{fonte}|{str(fen).split()[0]}")
    return img, str(fen)
