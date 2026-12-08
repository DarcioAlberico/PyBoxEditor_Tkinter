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

from core.estrutura import arvore, cabecalho, replay, tokens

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
    laço de `push_san` medido no mesmo processo (o absoluto oscilaria no runner Linux).

    Cada laço vale o **melhor de três**, com o coletor rodado antes: medido uma vez só, o runner
    ruidoso da CI dava ao laço de referência 0,13 s numa rodada e 0,32 s na seguinte, e a razão saía
    de 1,4 (a de uma máquina quieta, no 3.12 e no 3.13) para 3,2 e 7×."""
    import gc
    import time

    ida = ["Nf3", "Nf6", "Ng1", "Ng8"]
    lances = ida * 5000

    def laco_de_push() -> float:
        gc.collect()
        inicio = time.perf_counter()
        board = chess.Board()
        for lance in lances:
            board.push_san(lance)
            board.clear_stack()
        return time.perf_counter() - inicio

    def laco_do_replay() -> float:
        gc.collect()
        inicio = time.perf_counter()
        linha = replay.LinhaDeJogo()
        historico = replay.HistoricoDePosicoes()
        for lance in lances:
            historico.guardar(linha.board.fullmove_number, linha.board.turn, linha.board)
            assert linha.jogar(lance)
        return time.perf_counter() - inicio

    laco = min(laco_de_push() for _ in range(3))
    motor = min(laco_do_replay() for _ in range(3))
    assert motor <= 3 * laco + 0.05, (motor, laco)


def _pelo_python_chess(board: chess.Board, san: str):
    try:
        return board.parse_san(san)
    except chess.AmbiguousMoveError:
        return "ambiguo"
    except ValueError:
        return "ilegal"


#: As posições que o jogo ao acaso quase não dá: a promoção (com e sem captura), o en passant, dois
#: cavalos que alcançam a mesma casa (um deles cravado), quatro damas e os roques com e sem direito.
POSICOES_DO_PARSE_SAN = (
    "1n2k3/P1P5/8/8/8/8/5p1p/4K1N1 w - - 0 1",
    "1n2k3/P1P5/8/8/8/8/5p1p/4K1N1 b - - 0 1",
    "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2",
    "4k3/8/8/8/1N3N2/8/8/4K3 w - - 0 1",
    "4k3/4r3/8/8/2N1N3/8/8/4K3 w - - 0 1",
    "4k3/8/8/8/2Q1Q3/8/2Q1Q3/4K3 w - - 0 1",
    "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
    "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1",
    "r3k2r/8/8/8/8/8/8/R3K2R w - - 0 1",
)


def _sans_para(board: chess.Board, sorteio) -> set[str]:
    """Cada lance legal escrito de várias formas (com e sem a cruz, a casa de origem inteira ou em
    parte, a captura, a promoção sem `=`, sem a letra, em minúscula) e lances que não jogam."""
    sans = set()
    for movimento in board.legal_moves:
        san = board.san(movimento)
        sem = san.rstrip("+#")
        de, para = chess.square_name(movimento.from_square), chess.square_name(movimento.to_square)
        peca = san[0] if san[0] in "NBRQK" else ""
        promocao = "=" + chess.piece_symbol(movimento.promotion).upper() if movimento.promotion else ""
        sans.update({san, sem, sem + "+", sem + "#", peca + de + para + promocao, peca + de[0] + para + promocao,
                     peca + de[1] + para + promocao, peca + de + "x" + para + promocao, para + promocao, para,
                     peca + para, "P" + para, sem.replace("=", ""), sem.lower(), "K" + para, "Q" + para})
    for _ in range(20):
        sans.add(sorteio.choice("NBRQKabcdefgh") + sorteio.choice("abcdefgh") + sorteio.choice("12345678"))
    sans.update({"O-O", "O-O-O", "0-0", "0-0-0", "O-O+", "--", "Z0", "e9", "", "Nxx", "e8=K", "a8=Q", "h1=N",
                 "exd6", "bxc3", "Nbd2"})
    return sans


def test_parse_san_igual_ao_do_python_chess():
    """O `_parse_san` do replay (L-16: sem a mensagem de erro que monta o FEN) decide como o
    `board.parse_san`: o mesmo lance, ou a mesma recusa (`ambiguo`, `ilegal`), em posições de jogos ao
    acaso e nas que o acaso não dá, para todo lance legal escrito de várias formas e para lances que
    não jogam. Uma versão do `python-chess` que mude a regra quebra aqui."""
    import random

    sorteio = random.Random(16)
    posicoes = [chess.Board(fen) for fen in POSICOES_DO_PARSE_SAN]
    for _ in range(25):
        board = chess.Board()
        for _ in range(sorteio.randrange(1, 120)):
            legais = list(board.legal_moves)
            if not legais:
                break
            board.push(sorteio.choice(legais))
            if sorteio.random() < 0.08:
                posicoes.append(board.copy(stack=False))
        posicoes.append(board.copy(stack=False))
    comparados = recusas = ambiguos = 0
    for board in posicoes:
        for san in sorted(_sans_para(board, sorteio)):
            esperado = _pelo_python_chess(board, san)
            assert replay._parse_san(board, san) == esperado, (board.fen(), san)
            comparados += 1
            recusas += esperado == "ilegal"
            ambiguos += esperado == "ambiguo"
    assert comparados > 10000 and recusas > 3000 and ambiguos > 10, (comparados, recusas, ambiguos)


#: Mais as posições do mate em um (com a dama e com a torre) e a do xeque descoberto.
POSICOES_DO_SAN = POSICOES_DO_PARSE_SAN + (
    "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1",
    "7k/5Q2/6K1/8/8/8/8/8 w - - 0 1",
    "4k3/8/8/8/4B3/8/4R3/4K3 w - - 0 1",
)


def _estado(board: chess.Board) -> dict:
    return {**vars(board), "_stack": [vars(estado) for estado in board._stack]}


def test_san_e_push_igual_ao_do_python_chess():
    """O `san_e_push` do replay (L-16: sem gerar os lances legais da desambiguação quando nenhuma
    outra peça do mesmo tipo ataca a casa) dá o SAN do `board.san_and_push` e deixa o tabuleiro igual,
    para todo lance legal de posições de jogos ao acaso e das que o acaso não dá (a promoção, o en
    passant, as peças cravadas, as quatro damas, os roques, o mate, o xeque descoberto)."""
    import random

    sorteio = random.Random(17)
    posicoes = [chess.Board(fen) for fen in POSICOES_DO_SAN]
    for _ in range(25):
        board = chess.Board()
        for _ in range(sorteio.randrange(1, 120)):
            legais = list(board.legal_moves)
            if not legais:
                break
            board.push(sorteio.choice(legais))
            if sorteio.random() < 0.08:
                posicoes.append(board.copy(stack=False))
        posicoes.append(board.copy(stack=False))
    comparados, sufixos, desambiguados = 0, set(), 0
    for board in posicoes:
        for movimento in board.legal_moves:
            dele, nosso = board.copy(stack=False), board.copy(stack=False)
            esperado = dele.san_and_push(movimento)
            assert replay.san_e_push(nosso, movimento) == esperado, (board.fen(), movimento.uci())
            # O `_stack` guarda um estado por lance, que se compara pelos campos.
            assert _estado(nosso) == _estado(dele), (board.fen(), movimento.uci())
            comparados += 1
            sufixos.add(esperado[-1])
            desambiguados += esperado[0] in "NBRQK" and len(esperado.rstrip("+#").replace("x", "")) > 3
    assert comparados > 4000 and {"+", "#"} <= sufixos and desambiguados > 20, (comparados, sufixos, desambiguados)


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
    # Desde a ME-09 o PGN segue a árvore do motor, como o "Validar": o diagrama que não é posição não
    # vira a raiz, e o "1.e4 e5" que o texto escreve joga da posição inicial — sem `[FEN]`.
    relatorio = pgn_io.RelatorioDeConversao(formato="pgn")
    texto = pgn_io.texto_do_capitulo(cap, relatorio=relatorio)
    assert "[FEN" not in texto and "1. e4 e5" in texto


# ----------------------------------------------------------------------
# ME-04a, M-20 e M-21: a árvore pelo replay
# ----------------------------------------------------------------------

from core.estrutura.itens import ItemDeDiagrama, ItemDeTexto, ItemDeTitulo, Sinais  # noqa: E402

_SINAIS = Sinais(None, None, None, None, "", "editor", "notacao")


def _itens(*partes):
    """`"t:..."` é título, `"d:FEN"` diagrama, `"dl:FEN"` diagrama com o lado do FEN dito pela
    legenda, o resto parágrafo de notação."""
    saida = []
    for k, parte in enumerate(partes):
        if parte.startswith("t:"):
            saida.append(ItemDeTitulo(parte[2:], 1, None))
        elif parte.startswith("dl:"):
            saida.append(ItemDeDiagrama(parte[3:], None, "", parte[3:].split()[1], "legenda", "", (), None))
        elif parte.startswith("d:"):
            saida.append(ItemDeDiagrama(parte[2:], None, "", "", "", "", (), None))
        elif parte.startswith("tabela:"):
            saida.append(ItemDeTexto(parte[7:], (0, k), Sinais(None, None, None, None, "", "editor", "tabela")))
        else:
            saida.append(ItemDeTexto(parte, (0, k), _SINAIS))
    return saida


def _arvore(*partes, **kw):
    return arvore.arvore_do_livro(_itens(*partes), **kw)


def _linha(variante):
    return [lance.san for lance in variante.lances]


def _ramos(variante):
    """`{san do lance: [linhas das alternativas a ele]}`, só os que têm alternativa."""
    return {lance.san: [_linha(v) for v in filhas]
            for lance, filhas in zip(variante.lances, variante.filhas) if filhas}


def test_formas():
    """As formas reais da Nunn p237 e da Aagaard p30 passam pela árvore sem exceção, e os lances
    numerados de uma linha jogam."""
    for livro in ("nunn_p237", "aagaard_p30"):
        saida = arvore.arvore_do_livro(_itens(*FORMAS[livro]))
        assert isinstance(saida.partidas, tuple)
    partida, = _arvore("t:Final", "1.e4 e5 2.Nf3 Nc6 3.Bb5 a6").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6"]


def test_numero_contradiz_lado():
    """O lance cujo número contradiz o tabuleiro não é jogado (M-20 (a))."""
    saida = _arvore("t:P", "1.e4 e5 2.Nf3 3.Nc6 3.Bb5")
    partida, = saida.partidas
    assert "Nc6" not in _linha(partida.principal)
    assert partida.estado == "parcial"


def test_ramo_pelo_numero():
    """Dentro do parêntese, o primeiro número decide o ponto do ramo (M-20 (b))."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb5 (2...d6 3.d4) (3.Bc4 Bc5) 3...a6").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6"]
    assert _ramos(partida.principal) == {"Nc6": [["d6", "d4"]], "Bb5": [["Bc4", "Bc5"]]}


