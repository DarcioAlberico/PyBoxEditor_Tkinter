"""
A substituição de glifos poupa o diagrama composto casa a casa.

O Dvoretsky de 2025 compõe cada casa do diagrama como um texto à parte — o
glifo em Chess-Merida, precedido de um espaço de 0,7 pt acima da linha de base
—, e o MuPDF devolve um bloco de uma linha por casa. `is_block_a_diagram`, que
pede quatro linhas num bloco, não via tabuleiro nenhum, e a conversão apagava
as 64 casas com o retângulo branco e as reescrevia como figurina. Quem acha o
tabuleiro agora é o decodificador da camada (`pdf_nativo`, F110), pela página
inteira (`chess_pdf_processor.diagramas_em_fonte`).

Os testes montam essa composição com o próprio PyMuPDF e conferem que o
tabuleiro sai intocado, e que a figurina no meio da frase — na mesma fonte e na
mesma página — continua sendo substituída. O do fim roda sobre o Dvoretsky de
`PDF/` quando ele está na máquina.
"""

import glob
import os

import fitz
import pytest

from config.paths import projeto_dir, recurso
from core import chess_pdf_processor as cpp
from core import pdf_nativo, render_diagrama
from core.chess_pdf_processor import analisar_substituicao

MERIDA = str(recurso("fonts/ChessMerida-Diagram.ttf"))
FIGURINA = str(recurso("fonts/SkakNew-Figurine.otf"))

#: O diagrama 1-7 do Dvoretsky.
FEN = "8/1k6/1p6/1K6/P1P5/8/8/8"

CASA = 20.0


# ----------------------------------------------------------------------
# PDFs de prova
# ----------------------------------------------------------------------

def _casa_a_casa(pagina, x0=220.0, y0=200.0, filas=8, colunas=8):
    """
    O diagrama como o Dvoretsky compõe: cada casa um texto à parte, o glifo em
    Merida precedido de um espaço de 0,7 pt que fica acima da linha de base.

    É esse salto de linha de base num corpo tão pequeno que faz o MuPDF abrir um
    bloco por casa. Sem o espaço, as casas se juntam de novo em linhas, e o
    tabuleiro sai num bloco de oito — o caso que a heurística de bloco sempre
    pegou.
    """
    impresso = render_diagrama.linhas(FEN, render_diagrama.carregar("ChessMerida-Diagram"))
    for i, linha in enumerate(impresso[:filas]):
        for j, glifo in enumerate(linha[:colunas]):
            x, y = x0 + j * CASA, y0 + (i + 1) * CASA
            pagina.insert_text((x - 0.08, y - 0.2 * CASA), " ", fontfile=MERIDA,
                               fontname="merida", fontsize=0.7)
            pagina.insert_text((x, y), glifo, fontfile=MERIDA, fontname="merida",
                               fontsize=CASA)
    return fitz.Rect(x0, y0, x0 + colunas * CASA, y0 + filas * CASA)


def _frase(pagina, figurina, arquivo=MERIDA, apelido="merida", x=60.0, y=100.0):
    """A frase `The knight goes Nf3 next.`, com a figurina noutra fonte."""
    for texto, fonte in (("The knight goes ", None), (figurina, arquivo),
                         ("f3 next.", None)):
        if fonte:
            pagina.insert_text((x, y), texto, fontfile=fonte, fontname=apelido, fontsize=10)
            x += fitz.Font(fontfile=fonte).text_length(texto, fontsize=10)
        else:
            pagina.insert_text((x, y), texto, fontname="helv", fontsize=10)
            x += fitz.get_text_length(texto, fontname="helv", fontsize=10)


def _pagina(caminho, **tabuleiro):
    """A frase com a figurina em Merida e, abaixo dela, o tabuleiro casa a casa."""
    doc = fitz.open()
    pagina = doc.new_page(width=600, height=800)
    _frase(pagina, "N")
    caixa = _casa_a_casa(pagina, **tabuleiro)
    doc.save(caminho)
    doc.close()
    return str(caminho), caixa


def _simular(pdf, tmp_path):
    return analisar_substituicao(pdf, str(tmp_path / "simulada.pdf"), dry_run=True,
                                 gravar_relatorio=False)


def _no(caixa, substituicoes):
    """As substituições que encostam na caixa."""
    return [s for s in substituicoes if fitz.Rect(s.bbox).intersects(caixa)]


def _pixels(pdf, caixa):
    with fitz.open(pdf) as doc:
        return doc[0].get_pixmap(clip=caixa, dpi=100).samples


# ----------------------------------------------------------------------
# O tabuleiro casa a casa
# ----------------------------------------------------------------------

def test_o_tabuleiro_casa_a_casa_nao_e_substituido(tmp_path):
    pdf, tabuleiro = _pagina(tmp_path / "entrada.pdf")
    with fitz.open(pdf) as doc:
        blocos = [b for b in doc[0].get_text("dict")["blocks"]
                  if b.get("type", 0) == 0 and fitz.Rect(b["bbox"]).intersects(tabuleiro)]
    # A prova reproduz o livro: um bloco por casa, e nenhum que a heurística de
    # bloco reconheça — sem isto, o teste passaria pelo caminho antigo.
    assert len(blocos) == 64
    assert not any(cpp.is_block_a_diagram(b) for b in blocos)

    rel = _simular(pdf, tmp_path)

    assert _no(tabuleiro, rel.substituicoes) == [], "a conversão ia pintar o tabuleiro"
    assert [(s.texto_original, s.texto_substituto) for s in rel.substituicoes] == [("N", "♘")]
    # 64 glifos e 64 espaços de 0,7 pt, num registro só.
    assert rel.diagramas_ignorados == [(0, 128)]


