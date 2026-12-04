"""
O corretor de prosa não estraga texto certo (ME-00b do motor de estrutura, M-61).

`livro._corrigir_prosa_contextual` corria depois da fusão, com vocabulário próprio (o
top-100k do wordfreq) e sem o léxico, e sobre a camada limpa do Dvoretsky fez 21 trocas,
todas erradas: capturas destruídas (`5.bxc7+–` → `5.bc7+–`), palavra certa trocada pela
comum mais parecida (`misjudging` → `judging`) e trocas diretas sem olhar a caixa (`Zhu
Chen` → `Zhu Then`, `IC` → `IT`). Desde a ME-00b ele tem duas partes: as normalizações,
que ficam, e a tabela direta, que vale só em palavra toda em minúsculas e nunca em token
com dígito ou figurina. A busca aproximada saiu: com essas regras ainda fez 15 trocas
erradas em 165 mil palavras (`scripts/medidas/controle_do_corretor.py`), e no corpus de
referência não fazia nenhuma.
"""

from __future__ import annotations

import sys

import pytest

from core import livro


def test_nao_toca_lance():
    """O token com dígito ou figurina é lance, casa ou número: a parte lexical não o vê."""
    linha = "5.bxc7+– cxd4–+ axb4 29.exf5 ♗tisfaction 1–0"
    assert livro._corrigir_prosa_contextual(linha) == linha
    assert livro._corrigir_palavras("buc 3ic ♗buc") == "but 3ic ♗buc"


def test_caixa():
    """A tabela vale só em palavra toda em minúsculas: nome, cabeçalho e sigla ficam."""
    assert livro._corrigir_prosa_contextual("Zhu Chen and Che at the IC") == \
        "Zhu Chen and Che at the IC"
    assert livro._corrigir_prosa_contextual("Whice is better; whice wins") == \
        "Whice is better; white wins"


def test_palavra_conhecida_fica():
    """As palavras certas que o corretor trocou no Dvoretsky saem como entraram."""
    linha = ("misjudging antiopposition tragicomedy problemist guideposts cruder unobvious "
             "masterstva payers arc che chen chis pointe")
    assert livro._corrigir_prosa_contextual(linha) == linha


def test_sem_busca_aproximada(monkeypatch):
    """Não há mais busca por palavra parecida: a deformação fora da tabela fica, e o
    corretor não precisa nem do `wordfreq` nem do `rapidfuzz`."""
    monkeypatch.setitem(sys.modules, "wordfreq", None)
    monkeypatch.setitem(sys.modules, "rapidfuzz", None)
    assert livro._corrigir_prosa_contextual("the quecn takes the rhe") == \
        "the quecn takes the the"
    assert not hasattr(livro, "_aproximar")


@pytest.mark.parametrize("texto", ["Black ¥ to move , and 17.♖e 1! wins", "of'a pawn"])
def test_as_normalizacoes_ficam(texto):
    """As normalizações não são lexicais e continuam: o `¥` da trama, a pontuação, a
    figurina com a casa, as frases."""
    saida = livro._corrigir_prosa_contextual(texto)
    assert saida == livro._corrigir_palavras(livro._normalizar_prosa(texto))
    assert "¥" not in saida and " ," not in saida and "♖e 1" not in saida
    assert "of'a" not in saida
