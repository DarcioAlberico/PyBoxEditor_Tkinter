"""
O livro do editor vira os itens neutros do motor de estrutura (ME-03, §4.2 e §4.5b da spec).

`core/editor/estrutura_do_livro.py` é o adaptador do caminho do editor: título, parágrafo e
diagrama viram `ItemDeTitulo`, `ItemDeTexto` e `ItemDeDiagrama`, com os sinais que o editor tem
(o estilo, o negrito e o itálico) e os que ele não tem em `None` — o motor nunca inventa sinal.
"""

from __future__ import annotations

import dataclasses

import pytest

from core.editor import modelo
from core.editor.estrutura_do_livro import itens_do_livro
from core.estrutura.itens import ItemDeDiagrama, ItemDeTexto, ItemDeTitulo, contexto_de


def _livro():
    blocos = [
        modelo.Titulo(trechos=[modelo.Trecho(texto="Partida 1")], nivel=2, id="t1"),
        modelo.Paragrafo(trechos=[modelo.Trecho(texto="1.e4 e5", negrito=True)], estilo="notacao",
                         id="p1"),
        modelo.Diagrama(fen="8/8/8/4k3/8/8/4K3/8 w - - 0 1", lado="b", numero=7, id="d1",
                        legenda=[modelo.Trecho(texto="Diagrama 7")]),
        modelo.Paragrafo(trechos=[modelo.Trecho(texto="prosa "),
                                  modelo.Trecho(texto="itálica", italico=True)], id="p2"),
    ]
    capitulo = modelo.Capitulo(arquivo="c1.xhtml", titulo="c1", blocos=blocos)
    vazio = modelo.Capitulo(arquivo="c0.xhtml", titulo="c0", blocos=[])
    return modelo.Livro(metadados=modelo.Metadados(titulo="x"), capitulos=[vazio, capitulo])


def test_itens_do_livro():
    titulo, lances, diagrama, prosa = itens_do_livro(_livro())
    assert isinstance(titulo, ItemDeTitulo) and titulo.nivel == 2
    assert (titulo.ancora.pagina, titulo.ancora.item, titulo.ancora.contexto) == (
        1, 0, contexto_de("Partida 1"))
    assert isinstance(lances, ItemDeTexto) and lances.chave == "p1"
    assert lances.sinais.negrito is True and lances.sinais.italico is False
    assert lances.sinais.estilo == "notacao" and lances.sinais.leitura == "editor"
    assert lances.sinais.corpo is None and lances.sinais.recuo is None
    assert isinstance(diagrama, ItemDeDiagrama)
    assert (diagrama.lado, diagrama.lado_origem, diagrama.rotulo) == ("b", "usuario", "7")
    assert diagrama.alternativas == () and diagrama.ancora.fim == len("Diagrama 7")
    assert prosa.sinais.negrito is False and prosa.sinais.italico is False


def test_itens_sao_congelados():
    titulo = itens_do_livro(_livro())[0]
    with pytest.raises(dataclasses.FrozenInstanceError):
        titulo.texto = "outro"
