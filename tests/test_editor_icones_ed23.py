"""
Testes da ED-23 (`docs/ROADMAP_EDITOR_SIGIL.md`; spec `SPEC_EDITOR_SIGIL.md` S-10; decisão D-1:
os ícones do Lucide): as barras levam ícone com dica, a dica diz o atalho que vale (o da
tabela da janela, com os do usuário), o ícone acompanha a escala da tela e a cor do tema, e
os SVG e a licença estão no projeto e no wheel.

Rodar sem pytest:      python tests/test_editor_icones_ed23.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

from conftest import raiz_tk
from editor_ambiente import Janela
from ui.editor import atalhos, icones

RAIZ = Path(__file__).resolve().parent.parent


def test_os_svg_e_a_licenca_estao_no_projeto():
    pasta = RAIZ / icones.PASTA
    for nome in set(icones.ICONES.values()):
        svg = (pasta / f"{nome}.svg").read_text(encoding="utf-8")
        assert "<svg" in svg and "currentColor" in svg and "<script" not in svg.lower(), nome
    licenca = (pasta / "LICENCA-lucide.txt").read_text(encoding="utf-8")
    assert "ISC License" in licenca and icones.VERSAO_LUCIDE in licenca


def test_os_png_de_cada_tema_e_tamanho_estao_no_projeto():
    import fitz

    for nome in set(icones.ICONES.values()):
        for tema_ in ("claro", "escuro"):
            for tamanho in icones.TAMANHOS:
                pix = fitz.Pixmap(str(RAIZ / icones.PASTA / "png" / tema_ / str(tamanho) / f"{nome}.png"))
                assert (pix.width, pix.height) == (tamanho, tamanho) and pix.alpha, (nome, tema_, tamanho)


@pytest.mark.parametrize("escala, tamanho", [(1.0, 16), (1.25, 20), (1.5, 24), (2.0, 32)])
def test_icone_acompanha_a_escala(escala, tamanho):
    assert icones.tamanho_para(escala) == tamanho


def test_o_svg_vira_png_na_cor_pedida():
    import fitz

    png = icones.desenhar((RAIZ / icones.PASTA / "save.svg").read_text(encoding="utf-8"), 20, "#E8EAED")
    pix = fitz.Pixmap(png)
    assert (pix.width, pix.height) == (20, 20) and pix.alpha
    opacos = [pix.pixel(x, y) for x in range(20) for y in range(20) if pix.pixel(x, y)[3] > 200]
    assert opacos and all(r > 180 and g > 180 and b > 180 for r, g, b, _a in opacos)   # o traço claro


def test_sem_o_png_o_botao_fica_com_o_texto(monkeypatch):
    raiz = raiz_tk()
    if raiz is None:
        pytest.skip("sem display")
    try:
        assert icones.Icones().imagem(raiz, "salvar", "claro", 20).width() == 20
        monkeypatch.setattr(icones, "caminho_do_png", lambda nome, tema_, t: RAIZ / "nao-existe" / f"{nome}.png")
        assert icones.Icones().imagem(raiz, "salvar", "claro") is None
        assert icones.Icones().imagem(raiz, "comando_sem_icone", "claro") is None
    finally:
        raiz.destroy()


def test_botoes_com_icone_e_dica_com_o_atalho():
    with Janela() as t:
        j = t.j
        salvar = j.barra_de_arquivo.botoes["salvar"]
        assert str(salvar.cget("image")) and str(salvar.cget("compound")) == "image"
        assert j.barra_de_arquivo.botoes["modo_texto"].cget("text") == "Texto"         # a vista fica em texto
        for barra in (j.barra_de_arquivo, j.barra_de_formatacao, j.barra_de_codigo):
            for comando, dica in barra.dicas.items():
                atalho = atalhos.acelerador(comando, j.tabela_de_atalhos)
                if atalho:
                    assert dica.texto.endswith(f"({atalho})"), (comando, dica.texto)
                assert dica.texto.count("(") <= 1 + dica.texto.count("F11"), (comando, dica.texto)


def test_a_dica_segue_o_atalho_do_usuario():
    with Janela() as t:
        j = t.j
        j.tabela_de_atalhos = atalhos.aplicar_sobreposicao(atalhos.TABELA, {"salvar": "<Control-Shift-K>"})
        assert j.barra_de_arquivo._dica_com_atalho("salvar", "Salvar (Ctrl+S)") == "Salvar (Ctrl+Shift+K)"


def test_o_icone_muda_de_cor_com_o_tema():
    with Janela() as t:
        j = t.j
        antes = str(j.barra_de_arquivo.botoes["salvar"].cget("image"))
        try:
            j.aplicar_tema("escuro")
            assert str(j.barra_de_arquivo.botoes["salvar"].cget("image")) != antes
        finally:
            j.aplicar_tema("claro")
        assert str(j.barra_de_arquivo.botoes["salvar"].cget("image")) == antes          # o do cache


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
