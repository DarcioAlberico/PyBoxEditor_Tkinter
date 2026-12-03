"""
Testes da ED-26 (`docs/ROADMAP_EDITOR_SIGIL.md`; spec `SPEC_EDITOR_SIGIL.md` S-16, S-17,
S-18): o livro abre no primeiro capítulo de texto, não na capa; o painel Propriedades de um
parágrafo sem formatação direta mostra só o estilo e "Mais propriedades…"; e a vista em que
os capítulos abrem é preferência do usuário (Texto por padrão, decisão D-4).

Rodar sem pytest:      python tests/test_editor_primeira_impressao_ed26.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

from core.editor import epub, livro_ops, modelo as m
from editor_ambiente import Janela


def _livro(*caps):
    return m.Livro(capitulos=list(caps), metadados=m.Metadados(titulo="T", idioma="pt", identificador="urn:uuid:t"))


def _cap(arquivo, texto, **kw):
    return m.Capitulo(arquivo=arquivo, blocos=[m.Paragrafo(trechos=[m.Trecho(texto=texto)])], **kw)


LONGO = "Texto de verdade do capítulo. " * 10


# ----------------------------------------------------------------------
# S-16: o capítulo em que o livro abre
# ----------------------------------------------------------------------

def test_primeiro_capitulo_de_texto():
    capa = _cap("capa.xhtml", "—", semantica="cover")
    rosto = _cap("rosto.xhtml", "Título do livro")
    um = _cap("um.xhtml", LONGO)
    dois = _cap("dois.xhtml", LONGO)
    assert livro_ops.primeiro_capitulo_de_texto(_livro(capa, rosto, um, dois)) == "um.xhtml"
    dois.semantica = "bodymatter"                                         # a semântica manda
    assert livro_ops.primeiro_capitulo_de_texto(_livro(capa, rosto, um, dois)) == "dois.xhtml"
    assert livro_ops.primeiro_capitulo_de_texto(_livro(capa, rosto)) == "capa.xhtml"   # nada longo: o primeiro
    assert livro_ops.primeiro_capitulo_de_texto(_livro()) is None
    cru = m.Capitulo(arquivo="cru.xhtml", texto_cru="<html><body><p>" + LONGO + "</p></body></html>")
    assert livro_ops.primeiro_capitulo_de_texto(_livro(capa, cru)) == "cru.xhtml"


def test_a_janela_abre_no_primeiro_capitulo_de_texto():
    with Janela(abrir=False) as t:
        caminho = os.path.join(t.pasta, "com_capa.epub")
        epub.escrever(_livro(_cap("capa.xhtml", "—"), _cap("rosto.xhtml", "Título"), _cap("um.xhtml", LONGO)),
                      caminho)
        t.j.executar("abrir", caminho)
        assert t.j.aba_ativa().arquivo.endswith("um.xhtml")                # não a capa (o "—")


# ----------------------------------------------------------------------
# S-17: Propriedades resumidas
# ----------------------------------------------------------------------

def test_propriedades_resumidas_no_paragrafo_sem_formatacao():
    with Janela() as t:
        j = t.j
        painel = j.painel_de_propriedades
        simples = t.bloco(lambda b: isinstance(b, m.Paragrafo) and not b.alinhamento and not b.classe
                          and b.recuo_primeira_em is None and not b.id_persistente)
        t.texto.ir_para(simples.id, 0)
        painel.atualizar(forcar=True)
        assert painel.resumido and set(painel.variaveis) == {"estilo"}
        assert painel.botao_expandir is not None and painel.botao_expandir.cget("text") == "Mais propriedades…"
        painel.botao_expandir.invoke()
        assert not painel.resumido and "recuo_primeira_em" in painel.variaveis
        # quem define um campo escondido (o teste, um atalho) o vê aparecer
        painel.atualizar(forcar=True)
        painel._expandido_em = None
        painel._montar()
        assert painel.resumido
        painel.definir("antes_em", "1")
        assert not painel.resumido and painel.variaveis["antes_em"].get() == "1"


def test_propriedades_inteiras_quando_ha_formatacao_direta():
    with Janela() as t:
        painel = t.j.painel_de_propriedades
        simples = t.bloco(lambda b: isinstance(b, m.Paragrafo) and not b.alinhamento and not b.classe)
        t.texto.ir_para(simples.id, 0)
        t.j.executar("alinhar_centro")                                     # uma formatação direta
        painel.atualizar(forcar=True)
        assert not painel.resumido and "alinhamento" in painel.variaveis


# ----------------------------------------------------------------------
# S-18: a vista inicial
# ----------------------------------------------------------------------

@pytest.mark.parametrize("vista, modo, previa", [("texto", "texto", False), ("codigo", "codigo", False),
                                                 ("dividido", "codigo", True)])
def test_vista_inicial_da_preferencia(vista, modo, previa):
    with Janela() as t:
        j = t.j
        gravado = j.preferencias_controlador.preferencias({"vista_inicial": vista})
        assert gravado["vista_inicial"] == vista
        outro = next(c.arquivo for c in j.projeto.livro.capitulos if c.arquivo != j.aba_ativa().arquivo)
        aba = j.abrir_capitulo(outro)
        assert aba.modo == modo and (aba.dados.get("previa") is not None) == previa
        with pytest.raises(ValueError):
            j.preferencias_controlador.preferencias({"vista_inicial": "outra"})


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
