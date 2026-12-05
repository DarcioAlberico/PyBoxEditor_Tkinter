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
começo e o fim, e um `contexto` local (os 12 primeiros caracteres do SHA-1 do texto do item), que
diz se a âncora ainda aponta para o mesmo texto depois de uma edição.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Literal, Optional

Leitura = Literal["camada", "imagem", "editor"]


def contexto_de(texto: str) -> str:
    """O `contexto` de uma âncora: os 12 primeiros caracteres do SHA-1 do texto do item."""
    return hashlib.sha1(str(texto).encode("utf-8")).hexdigest()[:12]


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
