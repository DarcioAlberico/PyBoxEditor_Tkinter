"""
A página original do PDF ao lado do texto (ED-18; docs/ANALISE_JANELA_EDITOR.md §4.4) — a
parte sem Tk: onde o bloco está na página, qual é a próxima suspeita, e como trocar no
capítulo os blocos de uma página relida.

## A escala

`Origem.caixa` está em pixels da imagem que o leitor leu — a página rasterizada a `dpi`
(300 no leitor de produção; o documento editorial guarda o de cada página em
`page.metadata["dpi"]`). Em pontos do PDF é `px · 72 / dpi`; na tela, `pt · escala`.
`Origem.pagina` é o índice da página **no PDF** (0-based), mesmo quando só algumas foram
lidas.

## O zoom (ED-28)

`escala_da_pagina` dá a escala para o ajuste da página: "largura" (a do painel), "pagina"
(a página inteira à vista) ou um número, vezes a largura. `ajuste_do_zoom` lê o que o layout
guardou e prende o número entre `ZOOM_MINIMO` e `ZOOM_MAXIMO`.

## O bloco no modo código

No código não há `Bloco`: `origem_na_linha` acha a última tag de abertura com
`data-origem-*` que começa na linha do cursor ou antes dela — a mesma regra da prévia
("o bloco é o último que começa em ≤ linha").
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, replace
from typing import Any, Iterable, Sequence

from core.editor import dialeto, modelo
from core.editor.modelo import Capitulo, Livro, MarcaDePagina, Origem

DPI_PADRAO = 300
_RE_TAG_COM_ORIGEM = re.compile(r"<[a-zA-Z][\w:-]*\b[^>]*\bdata-origem-bloco\s*=[^>]*>")
_RE_ATRIBUTO = re.compile(r"""([\w:-]+)\s*=\s*(["'])(.*?)\2""", re.S)
#: A marca de página do código (`<hr class="pagina" epub:type="pagebreak" …/>`).
_RE_MARCA_DE_PAGINA = re.compile(r"""<[a-zA-Z][^>]*\b(?:epub:type|role)\s*=\s*["'](?:doc-)?pagebreak["'][^>]*>""")


def pdf_do_livro(livro: Livro, documento: Any = None) -> str:
    """O PDF de onde o livro veio: o do livro (sobrevive ao EPUB), senão o do documento editorial."""
    caminho = getattr(getattr(livro, "origem", None), "pdf", "") or ""
    if not caminho and documento is not None:
        caminho = str(getattr(documento, "metadata", {}).get("source_path") or "")
    return caminho


def dpis_do_documento(documento: Any) -> dict[int, int]:
    """`índice da página → dpi` que o leitor usou (vazio sem documento)."""
    saida: dict[int, int] = {}
    for pagina in getattr(documento, "pages", ()) or ():
        dpi = int((getattr(pagina, "metadata", {}) or {}).get("dpi") or 0)
        if dpi:
            saida[int(pagina.page_index)] = dpi
    return saida


def caixa_em_pontos(caixa: Sequence[float], dpi: int = DPI_PADRAO) -> tuple[float, float, float, float]:
    """A caixa em pixels da leitura → em pontos do PDF."""
    fator = 72.0 / float(dpi or DPI_PADRAO)
    x0, y0, x1, y1 = (float(v) for v in caixa)
    return x0 * fator, y0 * fator, x1 * fator, y1 * fator


# -- o zoom da página (ED-28) --------------------------------------------------------------

#: O zoom livre, em vezes a largura do painel.
ZOOM_MINIMO, ZOOM_MAXIMO = 0.25, 6.0
#: Cada `+` ou `−` (e cada passo da roda com Ctrl) multiplica ou divide por isto.
PASSO_DO_ZOOM = 1.25
#: A imagem da página não passa disto em pixels de largura (o PyMuPDF a desenha inteira).
LARGURA_MAXIMA_PX = 6000


def ajuste_do_zoom(valor: Any) -> str | float:
    """
    O ajuste guardado (no layout) ou pedido: "largura" (a página na largura do painel),
    "pagina" (a página inteira à vista) ou um número — vezes a largura —, preso entre
    `ZOOM_MINIMO` e `ZOOM_MAXIMO`. Valor que não se entende volta a "largura".
    """
    if valor in ("largura", "pagina"):
        return valor
    if isinstance(valor, (int, float)) and not isinstance(valor, bool) and valor == valor and valor > 0:
        return round(min(ZOOM_MAXIMO, max(ZOOM_MINIMO, float(valor))), 3)
    return "largura"


def escala_da_pagina(ajuste: str | float, largura: float, altura: float, largura_pt: float,
                     altura_pt: float) -> float:
    """Pixels de tela por ponto do PDF para a página `largura_pt`×`altura_pt` num painel `largura`×`altura`."""
    da_largura = max(1.0, largura) / max(1.0, largura_pt)
    if ajuste == "largura":
        escala = da_largura
    elif ajuste == "pagina":
        escala = min(da_largura, max(1.0, altura) / max(1.0, altura_pt))
    else:
        escala = da_largura * float(ajuste_do_zoom(ajuste))
    return min(escala, LARGURA_MAXIMA_PX / max(1.0, largura_pt))


def _inicio_da_linha(texto: str, linha: int) -> int:
    """O deslocamento do começo da `linha` (1-based) no texto; depois do fim, o tamanho dele."""
    pos = 0
    for _ in range(max(0, linha - 1)):
        pos = texto.find("\n", pos)
        if pos < 0:
            return len(texto)
        pos += 1
    return pos


def origem_na_linha(texto: str, linha: int, vizinha: bool = False) -> Origem | None:
    """
    A origem do bloco do código na `linha` (1-based): a última tag com `data-origem-*` que
    começa em ≤ linha. Com `vizinha` (a página que se mostra, ED-29), a linha antes do primeiro
    bloco — o cabeçalho, a marca de página — fica com a página do bloco seguinte, sem caixa,
    como a marca no modo texto (`origem_vizinha`).
    """
    limite = _inicio_da_linha(texto, linha + 1)
    tags = list(_RE_TAG_COM_ORIGEM.finditer(texto))
    antes = [m for m in tags if m.start() < limite]
    escolhida = antes[-1] if antes else None
    if not vizinha:
        return _origem_da_tag(escolhida)
    marcas = [m.start() for m in _RE_MARCA_DE_PAGINA.finditer(texto)]
    marca = max((p for p in marcas if p < limite), default=None)
    if escolhida is not None and (marca is None or marca < escolhida.start()):
        return _origem_da_tag(escolhida)
    seguinte = next((m for m in tags if m.start() >= limite), None)
    if seguinte is None:
        return None
    if marca is not None and any(limite <= p < seguinte.start() for p in marcas):
        return None                     # a página da marca não tem bloco do PDF: o seguinte é de outra
    origem = _origem_da_tag(seguinte)
    return replace(origem, caixa=None, fundidas=[]) if origem is not None else None


def _origem_da_tag(achado: Any) -> Origem | None:
    if achado is None:
        return None
    attrs = {m.group(1): m.group(3) for m in _RE_ATRIBUTO.finditer(achado.group(0))}
    return dialeto.origem_de_atributos(attrs)


def origem_vizinha(blocos: Sequence[Any], indice: int) -> Origem | None:
    """
    A página do bloco `blocos[indice]` mesmo sem origem própria (ED-27): a marca de página e o
    texto escrito à mão não vieram do PDF, mas estão numa página dele. A marca abre a página:
    vale o primeiro bloco com origem depois dela, até a marca seguinte. Os outros ficam com o
    bloco com origem de antes — ou, se uma marca vem antes dele, com a página dessa marca. A
    origem devolvida não tem caixa: a página aparece, sem contorno.
    """
    bloco = blocos[indice]
    if getattr(bloco, "origem", None) is not None:
        return bloco.origem
    if isinstance(bloco, MarcaDePagina):
        for seguinte in blocos[indice + 1:]:
            if isinstance(seguinte, MarcaDePagina):
                break
            if getattr(seguinte, "origem", None) is not None:
                return replace(seguinte.origem, caixa=None, fundidas=[])
        return None
    for k in range(indice - 1, -1, -1):
        if isinstance(blocos[k], MarcaDePagina):
            return origem_vizinha(blocos, k)
        if getattr(blocos[k], "origem", None) is not None:
            return replace(blocos[k].origem, caixa=None, fundidas=[])
    for seguinte in blocos[indice + 1:]:                  # o começo do capítulo, antes de qualquer marca
        if getattr(seguinte, "origem", None) is not None:
            return replace(seguinte.origem, caixa=None, fundidas=[])
    return None


def blocos_com_origem(cap: Capitulo) -> list[Any]:
    return [b for b in modelo.blocos_do_capitulo(cap) if getattr(b, "origem", None) is not None]


def blocos_da_pagina(livro: Livro, pagina: int) -> list[tuple[str, Any]]:
    """`(arquivo do capítulo, bloco)` de todo bloco que veio da página `pagina` do PDF."""
    return [(cap.arquivo, b) for cap in livro.capitulos for b in blocos_com_origem(cap) if b.origem.pagina == pagina]


def bloco_no_ponto(livro: Livro, pagina: int, x: float, y: float, dpi: int = DPI_PADRAO) -> tuple[str, Any] | None:
    """O bloco cuja caixa (em pontos) contém `(x, y)` na página; o de menor área, se há mais de um."""
    melhor = None
    for arquivo, bloco in blocos_da_pagina(livro, pagina):
        if not bloco.origem.caixa:
            continue
        x0, y0, x1, y1 = caixa_em_pontos(bloco.origem.caixa, dpi)
        if x0 <= x <= x1 and y0 <= y <= y1:
            area = (x1 - x0) * (y1 - y0)
            if melhor is None or area < melhor[0]:
                melhor = (area, arquivo, bloco)
    return None if melhor is None else (melhor[1], melhor[2])


def suspeitos(livro: Livro) -> list[tuple[str, str]]:
    """`(arquivo, id do bloco)` de todo bloco suspeito, na ordem do livro."""
    return [(cap.arquivo, b.id) for cap in livro.capitulos for b in modelo.blocos_do_capitulo(cap)
            if getattr(b, "extras", {}).get("data-suspeito")]


def vizinha_suspeita(livro: Livro, arquivo: str, bloco_id: str | None, sentido: int = 1) -> tuple[str, str] | None:
    """A suspeita seguinte (`sentido=1`) ou anterior (`-1`) à posição dada, dando a volta no livro."""
    lista = suspeitos(livro)
    if not lista:
        return None
    ordem = {cap.arquivo: k for k, cap in enumerate(livro.capitulos)}
    posicoes: dict[tuple[str, str], int] = {}
    for cap in livro.capitulos:
        for k, b in enumerate(modelo.blocos_do_capitulo(cap)):
            posicoes[(cap.arquivo, b.id)] = k
    atual = (ordem.get(arquivo, 0), posicoes.get((arquivo, bloco_id or ""), -1 if sentido > 0 else 10 ** 9))

    def chave(item: tuple[str, str]) -> tuple[int, int]:
        return ordem.get(item[0], 0), posicoes.get(item, 0)

    if sentido > 0:
        depois = [s for s in lista if chave(s) > atual]
        return depois[0] if depois else lista[0]
    antes = [s for s in lista if chave(s) < atual]
    return antes[-1] if antes else lista[-1]


@dataclass
class Troca:
    """O que `trocar_pagina` fez: quantos blocos saíram e entraram, e em que capítulos."""

    saidos: int
    entrados: int
    capitulos: list[str]


def trocar_pagina(livro: Livro, pagina: int, novos: Iterable[Any]) -> Troca:
    """
    Tira do livro os blocos da página `pagina` (0-based) e põe `novos` no lugar do primeiro
    deles — o que "Reler do PDF" faz com a página relida. Os blocos sem origem (o que o
    usuário escreveu) e a `MarcaDePagina` ficam onde estão.
    """
    novos = [b for b in novos if not isinstance(b, MarcaDePagina)]
    saidos = 0
    capitulos: list[str] = []
    posto = False
    for cap in livro.capitulos:
        blocos: list[Any] = []
        mexeu = False
        for bloco in cap.blocos:
            origem = getattr(bloco, "origem", None)
            if origem is not None and origem.pagina == pagina and not isinstance(bloco, MarcaDePagina):
                saidos += 1
                mexeu = True
                if not posto:
                    blocos.extend(novos)
                    posto = True
                continue
            blocos.append(bloco)
        if mexeu:
            cap.blocos = blocos
            capitulos.append(cap.arquivo)
    if not posto and novos:
        # A página não tinha blocos com origem (apagados à mão): entram depois da marca dela.
        for cap in livro.capitulos:
            for k, bloco in enumerate(cap.blocos):
                if isinstance(bloco, MarcaDePagina) and bloco.pagina == pagina + 1:
                    cap.blocos[k + 1:k + 1] = novos
                    capitulos.append(cap.arquivo)
                    posto = True
                    break
            if posto:
                break
    if not posto and novos:
        raise ValueError(f"a página {pagina + 1} não está neste livro")
    return Troca(saidos, len(novos) if posto else 0, capitulos)


def existe(caminho: str) -> bool:
    return bool(caminho) and os.path.isfile(caminho)


__all__ = ["DPI_PADRAO", "pdf_do_livro", "dpis_do_documento", "caixa_em_pontos", "ZOOM_MINIMO", "ZOOM_MAXIMO",
           "PASSO_DO_ZOOM", "LARGURA_MAXIMA_PX", "ajuste_do_zoom", "escala_da_pagina", "origem_na_linha",
           "origem_vizinha", "blocos_com_origem", "blocos_da_pagina", "bloco_no_ponto", "suspeitos", "vizinha_suspeita",
           "Troca", "trocar_pagina", "existe"]
