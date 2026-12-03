"""
Testes da ED-24 (`docs/ROADMAP_EDITOR_SIGIL.md`; spec `SPEC_EDITOR_SIGIL.md` S-11, S-12,
S-13): a barra de status diz o caractere sob o cursor (nome Unicode e código — no livro de
xadrez é o que separa `⩲` de `±`) e tem um zoom; a mensagem passageira some sozinha; o
código se lê como no Sigil (linha atual que esmaece sem foco, calha que seleciona linhas,
espaços especiais à vista, quebra de linha no menu de contexto e lembrada, a pergunta do
mal-formado que conserta); e a validação é uma tabela ordenável, com a gravidade em cor,
que se exporta em CSV.

Rodar sem pytest:      python tests/test_editor_status_codigo_ed24.py
"""

import csv
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

from conftest import raiz_tk
from editor_ambiente import Janela
from ui.editor import janela as janela_mod
from ui.editor.codigo import EditorDeCodigo
from ui.editor.resultados import PainelDeResultados, Resultado


# ----------------------------------------------------------------------
# S-11: a barra de status
# ----------------------------------------------------------------------

def test_status_mostra_o_caractere_sob_o_cursor():
    with Janela() as t:
        j = t.j
        texto = t.texto
        texto.ir_para(texto.ordem[0], 0)
        texto.inserir("⩲")
        texto.texto.mark_set("insert", "insert-1c")
        j.atualizar()
        assert j.campos["caractere"].cget("text") == "⩲ PLUS SIGN ABOVE EQUALS SIGN U+2A72"
        j.executar("modo_codigo")
        editor = j.aba_ativa().widget
        linha = int(editor.texto.search("⩲", "1.0").split(".")[0])
        coluna = int(editor.texto.search("⩲", "1.0").split(".")[1])
        editor.ir_para(linha, coluna + 1)
        j.atualizar()
        assert "U+2A72" in j.campos["caractere"].cget("text")
        editor.texto.mark_set("insert", "end-1c")
        j.atualizar()
        assert j.campos["caractere"].cget("text") == ""                      # fim do texto: nada


def test_zoom_da_barra():
    with Janela() as t:
        j = t.j
        assert j.campos["zoom"].cget("text") == "100%"
        j.botoes_de_zoom["mais"].invoke()
        assert j.campos["zoom"].cget("text") != "100%"
        j.botoes_de_zoom["menos"].invoke()
        assert j.campos["zoom"].cget("text") == "100%"


def test_mensagem_passageira_some(monkeypatch):
    monkeypatch.setattr(janela_mod, "PRAZO_DO_STATUS_MS", 1)
    with Janela() as t:
        j = t.j
        j.status("Salvo.")
        assert j.campos["aviso"].cget("text") == "Salvo."
        j.after(30)
        j.update()
        assert j.campos["aviso"].cget("text") == ""


# ----------------------------------------------------------------------
# S-12: o código
# ----------------------------------------------------------------------

def _editor(texto="<p>um dois</p>\n<p>tres</p>\n<p>quatro</p>\n<p>cinco</p>\n"):
    raiz = raiz_tk()
    if raiz is None:
        pytest.skip("sem display")
    editor = EditorDeCodigo(raiz)
    editor.pack(fill="both", expand=True)
    editor.carregar(texto)
    return raiz, editor


def test_linha_atual_esmaece_sem_foco():
    raiz, editor = _editor()
    try:
        com_foco = editor._tema["linha_atual"]
        assert editor.texto.tag_cget("linha_atual", "background") == com_foco
        editor.texto.event_generate("<FocusOut>")
        assert editor.texto.tag_cget("linha_atual", "background") == editor._tema["calha_fundo"]
        editor.texto.event_generate("<FocusIn>")
        assert editor.texto.tag_cget("linha_atual", "background") == com_foco
    finally:
        raiz.destroy()


def test_calha_seleciona_linhas():
    raiz, editor = _editor()
    try:
        editor.selecionar_linhas(2, 3)
        assert editor.texto.index("sel.first") == "2.0" and editor.texto.index("sel.last") == "4.0"
        editor.selecionar_linhas(3, 1)                                      # arrastar para cima
        assert editor.texto.index("sel.first") == "1.0" and editor.texto.index("sel.last") == "4.0"
    finally:
        raiz.destroy()


@pytest.mark.gui
def test_clique_na_calha_seleciona_a_linha():
    raiz, editor = _editor()
    try:
        raiz.geometry("500x300+0+0")
        raiz.deiconify()
        raiz.update()
        y = editor.texto.dlineinfo("3.0")[1] + 2
        editor.calha.event_generate("<Button-1>", x=5, y=y)
        assert editor.texto.index("sel.first") == "3.0" and editor.texto.index("sel.last") == "4.0"
        y4 = editor.texto.dlineinfo("4.0")[1] + 2
        editor.calha.event_generate("<B1-Motion>", x=5, y=y4)
        assert editor.texto.index("sel.first") == "3.0" and editor.texto.index("sel.last") == "5.0"
    finally:
        raiz.destroy()


def test_espacos_especiais_marcados():
    raiz, editor = _editor("<p>a b c d e</p>\n")
    try:
        editor.sincronizar(tudo=True)
        faixas = editor.texto.tag_ranges("espaco_especial")
        marcados = [editor.texto.get(faixas[k], faixas[k + 1]) for k in range(0, len(faixas), 2)]
        assert marcados == [" ", " ", " "]                    # o espaço comum, não
        assert editor.texto.tag_cget("espaco_especial", "underline") in ("1", 1, True)
    finally:
        raiz.destroy()


