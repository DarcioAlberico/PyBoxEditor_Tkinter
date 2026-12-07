"""
A figura de um tabuleiro decidida num lugar só (ME-16 do motor de estrutura, M-59).

`core/figura_do_tabuleiro.decidir` é a decisão — a leitura, o porteiro, a leitura estável, o lado da
legenda e o da legalidade — que o caminho do OCR (`livro._figura_do_diagrama`) e o do tabuleiro em
imagem num PDF de camada (`pdf_nativo._figura_da_imagem`) passam a dividir; antes, o segundo era cópia
pobre do primeiro (T-9: sem o lado pela legalidade nem a leitura estável). O desenho fica em cada
caminho. O módulo não importa `livro` nem `pdf_nativo`: o ciclo desfeito na PD-22 não volta.

As redes do diagrama são trocadas por dublês que leem a posição pedida, e o detector da imagem acha o
tabuleiro na imagem inteira: o que se mede é a decisão, não o modelo.
"""

from __future__ import annotations

import ast
from pathlib import Path

import chess
import fitz
import numpy as np
import pytest

from core import deteccao_de_tabuleiro, diagrama, figura_do_tabuleiro, livro, pdf_nativo, render_diagrama

#: O rei preto em xeque da torre branca: com as brancas a jogar a posição é ilegal, e com as pretas,
#: legal — o lado sai da legalidade, sem legenda.
SO_AS_PRETAS = "4k3/4R3/8/8/8/8/8/4K3"


@pytest.fixture
def redes(monkeypatch):
    """As redes leem `SO_AS_PRETAS` a 0,999, e o detector acha o tabuleiro na imagem inteira."""
    board = chess.Board(SO_AS_PRETAS + " w - - 0 1")
    pecas = {(7 - chess.square_rank(s), chess.square_file(s)): p.symbol() for s, p in board.piece_map().items()}
    monkeypatch.setattr(diagrama, "_casas_do_recorte", lambda recorte: {})
    monkeypatch.setattr(diagrama, "_residuos",
                        lambda quadros: {(r, c): (r, c) for r in range(8) for c in range(8)})
    monkeypatch.setattr(diagrama, "_probabilidade_de_peca",
                        lambda residuo: {k: (0.999 if k in pecas else 0.001) for k in residuo})

    def pontuar(residuos):
        linhas = []
        for k in residuos:
            linha = np.full(len(diagrama.SIMBOLOS), 0.001 / (len(diagrama.SIMBOLOS) - 1))
            linha[diagrama.SIMBOLOS.index(pecas[k])] = 0.999
            linhas.append(linha)
        return np.array(linhas)
    monkeypatch.setattr(diagrama, "_pontuar", pontuar)
    monkeypatch.setattr(deteccao_de_tabuleiro, "localizar",
                        lambda cinza, **kw: [(0, 0, cinza.shape[1], cinza.shape[0])])


def _opcoes(**mudar):
    valores = dict(dpi=300, dpi_figura=300, diagramas="render", coordenadas=False,
                   fonte=render_diagrama.FONTE_PADRAO, lado_do_diagrama=192,
                   moldura=render_diagrama.MOLDURA_PADRAO, cantos=render_diagrama.CANTO_PADRAO,
                   idioma="en", lex=None)
    valores.update(mudar)
    return pdf_nativo._Opcoes(**valores)


def _pagina_com_imagem():
    """Uma página de PDF com uma imagem clara de 160 × 160 pt, e a caixa dela."""
    doc = fitz.open()
    page = doc.new_page(width=300, height=300)
    caixa = fitz.Rect(50, 50, 210, 210)
    pix = fitz.Pixmap(fitz.csGRAY, fitz.IRect(0, 0, 160, 160), False)
    pix.set_rect(pix.irect, (250,))
    page.insert_image(caixa, pixmap=pix)
    return doc, page, caixa


