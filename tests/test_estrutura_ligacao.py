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
