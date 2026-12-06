"""
O cabeçalho de partida como sugestão com procedência (ME-06 do motor de estrutura, M-16).

`cabecalho.campos(texto)` lê os campos pela gramática — os jogadores com as iniciais antes ou
depois, o rating, o ECO, o resultado, o evento ou o lugar e o ano, o autor e o ano do estudo —, cada
um com a âncora no texto (invariante 23); o hífen sem espaço nunca separa os nomes de uma abertura;
um lado só não sai; nada nasce de dentro de parêntese nem do meio da prosa. A chave de índice do
jogador fica no editor, pela tabela de grafias.
"""

from __future__ import annotations

import json

import pytest

from core.estrutura.cabecalho import RE_PARTIDA_NUMERADA, campos


def _dict(texto):
    return {c.nome: c.valor for c in campos(texto)}


def test_campos_com_ancora():
    """Todo campo tem a âncora no texto: o valor é a fatia `texto[inicio:fim]`, e os campos não se
    sobrepõem; sem evidência, nenhum campo."""
    textos = ["Kasparov,G (2740) – Karpov,A (2700) [B44] 1.e4 c5", "11/6. Moiseev-Botvinnik, USSR ch 1931",
              "Kasparov – Karpov, Moscow 1985, 1-0", "K.Behting 1906"]
    for texto in textos:
        achados = campos(texto)
        assert achados, texto
        for c in achados:
            assert texto[c.inicio:c.fim] == c.valor and c.valor.strip() == c.valor and c.valor
        assert all(a.fim <= b.inicio for a, b in zip(achados, achados[1:]))
    assert campos("The king goes, as we taught, to f6.") == ()
    assert campos("") == ()


@pytest.mark.parametrize("texto, esperado", [
    ("G.Kasparov–A.Karpov", {"brancas": "G.Kasparov", "pretas": "A.Karpov"}),
    ("Kramnik-Kasparov, London 2000", {"brancas": "Kramnik", "pretas": "Kasparov", "lugar": "London",
                                       "ano": "2000"}),
    ("Kasparov,G (2740) – Karpov,A (2700) [B44]", {"brancas": "Kasparov,G", "rating_brancas": "2740",
                                                    "pretas": "Karpov,A", "rating_pretas": "2700", "eco": "B44"}),
    ("11/6. Moiseev-Botvinnik, USSR ch 1931", {"brancas": "Moiseev", "pretas": "Botvinnik", "evento": "USSR ch",
                                               "ano": "1931"}),
    ("Kasparov – Karpov, Moscow 1985, 1-0", {"brancas": "Kasparov", "pretas": "Karpov", "lugar": "Moscow",
                                             "ano": "1985", "resultado": "1-0"}),
    ("Polgar,J - Kasparov,G, Wijk aan Zee 2000 (1-0)", {"brancas": "Polgar,J", "pretas": "Kasparov,G",
                                                        "lugar": "Wijk aan Zee", "ano": "2000", "resultado": "1-0"}),
    ("Karpov, A. – Kasparov, G., Moscow 1985", {"brancas": "Karpov, A.", "pretas": "Kasparov, G.",
                                                "lugar": "Moscow", "ano": "1985"}),
    ("K.Behting 1906", {"autor": "K.Behting", "ano": "1906"}),
    ("1/12. R.Réti 1929", {"autor": "R.Réti", "ano": "1929"}),
    ("Botvinnik – Keres", {"brancas": "Botvinnik", "pretas": "Keres"}),
])
def test_formatos_reais(texto, esperado):
    """Os formatos dos livros: o `RE_CABECALHO` de antes perdia `G.Kasparov–A.Karpov` e
    `Kramnik-Kasparov, London 2000`, e no `Kasparov,G (2740) – Karpov,A (2700) [B44]` sobrava um
    lado só."""
    assert _dict(texto) == esperado


