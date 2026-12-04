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
from dataclasses import dataclass, field, replace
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
    #: Os blocos que a caixa punha no trecho e ficaram, porque o texto deles não voltou (ED-30).
    ficaram: list[Any] = field(default_factory=list)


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


# -- reler só um trecho da página (ED-30) ------------------------------------------------------

#: O trecho menor que isto (em pontos, de lado) não se relê: é um clique que escorregou.
LADO_MINIMO_DO_TRECHO = 6.0
#: O bloco está no trecho com o centro dentro dele ou com esta fração da área coberta. A caixa
#: do leitor vai de margem a margem: na página de duas colunas, marcar só a coluna da esquerda
#: cobre metade do bloco e deixa o centro de fora (Karpov, p. 11: o centro a 190,2 pt, a
#: borda do trecho a 190).
COBERTURA_MINIMA = 0.4
#: Um bloco de texto que a caixa põe no trecho só sai se ao menos isto do texto dele (em
#: caracteres, na ordem) volta no relido. A caixa do leitor vai de margem a margem também na
#: página de duas colunas, e marcar a coluna da esquerda punha no trecho o bloco da direita na
#: mesma altura (Karpov, p. 11: 0,18 para ele, 1,00 para o bloco certo). O mesmo texto com 25 %
#: e 40 % das letras trocadas dá 0,86 e 0,68; blocos diferentes do livro, mediana 0,25, p90 0,47.
COBERTURA_DO_TEXTO = 0.6


def recortar_pagina(pdf: str, pagina: int, regiao: Sequence[float], destino: str) -> tuple[float, float, float, float]:
    """
    Grava em `destino` um PDF de uma página: a `pagina` (0-based) do `pdf` recortada na
    `regiao` (pontos, nas coordenadas da página como ela se vê). O recorte vale para a imagem
    e para o texto do PDF (o `get_text` da página recortada só traz o que está dentro), e
    então os três modos de leitura servem. Devolve a região de fato usada (presa à página).
    """
    import fitz

    with fitz.open(pdf) as origem:
        pag = origem[pagina]
        regiao_usada = fitz.Rect(*regiao).normalize() & pag.rect
        if regiao_usada.is_empty or min(regiao_usada.width, regiao_usada.height) < LADO_MINIMO_DO_TRECHO:
            raise ValueError("o trecho marcado é pequeno demais para reler")
        novo = fitz.open()
        try:
            novo.insert_pdf(origem, from_page=pagina, to_page=pagina)
            copia = novo[0]
            # set_cropbox quer a caixa sem a rotação, a partir do canto da mediabox
            bruta = (regiao_usada * copia.derotation_matrix).normalize()
            canto = copia.cropbox.tl
            copia.set_cropbox(bruta + (canto.x, canto.y, canto.x, canto.y))
            novo.save(destino)
        finally:
            novo.close()
    return (regiao_usada.x0, regiao_usada.y0, regiao_usada.x1, regiao_usada.y1)


def _caixa_do_recorte(caixa: Sequence[float] | None, regiao: Sequence[float], dpi_do_recorte: int,
                      dpi_da_pagina: int) -> tuple[int, int, int, int] | None:
    if not caixa:
        return None
    x0, y0, x1, y1 = caixa_em_pontos(caixa, dpi_do_recorte)
    fator = float(dpi_da_pagina or DPI_PADRAO) / 72.0
    dx, dy = float(regiao[0]), float(regiao[1])
    return (int(round((x0 + dx) * fator)), int(round((y0 + dy) * fator)),
            int(round((x1 + dx) * fator)), int(round((y1 + dy) * fator)))


def trazer_do_recorte(blocos: Iterable[Any], page_id: str, pagina: int, regiao: Sequence[float],
                      dpi_do_recorte: int, dpi_da_pagina: int) -> list[Any]:
    """
    Os blocos lidos do recorte, de volta à página de onde ele saiu: a origem passa a ser a
    página `pagina` (`page_id` dela), e a caixa, que vinha em pixels do recorte a
    `dpi_do_recorte`, vai para pixels da página a `dpi_da_pagina` (o dpi da leitura dela,
    que o painel usa). A `MarcaDePagina` do recorte sai.
    """
    saida: list[Any] = []
    for bloco in blocos:
        if isinstance(bloco, MarcaDePagina):
            continue
        origem = getattr(bloco, "origem", None)
        if origem is not None:
            bloco.origem = Origem(
                page_id=page_id, bloco_id=f"trecho-{origem.bloco_id}", pagina=pagina,
                caixa=_caixa_do_recorte(origem.caixa, regiao, dpi_do_recorte, dpi_da_pagina),
                fundidas=[Origem(page_id=page_id, bloco_id=f"trecho-{f.bloco_id}", pagina=pagina,
                                 caixa=_caixa_do_recorte(f.caixa, regiao, dpi_do_recorte, dpi_da_pagina))
                          for f in origem.fundidas])
        saida.append(bloco)
    return saida


def _no_trecho(caixa: Sequence[float], dpi: int, regiao: Sequence[float]) -> bool:
    x0, y0, x1, y1 = caixa_em_pontos(caixa, dpi)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if regiao[0] <= cx <= regiao[2] and regiao[1] <= cy <= regiao[3]:
        return True
    largura = max(0.0, min(x1, regiao[2]) - max(x0, regiao[0]))
    altura = max(0.0, min(y1, regiao[3]) - max(y0, regiao[1]))
    area = (x1 - x0) * (y1 - y0)
    return area > 0 and largura * altura >= COBERTURA_MINIMA * area


