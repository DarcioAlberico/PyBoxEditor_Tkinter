"""
Testes da ED-25 (`docs/ROADMAP_EDITOR_SIGIL.md`; spec `SPEC_EDITOR_SIGIL.md` S-14, S-15): o
tema claro ou escuro da janela inteira (decisão D-2), com o contraste dos tokens medido pela
razão da WCAG; e o editor de atalhos, que mostra o conflito pelo nome do outro comando e grava
o atalho do usuário por nome de comando, que vale ao reabrir.

Rodar sem pytest:      python tests/test_editor_aparencia_ed25.py
"""

import os
import sys
import tempfile
from tkinter import ttk
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

from config.settings import Settings
from conftest import raiz_tk
from editor_ambiente import Janela
from ui import tema
from ui.editor import atalhos
from ui.editor.dialogo_atalhos import EditorDeAtalhos
from ui.editor.janela import JanelaDoEditor


# ----------------------------------------------------------------------
# S-14: o tema da janela
# ----------------------------------------------------------------------

@pytest.mark.parametrize("nome", list(tema.TEMAS_DA_JANELA))
def test_contraste_dos_tokens(nome):
    t = tema.TEMAS_DA_JANELA[nome]
    for frente in ("texto", "secundario", "erro", "alerta", "ok", "andamento"):
        for fundo in ("fundo", "campo"):
            assert tema.razao_de_contraste(t[frente], t[fundo]) >= 4.5, (nome, frente, fundo)
    assert tema.razao_de_contraste(t["selecao_texto"], t["selecao"]) >= 4.5, nome
    assert tema.razao_de_contraste(t["texto"], t["botao"]) >= 4.5, nome
    assert tema.razao_de_contraste(t["foco"], t["fundo"]) >= 3.0, nome          # a borda de foco


def test_razao_de_contraste_conhecida():
    assert round(tema.razao_de_contraste("#000000", "#FFFFFF"), 1) == 21.0
    assert round(tema.razao_de_contraste("#777777", "#FFFFFF"), 2) == 4.48


def test_tema_escuro_pinta_a_janela():
    with Janela() as t:
        j = t.j
        estilo = ttk.Style(j)
        nativo = estilo.theme_use()
        try:
            gravado = j.preferencias_controlador.preferencias({"tema_janela": "escuro"})
            assert gravado["tema_janela"] == "escuro"
            escuro = tema.TEMAS_DA_JANELA["escuro"]
            assert estilo.theme_use() == "clam"
            assert estilo.lookup("TFrame", "background") == escuro["fundo"]
            assert estilo.lookup("Treeview", "background") == escuro["campo"]
            assert estilo.lookup("Erro.TLabel", "foreground") == escuro["erro"]
            assert estilo.lookup("Erro.TCombobox", "foreground") == escuro["erro"]   # o da busca, refeito
            assert estilo.configure("Negrito.Toolbutton")                            # o N/I/S/T, refeito
            assert j.cget("background") == escuro["fundo"]
            assert str(j.validacao.arvore.tag_configure("erro", "foreground")) == escuro["erro"]
            with pytest.raises(ValueError):
                j.preferencias_controlador.preferencias({"tema_janela": "roxo"})
        finally:
            j.aplicar_tema("claro")
        assert estilo.theme_use() == nativo
        assert estilo.lookup("Erro.TLabel", "foreground").upper() == tema.TEXTO_ERRO.upper()


# ----------------------------------------------------------------------
# S-15: os atalhos do usuário
# ----------------------------------------------------------------------

def test_sequencia_do_evento_e_rotulo():
    controle = 0x4
    assert atalhos.sequencia_do_evento(SimpleNamespace(keysym="K", state=controle | 0x1)) == "<Control-Shift-K>"
    assert atalhos.sequencia_do_evento(SimpleNamespace(keysym="k", state=controle)) == "<Control-k>"
    assert atalhos.sequencia_do_evento(SimpleNamespace(keysym="F5", state=0)) == "<F5>"
    assert atalhos.sequencia_do_evento(SimpleNamespace(keysym="Control_L", state=controle)) is None
    assert atalhos.rotulo_de_sequencia("<Control-Shift-K>") == "Ctrl+Shift+K"
    assert atalhos.rotulo_de_sequencia("<Alt-Next>") == "Alt+PageDown"


def test_sobreposicao_troca_e_tira_o_atalho():
    tabela = atalhos.aplicar_sobreposicao(atalhos.TABELA, {"salvar": "<Control-Shift-K>", "abrir": "",
                                                           "comando_que_nao_existe": "<F9>"})
    assert atalhos.acelerador("salvar", tabela) == "Ctrl+Shift+K"
    assert atalhos.acelerador("abrir", tabela) == ""
    assert not [a for a in tabela if a.comando == "comando_que_nao_existe"]
    assert atalhos.aplicar_sobreposicao(atalhos.TABELA, None) == list(atalhos.TABELA)


def test_editor_de_atalhos_mostra_conflito_e_atribuir_tira_do_outro():
    raiz = raiz_tk()
    if raiz is None:
        pytest.skip("sem display")
    gravados = []
    try:
        dialogo = EditorDeAtalhos(raiz, {}, ao_gravar=gravados.append)
        dialogo.escolher("salvar")
        conflitos = dialogo.definir_captura("<Control-o>")                       # o Ctrl+O de abrir
        assert conflitos == ["abrir"]
        assert "Conflita com:" in dialogo.var_conflito.get() and "Abrir" in dialogo.var_conflito.get()
        assert dialogo.atribuir()
        assert gravados[-1] == {"salvar": "<Control-o>", "abrir": ""}
        linhas = {comando: atalho for comando, _acao, atalho, _modo in dialogo.linhas()}
        assert linhas["salvar"] == "Ctrl+O" and linhas["abrir"] == ""
        dialogo.var_filtro.set("salvar")
        assert all("salvar" in c or "Salvar" in a for c, a, _x, _m in dialogo.linhas())
        dialogo.restaurar_tudo()
        assert gravados[-1] == {}
        dialogo.destroy()
    finally:
        raiz.destroy()


def test_atalho_do_usuario_sobrevive_ao_reabrir():
    pasta = tempfile.mkdtemp(prefix="pbe-ed25-")
    caminho = os.path.join(pasta, "settings.json")
    raiz = raiz_tk()
    if raiz is None:
        pytest.skip("sem display")
    try:
        j = JanelaDoEditor(raiz, settings=Settings(caminho))
        j.withdraw()
        j._gravar_preferencia("atalhos", {"salvar": "<Control-Shift-K>"})
        j.caixas.pergunta = lambda *a, **k: False
        j.fechar()
        j = JanelaDoEditor(raiz, settings=Settings(caminho))
        j.withdraw()
        assert atalhos.acelerador("salvar", j.tabela_de_atalhos) == "Ctrl+Shift+K"
        assert any("Control-Shift-Key-K" in s or "Control-Shift-K" in s for s in j.bind())
        assert j.disponivel("editar_atalhos")
        j.caixas.pergunta = lambda *a, **k: False
        j.fechar()
    finally:
        raiz.destroy()


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
