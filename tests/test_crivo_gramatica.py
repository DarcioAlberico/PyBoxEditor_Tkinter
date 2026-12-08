"""
A gramática de notação e o crivo do caminho do livro (ME-11a e ME-11b do motor de estrutura).

A ME-11a começa pela M-79, um conserto. A classe 104 do modelo tem uma TAB no rótulo, `č\\t`: é a
pasta `ligature_hex_010d0009` da base de treino, com 99 recortes do mesmo desenho dos 59 da `č`. O
`normalizar_saida` troca caractere a caractere, e a TAB passava inteira para o texto da página: lá
ela partia a palavra no `\\S+` que decide o que o Tesseract substitui, e seguia para o PDF
pesquisável e para o diagrama. O conserto tira a TAB da classe inteira na saída; o coletor continua
recebendo a classe como o modelo a emitiu, porque é ela que ensina o modelo.

Rodar sem pytest:      python tests/test_crivo_gramatica.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pytest

from core import livro, notacao
from core.box_model import BoxEntry


def _linha(n):
    """A imagem e as caixas de `n` glifos colados, com 2 px entre vizinhos (abaixo do espaço)."""
    largura, altura = 20, 24
    x = 10
    boxes = []
    for i in range(n):
        if i:
            x += 2
        boxes.append(BoxEntry("", x, 8, x + largura, 8 + altura))
        x += largura
    img = np.full((40, x + 20), 255, np.uint8)
    for b in boxes:
        img[b.y1 + 2:b.y2 - 2, b.x1 + 2:b.x2 - 2] = 0
    return img, boxes


def test_classe_com_tab():
    """M-79: a classe `č\\t` sai `č` no texto, sem partir a palavra, e o coletor recebe a classe."""
    assert notacao.normalizar_saida("č\t") == "č"

    img, boxes = _linha(4)
    leituras = iter([("J", 0.9), ("e", 0.9), ("č\t", 0.9), ("m", 0.9)])
    coletados = []
    texto, fracos, pesos, _lacunas, caixas = livro._texto_da_linha(
        img, boxes, lambda _recorte: next(leituras), 0.5,
        coletor=lambda _recorte, char, _conf, _pagina: coletados.append(char))
    assert texto == "Ječm", f"saiu {texto!r}"
    assert texto.split() == ["Ječm"], "a palavra se partiu"
    assert fracos == 0
    assert len(pesos) == len(texto) and len(caixas) == len(texto), (
        "as medidas andam caractere a caractere com o texto")
    assert coletados == ["J", "e", "č\t", "m"], "a base de treino guarda a classe que o modelo emitiu"


def test_classe_sem_tab_sai_como_antes():
    """O controle negativo: a classe sem TAB sai como cada caractere dela sairia sozinho."""
    for classe in ("✝", "+-", "♘x", "č", "a8", "!?", "-+"):
        assert notacao.normalizar_saida(classe) == "".join(
            notacao.normalizar_saida(c) for c in classe), classe
    assert notacao.normalizar_saida("♘e4✝") == "♘e4+"
    assert notacao.normalizar_saida("") == ""


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
