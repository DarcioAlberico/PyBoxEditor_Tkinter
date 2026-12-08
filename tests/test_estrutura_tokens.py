"""
Os tokens corrigidos do motor de estrutura (ME-03b, a lista fechada de desvios da spec §4.2).

A ME-03 levou o tokenizador da notação para o núcleo (`core/estrutura/tokens.py`) com os defeitos
de hoje, fixados pela tabela de paridade. A ME-03b os corrige, um a um, pela lista fechada de
desvios: cada desvio tem aqui o teste que o prova, e a linha da paridade que ele muda leva
`desvio: M-nn` com este teste. Desvio fora da lista é regressão.

Este arquivo cobre a M-10 (as grafias de avaliação), a M-11 (as ligaduras do modelo) e a M-12
(a peça bruta, os mapas e o inventário; as outras formas vêm nos commits seguintes).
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
    # Três frases no mesmo texto: cada `?` pela frase dele (os fins de frase se acham uma vez, L-16).
    tres = tokens.tokens("He played 12.Nf3? and lost. What about 23.Rxf7? Then. Why not 24.Qh5? It wins.")
    assert [t.ambiguo for t in tres if t.tipo == "nag"] == [False, True, True]


def test_cada_ramo_do_padrao_da_o_seu_tipo():
    """Cada ramo do padrão dá o seu tipo de token (o despacho pelo último grupo que casou, L-16), e
    todo grupo dos dois padrões tem ramo."""
    texto = "(D) [12.Nf3 Nc6] 13...Bb4+ 1 ♖e1!? P-K4 ♘ g8 W♔d1 e8=Q# 1-0 ±"
    assert [(t.tipo, t.texto) for t in tokens.tokens(texto, numero_sem_ponto=True)] == [
        ("diagrama", "(D)"), ("abre", "["), ("numero", "12."), ("lance", "Nf3"), ("lance", "Nc6"),
        ("fecha", "]"), ("numero", "13..."), ("lance", "Bb4+"), ("numero", "1"), ("lance", "♖e1"),
        ("nag", "!?"), ("descritiva", "P-K4"), ("lance_quebrado", "♘ g8"), ("colocacao", "W♔d1"),
        ("lance", "e8=Q#"), ("resultado", "1-0"), ("nag", "±")]
    for padrao in (tokens._RE_TOKEN, tokens._RE_TOKEN_SEM_PONTO):
        assert set(padrao.groupindex) <= set(tokens._RAMO_DO_GRUPO)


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
    """Um box `♗x` (ligadura da rede) continua um símbolo só, com a figurina de dentro traduzida:
    o `analisar` lê o `Bxc6`, que antes perdia, e quem conta um símbolo por box não se perde."""
    from core import notacao

    boxes = _boxes(["1", ".", "e", "4"], ["e", "5"], ["2", ".", "♘", "f", "3"], ["♘", "c", "6"],
                   ["3", ".", "♗", "b", "5"], ["a", "6"], ["4", ".", "♗x", "c", "6"])
    linha = notacao._linhas_de_boxes(boxes)[0]
    ligadura = [s for s in linha if s.indice == len(boxes) - 3]
    assert [s.char for s in ligadura] == ["Bx"]
    analise = notacao.analisar(boxes)
    assert [lance.texto for lance in analise.lances][-1] == "Bxc6"
    assert all(lance.situacao == "legal" for lance in analise.lances)
    # A correção nunca reescreve a ligadura pela metade.
    correcao = notacao.Correcao(len(boxes) - 3, "B", "N", "Bxc6", "Nxc6")
    assert notacao.aplicar(boxes, [correcao]) == 0 and boxes[-3].char == "♗x"


# ----------------------------------------------------------------------
# M-12, parte 1: a peça bruta, os mapas e o inventário
# ----------------------------------------------------------------------

def test_letra_desconhecida_nao_vira_peao():
    """`Cf3` era o lance de peão `f3`: a letra que o mapa inglês não tem sumia. Agora ela fica
    (`peca_bruta`), não tem `san` no mapa inglês, e no português é o cavalo."""
    for letra in "CDTLSAFP":
        (lance,) = [t for t in tokens.tokens(f"1.{letra}f3") if t.tipo == "lance"]
        assert (lance.texto, lance.peca_bruta, lance.san) == (f"{letra}f3", letra, ""), letra
    assert not replay.LinhaDeJogo().jogar("Cf3")
    portugues = replay.LinhaDeJogo(mapa=tokens.MAPAS["pt"])
    assert portugues.jogar("Cf3") and portugues.board.piece_at(chess.F3).symbol() == "N"


def test_R_rei_ou_torre_por_voto():
    """O `R` é torre em inglês e rei em português: decide o inventário do livro."""
    portugues = tokens.inventario(["1.e4 e5 2.Cf3 Cc6 3.Bb5 a6 4.Dxd4 Txd4 5.Re2"])
    assert portugues.idioma == "pt" and portugues.mapa["R"] == "K"
    ingles = tokens.inventario(["1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 4.Qxd4 Rxd4 5.Ke2"])
    assert ingles.idioma == "en" and ingles.mapa["R"] == "R"
    so_r_e_b = tokens.inventario(["Re1 Bb5 Re2 Bc4"] * 10)
    assert so_r_e_b.indeciso and so_r_e_b.mapa == tokens.MAPA_EN


def test_livro_de_figurinas_nao_e_indeciso():
    livro = tokens.inventario(["1.♘f3 ♘f6 2.c4 g6 3.♘c3 ♗g7 4.e4 d6 5.♗e2 O-O"])
    assert livro.idioma == "figurina" and not livro.indeciso


def test_inventario_sem_replay(monkeypatch):
    """O inventário decide pelas letras, sem jogar nada (o replay não é chamado)."""
    monkeypatch.setattr(replay.LinhaDeJogo, "jogar", lambda *a, **k: pytest.fail("jogou"))
    assert tokens.inventario(["1.Sf3 Sf6 2.Lb5 Dxd4 Tb1 Kf1"] * 5).idioma == "de"
    assert tokens.inventario(["1.Pf3 Pf6 2.Lb5 Dxd4 Tb1 Kf1"] * 5).idioma == "nl"
    assert tokens.inventario(["1.Cf3 Cf6 2.Fb5 Dxd4 Tb1 Rf1"] * 5).idioma == "fr"
    assert tokens.inventario(["1.Cf3 Cf6 2.Ab5 Dxd4 Tb1 Rf1"] * 5).idioma in ("es", "it")


def test_colocacao_por_idioma():
    """A letra de cor colada à figurina (`W♔d1`, `B♖h2`) é colocação de peças, e não lance."""
    for texto in ("W♔d1", "B♖h2", "N♕d8", "P♘c3", "S♗e7", "Z♖a1"):
        assert [t.tipo for t in tokens.tokens(texto)] == ["colocacao"], texto
    # A figurina sem letra de cor continua lance.
    assert [t.tipo for t in tokens.tokens("1.♔d1")] == ["numero", "lance"]


def test_citacao_em_outra_notacao():
    """Uma partida alemã citada num livro inglês: o mapa do livro falha, o alemão joga tudo."""
    lances = ["e4", "e5", "Sf3", "Sc6", "Lb5", "a6", "La4", "Sf6"]
    assert replay.idioma_local(lances, tokens.MAPA_EN) == "de"
    assert replay.idioma_local(["e4", "e5", "Nf3", "Nc6"], tokens.MAPA_EN) is None


def test_letra_latina_em_livro_de_figurinas():
    """Num livro de figurinas, a letra latina (`B` lido no lugar de `♗`) entra pelo mapa inglês,
    não vota, e nunca vira lance de peão."""
    texto = "1.♘f3 ♘f6 2.c4 g6 3.♘c3 ♗g7 4.e4 d6 5.Be2 O-O 6.♗e3 ♘bd7 7.♕d2 ♖e8"
    livro = tokens.inventario([texto])
    assert livro.idioma == "figurina"
    latina = [t for t in tokens.tokens(texto) if t.peca_bruta == "B"]
    assert [(t.texto, t.san) for t in latina] == [("Be2", "Be2")]


def test_voto_da_predicao_igual_ao_da_referencia():
    """Nas quatro páginas do corpus, a leitura do OCR vota o mesmo idioma que a referência."""
    referencias = RAIZ / "benchmarks" / "corpus_v2" / "references"
    predicoes = RAIZ / "benchmarks" / "corpus_v2" / "predictions"
    for referencia in sorted(referencias.glob("*.txt")):
        predicao = predicoes / referencia.name
        if not predicao.exists():
            continue
        certo = tokens.inventario([referencia.read_text(encoding="utf-8")])
        lido = tokens.inventario([predicao.read_text(encoding="utf-8")])
        assert (lido.idioma, lido.indeciso) == (certo.idioma, certo.indeciso), referencia.name


# ----------------------------------------------------------------------
# M-12, parte 2: a notação longa, o número das negras e a fronteira do lance
# ----------------------------------------------------------------------

def test_captura_dois_pontos():
    """`:` e `×` são captura, como o `x`."""
    lances = [t for t in tokens.tokens("Nxe5 B:e5 B×e5") if t.tipo == "lance"]
    assert [t.texto for t in lances] == ["Nxe5", "B:e5", "B×e5"]
    assert [t.san for t in lances] == ["Nxe5", "Bxe5", "Bxe5"]


def test_algebrica_longa():
    """`e2-e4`, `e2 – e4`, `Ng1-f3`, `e5xd6`: um token só, e a casa de origem confere o lance."""
    lances = [t.texto for t in tokens.tokens("1. e2 – e4 e7-e5 2.Ng1-f3 Nb8—c6") if t.tipo == "lance"]
    assert lances == ["e2 – e4", "e7-e5", "Ng1-f3", "Nb8—c6"]
    linha = replay.LinhaDeJogo()
    assert all(linha.jogar(lance) for lance in lances)
    # A casa de origem errada não joga, e sem letra de peça só peão: a diagonal a1-h8 não é lance.
    assert not replay.LinhaDeJogo().jogar("e3-e4")
    assert not replay.LinhaDeJogo().jogar("a1-h8")
    assert not replay.LinhaDeJogo().jogar("Nb1-d2")


def test_formas_do_numero_das_negras():
    for texto in ("12...Bd6", "12…Bd6", "12. ...Bd6", "12. …Bd6", "12 ...Bd6", "12. . . Bd6", "12..Bd6"):
        numero = [t for t in tokens.tokens(texto) if t.tipo == "numero"]
        assert [(t.numero, t.lado) for t in numero] == [(12, "b")], texto


def test_numero_sem_ponto():
    """`1 ♖e1!` (a Nunn) é número só no livro em que essa forma domina."""
    nunn = "1 ♖e1! ♔g5 2 ♖b2 ♖a1+ 3 ♔c2 ♔f5"
    assert [t.numero for t in tokens.tokens(nunn, numero_sem_ponto=True) if t.tipo == "numero"] == [1, 2, 3]
    assert [t for t in tokens.tokens(nunn) if t.tipo == "numero"] == []
    assert tokens.inventario([nunn]).numero_sem_ponto
    assert not tokens.inventario(["1.e4 e5 2.Nf3 Nc6 in round 3 e4"]).numero_sem_ponto


def test_placar_e_decimal_nao_sao_numero():
    assert tokens.tokens("won 2.5-1.5 and scored 1.5") == []
    assert [t for t in tokens.tokens("Kasparov 1985. ") if t.tipo == "numero"] == []


def test_fronteira_do_lance():
    """`g16` (o `gxh6` mal lido) não vira o lance `g1`: o lance termina sem dígito nem minúscula."""
    assert [t.texto for t in tokens.tokens("gxh6 g16 e4a") if t.tipo == "lance"] == ["gxh6"]


def test_lance_quebrado_so_candidato():
    """A figurina separada da casa (`♘ g8`) é `lance_quebrado`: candidato da M-21, nunca jogado."""
    toks = tokens.tokens("13.♘ g5 ♘e4")
    assert [(t.tipo, t.texto) for t in toks] == [("numero", "13."), ("lance_quebrado", "♘ g5"),
                                                ("lance", "♘e4")]


def test_D_e_diagrama():
    """O `(D)` é o diagrama no meio do texto, e não um parêntese que abre variante."""
    assert [t.tipo for t in tokens.tokens("1 ♔d1 (D) and now 1...♖b2")] == ["lance", "diagrama",
                                                                             "numero", "lance"]


@pytest.mark.parametrize("texto, mapa", [
    ("e8=Q", tokens.MAPA_EN), ("e8Q", tokens.MAPA_EN), ("e8(Q)", tokens.MAPA_EN), ("e8/Q", tokens.MAPA_EN),
    ("e8=♕", tokens.MAPA_EN), ("e8♕", tokens.MAPA_EN),
    ("e8=D", tokens.MAPAS["pt"]), ("e8D", tokens.MAPAS["pt"]), ("e8(D)", tokens.MAPAS["pt"]),
    ("e8/D", tokens.MAPAS["pt"]),
])
def test_promocao_quatro_formas(texto, mapa):
    """`=X`, `X`, `(X)` e `/X`, com as letras do idioma: um lance só, e o replay promove."""
    lances = [t for t in tokens.tokens(texto + "+", mapa=mapa) if t.tipo == "lance"]
    assert [t.texto for t in lances] == [texto + "+"]
    assert tokens.lance_em_san(lances[0].texto, mapa) == "e8=Q+"
    linha = replay.LinhaDeJogo(fen="7k/4P3/8/8/8/8/8/4K3 w - - 0 1", mapa=mapa)
    assert linha.jogar(lances[0].texto)
    assert linha.board.piece_at(chess.E8) == chess.Piece(chess.QUEEN, chess.WHITE)


def test_promocao_so_na_ultima_fila():
    """`e4N` é o lance `e4` com a novidade (`$146`), e não a promoção a cavalo."""
    saida = tokens.tokens("12.e4N")
    assert [(t.tipo, t.texto) for t in saida if t.tipo in ("lance", "nag")] == [("lance", "e4"), ("nag", "N")]
    assert [t.texto for t in tokens.tokens("exd1=N") if t.tipo == "lance"] == ["exd1=N"]


@pytest.mark.parametrize("texto", ["exd6 e.p.", "exd6e.p.", "exd6 e. p.+"])
def test_en_passant(texto):
    """O `e.p.` fica no lance, e o replay joga a captura en passant."""
    lances = [t for t in tokens.tokens(texto) if t.tipo == "lance"]
    assert [t.texto for t in lances] == [texto]
    assert tokens.lance_em_san(lances[0].texto).rstrip("+") == "exd6"
    linha = replay.LinhaDeJogo(fen="4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1")
    assert linha.jogar(lances[0].texto.rstrip("+"))
    assert linha.board.piece_at(chess.D5) is None


@pytest.mark.parametrize("texto", [
    "1.P-K4 P-K4 2.N-KB3 N-QB3 3.B-N5 P-QR3 4.BxN QPxB 5.O-O",
    "1.P-K4 P-K4 2.Kt-KB3 Kt-QB3 3.Q-R5ch",
    "1.P4R P4R 2.C3BR C3BD 3.B5C P3TD 4.BxC PDxB",
    "Melhor era 12.T1BD, e não 12.RxP?",
])
def test_descritiva(texto):
    """A descritiva (`P-K4`, `N-KB3`, `P4R`, `C3BR`, `RxP`) é reconhecida e fica fora do replay e
    do inventário: nenhum token dela é lance, e o inventário não conta letra nenhuma."""
    saida = tokens.tokens(texto)
    descritivas = [t.texto for t in saida if t.tipo == "descritiva"]
    lances = [t.texto for t in saida if t.tipo == "lance"]
    assert descritivas, texto
    assert lances in ([], ["O-O"]), lances
    inv = tokens.inventario([texto])
    assert inv.com_letra == 0 and inv.letras == ()


@pytest.mark.parametrize("texto", [
    "1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 4.Bxc6 dxc6 5.O-O f6",
    "W♔d1 W♔c1 B♖h8 W: Win (1 ♖e1!) B: Draw (1...♔h6/h8)",
    "The B-file and the N-B pair, Q-side play, a paper in A4 and a CD.",
    "1.Cf3 Cf6 2.Dxd4 Txd4 3.Rxd4",
])
def test_descritiva_nao_aparece_na_algebrica(texto):
    assert [t.texto for t in tokens.tokens(texto) if t.tipo == "descritiva"] == []
