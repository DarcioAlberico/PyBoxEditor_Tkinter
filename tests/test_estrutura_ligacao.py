"""
A leitura candidata do diagrama (ME-05a do motor de estrutura, M-57).

Com o motor de estrutura ligado, cada figura de tabuleiro lido leva a `LeituraCandidata`: as duas
classes mais prováveis de cada uma das 64 casas, da mesma passada da rede — também a figura que o
porteiro mandou para o recorte, que é a que a ligação diagrama ↔ lance (ME-05b) mais precisa. A casa
lida vazia com ocupação duvidosa ganha a peça que talvez esteja ali. Com o motor desligado, nada
muda: a candidata é `None`, e o IR não a leva. A candidata vai e volta pelo IR.

As duas redes são trocadas por dublês: o teste diz qual casa é duvidosa e o que a rede de peças
diria, sem depender do modelo ler um desenho.
"""

from __future__ import annotations

import numpy as np
import pytest

from core import diagrama, livro
from core.pagina import CLASSE_DESCONHECIDA, CLASSES_DA_CANDIDATA, Figura, LeituraCandidata, PaginaExtraida

#: As casas impressas (linha, coluna): o rei preto em e8, o branco em e1, e e4 duvidosa (lida vazia).
REI_PRETO, REI_BRANCO, DUVIDOSA = (0, 4), (7, 4), (4, 4)


def _linha(**pontos):
    linha = np.zeros(len(diagrama.SIMBOLOS), np.float32)
    for simbolo, valor in pontos.items():
        linha[diagrama.SIMBOLOS.index(simbolo)] = valor
    return linha


@pytest.fixture
def redes(monkeypatch):
    """A ocupação: os reis firmes, e4 com 30% de peça (lida vazia, duvidosa), o resto vazio firme. A
    rede de peças, na ordem do lote: as ocupadas (e8, e1) e depois as duvidosas (e4: 80% cavalo)."""
    def ocupacao(residuo):
        p = {k: 0.001 for k in residuo}
        p[REI_PRETO] = p[REI_BRANCO] = 0.999
        p[DUVIDOSA] = 0.3
        return p

    def pecas(residuos):
        linhas = [_linha(k=1.0), _linha(K=1.0)] + [_linha(N=0.8, B=0.2)] * (len(residuos) - 2)
        return np.stack(linhas[:len(residuos)])

    monkeypatch.setattr(diagrama, "_probabilidade_de_peca", ocupacao)
    monkeypatch.setattr(diagrama, "_pontuar", pecas)


def _imagem():
    return np.full((160, 160), 250, np.uint8)


def test_casa_vazia_duvidosa_tem_alternativa(redes):
    """A casa lida vazia com ocupação abaixo do piso ganha a peça da rede como segunda leitura; a
    casa vazia firme fica com a segunda desconhecida; a leitura (o FEN) não muda."""
    sem = diagrama.ler(_imagem())
    com = diagrama.ler(_imagem(), candidatas=True)
    assert sem.fen() == com.fen() == "4k3/8/8/8/8/8/8/4K3 w - - 0 1"
    assert sem.alternativas is None
    candidata = diagrama.candidata(com, "")
    assert len(candidata.alternativas) == 64
    (primeira, p1), (segunda, p2) = candidata.top2("e4")
    assert primeira == "." and segunda == "N" and p1 == pytest.approx(0.7, abs=0.01)
    assert p2 == pytest.approx(0.24, abs=0.01)
    assert candidata.top2("a1")[1][0] == "?" and candidata.top2("e8")[0][0] == "k"
    assert candidata.alternativas[0][2] == CLASSE_DESCONHECIDA          # a8, vazia firme


def test_figura_reprovada_leva_a_candidata(redes, monkeypatch):
    """O diagrama que o porteiro manda para o recorte leva a candidata, com o motivo dele; o desenho
    aceito também; sem o pedido, nenhum dos dois."""
    d = livro.Diagrama(exclusao=(0, 0, 160, 160), tabuleiro=(0, 0, 160, 160))
    monkeypatch.setattr(diagrama, "confiavel", lambda leitura, **kw: (False, "a peça na casa mais fraca ficou em 70%"))
    figura = livro._figura_do_diagrama(_imagem(), d, dpi=300, dpi_figura=300, modo="render", coordenadas=False,
                                       fonte="SkakNew-Diagram", lado=192, leitura_candidata=True)
    assert figura.origem == "recorte" and figura.fen is None
    assert isinstance(figura.leitura_candidata, LeituraCandidata)
    assert figura.leitura_candidata.motivo.startswith("a peça na casa mais fraca")
    assert figura.leitura_candidata.fen.startswith("4k3/8/8/8/8/8/8/4K3")
    escolhido = livro._figura_do_diagrama(_imagem(), d, dpi=300, dpi_figura=300, modo="recorte",
                                          coordenadas=False, fonte="SkakNew-Diagram", lado=192,
                                          leitura_candidata=True)
    assert escolhido.origem == "recorte" and escolhido.leitura_candidata is not None


