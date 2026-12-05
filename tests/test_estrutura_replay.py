"""
O lance ancorado: só ele entra no replay (ME-03b do motor de estrutura, M-50, desvio 21).

Antes, todo token com forma de lance andava na linha do editor e no PGN: a casa em prosa ("the
knight on f3"), o `/X` das alternativas (`1...♔h6/h8`), o lance solto numa frase ("White should
play Rd1 here") e o placar "0-0". As formas são as reais da Nunn p237 e da Aagaard p30
(`tests/dados/estrutura/formas.json`); cada exclusão tem a sua linha.
"""

from __future__ import annotations

import json
from pathlib import Path

import chess
import pytest

from core.estrutura import cabecalho, replay, tokens

FORMAS = json.loads((Path(__file__).parent / "dados" / "estrutura" / "formas.json").read_text(encoding="utf-8"))


def _ancorados(texto: str, sem_ponto: bool = False) -> list[str]:
    toks = tokens.tokens(texto, numero_sem_ponto=sem_ponto)
    return [t.texto for t, sim in zip(toks, replay.ancorados(texto, toks)) if sim]


def _fora(texto: str, sem_ponto: bool = False) -> list[str]:
    toks = tokens.tokens(texto, numero_sem_ponto=sem_ponto)
    return [t.texto for t, sim in zip(toks, replay.ancorados(texto, toks)) if not sim and t.tipo == "lance"]


#: Por linha da `formas.json`: os lances que ficam fora do replay (o resto entra).
FORA_NA_NUNN = [["c3"], [], ["h8"], [], [], [], [], [], []]
FORA_NA_AAGAARD = [[], [], [], ["c6"], [], ["♗c3+"]]


@pytest.mark.parametrize("livro, fora, sem_ponto", [("nunn_p237", FORA_NA_NUNN, True),
                                                    ("aagaard_p30", FORA_NA_AAGAARD, False)])
def test_lance_ancorado(livro, fora, sem_ponto):
    """Nas formas reais: a colocação de peças (`W♖g1, ♙c3`: o `c3` do peão), o `/h8`, a casa solta ("knight on
    c6") e a ameaça (`threat of ...♗c3+`) ficam fora; todo lance com número ou na sequência entra."""
    linhas = FORMAS[livro]
    assert len(linhas) == len(fora)
    for texto, esperado in zip(linhas, fora):
        assert _fora(texto, sem_ponto) == esperado, texto


@pytest.mark.parametrize("texto, entra, fica_fora", [
    ("The knight on f3 is strong; after Nf3 the bishop goes to b5.", [], ["f3", "Nf3", "b5"]),
    ("White should play Rd1 here.", [], ["Rd1"]),
    ("Kasparov won in round 3 e4 was played.", [], ["e4"]),
    ("1.e4 e5 and the a1-h8 diagonal is open", ["e4", "e5"], ["a1-h8"]),
    ("1.e4 e5 the march h7-g6-f7 is slow", ["e4", "e5"], ["h7-g6", "f7"]),
    ("B: Draw (1...♔h6/h8)", ["♔h6"], ["h8"]),
    ("Rad1 Rfe1 Nbd2", ["Rad1", "Rfe1", "Nbd2"], []),
    ("1.e4 e5 2.Nf3 Nc6. Then White should play Rd1 here", ["e4", "e5", "Nf3", "Nc6"], ["Rd1"]),
])
def test_exclusoes_uma_por_linha(texto, entra, fica_fora):
    assert _ancorados(texto) == entra
    assert _fora(texto) == fica_fora


def test_reticencias_dentro_da_linha():
    """O `...X` entre `n.` e `n+1.` é a alternativa das negras; depois de "threat" ou antes de um
    número que não é `n+1`, é ameaça."""
    assert _ancorados("(24.Qg4 ...Kf8 25.Qh4)") == ["Qg4", "Kf8", "Qh4"]
    assert _fora("24.Qg4, threatening ...Kf8 25.Qh4") == ["Kf8"]
    assert _fora("24.Qg4 and ...Kf8 27.Qh4") == ["Kf8"]


def test_roque_solto_nao_ancora():
    assert _fora("the score was 0-0 at half time") == ["0-0"]
    assert _ancorados("12.O-O O-O-O 13.Kb1") == ["O-O", "O-O-O", "Kb1"]
    assert _ancorados("1.e4 e5 2.Nf3 Nc6 and then O-O") == ["e4", "e5", "Nf3", "Nc6", "O-O"]