@pytest.mark.parametrize("texto", ["Caro-Kann Defence", "Nimzo-Indian Defence", "Richter-Rauzer Attack",
                                   "Smith-Morra Gambit", "Schliemann-Jaenisch Gambit"])
def test_abertura_com_nome_nao_e_jogador(texto):
    """O hífen sem espaço entre dois nomes de uma abertura com nome de gente não separa jogadores."""
    assert campos(texto) == ()


@pytest.mark.parametrize("texto", ["Kasparov – ", "Kasparov – 1.e4 e5", "White – Black", "Kasparov",
                                   "(13...Bd6 14.Nf5 Kasparov – Karpov, Moscow 1985, 1-0)",
                                   "In the game Kramnik-Kasparov, London 2000, White won.", "3. Bd3 – Bc2"])
def test_um_lado_so_nao_sai(texto):
    """Os jogadores saem os dois ou nenhum: um nome com o traço sozinho, as cores, o nome sem ano, o
    cabeçalho dentro do parêntese de uma variante (M-20 (g)) e o nome no meio da prosa não dão campo."""
    assert not any(c.nome in ("brancas", "pretas", "autor") for c in campos(texto))


def test_grafias():
    """A chave de índice do jogador fica no editor, pela tabela de grafias: as transliterações dão a
    mesma chave; a chave só se forma com o sobrenome e a inicial (ou o prenome) de um jogador só —
    `Polgar` são três, `Lasker` dois —; `Gukesh` é prenome; o nome que a tabela não conhece fica
    como antes. "Game 12" é delimitador por padrão próprio."""
    from core.editor.xadrez import CAMINHO_DAS_GRAFIAS, chave_de_jogador

    for nome in ("Alekhine", "Aljechin", "Alekhin", "A.Alekhine"):
        assert chave_de_jogador(nome) == "Alekhine, Alexander"
    for nome in ("G.Kasparov", "Kasparov,G", "Garry Kasparov", "Kasparov"):
        assert chave_de_jogador(nome) == "Kasparov, Garry"
    assert chave_de_jogador("Polgar") == ""
    assert chave_de_jogador("J.Polgar") == chave_de_jogador("Judit Polgar") == "Polgar, Judit"
    assert chave_de_jogador("S.Polgar") == ""
    assert chave_de_jogador("Lasker") == chave_de_jogador("E.Lasker") == ""
    assert chave_de_jogador("Gukesh") == "Dommaraju, Gukesh"
    assert chave_de_jogador("Fulano Silva") == "Silva, Fulano"
    assert chave_de_jogador("Kasparov", {"Kasparov": "G."}) == "Kasparov, G."
    dados = json.loads(CAMINHO_DAS_GRAFIAS.read_text(encoding="utf-8"))
    assert len({j["chave"] for j in dados["jogadores"]}) == len(dados["jogadores"])
    assert RE_PARTIDA_NUMERADA.match("Game 12") and RE_PARTIDA_NUMERADA.match("Partida 3")
    assert not RE_PARTIDA_NUMERADA.match("Game 12 was a draw")


def test_partida_numerada_delimita():
    """"Game 2" sozinho no parágrafo delimita (M-20 (d)): o `1.` que vem depois abre a partida nova em
    vez de voltar à de antes."""
    from core.estrutura import arvore
    from core.estrutura.itens import ItemDeTexto, ItemDeTitulo, Sinais

    sinais = Sinais(None, None, None, None, "", "imagem", "")
    textos = ["1.e4 e5 2.Nf3 Nc6", "Game 2", "1.d4 d5 2.c4"]
    itens = [ItemDeTitulo("Game 1", 1, None)] + [ItemDeTexto(t, (0, k), sinais) for k, t in enumerate(textos, 1)]
    partidas = arvore.arvore_do_livro(itens).partidas
    assert [[lance.san for lance in p.principal.lances] for p in partidas] == [["e4", "e5", "Nf3", "Nc6"],
                                                                               ["d4", "d5", "c4"]]
