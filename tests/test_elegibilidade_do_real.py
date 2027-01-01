"""A elegibilidade do real ampliado (ME-02c, L-23 (a)): a página cujos recortes estão no treino é achada no
dpi em que eles nasceram, e a régua só vale se separa os dois controles."""
from __future__ import annotations

import json

import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from core import coleta
from core.services.box_service import BoxService
from scripts.medidas import elegibilidade_do_real as el


def _pagina(texto: str, escala: float = 1.0) -> np.ndarray:
    img = Image.new("L", (900, 300), 255)
    desenho = ImageDraw.Draw(img)
    fonte = ImageFont.load_default(40)
    for k, linha in enumerate(texto.split("\n")):
        desenho.text((30, 30 + 70 * k), linha, fill=0, font=fonte)
    if escala != 1.0:
        img = img.resize((round(900 * escala), round(300 * escala)), Image.Resampling.BICUBIC)
    return np.asarray(img)


def _impressoes(img: np.ndarray) -> set:
    return {coleta._impressao(img[b.y1:b.y2, b.x1:b.x2])
            for b in BoxService.generate_boxes_opencv(Image.fromarray(img))}


def test_a_pagina_vista_so_aparece_no_dpi_em_que_foi_coletada():
    pequena, grande = _pagina("White wins the game\nwith the knight"), _pagina("White wins the game\nwith the knight", 1.5)
    vistas = _impressoes(pequena)
    assert el.fracao_vista({300: grande}, vistas)["fracao"] < 0.2
    achada = el.fracao_vista({200: pequena, 300: grande}, vistas)
    assert achada["fracao"] == 1.0 and achada["dpi"] == 200 and achada["vistos"] == achada["caixas"] > 20


def test_a_caixa_deslocada_de_um_pixel_ainda_acha():
    img = _pagina("Black resigned")
    caixas = BoxService.generate_boxes_opencv(Image.fromarray(img))
    vistas = {coleta._impressao(np.ascontiguousarray(img[b.y1 + 1:b.y2 + 1, b.x1 - 1:b.x2 - 1])) for b in caixas}
    assert el.fracao_vista({300: img}, vistas)["fracao"] == 1.0
    assert el.fracao_vista({300: np.full((50, 50), 255, np.uint8)}, vistas)["fracao"] == 0.0


def test_o_recorte_liso_nao_conta():
    """A caixa de um ponto, deslocada, só pega papel: o recorte branco da base não faz a página vista."""
    img = np.full((120, 200), 255, np.uint8)
    for x in range(20, 180, 20):
        img[60:62, x:x + 2] = 0
    vistas = {coleta._impressao(np.full((2, 2), 255, np.uint8))}
    assert el.fracao_vista({300: img}, vistas)["fracao"] == 0.0
    # Com um recorte visto na mesma página, a conta segue gravável no `--gravar` (não vira tipo do numpy).
    img[10:40, 20:30] = 0
    img[20:25, 20:26] = 255
    vistas.add(coleta._impressao(img[10:40, 20:30]))
    achada = el.fracao_vista({300: img}, vistas)
    assert achada["vistos"] == 1 and json.loads(json.dumps(achada)) == achada


def test_as_impressoes_saem_do_disco_e_se_refazem_quando_a_base_muda(tmp_path, monkeypatch):
    monkeypatch.setenv("PYBOXEDITOR_TRAINING_DIR", str(tmp_path / "base"))
    monkeypatch.setenv("PYBOXEDITOR_REAL_AMPLIADO_DIR", str(tmp_path / "real"))
    monkeypatch.setattr(el, "QUARENTENAS", ())
    classe = tmp_path / "base" / "lower_a"
    classe.mkdir(parents=True)
    a, b = np.zeros((12, 9), np.uint8), np.full((12, 9), 77, np.uint8)
    cv2.imwrite(str(classe / "1.png"), a)
    assert el.impressoes_da_base(1) == {coleta._impressao(a)}
    cv2.imwrite(str(classe / "2.png"), b)
    assert el.impressoes_da_base(1) == {coleta._impressao(a), coleta._impressao(b)}
    # Em dia, sai do depósito: a pasta não se relê.
    monkeypatch.setattr(el, "_impressoes_da_pasta", lambda pasta: pytest.fail("releu a base"))
    assert len(el.impressoes_da_base(1)) == 2


def test_a_regua_so_vale_se_separa_os_controles():
    assert el.controles_separam([0.4, 0.5, 0.9], [0.0, 0.009])
    assert not el.controles_separam([0.1, 0.15, 0.9], [0.0])
    assert not el.controles_separam([0.4, 0.5, 0.9], [0.0, 0.01])
    assert not el.controles_separam([], [0.0])


def test_o_livro_com_uma_pagina_acima_e_parcialmente_visto():
    linhas = [{"pagina": 1, "fracao": 0.01}, {"pagina": 2, "fracao": 0.011}, {"pagina": 3, "fracao": 0.0}]
    assert el.resumir(linhas) == {"paginas": 3, "vistas": 1, "quais": [2], "maior": 0.011, "parcialmente_visto": True}
    assert not el.resumir(linhas[:1])["parcialmente_visto"]


def test_os_controles_sao_seis_de_cada_lado_e_reproduziveis():
    lados = el.paginas_de_controle()
    assert lados == el.paginas_de_controle()
    assert [len(set(v)) for v in lados.values()] == [6, 6]
    assert all(s.endswith(":N4_150") for s in lados["nao_vistas"]) and el.NAO_PROMOVIDA not in lados["vistas"]
