"""
A junção dos fragmentos (17/12/2026): o glifo que a digitalização partiu em pedaços lado a lado.

No Xadrez Básico, escaneado em 1 bit, o braço direito do "v" some na própria imagem de 600 dpi,
e a letra chega em duas manchas que não se tocam: "livre" saía "li'□re". O merge vertical, que
junta o pingo do "i" pela sobreposição em x, não as vê. A junção é a pergunta do árbitro ao
contrário: o todo faz mais sentido que as partes?

Rodar sem pytest:      python tests/test_juntar_fragmentos.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from PIL import Image

from core.box_model import BoxEntry
from core.services.box_service import BoxService

LETRA, BRACO, PONTA = 100, 200, 210


def _linha(braco=(200, 212), ponta=(212, 218)):
    """Oito letras de 20x30 e um "v" em dois pedaços: o braço alto e a ponta pequena."""
    cinza = np.zeros((60, 320), np.uint8)
    boxes = []
    for i in range(8):
        x = i * 25
        cinza[10:40, x:x + 20] = LETRA
        boxes.append(BoxEntry("", x, 10, x + 20, 40))
    cinza[10:40, braco[0]:braco[1]] = BRACO
    cinza[10:20, ponta[0]:ponta[1]] = PONTA
    boxes.append(BoxEntry("", braco[0], 10, braco[1], 40))
    boxes.append(BoxEntry("", ponta[0], 10, ponta[1], 20))
    return boxes, cinza


def _arbitro(uniao=("v", 0.90), braco=("'", 0.70), ponta=("", 0.0)):
    chamadas = []

    def ler(recorte):
        blocos = frozenset(int(v) for v in np.unique(recorte) if v)
        chamadas.append(blocos)
        if blocos == {BRACO, PONTA}:
            return uniao
        if blocos == {BRACO}:
            return braco
        if blocos == {PONTA}:
            return ponta
        return "a", 0.99

    ler.chamadas = chamadas
    return ler


def _do_v(saida):
    return sorted((b for b in saida if b.x1 >= 200), key=lambda b: b.x1)


def test_o_v_partido_volta_inteiro():
    boxes, cinza = _linha()
    saida = BoxService.juntar_fragmentos(boxes, cinza, _arbitro())
    assert len(saida) == len(boxes) - 1
    (v,) = _do_v(saida)
    assert (v.x1, v.y1, v.x2, v.y2) == (200, 10, 218, 40)


def test_as_letras_inteiras_ficam_como_estao():
    boxes, cinza = _linha()
    saida = BoxService.juntar_fragmentos(boxes, cinza, _arbitro())
    letras = sorted(((b.x1, b.x2) for b in saida if b.x1 < 200))
    assert letras == [(i * 25, i * 25 + 20) for i in range(8)]


def test_duas_pecas_que_a_rede_le_bem_nao_juntam():
    """O "rn" que vira "m": as duas partes leem bem, então são dois caracteres."""
    boxes, cinza = _linha()
    arbitro = _arbitro(uniao=("m", 0.99), braco=("r", 0.95), ponta=("n", 0.95))
    assert len(BoxService.juntar_fragmentos(boxes, cinza, arbitro)) == len(boxes)


def test_uniao_que_le_pior_que_a_pior_parte_nao_junta():
    boxes, cinza = _linha()
    arbitro = _arbitro(uniao=("v", 0.82), braco=("'", 0.85), ponta=(",", 0.88))
    assert len(BoxService.juntar_fragmentos(boxes, cinza, arbitro)) == len(boxes)


def test_uniao_abaixo_do_minimo_nao_junta():
    boxes, cinza = _linha()
    arbitro = _arbitro(uniao=("v", BoxService.UNIAO_MINIMA - 0.01))
    assert len(BoxService.juntar_fragmentos(boxes, cinza, arbitro)) == len(boxes)


def test_uniao_sem_leitura_nao_junta():
    boxes, cinza = _linha()
    arbitro = _arbitro(uniao=("", 0.0))
    assert len(BoxService.juntar_fragmentos(boxes, cinza, arbitro)) == len(boxes)


def test_vao_grande_nao_junta():
    folga = BoxService.VAO_DE_FRAGMENTO + 1
    boxes, cinza = _linha(ponta=(212 + folga, 218 + folga))
    saida = BoxService.juntar_fragmentos(boxes, cinza, _arbitro())
    assert len(saida) == len(boxes)


def test_vao_de_ate_dois_pixels_junta():
    boxes, cinza = _linha(ponta=(214, 220))
    saida = BoxService.juntar_fragmentos(boxes, cinza, _arbitro())
    assert len(saida) == len(boxes) - 1


def test_sem_peca_pequena_nao_junta():
    """Duas peças do tamanho de letra encostadas são duas letras, e nem chegam ao árbitro."""
    boxes, cinza = _linha(braco=(200, 212), ponta=(212, 230))
    boxes[-1] = BoxEntry("", 212, 10, 230, 40)
    cinza[10:40, 212:230] = PONTA
    arbitro = _arbitro()
    assert len(BoxService.juntar_fragmentos(boxes, cinza, arbitro)) == len(boxes)
    assert arbitro.chamadas == []


def test_uniao_larga_demais_nao_junta():
    """A união que o separador de colados quereria cortar de novo não se forma."""
    boxes, cinza = _linha(braco=(200, 235), ponta=(235, 240))
    assert len(BoxService.juntar_fragmentos(boxes, cinza, _arbitro())) == len(boxes)


def _ponta_na_altura(y1, y2):
    """A linha com a peça pequena entre as linhas y1 e y2, ao lado do braço (10 a 40)."""
    boxes, cinza = _linha()
    cinza[10:20, 212:218] = 0
    cinza[y1:y2, 212:218] = PONTA
    boxes[-1] = BoxEntry("", 212, y1, 218, y2)
    return boxes, cinza


def test_a_virgula_encostada_embaixo_nao_junta():
    """O "it," do Aagaard saía "ib": a vírgula começa na base da letra, não no corpo dela."""
    boxes, cinza = _ponta_na_altura(32, 46)
    assert len(BoxService.juntar_fragmentos(boxes, cinza, _arbitro())) == len(boxes)


def test_o_hifen_no_meio_da_altura_nao_junta():
    """O "all-time" do Aagaard saía "alLtime": o hífen fica no meio da altura do "l"."""
    boxes, cinza = _ponta_na_altura(24, 28)
    assert len(BoxService.juntar_fragmentos(boxes, cinza, _arbitro())) == len(boxes)


def test_o_apostrofo_acima_nao_junta():
    """O "don't" do Aagaard saía "dont": o apóstrofo começa bem acima do "t"."""
    boxes, cinza = _ponta_na_altura(0, 12)
    assert len(BoxService.juntar_fragmentos(boxes, cinza, _arbitro())) == len(boxes)


def test_o_pedaco_um_pouco_abaixo_do_topo_ainda_junta():
    """O braço partido não começa no pixel exato do topo: até `TOPO_DO_FRAGMENTO` da altura."""
    descida = int(BoxService.TOPO_DO_FRAGMENTO * 30)
    boxes, cinza = _ponta_na_altura(10 + descida, 20 + descida)
    assert len(BoxService.juntar_fragmentos(boxes, cinza, _arbitro())) == len(boxes) - 1


def test_sem_arbitro_nada_muda():
    boxes, cinza = _linha()
    assert BoxService.juntar_fragmentos(boxes, cinza, None) is boxes


def test_o_arbitro_so_le_o_par_suspeito():
    """Perguntar à rede por toda letra encostada custaria caro: só o par com fragmento."""
    boxes, cinza = _linha()
    arbitro = _arbitro()
    BoxService.juntar_fragmentos(boxes, cinza, arbitro)
    assert all(c <= {BRACO, PONTA} for c in arbitro.chamadas)
    assert len(arbitro.chamadas) == 3


def test_a_geracao_junta_so_com_arbitro(monkeypatch):
    chamadas = []
    original = BoxService.juntar_fragmentos

    def espiar(boxes, cinza, arbitro, *a, **k):
        chamadas.append(arbitro)
        return original(boxes, cinza, arbitro, *a, **k)

    monkeypatch.setattr(BoxService, "juntar_fragmentos", staticmethod(espiar))
    imagem = Image.fromarray(np.full((80, 200), 255, np.uint8))
    BoxService.generate_boxes_opencv(imagem)
    assert chamadas == []
    BoxService.generate_boxes_opencv(imagem, arbitro=lambda r: ("a", 0.99))
    assert len(chamadas) == 1
    BoxService.generate_boxes_opencv(imagem, arbitro=lambda r: ("a", 0.99),
                                     separar_colados=False)
    assert len(chamadas) == 1


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-v"]))
