"""
O `notacao.analisar` lê o box de ligadura do modelo (ME-03b do motor de estrutura, M-11).

A rede de glifos tem classes de dois caracteres (`♗x`, `.♗`, `♕f`, as casas, `xf3`, `+-`); o box
lido assim virava um símbolo só, com a figurina sem tradução, e o "Validar notação" da janela
principal e o PGN perdiam o lance. O texto lido não muda: só o que o `analisar` monta dele.
"""

from __future__ import annotations

from core import notacao
from core.box_model import BoxEntry


def _boxes(*palavras):
    saida, x = [], 0
    for palavra in palavras:
        for glifo in palavra:
            saida.append(BoxEntry(glifo, x, 0, x + 10, 20, confidence=0.99, source="neural"))
            x += 11
        x += 30
    return saida


def test_analisar_com_box_de_ligadura():
    boxes = _boxes(["1", ".", "d", "4"], ["♘", "f", "6"], ["2", ".", "c", "4"], ["e", "6"],
                   ["3", ".", "♘", "c", "3"], ["♗", "b", "4"], ["4", ".", "♕", "c", "2"],
                   ["♗x", "c", "3", "+"])
    analise = notacao.analisar(boxes)
    assert [lance.texto for lance in analise.lances] == ["d4", "Nf6", "c4", "e6", "Nc3", "Bb4",
                                                        "Qc2", "Bxc3"]
    assert all(lance.situacao == "legal" for lance in analise.lances)
    assert boxes[-4].char == "♗x"


def test_ligadura_continua_um_simbolo_por_box():
    """`palavras_da_pagina` é pública (o `lexico` e o AbbyChessCraft a usam) e dá um símbolo por
    box: a ligadura `fi` da prosa não se parte, e a `♗x` só traduz a figurina de dentro."""
    boxes = _boxes(["a", "fi", "b"], ["♗x", "c", "3"])
    palavras = [p for linha in notacao.palavras_da_pagina(boxes) for p in linha]
    simbolos = [s for p in palavras for s in p.simbolos]
    assert [s.indice for s in simbolos] == list(range(len(boxes)))
    assert [p.texto for p in palavras] == ["afib", "Bxc3"]

