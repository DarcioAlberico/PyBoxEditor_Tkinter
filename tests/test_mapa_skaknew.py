"""
A `SkakNew-Figurine` tem mapa próprio (ME-00e do motor de estrutura, M-54).

Ela caía na entrada genérica `figurine`, que só conhece `KQRBNP`: o `P` dela é `‖` (o peão é
o `p`), o `X` é a captura (`♗Xc3`) e os símbolos — `f` é `⩲`, `c` é `±` — passavam como letra.
O mapa sai da tabela da própria fonte, na p. 2 de `fonts/SkakNew.pdf` (no git), que imprime
cada tecla ao lado do glifo. Nenhum PDF da base usa a SkakNew: a prova é a tabela.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from core import pdf_nativo

RAIZ = Path(__file__).resolve().parents[1]
TABELA = RAIZ / "fonts" / "SkakNew.pdf"


def _glifo(c: str, x: float, fonte: str = "SkakNew-Figurine"):
    return pdf_nativo._Glifo(c, x, 0.0, x + 5.0, 10.0, 9.0, 10.0, fonte, False, (0, 0))


def _linha(texto: str, fonte: str = "SkakNew-Figurine") -> str:
    return pdf_nativo._montar([_glifo(c, i * 6.0, fonte) for i, c in enumerate(texto)]).texto


def test_tabela_da_fonte():
    """Toda tecla da tabela da fonte, regular e bold, tem tradução (ou é `+`/`-`)."""
    fitz = pytest.importorskip("fitz")
    teclas: dict = {}
    with fitz.open(str(TABELA)) as doc:
        for bloco in doc[1].get_text("dict")["blocks"]:
            for linha in bloco.get("lines", []):
                for span in linha["spans"]:
                    # Só a tabela: a partida de exemplo vem logo abaixo dela.
                    if "SkakNew-Figurine" in span["font"] and span["bbox"][3] < 370:
                        teclas.setdefault(span["font"], set()).update(span["text"])
    # A tabela é composta na regular; a bold só aparece na partida de exemplo, e é a
    # mesma codificação ("regular & bold", diz o cabeçalho da tabela).
    assert set(teclas) == {"SkakNew-Figurine"}
    assert pdf_nativo.mapa_de_figurina("ABCDEF+SkakNew-Figurine-Bold") is         pdf_nativo.FIGURINAS_SKAKNEW
    for fonte, vistas in teclas.items():
        mapa = pdf_nativo.mapa_de_figurina(fonte)
        assert mapa is pdf_nativo.FIGURINAS_SKAKNEW, fonte
        sem = sorted(c for c in vistas if c not in mapa and c not in "+- ")
        assert not sem, (fonte, sem)
    mapa = pdf_nativo.FIGURINAS_SKAKNEW
    assert [mapa[c] for c in "KQRBN"] == ["♔", "♕", "♖", "♗", "♘"]
    assert [mapa[c] for c in "fgecjk"] == ["⩲", "⩱", "∓", "±", "=", "∞"]
    assert (mapa["h"], mapa["i"]) == ("+–", "–+")
    assert (mapa["D"], mapa["T"], mapa["V"], mapa["n"]) == ("⨀", "⨁", "⇄", "⯹")


def test_casa_nao_vira_nag():
    """A letra de coluna seguida de dígito é casa: `f3` não vira `⩲3`."""
    assert _linha("Nf3 f") == "♘f3 ⩲"
    assert _linha("e4c") == "e4±"
    assert _linha("Qh5h") == "♕h5+–"


def test_captura_e_x():
    assert _linha("BXc3") == "♗xc3"


def test_peao_e_p():
    """Na SkakNew o peão é o `p`; o `P` é `‖`."""
    assert _linha("p") == "♙"
    assert _linha("P") == "‖"
    # A genérica continua como era: lá o `P` é o peão.
    assert _linha("P", fonte="SomeFigurine") == "♙"
