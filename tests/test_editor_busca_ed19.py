"""
Testes da ED-19 (`docs/ROADMAP_EDITOR_SIGIL.md`; spec `SPEC_EDITOR_SIGIL.md` S-01, S-02,
S-05): a Busca sempre tem onde digitar, diz o resultado na própria faixa, `Esc` a
recolhe, o regex é conferido enquanto se digita — e a régua da janela
(`scripts/medidas/medir_janela_do_editor.py`) mede o que a spec diz.

Rodar sem pytest:      python tests/test_editor_busca_ed19.py
"""

import json
import os
import subprocess
import sys
import tempfile
import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

import editor_livros
from conftest import raiz_tk
from core.editor import epub
from editor_ambiente import Janela
from ui.editor import busca as busca_ui
from ui.editor.busca import PainelDeBusca

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _painel_visivel(largura: int, altura: int = 200):
    janela = raiz_tk()
    if janela is None:
        pytest.skip("sem display")
    painel = PainelDeBusca(janela, ao_executar=lambda _c: None)
    painel.pack(fill="both", expand=True)
    janela.geometry(f"{largura}x{altura}+0+0")
    janela.deiconify()
    janela.update()
    return janela, painel


# ----------------------------------------------------------------------
# S-01: os campos nunca somem
# ----------------------------------------------------------------------

@pytest.mark.gui
@pytest.mark.parametrize("largura", [480, 600, 800, 1280])
def test_busca_tem_campo_em_qualquer_largura(largura):
    janela, painel = _painel_visivel(largura)
    try:
        for campo in (painel.campo_texto, painel.campo_substituto):
            assert campo.winfo_ismapped(), largura
            assert campo.winfo_width() >= 200, (largura, campo.winfo_width())
        # todo botão visível cabe inteiro no painel (nenhum cortado pela borda direita)
        for comando, botao in painel.botoes.items():
            assert botao.winfo_ismapped(), (largura, comando)
            # nem esmagado na altura (o `grid` guardava o `rowspan` da disposição anterior)
            assert botao.winfo_height() >= botao.winfo_reqheight(), (largura, comando, botao.winfo_height())
            direita = botao.winfo_rootx() + botao.winfo_width() - painel.winfo_rootx()
            assert direita <= painel.winfo_width(), (largura, comando, direita, painel.winfo_width())
        # e cabe na altura que o caderno de baixo costuma ter. Só a partir de 600 px, a largura do
        # caderno na janela: mais estreito, as opções descem mais fileiras (no Linux, com as fontes
        # mais largas, 202 px a 480) e a busca pede ao caderno a altura de que precisa (`_dar_altura`).
        if largura >= 600:
            assert painel.winfo_reqheight() <= 180, (largura, painel.winfo_reqheight())
    finally:
        janela.destroy()


def test_os_comandos_de_pouco_uso_ficam_no_menu_mais():
    janela = raiz_tk()
    if janela is None:
        pytest.skip("sem display")
    chamados = []
    try:
        painel = PainelDeBusca(janela, ao_executar=chamados.append)
        rotulos = [painel.menu_mais.entrycget(k, "label") for k in range(painel.menu_mais.index("end") + 1)]
        assert rotulos == ["Substituir e localizar", "Contar", "Listar"]
        painel.menu_mais.invoke(1)
        assert chamados == ["contar_ocorrencias"]
        assert set(painel.botoes) == {"localizar_proximo", "localizar_anterior", "substituir_atual",
                                      "substituir_todos"}
    finally:
        janela.destroy()


# ----------------------------------------------------------------------
# S-02: o resultado na faixa, e Esc recolhe
# ----------------------------------------------------------------------

