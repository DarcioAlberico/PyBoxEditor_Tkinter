"""
Testes da ED-22 (`docs/ROADMAP_EDITOR_SIGIL.md`; spec `SPEC_EDITOR_SIGIL.md` S-07, S-08,
S-09): o navegador mostra o que distingue os arquivos (o título, e o nome só quando o título
falta ou se repete), encurta no meio o que não cabe e diz na dica o caminho, a semântica e
as propriedades; aceita seleção múltipla, e excluir, juntar e marcar valem para todos os
escolhidos; e as abas têm menu de contexto, "aba seguinte/anterior" com volta e "Fechar as
outras", como no Sigil.

Rodar sem pytest:      python tests/test_editor_navegador_ed22.py
"""

import os
import sys
from tkinter import font as tkfont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

from conftest import raiz_tk
from core.editor import livro_ops, modelo as m
from editor_ambiente import Janela
from ui.editor import atalhos
from ui.editor.navegador import elidir


def _livro(*titulos):
    caps = [m.Capitulo(arquivo=f"Text/c{k}.xhtml", titulo=t,
                       blocos=[m.Paragrafo(trechos=[m.Trecho(texto=f"texto {k}")])])
            for k, t in enumerate(titulos, 1)]
    return m.Livro(capitulos=caps, metadados=m.Metadados(titulo="T", idioma="pt", identificador="urn:uuid:t"))


# ----------------------------------------------------------------------
# S-07: o rótulo, a elisão e a dica
# ----------------------------------------------------------------------

def test_rotulos_pelo_titulo_e_o_nome_so_quando_preciso():
    livro = _livro("Página 1", "Introdução", "Notas", "Notas", "")
    assert livro_ops.rotulos_do_navegador(livro) == {
        "Text/c1.xhtml": "Página 1", "Text/c2.xhtml": "Introdução",
        "Text/c3.xhtml": "Notas (c3.xhtml)", "Text/c4.xhtml": "Notas (c4.xhtml)",
        "Text/c5.xhtml": "c5.xhtml"}
    livro.capitulos[1].semantica = "bodymatter"
    assert livro_ops.rotulos_do_navegador(livro)["Text/c2.xhtml"] == "Introdução [bodymatter]"


def test_nome_longo_elidido_no_meio():
    raiz = raiz_tk()
    if raiz is None:
        pytest.skip("sem display")
    try:
        fonte = tkfont.nametofont("TkDefaultFont")
        texto = "Capítulo sete: a defesa siciliana no sistema Najdorf, variante envenenada"
        largura = fonte.measure(texto) // 2
        curto = elidir(texto, largura, fonte)
        assert "…" in curto and fonte.measure(curto) <= largura
        assert curto.startswith("Capítulo") and curto.endswith("envenenada")
        assert elidir("curto", 500, fonte) == "curto"
    finally:
        raiz.destroy()


def test_navegador_mostra_o_titulo_e_a_dica():
    with Janela() as t:
        j = t.j
        livro = j.projeto.livro
        rotulos = livro_ops.rotulos_do_navegador(livro)
        arvore = j.navegador
        for cap in livro.capitulos:
            assert arvore.item(cap.arquivo, "text") == rotulos[cap.arquivo]
        cap = livro.capitulos[0]
        cap.semantica = "bodymatter"
        cap.extras_do_item["properties"] = "svg"
        dica = j.painel_navegador.dica_de(cap.arquivo)
        assert cap.arquivo in dica and "(bodymatter)" in dica and "[svg]" in dica
        # os grupos que não são Texto nascem recolhidos
        assert arvore.item("grupo:Texto", "open") and not arvore.item("grupo:Estilos", "open")


# ----------------------------------------------------------------------
# S-08: seleção múltipla
# ----------------------------------------------------------------------

def _quatro_capitulos(t):
    j = t.j
    for titulo in ("Terceiro", "Quarto"):
        j.painel_navegador.selecionar(j.projeto.livro.capitulos[-1].arquivo)
        j.executar("novo_capitulo", titulo)
    return [c.arquivo for c in j.projeto.livro.capitulos]


def test_navegador_selecao_multipla():
    with Janela() as t:
        j = t.j
        caps = _quatro_capitulos(t)
        arvore = j.navegador
        assert str(arvore.cget("selectmode")) == "extended"
        arvore.selection_set([caps[3], "grupo:Texto", caps[1]])
        assert j.painel_navegador.selecionados() == [caps[1], caps[3]]     # na ordem da árvore, sem grupo


