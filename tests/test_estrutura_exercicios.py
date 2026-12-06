"""
Os exercícios do livro e o par com a solução (ME-06 do motor de estrutura, M-17).

`rotulo_impresso` lê os rótulos de todos os livros por uma gramática só (prefixo, número composto,
lado, dificuldade); o par exercício ↔ solução tem espaço de nomes (capítulo, número) e exige a linha
da solução legal no diagrama do exercício; o enunciado só sugere o lado; a estipulação se lê, e só o
`#n` direto se confere; a solução no fim do livro abre a partida no diagrama do exercício.
"""

from __future__ import annotations

import pytest

from core.estrutura import exercicios
from core.estrutura.exercicios import e_so_rotulo, estipulacao, lado_do_enunciado, rotulo_impresso
from core.estrutura.itens import ItemDeDiagrama, ItemDeTexto, ItemDeTitulo, Sinais
from core.estrutura.motor import estruturar

_SINAIS = Sinais(None, None, None, None, "", "imagem", "")
#: Mate em 1: 1.Ra8#.
MATE_EM_UM = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"
#: Mate em 2: 1.Rd8+ Rxd8 2.Rxd8# (as torres dobradas contra a última fila).
MATE_EM_DOIS = "2r3k1/5ppp/8/8/8/8/3R1PPP/3R2K1 w - - 0 1"
OUTRO = "8/8/8/8/8/k7/8/4K3 w - - 0 1"


def _itens(*partes):
    saida = []
    for k, p in enumerate(partes):
        if p.startswith("t:"):
            saida.append(ItemDeTitulo(p[2:], 1, None))
        elif p.startswith("d:"):
            saida.append(ItemDeDiagrama(p[2:], None, "", "", "", "", (), None))
        else:
            saida.append(ItemDeTexto(p, (0, k), _SINAIS))
    return saida


def _estrutura(*partes):
    return estruturar(_itens(*partes), idioma="en", modo="marcar")


@pytest.mark.parametrize("texto, esperado", [
    ("Diagram 5-1", ("diagrama", 5, 1, None, None, 0)),
    ("D23", ("diagrama", None, 23, None, None, 0)),
    ("Exercise 1.2", ("exercicio", 1, 2, None, None, 0)),
    ("Test 3, position 5", ("teste", 3, 5, None, None, 0)),
    ("★★", ("", None, 0, None, None, 2)),
    ("16-46 W?", ("", 16, 46, None, "w", 0)),
    ("11-27 11/6 B?", ("", 11, 27, (11, 6), "b", 0)),
    ("⮞Ex.1—1⮜ ★★ △", ("exercicio", 1, 1, None, "w", 2)),
    ("➤ Ex. 22-4 ◀ ★★ ▼", ("exercicio", 22, 4, None, "b", 2)),
    ("3.12", ("", 3, 12, None, None, 0)),
    ("Ex. 4 (W)", ("exercicio", None, 4, None, "w", 0)),
])
def test_rotulos_reais(texto, esperado):
    """Um formato por linha: os que antes não casavam (`Diagram 5-1`, `D23`, `Exercise 1.2`,
    `Test 3, position 5`, `★★`), o Dvoretsky com o lado e o segundo número, o Yusupov com os enfeites
    e o triângulo; `3.12` traz o capítulo; as estrelas são dificuldade, nunca número."""
    r = rotulo_impresso(texto)
    assert (r.prefixo, r.capitulo, r.numero, r.exercicio, r.lado, r.dificuldade) == esperado
    assert e_so_rotulo(texto)


