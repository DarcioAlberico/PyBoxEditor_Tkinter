"""
O PGN do livro lido da árvore do motor (ME-09 do motor de estrutura, M-41).

O PGN relido pelo `chess.pgn` tem a árvore que o motor montou: os lances, o comentário de cada nó,
o começo de cada variante (`starting_comment`), os NAG como conjunto e o número inicial. A partida
parcial avisa no próprio PGN e não perde o texto do livro; o exercício leva o `[FEN]` do diagrama e
a solução como linha; as sete tags sempre, com `Round` único no livro; o nome do OCR só vai às tags
depois de confirmado; o NAG antes do primeiro lance vai ao começo da variante; o Latin-1 para o
ChessBase. O "Exportar PGN do livro…" do editor roda numa tarefa.
"""

from __future__ import annotations

import dataclasses
import io
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.estrutura.itens import ItemDeDiagrama, ItemDeTexto, ItemDeTitulo, Sinais  # noqa: E402
from core.estrutura.motor import estruturar  # noqa: E402
from core.estrutura.pgn_do_livro import (MENSAGEM_SEM_SOLUCAO, SETE_TAGS, OpcoesDoPgn, comentario_pgn,  # noqa: E402
                                         pgn_do_livro)


def _itens(*partes, leitura="editor", negrito=None):
    sinais = Sinais(negrito, None, None, None, "", leitura, "")
    saida = []
    for k, parte in enumerate(partes):
        if parte.startswith("t:"):
            saida.append(ItemDeTitulo(parte[2:], 1, None))
        elif parte.startswith("d:"):
            saida.append(ItemDeDiagrama(parte[2:], None, "", "", "", "", (), None))
        else:
            saida.append(ItemDeTexto(parte, (0, k), sinais))
    return saida


def _pgn(itens, opcoes=OpcoesDoPgn(titulo="O livro", autor="Fulano"), estrutura=None, **kw):
    estrutura = estrutura or estruturar(itens, idioma="en", modo="marcar")
    return pgn_do_livro(itens, estrutura, opcoes, **kw), estrutura


def _ler(texto):
    import chess.pgn

    f, jogos = io.StringIO(texto), []
    while (jogo := chess.pgn.read_game(f)) is not None:
        assert not jogo.errors, jogo.errors
        jogos.append(jogo)
    return jogos


def _arvore_do_no(no):
    """A árvore de um nó do `chess.pgn`: (SAN, comentário, começo, NAG) de cada filho, com os dele."""
    return [(filho.san(), filho.comment, filho.starting_comment, frozenset(filho.nags), _arvore_do_no(filho))
            for filho in no.variations]


def _arvore_do_motor(variante, board, comeco=""):
    """A mesma forma, da `Variante` do motor: a linha, e as alternativas de cada lance como irmãs."""
    from core.estrutura.pgn_do_livro import _Escritor

    def comeco_de(v, b):
        return _Escritor._comeco(None, v, b)

    if not variante.lances:
        return []
    primeiro = variante.lances[0]
    depois = board.copy()
    depois.push_san(primeiro.san)
    resto = dataclasses.replace(variante, lances=variante.lances[1:], filhas=variante.filhas[1:],
                                comentario_inicial="", nags_iniciais=(), rotulo="")
    saida = [(primeiro.san, comentario_pgn(primeiro.comentario), comeco, frozenset(primeiro.nags),
              _arvore_do_motor(resto, depois))]
    for alternativa in variante.filhas[0]:
        saida += _arvore_do_motor(alternativa, board, comeco_de(alternativa, board))
    return saida


TEXTO_DA_PARTIDA = ("1.e4 e5 2.Nf3 (Better is 2.f4!? exf4 3.Nf3 {the King's Gambit}) 2...Nc6 3.Bb5 a6 "
                    "4.Ba4 (4.Bxc6 dxc6 5.O-O ⩲) 4...Nf6 5.O-O Be7 ±")