def test_desligado_sem_candidata(redes, monkeypatch, tmp_path):
    """Sem o motor, a figura sai sem candidata e o IR sem `candidate` — nos dois modos de diagrama e
    pela fachada inteira."""
    from core.editorial_adapters import pagina_extraida_para_pagina

    d = livro.Diagrama(exclusao=(0, 0, 160, 160), tabuleiro=(0, 0, 160, 160))
    for modo in ("render", "recorte"):
        figura = livro._figura_do_diagrama(_imagem(), d, dpi=300, dpi_figura=300, modo=modo, coordenadas=False,
                                           fonte="SkakNew-Diagram", lado=192)
        assert figura.leitura_candidata is None
        ir = pagina_extraida_para_pagina(PaginaExtraida(0, blocos=[figura]))
        assert "candidate" not in ir.blocks[0].decision.value

    from core.editorial_legacy import ExtratorDeLivro
    from core.editorial_pipeline import ProcessOptions

    pedidos = []
    monkeypatch.setattr(livro, "extrair", lambda *a, **kw: pedidos.append(kw) or [])
    extrator = ExtratorDeLivro(None, None)
    monkeypatch.setattr(extrator, "_leitores", lambda: (None, None, None))
    extrator(str(tmp_path / "x.pdf"), ProcessOptions(use_cache=False), None)
    extrator(str(tmp_path / "x.pdf"), ProcessOptions(use_cache=False, motor_de_estrutura="marcar"), None)
    assert "leitura_candidata" not in pedidos[0] and pedidos[1]["leitura_candidata"] is True

def test_candidata_ida_e_volta_no_ir(redes):
    """A candidata vai ao IR em `value["candidate"]` e volta à `Figura` pelo `_figura_do_valor`."""
    from core.editorial_adapters import blocos_de_volta, pagina_extraida_para_pagina

    leitura = diagrama.ler(_imagem(), candidatas=True)
    candidata = diagrama.candidata(leitura, "motivo")
    figura = Figura(b"\x89PNG", 10, 10, fen="4k3/8/8/8/8/8/8/4K3 w - - 0 1", origem="render",
                    leitura_candidata=candidata)
    ir = pagina_extraida_para_pagina(PaginaExtraida(0, blocos=[figura]))
    assert ir.blocks[0].decision.value["candidate"]["reason"] == "motivo"
    _bloco, volta = blocos_de_volta(ir)[0]
    assert volta.leitura_candidata == candidata
    assert LeituraCandidata.de_dict(candidata.para_dict()) == candidata
    assert CLASSES_DA_CANDIDATA[candidata.alternativas[60][0]] == "K"     # e1


# ----------------------------------------------------------------------
# M-22: a ligação diagrama ↔ lance (ME-05b)
# ----------------------------------------------------------------------

from core.estrutura import motor  # noqa: E402
from core.estrutura.itens import Casa2, ItemDeDiagrama, ItemDeTexto, ItemDeTitulo, Sinais  # noqa: E402

_SINAIS = Sinais(None, None, None, None, "", "camada", "")


def _fen(*sans, lado=None) -> str:
    import chess

    board = chess.Board()
    for san in sans:
        board.push_san(san)
    return f"{board.board_fen()} {lado or ('w' if board.turn else 'b')} - - 0 1"


def _itens(*partes):
    """`"t:..."` título, `("d", fen, ...)` diagrama, o resto parágrafo."""
    saida = []
    for k, parte in enumerate(partes):
        if isinstance(parte, ItemDeDiagrama):
            saida.append(parte)
        elif parte.startswith("t:"):
            saida.append(ItemDeTitulo(parte[2:], 1, None))
        else:
            saida.append(ItemDeTexto(parte, (0, k), _SINAIS))
    return saida


def _diagrama(fen, *, lado="", origem="", orientacao="branca", alternativas=()):
    return ItemDeDiagrama(fen, None, "", lado, origem, orientacao, alternativas, None)


def _ligacao(*partes):
    estrutura = motor.estruturar(_itens(*partes), idioma="en", modo="marcar")
    return estrutura, {lig.figura: lig for lig in estrutura.ligacoes}


