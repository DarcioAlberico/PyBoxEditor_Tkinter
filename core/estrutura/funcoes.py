"""A função de parágrafo pelo que a árvore não vê: a legenda, o cabeçalho de partida e a tipografia
da camada (ME-06 do motor de estrutura, M-15, M-16; §4.6 e §4.6c da spec).

**Por que existe.** A árvore do replay dá a função de quem tem lance — `principal`, `variante`,
`misto`, `comentario` (`motor.marca_do_item`) —, mas não sabe o que o livro diz pela forma: a
marca da legenda do diagrama ("16-46 W?") não é texto do parágrafo e não tem função (§4.6c (f)); o
cabeçalho de estudo ou de partida ("K.Behting 1906", "Moiseev-Botvinnik, USSR ch 1931"; os 334 que
viram `<h2>` no Dvoretsky) é `cabecalho_partida`, nunca `titulo` nem `comentario`, e vence a função
da árvore na precedência do manual (§4.6c (a)).

**A tipografia é sinal só na camada** (M-15; §4.6): no OCR, a função por negrito ou recuo é proibida
até nova medida (o negrito do OCR foi refutado, AUROC 0,55–0,67, PD-19), e o editor só tem o estilo.
Na camada, o cabeçalho que a gramática acha (`cabecalho.campos`) vira função quando o parágrafo abre
em negrito ou vem recuado como linha destacada; fora dela, só o cabeçalho com os dois jogadores que
ocupa o parágrafo inteiro. **Os limiares** de recuo e de corpo se calibraram nos 10 exemplos abertos
da M-74 e estão congelados em `benchmarks/estrutura/limiares_m15.json` (o SHA no registro da ME-06),
antes de abrir os trancados: o recuo dos parágrafos comuns vai de 0 a 0,76 corpo, o do cabeçalho
centrado é 4,9; o corpo é o mesmo (14,56 pt) em todos os 73 parágrafos, e nenhuma regra usa o corpo.

O papel do IR tem precedência (M-45): o parágrafo com `papel` nem chega aqui (`da_pagina`).
"""

from __future__ import annotations

from typing import Final, Optional

from core.estrutura import cabecalho
from core.estrutura.exercicios import e_so_rotulo
from core.estrutura.itens import ItemDeTexto, ItemDeTitulo
from core.estrutura.modelo import MarcaDeEstrutura

#: O recuo, em corpos a partir da margem, de uma linha destacada (centrada) na camada. Calibrado nos
#: 10 abertos da M-74 (`limiares_m15.json`): os parágrafos comuns vão até 0,76; o cabeçalho, 4,9.
RECUO_DE_DESTAQUE: Final[float] = 2.0
#: O corpo não separa função nos abertos (todos 14,56 pt): nenhuma regra por corpo (`None`).
CORPO_DE_DESTAQUE: Final[Optional[float]] = None
_JOGADORES = frozenset({"brancas", "pretas"})


def funcao_do_item(item, marca: Optional[MarcaDeEstrutura], idioma: str = "en") -> Optional[MarcaDeEstrutura]:
    """A marca final de um item, a partir da marca da árvore: a legenda não tem marca; o cabeçalho
    de partida vence o título e a função da árvore; o resto fica como a árvore disse."""
    if isinstance(item, ItemDeTexto) and e_so_rotulo(item.texto, idioma):
        return None
    sinal = sinal_de_cabecalho(item)
    if sinal:
        return MarcaDeEstrutura("cabecalho_partida", 0, "", sinal, 1.0)
    return marca


def sinal_de_cabecalho(item) -> str:
    """De onde vem o cabeçalho de partida do item (`cabecalho`, `negrito`, `recuo`), ou `""` quando
    ele não é um. O título com campos é cabeçalho em todo caminho (a forma já o destaca); o parágrafo
    da camada precisa do negrito ou do recuo; o do OCR e o do editor, dos dois jogadores e de nada
    mais no parágrafo."""
    texto = getattr(item, "texto", "") or ""
    if not isinstance(item, (ItemDeTitulo, ItemDeTexto)) or not texto.strip():
        return ""
    achados = cabecalho.campos(texto)
    nomes = {c.nome for c in achados}
    if not (nomes & _JOGADORES or "autor" in nomes):
        return ""
    if isinstance(item, ItemDeTitulo):
        return "cabecalho"
    sinais = item.sinais
    if sinais is not None and sinais.leitura == "camada":
        if sinais.negrito:
            return "negrito"
        if sinais.recuo is not None and sinais.recuo >= RECUO_DE_DESTAQUE:
            return "recuo"
        return ""
    if _JOGADORES <= nomes and not texto[max(c.fim for c in achados):].strip(" .,;:()[]"):
        return "cabecalho"
    return ""
