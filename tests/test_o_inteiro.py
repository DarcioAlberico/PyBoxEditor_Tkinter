"""
O "O" que o perfil parte ao meio (30/12/2026): as metades leem "(" e ")" melhor que o inteiro.

No Yusupov o "One" da p. 9 saía "()ne": o "O" lia 0,9998 e as metades 0,9999.

Rodar sem pytest:      python tests/test_o_inteiro.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from core.box_model import BoxEntry
from core.services.box_service import BoxService

LARGURA = 60


def _endossados(cortes, leituras):
    """Os cortes que valem; cada coluna do cinza guarda a posição, e o recorte se identifica."""
    cinza = np.tile(np.arange(LARGURA, dtype=np.uint8), (30, 1))

    def arbitro(recorte):
        return leituras.get((int(recorte[0, 0]), int(recorte[0, -1]) + 1), ("", 0.1))
    return BoxService._cortes_endossados(
        cinza, BoxEntry("", 0, 0, LARGURA, 30), cortes, arbitro, 0.0)


def test_o_o_partido_em_parenteses_fica_inteiro():
    assert _endossados([30], {(0, 60): ("O", 0.9998), (0, 30): ("(", 0.99995),
                              (30, 60): (")", 0.99991)}) == []


def test_o_par_colado_com_o_se_corta_so_na_junta():
    leituras = {(0, 60): ("m", 0.40), (0, 20): ("(", 0.99), (20, 40): (")", 0.99),
                (40, 60): ("r", 0.99), (0, 40): ("O", 0.95)}
    assert _endossados([20, 40], leituras) == [40]


def test_sem_particao_melhor_que_o_inteiro_nada_se_corta():
    leituras = {(0, 60): ("m", 0.97), (0, 20): ("(", 0.99), (20, 40): (")", 0.99),
                (40, 60): ("r", 0.99), (0, 40): ("O", 0.95)}
    assert _endossados([20, 40], leituras) == []


def test_o_parentese_junto_da_letra_segue_valendo():
    assert _endossados([30], {(0, 60): ("m", 0.40), (0, 30): ("(", 0.99),
                              (30, 60): ("a", 0.99)}) == [30]


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-q"]))