def test_quebra_de_linha_do_codigo_no_contexto_e_lembrada():
    with Janela() as t:
        j = t.j
        j.executar("modo_codigo")
        menu = j.menus.contexto("codigo")
        rotulos = [menu.entrycget(k, "label") for k in range(menu.index("end") + 1) if menu.type(k) != "separator"]
        assert "Quebra automática de linha" in rotulos
        editor = j.aba_ativa().widget
        assert editor.texto.cget("wrap") == "none"                          # o código nasce sem quebra
        j.quebra_automatica(True)
        assert editor.texto.cget("wrap") == "word" and j._preferencia("quebra_codigo") is True
        j.executar("modo_texto")
        j.executar("modo_codigo")
        assert j.aba_ativa().widget.texto.cget("wrap") == "word"            # lembrada


def test_dividido_nasce_com_quebra():
    with Janela() as t:
        j = t.j
        j.executar("modo_dividido")
        assert j.aba_ativa().widget.texto.cget("wrap") == "word"
        assert j.variaveis["quebra_automatica"].get() is True


def test_mal_formado_ao_sair_do_codigo_oferece_consertar():
    with Janela() as t:
        j = t.j
        j.executar("modo_codigo")
        editor = j.aba_ativa().widget
        fim = editor.texto.search("</p>", "1.0")
        editor.texto.delete(fim, f"{fim}+4c")                              # um <p> sem fechar
        t.caixas.pergunta_resposta = False                                  # "Não": ir ao erro
        assert j.executar("modo_texto") == "codigo"
        assert "Consertar automaticamente" in t.caixas.chamadas[-1][1]
        t.caixas.pergunta_resposta = True                                   # "Sim": consertar e seguir
        assert j.executar("modo_texto") == "texto"


# ----------------------------------------------------------------------
# S-13: a validação em tabela
# ----------------------------------------------------------------------

def _painel():
    raiz = raiz_tk()
    if raiz is None:
        pytest.skip("sem display")
    painel = PainelDeResultados(raiz, gravidade=True, vazio="Nenhum problema encontrado.")
    painel.pack(fill="both", expand=True)
    return raiz, painel


ITENS = [Resultado("b.xhtml", "linha 20, col 1", "✖ RSC-005: erro", {"linha": 20, "gravidade": "ERROR"}),
         Resultado("a.xhtml", "linha 3, col 1", "⚠ HTM-010: aviso", {"linha": 3, "gravidade": "WARNING"}),
         Resultado("a.xhtml", "linha 100, col 1", "✖ RSC-012: outro", {"linha": 100, "gravidade": "ERROR"})]


def test_validacao_em_tabela_ordenavel_e_com_cor():
    raiz, painel = _painel()
    try:
        painel.definir(ITENS, "Validação")
        assert painel.arvore["columns"] == ("arquivo", "onde", "gravidade", "mensagem")
        linhas = [painel.arvore.item(i, "values") for i in painel.arvore.get_children()]
        assert [v[2] for v in linhas] == ["erro", "aviso", "erro"]
        assert painel.arvore.item(painel.arvore.get_children()[0], "tags") == ("erro",)
        painel.ordenar("onde")                                              # pela linha, como número
        assert [painel.itens[int(i)].dados["linha"] for i in painel.arvore.get_children()] == [3, 20, 100]
        painel.ordenar("onde")                                              # de novo: inverte
        assert [painel.itens[int(i)].dados["linha"] for i in painel.arvore.get_children()] == [100, 20, 3]
        painel.ordenar("arquivo")
        assert [painel.itens[int(i)].arquivo for i in painel.arvore.get_children()][0] == "a.xhtml"
        primeiro = painel.arvore.get_children()[0]
        painel.selecionar(int(primeiro))
        assert painel.selecionado() is painel.itens[int(primeiro)]          # ativar segue o item, não a posição
    finally:
        raiz.destroy()


def test_validacao_vazia_diz_que_nao_ha_problema():
    raiz, painel = _painel()
    try:
        painel.definir([], "Validação")
        filhos = painel.arvore.get_children()
        assert len(filhos) == 1 and "Nenhum problema encontrado." in painel.arvore.item(filhos[0], "values")
        assert len(painel) == 0 and painel.selecionado() is None and painel.ativar() is None
    finally:
        raiz.destroy()


def test_validacao_exporta_csv():
    raiz, painel = _painel()
    try:
        painel.definir(ITENS, "Validação")
        caminho = os.path.join(tempfile.mkdtemp(prefix="pbe-ed24-"), "validacao.csv")
        assert painel.exportar_csv(caminho) == 3
        with open(caminho, encoding="utf-8", newline="") as f:
            linhas = list(csv.reader(f))
        assert linhas[0] == ["Arquivo", "Onde", "Gravidade", "Mensagem"]
        assert linhas[1] == ["b.xhtml", "linha 20, col 1", "erro", "✖ RSC-005: erro"]
    finally:
        raiz.destroy()


def test_a_janela_usa_a_tabela_na_validacao():
    with Janela() as t:
        assert "gravidade" in t.j.validacao.arvore["columns"]
        assert "gravidade" not in t.j.resultados.arvore["columns"]          # Resultados fica como era


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
