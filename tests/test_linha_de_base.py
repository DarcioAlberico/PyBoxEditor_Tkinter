"""
As linhas de base na segmentação: o texto de entrelinha justo.

As medidas são de *The Hedgehog* (Suba, 2000) a 300 dpi: altura de x de 20 px, letra alta de
29, perna de 9 e 41 px de uma linha de base à outra. Sobram 5 px entre a vírgula e a letra alta
de baixo, menos que a folga do pingo do `i`; a perna do `g` passa do topo da figurina.
"""

import numpy as np
import pytest

from core.box_model import BoxEntry
from core.linha_de_base import LinhasDeBase, partir_entre_linhas
from core.services.box_service import BoxService

BASE, PASSO = 1000, 41
DE_BAIXO = BASE + PASSO


def _box(x1, y1, x2, y2):
    return BoxEntry("", x1, y1, x2, y2)


def _linha(base, pular=(), n=16, altura=20):
    """Letras de 16 px a cada 20, pousadas em `base`, menos nas posições de `pular`."""
    return [_box(20 * i, base - altura, 20 * i + 16, base) for i in range(n) if i not in pular]


def _pagina(*pecas, pular=()):
    return sorted([*_linha(BASE, pular), *_linha(DE_BAIXO, pular), *pecas],
                  key=lambda b: (b.y1, b.x1))


def _caixas(boxes):
    return {(b.x1, b.y1, b.x2, b.y2) for b in boxes}


def _merge(boxes):
    return _caixas(BoxService.merge_vertical_boxes(boxes, 29))


@pytest.mark.parametrize("cima, baixo", [
    ((166, BASE - 5, 172, BASE + 6), (160, DE_BAIXO - 29, 176, DE_BAIXO)),     # , sobre 8
    ((166, BASE - 5, 171, BASE), (155, DE_BAIXO - 34, 189, DE_BAIXO)),         # . sobre a dama
    ((160, BASE - 20, 177, BASE + 9), (155, DE_BAIXO - 34, 189, DE_BAIXO)),    # g sobre a dama
    ((166, BASE - 29, 176, BASE + 8), (155, DE_BAIXO - 34, 189, DE_BAIXO)),    # ) sobre o rei
    ((160, BASE - 20, 176, BASE), (162, BASE + 9, 174, BASE + 19)),            # r sobre "
])
def test_a_peca_da_linha_de_cima_nao_entra_no_glifo_de_baixo(cima, baixo):
    saida = _merge(_pagina(_box(*cima), _box(*baixo), pular=(7, 8, 9)))
    assert cima in saida and baixo in saida


@pytest.mark.parametrize("cima, baixo", [
    ((165, DE_BAIXO - 29, 170, DE_BAIXO - 24), (162, DE_BAIXO - 20, 172, DE_BAIXO)),   # i
    ((165, DE_BAIXO - 20, 170, DE_BAIXO - 15), (165, DE_BAIXO - 5, 170, DE_BAIXO)),    # :
    ((165, DE_BAIXO - 20, 170, DE_BAIXO - 15), (165, DE_BAIXO - 5, 171, DE_BAIXO + 6)),  # ;
    ((163, DE_BAIXO - 29, 171, DE_BAIXO - 9), (165, DE_BAIXO - 5, 170, DE_BAIXO)),     # !
    ((160, DE_BAIXO - 20, 176, DE_BAIXO), (165, DE_BAIXO + 1, 171, DE_BAIXO + 7)),     # ç
])
def test_o_glifo_de_duas_pecas_continua_inteiro(cima, baixo):
    inteiro = (min(cima[0], baixo[0]), cima[1], max(cima[2], baixo[2]), baixo[3])
    assert inteiro in _merge(_pagina(_box(*cima), _box(*baixo), pular=(8,)))


def test_o_ponto_abaixo_da_linha_continua_no_sinal():
    """O `!` do Nunn (*Secrets of Rook Endings*) e o `?` do Pachman: a haste alcança a linha de
    base, e o ponto cai abaixo dela, sem letra nenhuma por baixo."""
    haste, ponto = _box(163, BASE - 29, 171, BASE - 1), _box(164, BASE + 5, 170, BASE + 11)
    saida = _merge(_pagina(haste, ponto, pular=(7, 8, 9)))
    assert (163, BASE - 29, 171, BASE + 11) in saida