def test_lema_nao_vira_variante():
    """`2.Nf3! Forte. 2.Nf3 Nc6`: o lance igual ao filho que já existe é retomada (M-20 (b), (e))."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3! Forte. 2.Nf3 Nc6 3.Bb5").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5"]
    assert _ramos(partida.principal) == {}


def test_volta_a_principal_no_empate():
    """Sem parêntese, o número que volta ao ponto do ramo abre irmão ali, e a linha que o texto
    retoma em seguida continua a do número (o empate não vai a uma variante de outro item)."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 2...d6 3.d4", "3.Bb5 a6").partidas
    assert _linha(partida.principal)[:4] == ["e4", "e5", "Nf3", "Nc6"]
    assert ["d6", "d4"] in _ramos(partida.principal)["Nc6"]


def test_abandona_ate_casar():
    """Depois de uma falha a linha fica abandonada até um número que case, e nunca joga o lance
    seguinte pelo lado errado (M-20 (c))."""
    saida = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb6 a6 4.Ba4 2...Nf6 3.d3")
    partida, = saida.partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6"]
    assert _ramos(partida.principal) == {"Nc6": [["Nf6", "d3"]]}
    assert saida.contagens["abandonado"] == 2          # a6 e Ba4: nunca pelo lado errado


def test_principal_abandonada_nao_vai_a_variante():
    """A candidata se busca só entre os ancestrais do quadro corrente: a principal abandonada não é
    enxertada na variante fechada que tem a chave."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 (2.Bc4 Nf6 3.d3 Bc5) 2...Nc6 3.Bb6 Nf6 4.c3").partidas
    assert _ramos(partida.principal)["Nf3"] == [["Bc4", "Nf6", "d3", "Bc5"]]
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6"]


def test_um_ponto_so_abre_com_delimitador():
    """O `1.` abre partida só depois de um delimitador: no meio da partida, `1.d4` sem título é
    o número que volta (variante), e depois de um título é partida nova (M-20 (d))."""
    uma = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6", "como em 1.d4 d5")
    assert len(uma.partidas) == 1
    duas = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6", "t:Q", "1.d4 d5 2.c4")
    assert [_linha(p.principal)[0] for p in duas.partidas] == ["e4", "d4"]


def test_hipotetico_e_variante():
    """"If 3.Bc4 Bc5, but 3.Bb5": a hipótese é variante, e a linha que o texto segue é a principal."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 If 3.Bc4 Bc5, but 3.Bb5 a6 4.Ba4").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Ba4"]
    assert _ramos(partida.principal) == {"Bb5": [["Bc4", "Bc5"]]}