def test_cabecalho_nao_casa_lances():
    """O `n. Nome – Nome` é cabeçalho só se nenhum dos dois lados tem forma de casa."""
    assert cabecalho.RE_CABECALHO.match("3. Bd3 – Bc2") is None
    assert cabecalho.RE_CABECALHO.match("12. e4 - d5") is None
    m = cabecalho.RE_CABECALHO.match("Kasparov – Karpov [B90]")
    assert (m.group("a"), m.group("b")) == ("Kasparov", "Karpov")
    m = cabecalho.RE_CABECALHO.match("8. Gashimov – Navara, Wijk aan Zee 2012")
    assert (m.group("a"), m.group("b")) == ("8. Gashimov", "Navara")


# ----------------------------------------------------------------------
# ME-04a, M-49: a posição de partida de um diagrama
# ----------------------------------------------------------------------

FEN_COM_REIS_E_TORRES = "r3k2r/pppq1ppp/2npbn2/2b1p3/2B1P3/2NPBN2/PPPQ1PPP/R3K2R w - - 0 1"


def test_roque_depois_do_diagrama():
    """O FEN do diagrama não diz se o rei andou: com rei e torre nas casas de origem, o roque se
    infere (um teto), e sai marcado `roque_inferido`."""
    avisos = []
    board = replay.posicao_de_partida(FEN_COM_REIS_E_TORRES, 9, "w", avisos=avisos)
    assert board.castling_xfen() == "KQkq" and avisos == ["roque_inferido"]
    assert board.parse_san("O-O") and board.fullmove_number == 9
    # Sem a torre na casa de origem, não há roque daquele lado.
    sem_torre = replay.posicao_de_partida("4k3/8/8/8/8/8/8/4K2R w - - 0 1", 30, "w")
    assert sem_torre.castling_xfen() == "K"


def test_roque_anulado_pelo_texto():
    for texto in ("White cannot castle any more.", "As brancas perderam o roque: perdeu o roque.",
                  "Weiß kann nicht mehr rochieren.", "Las blancas ya no puede enrocar."):
        board = replay.posicao_de_partida(FEN_COM_REIS_E_TORRES, 9, "w", texto_vizinho=texto)
        assert board.castling_xfen() == "-", texto


def test_en_passant_depois_do_diagrama():
    """O en passant só quando o lance seguinte o exige."""
    fen = "4k3/8/8/3pP3/8/8/8/4K3 w - - 0 1"
    board = replay.posicao_de_partida(fen, 30, "w", lance_seguinte="exd6")
    assert board.ep_square == chess.D6 and board.parse_san("exd6")
    assert replay.posicao_de_partida(fen, 30, "w", lance_seguinte="Kd2").ep_square is None


def test_numero_do_livro_no_fen():
    """O número e o lado do primeiro número depois do diagrama vão ao FEN, e o FEN do diagrama
    que confere com o replay sai do tabuleiro do replay (que sabe se o rei já andou)."""
    board = replay.posicao_de_partida("8/8/8/4k3/8/8/4K3/8 w - - 0 1", 41, "b")
    assert board.fen() == "8/8/8/4k3/8/8/4K3/8 b - - 0 41"
    do_replay = chess.Board()
    for lance in ("e4", "e5", "Ke2", "Ke7", "Ke1", "Ke8"):
        do_replay.push_san(lance)
    confere = replay.posicao_de_partida(do_replay.board_fen() + " w - - 0 1", 4, "w", replay=do_replay)
    assert confere.castling_xfen() == "-" and confere.fullmove_number == 4


def test_fen_invalido_nao_vira_inicial():
    for fen in ("", "lixo", "8/8/8/8/8/8/8/8 w - - 0 1", "4k3/8/8/8/8/8/8/4KK2 w - - 0 1",
                "4k3/8/8/8/8/8/8/P3K3 w - - 0 1"):
        assert replay.posicao_de_partida(fen, 1, "w") is None, fen