def test_reabre_com_a_mesma_arvore():
    """O PGN relido tem a árvore do motor: os lances, o comentário por nó, o começo de cada variante
    (a prosa que abre "(Better is 2.f4" vai ao `starting_comment` dela, e não ao 2.Nf3), os NAG como
    conjunto e o número inicial da partida que começa num diagrama com as negras a jogar."""
    import chess

    itens = _itens("t:Capítulo", "Kasparov – Karpov", TEXTO_DA_PARTIDA, "t:Final",
                   "d:8/8/8/4k3/8/8/4K3/8 b - - 0 41", "41...Kd5 42.Kd3 Kc5 43.Kc3")
    saida, estrutura = _pgn(itens)
    jogos = _ler(saida.texto)
    assert len(jogos) == len(estrutura.partidas) == 2
    for jogo, partida in zip(jogos, estrutura.partidas):
        board = chess.Board(partida.fen_inicial)
        assert jogo.board().fen() == board.fen()
        assert _arvore_do_no(jogo) == _arvore_do_motor(partida.principal, board)
    gambito = jogos[0].next().next().variations[1]
    assert gambito.san() == "f4" and gambito.starting_comment == "Better is" and gambito.nags == {5}
    assert jogos[0].next().next().comment == ""                    # o 2.Nf3 não leva o começo da variante
    assert jogos[1].headers["FEN"] == "8/8/8/4k3/8/8/4K3/8 b - - 0 41" and jogos[1].next().san() == "Kd5"
    assert saida.contagens["lances"] == sum(1 for j in jogos for _ in _nos(j))


def _nos(no):
    for filho in no.variations:
        yield filho
        yield from _nos(filho)


def test_parcial_avisa_e_nao_perde_texto():
    """A partida que para num lance ilegal sai até ele, com o comentário fixo no último lance, o texto
    do livro dali em diante, `Result "*"` e o `[PyBoxEstado]`."""
    texto = "1.e4 e5 2.Nf3 Nc6 3.Bb6 a6 4.Ba4 Nf6, and White is better."
    itens = _itens("t:Partida", texto)
    saida, estrutura = _pgn(itens)
    jogo, = _ler(saida.texto)
    assert [p.estado for p in estrutura.partidas] == ["parcial"]
    assert jogo.headers["Result"] == "*" and jogo.headers["PyBoxEstado"] == "parcial: dessincronia"
    assert [n.san() for n in jogo.mainline()] == ["e4", "e5", "Nf3", "Nc6"]
    ultimo = list(jogo.mainline())[-1].comment
    assert ultimo.startswith("PyBoxEditor: a partida para aqui; «Bb6» não é legal depois de 2...Nc6.")
    assert "3.Bb6 a6 4.Ba4 Nf6, and White is better." in ultimo
    # A descritiva sai sem lances, com o texto em comentário.
    descritiva, _ = _pgn(_itens("t:Partida", "1.P-K4 P-K4 2.N-KB3 N-QB3"))
    jogo, = _ler(descritiva.texto)
    assert jogo.headers["PyBoxEstado"] == "descritiva" and not jogo.variations and "N-KB3" in jogo.comment


MATE_EM_UM = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"
NEGRAS = "r5k1/8/8/8/8/8/5PPP/6K1 w - - 0 1"


def test_exercicio_com_e_sem_solucao():
    """Uma partida por exercício: o `[FEN]` do diagrama com o lado do exercício, `Round`
    "capítulo.número", o enunciado no começo e a solução pareada como linha (em `1...` quando as
    negras jogam); sem solução, nenhum lance e o aviso; sem lado, nenhuma convenção: sem posição."""
    itens = _itens("t:Chapter 1", "Ex. 1-1 △", "White to play and mate in 1", f"d:{MATE_EM_UM}",
                   "Ex. 1-2", "Black to play and win", f"d:{NEGRAS}",
                   "Ex. 1-3 △", f"d:{MATE_EM_UM}", "Ex. 1-4", f"d:{MATE_EM_UM}",
                   "t:Solutions", "Ex. 1-1", "1.Ra8# A back-rank mate.", "Ex. 1-2", "1...Ra1#")
    saida, estrutura = _pgn(itens)
    jogos = {j.headers["Round"]: j for j in _ler(saida.texto)}
    assert sorted(jogos) == ["1.1", "1.2", "1.3", "1.4"]
    um = jogos["1.1"]
    assert um.headers["FEN"] == MATE_EM_UM and um.headers["SetUp"] == "1"
    assert [n.san() for n in um.mainline()] == ["Ra8#"] and "mate in 1" in um.comment
    dois = jogos["1.2"]
    assert dois.headers["FEN"].split()[1] == "b" and dois.next().san() == "Ra1#"
    assert "1... Ra1#" in saida.texto
    tres = jogos["1.3"]
    assert not tres.variations and MENSAGEM_SEM_SOLUCAO in tres.comment and tres.headers["FEN"] == MATE_EM_UM
    quatro = jogos["1.4"]
    assert "FEN" not in quatro.headers and quatro.headers["PyBoxEstado"] == "sem_posicao"
    assert saida.contagens["exercicios"] == 4 and saida.contagens["exercicios_com_solucao"] == 2