def test_but_fecha_hipotese():
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 If 4.Bxc6 dxc6 but 4.Ba4 Nf6").partidas
    assert _linha(partida.principal)[-2:] == ["Ba4", "Nf6"]


def test_after_narrativo_e_principal():
    """"After 1.e4 e5 … we reach": o temporal só abre hipótese quando o lance ramifica."""
    partida, = _arvore("t:P", "After 1.e4 e5 2.Nf3 Nc6 3.Bb5 we reach the Ruy Lopez. 3...a6 4.Ba4").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Ba4"]


def test_fonte_dentro_da_variante_nao_delimita():
    """"(2.Bc4 Nf6 Kasparov – Karpov, Moscow 1985, 1-0)": dentro do parêntese o resultado é fonte da
    variante e vai ao comentário; a partida segue (M-20 (g))."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 (2.Bc4 Nf6 Kasparov – Karpov, Moscow 1985, 1-0) 2...Nc6 3.Bb5").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5"]
    variante, = partida.principal.filhas[2]
    assert "1-0" in variante.lances[-1].comentario


def test_resultado_no_fim_fecha():
    saida = _arvore("t:P", "1.e4 e5 2.Qh5 Nc6 3.Bc4 Nf6 4.Qxf7# 1-0", "1.d4 d5 2.c4")
    assert [_linha(p.principal)[0] for p in saida.partidas] == ["e4", "d4"]
    assert saida.partidas[0].resultado.valor == "1-0"


def test_parentese_sem_par():
    """O `(` que não fecha por mais de 3 itens sem lance se fecha por regra, `parcial`/
    `parentese_sem_par`, e a partida segue na linha de fora."""
    saida = _arvore("t:P", "1.e4 e5 2.Nf3 (2.Bc4 Nf6", "Texto.", "Mais texto.", "Ainda.", "Prosa.",
                    "2...Nc6 3.Bb5")
    partida, = saida.partidas
    assert partida.estado == "parcial" and partida.motivo == "parentese_sem_par"
    assert _linha(partida.principal)[-2:] == ["Nc6", "Bb5"]


def test_profundidade_5000_sem_recursion_error():
    texto = "1.e4 " + "(1.d4 " * 5000 + "d5" + ")" * 5000 + " e5 2.Nf3"
    partida, = _arvore("t:P", texto).partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3"]
    assert partida.estado == "parcial" and partida.motivo == "profundidade"


def test_tabela_fora_do_replay():
    saida = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6", "tabela:3.Bb5 a6 4.Ba4 Nf6")
    assert _linha(saida.partidas[0].principal) == ["e4", "e5", "Nf3", "Nc6"]


def test_posicao_nova_abre_partida():
    """O diagrama mais o próximo número jogando só nele abre a partida a partir dele (M-20 (f))."""
    saida = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6", "d:8/8/8/4k3/8/8/4K3/8 w - - 0 1", "41.Kd3 Kd5 42.Ke3")
    assert len(saida.partidas) == 2
    assert saida.partidas[1].fen_inicial == "8/8/8/4k3/8/8/4K3/8 w - - 0 41"
    assert _linha(saida.partidas[1].principal) == ["Kd3", "Kd5", "Ke3"]


def test_lacuna_de_lances():
    """`1.e4 e5 … 9.h3`: a partida fica `parcial`/`lacuna`, sem `lance_ilegal`."""
    saida = _arvore("t:P", "1.e4 e5 … 9.h3 Nf6 10.d4")
    partida, = saida.partidas
    assert partida.estado == "parcial" and partida.motivo == "lacuna"
    assert not [s for s in saida.suspeitas if s.codigo == "lance_ilegal"]
    assert saida.contagens["sem_posicao"] >= 3


def test_raiz_pela_linha_inteira():
    """A raiz do `1.` sai pela primeira linha inteira, entre o diagrama não ligado e a posição
    inicial, e só se a escolha for única (M-20 (d))."""
    fen = "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"
    saida = _arvore("t:Final", f"d:{fen}", "1.e4 Kd7 2.e5 Ke6 3.Kf2")
    partida, = saida.partidas
    assert partida.fen_inicial.startswith("4k3/8/8/8/8/8/4P3/4K3 w")
    inicial = _arvore("t:Abertura", "1.e4 e5 2.Nf3 Nc6")
    assert inicial.partidas[0].fen_inicial == chess.STARTING_FEN
    # Sem diagrama e sem `1.`, o `56.` não tem raiz: nada vira partida da posição inicial.
    sem_raiz = _arvore("56.Kf3 Kf5 57...Bd5 58.Ke2")
    assert sem_raiz.partidas == () and sem_raiz.contagens["sem_posicao"] == 4


def test_titulo_com_lance_no_tronco_najdorf():
    """Num livro de aberturas, o título "A) 6...e5" entra como rótulo mais os lances, buscados por
    (número, lado) no tronco da partida corrente (M-20 (g))."""
    saida = _arvore("t:A Najdorf", "1.e4 c5 2.Nf3 d6 3.d4 cxd4 4.Nxd4 Nf6 5.Nc3 a6 6.Be2",
                    "t:A) 6...e5", "7.Nb3 Be7", "t:B) 6...e6", "7.O-O Be7")
    partida, = saida.partidas
    linha = _linha(partida.principal)
    assert linha[:11] == ["e4", "c5", "Nf3", "d6", "d4", "cxd4", "Nxd4", "Nf6", "Nc3", "a6", "Be2"]
    alternativas = [lance for v in partida.principal.filhas[11] for lance in _linha(v)]
    assert "e6" in alternativas or "e6" == linha[11]


def test_desempate_do_idioma_pela_legalidade():
    """O resíduo `{R, B}` do inventário se desempata pela legalidade (margem ≥ 2×), e sem margem fica
    `idioma_indeciso` (M-20 (i))."""
    # Rei e torre: em português `Rd2` é o rei; em inglês, a torre.
    pt = _arvore("t:F", "d:4k3/8/8/8/8/8/8/R3K3 w - - 0 1", "1.Rd2 Rd7 2.Re3 Re6 3.Rd4 Rd6 4.Bxe7")
    assert pt.partidas and pt.partidas[0].idioma_da_notacao == "pt"
    en = _arvore("t:F", "d:4k3/8/8/8/8/8/8/R3K3 w - - 0 1", "1.Ra7 Kd8 2.Rb7 Kc8 3.Rh7 Kb8")
    assert en.partidas and en.partidas[0].idioma_da_notacao == "en"


# ----------------------------------------------------------------------
# M-21: o lance que não joga
# ----------------------------------------------------------------------

def test_ilegal_com_alternativas():
    saida = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb6 a6")
    ilegal, = [s for s in saida.suspeitas if s.codigo == "lance_ilegal"]
    assert ilegal.alternativas[0] == "Bb5" and len(ilegal.alternativas) <= 3


def test_marcar_nao_propoe(monkeypatch):
    """Em `marcar`, a árvore nunca chama o `melhor_lance_legal` (o custo da lista inteira de SAN)."""
    chamadas = []
    monkeypatch.setattr(replay, "melhor_lance_legal", lambda *a, **k: chamadas.append(a))
    _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb6 a6", modo="marcar")
    assert chamadas == []


def test_nao_segue_sobre_proposta():
    """A linha não segue sobre a alternativa proposta: o lance seguinte fica abandonado."""
    saida = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb6 a6 4.Ba4")
    partida, = saida.partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6"]


def test_ruido_uma_suspeita():
    # Cada `2...K?1` volta à posição depois de `2.Nf3`, é tentado e falha: mais da metade do item.
    lixo = "1.e4 e5 2.Nf3 Nc6 " + " ".join(f"2...K{c}1" for c in "abcdefgh")
    saida = _arvore("t:P", lixo)
    assert [s.codigo for s in saida.suspeitas] == ["partida_parcial"]
    assert saida.suspeitas[0].motivo == "ruido"


def test_h_por_b_nao_vira_peao():
    """O `h` lido `b` (`Bh5` → `Bb5`) sai como alternativa, nunca como lance de peão."""
    saida = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bh5 a6")
    ilegal, = [s for s in saida.suspeitas if s.codigo == "lance_ilegal"]
    assert "Bb5" in ilegal.alternativas and all(a[0].isupper() for a in ilegal.alternativas)


def test_prosa_no_comentario_nao_joga():
    """A prosa com uma casa e um lance solto vai ao comentário do último nó, e não joga."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 The knight on f3 attacks e5; White should play Rd1 later.").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3"]
    assert "knight on f3" in partida.principal.lances[-1].comentario