def test_a_virgula_sobre_o_i_nao_leva_o_pingo():
    virgula = _box(165, BASE - 5, 171, BASE + 6)
    pingo, haste = (165, BASE + 11, 170, BASE + 16), (162, BASE + 21, 172, DE_BAIXO)
    saida = _merge(_pagina(virgula, _box(*pingo), _box(*haste), pular=(8,)))
    assert (165, BASE - 5, 171, BASE + 6) in saida
    assert (162, BASE + 11, 172, DE_BAIXO) in saida


def test_o_fio_partido_entre_as_colunas_volta_a_ser_um():
    """Kotov, *Herencia Ajedrecística*: em pedaços, o fio virava letra."""
    de_cima, de_baixo = _box(165, BASE - 30, 170, BASE + 8), _box(165, BASE + 9, 170, DE_BAIXO)
    boxes = _pagina(de_cima, de_baixo, pular=(7, 8, 9))
    assert (165, BASE - 30, 170, DE_BAIXO) in _merge(boxes)
    inteiro = _box(165, BASE - 30, 170, DE_BAIXO)
    assert LinhasDeBase(boxes, 20).entre_as_linhas(inteiro) is None


def test_as_pernas_alinhadas_nao_sao_linha_de_base():
    """Quatro `g` seguidos pousam na mesma altura, 9 px abaixo da linha."""
    pernas = [_box(20 * i, BASE - 20, 20 * i + 16, BASE + 9) for i in (5, 6, 10, 11)]
    boxes = _pagina(*pernas, pular=(5, 6, 8, 10, 11))
    linhas = LinhasDeBase(boxes, 20)
    assert linhas.da_peca(160, BASE + 5, 176, BASE + 12) is None


def test_o_desenho_da_outra_coluna_nao_e_linha_de_base():
    longe = [_box(400 + 13 * i, BASE - 30, 470 + 13 * i, BASE) for i in range(5)]
    assert LinhasDeBase(longe, 20).da_peca(165, BASE - 3, 171, BASE + 3) is None


def test_sem_vizinhos_nao_ha_linha_de_base():
    cima, baixo = _box(166, BASE - 5, 172, BASE + 6), _box(160, DE_BAIXO - 29, 176, DE_BAIXO)
    assert LinhasDeBase([cima, baixo], 20).separa(cima, baixo) is False


# ------------------------------------------------------------------ a tinta que se toca

def _papel(*boxes):
    tinta = np.zeros((1200, 400), np.uint8)
    for b in boxes:
        tinta[b.y1:b.y2, b.x1:b.x2] = 255
    return tinta


def _g_na_dama():
    """Um `g` cuja perna encosta na coroa da dama de baixo por 4 colunas."""
    corpo = _box(160, BASE - 20, 177, BASE + 8)
    contato = _box(166, BASE + 8, 170, BASE + 11)
    dama = _box(155, BASE + 11, 189, DE_BAIXO)
    return corpo, contato, dama


def test_o_contato_de_tinta_entre_as_linhas_e_partido():
    corpo, contato, dama = _g_na_dama()
    junto = _box(155, BASE - 20, 189, DE_BAIXO)
    boxes = _pagina(junto, pular=(7, 8, 9))
    binaria = _papel(*(b for b in boxes if b is not junto), corpo, contato, dama)
    saida = BoxService.dividir_linhas_coladas(boxes, binaria, 29)
    novos = sorted(_caixas(saida) - _caixas(boxes), key=lambda c: c[1])
    assert len(novos) == 2 and len(saida) == len(boxes) + 1
    (gx1, _gy1, gx2, gy2), (dx1, dy1, dx2, dy2) = novos
    assert (gx1, gx2, dx1, dx2, dy2) == (160, 177, 155, 189, DE_BAIXO)     # justos à tinta
    assert BASE + 8 <= gy2 <= dy1 <= BASE + 11


def test_a_tinta_do_vizinho_nao_vira_peca():
    """O canto de um vizinho dentro do retângulo, e o box que já existe dentro dele."""
    corpo, contato, dama = _g_na_dama()
    junto = _box(155, BASE - 20, 189, DE_BAIXO)
    de_fora, ponto = _box(185, BASE - 20, 205, BASE), _box(156, BASE - 5, 159, BASE)
    lados = partir_entre_linhas(junto, _papel(corpo, contato, dama, de_fora, ponto),
                                (BASE + 6, BASE + 20), 10, [junto, ponto])
    assert [len(lado) for lado in lados] == [1, 1]