def test_janela_pelos_ancestrais():
    """O diagrama com a posição de até 4 meios-lances antes do ponto confere, com o meio-lance."""
    estrutura, ligs = _ligacao("t:P", "1.e4 e5 2.Nf3 Nc6", _diagrama(_fen("e4", "e5", "Nf3")))
    lig = ligs[2]
    assert lig.veredito == "confere" and lig.meio_lance == 1 and lig.caminho == ("e4", "e5", "Nf3")
    assert lig.partida == estrutura.partidas[0].id


def test_defasagem_de_um_lance_confere():
    """O livro põe o diagrama um lance depois da posição dele ("3.Bb5" escrito, o diagrama de antes)."""
    _estrutura, ligs = _ligacao("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb5", _diagrama(_fen("e4", "e5", "Nf3", "Nc6")),
                                "3...a6 4.Ba4")
    assert ligs[2].veredito == "confere" and ligs[2].meio_lance == 1


def test_exercicio_no_meio_da_partida():
    """Um diagrama de exercício no meio de uma partida, com a numeração recomeçando, não é `difere`
    nem acusa nada: é posição nova."""
    exercicio = "8/8/8/4k3/8/8/4K3/8 w - - 0 1"
    estrutura, ligs = _ligacao("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb5", _diagrama(exercicio), "1.Kd3 Kd5 2.Kc3")
    assert ligs[2].veredito in ("posicao_nova", "sem_lance")
    assert not [s for s in estrutura.suspeitas if s.codigo == "diagrama_difere"]


def test_D_dentro_da_variante():
    """O `(D)` dentro de um parêntese liga a figura ao nó da variante."""
    _estrutura, ligs = _ligacao("t:P", "1.e4 e5 2.Nf3 (2.Bc4 Nf6 (D) 3.d3 Bc5) 2...Nc6 3.Bb5 a6",
                                _diagrama(_fen("e4", "e5", "Bc4", "Nf6")))
    assert ligs[2].veredito == "confere" and ligs[2].caminho == ("e4", "e5", "Bc4", "Nf6")


def test_D_da_nunn():
    """O `(D)` longe da figura (a Nunn põe o `(D)` no lance e a figura vinte meios-lances depois): a
    figura liga ao nó do `(D)`, fora dos 4 meios-lances da janela."""
    _estrutura, ligs = _ligacao("t:P", "1.e4 e5 (D) 2.Nf3 Nc6 3.Bb5 a6 4.Ba4 Nf6 5.O-O Be7",
                                _diagrama(_fen("e4", "e5")))
    assert ligs[2].veredito == "confere" and ligs[2].caminho == ("e4", "e5")


def test_figura_sem_D_nao_desloca():
    """Uma figura sem `(D)` entre as do texto não desloca as seguintes: cada uma liga pela igualdade."""
    outra = "8/8/8/4k3/8/8/4K3/8 w - - 0 1"
    _estrutura, ligs = _ligacao("t:P", "1.e4 e5 (D) 2.Nf3 Nc6 (D) 3.Bb5 a6 4.Ba4 Nf6 5.O-O Be7",
                                _diagrama(outra), _diagrama(_fen("e4", "e5", "Nf3", "Nc6")),
                                _diagrama(_fen("e4", "e5")))
    assert ligs[2].veredito != "confere"
    assert ligs[3].veredito == "confere" and ligs[4].veredito == "confere"


def test_indeciso_nao_gera_suspeita():
    """O diagrama que difere numa casa, sem a leitura candidata (as duas leituras do leitor), não vira
    `difere`: fica `indeciso`, sem suspeita — nunca se propõe peça que o leitor não viu."""
    import chess

    board = chess.Board(_fen("e4", "e5", "Nf3", "Nc6"))
    board.remove_piece_at(chess.H7)
    estrutura, ligs = _ligacao("t:P", "1.e4 e5 2.Nf3 Nc6", _diagrama(board.fen()), "3.Bb5 a6")
    assert ligs[2].veredito == "indeciso"
    assert not [s for s in estrutura.suspeitas if s.codigo == "diagrama_difere"]


def _alternativas(**casas):
    return tuple(Casa2(casa, pecas, (0.6, 0.4)) for casa, pecas in casas.items())


