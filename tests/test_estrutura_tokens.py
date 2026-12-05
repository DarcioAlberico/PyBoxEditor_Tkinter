"""
Os tokens corrigidos do motor de estrutura (ME-03b, a lista fechada de desvios da spec §4.2).

A ME-03 levou o tokenizador da notação para o núcleo (`core/estrutura/tokens.py`) com os defeitos
de hoje, fixados pela tabela de paridade. A ME-03b os corrige, um a um, pela lista fechada de
desvios: cada desvio tem aqui o teste que o prova, e a linha da paridade que ele muda leva
`desvio: M-nn` com este teste. Desvio fora da lista é regressão.

Este arquivo cobre a M-10 (as grafias de avaliação) e a M-11 (as ligaduras do modelo); a M-12
vem nos commits seguintes.
"""

from __future__ import annotations

import json
from pathlib import Path

import chess
import pytest

from core.estrutura import replay, tokens

RAIZ = Path(__file__).resolve().parents[1]
FORMAS = json.loads((RAIZ / "tests" / "dados" / "estrutura" / "formas.json").read_text(encoding="utf-8"))


def _tipos(texto: str) -> list[tuple[str, str]]:
    return [(t.tipo, t.texto) for t in tokens.tokens(texto)]


# ----------------------------------------------------------------------
# M-10: as grafias de avaliação
# ----------------------------------------------------------------------

@pytest.mark.parametrize("grafia,codigo", FORMAS["grafias"], ids=lambda x: str(x))
def test_grafia_para_nag(grafia, codigo):
    """Toda grafia da lista fecha num código, colada ao lance ou solta logo depois dele (pela
    saída de `tokens()`); o NAG de lado sai do replay, e a ambígua (`=`, `∞`, `oo`) não sai."""
    for texto in (f"14.Nf5{grafia} Qd4", f"14.Nf5 {grafia} Qd4"):
        if grafia == "oo" and " oo" in texto:
            continue                                 # o `oo` só vale colado ao lance
        if grafia == "N" and " N " in texto:
            continue                                 # o `N` solto é a letra do cavalo
        nags = [t for t in tokens.tokens(texto) if t.tipo == "nag"]
        assert [t.texto for t in nags] == [grafia], (texto, _tipos(texto))
    if grafia in tokens.NAG_DE_LADO:
        assert tokens.codigo_nag(grafia) is None
        assert tokens.codigo_nag_de_lado(grafia, brancas_jogaram=codigo != 22) == codigo
    elif grafia in ("=", "∞", "oo"):
        assert tokens.codigo_nag(grafia) is None
    else:
        assert tokens.codigo_nag(grafia) == codigo


def test_mais_menos_colado_nao_e_xeque():
    """`Rxe4+-` é o lance e `$18`, não xeque seguido de um traço perdido."""
    assert _tipos("18.Rxe4+- and wins") == [("numero", "18."), ("lance", "Rxe4"), ("nag", "+-")]
    assert _tipos("18.Rxe4 +-") == [("numero", "18."), ("lance", "Rxe4"), ("nag", "+-")]


def test_xeque_e_negras_ganham():
    """`Qe1+-+` é xeque mais `$19`: a forma mais longa a partir da direita."""
    assert _tipos("35.Qe1+-+") == [("numero", "35."), ("lance", "Qe1+"), ("nag", "-+")]


def test_novidade_colada():
    """`N` depois de um lance completo, sem casa a seguir, é a novidade (`$146`)."""
    assert _tipos("12.Nf3N Nbd7") == [("numero", "12."), ("lance", "Nf3"), ("nag", "N"),
                                      ("lance", "Nbd7")]
    assert tokens.codigo_nag("N") == 146


def test_cruz_pelo_replay():
    """`†` e `‡` ficam no lance; o replay diz se são xeque, mate ou nota de rodapé."""
    assert _tipos("12.Qh5† Ke7") == [("numero", "12."), ("lance", "Qh5†"), ("lance", "Ke7")]
    assert tokens.lance_em_san("Qh5†") == "Qh5"
    board = chess.Board("rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2")
    assert replay.sentido_da_cruz(board, "Qh5†") == "nota"       # não dá xeque: é nota
    mate = chess.Board()
    for lance in ("e4", "e5", "Bc4", "Nc6", "Qh5", "Nf6"):
        mate.push_san(lance)
    assert replay.sentido_da_cruz(mate, "Qxf7‡") == "mate"
    xeque = chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 0 1")
    assert replay.sentido_da_cruz(xeque, "Ra8†") == "xeque"
    assert replay.LinhaDeJogo(xeque.fen()).jogar("Ra8†")