def test_proposta_pelos_lances_seguintes():
    """A alternativa vira proposta só quando os lances seguintes a confirmam (M-21): `Bb6` → `Bb5`
    com `a6 4.Ba4` depois; sem lances seguintes, ou com uma alternativa que eles não confirmam
    (`Dxd4` → `d4`, num livro em português), fica só a lista de alternativas."""
    saida = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb6 a6 4.Ba4")
    ilegal, = [s for s in saida.suspeitas if s.codigo == "lance_ilegal"]
    assert saida.propostas == {ilegal.id: "Bb5"}
    assert _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb6").propostas == {}
    assert _arvore("t:P", "1.e4 e5 2.Cf3 Cc6 3.Bb5 a6 4.Dxd4").propostas == {}



def test_partida_descritiva_fora_do_replay():
    """A partida em notação descritiva fica `descritiva`, fora do replay, e nenhum `lance_ilegal`
    sai dela (M-12, a parte da partida da L-12)."""
    saida = _arvore("t:Partida antiga", "1.P-K4 P-K4 2.N-KB3 N-QB3 3.B-N5 P-QR3",
                    "4.B-R4 N-B3 5.O-O B-K2")
    partida, = saida.partidas
    assert partida.estado == "descritiva" and partida.principal.lances == ()
    assert not [s for s in saida.suspeitas if s.codigo == "lance_ilegal"]