def test_difere_por_marca():
    """A peça a mais do diagrama numa casa vazia no replay, que o leitor dá como talvez vazia (o `x`,
    o ponto, a seta), é `difere_por_marca`, sem suspeita; a casa trocada com a peça do replay entre
    as duas leituras é `difere`, com a proposta."""
    import chess

    marca = chess.Board(_fen("e4", "e5", "Nf3", "Nc6"))
    marca.set_piece_at(chess.D4, chess.Piece(chess.KNIGHT, chess.BLACK))
    estrutura, ligs = _ligacao("t:P", "1.e4 e5 2.Nf3 Nc6",
                               _diagrama(marca.fen(), alternativas=_alternativas(d4=("n", "."))), "3.Bb5 a6")
    assert ligs[2].veredito == "difere_por_marca" and ligs[2].casas == ("d4",)
    assert not [s for s in estrutura.suspeitas if s.codigo == "diagrama_difere"]
    trocada = chess.Board(_fen("e4", "e5", "Nf3", "Nc6"))
    trocada.set_piece_at(chess.F3, chess.Piece(chess.BISHOP, chess.WHITE))
    estrutura, ligs = _ligacao("t:P", "1.e4 e5 2.Nf3 Nc6",
                               _diagrama(trocada.fen(), alternativas=_alternativas(f3=("B", "N"))), "3.Bb5 a6")
    assert ligs[2].veredito == "difere"
    sugestao, = [s for s in estrutura.suspeitas if s.codigo == "diagrama_difere"]
    assert sugestao.alternativas == ("f3=N",)


# ----------------------------------------------------------------------
# M-23 e M-24: a orientação e o lado pelo replay
# ----------------------------------------------------------------------

def _girar(fen: str) -> str:
    import chess

    board = chess.Board(None)
    board.set_board_fen(fen.split()[0])
    girado = chess.Board(None)
    for casa, peca in board.piece_map().items():
        girado.set_piece_at(63 - casa, peca)
    return girado.board_fen() + " " + " ".join(fen.split()[1:])


def test_girado_180():
    """O diagrama impresso do lado das pretas e lido como se fosse das brancas: os lances seguintes só
    jogam com ele girado (as peças no lugar, sem trocar as cores), e sai `orientacao_sugerida`; o
    diagrama certo não sugere nada."""
    certo = "8/8/8/4k3/8/8/4K3/8 w - - 0 1"
    estrutura, ligs = _ligacao("t:Exercicio", _diagrama(_girar(certo)), "1.Kd3 Kd5 2.Kc3")
    assert ligs[1].orientacao == "preta"
    assert [s.codigo for s in estrutura.suspeitas if s.codigo == "orientacao_sugerida"] == ["orientacao_sugerida"]
    estrutura, ligs = _ligacao("t:Exercicio", _diagrama(certo), "1.Kd3 Kd5 2.Kc3")
    assert ligs[1].orientacao == "branca"
    assert not [s for s in estrutura.suspeitas if s.codigo in ("orientacao_sugerida", "lado_sugerido")]


def test_quatro_hipoteses():
    """A orientação e o lado se escolhem juntos: o FEN que diz `w` com o texto começando em `1...` (as
    pretas jogam) sai com o lado das pretas sugerido, e a orientação fica; com um meio-lance só depois
    da figura, nenhuma hipótese se escolhe."""
    fen = "8/8/8/4k3/8/8/4K3/8 w - - 0 1"
    estrutura, ligs = _ligacao("t:Exercicio", _diagrama(fen), "1...Kd5 2.Kd3 Kc5")
    assert ligs[1].lado == "b" and ligs[1].orientacao == "branca"
    assert [s.alternativas for s in estrutura.suspeitas if s.codigo == "lado_sugerido"] == [("b",)]
    estrutura, _ligs = _ligacao("t:Exercicio", _diagrama(_girar(fen)), "1.Kd3")
    assert not [s for s in estrutura.suspeitas if s.codigo == "orientacao_sugerida"]


def test_legalidade_filtra_o_lado():
    """A legenda que diz "brancas a jogar" numa posição em que o rei preto está em xeque das brancas é
    impossível: a legalidade a tira da disputa, e o lado que sobra é sugerido."""
    xeque = "4k3/8/8/8/8/8/4R3/4K3 w - - 0 1"                   # a torre branca dá xeque no rei preto
    estrutura, ligs = _ligacao("t:Exercicio", _diagrama(xeque, lado="w", origem="legenda"), "1...Kd8 2.Kd2")
    assert ligs[1].lado == "b"
    assert [s.alternativas for s in estrutura.suspeitas if s.codigo == "lado_sugerido"] == [("b",)]


def test_conflito_vira_sugestao():
    """O lado que veio do lance (`lados_pelos_lances`) contra a legenda impressa: a legenda vence, e a
    diferença vira `lado_sugerido`, sem mexer na figura."""
    fen = "8/8/8/4k3/8/8/4K3/8 b - - 0 1"
    vizinho = "White to play. Weiß am Zug"
    estrutura, ligs = _ligacao("t:Exercicio", _diagrama(fen, lado="b", origem="lance"), vizinho)
    assert ligs[1].lado == "w"
    assert [s.alternativas for s in estrutura.suspeitas if s.codigo == "lado_sugerido"] == [("w",)]
    usuario = _diagrama(fen, lado="b", origem="usuario")
    estrutura, _ligs = _ligacao("t:Exercicio", usuario, vizinho)
    assert not [s for s in estrutura.suspeitas if s.codigo == "lado_sugerido"]   # o usuário fica fora