def blocos_no_trecho(livro: Livro, pagina: int, regiao: Sequence[float],
                     dpi: int = DPI_PADRAO) -> list[tuple[str, Any]]:
    """`(arquivo, bloco)` dos blocos da página no trecho (pontos): centro dentro ou `COBERTURA_MINIMA`."""
    return [(arquivo, b) for arquivo, b in blocos_da_pagina(livro, pagina)
            if b.origem.caixa and _no_trecho(b.origem.caixa, dpi, regiao)]


def _normalizado(texto: str) -> str:
    return re.sub(r"\s+", " ", str(texto or "").lower()).strip()


def cobertura_do_texto(texto: str, relido: str) -> float:
    """A fração dos caracteres de `texto` que voltam, na ordem, em `relido` (0 sem texto)."""
    import difflib

    a, b = _normalizado(texto), _normalizado(relido)
    if not a:
        return 0.0
    casamento = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return sum(bloco.size for bloco in casamento.get_matching_blocks()) / len(a)


def separar_pelo_texto(candidatos: Iterable[Any], novos: Iterable[Any]) -> tuple[list[Any], list[Any]]:
    """
    `(saem, ficam)`: dos blocos que a caixa põe no trecho, sai o de texto que volta no relido
    (`COBERTURA_DO_TEXTO`) e o sem texto (diagrama, figura: a caixa deles é a de verdade); fica
    o de texto que não volta — o da outra coluna, na mesma altura.
    """
    relido = " ".join(modelo.texto_de(b) for b in novos if hasattr(b, "trechos"))
    saem: list[Any] = []
    ficam: list[Any] = []
    for bloco in candidatos:
        texto = modelo.texto_de(bloco) if hasattr(bloco, "trechos") else ""
        if not _normalizado(texto) or cobertura_do_texto(texto, relido) >= COBERTURA_DO_TEXTO:
            saem.append(bloco)
        else:
            ficam.append(bloco)
    return saem, ficam


def trocar_regiao(livro: Livro, pagina: int, regiao: Sequence[float], novos: Iterable[Any],
                  dpi: int = DPI_PADRAO, saem: Iterable[Any] | None = None) -> Troca:
    """
    Tira do livro os blocos da página `pagina` que estão na `regiao` (pontos; `blocos_no_trecho`) e põe
    `novos` no lugar do primeiro deles — o "Reler o trecho" (ED-30). O resto da página, o que
    o usuário escreveu e a `MarcaDePagina` ficam. Sem bloco no trecho (um pedaço que o leitor
    pulou), os novos entram depois do último bloco da página que começa acima do trecho, ou
    logo depois da marca da página. Sem `saem`, os que saem são os de `blocos_no_trecho`
    confirmados pelo texto (`separar_pelo_texto`); os outros vão em `Troca.ficaram`.
    """
    novos = [b for b in novos if not isinstance(b, MarcaDePagina)]
    ficaram: list[Any] = []
    if saem is None:
        saem, ficaram = separar_pelo_texto([b for _a, b in blocos_no_trecho(livro, pagina, regiao, dpi)], novos)
    saem = {id(b) for b in saem}
    saidos = 0
    capitulos: list[str] = []
    posto = False
    for cap in livro.capitulos:
        blocos: list[Any] = []
        mexeu = False
        for bloco in cap.blocos:
            if id(bloco) in saem:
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
        acima = None
        for cap in livro.capitulos:
            for k, bloco in enumerate(cap.blocos):
                origem = getattr(bloco, "origem", None)
                if isinstance(bloco, MarcaDePagina) and bloco.pagina == pagina + 1 and acima is None:
                    acima = (cap, k)
                elif (origem is not None and origem.pagina == pagina and origem.caixa
                      and caixa_em_pontos(origem.caixa, dpi)[1] <= regiao[1]):
                    acima = (cap, k)
        if acima is None:
            raise ValueError(f"a página {pagina + 1} não está neste livro")
        cap, k = acima
        cap.blocos[k + 1:k + 1] = novos
        capitulos.append(cap.arquivo)
        posto = True
    return Troca(saidos, len(novos) if posto else 0, capitulos, ficaram)


def existe(caminho: str) -> bool:
    return bool(caminho) and os.path.isfile(caminho)


__all__ = ["DPI_PADRAO", "pdf_do_livro", "dpis_do_documento", "caixa_em_pontos", "ZOOM_MINIMO", "ZOOM_MAXIMO",
           "PASSO_DO_ZOOM", "LARGURA_MAXIMA_PX", "ajuste_do_zoom", "escala_da_pagina", "origem_na_linha",
           "origem_vizinha", "blocos_com_origem", "blocos_da_pagina", "bloco_no_ponto", "suspeitos", "vizinha_suspeita",
           "Troca", "trocar_pagina", "LADO_MINIMO_DO_TRECHO", "COBERTURA_MINIMA", "recortar_pagina",
           "trazer_do_recorte", "COBERTURA_DO_TEXTO", "cobertura_do_texto", "separar_pelo_texto",
           "blocos_no_trecho", "trocar_regiao", "existe"]