def test_a_conversao_devolve_o_tabuleiro_intacto(tmp_path):
    """O retângulo branco não passa pelo tabuleiro — e passa pela figurina."""
    pdf, tabuleiro = _pagina(tmp_path / "entrada.pdf")
    saida = str(tmp_path / "saida.pdf")
    simulado = _simular(pdf, tmp_path)
    convertido = analisar_substituicao(pdf, saida, gravar_relatorio=False)

    assert convertido.diagramas_ignorados == simulado.diagramas_ignorados == [(0, 128)]
    [figurina] = convertido.substituicoes
    em_volta = tabuleiro + (-5, -5, 5, 5)
    assert _pixels(saida, em_volta) == _pixels(pdf, em_volta), "o tabuleiro mudou"
    caixa = fitz.Rect(figurina.bbox)
    assert _pixels(saida, caixa) != _pixels(pdf, caixa), "a figurina não foi reescrita"


def test_o_canto_de_tabuleiro_tambem_fica_de_fora(tmp_path):
    """Quatro por quatro casas não fecham 8×8: é pedaço, e pedaço não é texto."""
    pdf, canto = _pagina(tmp_path / "canto.pdf", filas=4, colunas=4)
    rel = _simular(pdf, tmp_path)
    assert _no(canto, rel.substituicoes) == []
    assert rel.diagramas_ignorados == [(0, 32)]


def test_o_tabuleiro_num_bloco_so_e_registrado_uma_vez(tmp_path):
    """
    Escrito linha a linha, o tabuleiro sai num bloco de oito linhas, que
    `is_block_a_diagram` pula inteiro. O decodificador acha o mesmo tabuleiro,
    e o registro continua um só.
    """
    doc = fitz.open()
    pagina = doc.new_page(width=600, height=800)
    impresso = render_diagrama.linhas(FEN, render_diagrama.carregar("ChessMerida-Diagram"))
    for i, linha in enumerate(impresso):
        pagina.insert_text((220, 200 + (i + 1) * CASA), linha, fontfile=MERIDA,
                           fontname="merida", fontsize=CASA)
    caminho = tmp_path / "linhas.pdf"
    doc.save(caminho)
    doc.close()

    rel = _simular(str(caminho), tmp_path)
    assert rel.substituicoes == []
    assert rel.diagramas_ignorados == [(0, 8)]


def test_o_span_conta_pelo_centro_e_nao_pela_caixa_inteira():
    """O espaço da coluna `a` começa 0,08 pt antes da casa (Dvoretsky, p. 21)."""
    caixa = fitz.Rect(379.22, 54.25, 569.95, 245.0)
    espaco = {"bbox": (379.14, 72.61, 379.86, 73.34)}
    assert cpp.is_diagram_span(espaco, [caixa])
    assert not cpp.is_diagram_span(espaco)
    assert not cpp.is_diagram_span({"bbox": (60.0, 90.0, 70.0, 100.0)}, [caixa])


def test_a_pagina_sem_fonte_de_diagrama_nao_e_lida_de_novo(tmp_path, monkeypatch):
    """
    A figurina em SkakNew-Figurine é de xadrez, mas a fonte não é de diagrama:
    não há tabuleiro em fonte a procurar, e a página não é extraída outra vez.
    """
    lidas = []
    glifos = pdf_nativo._glifos

    def contando(page):
        lidas.append(page.number)
        return glifos(page)

    monkeypatch.setattr(pdf_nativo, "_glifos", contando)
    doc = fitz.open()
    _frase(doc.new_page(width=400, height=200), "N", arquivo=FIGURINA, apelido="fig")
    caminho = tmp_path / "so_figurina.pdf"
    doc.save(caminho)
    doc.close()

    rel = _simular(str(caminho), tmp_path)
    assert [s.texto_substituto for s in rel.substituicoes] == ["♘"]
    assert lidas == []


# ----------------------------------------------------------------------
# O livro de verdade, quando está na máquina
# ----------------------------------------------------------------------

def test_dvoretsky_o_diagrama_1_7_nao_e_substituido(tmp_path):
    """p. 21 (índice 20): o tabuleiro são 64 blocos de uma casa cada."""
    achados = sorted(glob.glob(os.path.join(str(projeto_dir()), "PDF", "Dvoretsky*", "*.pdf")))
    if not achados:
        pytest.skip("PDF do corpus ausente: Dvoretsky*/*.pdf")
    with fitz.open(achados[0]) as livro, fitz.open() as pagina:
        pagina.insert_pdf(livro, from_page=20, to_page=20)
        pagina.save(tmp_path / "p21.pdf")

    rel = _simular(str(tmp_path / "p21.pdf"), tmp_path)
    assert rel.substituicoes == []
    assert rel.diagramas_ignorados == [(0, 128)]