def test_sete_tags_e_round_unico():
    """As sete tags em toda partida, com `?` no que falta; `Event` é o título do livro; `Round` é
    "capítulo.partida", único no livro inteiro (hoje recomeçava em cada capítulo); `[Annotator]` é o
    autor."""
    itens = _itens("t:Um", "1.e4 e5 2.Nf3", "t:Dois", "1.d4 d5 2.c4", "t:Três", "1.c4 e5",
                   "Game 2", "1.Nf3 d5")
    saida, _ = _pgn(itens)
    jogos = _ler(saida.texto)
    assert [j.headers["Round"] for j in jogos] == ["1.1", "2.1", "3.1", "3.2"]
    for jogo in jogos:
        assert list(jogo.headers)[:7] == list(SETE_TAGS)
        assert jogo.headers["Event"] == "O livro" and jogo.headers["Annotator"] == "Fulano"
        assert jogo.headers["White"] == "?" and jogo.headers["Date"] == "????.??.??"
    # Dois capítulos com o mesmo número de exercício e uma partida: nada se repete.
    repetidos = _itens("t:Um", "Ex. 1", f"d:{MATE_EM_UM}", "1.Ra8#", "t:Dois", "Ex. 1", f"d:{MATE_EM_UM}",
                       "1.Ra8#", "1.e4 e5")
    rodadas = [j.headers["Round"] for j in _ler(_pgn(repetidos)[0].texto)]
    assert len(rodadas) == len(set(rodadas))


def test_nome_do_ocr_so_confirmado():
    """O nome lido pela camada (ou digitado no editor) vai às tags; o do OCR vai como comentário, até
    ser confirmado (invariante 23)."""
    partes = ("t:Partida", "Kasparov – Karpov, Moscow 1985", "1.e4 e5 2.Nf3")
    camada, _ = _pgn(_itens(*partes, leitura="camada", negrito=True))     # na camada, o cabeçalho em negrito
    jogo, = _ler(camada.texto)
    assert (jogo.headers["White"], jogo.headers["Black"], jogo.headers["Site"], jogo.headers["Date"]) == \
        ("Kasparov", "Karpov", "Moscow", "1985.??.??")
    itens = _itens(*partes, leitura="imagem")
    ocr, estrutura = _pgn(itens)
    jogo, = _ler(ocr.texto)
    assert jogo.headers["White"] == jogo.headers["Black"] == "?" and jogo.headers["Site"] == "?"
    assert "não confirmado" in jogo.comment and "White: Kasparov" in jogo.comment
    assert ocr.contagens["nomes_sugeridos"] == 2 and ocr.contagens["nomes_nas_tags"] == 0
    partida, = estrutura.partidas
    confirmado = dataclasses.replace(partida, cabecalho={k: dataclasses.replace(c, confirmado=True)
                                                         for k, c in partida.cabecalho.items()})
    confirmada = dataclasses.replace(estrutura, partidas=(confirmado,))
    jogo, = _ler(pgn_do_livro(itens, confirmada, OpcoesDoPgn()).texto)
    assert jogo.headers["White"] == "Kasparov"
    # O autor do estudo não tem tag: o parágrafo dele é o comentário inicial, e o ano vai à `Date`.
    estudo, _ = _pgn(_itens("t:Estudo", "K.Behting 1906", f"d:{MATE_EM_UM}", "1.Ra8#", leitura="camada", negrito=True))
    jogo, = _ler(estudo.texto)
    assert jogo.headers["Date"] == "1906.??.??" and jogo.comment == "K.Behting 1906"


