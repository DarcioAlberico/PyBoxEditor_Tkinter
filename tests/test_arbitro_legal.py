"""
O árbitro do diagrama não inventa rei nem passa da conta (ME-00e do motor de estrutura, M-70).

`diagrama._arbitrar` promovia a rei a casa mais barata sempre que faltava um, sem piso, e o
`_plausivel` só olhava peões ≤ 8 e peças ≤ 16. O diagrama que não é posição de jogo — a ala
de peões sem rei, o problema das 8 damas, a rota do cavalo — saía com um rei inventado ou
passava como posição. Agora: sem os dois reis, o diagrama é **ilustrativo** (as 64 casas
ficam como a rede as leu, `AVISO_SEM_REI`, o porteiro o barra); e a conta de promoção, por
lado, substitui as duas regras (`AVISO_FORA_DA_CONTA`).

O `ler` roda inteiro, com as redes trocadas por dublês que dão a leitura pedida.
"""

from __future__ import annotations

import chess
import numpy as np
import pytest

from core import diagrama
from core.diagrama_modelo import _cabe_na_conta, _plausivel


def _ler(monkeypatch, colocacao: str, *, quase_rei=None):
    """`diagrama.ler` sobre uma imagem qualquer, com a rede dizendo `colocacao` (a parte
    de peças do FEN) a 0,95; `quase_rei = (casa, simbolo, p)` dá a uma casa vazia uma
    peça com o rei em segundo lugar."""
    board = chess.Board(colocacao + " w - - 0 1") if " " not in colocacao else chess.Board(colocacao)
    pecas = {}
    for casa, peca in board.piece_map().items():
        pecas[(7 - chess.square_rank(casa), chess.square_file(casa))] = peca.symbol()
    if quase_rei:
        (linha, coluna), simbolo, p = quase_rei
        pecas[(linha, coluna)] = ("quase", simbolo, p)

    monkeypatch.setattr(diagrama, "_casas_do_recorte", lambda recorte: {})
    monkeypatch.setattr(diagrama, "_residuos",
                        lambda quadros: {(r, c): (r, c) for r in range(8) for c in range(8)})
    monkeypatch.setattr(diagrama, "_probabilidade_de_peca",
                        lambda residuo: {k: (0.99 if k in pecas else 0.01) for k in residuo})

    def pontuar(residuos):
        linhas = []
        for k in residuos:
            linha = np.full(len(diagrama.SIMBOLOS), 0.05 / (len(diagrama.SIMBOLOS) - 1))
            lido = pecas[k]
            if isinstance(lido, tuple):
                _q, rei, p = lido
                linha[:] = (1 - p - 0.6) / (len(diagrama.SIMBOLOS) - 2)
                linha[diagrama.SIMBOLOS.index("P")] = 0.6
                linha[diagrama.SIMBOLOS.index(rei)] = p
            else:
                linha[diagrama.SIMBOLOS.index(lido)] = 0.95
            linhas.append(linha)
        return np.array(linhas)
    monkeypatch.setattr(diagrama, "_pontuar", pontuar)
    return diagrama.ler(np.full((400, 400), 255, dtype=np.uint8))


def test_sem_rei_e_ilustrativo(monkeypatch):
    """A ala de peões sem rei: nenhum rei inventado, o aviso, o porteiro barra."""
    for colocacao in ("8/8/p1P5/P7/8/8/8/8", "8/5ppp/8/8/8/8/5PPP/8"):
        leitura = _ler(monkeypatch, colocacao)
        simbolos = [c.simbolo for c in leitura.ocupadas]
        assert "K" not in simbolos and "k" not in simbolos
        assert leitura.arbitradas == 0
        assert diagrama.AVISO_SEM_REI in leitura.avisos
        assert diagrama.confiavel(leitura) == (False, "diagrama ilustrativo: sem os dois reis")