def test_mesma_figura_pelos_dois_caminhos(redes):
    """A mesma imagem de tabuleiro, decidida pelo caminho do livro e pelo do `pdf_nativo`, dá o mesmo FEN,
    o mesmo lado e a mesma procedência — aqui, as pretas pela legalidade, que o `pdf_nativo` não tinha."""
    doc, page, caixa = _pagina_com_imagem()
    o = _opcoes()
    pela_imagem = pdf_nativo._figura_da_imagem(page, caixa, o)

    pix = page.get_pixmap(clip=caixa, dpi=o.dpi, colorspace=fitz.csGRAY, alpha=False)
    cinza = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    tab = (0, 0, cinza.shape[1], cinza.shape[0])
    d = livro.Diagrama(exclusao=tab, tabuleiro=tab)
    pelo_livro = livro._figura_do_diagrama(cinza, d, dpi=300, dpi_figura=300, modo="render",
                                           coordenadas=False, fonte=render_diagrama.FONTE_PADRAO, lado=192)

    assert pelo_livro.origem == pela_imagem.origem == "render"
    assert pelo_livro.fen == pela_imagem.fen == SO_AS_PRETAS + " b - - 0 1"
    assert pelo_livro.lado_a_jogar == pela_imagem.lado_a_jogar == "b"
    assert pelo_livro.lado_origem == pela_imagem.lado_origem == "legalidade"
    doc.close()


def test_a_legenda_manda_no_lado(redes):
    """Com a legenda dizendo o lado, ele vale e é o que o desenho mostra; sem legenda, a legalidade
    decide o FEN, mas o desenho não ganha o indicador de quem joga (o livro não o disse)."""
    cinza = np.full((400, 400), 250, np.uint8)
    tab = (0, 0, 400, 400)
    sem = figura_do_tabuleiro.decidir(cinza, tab)
    assert sem.passa and sem.fen.endswith(" b - - 0 1")
    assert (sem.lado_a_jogar, sem.lado_origem, sem.lado_da_legenda) == ("b", "legalidade", None)
    com = figura_do_tabuleiro.decidir(cinza, tab, legenda="Black to play")
    assert (com.lado_a_jogar, com.lado_origem, com.lado_da_legenda) == ("b", "legenda", "b")
    so_candidata = figura_do_tabuleiro.decidir(cinza, tab, ler=False, candidatas=True)
    assert not so_candidata.passa and so_candidata.fen is None and so_candidata.candidata is not None


def test_o_porteiro_reprova_pelos_dois_caminhos(redes, monkeypatch):
    """O que o porteiro reprova sai recortado pelos dois caminhos, com o motivo dele no aviso."""
    monkeypatch.setattr(diagrama, "confiavel", lambda leitura, **kw: (False, "a peça na casa mais fraca ficou em 70%"))
    monkeypatch.setattr(figura_do_tabuleiro, "leitura_estavel", lambda *a, **kw: None)
    doc, page, caixa = _pagina_com_imagem()
    pela_imagem = pdf_nativo._figura_da_imagem(page, caixa, _opcoes())
    cinza = np.full((300, 300), 250, np.uint8)
    d = livro.Diagrama(exclusao=(0, 0, 300, 300), tabuleiro=(0, 0, 300, 300))
    pelo_livro = livro._figura_do_diagrama(cinza, d, dpi=300, dpi_figura=300, modo="render",
                                           coordenadas=False, fonte=render_diagrama.FONTE_PADRAO, lado=192)
    for figura in (pela_imagem, pelo_livro):
        assert figura.origem == "recorte" and figura.fen is None
        assert figura.aviso == "a peça na casa mais fraca ficou em 70%"
        assert figura.lado_a_jogar is None
    doc.close()


def test_o_modulo_nao_importa_livro_nem_pdf_nativo():
    """O ciclo `livro` ↔ `pdf_nativo` que a PD-22 desfez não volta pela figura: o módulo da decisão não
    importa nenhum dos dois (lido do disco)."""
    arquivo = Path(figura_do_tabuleiro.__file__)
    arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
    importados = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            importados.update(a.name for a in no.names)
        elif isinstance(no, ast.ImportFrom):
            importados.add(no.module or "")
            importados.update(f"{no.module}.{a.name}" for a in no.names)
    proibidos = {"core.livro", "core.pdf_nativo", "livro", "pdf_nativo"}
    assert not importados & proibidos, importados & proibidos