def test_faixa_de_busca_diz_o_resultado(monkeypatch):
    monkeypatch.setattr(busca_ui, "PRAZO_DO_RESULTADO_MS", 1)
    with Janela() as t:
        j = t.j
        j.executar("localizar")
        j.busca.definir(texto="página", escopo="capitulo", circular=True)
        j.executar("contar_ocorrencias")
        dito = j.busca.var_resultado.get()
        assert "ocorrência(s)" in dito and dito == j.campos["aviso"].cget("text")
        j.busca.definir(texto="xyzzy-nada")
        assert j.executar("localizar_proximo") is None
        assert "não encontrado" in j.busca.var_resultado.get()
        j.after(30)
        j.update()
        assert j.busca.var_resultado.get() == ""          # apagado depois do prazo


@pytest.mark.gui
def test_esc_recolhe_a_busca():
    with Janela() as t:
        j = t.j
        j.deiconify()
        j.focus_force()
        j.executar("localizar")
        j.update()
        assert j.paineis["busca"].visivel and j._painel_com_foco() == "busca"
        j.executar("escape")
        j.update()
        assert not j.paineis["busca"].visivel
        assert j.focus_get() is j.aba_ativa().widget.texto
        # com o foco no editor, Esc não fecha a busca aberta
        j.executar("localizar")
        j.update()
        j.foco_no_editor()
        j.update()
        assert j._painel_com_foco() == "editor"
        j.executar("escape")
        j.update()
        assert j.paineis["busca"].visivel
        j.withdraw()


# ----------------------------------------------------------------------
# S-05: o regex conferido ao digitar
# ----------------------------------------------------------------------

def test_regex_invalido_avisa_ao_digitar():
    janela = raiz_tk()
    if janela is None:
        pytest.skip("sem display")
    try:
        painel = PainelDeBusca(janela, ao_executar=lambda _c: None)
        painel.definir(regex=True)
        painel.var_texto.set("a(b")
        assert painel._conferencia is not None             # a conferência espera a pessoa parar de digitar
        painel.conferir_regex()
        assert painel.erro_do_regex is not None
        assert painel.erro_do_regex.startswith("Regex inválido:") and "posição 1" in painel.erro_do_regex
        assert painel.campo_texto.cget("style") == "Erro.TCombobox"
        assert painel.var_resultado.get() == painel.erro_do_regex
        painel.var_texto.set("a(b)")
        painel.conferir_regex()
        assert painel.erro_do_regex is None and painel.campo_texto.cget("style") != "Erro.TCombobox"
        assert painel.var_resultado.get() == ""
        # sem Regex, o mesmo texto é literal e não tem erro
        painel.var_texto.set("a(b")
        painel.definir(regex=False)
        painel.conferir_regex()
        assert painel.erro_do_regex is None
    finally:
        janela.destroy()


# ----------------------------------------------------------------------
# A régua da janela (spec §6)
# ----------------------------------------------------------------------

@pytest.mark.gui
def test_medir_janela_do_editor():
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("sem display")
    pasta = tempfile.mkdtemp(prefix="pbe-ed19-")
    caminho = os.path.join(pasta, "livro.epub")
    epub.escrever(editor_livros.livro_completo(), caminho)
    saida = subprocess.run([sys.executable, os.path.join("scripts", "medidas", "medir_janela_do_editor.py"),
                            caminho, "--geometria", "1280x648"], capture_output=True, text=True, cwd=RAIZ,
                           timeout=180, encoding="utf-8")
    assert saida.returncode == 0, saida.stderr
    medidas = json.loads(saida.stdout)
    assert list(medidas["vistas"]) == ["texto", "texto_previa", "codigo", "dividido", "dividido_busca"]
    assert medidas["vistas"]["texto_previa"]["previa"] is not None
    for nome, vista in medidas["vistas"].items():
        assert vista["editor"] is not None, nome
    assert medidas["vistas"]["dividido"]["previa"] is not None
    assert medidas["vistas"]["texto"]["campo_localizar"] is None          # o caderno nasce recolhido
    assert medidas["vistas"]["dividido_busca"]["campo_localizar"][0] >= 200


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
