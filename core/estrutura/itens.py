"""A entrada neutra do motor de estrutura: texto, diagrama e título (ME-03, §4.5b da spec).

**Por que existe.** O motor lê livros por três caminhos — a camada do PDF, o OCR e o editor —,
e não pode depender de nenhum deles: cada caminho tem um adaptador que traduz o que leu para
estes itens (`core/estrutura/da_pagina.py` para o leitor, a partir da ME-04a;
`core/editor/estrutura_do_livro.py` para o editor, desde a ME-03). Os **sinais** dizem o que o
caminho sabe da tipografia (negrito, itálico, corpo, recuo, fonte), e o que ele não sabe vai
`None`: o motor nunca inventa um sinal que o caminho não tem (§4.6).

Tudo `frozen`: a estrutura é derivada, e nada aqui se grava de volta (invariante 24). Só tipos
que o `json` serializa sem ajuda.

A `Ancora` é o trecho de texto de um item — a página (ou o capítulo, no editor), o item, o
começo e o fim, e um `contexto`. O do trecho (o lance) é **local** desde a ME-04b (M-44): o SHA-1
de `texto[início−24:fim+24]` com os espaços normalizados, e `relocalizar` o procura no texto novo —
uma edição longe do trecho não o invalida, e o id da suspeita, que o leva, não muda. O do item
inteiro é o do texto todo (`contexto_de`). A página do trecho sai da junção entre páginas (M-19):
o que vem depois dela é da página seguinte (`pagina_do_trecho`).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Literal, Optional

Leitura = Literal["camada", "imagem", "editor"]


def contexto_de(texto: str) -> str:
    """O `contexto` de uma âncora: os 12 primeiros caracteres do SHA-1 do texto do item."""
    return hashlib.sha1(str(texto).encode("utf-8")).hexdigest()[:12]


#: Quantos caracteres de cada lado do trecho entram no contexto local (§4.5).
MARGEM_DO_CONTEXTO = 24


def contexto_local(texto: str, inicio: int, fim: int) -> str:
    """O `contexto` de uma âncora de trecho (§4.5, M-44): os 12 primeiros caracteres do SHA-1 de
    `texto[max(0, inicio − 24):fim + 24]`, com os espaços das duas margens normalizados e o trecho
    à parte — normalizada a janela inteira, a que começa um caractere antes (com um espaço na
    ponta) dava o mesmo contexto, e a âncora se repetia."""
    texto = str(texto)
    # A margem conta no texto normalizado: um espaço a mais não a desloca.
    antes = " ".join(texto[max(0, inicio - 2 * MARGEM_DO_CONTEXTO):inicio].split())[-MARGEM_DO_CONTEXTO:]
    depois = " ".join(texto[fim:fim + 2 * MARGEM_DO_CONTEXTO].split())[:MARGEM_DO_CONTEXTO]
    janela = "\x1f".join((antes, texto[inicio:fim], depois))
    return hashlib.sha1(janela.encode("utf-8")).hexdigest()[:12]


def relocalizar(ancora: "Ancora", texto: str) -> Optional["Ancora"]:
    """A âncora no texto novo do item (M-44): o único lugar do texto com o mesmo contexto, com
    `inicio` e `fim` andando se ele andou. `None` quando o contexto sumiu (a edição foi perto do
    trecho) ou se repete — a `ancora_desatualizada`."""
    tamanho = ancora.fim - ancora.inicio
    achados = [k for k in range(0, len(texto) - tamanho + 1)
               if contexto_local(texto, k, k + tamanho) == ancora.contexto]
    if len(achados) != 1:
        return None
    k = achados[0]
    return Ancora(ancora.pagina, ancora.item, k, k + tamanho, ancora.contexto)


def pagina_do_trecho(pagina: int, texto: str, juncoes, inicio: int) -> int:
    """A página do PDF onde está o trecho que começa em `inicio` (§4.5, M-19): a do item, ou a
    seguinte, depois da junção. A junção cujo comprimento gravado não é o do texto é ignorada
    (o texto mudou depois dela)."""
    for deslocamento, seguinte, comprimento in juncoes or ():
        if comprimento == len(texto) and inicio >= deslocamento:
            return int(seguinte)
    return pagina


@dataclass(frozen=True)
class Sinais:
    """O que o caminho sabe da tipografia do item; `None` é "não sei"."""

    negrito: Optional[bool]
    italico: Optional[bool]
    corpo: Optional[float]
    recuo: Optional[float]
    fonte: str
    leitura: Leitura
    estilo: str


@dataclass(frozen=True)
class Ancora:
    """Um trecho de texto de um item: página (ou capítulo), item, começo, fim e contexto."""

    pagina: int
    item: int
    inicio: int
    fim: int
    contexto: str


@dataclass(frozen=True)
class ItemDeTexto:
    """Um parágrafo. `chave` é `(página, índice)` no leitor e o `id` do bloco no editor."""

    texto: str
    chave: tuple[int, int] | str
    sinais: Sinais
    #: A junção entre páginas do parágrafo (`Paragrafo.juncoes`, M-19): `(deslocamento, página
    #: seguinte, comprimento do texto)`; vazia no editor e no parágrafo que a paginação não partiu.
    juncoes: tuple[tuple[int, int, int], ...] = ()


@dataclass(frozen=True)
class Casa2:
    """As duas leituras mais prováveis de uma casa do diagrama, com as confianças."""

    casa: str
    pecas: tuple[str, str]
    confiancas: tuple[float, float]


@dataclass(frozen=True)
class ItemDeDiagrama:
    """Um diagrama: o FEN lido (ou `None`), o candidato, o rótulo, o lado e a origem dele, a
    orientação, as alternativas por casa e a âncora da legenda."""

    fen: Optional[str]
    fen_candidato: Optional[str]
    rotulo: str
    lado: str
    lado_origem: str
    orientacao: str
    alternativas: tuple[Casa2, ...]
    ancora: Optional[Ancora]


@dataclass(frozen=True)
class ItemDeTitulo:
    """Um título: o delimitador de partida mais forte que o livro tem."""

    texto: str
    nivel: int
    ancora: Optional[Ancora]


Item = ItemDeTexto | ItemDeDiagrama | ItemDeTitulo
