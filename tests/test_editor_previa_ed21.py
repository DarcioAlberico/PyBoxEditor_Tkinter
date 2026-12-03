"""
Testes da ED-21 (`docs/ROADMAP_EDITOR_SIGIL.md`; spec `SPEC_EDITOR_SIGIL.md` S-06): a prévia
é um painel de primeira classe, como a do Sigil — `F10` (e o `F12` de sempre) a liga em
qualquer vista, também no modo texto; o título diz o arquivo; o clique num link da prévia
abre o alvo; e o atraso do redesenho vem das preferências.

Rodar sem pytest:      python tests/test_editor_previa_ed21.py
"""

import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

from core.editor import previa_story as ps
from editor_ambiente import Janela
from ui.editor import atalhos

XHTML = ('<?xml version="1.0" encoding="utf-8"?>\n<html xmlns="http://www.w3.org/1999/xhtml"><head><title>t</title>'
         '</head><body>\n<p>Antes <a href="cap2.xhtml#alvo">o link</a> depois.</p>\n<p>Sem link.</p>\n</body></html>')


def _centro(retangulo):
    x0, y0, x1, y1 = retangulo
    return (x0 + x1) / 2, (y0 + y1) / 2


# ----------------------------------------------------------------------
# O desenho sabe onde estão os links (core, sem Tk)
# ----------------------------------------------------------------------

def test_o_desenho_guarda_os_links():
    desenho = ps.desenhar(XHTML, "Text/cap1.xhtml")
    assert [(p, href) for p, _r, href in desenho.links] == [(0, "cap2.xhtml#alvo")]
    pagina, retangulo, href = desenho.links[0]
    assert desenho.link_em(pagina, *_centro(retangulo)) == "cap2.xhtml#alvo"
    x0, y0, x1, y1 = retangulo
    assert desenho.link_em(pagina, x0 - 5, y0) is None                     # ao lado do link
    assert desenho.link_em(pagina, x0 + 1, y1 + 30) is None                # no parágrafo de baixo


# ----------------------------------------------------------------------
# F10 em qualquer vista
# ----------------------------------------------------------------------

def test_f10_e_f12_ligam_a_previa_nos_dois_modos():
    ligados = {(a.sequencia, a.comando) for a in atalhos.TABELA}
    assert ("<F10>", "previa") in ligados and ("<F12>", "previa") in ligados
    modos = {a.sequencia: a.modos for a in atalhos.TABELA if a.comando == "previa"}
    assert modos["<F10>"] == atalhos.AMBOS and modos["<F12>"] == atalhos.AMBOS


def test_previa_em_qualquer_vista():
    with Janela() as t:
        j = t.j
        j.executar("modo_texto")
        aba = j.aba_ativa()
        previa = j.executar("previa")
        assert previa is not None and aba.dados.get("previa") is previa
        assert j.operacoes.vista_atual() == "texto"                       # continua o modo texto
        assert str(j.coluna_direita) not in j.paned.panes()                       # a prévia fica com o espaço
        assert previa.mostrar_agora() is True and previa.desenho is not None
        assert previa.rotulo.cget("text") == f"Prévia — {aba.arquivo}"
        # o que se digita no texto chega à prévia
        t.texto.ir_para(t.texto.ordem[0], 0)
        t.texto.inserir("Zebra ")
        assert previa._pendente is not None and "Zebra " in previa._resolver(previa._pendente)
        # desligar devolve a coluna da direita
        assert j.executar("previa") is None
        assert aba.dados.get("previa") is None and str(j.coluna_direita) in j.paned.panes()
        # no código, a mesma tecla é o Dividido
        j.executar("modo_codigo")
        assert j.executar("previa") is not None and j.operacoes.vista_atual() == "dividido"


# ----------------------------------------------------------------------
# O link da prévia abre o alvo
# ----------------------------------------------------------------------

@pytest.mark.parametrize("vista", ["texto", "dividido"])
def test_link_da_previa_abre_o_alvo(vista):
    with Janela() as t:
        j = t.j
        livro = j.projeto.livro
        primeiro = livro.capitulos[0].arquivo
        j.abrir_capitulo(primeiro, "texto")
        if vista == "dividido":
            j.executar("modo_dividido")
            previa = j.aba_ativa().dados["previa"]
        else:
            previa = j.executar("previa")
        previa.atraso_ms = 0
        assert previa.mostrar_agora() or previa.desenho is not None
        internos = [(p, r, h) for p, r, h in previa.desenho.links if h.startswith("cap2.xhtml")]
        assert internos, previa.desenho.links
        pagina, retangulo, _href = internos[0]
        escala = previa.px_por_pt()
        x, y = _centro(retangulo)
        fatia = previa.desenho.altura_pt * escala
        evento = SimpleNamespace(x=x * escala, y=pagina * fatia + y * escala - previa.canvas.canvasy(0))
        previa._clique(evento)
        aba = j.aba_ativa()
        assert aba.arquivo.endswith("cap2.xhtml")
        if aba.modo == "codigo":
            linha = int(aba.widget.texto.index("insert").split(".")[0])
            assert 'id="alvo"' in aba.widget.texto.get(f"{linha}.0", f"{linha}.end")
        else:
            bloco, _desloc = aba.widget.posicao()
            assert bloco == "alvo"


# ----------------------------------------------------------------------
# O atraso nas preferências
# ----------------------------------------------------------------------

def test_atraso_da_previa_vem_da_preferencia():
    with Janela() as t:
        j = t.j
        j.executar("modo_dividido")
        aberta = j.aba_ativa().dados["previa"]
        gravado = j.executar("preferencias", {"previa_ms": "1234"})
        assert gravado["previa_ms"] == 1234
        assert aberta.atraso_ms == 1234                                    # a aberta passa a usar
        j.executar("modo_codigo")
        j.executar("modo_dividido")
        assert j.aba_ativa().dados["previa"].atraso_ms == 1234             # e a nova nasce com ele
        with pytest.raises(ValueError):
            j.preferencias_controlador.preferencias({"previa_ms": "5"})


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
