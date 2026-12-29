"""
A segunda tentativa do corte de colados (29/12/2026): o par de letras que o perfil não separa.

No Aagaard (*A Matter of Endgame Technique*) "es", "ca", "km" e "al" colados saíam sem leitura
ou como outra letra: o vale entre eles é estreito, ou a caixa não passa de 1,6 larguras. Quando
a rede lê mal o inteiro, o corte é provado nas colunas de menos tinta, e vale se as duas partes
forem letras bem lidas.

Rodar sem pytest:      python tests/test_segunda_tentativa_de_corte.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from core.box_model import BoxEntry
from core.services.box_service import BoxService

JUNTA = 14


def _pagina(largura=28):
    """Oito letras de 20 px e um par colado de `largura`, com uma coluna só de vale na junta."""
    cinza = np.full((60, 320), 255, np.uint8)
    boxes = []
    for i in range(8):
        cinza[10:40, i * 25:i * 25 + 20] = 0
        boxes.append(BoxEntry("", i * 25, 10, i * 25 + 20, 40))
    cinza[10:40, 220:220 + largura] = 0
    cinza[10:36, 220 + JUNTA] = 255
    boxes.append(BoxEntry("", 220, 10, 220 + largura, 40))
    return boxes, cinza, np.where(cinza < 128, 255, 0).astype(np.uint8)


def _arbitro(inteiro, esquerda=("e", 0.99), direita=("s", 0.99), largura=28):
    def ler(recorte):
        w = recorte.shape[1]
        if w == largura:
            return inteiro
        if w == largura - JUNTA and recorte[0, 0] == 255:       # começa no vale
            return direita
        if w == JUNTA:
            return esquerda
        return ("a", 1.0) if w == 20 else ("", 0.1)
    return ler


def _dividir(arbitro, largura=28):
    boxes, cinza, binaria = _pagina(largura)
    return BoxService.dividir_glifos_colados(boxes, binaria, arbitro=arbitro, imagem_cinza=cinza)


def test_o_par_estreito_mal_lido_e_cortado_na_junta():
    saida = _dividir(_arbitro(("ea", 0.55)))
    assert [(b.x1, b.x2) for b in saida[8:]] == [(220, 234), (234, 248)]


def test_o_inteiro_bem_lido_fica():
    assert len(_dividir(_arbitro(("m", 0.97)))) == 9


def test_a_parte_que_nao_e_letra_nao_corta():
    """O "o" gordo partido em "(" e ")", que a rede lê com 1,00."""
    assert len(_dividir(_arbitro(("o", 0.69), ("(", 1.0), (")", 1.0)))) == 9


def test_a_maiuscula_depois_da_minuscula_nao_corta():
    """O "w" itálico partido em "z" e "U"; "We" e "ML" seguem valendo."""
    assert len(_dividir(_arbitro(("w", 0.62), ("z", 0.98), ("U", 0.99)))) == 9
    assert len(_dividir(_arbitro(("?", 0.62), ("Y", 0.98), ("o", 0.99)))) == 10


def test_a_parte_mal_lida_nao_corta():
    assert len(_dividir(_arbitro(("ea", 0.55), direita=("s", 0.90)))) == 9


def test_a_caixa_de_largura_comum_nao_e_provada():
    largura = 23
    assert len(_dividir(_arbitro(("o", 0.5), largura=largura), largura)) == 9


def test_sem_arbitro_nada_muda():
    assert len(_dividir(None)) == 9


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-q"]))