def test_motor_nao_escreve_na_figura(redes):
    """O motor lê as figuras e só sugere: o FEN, o lado, a origem e a orientação delas saem como
    entraram."""
    import copy

    from core.estrutura import da_pagina
    from core.pagina import Paragrafo

    figura = Figura(b"\x89PNG", 10, 10, fen="8/8/8/4k3/8/8/4K3/8 b - - 0 1", origem="render",
                    lado_a_jogar="b", lado_origem="lance", orientacao="branca")
    antes = copy.copy(figura)
    paginas = [PaginaExtraida(0, blocos=[Paragrafo("Ex", titulo=True), figura, Paragrafo("Weiß am Zug"),
                                         Paragrafo("1.Kd3 Kd5 2.Kc3")])]
    estrutura = motor.estruturar(da_pagina.itens_das_paginas(paginas), idioma="en", modo="marcar")
    assert [s.codigo for s in estrutura.suspeitas if s.codigo == "lado_sugerido"]
    assert (figura.fen, figura.lado_a_jogar, figura.lado_origem, figura.orientacao) == \
        (antes.fen, antes.lado_a_jogar, antes.lado_origem, antes.orientacao)


def test_origens_do_lado_fechadas():
    """O vocabulário da origem do lado é fechado: toda origem que o adapter grava ou lê do IR está em
    `ORIGENS_DO_LADO`, e a ligação só conhece as dele."""
    from core import editorial_adapters
    from core.estrutura import ligacao
    from core.pagina import ORIGENS_DO_LADO

    assert set(editorial_adapters._ORIGEM_NO_IR) | {"convencao"} <= set(ORIGENS_DO_LADO)
    assert set(editorial_adapters._ORIGEM_DO_LADO.values()) <= set(ORIGENS_DO_LADO)
    assert set(ligacao.PRECEDENCIA_DO_LADO) <= set(ORIGENS_DO_LADO) | {"replay"}


def test_sinais_impressos_so_sugerem():
    """"Schwarz am Zug" colado ao diagrama sugere as pretas; o mesmo sinal no meio de outro parágrafo,
    longe da figura, não conta."""
    fen = "8/8/8/4k3/8/8/4K3/8 w - - 0 1"
    estrutura, _ligs = _ligacao("t:Exercicio", _diagrama(fen, origem="convencao"), "Schwarz am Zug")
    assert [s.alternativas for s in estrutura.suspeitas if s.codigo == "lado_sugerido"] == [("b",)]
    estrutura, _ligs = _ligacao("t:Exercicio", _diagrama(fen, origem="convencao"), "Um texto qualquer.",
                                "Schwarz am Zug, diz outro livro.")
    assert not [s for s in estrutura.suspeitas if s.codigo == "lado_sugerido"]


def test_paridade_de_lado_pelo_conjunto():
    """O script da paridade (M-24, ME-05b) casa a figura do conjunto pela página e pela ordem dela na
    página, e conta o lado da legenda mantido também quando o primeiro lance é do outro lado ("Black
    is planning 1...Kd7"), sem `lado_sugerido` e sem mudar a figura."""
    from scripts.medidas.paridade_de_lado import paridade

    from core.pagina import Paragrafo

    fen = "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"
    outra = Figura(b"", 1, 1, fen="8/8/8/8/8/8/8/K6k w - - 0 1")
    figura = Figura(b"", 1, 1, fen=fen, lado_a_jogar="w", lado_origem="legenda")
    paginas = [PaginaExtraida(4, blocos=[Paragrafo("Diagram 1"), outra, figura,
                                         Paragrafo("Black is planning 1...Kd7."), Paragrafo("1.e4 Kd7 2.Kf2 Ke6")])]
    conjunto = {"figuras": [{"pagina": 5, "figura": 2, "legenda": "w", "primeiro_lance": "b"}]}
    contagem = paridade(paginas, conjunto)["contagem"]
    assert contagem["legendas"] == contagem["ligadas"] == contagem["lado_igual_a_legenda"] == 1
    assert contagem["discordantes_com_o_lado_da_legenda"] == 1
    assert contagem["lado_sugerido_contra_a_legenda"] == contagem["figuras_mudadas_pelo_motor"] == 0