# ----------------------------------------------------------------------
# A árvore conferida (ME-01 × ME-04a): as formas dos exemplos abertos que o motor errava
# ----------------------------------------------------------------------

def test_retomada_vence_o_desvio_em_prosa():
    """O lance que a prosa abre ("Here 2...f6 …") é desvio; o item que começa no lance retoma a
    linha e ela passa à frente (§4.6c (b)). O lance marcado `?` cede a principal do mesmo jeito."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3", "Here 2...f6 is bad because of 3.Nxe5.", "2...Nc6 3.Bb5").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5"]
    assert _ramos(partida.principal) == {"Nc6": [["f6", "Nxe5"]]}
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3", "2...f6? 3.Nxe5", "2...Nc6 3.Bb5").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5"]
    # O item de lance que retoma um nó que a prosa já abriu promove esse nó.
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3", "Here 2...f6 3.Nxe5 is a blunder, and 2...d6 is passive.",
                       "2...d6 3.d4").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "d6", "d4"]


def test_hipotese_que_falha_fala_de_outra_posicao():
    """A hipótese cujo primeiro lance não joga fala de outra posição: os lances dela, até o fim da
    frase — também no item seguinte que continua a frase, e no parêntese dentro dela —, não jogam
    por coincidência na partida; o item que começa no lance a fecha."""
    saida = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6", "If 2...Ke6, then 3.Bc4 (3.Bb5) wins,",
                    "while after 3.d4 Black resigns.", "3.Bb5 a6")
    partida, = saida.partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6"]
    assert _ramos(partida.principal) == {}
    assert [s.codigo for s in saida.suspeitas] == ["lance_ilegal"]


def test_negacao_sem_posicao():
    """"2.Nf3, otherwise 2...Qh4 …": o lance que continuaria o lance negado responde a outro lance,
    que o texto não diz — fica sem posição até o fim da frase; o irmão do lance negado joga."""
    saida = _arvore("t:P", "1.e4 e5 2.Nf3, otherwise 2...Qh4 3.Nc3 is unpleasant.", "2...Nc6 3.Bb5")
    partida, = saida.partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5"]
    assert _ramos(partida.principal) == {} and saida.contagens["sem_posicao"] == 2
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3, otherwise 2.d3 Nc6 follows.", "2...Nc6 3.Bb5").partidas
    assert _ramos(partida.principal) == {"Nf3": [["d3", "Nc6"]]}


def test_empate_nao_tira_o_item_da_alternativa():
    """O item que já jogou numa alternativa aberta num item anterior continua nela: o número que
    volta e empata com a principal fica na alternativa ("Even earlier 3.Bc4 …"). Os dois-pontos não
    fecham a hipótese: a linha depois deles a continua."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb5", "Also 2...d6 3.d4 exd4 4.Nxd4 is possible.",
                       "Instead, 4.Qxd4 is the other way: 4...Nc6 5.Qd1. Even earlier 3.Bc4 can be played.").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5"]
    d6, = [v for v in partida.principal.filhas[3]]
    assert _linha(d6) == ["d6", "d4", "exd4", "Nxd4"]
    assert _ramos(d6) == {"d4": [["Bc4"]], "Nxd4": [["Qxd4", "Nc6", "Qd1"]]}


def test_frase_nova_antes_da_casa_solta():
    """A casa solta não ancora, e a frase nova antes dela encerra a sequência: o lance sem número
    que vem depois, na prosa, não herda a sequência da frase anterior (M-50)."""
    texto = "It wins by 2...g4! because the pawn queens. Now if the king is on f6, White may play ♔c6 here."
    assert _ancorados(texto) == ["g4"]


def _fen_depois(*sans):
    board = chess.Board()
    for san in sans:
        board.push_san(san)
    return board.board_fen()


def test_diagrama_decide_o_no():
    """O diagrama cuja posição é a de um nó da partida, com o número do lance seguinte, diz onde o
    texto está: o lance joga nele, e não vai à principal pelo empate (M-20 (f))."""
    diagrama = _fen_depois("e4", "e5", "Nf3", "d6", "d4", "Bg4") + " w - - 0 1"
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb5 a6", "2...d6? 3.d4 Bg4", "d:" + diagrama,
                       "4.Nc3 exd4").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6"]
    assert _ramos(partida.principal) == {"Nc6": [["d6", "d4", "Bg4", "Nc3", "exd4"]]}