def test_lado_pula_a_hipotese():
    """O lado e o número saem do primeiro número depois do diagrama, pulando o que está entre
    parênteses e o lance hipotético."""
    assert replay.numero_depois_do_diagrama("41...Kd5 42.Kd3") == (41, "b")
    assert replay.numero_depois_do_diagrama("(41.Kd3? Kd5) 41...Kf5!") == (41, "b")
    assert replay.numero_depois_do_diagrama("If 30.Rd1 Rxd1+, but 30...Kg7! is better") == (30, "b")
    assert replay.numero_depois_do_diagrama("Black to move.") == (None, "")
    assert replay.numero_depois_do_diagrama("1 ♖e1! ♔g5") == (1, "w")


# ----------------------------------------------------------------------
# ME-04a, M-66: o replay é linear
# ----------------------------------------------------------------------

def test_historico_igual_a_varredura():
    """O dicionário dá as mesmas candidatas, na mesma ordem, que a varredura linear de antes."""
    board = chess.Board()
    historico = replay.HistoricoDePosicoes()
    lista = []
    for lance in ("e4", "e5", "Nf3", "Nc6", "Bb5", "a6"):
        chave = (board.fullmove_number, board.turn)
        historico.guardar(*chave, board)
        lista.append((*chave, board.copy()))
        board.push_san(lance)
    for alvo in ((2, True), (3, False), (1, True), (4, True)):
        antes = [b.fen() for n, brancas, b in reversed(lista) if (n, brancas) == alvo]
        if (board.fullmove_number, board.turn) == alvo:
            antes.insert(0, board.fen())
        assert [b.fen() for b in historico.candidatas(board, alvo)] == list(dict.fromkeys(antes))


def test_replay_linear():
    """20 mil lances pela linha, com a foto de cada posição no histórico, em até 3× o tempo de um
    laço de `push_san` medido no mesmo processo (o absoluto oscilaria no runner Linux)."""
    import time

    ida = ["Nf3", "Nf6", "Ng1", "Ng8"]
    lances = ida * 5000

    inicio = time.perf_counter()
    board = chess.Board()
    for lance in lances:
        board.push_san(lance)
        board.clear_stack()
    laco = time.perf_counter() - inicio

    inicio = time.perf_counter()
    linha = replay.LinhaDeJogo()
    historico = replay.HistoricoDePosicoes()
    for lance in lances:
        historico.guardar(linha.board.fullmove_number, linha.board.turn, linha.board)
        assert linha.jogar(lance)
    motor = time.perf_counter() - inicio
    assert motor <= 3 * laco + 0.05, (motor, laco)


def test_editor_monta_o_diagrama_pela_posicao_de_partida():
    """No editor (M-49), o segmento que começa num diagrama sai com o lado, o roque e o número do
    livro: o "Validar" deixa de acusar `1...Kd5` e `9.O-O`, e o PGN leva o FEN completo. O diagrama
    que não é posição não vira a posição inicial: a partida fica de fora, com o aviso."""
    from core.editor import modelo, pgn_io, xadrez

    def blocos(fen, texto):
        return [modelo.Diagrama(fen=fen, numero=1, id="d"),
                modelo.Paragrafo(trechos=[modelo.Trecho(texto=texto)], estilo="notacao", id="p")]

    negras = blocos("8/8/8/4k3/8/8/4K3/8 w - - 0 1", "1...Kd5 2.Kd3 Kc5")
    assert xadrez.segmentos(negras)[0].fen_inicial == "8/8/8/4k3/8/8/4K3/8 b - - 0 1"
    assert xadrez.validar(negras) == []
    roque = blocos("r3k2r/pppq1ppp/2npbn2/2b1p3/2B1P3/2NPBN2/PPPQ1PPP/R3K2R w - - 0 1", "9.O-O O-O-O 10.a3")
    assert xadrez.segmentos(roque)[0].fen_inicial.endswith("w KQkq - 0 9")
    assert xadrez.validar(roque) == []

    sem_rei = blocos("8/8/8/4k3/8/8/8/8 w - - 0 1", "1.e4 e5")
    segmento = xadrez.segmentos(sem_rei)[0]
    assert segmento.sem_posicao and xadrez.validar(sem_rei) == []
    assert xadrez.posicao_apos(sem_rei, (1, 7)).avisos == ["o diagrama não é uma posição"]
    cap = modelo.Capitulo(arquivo="c.xhtml", titulo="c", blocos=sem_rei)
    relatorio = pgn_io.RelatorioDeConversao(formato="pgn")
    assert pgn_io.texto_do_capitulo(cap, relatorio=relatorio) == ""
    assert any("não é uma posição" in aviso for aviso in relatorio.avisos)
