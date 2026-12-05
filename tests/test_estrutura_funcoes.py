"""
A função da linha na árvore: principal, variante e comentário (ME-04a do motor de estrutura, M-13).

Os parênteses e o número que retrocede decidem o que é variante; o `(D)` é o diagrama, e não uma
variante vazia; o rótulo de ramo (`a)`, `A1)`, `W3a)`) abre irmãos no número que vem a seguir, e não
fecha nada; o `n)` cujo lance não tem onde jogar é número de exercício; o `)` sozinho no começo do
parágrafo é o fecho que caiu na linha seguinte; e, no bloco `a) / b)`, o parágrafo sem rótulo que
volta ao ponto do ramo é a principal (retomada).
"""

from __future__ import annotations

import json
from pathlib import Path

from core.estrutura import arvore
from core.estrutura.itens import ItemDeDiagrama, ItemDeTexto, ItemDeTitulo, Sinais

FORMAS = json.loads((Path(__file__).parent / "dados" / "estrutura" / "formas.json").read_text(encoding="utf-8"))
_SINAIS = Sinais(None, None, None, None, "", "editor", "notacao")


def _arvore(*partes):
    itens = []
    for k, p in enumerate(partes):
        if p.startswith("t:"):
            itens.append(ItemDeTitulo(p[2:], 1, None))
        elif p.startswith("d:"):
            itens.append(ItemDeDiagrama(p[2:], None, "", "", "", "", (), None))
        else:
            itens.append(ItemDeTexto(p, (0, k), _SINAIS))
    return arvore.arvore_do_livro(itens)


def _linha(variante):
    return [lance.san for lance in variante.lances]


def _ramos(variante):
    return {lance.san: [(_linha(v), v.rotulo, v.coordenada) for v in filhas]
            for lance, filhas in zip(variante.lances, variante.filhas) if filhas}


def test_formas():
    """Os rótulos das formas reais da Nunn (`W2)`, `W3)`, `W3a)`) são rótulos de ramo, e nenhuma
    linha das duas páginas derruba a árvore."""
    rotulos = [arvore.rotulo_de_ramo(texto) for texto in FORMAS["nunn_p237"]]
    assert {"W2", "W3", "W3a"} <= set(rotulos)
    assert arvore.rotulo_de_ramo("e4) 2.Nf3") == ""
    for livro in ("nunn_p237", "aagaard_p30"):
        arvore.arvore_do_livro([ItemDeTexto(t, (0, k), _SINAIS) for k, t in enumerate(FORMAS[livro])])


def test_D_e_diagrama():
    """O `(D)` não é variante vazia: a linha segue."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 (D) 2...Nc6 3.Bb5").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5"]
    assert _ramos(partida.principal) == {}


def test_rotulo_de_ramo():
    """`a)` e `b)` abrem irmãos no ponto do número, e o `)` do rótulo não fecha nada; sem retomada,
    os ramos rotulados são coordenados (§4.6c (d))."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb5", "a) 3...a6 4.Ba4 Nf6", "b) 3...Nf6 4.O-O").partidas
    assert _linha(partida.principal)[:5] == ["e4", "e5", "Nf3", "Nc6", "Bb5"]
    linha_a = _linha(partida.principal)[5:]
    assert linha_a == ["a6", "Ba4", "Nf6"]
    (ramo_b,) = _ramos(partida.principal)["a6"]
    assert ramo_b[0] == ["Nf6", "O-O"] and ramo_b[1] == "b"


def test_numero_de_exercicio_nao_e_ramo():
    """`2)` cujo lance não tem candidata na partida corrente é número de exercício: abre a partida
    do exercício, e não um ramo da anterior."""
    saida = _arvore("t:Soluções", "1) 1.e4 e5 2.Nf3 Nc6", "d:8/8/8/4k3/8/8/4K3/8 w - - 0 1",
                    "2) 41.Kd3 Kd5 42.Ke3")
    assert [_linha(p.principal) for p in saida.partidas] == [["e4", "e5", "Nf3", "Nc6"],
                                                             ["Kd3", "Kd5", "Ke3"]]
    assert not [s for s in saida.suspeitas if s.codigo in ("lance_ilegal", "numero_fora_de_ordem")]


def test_fecha_na_linha_seguinte():
    """O `)` sozinho no começo do parágrafo é o fecho de uma variante que caiu na linha seguinte."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 (2.Bc4 Nf6 3.d3", ") 2...Nc6 3.Bb5").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5"]
    assert _ramos(partida.principal)["Nf3"][0][0] == ["Bc4", "Nf6", "d3"]


def test_continuacao_sem_rotulo():
    """O parágrafo sem rótulo cujo número continua o ramo aberto o continua; o que volta ao ponto
    do ramo é a principal (retomada), e os ramos rotulados ficam como irmãos dela."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb5", "a) 3...a6 4.Ba4", "4...Nf6 5.O-O",
                       "b) 3...d6 4.d4", "3...Nf6 4.O-O Nxe4").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5", "Nf6", "O-O", "Nxe4"]
    ramos = _ramos(partida.principal)["Nf6"]
    assert (["a6", "Ba4", "Nf6", "O-O"], "a", False) in ramos
    assert (["d6", "d4"], "b", False) in ramos