def test_rotulo_nao_e_lance():
    """O número de lance não é rótulo; o número seguido de outro número de lance é o do exercício
    (`12. 1.Rxe5`); os padrões do leitor são os de antes, reexportados."""
    from core import pdf_nativo

    assert rotulo_impresso("1.e4 e5") is None and rotulo_impresso("23...Rf8") is None
    assert rotulo_impresso("1. Nf3") is None and rotulo_impresso("1.♘f3") is None
    doze = rotulo_impresso("12. 1.Rxe5")
    assert doze is not None and doze.numero == 12 and not e_so_rotulo("12. 1.Rxe5")
    assert pdf_nativo._NUMERO_DO_DIAGRAMA is exercicios._NUMERO_DO_DIAGRAMA
    assert pdf_nativo._NUMERO_DO_EXERCICIO is exercicios._NUMERO_DO_EXERCICIO
    assert pdf_nativo.legenda_estrita("1-7") and pdf_nativo.legenda_estrita("(9-220)")
    assert not pdf_nativo.legenda_estrita("Diagram 5-1 W")


def test_par_exercicio_solucao():
    """O exercício (rótulo, enunciado, diagrama) e a solução de mesmo número no fim do capítulo
    formam o par, com as âncoras; o lado vem do rótulo."""
    estrutura = _estrutura("t:Chapter 1", "Ex. 1-1 △", f"d:{MATE_EM_UM}", "Some words about rooks.",
                           "t:Solutions", "Ex. 1-1", "1.Ra8# A back-rank mate.")
    exercicio, = estrutura.exercicios
    assert (exercicio.estado, exercicio.chave, exercicio.lado, exercicio.diagrama) == ("pareado", (1, 1), "w", 2)
    assert (exercicio.enunciado.item, exercicio.solucao.item) == (1, 5)
    assert not [s for s in estrutura.suspeitas if s.codigo == "solucao_sem_exercicio"]


def test_espaco_de_nomes():
    """A chave é (capítulo, número): `Ex. 1-1` e `Ex. 2-1` não colidem; o número nu da seção de
    soluções pega o capítulo do título ("Chapter 2 – Solutions"); dois exercícios com a mesma chave
    são `indeciso`; o número nu sem capítulo nenhum também; a solução sem exercício vira suspeita."""
    estrutura = _estrutura("t:Chapter 1", "Ex. 1-1", f"d:{MATE_EM_UM}", "t:Chapter 2", "Ex. 2-1", f"d:{MATE_EM_UM}",
                           "t:Chapter 2 – Solutions", "1.", "1.Ra8#", "Ex. 1-1", "1.Ra8#", "Ex. 3-3", "1.Ra8#")
    por_chave = {e.chave: e for e in estrutura.exercicios}
    assert por_chave[(1, 1)].estado == por_chave[(2, 1)].estado == "pareado"
    assert por_chave[(2, 1)].solucao.item == 7 and por_chave[(1, 1)].solucao.item == 9
    assert [s.ancora.item for s in estrutura.suspeitas if s.codigo == "solucao_sem_exercicio"] == [11]
    colisao = _estrutura("t:Chapter 1", "Ex. 1-1", f"d:{MATE_EM_UM}", "Ex. 1-1", f"d:{MATE_EM_UM}",
                         "Ex. 1-1", "1.Ra8#")
    assert {e.estado for e in colisao.exercicios} == {"indeciso"}
    sem_capitulo = _estrutura("Exercise 4", f"d:{MATE_EM_UM}", "Exercise 4", "1.Ra8#")
    assert [e.estado for e in sem_capitulo.exercicios] == ["indeciso"]


def test_par_exige_quatro_meios_lances():
    """Com a chave (capítulo, número) única, o par exige só a linha inteira da solução legal no
    diagrama do exercício — um meio-lance basta; o piso de 4 meios-lances fica só para escolher entre
    várias raízes possíveis (M-20 (d)). A linha que não joga no diagrama não forma o par."""
    curta = _estrutura("t:Chapter 1", "Ex. 1-1 △", f"d:{MATE_EM_UM}", "Ex. 1-1", "1.Ra8#")
    assert [e.estado for e in curta.exercicios] == ["pareado"]
    ilegal = _estrutura("t:Chapter 1", "Ex. 1-1 △", f"d:{OUTRO}", "Ex. 1-1", "1.Ra8#")
    assert [e.estado for e in ilegal.exercicios] == ["solucao_ilegal"]