def test_diagrama_de_outra_posicao_abre_partida():
    """A linha só continua depois do diagrama se a posição dele é a dela, com uma casa de folga
    (uma peça mal lida); a peça noutro lugar (duas casas) faz do diagrama outra posição."""
    board = chess.Board()
    for san in ("e4", "e5", "Nf3", "Nc6"):
        board.push_san(san)
    board.set_piece_at(chess.A3, chess.Piece(chess.KNIGHT, chess.WHITE))      # uma casa a mais
    uma_casa = board.board_fen() + " w - - 0 1"
    assert len(_arvore("t:P", "1.e4 e5 2.Nf3 Nc6", "d:" + uma_casa, "3.Bb5 a6").partidas) == 1
    outra = _fen_depois("e4", "e5", "Nc3", "Nc6") + " w - - 0 1"              # o cavalo em c3, não em f3
    assert len(_arvore("t:P", "1.e4 e5 2.Nf3 Nc6", "d:" + outra, "3.Bb5 a6").partidas) == 2


# ----------------------------------------------------------------------
# A árvore da ME-05b: o empate pelos lances seguintes e a volta à partida anterior
# ----------------------------------------------------------------------

def test_empate_pelos_lances_seguintes():
    """O número que casa na alternativa e na principal vai onde os lances seguintes jogam mais longe:
    "In the game, he played 2.Nf3" e depois "2...Nf6 3.Ng5" continuam o jogo, e não a principal
    (lá o cavalo não está em f3)."""
    partida, = _arvore("t:P", "1.e4 e5 2.Bc4 Nc6 3.d3", "In the game, he played 2.Nf3.", "2...Nf6 3.Ng5 d5").partidas
    assert _linha(partida.principal)[:4] == ["e4", "e5", "Bc4", "Nc6"]
    jogo, = partida.principal.filhas[2]
    assert _linha(jogo) == ["Nf3", "Nf6", "Ng5", "d5"]


def test_refutacao_no_meio_do_paragrafo_volta_a_principal():
    """A refutação de uma alternativa no meio do parágrafo ("2.d3? Nf6 3.Nc3 Bc5 loses.") e a volta
    à principal no mesmo parágrafo ("2...Nf6 3.Ng5"): os lances seguintes decidem, e a volta não fica
    pendurada na refutação."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3",
                       "Here 2.d3? Nf6 3.Nc3 Bc5 is passive. 2...Nf6 3.Nxe5 d6").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nf6", "Nxe5", "d6"]


def test_volta_a_partida_anterior():
    """Depois do diagrama de uma variante, que abriu outra partida, o texto volta à do exercício
    ("And now, for the solution. 1.Kd2"): o número que não tem lugar na partida corrente joga na
    anterior, aberta depois do mesmo delimitador, quando ele e o lance seguinte jogam lá."""
    exercicio = "8/8/8/4k3/8/8/4K3/8 w - - 0 1"
    variante = "8/8/8/8/8/2k5/8/2K5 b - - 0 1"
    saida = _arvore("t:Exercicio", "d:" + exercicio, "1.Kd3 Kd5 2.Kc3 Kc5", "d:" + variante, "3...Kd3 4.Kd1",
                    "And now, for the solution.", "1.Kd2 Kd6")
    primeira, segunda = saida.partidas
    assert _linha(primeira.principal) == ["Kd3", "Kd5", "Kc3", "Kc5"]
    assert ["Kd2", "Kd6"] in [_linha(v) for v in primeira.principal.filhas[0]]
    assert _linha(segunda.principal) == ["Kd3", "Kd1"]


def test_frase_partida_entre_paragrafos():
    """O parágrafo que continua a frase do anterior (a camada partiu "… and Black is" / "comfortable:
    3...Bc5 4.c3") é o mesmo parágrafo para as regras do item: a alternativa que o primeiro abriu fica
    com os lances do segundo, no empate."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bc4 Bc5", "Also 2...Nf6 3.Bc4 and Black is",
                       "comfortable: 3...Bc5 4.c3").partidas
    nf6, = partida.principal.filhas[3]
    assert _linha(nf6) == ["Nf6", "Bc4", "Bc5", "c3"]


def test_prosa_no_empate_fica_na_linha():
    """No empate que os lances seguintes não decidem, o parágrafo que começa em prosa comenta a linha
    em que o texto estava ("Now Black makes nothing of 3...Be7", depois da alternativa do parágrafo
    anterior); o que começa no lance volta à principal."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb5", "Also 2...d6 3.Bc4 is possible.",
                       "Now Black makes nothing of 3...Be7.").partidas
    d6, = partida.principal.filhas[3]
    assert _linha(d6) == ["d6", "Bc4", "Be7"]


def test_alternativa_refutada_devolve_o_lance():
    """A alternativa marcada `?` cuja frase acabou ("2.d3? Nc6 3.Nc3 Bc5 is passive.") não fica com o
    lance da frase seguinte do mesmo parágrafo ("2...Nc6 3.Be2"), mesmo no empate: volta à principal."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3", "Here 2.d3? Nc6 3.Nc3 Bc5 is passive. 2...Nc6 3.Be2").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Be2"]


