"""
O traço da notação longa (`f7–f5`) colado nos vizinhos, e o que sai solto e a rede lê fraco.

No *Akiba Rubinstein* o travessão encosta na letra e no algarismo: o box inteiro saía como uma
letra larga, e o traço solto caía no piso de confiança (`core.traco`). Aqui a página é desenhada:
blocos de tinta no lugar dos glifos, e um risco à meia altura no lugar do traço.

Rodar sem pytest:      python tests/test_traco_da_notacao_longa.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pytest

from core import livro, traco
from core.box_model import BoxEntry
from core.services.box_service import BoxService

LETRA, ALTA, TOPO, PE = 34, 50, 10, 60
FRACA = ("M", 0.55)


def _pagina(pecas, linha_de_letras=8):
    """`(boxes, cinza)`: letras soltas e, depois delas, um box só com as `pecas` encostadas.

    Cada peça é `(largura, topo, pé)`; a letra é `(34, 10, 60)` e o traço, `(40, 40, 46)`.
    """
    cinza = np.full((90, linha_de_letras * 45 + 400), 255, np.uint8)
    boxes = []
    for i in range(linha_de_letras):
        cinza[TOPO:PE, i * 45:i * 45 + LETRA] = 0
        boxes.append(BoxEntry("", i * 45, TOPO, i * 45 + LETRA, PE))
    x = inicio = linha_de_letras * 45
    for largura, topo, pe in pecas:
        cinza[topo:pe, x:x + largura] = 0
        x += largura
    boxes.append(BoxEntry("", inicio, min(p[1] for p in pecas), x, max(p[2] for p in pecas)))
    return boxes, cinza


def _dividir(pecas, inteiro=FRACA):
    boxes, cinza = _pagina(pecas)
    colado = boxes[-1]
    largura = colado.x2 - colado.x1

    def arbitro(recorte):
        return inteiro if recorte.shape[1] == largura else ("a", 1.0)
    binaria = np.where(cinza < 128, 255, 0).astype(np.uint8)
    saida = BoxService.dividir_glifos_colados(boxes, binaria, arbitro=arbitro, imagem_cinza=cinza)
    return [(b.x1 - colado.x1, b.y1, b.x2 - colado.x1, b.y2) for b in saida[8:]]


LETRA_ALTA, TRACO = (LETRA, TOPO, PE), (40, 40, 46)


def test_o_corte_cai_nas_duas_pontas_do_traco():
    """`7–d`: três peças, e o traço com a altura dele, e não a do algarismo."""
    assert _dividir([LETRA_ALTA, TRACO, LETRA_ALTA]) == [
        (0, TOPO, 34, PE), (34, 40, 74, 46), (74, TOPO, 108, PE)]


@pytest.mark.parametrize("pecas, traco_em", [
    ([TRACO, LETRA_ALTA], 0), ([LETRA_ALTA, TRACO], 1), ([TRACO, (LETRA, 29, PE)], 0)])
def test_o_traco_na_ponta_do_box_tambem_sai(pecas, traco_em):
    saida = _dividir(pecas)
    assert len(saida) == 2
    assert (saida[traco_em][1], saida[traco_em][3]) == (40, 46)


def test_o_traco_comprido_sai_ainda_que_a_rede_leia_bem_o_inteiro():
    """`g6–` lia `g6` com 1,00, e o traço sumia sem rastro."""
    assert len(_dividir([LETRA_ALTA, TRACO], inteiro=("g6", 1.0))) == 2


def test_a_travessa_do_h_nao_e_traco():
    """Duas hastes e uma travessa de 24 px, menor que uma letra, que a rede lê bem."""
    h = [(8, TOPO, PE), (24, 33, 38), (8, TOPO, PE)]
    assert len(_dividir(h, inteiro=("H", 1.0))) == 1


def test_o_degrau_da_digitalizacao_grossa_nao_parte_o_traco():
    """A página de 96 dpi ampliada: um pixel do original vira 3, e a borda anda em degraus."""
    saida = _dividir([LETRA_ALTA, (9, 41, 44), (12, 38, 44), (20, 41, 44), LETRA_ALTA])
    assert [(x1, x2) for x1, _y1, x2, _y2 in saida] == [(0, 34), (34, 75), (75, 109)]


def test_a_lasca_do_vizinho_nao_engorda_o_traco():
    """O bico do `7` entra no box do traço: o traço sai com a espessura dele."""
    saida = _dividir([(3, 16, 22), TRACO, LETRA_ALTA])
    assert saida[0] == (3, 40, 43, 46)


@pytest.mark.parametrize("risco", [(40, 54, 60), (40, 10, 16), (40, 24, 46), (12, 40, 46)],
                         ids=["no pé", "no topo", "grosso", "curto"])
def test_o_que_nao_e_traco_fica_no_box(risco):
    assert all(y2 - y1 == ALTA for _x1, y1, _x2, y2 in _dividir([LETRA_ALTA, risco, LETRA_ALTA]))


def test_a_curva_que_desce_nao_e_traco():
    """A barriga do `s`: fina em cada coluna, e desce de ponta a ponta."""
    curva = [(5, 26 + 3 * i, 32 + 3 * i) for i in range(8)]
    assert traco.riscos(_recorte([LETRA_ALTA, *curva]), LETRA) == []


def _recorte(pecas):
    boxes, cinza = _pagina(pecas)
    b = boxes[-1]
    return np.where(cinza < 128, 255, 0).astype(np.uint8)[b.y1:b.y2, b.x1:b.x2]


def test_com_a_largura_de_referencia_puxada_pelos_respingos_nada_vira_traco():
    """A página de 1 bit do Xadrez Básico: referência de 5 px, e a serifa passava por traço."""
    assert traco.riscos(_recorte([(6, 10, 31), (7, 20, 24), (6, 10, 31)]), 5) == []


def test_o_fio_deitado_nao_e_partido():
    """Um fio de 25×3 px da mesma página: inteiro ele já é risco, e não tem letra ao lado."""
    assert traco.riscos(_recorte([(12, 10, 13), (11, 10, 12)]), 5) == []


def test_sem_arbitro_nada_muda():
    boxes, cinza = _pagina([LETRA_ALTA, TRACO, LETRA_ALTA])
    binaria = np.where(cinza < 128, 255, 0).astype(np.uint8)
    assert BoxService._separar_tracos(boxes, binaria, cinza, None, {}) == (boxes, set())


# ---------------------------------------------------------------- o traço solto

def _linha(*do_meio):
    return [BoxEntry("", 0, TOPO, 34, PE), BoxEntry("", 36, TOPO, 70, PE), *do_meio,
            BoxEntry("", 116, TOPO, 150, PE), BoxEntry("", 152, TOPO, 186, PE)]


SOLTO = BoxEntry("", 73, 40, 113, 46)
LIDAS = [("f", 1.0), ("7", 1.0), ("L", 0.1), ("f", 1.0), ("5", 1.0)]


def test_o_traco_solto_lido_fraco_passa_com_a_confianca_do_piso():
    assert traco.soltos(_linha(SOLTO), LIDAS, 0.5) == {2: ("-", 0.5)}


def test_o_travessao_que_a_rede_leu_fica_travessao():
    lidas = [*LIDAS[:2], ("–", 0.3), *LIDAS[3:]]
    assert traco.soltos(_linha(SOLTO), lidas, 0.5) == {2: ("–", 0.5)}


def test_a_leitura_acima_do_piso_nao_muda():
    lidas = [*LIDAS[:2], ("=", 0.9), *LIDAS[3:]]
    assert traco.soltos(_linha(SOLTO), lidas, 0.5) == {}


@pytest.mark.parametrize("box", [
    BoxEntry("", 73, 56, 113, 62), BoxEntry("", 73, 8, 113, 14), BoxEntry("", 73, 40, 82, 46),
    BoxEntry("", 73, 30, 113, 50), BoxEntry("", 73, 40, 173, 46)],
    ids=["sublinhado", "no alto", "respingo", "grosso", "fio comprido"])
def test_o_que_nao_tem_o_desenho_do_traco_continua_derrubado(box):
    assert traco.soltos(_linha(box), LIDAS, 0.5) == {}


def test_a_metade_do_igual_nao_e_traco():
    linha = _linha(BoxEntry("", 73, 32, 113, 37), BoxEntry("", 73, 44, 113, 49))
    lidas = [*LIDAS[:3], ("L", 0.1), *LIDAS[3:]]
    assert traco.soltos(linha, lidas, 0.5) == {}


def test_a_linha_do_livro_sai_com_o_traco():
    """`_texto_da_linha` do leitor de produção: `f7f5` volta a ser `f7-f5`."""
    linha = _linha(SOLTO)
    img = np.full((90, 200), 255, np.uint8)
    for b in linha:
        img[b.y1:b.y2, b.x1:b.x2] = 0
    lidas = iter(LIDAS)
    texto, fracos, pesos, lacunas, caixas = livro._texto_da_linha(
        img, linha, lambda recorte: next(lidas), 0.5)
    assert (texto, fracos) == ("f7-f5", 0)
    assert len(pesos) == len(lacunas) == len(caixas) == 5


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