def test_nag_de_lado_pelo_replay():
    """O NAG de lado não tem código no token: `⨀` é de quem tem a vez depois do lance, os
    outros de quem jogou; sem replay, o símbolo fica no comentário."""
    assert tokens.codigo_nag("⨀") is None and tokens.codigo_nag("↑") is None
    assert tokens.codigo_nag_de_lado("⨀", brancas_jogaram=True) == 23
    assert tokens.codigo_nag_de_lado("⨀", brancas_jogaram=False) == 22
    assert tokens.codigo_nag_de_lado("↑", brancas_jogaram=True) == 36
    assert tokens.codigo_nag_de_lado("⇄", brancas_jogaram=False) == 133
    assert tokens.codigo_nag_de_lado("±", brancas_jogaram=True) is None


def test_pergunta_nao_e_erro():
    """O `?` colado ao último lance de uma frase interrogativa é pontuação."""
    pergunta = [t for t in tokens.tokens("Good. What about 23.Rxf7? Then") if t.tipo == "nag"]
    assert [(t.texto, t.ambiguo) for t in pergunta] == [("?", True)]
    erro = [t for t in tokens.tokens("He played 23.Rxf7? and lost") if t.tipo == "nag"]
    assert [(t.texto, t.ambiguo) for t in erro] == [("?", False)]


def test_resultado_com_travessao():
    for resultado in ("1-0", "1–0", "0—1", "½–½", "1/2–1/2", "½-½"):
        assert _tipos(f"40.Qh7# {resultado}")[-1] == ("resultado", resultado), resultado


def test_grafia_nova_nao_engole_a_prosa():
    """`oo` só colado ao lance; o `N` só sem casa depois; a prosa fica."""
    assert _tipos("a good move") == []
    assert _tipos("14.Nf5 Nf3") == [("numero", "14."), ("lance", "Nf5"), ("lance", "Nf3")]


def test_toda_saida_da_skaknew_tem_destino():
    """Todo símbolo que a SkakNew escreve (M-54) é peça, captura, NAG, NAG de lado ou fica na
    prosa de propósito (os sem código na tabela do padrão)."""
    from core import pdf_nativo

    sem_codigo = {"‖", ">", "⧉", "⦂", "◪", "▚", "—", "↻", "⇗", "⇔", "⊞", "⊥", "✕", "∟", "△", "⟪",
                  "⟫", "⯺", "⯻", "⯼", "⯽", "○-○", "○○", "◯", "♁"}
    for tecla, simbolo in pdf_nativo.FIGURINAS_SKAKNEW.items():
        destino = (simbolo in tokens.FIGURINAS or simbolo in ("♙", "x")
                   or tokens.codigo_nag(simbolo) is not None or simbolo in tokens.NAG_DE_LADO
                   or simbolo in tokens.NAGS_AMBIGUOS or simbolo in sem_codigo)
        assert destino, (tecla, simbolo)


# ----------------------------------------------------------------------
# M-11: as ligaduras do modelo
# ----------------------------------------------------------------------

def _boxes(*palavras, conf=0.99):
    """Uma linha de boxes: cada item da palavra é um box (`"♗x"` é um box só, uma ligadura)."""
    from core.box_model import BoxEntry

    saida, x = [], 0
    for palavra in palavras:
        for glifo in palavra:
            saida.append(BoxEntry(glifo, x, 0, x + 10, 20, confidence=conf, source="neural"))
            x += 11
        x += 30
    return saida


def test_ligaduras_do_modelo():
    """Um box `♗x` (ligadura da rede) vira um símbolo por caractere, a figurina traduzida, todos
    presos ao mesmo box: o `analisar` lê o `Bxc6`, que antes perdia."""
    from core import notacao

    boxes = _boxes(["1", ".", "e", "4"], ["e", "5"], ["2", ".", "♘", "f", "3"], ["♘", "c", "6"],
                   ["3", ".", "♗", "b", "5"], ["a", "6"], ["4", ".", "♗x", "c", "6"])
    linha = notacao._linhas_de_boxes(boxes)[0]
    ligadura = [s for s in linha if s.indice == len(boxes) - 3]
    assert [s.char for s in ligadura] == ["B", "x"]
    analise = notacao.analisar(boxes)
    assert [lance.texto for lance in analise.lances][-1] == "Bxc6"
    assert all(lance.situacao == "legal" for lance in analise.lances)
    # A correção nunca reescreve a ligadura pela metade.
    correcao = notacao.Correcao(len(boxes) - 3, "B", "N", "Bxc6", "Nxc6")
    assert notacao.aplicar(boxes, [correcao]) == 0 and boxes[-3].char == "♗x"