def test_juntar_os_marcados_na_ordem_da_espinha():
    with Janela() as t:
        j = t.j
        caps = _quatro_capitulos(t)
        livro = j.projeto.livro
        j.navegador.selection_set([caps[3], caps[1]])
        alvo = j.executar("juntar_selecionados")
        assert alvo == caps[1]
        assert [c.arquivo for c in livro.capitulos] == [caps[0], caps[1], caps[2]]
        textos = [m.texto_de(b) for b in livro.capitulo(caps[1]).blocos]
        assert any("Quarto" in tx for tx in textos)                      # o 4º entrou no 2º
        j.navegador.selection_set([caps[0]])
        assert j.executar("juntar_selecionados") is None                   # um só: erro de entrada
        assert "dois" in t.caixas.entradas()[-1]


def test_excluir_varios_confirma_com_a_contagem():
    with Janela() as t:
        j = t.j
        caps = _quatro_capitulos(t)
        livro = j.projeto.livro
        j.navegador.selection_set([caps[2], caps[3]])
        t.caixas.pergunta_resposta = False
        j.executar("excluir")
        assert len(livro.capitulos) == 4
        assert "2 arquivos" in t.caixas.chamadas[-1][1]
        t.caixas.pergunta_resposta = True
        j.navegador.selection_set([caps[2], caps[3]])
        j.executar("excluir")
        assert [c.arquivo for c in livro.capitulos] == caps[:2]
        # todos os capítulos, não: o livro precisa de um
        j.navegador.selection_set(caps[:2])
        j.executar("excluir")
        assert len(livro.capitulos) == 2 and "pelo menos um" in t.caixas.entradas()[-1]


def test_marcar_para_a_busca_vale_para_os_escolhidos():
    with Janela() as t:
        j = t.j
        caps = _quatro_capitulos(t)
        j.navegador.selection_set([caps[0], caps[2]])
        j.executar("marcar_arquivo")
        assert j.arquivos_marcados == {caps[0], caps[2]}


# ----------------------------------------------------------------------
# S-09: as abas
# ----------------------------------------------------------------------

def test_atalhos_das_abas():
    por_comando = {a.comando: a.sequencia for a in atalhos.TABELA}
    assert por_comando["aba_seguinte"] == "<Control-Shift-Next>"
    assert por_comando["aba_anterior"] == "<Control-Shift-Prior>"
    assert "fechar_outras" not in por_comando          # Ctrl+Alt+W (o do Sigil) é o AltGr+W do ABNT2: "?"
    assert por_comando["arquivo_seguinte"] == "<Alt-Next>" and por_comando["arquivo_anterior"] == "<Alt-Prior>"
    # o capítulo seguinte/anterior continua no Ctrl+PgDn/PgUp de sempre (decisão D-3)
    assert por_comando["capitulo_seguinte"] == "<Control-Next>"


def test_aba_seguinte_com_volta_e_fechar_as_outras():
    with Janela() as t:
        j = t.j
        caps = _quatro_capitulos(t)
        for arquivo in caps[:3]:
            j.abrir_capitulo(arquivo)
        abertas = [a.arquivo for a in j.abas.abas]
        j.abas.selecionar(j.abas.abas[-1])
        j.update()
        j.executar("aba_seguinte")
        assert j.aba_ativa() is j.abas.abas[0]                             # do fim volta ao começo
        j.executar("aba_anterior")
        assert j.aba_ativa() is j.abas.abas[-1]
        assert j.disponivel("fechar_outras")
        j.executar("fechar_outras")
        assert [a.arquivo for a in j.abas.abas] == [abertas[-1]]
        assert not j.disponivel("fechar_outras") and not j.disponivel("aba_seguinte")


def test_menu_da_aba():
    with Janela() as t:
        j = t.j
        caps = _quatro_capitulos(t)
        j.abrir_capitulo(caps[0])
        aba = j.abas.abas[0]
        menu = j.abas.menu_da_aba(aba)
        rotulos = [menu.entrycget(k, "label") for k in range(menu.index("end") + 1)
                   if menu.type(k) == "command"]
        assert rotulos == ["Fechar", "Fechar as outras", "Mostrar no navegador"]
        menu.invoke(2)
        assert j.painel_navegador.selecionado() == aba.arquivo
        n = len(j.abas.abas)
        j.abas.menu_da_aba(aba).invoke(0)
        assert len(j.abas.abas) == n - 1 and aba not in j.abas.abas


def test_alt_pgdn_vai_ao_arquivo_seguinte_do_navegador():
    with Janela() as t:
        j = t.j
        caps = _quatro_capitulos(t)
        j.painel_navegador.selecionar(caps[1])
        j.executar("arquivo_seguinte")
        assert j.painel_navegador.selecionado() == caps[2] and j.aba_ativa().arquivo == caps[2]
        j.executar("arquivo_anterior")
        assert j.painel_navegador.selecionado() == caps[1] and j.aba_ativa().arquivo == caps[1]


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