def test_nag_antes_do_primeiro_lance():
    """O NAG escrito antes do primeiro lance da variante vai ao começo dela, e não ao lance de antes
    (o python-chess o grudaria nele); o da partida, ao comentário inicial; o rótulo do ramo, ao começo
    da variante; o `(D)` é `$220`; o NAG de lado sai pelo replay (o das negras é o seguinte)."""
    itens = _itens("t:Partida", "± 1.e4 e5 2.Nf3 (∞ 2.f4 exf4) 2...Nc6 (D) 3.Bb5 →",
                   "a) 3...a6 4.Ba4", "b) 3...Nf6 4.O-O")
    saida, _ = _pgn(itens)
    jogo, = _ler(saida.texto)
    assert jogo.comment == "±"
    nf3 = jogo.next().next().next()
    assert nf3.san() == "Nf3" and not nf3.nags
    gambito = jogo.next().next().variations[1]
    assert gambito.san() == "f4" and gambito.starting_comment == "oo" or gambito.starting_comment == "∞"
    nc6 = nf3.next()
    assert nc6.nags == {220}
    bb5 = nc6.next()
    assert bb5.nags == {40}                                         # → das brancas: $40
    assert [v.starting_comment for v in bb5.variations[1:]] == ["b)"]
    assert "a)" in bb5.comment


def test_latin1(tmp_path):
    """A opção do ChessBase: o texto só com o que o Latin-1 tem — o traço, as reticências, as aspas
    curvas e os símbolos sem forma em Latin-1 trocados —, gravado em Latin-1; as figurinas dos
    comentários já saem em letras inglesas."""
    from core.editor import modelo as m, pgn_io

    itens = _itens("t:Partida", "Kasparov – Karpov", "1.e4 e5 2.Nf3 … the ♘ on f3 is “strong” ⩲")
    saida, _ = _pgn(itens, OpcoesDoPgn(titulo="Livro — um", latin1=True))
    saida.texto.encode("latin-1")
    assert "Kasparov" in saida.texto and "Livro - um" in saida.texto and "the N on f3" in saida.texto
    assert '"strong"' in saida.texto and "..." in saida.texto
    livro = m.Livro(metadados=m.Metadados(titulo="Livro — um"), capitulos=[m.Capitulo(arquivo="c.xhtml", blocos=[
        m.Titulo(trechos=[m.Trecho(texto="Partida")], nivel=1),
        m.Paragrafo(trechos=[m.Trecho(texto="1.e4 e5 2.Nf3 Nc6 ½–½")], estilo="notacao")])])
    caminho = tmp_path / "livro.pgn"
    relatorio = pgn_io.escrever_livro(livro, caminho, latin1=True)
    bruto = caminho.read_bytes()
    assert bruto.decode("latin-1").startswith('[Event "Livro - um"]') and relatorio.metadados["partidas"] == 1
    assert '[Result "1/2-1/2"]' in bruto.decode("latin-1")


def test_exportar_pgn_do_livro_roda_na_tarefa(tmp_path):
    """"Exportar PGN do livro…" passa pelo `j.task` (o motor lê o livro inteiro: fora da thread do Tk),
    sobre uma cópia do livro, e mostra a conclusão quando a tarefa acaba."""
    from editor_ambiente import Janela

    from ui.editor import menus

    with Janela() as t:
        j = t.j
        assert menus.item_de("exportar_pgn_do_livro") is not None
        assert j.menus.estado("exportar_pgn_do_livro") == "normal"
        chamadas = []

        class Espiao:
            def start(self, fn, on_done=None, on_error=None, on_cancel=None, **_kw):
                chamadas.append(fn)

                class Handle:
                    def raise_if_cancelled(self):
                        return None

                    def progress(self, *_a):
                        return None

                on_done(fn(Handle()))
                return True

            def is_running(self):
                return False

            def shutdown(self):
                return None

        original = j.task
        j.task = Espiao()
        try:
            caminho = str(tmp_path / "livro.pgn")
            assert j.executar("exportar_pgn_do_livro", caminho, False) == caminho
        finally:
            j.task = original
        assert len(chamadas) == 1 and os.path.isfile(caminho)
        conclusao = t.caixas.chamadas[-1]
        assert conclusao[0] == "conclusao" and conclusao[3] == caminho
        assert any(li.startswith("Partidas: ") for li in conclusao[2])


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider", "-o", "addopts="]))
