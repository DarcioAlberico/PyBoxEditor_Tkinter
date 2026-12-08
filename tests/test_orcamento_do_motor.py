"""O instrumento da L-16 (ME-05b): a forma canônica da `EstruturaDoLivro` se compara entre processos."""

from core.estrutura.modelo import EstruturaDoLivro, MarcaDeEstrutura
from scripts.medidas.medir_orcamento_do_motor import canonico, sha_da_estrutura


def _marca(funcao: str) -> MarcaDeEstrutura:
    return MarcaDeEstrutura(funcao, 0, "p1", "arvore", 0.5)


def test_dicionario_e_conjunto_sem_a_ordem_de_insercao():
    """A ordem de iteração de um dicionário ou de um conjunto não muda o SHA; a de uma tupla muda."""
    a = EstruturaDoLivro(marcas={1: _marca("lance"), 2: _marca("prosa")}, contagens={"a": 1, "b": 2})
    b = EstruturaDoLivro(marcas={2: _marca("prosa"), 1: _marca("lance")}, contagens={"b": 2, "a": 1})
    assert sha_da_estrutura(a) == sha_da_estrutura(b)
    assert canonico(frozenset({"x", "y"})) == canonico(frozenset({"y", "x"}))
    assert canonico(("x", "y")) != canonico(("y", "x"))


def test_valor_diferente_muda_o_sha():
    a = EstruturaDoLivro(contagens={"jogado_lido": 1})
    b = EstruturaDoLivro(contagens={"jogado_lido": 2})
    assert sha_da_estrutura(a) != sha_da_estrutura(b)
