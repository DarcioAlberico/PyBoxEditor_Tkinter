"""
O registro do Tesseract que junta duas colunas numa linha só (PD-48).

Nos livros do Yusupov a página tem uma coluna estreita de diagramas ao lado do texto, e a passada
de página do motor lê a legenda, as coordenadas e o desenho do tabuleiro na mesma linha da prosa.
Estes testes fixam quem fica com cada palavra, e que a linha que o segmentador partiu numa calha
falsa não perde o pedaço do outro lado.
"""

import numpy as np
import pytest

from core import livro
from core.box_model import BoxEntry
from core.ocr_routing import OCRRouter

COLUNAS = [(100, 500), (800, 1700)]
TABULEIRO = (110, 1000, 480, 1400)


def _linha(x1: int, x2: int, y1: int = 200, y2: int = 230, largura: int = 20):
    """Boxes de `largura` px, lado a lado, de x1 a x2."""
    return [BoxEntry("", x, y1, x + largura, y2) for x in range(x1, x2, largura)]


def _registro(*palavras, y1: int = 200, y2: int = 230):
    """`(texto, x1, x2)` de cada palavra, no formato do `OCRService`."""
    detalhes = tuple((t, 0.9, (a, y1, b, y2)) for t, a, b in palavras)
    return (" ".join(p[0] for p in palavras), 0.9,
            (min(p[1] for p in palavras), y1, max(p[2] for p in palavras), y2), detalhes)


def test_a_linha_da_direita_perde_a_palavra_da_coluna_da_esquerda():
    registro = _registro(("Contents", 250, 420), ("Bishop", 800, 920), ("endings", 940, 1080))

    dela, resto = livro._partir_registro_na_coluna(registro, _linha(800, 1080), COLUNAS)

    assert dela[0] == "Bishop endings"
    assert dela[2] == (800, 200, 1080, 230)
    assert resto[0] == "Contents"
    assert resto[2] == (250, 200, 420, 230)


def test_a_linha_da_esquerda_tambem_fica_so_com_a_dela():
    registro = _registro(("Contents", 250, 420), ("Bishop", 800, 920), ("endings", 940, 1080))

    dela, resto = livro._partir_registro_na_coluna(registro, _linha(250, 420), COLUNAS)

    assert (dela[0], resto[0]) == ("Contents", "Bishop endings")


def test_a_legenda_fora_de_toda_coluna_sai_do_texto():
    # A p. 436 do Yusupov: a faixa do diagrama já saiu dos boxes, e a página tem uma coluna só.
    registro = _registro(("Diagram", 120, 260), ("16-9", 280, 360), ("7.Ne4!)", 800, 940), ("White", 960, 1060))

    dela, resto = livro._partir_registro_na_coluna(registro, _linha(800, 1060), [(800, 1700)])

    assert (dela[0], resto[0]) == ("7.Ne4!) White", "Diagram 16-9")


def test_o_desenho_do_tabuleiro_lido_como_letra_sai_mesmo_encostado_na_linha():
    registro = _registro(("WY", 440, 470), ("If", 490, 520), ("6...", 535, 590), y1=1100, y2=1130)

    dela, resto = livro._partir_registro_na_coluna(
        registro, _linha(490, 590, 1100, 1130), [(100, 1700)], [TABULEIRO])

    assert (dela[0], resto[0]) == ("If 6...", "WY")


def test_a_linha_partida_numa_calha_que_ela_atravessa_fica_inteira():
    # O cabeçalho do Attacking Manual: o segmentador o parte em `The Attacking Ma` + `nual`, e a palavra
    # seguinte está a um espaço de distância — é a mesma linha impressa.
    registro = _registro(("The", 300, 360), ("Attacking", 375, 530), ("Manual", 545, 670))

    dela, resto = livro._partir_registro_na_coluna(registro, _linha(300, 580), [(100, 580), (600, 1700)])

    assert dela is registro and resto is None


def test_o_titulo_que_toca_as_duas_colunas_fica_com_as_duas():
    registro = _registro(("Chapter", 300, 480), ("Ten", 820, 900))

    dela, resto = livro._partir_registro_na_coluna(registro, _linha(300, 900), COLUNAS)

    assert dela is registro and resto is None


@pytest.mark.parametrize("registro", [
    ("Contents Bishop", 0.9, (250, 200, 920, 230)),
    ("Contents Bishop", 0.9, (250, 200, 920, 230), ()),
])
def test_o_registro_sem_caixa_de_palavra_volta_como_veio(registro):
    dela, resto = livro._partir_registro_na_coluna(registro, _linha(800, 920), COLUNAS)

    assert dela is registro and resto is None


def test_cada_coluna_le_a_sua_parte_do_mesmo_registro():
    registros = [_registro(("Contents", 260, 420), ("Bishop", 800, 920), ("endings", 940, 1080))]
    usados: set = set()
    img = np.full((400, 1800), 255, np.uint8)

    def ler(linha, letras, ordem):
        fila = iter(letras)
        return livro._ler_linha(
            img, linha, lambda _recorte: (next(fila), 0.99), 0.5, None, 0, rotulo=f"l{ordem}", ordem=ordem,
            roteador=OCRRouter(), registros_ocr=registros, usados_ocr=usados, ler_faixa=None,
            fusao="palavra", idioma_ocr="en", colunas=COLUNAS)

    esquerda = ler(_linha(260, 420), "Contcnts", 0)
    direita = ler(_linha(800, 920) + _linha(940, 1080), "Bishopcndings", 1)

    assert esquerda[0] == "Contents"
    assert direita[0] == "Bishop endings"
    assert esquerda[-1]["palavras_de_outra_coluna"] == 2
    assert "palavras_de_outra_coluna" not in direita[-1]