def test_empate_pela_linha_do_ramo():
    """O trecho que é ele mesmo um ramo (a principal da partida não chega ao número): o empate compara
    com a linha de onde a alternativa sai, e o lance volta a ela."""
    partida, = _arvore("t:P", "1.e4 e5", "Also 1...c5 2.Nf3 d6", "On 2...e6? 3.c4 is strong.",
                       "3.d4 cxd4").partidas
    c5, = partida.principal.filhas[1]
    assert _linha(c5) == ["c5", "Nf3", "d6", "d4", "cxd4"]


def test_rotulo_entre_parenteses():
    """O rótulo entre parênteses ("(a) 3...a6", "(2) 9...gxh4") é rótulo de ramo, e o parêntese dele
    não abre variante: os ramos rotulados saem irmãos, no ponto do número."""
    assert arvore.rotulo_de_ramo("(2) 9...gxh4") == "2" and arvore.rotulo_de_ramo("(d) 2.♔g2!") == "d"
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb5", "(a) 3...a6 4.Ba4", "(b) 3...Nf6 4.O-O").partidas
    ramos = {v.rotulo: _linha(v) for filhas in partida.principal.filhas for v in filhas}
    assert ramos == {"b": ["Nf6", "O-O"]} and _linha(partida.principal)[-2:] == ["a6", "Ba4"]


def test_serie_de_ramos_rotulados():
    """"(b)" depois de "(a)" começa no mesmo ponto quando o número cabe, ainda que a principal também
    tenha o número: "after 1...d5!?: (a) 2.exd5 …; (b) 2.Nc3 …; (c) 2.d3" são três irmãos depois de
    1...d5, e a principal fica 1.e4 e5."""
    assert arvore._segue_na_serie("a", "b") and arvore._segue_na_serie("A1", "A2")
    assert arvore._segue_na_serie("9", "10") and not arvore._segue_na_serie("a", "c")
    partida, = _arvore("t:P", "1.e4 e5", "Let's see what happens after 1...d5!?:", "(a) 2.exd5? Qxd5;",
                       "(b) 2.Nc3? d4;", "(c) 2.d3! dxe4").partidas
    assert _linha(partida.principal) == ["e4", "e5"]
    hipotese, = (v for filhas in partida.principal.filhas for v in filhas)
    assert _linha(hipotese) == ["d5", "exd5", "Qxd5"]
    assert sorted(_linha(v) for filhas in hipotese.filhas for v in filhas) == [["Nc3", "d4"], ["d3", "dxe4"]]


def test_numero_que_avanca_depois_do_lema():
    """O texto cita um lance que já existe ("The idea that 1...e5 holds") e o número seguinte avança
    ("After 3.Bc4"): o lance se joga adiante na linha em que o texto estava, e não se abandona."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb5 a6",
                       "The idea that 1...e5 holds is doubtful. After 3.Bc4 Bc5 White is better.").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6"]
    assert [_linha(v) for filhas in partida.principal.filhas for v in filhas] == [["Bc4", "Bc5"]]


def test_lance_ruim_que_fecha_o_item_e_da_partida():
    """"6.Bb5?!" sozinho no parágrafo é o lance da partida: a alternativa do parágrafo seguinte ("6.d4
    should have been preferred") não vira a principal, e "6...Bg4" volta a ela. Com o texto depois do
    lance ruim ("2...f6? 3.Nxe5"), o lance ruim segue cedendo a principal à retomada."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nc3 Nf6 3.f4 d5 4.fxe5 Nxe4 5.Qf3 Nc6", "6.Bb5?!",
                       "6.d4 should have been preferred.", "6...Bg4 7.Qe3").partidas
    assert _linha(partida.principal)[10:] == ["Bb5", "Bg4", "Qe3"]
    assert _ramos(partida.principal) == {"Bb5": [["d4"]]}
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3", "2...f6? 3.Nxe5", "2...Nc6 3.Bb5").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5"]


def test_volta_a_partida_onde_a_linha_anda():
    """O diagrama de uma posição de que o texto só falou abre outra partida ("3...Nf6 4.d3" anda nela);
    "3...a6 4.Ba4", em que o primeiro lance também é legal na figura, volta à partida de antes, onde a
    linha anda."""
    italiana = "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 3 3"
    saida = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb5", "The Italian is also worth a look.", f"d:{italiana}",
                    "3...Nf6 4.d3", "3...a6 4.Ba4 Nf6")
    jogo, figura = saida.partidas
    assert _linha(jogo.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Ba4", "Nf6"]
    assert _linha(figura.principal) == ["Nf6", "d3"]


def test_legenda_vence_o_lado_do_plano():
    """Sob a legenda "W", "Black is planning 1...f4+ and 2...Kh4." é um plano: a figura não abre partida
    com as pretas a jogar e espera o "1.Rb8!" que vem depois (M-24: a legenda vence o lance)."""
    fen = "8/8/8/5ppk/2r5/1R4KP/8/8 w - - 0 1"
    partida, = _arvore("t:Smyslov – Keres", f"dl:{fen}", "Black is planning 1...f4+ and 2...Kh4.",
                       "1.Rb8! f4+ 2.Kg2 Rc2+ 3.Kf3").partidas
    assert _linha(partida.principal) == ["Rb8", "f4+", "Kg2", "Rc2+", "Kf3"]


def test_ramo_da_serie_atravessa_o_ponto_final():
    """O ramo "(2)" segue até o próximo rótulo ou número que volte: o lance depois do ponto final
    ("(2) 2.Bc4 Nf6. 3.d3 Be7") continua o "(2)", e não a linha do "(1)"."""
    partida, = _arvore("t:P", "1.e4 e5", "(1) 2.Nf3 Nc6", "(2) 2.Bc4 Nf6. 3.d3 Be7").partidas
    linhas = sorted(_linha(v) for filhas in partida.principal.filhas for v in filhas)
    assert ["Bc4", "Nf6", "d3", "Be7"] in linhas, linhas


def test_numero_com_fecho_e_pontuacao_nao_e_rotulo():
    """"63). Instead of this…" no começo do item fecha o parêntese que o item anterior abriu (a
    referência a um diagrama partida pela camada): não é o rótulo de ramo "63", e o texto volta à
    profundidade 0."""
    assert arvore.rotulo_de_ramo("63). Instead of this") == "" and arvore.rotulo_de_ramo("2) 1.e4") == "2"
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 (see diagram", "63). 3.Bb5 a6",
                       "3...Nf6 4.O-O").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6"]
    assert _ramos(partida.principal) == {"a6": [["Nf6", "O-O"]]}