@pytest.mark.parametrize("fim", [DE_BAIXO, DE_BAIXO + 2 * PASSO])
def test_a_capitular_e_o_box_de_uma_linha_so_ficam_inteiros(fim):
    capitular = _box(160, BASE - 29, 250, fim)
    perna = _box(160, BASE - 29, 176, BASE + 9)
    linhas = LinhasDeBase(_pagina(pular=range(7, 13)), 20)
    assert linhas.entre_as_linhas(perna) is None
    boxes = _pagina(capitular, pular=range(7, 13))
    saida = BoxService.dividir_linhas_coladas(boxes, _papel(*boxes), 29)
    assert (160, BASE - 29, 250, fim) in _caixas(saida)


def test_o_box_cuja_tinta_passa_dele_nao_some():
    """A tinta de trama ou de tarja passa 1 px do retângulo: o box era apagado inteiro."""
    corpo, contato, dama = _g_na_dama()
    junto = _box(155, BASE - 20, 189, DE_BAIXO)
    boxes = _pagina(junto, pular=(7, 8, 9))
    binaria = _papel(*(b for b in boxes if b is not junto), corpo, contato, dama,
                     _box(189, BASE + 20, 191, BASE + 22))
    assert len(BoxService.dividir_linhas_coladas(boxes, binaria, 29)) >= len(boxes)


def test_a_ponte_comprida_nao_fica_com_nenhum_dos_glifos():
    """No entrelinha folgado, meia ponte em cada lado deixava as duas letras compridas."""
    de_cima, ponte, de_baixo = (_box(160, 980, 176, 1000), _box(167, 1000, 169, 1050),
                                _box(160, 1050, 176, 1070))
    cima, baixo = partir_entre_linhas(_box(160, 980, 176, 1070),
                                      _papel(de_cima, ponte, de_baixo), (1006, 1058), 10)
    assert _caixas(cima) == {(160, 980, 176, 1006)} and _caixas(baixo) == {(160, 1050, 176, 1070)}


def test_sem_tinta_de_um_dos_lados_o_box_fica():
    junto = _box(155, BASE - 20, 189, DE_BAIXO)
    so_em_cima = _papel(_box(160, BASE - 20, 177, BASE + 5))
    assert partir_entre_linhas(junto, so_em_cima, (BASE + 6, BASE + 20), 10, [junto]) == []


@pytest.mark.parametrize("desvio", range(-30, 31, 2))
@pytest.mark.parametrize("cima, baixo", [((205, 211), (202, 212)), ((204, 213), (201, 217))])
def test_junto_a_calha_o_pingo_nao_se_solta(desvio, cima, baixo):
    """Duas colunas com as linhas desencontradas, e o `i` e o `é` na beira da segunda."""
    esquerda = [_box(20 * i, BASE + desvio - 20, 20 * i + 16, BASE + desvio) for i in range(9)]
    direita = [_box(220 + 20 * i, BASE - 20, 236 + 20 * i, BASE) for i in range(8)]
    pingo = _box(cima[0], BASE - 29, cima[1], BASE - 23)
    haste = _box(baixo[0], BASE - 20, baixo[1], BASE)
    boxes = sorted([*esquerda, *direita, pingo, haste], key=lambda b: (b.y1, b.x1))
    assert (min(cima[0], baixo[0]), BASE - 29, max(cima[1], baixo[1]), BASE) in _merge(boxes)


# ------------------------------------------------------------------ a figurina e a casa

def _corte_do_par(primeira, segunda, corte=34, largura=54):
    """O corte de um box com um vale em `corte`, lido por um árbitro que só conhece os dois."""
    binaria = np.zeros((34, largura), np.uint8)
    binaria[:, :corte - 1] = binaria[:, corte + 1:] = 255
    binaria[20:, :] = 255

    def arbitro(recorte):
        return {corte: (primeira, 0.99), largura - corte: (segunda, 0.99)}.get(
            recorte.shape[1], ("", 0.0))

    return BoxService._corte_entre_letras(255 - binaria, binaria, _box(0, 0, largura, 34),
                                          arbitro, 20)


def test_a_figurina_colada_na_casa_e_cortada():
    assert _corte_do_par("♕", "b") == [34]
    assert _corte_do_par("♘", "x") == [34]


@pytest.mark.parametrize("par", [("♕", "o"), ("♕", "♔"), ("b", "♕"), ("♕", "9")])
def test_o_par_que_nao_e_de_lance_fica_inteiro(par):
    assert _corte_do_par(*par) == []


def test_a_lasca_da_figurina_nao_e_casa():
    assert _corte_do_par("♗", "1", corte=34, largura=42) == []
