"""
Testes da ED-20 (`docs/ROADMAP_EDITOR_SIGIL.md`; spec `SPEC_EDITOR_SIGIL.md` S-03, S-04):
a coluna da direita (Propriedades e Xadrez) é da vista Texto — no Código e no Dividido ela
sai e o editor ganha a largura, como no Sigil, onde a janela se organiza em volta do código
e da prévia —; a largura dela volta quando o texto volta; e as larguras das duas colunas
laterais ficam no layout gravado e são aplicadas depois do primeiro desenho da janela.

Rodar sem pytest:      python tests/test_editor_vistas_ed20.py
"""

import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

from config.settings import Settings
from conftest import raiz_tk
from editor_ambiente import Janela
from ui.editor.janela import ORDEM_DOS_PAINEIS, JanelaDoEditor


def _na_janela(j, widget) -> bool:
    return str(widget) in j.paned.panes()


def _largura_da_direita(j) -> int:
    return j.paned.winfo_width() - j.paned.sashpos(len(j.paned.panes()) - 2)


# ----------------------------------------------------------------------
# S-03: a coluna da direita acompanha a vista
# ----------------------------------------------------------------------

def test_coluna_da_direita_acompanha_a_vista():
    with Janela() as t:
        j = t.j
        j.executar("modo_texto")
        assert _na_janela(j, j.coluna_direita)
        j.executar("modo_codigo")
        assert not _na_janela(j, j.coluna_direita)
        # a escolha do usuário não muda: os painéis continuam "à vista" para quando o texto voltar
        assert j.paineis["propriedades"].visivel and j.paineis["xadrez"].visivel
        assert j.layout()["paineis"]["propriedades"] is True
        j.executar("modo_dividido")
        assert not _na_janela(j, j.coluna_direita)
        j.executar("modo_texto")
        assert _na_janela(j, j.coluna_direita) and str(j.quadro_xadrez) in j.direita.panes()


@pytest.mark.gui
def test_f6_no_codigo_nao_vai_a_painel_escondido():
    with Janela() as t:
        j = t.j
        j.deiconify()
        j.focus_force()
        j.update()
        j.mostrar_painel("busca", True)
        j.executar("modo_codigo")
        j.update()
        percorridos = set()
        for _ in range(len(ORDEM_DOS_PAINEIS) + 1):
            percorridos.add(j.executar("painel_seguinte"))
            j.update()
        assert "propriedades" not in percorridos and "xadrez" not in percorridos
        assert "editor" in percorridos and "navegador" in percorridos
        j.withdraw()


def test_sem_aba_a_coluna_da_direita_fica():
    with Janela(abrir=False) as t:
        assert _na_janela(t.j, t.j.coluna_direita)


@pytest.mark.gui
def test_a_largura_da_direita_volta_com_o_texto():
    with Janela() as t:
        j = t.j
        j.geometry("1280x648+0+0")
        j.deiconify()
        j.update()
        j.executar("modo_texto")
        j.update()
        j.paned.sashpos(1, j.paned.winfo_width() - 430)
        j.update()
        antes = _largura_da_direita(j)
        assert abs(antes - 430) <= 8
        j.executar("modo_codigo")
        j.update()
        editor = j.aba_ativa().widget.texto.winfo_width()
        assert editor >= 0.55 * j.winfo_width(), editor           # S-03: o código ganha a largura
        j.executar("modo_texto")
        j.update()
        assert abs(_largura_da_direita(j) - antes) <= 8
        j.withdraw()


# ----------------------------------------------------------------------
# S-04: as larguras gravadas, aplicadas depois do mapa
# ----------------------------------------------------------------------

def _janela(caminho):
    raiz = raiz_tk()
    if raiz is None:
        pytest.skip("sem display")
    j = JanelaDoEditor(raiz, settings=Settings(caminho))
    j.geometry("1280x648+0+0")
    return raiz, j


def _fechar(raiz, j):
    j.caixas.pergunta = lambda *a, **k: False
    j.fechar()
    raiz.destroy()


@pytest.mark.gui
def test_layout_grava_e_restaura_as_colunas():
    pasta = tempfile.mkdtemp(prefix="pbe-ed20-")
    caminho = os.path.join(pasta, "settings.json")
    try:
        raiz, j = _janela(caminho)
        j.deiconify()
        j.update()
        j.paned.sashpos(0, 210)
        j.update()
        j.paned.sashpos(1, j.paned.winfo_width() - 400)
        j.update()
        colunas = j.layout()["colunas"]
        assert abs(colunas["esquerda"] - 210) <= 8 and abs(colunas["direita"] - 400) <= 8
        _fechar(raiz, j)
        assert Settings(caminho).get("editor")["layout"]["colunas"] == colunas
        raiz, j = _janela(caminho)
        # antes do mapa, nada se aplica (a janela ainda não tem geometria)
        j.deiconify()
        j.update()
        assert abs(j.paned.sashpos(0) - colunas["esquerda"]) <= 8
        assert abs(_largura_da_direita(j) - colunas["direita"]) <= 8
        _fechar(raiz, j)
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


@pytest.mark.gui
def test_divisoria_fora_da_faixa_volta_ao_padrao():
    pasta = tempfile.mkdtemp(prefix="pbe-ed20-")
    try:
        fora = os.path.join(pasta, "fora.json")
        s = Settings(fora)
        s.set("editor", {"layout": {"versao": 16, "geometria": "", "paineis": {}, "barras": {},
                                    "colunas": {"esquerda": 5000, "direita": 3}}})
        s.save()
        raiz, j = _janela(fora)
        j.deiconify()
        j.update()
        # os dois valores foram descartados, e as colunas ficaram onde o `ttk` as pôs
        assert j._larguras_das_colunas == {}
        total = j.paned.winfo_width()
        assert 0 < j.paned.sashpos(0) < 0.45 * total
        assert _largura_da_direita(j) >= j.COLUNA_MINIMA
        # e o layout gravado de novo já não leva os valores de fora da faixa
        assert all(j.COLUNA_MINIMA <= v <= 0.45 * total for v in j.layout()["colunas"].values())
        _fechar(raiz, j)
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
