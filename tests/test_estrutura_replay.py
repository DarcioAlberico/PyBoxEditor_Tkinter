"""
O lance ancorado: só ele entra no replay (ME-03b do motor de estrutura, M-50, desvio 21).

Antes, todo token com forma de lance andava na linha do editor e no PGN: a casa em prosa ("the
knight on f3"), o `/X` das alternativas (`1...♔h6/h8`), o lance solto numa frase ("White should
play Rd1 here") e o placar "0-0". As formas são as reais da Nunn p237 e da Aagaard p30
(`tests/dados/estrutura/formas.json`); cada exclusão tem a sua linha.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.estrutura import cabecalho, replay, tokens

FORMAS = json.loads((Path(__file__).parent / "dados" / "estrutura" / "formas.json").read_text(encoding="utf-8"))


def _ancorados(texto: str, sem_ponto: bool = False) -> list[str]:
    toks = tokens.tokens(texto, numero_sem_ponto=sem_ponto)
    return [t.texto for t, sim in zip(toks, replay.ancorados(texto, toks)) if sim]


def _fora(texto: str, sem_ponto: bool = False) -> list[str]:
    toks = tokens.tokens(texto, numero_sem_ponto=sem_ponto)
    return [t.texto for t, sim in zip(toks, replay.ancorados(texto, toks)) if not sim and t.tipo == "lance"]


#: Por linha da `formas.json`: os lances que ficam fora do replay (o resto entra).
FORA_NA_NUNN = [["c3"], [], ["h8"], [], [], [], [], [], []]
FORA_NA_AAGAARD = [[], [], [], ["c6"], [], ["♗c3+"]]


@pytest.mark.parametrize("livro, fora, sem_ponto", [("nunn_p237", FORA_NA_NUNN, True),
                                                    ("aagaard_p30", FORA_NA_AAGAARD, False)])
def test_lance_ancorado(livro, fora, sem_ponto):
    """Nas formas reais: a colocação de peças (`W♖g1, ♙c3`: o `c3` do peão), o `/h8`, a casa solta ("knight on
    c6") e a ameaça (`threat of ...♗c3+`) ficam fora; todo lance com número ou na sequência entra."""
    linhas = FORMAS[livro]
    assert len(linhas) == len(fora)
    for texto, esperado in zip(linhas, fora):
        assert _fora(texto, sem_ponto) == esperado, texto


@pytest.mark.parametrize("texto, entra, fica_fora", [
    ("The knight on f3 is strong; after Nf3 the bishop goes to b5.", [], ["f3", "Nf3", "b5"]),
    ("White should play Rd1 here.", [], ["Rd1"]),
    ("Kasparov won in round 3 e4 was played.", [], ["e4"]),
    ("1.e4 e5 and the a1-h8 diagonal is open", ["e4", "e5"], ["a1-h8"]),
    ("1.e4 e5 the march h7-g6-f7 is slow", ["e4", "e5"], ["h7-g6", "f7"]),
    ("B: Draw (1...♔h6/h8)", ["♔h6"], ["h8"]),
    ("Rad1 Rfe1 Nbd2", ["Rad1", "Rfe1", "Nbd2"], []),
    ("1.e4 e5 2.Nf3 Nc6. Then White should play Rd1 here", ["e4", "e5", "Nf3", "Nc6"], ["Rd1"]),
])
def test_exclusoes_uma_por_linha(texto, entra, fica_fora):
    assert _ancorados(texto) == entra
    assert _fora(texto) == fica_fora


def test_reticencias_dentro_da_linha():
    """O `...X` entre `n.` e `n+1.` é a alternativa das negras; depois de "threat" ou antes de um
    número que não é `n+1`, é ameaça."""
    assert _ancorados("(24.Qg4 ...Kf8 25.Qh4)") == ["Qg4", "Kf8", "Qh4"]
    assert _fora("24.Qg4, threatening ...Kf8 25.Qh4") == ["Kf8"]
    assert _fora("24.Qg4 and ...Kf8 27.Qh4") == ["Kf8"]


def test_roque_solto_nao_ancora():
    assert _fora("the score was 0-0 at half time") == ["0-0"]
    assert _ancorados("12.O-O O-O-O 13.Kb1") == ["O-O", "O-O-O", "Kb1"]
    assert _ancorados("1.e4 e5 2.Nf3 Nc6 and then O-O") == ["e4", "e5", "Nf3", "Nc6", "O-O"]


def test_cabecalho_nao_casa_lances():
    """O `n. Nome – Nome` é cabeçalho só se nenhum dos dois lados tem forma de casa."""
    assert cabecalho.RE_CABECALHO.match("3. Bd3 – Bc2") is None
    assert cabecalho.RE_CABECALHO.match("12. e4 - d5") is None
    m = cabecalho.RE_CABECALHO.match("Kasparov – Karpov [B90]")
    assert (m.group("a"), m.group("b")) == ("Kasparov", "Karpov")
    m = cabecalho.RE_CABECALHO.match("8. Gashimov – Navara, Wijk aan Zee 2012")
    assert (m.group("a"), m.group("b")) == ("8. Gashimov", "Navara")