def test_hipotese_fecha_no_paragrafo_fechado():
    """A hipótese que jogou não passa do parágrafo que fechou a frase: depois de "If White had played
    3.Bc4, the reply would have been 3...Bc5!", o "4.O-O Nf6" do parágrafo seguinte continua a
    principal, e não a hipótese (onde o número também cabe). A que termina em dois-pontos ("after
    1...d5!?:") segue no parágrafo seguinte (`test_serie_de_ramos_rotulados`)."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb5 a6",
                       "If White had played 3.Bc4, the reply would have been 3...Bc5!", "4.O-O Nf6").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "O-O", "Nf6"]
    assert _ramos(partida.principal) == {"Bb5": [["Bc4", "Bc5"]]}


def test_negacao_fica_no_parentese():
    """"1...h5 (otherwise g3-g4 …) 2.Kg2": o "otherwise" de dentro do parêntese não deixa sem posição
    o lance que vem depois do `)`."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6", "3.Bb5 a6 (otherwise White gets a bind) 4.Ba4 Nf6").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Ba4", "Nf6"]


def test_planos_ficam_fora_da_linha():
    """"...b7-b6" sem número e o lance depois do Δ são planos: não entram na primeira linha que
    escolhe a raiz (a figura abre a partida) nem jogam."""
    fen = "8/1p4p1/1p1kbp1p/3p4/5PP1/P1K1P2P/1P4B1/8 w - - 0 1"
    partida, = _arvore("t:P", f"d:{fen}", "1.Kd4 b5!, followed by ...b7-b6. For example, 2.Bf1 Bd7 3.Kc3").partidas
    assert _linha(partida.principal) == ["Kd4", "b5", "Bf1", "Bd7", "Kc3"]
    sim = arvore._sem_planos("1.Kg5! Rxc5 2.Kg6 Δ Rh8+", *_tokens_e_ancoragem("1.Kg5! Rxc5 2.Kg6 Δ Rh8+"))
    assert sim[-1] is False


def _tokens_e_ancoragem(texto):
    toks = tokens.tokens(texto)
    return toks, replay.ancorados(texto, toks)


def test_resolver_com_cache_responde_como_sem_cache():
    """O lance resolvido pela posição e pelo texto (L-16) responde o mesmo com o cache e sem ele: o
    lance legal, o ilegal, o ambíguo, o roque, a algébrica longa — e duas posições iguais com o número
    do lance diferente dividem a entrada."""
    import chess

    cache: dict = {}
    board = chess.Board("r3k2r/8/8/8/8/2N3N1/8/R3K2R w KQkq - 0 1")
    for san in ("Nce4", "Ne4", "Nb5", "O-O", "O-O-O", "Ra8", "Kd1", "Nb6", "a1-b1", "Ra1-b1", "Nge4"):
        sem = replay._resolver(board, san)
        assert replay._resolver(board, san, cache) == sem
        assert replay._resolver(board, san, cache) == sem          # agora do cache
    assert replay._resolver(board, "Ne4") == "ambiguo" and replay._resolver(board, "Nb6") == "ilegal"
    outra = board.copy()
    outra.fullmove_number = 40
    assert len(cache) == 11 and replay._resolver(outra, "Nb5", cache) == replay._resolver(board, "Nb5")
    assert len(cache) == 11


def test_empurrar_joga_no_proprio_tabuleiro():
    """O `_empurrar` joga o lance no tabuleiro que recebe, e o deixa intacto quando não joga."""
    import chess

    board = chess.Board()
    assert replay._empurrar(board, "♘f3") and board.board_fen() == chess.Board(
        "rnbqkbnr/pppppppp/8/8/8/5N2/PPPPPPPP/RNBQKB1R b KQkq - 1 1").board_fen()
    antes = board.fen()
    assert not replay._empurrar(board, "♘f3") and board.fen() == antes


def test_ocupadas_le_a_mascara_do_fen():
    """A máscara das casas ocupadas lida do texto do FEN é a do `chess.Board`; o FEN fora da forma
    vai ao python-chess, que o recusa."""
    import random

    import chess

    sorteio = random.Random(7)
    for _ in range(500):
        board = chess.Board(None)
        for casa in sorteio.sample(range(64), sorteio.randint(0, 32)):
            board.set_piece_at(casa, chess.Piece(sorteio.randint(1, 6), sorteio.random() < 0.5))
        assert arvore._ocupadas(board.board_fen()) == board.occupied
    for ruim in ("8/8/8", "x7/8/8/8/8/8/8/8", "9/8/8/8/8/8/8/8"):
        with pytest.raises(ValueError):
            arvore._ocupadas(ruim)