def test_um_rei_so_com_piso(monkeypatch):
    """Faltando um rei só, a casa mais barata vira rei se a rede der ao rei o piso."""
    colocacao = "8/8/8/4k3/8/8/8/8"
    # Numa casa do meio (e3): na ponta, o peão lido já sai pelo árbitro dos peões.
    quase = ((5, 4), "K", 0.3)
    monkeypatch.setattr(diagrama, "_PISO_DO_REI_PROMOVIDO", 0.2)
    leitura = _ler(monkeypatch, colocacao, quase_rei=quase)
    assert [c.simbolo for c in leitura.ocupadas].count("K") == 1
    assert diagrama.AVISO_SEM_REI not in leitura.avisos
    monkeypatch.setattr(diagrama, "_PISO_DO_REI_PROMOVIDO", 0.5)
    leitura = _ler(monkeypatch, colocacao, quase_rei=quase)
    assert "K" not in [c.simbolo for c in leitura.ocupadas]
    assert diagrama.AVISO_SEM_REI in leitura.avisos


def _conta(colocacao: str) -> bool:
    board = chess.Board(colocacao + " w - - 0 1")
    simbolos, casas = [], []
    for casa, peca in board.piece_map().items():
        simbolos.append(peca.symbol())
        casas.append((7 - chess.square_rank(casa), chess.square_file(casa)))
    return _cabe_na_conta(simbolos, casas)


def test_tres_damas_passa():
    # 6 peões e 3 damas: 6 + 2 = 8.
    assert _conta("4k3/8/8/8/8/QQQ5/PPPPPP2/4K3")


def test_nove_damas_ilustrativo(monkeypatch):
    # Nove damas cabem (oito promovidas e a original); com mais um peão, não.
    assert _conta("QQQQQQQQ/Q7/8/8/8/8/8/k6K")
    assert not _conta("QQQQQQQQ/Q7/8/8/8/8/P7/k6K")
    leitura = _ler(monkeypatch, "QQQQQQQQ/Q7/8/8/8/8/P7/k6K")
    assert diagrama.AVISO_FORA_DA_CONTA in leitura.avisos
    assert diagrama.confiavel(leitura)[1] == "diagrama ilustrativo: fora da conta de promoção"


def test_dois_bispos_claros_com_oito_peoes():
    # b7 e d7 são claras (a8 é clara); com oito peões, o segundo bispo claro não cabe.
    assert not _conta("4k3/1B1B4/8/8/8/8/PPPPPPPP/4K3")
    # Um claro e um escuro é a dupla de sempre.
    assert _conta("4k3/1B2B3/8/8/8/8/PPPPPPPP/4K3")


def test_tres_bispos_um_promovido_passa():
    """7 peões, 2 bispos escuros e 1 claro: uma promoção, válida (o Σ não conta o bispo)."""
    # a8 é clara; b8 e d8, escuras.
    assert _conta("BB1Bk3/8/8/8/8/8/PPPPPPP1/4K3")
    assert not _conta("BB1Bk3/8/8/8/8/8/PPPPPPPP/4K3")


def test_64_casas_ficam(monkeypatch):
    """O ilustrativo guarda as 64 casas como a rede as leu: nenhuma trocada."""
    leitura = _ler(monkeypatch, "8/8/p1P5/P7/8/8/8/8")
    assert len(leitura.casas) == 64
    assert sorted((c.linha, c.coluna, c.simbolo) for c in leitura.ocupadas) == [
        (2, 0, "p"), (2, 2, "P"), (3, 0, "P")]


def test_plausivel_usa_a_conta():
    assert not _plausivel(["K", "k", "P"] + ["Q"] * 9,
                          [(7, 4), (0, 4), (6, 0)] + [(3, i) for i in range(8)] + [(4, 0)])
    assert _plausivel(["K", "k", "Q", "Q"], [(7, 4), (0, 4), (3, 3), (4, 4)])


@pytest.mark.parametrize("colocacao", ["4k3/8/8/8/8/8/8/4K3", "r3k2r/pppppppp/8/8/8/8/PPPPPPPP/R3K2R"])
def test_posicao_de_jogo_nao_e_ilustrativa(monkeypatch, colocacao):
    leitura = _ler(monkeypatch, colocacao)
    assert not ({diagrama.AVISO_SEM_REI, diagrama.AVISO_FORA_DA_CONTA} & set(leitura.avisos))