def test_enunciado_so_sugere():
    """O enunciado dá o lado como sugestão, nas marcas de en, pt, es e de; o diagrama não muda por
    ele, e a tabela do leitor (`MARCAS_DO_LADO`) continua só em inglês."""
    from core import pdf_nativo

    assert lado_do_enunciado("Black to play and win") == "b"
    assert lado_do_enunciado("As pretas jogam e ganham", "pt") == "b"
    assert lado_do_enunciado("Juegan las blancas", "es") == "w"
    assert lado_do_enunciado("Weiß am Zug gewinnt", "de") == "w"
    assert lado_do_enunciado("White to play; Black to play") is None
    assert pdf_nativo.MARCAS_DO_LADO == {"en": {"W": "w", "B": "b"}}
    itens = _itens("t:Chapter 1", "Ex. 1-1", "Black to play and win", "d:r5k1/8/8/8/8/8/5PPP/6K1 w - - 0 1",
                   "Ex. 1-1", "1...Ra1#")
    estrutura = estruturar(itens, idioma="en", modo="marcar")
    exercicio, = estrutura.exercicios
    assert (exercicio.lado, exercicio.estado, exercicio.diagrama) == ("b", "pareado", 3)
    assert itens[3].fen == "r5k1/8/8/8/8/8/5PPP/6K1 w - - 0 1"


def test_estipulacao():
    """A estipulação se lê; só o `#n` direto se confere, com 2n − 1 meios-lances e mate no fim; a
    falha é `estipulacao_nao_confere` (o par fica), nunca `lance_ilegal`; o `h#` e o `s#` não se
    conferem."""
    assert estipulacao("White to play and mate in 2") == ("#", 2)
    assert estipulacao("#3") == ("#", 3) and estipulacao("h#2") == ("h#", 2) and estipulacao("s# 4") == ("s#", 4)
    assert estipulacao("Brancas jogam e dão mate em 3") == ("#", 3)
    assert estipulacao("Matt in 2 Zügen") == ("#", 2)
    assert estipulacao("White to play and win") is None
    certo = _estrutura("t:Chapter 1", "Ex. 1-1 △", "White to play and mate in 2", f"d:{MATE_EM_DOIS}",
                       "Ex. 1-1", "1.Rd8+ Rxd8 2.Rxd8#")
    exercicio, = certo.exercicios
    assert (exercicio.estado, exercicio.estipulacao) == ("pareado", "#2")
    assert not [s for s in certo.suspeitas if s.codigo in ("estipulacao_nao_confere", "lance_ilegal")]
    errado = _estrutura("t:Chapter 1", "Ex. 1-1 △", "White to play and mate in 2", f"d:{MATE_EM_DOIS}",
                        "Ex. 1-1", "1.h3 h6 2.g3")
    assert [e.estado for e in errado.exercicios] == ["pareado"]
    assert [s.codigo for s in errado.suspeitas if s.codigo == "estipulacao_nao_confere"] == ["estipulacao_nao_confere"]
    assert not [s for s in errado.suspeitas if s.codigo == "lance_ilegal"]


def test_solucao_no_fim_usa_o_diagrama_do_exercicio():
    """A solução no fim do livro abre a partida no diagrama do exercício de mesmo número (M-20 (d), a
    partir da ME-06), e não no último diagrama que passou nem na posição inicial."""
    estrutura = _estrutura("t:Chapter 1", "Ex. 1-1 △", f"d:{MATE_EM_UM}", "A position to remember:", f"d:{OUTRO}",
                           "t:Solutions", "Ex. 1-1", "1.Ra8#")
    partida, = [p for p in estrutura.partidas if p.principal.lances]
    assert partida.fen_inicial.split(" ")[0] == MATE_EM_UM.split(" ")[0]
    assert [lance.san for lance in partida.principal.lances] == ["Ra8#"]
