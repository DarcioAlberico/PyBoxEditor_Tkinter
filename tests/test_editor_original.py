"""
Testes da ED-18: `core/editor/original.py` (a caixa em pontos, a origem na linha do código,
o bloco no ponto da página, a navegação pelas suspeitas, a troca dos blocos de uma página
relida) e, na janela, a aba "Página do PDF" da coluna da direita (`F9`, ED-27) que segue o
cursor nos dois modos e leva ao bloco pelo clique, o zoom dela (ED-28), a página sozinha na
vista Código (ED-29), o `F4`, e "Reler a página do PDF…" e "Reler o trecho" (ED-30) com um
leitor de mentira.

Rodar sem pytest:      python tests/test_editor_original.py
"""

import os
import sys
import textwrap
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

from core.editor import importar_ir, modelo
from core.editor import original as co
from test_editor_importar_ir import documento_sintetico


def _livro():
    livro, _ = importar_ir.de_documento(documento_sintetico(), dividir="pagina")
    return livro


def _bloco(livro, texto):
    return next(b for c in livro.capitulos for b in c.blocos if hasattr(b, "trechos") and texto in modelo.texto_de(b))


# ----------------------------------------------------------------------
# O núcleo
# ----------------------------------------------------------------------

def test_caixa_da_leitura_em_pontos():
    assert co.caixa_em_pontos((0, 100, 800, 140), 300) == pytest.approx((0, 24, 192, 33.6))
    assert co.caixa_em_pontos((72, 72, 144, 144), 72) == (72, 72, 144, 144)
    assert co.caixa_em_pontos((300, 0, 600, 300), 0) == pytest.approx((72, 0, 144, 72))     # sem dpi: 300


def test_origem_na_linha_do_codigo():
    texto = ('<body>\n<p data-origem-pagina="doc-p0002" data-origem-bloco="b1" data-origem-caixa="1,2,3,4">a</p>\n'
             '<p>sem origem</p>\n<p data-origem-bloco="b2" data-origem-pagina="doc-p0003">b</p>\n</body>')
    assert co.origem_na_linha(texto, 1) is None
    origem = co.origem_na_linha(texto, 3)                 # a linha sem origem fica com a de cima
    assert origem.bloco_id == "b1" and origem.pagina == 1 and origem.caixa == (1, 2, 3, 4)
    assert co.origem_na_linha(texto, 4).bloco_id == "b2" and co.origem_na_linha(texto, 99).pagina == 2


def test_origem_vizinha_na_linha_do_codigo():
    texto = ('<body>\n<hr class="pagina" data-pagina="9" epub:type="pagebreak" role="doc-pagebreak"/>\n'
             '<p data-origem-bloco="b1" data-origem-pagina="doc-p0009" data-origem-caixa="1,2,3,4">a</p>\n'
             '<hr class="pagina" data-pagina="10" epub:type="pagebreak"/>\n'
             '<hr class="pagina" data-pagina="11" epub:type="pagebreak"/>\n'
             '<p data-origem-bloco="b2" data-origem-pagina="doc-p0011" data-origem-caixa="5,6,7,8">b</p>\n</body>')
    def em(linha):
        origem = co.origem_na_linha(texto, linha, vizinha=True)
        return origem and (origem.pagina, origem.bloco_id, origem.caixa)

    assert co.origem_na_linha(texto, 1) is None                      # sem vizinha, como antes
    assert em(1) == em(2) == (8, "b1", None)                         # o cabeçalho e a marca: o bloco seguinte
    assert em(3) == (8, "b1", (1, 2, 3, 4))
    assert em(4) is None                                             # a página 10 não tem bloco do PDF
    assert em(5) == (10, "b2", None) and em(6) == em(7) == (10, "b2", (5, 6, 7, 8))
    assert co.origem_na_linha("<body>\n<p>à mão</p>\n</body>", 2, vizinha=True) is None


def test_origem_vizinha_da_marca_e_do_texto_escrito_a_mao():
    def com(pagina, bloco_id):
        return modelo.Paragrafo(trechos=[modelo.Trecho(texto=bloco_id)],
                                origem=modelo.Origem(page_id=f"p{pagina}", bloco_id=bloco_id, pagina=pagina,
                                                     caixa=(0, 0, 10, 10)))

    meu = modelo.Paragrafo(trechos=[modelo.Trecho(texto="à mão")])
    blocos = [modelo.MarcaDePagina(pagina=9), com(8, "a"), com(8, "b"),
              modelo.MarcaDePagina(pagina=10), meu, com(9, "c")]
    assert co.origem_vizinha(blocos, 1) is blocos[1].origem                 # com origem: a dele
    marca = co.origem_vizinha(blocos, 0)                                     # a marca: o bloco depois dela
    assert marca.pagina == 8 and marca.bloco_id == "a" and marca.caixa is None
    assert blocos[1].origem.caixa == (0, 0, 10, 10)                          # o original não muda
    proprio = co.origem_vizinha(blocos, 4)                                   # à mão depois da marca: a dela
    assert proprio.pagina == 9 and proprio.caixa is None
    assert co.origem_vizinha([meu, com(3, "x")], 0).pagina == 3            # começo do capítulo: o seguinte
    assert co.origem_vizinha([modelo.MarcaDePagina(pagina=2), modelo.MarcaDePagina(pagina=3)], 0) is None


def test_ajuste_e_escala_do_zoom():
    assert co.ajuste_do_zoom("pagina") == "pagina" and co.ajuste_do_zoom(2) == 2.0
    assert co.ajuste_do_zoom(99) == co.ZOOM_MAXIMO and co.ajuste_do_zoom(0.01) == co.ZOOM_MINIMO
    assert co.ajuste_do_zoom(1.6 * 1.25) == 2.0                                 # o layout guarda 2.0, não 2.0000000000000004
    for estranho in ("xyz", None, True, -1, 0, float("nan"), [2]):
        assert co.ajuste_do_zoom(estranho) == "largura"
    # página de 300×420 pt num painel de 600×420 px
    assert co.escala_da_pagina("largura", 600, 420, 300, 420) == 2.0
    assert co.escala_da_pagina("pagina", 600, 420, 300, 420) == 1.0          # a altura manda
    assert co.escala_da_pagina("pagina", 150, 9999, 300, 420) == 0.5         # a largura manda
    assert co.escala_da_pagina(1.5, 600, 420, 300, 420) == 3.0
    assert co.escala_da_pagina(6.0, 3000, 420, 300, 420) == co.LARGURA_MAXIMA_PX / 300     # o teto da imagem


def test_recortar_pagina_corta_a_imagem_e_o_texto_tambem_na_pagina_girada(tmp_path):
    import fitz

    doc = fitz.open()
    for rotacao in (0, 90):
        pagina = doc.new_page(width=300, height=420)
        pagina.insert_text((20, 40), "ALTO", fontsize=12)
        pagina.insert_text((20, 400), "BAIXO", fontsize=12)
        pagina.set_rotation(rotacao)
    doc.save(str(tmp_path / "g.pdf"))
    doc.close()
    for indice in (0, 1):
        with fitz.open(str(tmp_path / "g.pdf")) as vista:
            pag = vista[indice]
            # a palavra como o painel a vê (o get_text devolve sem a rotação)
            alvo = next(fitz.Rect(w[:4]) * pag.rotation_matrix for w in pag.get_text("words") if w[4] == "BAIXO")
        destino = str(tmp_path / f"r{indice}.pdf")
        usado = co.recortar_pagina(str(tmp_path / "g.pdf"), indice, (alvo.x1 + 5, alvo.y1 + 5, alvo.x0 - 5,
                                                                     alvo.y0 - 5), destino)
        assert usado == pytest.approx((alvo.x0 - 5, alvo.y0 - 5, alvo.x1 + 5, alvo.y1 + 5))
        with fitz.open(destino) as recorte:
            assert len(recorte) == 1 and recorte[0].get_text().strip() == "BAIXO"       # o ALTO ficou fora
            assert recorte[0].rect.width == pytest.approx(alvo.width + 10)
    with pytest.raises(ValueError, match="pequeno"):
        co.recortar_pagina(str(tmp_path / "g.pdf"), 0, (10, 10, 12, 80), str(tmp_path / "x.pdf"))


def test_trazer_do_recorte_e_trocar_so_os_blocos_do_trecho():
    livro = _livro()
    paragrafo = _bloco(livro, "Texto com negrito no meio.")           # caixa (0, 24, 192, 33,6) pt
    regiao = (0, 20, 200, 40)
    dentro = co.blocos_no_trecho(livro, 0, regiao, 300)
    assert [b for _a, b in dentro] == [paragrafo]                       # o diagrama fica de fora
    # a caixa de margem a margem: o centro (96 pt) fora do trecho, mas 47 % da área dentro
    assert [b for _a, b in co.blocos_no_trecho(livro, 0, (0, 20, 90, 40), 300)] == [paragrafo]
    assert co.blocos_no_trecho(livro, 0, (0, 20, 60, 40), 300) == []    # 31 %: fica
    lido = modelo.Paragrafo(trechos=[modelo.Trecho(texto="Texto com negrlto no meio.")],
                            origem=modelo.Origem(page_id="trecho-p0001", bloco_id="b0", pagina=0,
                                                 caixa=(0, 0, 100, 20)))
    marca = modelo.MarcaDePagina(pagina=1)
    novos = co.trazer_do_recorte([marca, lido], "doc-p0001", 0, regiao, 150, 300)
    assert novos == [lido]                                              # a marca do recorte sai
    # (0, 0, 100, 20) px a 150 dpi = (0, 0, 48, 9,6) pt; mais o canto do trecho; a 300 dpi
    assert lido.origem.caixa == (0, 83, 200, 123) and lido.origem.pagina == 0
    assert lido.origem.page_id == "doc-p0001" and lido.origem.bloco_id == "trecho-b0"
    cap = livro.capitulos[0]
    posicao = cap.blocos.index(paragrafo)
    antes = len(cap.blocos)
    troca = co.trocar_regiao(livro, 0, regiao, novos, 300)
    assert (troca.saidos, troca.entrados, troca.capitulos) == (1, 1, ["Text/cap-0001.xhtml"])
    assert cap.blocos[posicao] is lido and len(cap.blocos) == antes and paragrafo not in cap.blocos
    # um trecho sem bloco (o leitor pulou): entra depois do último bloco da página que começa acima
    ultimo = [b for b in cap.blocos if getattr(b, "origem", None) is not None and b.origem.pagina == 0
              and b.origem.caixa][-1]
    pulado = modelo.Paragrafo(trechos=[modelo.Trecho(texto="pulado")],
                              origem=modelo.Origem(page_id="doc-p0001", bloco_id="p", pagina=0,
                                                   caixa=(0, 1300, 10, 1310)))
    troca = co.trocar_regiao(livro, 0, (0, 300, 200, 320), [pulado], 300)
    assert troca.saidos == 0 and troca.entrados == 1
    assert cap.blocos.index(pulado) == cap.blocos.index(ultimo) + 1
    # a outra coluna na mesma altura: a caixa a põe no trecho, mas o texto dela não volta — fica
    vizinho = _bloco(livro, "Texto com negrlto no meio.")
    outra = modelo.Paragrafo(trechos=[modelo.Trecho(texto="Opening the position at once was best.")],
                             origem=modelo.Origem(page_id="doc-p0001", bloco_id="o", pagina=0,
                                                  caixa=(0, 90, 800, 150)))
    cap.blocos.insert(cap.blocos.index(vizinho) + 1, outra)
    corrigido = modelo.Paragrafo(trechos=[modelo.Trecho(texto="Texto com negrito no meio.")],
                                 origem=modelo.Origem(page_id="doc-p0001", bloco_id="c", pagina=0,
                                                      caixa=(0, 100, 400, 140)))
    troca = co.trocar_regiao(livro, 0, (0, 20, 200, 40), [corrigido], 300)
    assert troca.saidos == 1 and troca.ficaram == [outra] and outra in cap.blocos and vizinho not in cap.blocos
    assert co.cobertura_do_texto("Texto com negrlto no meio.", "Texto com negrito no meio.") > 0.9
    assert co.cobertura_do_texto("", "x") == 0.0


def test_bloco_no_ponto_da_pagina():
    livro = _livro()
    achado = co.bloco_no_ponto(livro, 0, 100, 30)          # dentro de (0, 24, 192, 33.6)
    assert achado is not None and modelo.texto_de(achado[1]) == "Texto com negrito no meio."
    assert co.bloco_no_ponto(livro, 0, 100, 200) is None
    diagrama = co.bloco_no_ponto(livro, 0, 5, 5)           # o diagrama (2,4..8,2 pt) é menor que o parágrafo
    assert diagrama is not None and isinstance(diagrama[1], modelo.Diagrama)


def test_vizinha_suspeita_da_a_volta():
    livro = _livro()
    lista = co.suspeitos(livro)
    assert len(lista) == 2 and all(a == "Text/cap-0002.xhtml" for a, _ in lista)
    assert co.vizinha_suspeita(livro, "Text/cap-0001.xhtml", None, 1) == lista[0]
    assert co.vizinha_suspeita(livro, lista[0][0], lista[0][1], 1) == lista[1]
    assert co.vizinha_suspeita(livro, lista[1][0], lista[1][1], 1) == lista[0]          # volta ao começo
    assert co.vizinha_suspeita(livro, lista[0][0], lista[0][1], -1) == lista[1]
    assert co.vizinha_suspeita(livro, "Text/cap-0003.xhtml", None, -1) == lista[1]


def test_trocar_pagina_poe_os_relidos_no_lugar_e_deixa_o_resto():
    livro = _livro()
    cap = livro.capitulos[0]
    meu = modelo.Paragrafo(trechos=[modelo.Trecho(texto="escrito à mão")])
    cap.blocos.insert(3, meu)
    novos = [modelo.MarcaDePagina(pagina=1),
             modelo.Paragrafo(trechos=[modelo.Trecho(texto="relido")],
                              origem=modelo.Origem(page_id="doc-p0001", bloco_id="n1", pagina=0))]
    troca = co.trocar_pagina(livro, 0, novos)
    assert troca.saidos == 4 and troca.entrados == 1 and troca.capitulos == ["Text/cap-0001.xhtml"]
    tipos = [type(b).__name__ for b in cap.blocos]
    assert tipos == ["MarcaDePagina", "Paragrafo", "Paragrafo"]
    assert [modelo.texto_de(b) for b in cap.blocos[1:]] == ["relido", "escrito à mão"]
    # a página sem blocos com origem recebe os relidos depois da marca dela
    livro.capitulos[2].blocos = [b for b in livro.capitulos[2].blocos if isinstance(b, modelo.MarcaDePagina)]
    troca = co.trocar_pagina(livro, 2, [modelo.Paragrafo(trechos=[modelo.Trecho(texto="novo")])])
    assert troca.entrados == 1 and modelo.texto_de(livro.capitulos[2].blocos[1]) == "novo"
    with pytest.raises(ValueError):
        co.trocar_pagina(livro, 40, [modelo.Paragrafo(trechos=[modelo.Trecho(texto="x")])])


# ----------------------------------------------------------------------
# Na janela
# ----------------------------------------------------------------------

def _pdf(caminho, paginas=3):
    import fitz

    doc = fitz.open()
    for n in range(1, paginas + 1):
        pagina = doc.new_page(width=300, height=420)
        pagina.insert_text((20, 40), f"Página {n}", fontsize=12)
    doc.save(str(caminho))
    doc.close()
    return str(caminho)


class _Livro:
    """A `Janela` com o documento sintético aberto como livro, e um PDF de três páginas atrás dele."""

    def __init__(self, tmp_path):
        self.tmp_path = tmp_path

    def __enter__(self):
        from editor_ambiente import Janela

        self.contexto = Janela(abrir=False)
        t = self.contexto.__enter__()
        self.t = t
        documento = documento_sintetico("sint")
        json_ = self.tmp_path / "sint.json"
        documento.save_json(json_)
        t.j.conversoes.abrir_documento_editorial(documento, str(json_), "pagina")
        t.j.projeto.livro.origem.pdf = _pdf(self.tmp_path / "sint.pdf")
        t.j._gravar_preferencia("previa_ms", 0)
        t.j.abrir_capitulo("Text/cap-0001.xhtml")
        return t

    def __exit__(self, *a):
        self.contexto.__exit__(*a)


def _cursor_no_paragrafo(t):
    bloco = t.bloco(lambda b: hasattr(b, "trechos") and modelo.texto_de(b) == "Texto com negrito no meio.")
    t.texto.ir_para(bloco.id, 2)
    t.j.original.seguir(t.j.aba_ativa())
    return bloco


def _abas_da_coluna(j):
    """Os rótulos das abas visíveis da coluna direita e o da que está à frente."""
    caderno = j.coluna_direita
    visiveis = [caderno.tab(t, "text") for t in caderno.tabs() if caderno.tab(t, "state") != "hidden"]
    return visiveis, caderno.tab(caderno.select(), "text")


def _coluna_na_tela(j):
    return str(j.coluna_direita) in j.paned.panes()


def test_f9_mostra_a_pagina_na_coluna_da_direita_e_segue_o_cursor_nos_dois_modos(tmp_path):
    with _Livro(tmp_path) as t:
        j = t.j
        assert j.menus.estado("painel_original") == "normal"
        # o livro veio de um PDF: a coluna tem as duas abas, com as Propriedades à frente
        assert _abas_da_coluna(j) == (["Página do PDF", "Propriedades"], "Propriedades")
        painel = j.executar("painel_original")
        aba = j.aba_ativa()
        assert painel is j.original.painel and str(painel.master) == str(j.quadro_pagina)
        assert _abas_da_coluna(j)[1] == "Página do PDF" and _coluna_na_tela(j)
        assert "divisao" not in aba.dados                  # o editor fica com a largura dele
        _cursor_no_paragrafo(t)
        assert painel.pagina == 0 and painel.caixa == (0, 100, 800, 140)
        assert painel.canvas.find_withtag("pagina") and painel.canvas.find_withtag("caixa")
        # um bloco sem origem (escrito à mão): a página do vizinho, sem caixa, como no código
        titulo = t.bloco(lambda b: isinstance(b, modelo.Titulo))
        titulo.origem = None
        t.texto.ir_para(titulo.id, 0)
        j.original.seguir(aba)
        assert painel.pagina == 0 and painel.caixa is None and painel.canvas.find_withtag("pagina")
        # a marca de página também mostra a página dela (no Karpov, o cursor começa nela e só se via cinza)
        marca = t.bloco(lambda b: isinstance(b, modelo.MarcaDePagina))
        t.texto.ir_para(marca.id, 0)
        j.original.seguir(aba)
        assert painel.pagina == 0 and painel.caixa is None
        # um capítulo sem nada do PDF: o aviso, à vista mesmo depois de rolar a página de antes
        painel.canvas.yview_moveto(1.0)
        painel.mostrar(None)
        assert painel.canvas.find_withtag("aviso") and painel.canvas.yview()[0] == 0.0
        assert "página" not in painel.rotulo.cget("text")
        # no código, pela tag da linha: a coluna fica (só a página; as Propriedades são do texto)
        j.executar("alternar_modo")
        assert aba.modo == "codigo" and _coluna_na_tela(j) and j.original.painel is painel
        assert str(j.coluna_direita.tab(j.direita, "state")) == "disabled"
        editor = aba.widget
        linha = int(editor.texto.search("Texto com", "1.0").split(".")[0])
        editor.ir_para(linha)
        j.original.seguir(aba)
        assert painel.pagina == 0 and painel.caixa == (0, 100, 800, 140)
        # F9 no código tira a página só da vista Código: a coluna sai da tela (ED-20), e o texto
        # continua com a página à frente (ED-29)
        j.executar("painel_original")
        assert not j.original.no_codigo and j.original.ligado and not _coluna_na_tela(j)
        assert j.layout()["pagina_no_codigo"] is False
        j.executar("alternar_modo")
        assert aba.modo == "texto" and _coluna_na_tela(j)
        assert _abas_da_coluna(j)[1] == "Página do PDF"
        j.executar("painel_original")
        assert _abas_da_coluna(j)[1] == "Propriedades"


def test_a_vista_codigo_mostra_a_pagina_sem_o_f9_e_segue_o_cursor(tmp_path):
    from ui.editor.janela import VERSAO_DO_LAYOUT

    with _Livro(tmp_path) as t:
        j = t.j
        aba = j.aba_ativa()
        assert not j.original.ligado and j.original.no_codigo      # as Propriedades à frente no texto
        j.executar("alternar_modo")
        j.update()
        # no código a página aparece sozinha, e o cursor na linha 1 (o cabeçalho) já tem página
        assert aba.modo == "codigo" and _coluna_na_tela(j) and _abas_da_coluna(j)[1] == "Página do PDF"
        painel = j.original.painel
        assert painel is not None and painel.pagina == 0 and painel.caixa is None
        # o cursor anda: a página segue pelo <<CursorMoveu>> do editor de código
        editor = aba.widget
        linha = int(editor.texto.search("Texto com", "1.0").split(".")[0])
        editor.ir_para(linha)
        j.update()
        time.sleep(co_atraso())
        j.update()
        assert painel.caixa == (0, 100, 800, 140)
        # a vista Dividido (código com a prévia) segue a escolha do texto: sem a página
        j.executar("modo_dividido")
        assert not j.original.a_vista()
        j.executar("modo_codigo")
        assert j.original.a_vista()
        # de volta ao texto, as Propriedades continuam à frente
        j.executar("alternar_modo")
        assert aba.modo == "texto" and _abas_da_coluna(j)[1] == "Propriedades"
        # quem tirou a página do código com o F9 a encontra tirada ao reabrir
        j._gravar_preferencia("layout", {"versao": VERSAO_DO_LAYOUT, "pagina_no_codigo": False})
        j._restaurar_layout()
        j.executar("alternar_modo")
        assert not j.original.a_vista() and not _coluna_na_tela(j)


def co_atraso():
    from ui.editor.original import ATRASO_MS

    return ATRASO_MS / 1000 + 0.05


def test_o_clique_na_aba_escolhe_e_a_escolha_fica_no_layout(tmp_path):
    with _Livro(tmp_path) as t:
        j = t.j
        j.coluna_direita.select(j.quadro_pagina)          # o clique na aba
        j.update()
        assert j.original.ligado and j.original.painel is not None
        assert j.layout()["pagina_do_pdf"] is True
        _cursor_no_paragrafo(t)
        assert j.original.painel.pagina == 0
        # Alt+Enter traz as Propriedades à frente
        j.executar("propriedades_do_objeto")
        assert not j.original.ligado and _abas_da_coluna(j)[1] == "Propriedades"
        assert j.layout()["pagina_do_pdf"] is False


def test_livro_sem_pdf_nao_tem_a_aba_da_pagina(tmp_path):
    with _Livro(tmp_path) as t:
        j = t.j
        j.executar("painel_original")
        j.projeto.livro.origem.pdf = ""
        j.projeto.documento_editorial.metadata.pop("source_path", None)
        j.atualizar()
        assert _abas_da_coluna(j) == (["Propriedades"], "Propriedades")
        assert j.original.ligado                          # a escolha fica para o próximo livro com PDF


def test_o_clique_na_pagina_leva_ao_bloco(tmp_path):
    with _Livro(tmp_path) as t:
        j = t.j
        painel = j.executar("painel_original")
        _cursor_no_paragrafo(t)
        assert painel.ao_clicar == j.original._clicou
        # o ponto (5 pt, 5 pt) é o diagrama
        j.original._clicou(0, 5, 5)
        assert isinstance(next(b for b in t.texto.sincronizar().blocos if b.id == t.texto.bloco_atual()),
                          modelo.Diagrama)
        j.original._clicou(0, 250, 400)
        assert "Nenhum bloco" in j.campos["aviso"].cget("text")


def test_f4_anda_pelas_suspeitas_e_mostra_o_motivo(tmp_path):
    with _Livro(tmp_path) as t:
        j = t.j
        j.executar("painel_original")
        primeiro = j.executar("proxima_suspeita")
        assert primeiro[0] == "Text/cap-0002.xhtml" and j.aba_ativa().arquivo == "Text/cap-0002.xhtml"
        assert t.texto.bloco_atual() == primeiro[1] and "Suspeita 1 de 2" in j.campos["aviso"].cget("text")
        segundo = j.executar("proxima_suspeita")
        assert segundo != primeiro and "Suspeita 2 de 2" in j.campos["aviso"].cget("text")
        assert j.executar("suspeita_anterior") == primeiro
        painel = j.original.painel
        assert painel is not None and painel.pagina == 1 and painel.rodape.cget("text").startswith("Suspeito:")


def test_zoom_da_pagina_amplia_em_volta_do_mouse_e_fica_no_layout(tmp_path):
    from types import SimpleNamespace

    from ui.editor.janela import VERSAO_DO_LAYOUT

    with _Livro(tmp_path) as t:
        j = t.j
        painel = j.executar("painel_original")
        j.update()                                  # (a janela do teste não aparece: sem <Configure>)
        _cursor_no_paragrafo(t)
        largura = painel._largura()
        assert painel.ajuste == "largura" and painel.escala == pytest.approx(largura / 300)
        assert not painel.rolagem_x.winfo_manager()           # a página cabe: sem rolagem de lado
        assert painel.percentual.cget("text").endswith("%")
        # Ctrl+roda: o ponto sob o mouse fica parado
        x, y = largura / 2, painel._altura() / 2
        antes = painel.ponto_em_pontos(painel.canvas.canvasx(x), painel.canvas.canvasy(y))
        assert painel._roda_com_control(SimpleNamespace(delta=120, x=x, y=y)) == "break"
        painel.ampliar(1.6, x, y)
        j.update()
        assert painel.ajuste == pytest.approx(2.0) and painel.escala == pytest.approx(2 * largura / 300, rel=0.01)
        depois = painel.ponto_em_pontos(painel.canvas.canvasx(x), painel.canvas.canvasy(y))
        assert depois == pytest.approx(antes, abs=2)
        assert painel.rolagem_x.winfo_manager() == "pack"     # a página passou da largura
        assert j.layout()["zoom_do_pdf"] == pytest.approx(2.0) and j.original.zoom == painel.ajuste
        # o cursor noutro bloco: a vista vai à caixa dele, que começa na margem esquerda
        painel.canvas.xview_moveto(1.0)
        _cursor_no_paragrafo(t)
        assert painel.canvas.canvasx(0) == 0 and painel.ajuste == pytest.approx(2.0)
        # "Página": a página inteira à vista, no meio, e o clique ainda acha o ponto certo
        painel.botoes["pagina"].invoke()
        j.update()
        assert painel.ajuste == "pagina" and j.layout()["zoom_do_pdf"] == "pagina"
        assert 420 * painel.escala <= painel._altura() + 1 and not painel.rolagem_x.winfo_manager()
        assert painel.ponto_em_pontos(5 * painel.escala + painel._dx, 5 * painel.escala) == pytest.approx((5, 5))
        # o "−" e a "Largura"
        painel.botoes["largura"].invoke()
        painel.botoes["menos"].invoke()
        assert painel.ajuste == pytest.approx(0.8) and painel._dx > 0
        painel.botoes["largura"].invoke()
        assert painel.ajuste == "largura" and painel._dx == 0
        # o zoom guardado volta com o layout, e o painel novo nasce com ele
        j._gravar_preferencia("layout", {"versao": VERSAO_DO_LAYOUT, "zoom_do_pdf": 3})
        j._restaurar_layout()
        assert j.original.zoom == 3.0
        j.original.descartar_painel()
        assert j.original.garantir_painel().ajuste == 3.0
        j._gravar_preferencia("layout", {"versao": VERSAO_DO_LAYOUT, "zoom_do_pdf": "xyz"})
        j._restaurar_layout()
        assert j.original.zoom == "largura"


def _evento(painel, x, y):
    """Um evento do mouse no ponto (x, y) do canvas (as coordenadas do canvas, não as da janela)."""
    from types import SimpleNamespace

    return SimpleNamespace(x=x - painel.canvas.canvasx(0), y=y - painel.canvas.canvasy(0))


def test_arrastar_na_pagina_marca_o_trecho_e_o_clique_ainda_vai_ao_bloco(tmp_path):
    with _Livro(tmp_path) as t:
        j = t.j
        painel = j.executar("painel_original")
        j.update()
        _cursor_no_paragrafo(t)
        e = painel.escala
        # o clique (sem arrasto) leva ao bloco do ponto, como antes: o diagrama em (5 pt, 5 pt)
        painel._apertou(_evento(painel, 5 * e, 5 * e))
        painel._soltou(_evento(painel, 5 * e + 2, 5 * e + 1))
        assert painel.trecho is None
        assert isinstance(next(b for b in t.texto.sincronizar().blocos if b.id == t.texto.bloco_atual()),
                          modelo.Diagrama)
        # o arrasto marca o trecho em volta do parágrafo, desenha o retângulo e mostra a faixa
        painel._apertou(_evento(painel, 200 * e, 40 * e))
        painel._arrastou(_evento(painel, 100 * e, 30 * e))
        assert painel.canvas.find_withtag("arrasto")
        painel._soltou(_evento(painel, 0, 20 * e))
        assert painel.trecho == pytest.approx((0, 20, 200, 40), abs=0.5)
        assert painel.canvas.find_withtag("trecho") and not painel.canvas.find_withtag("arrasto")
        assert painel.barra_do_trecho.winfo_manager() == "pack"
        assert "1 bloco(s) na área — «Texto com negrito no meio.»" in painel.rotulo_do_trecho.cget("text")
        # o retângulo fica onde o trecho está na página, e atravessa o zoom
        def no_canvas():
            return tuple(v * painel.escala + (painel._dx if k % 2 == 0 else 0) for k, v in enumerate(painel.trecho))

        assert tuple(painel.canvas.coords("trecho")) == pytest.approx(no_canvas(), abs=1)
        painel.ampliar(2)
        assert tuple(painel.canvas.coords("trecho")) == pytest.approx(no_canvas(), abs=1)
        # e sai com o Esc ou com a página que muda
        painel.limpar_trecho()
        assert painel.trecho is None and not painel.barra_do_trecho.winfo_manager()
        assert painel.marcar_trecho((0, 20, 200, 40)) is not None
        painel.mostrar(1)
        assert painel.trecho is None and not painel.canvas.find_withtag("trecho")
        assert painel.marcar_trecho((0, 20, 3, 40)) is None                 # estreito demais


def test_reler_o_trecho_troca_so_os_blocos_dele(tmp_path, monkeypatch):
    from core.editor import abrir_pdf as ap
    from core.editorial_model import EditorialDocument, EditorialPage
    from test_editor_importar_ir import _bloco as bloco_ir, _ref

    # a "releitura" do recorte: uma página com um parágrafo (caixa em px do recorte, a 300 dpi)
    lido = EditorialDocument("trecho", "Trecho", "pt", [EditorialPage("trecho-p0001", 0, [_ref(0)], [
        bloco_ir("trecho-p0001", 0, "paragraph", 0, "Texto com negrito no meio, relido.",
                 bbox=(0, 0, 400, 40))], [])])
    lido.validate()
    json_lido = tmp_path / "lido.json"
    lido.save_json(json_lido)
    script = tmp_path / "leitor.py"
    script.write_text(textwrap.dedent(f"""
        import json, shutil, sys
        import fitz
        argv = sys.argv
        saida = argv[argv.index("-o") + 1]
        assert argv[argv.index("--paginas") + 1] == "1", argv
        pdf = next(a for a in argv if a.endswith(".pdf"))
        with fitz.open(pdf) as recorte:                 # o leitor recebe só o recorte
            assert len(recorte) == 1 and round(recorte[0].rect.width) == 200, recorte[0].rect
        shutil.copy({str(json_lido)!r}, saida)
        print(json.dumps({{"evento": "fim", "arquivo": saida, "paginas": 1, "avisos": []}}), flush=True)
    """), encoding="utf-8")
    monkeypatch.setattr(ap, "SCRIPT", str(script))
    with _Livro(tmp_path) as t:
        j = t.j
        j.leitura_de_pdf.mostrar_progresso = False
        resultados = []
        j.leitura_de_pdf.ao_terminar = resultados.append
        # sem trecho marcado, a recusa explica como marcar
        j.executar("reler_trecho")
        assert any("arrastando o mouse" in m for m in t.caixas.entradas())
        painel = j.executar("painel_original")
        j.update()
        _cursor_no_paragrafo(t)
        painel.marcar_trecho((0, 20, 200, 40))
        j.original.reler_trecho(camada="nunca")
        fim = time.time() + 20
        while not resultados and time.time() < fim:
            j.update()
            time.sleep(0.03)
        troca = resultados[0]
        assert troca is not None and (troca.saidos, troca.entrados) == (1, 1)
        cap = j.projeto.livro.capitulos[0]
        textos = [modelo.texto_de(b) for b in cap.blocos if hasattr(b, "trechos")]
        assert "Texto com negrito no meio, relido." in textos and "Texto com negrito no meio." not in textos
        assert "Capítulo um" in textos                                     # o resto da página ficou
        assert any(isinstance(b, modelo.Diagrama) for b in cap.blocos)
        relido = next(b for b in cap.blocos
                      if hasattr(b, "trechos") and modelo.texto_de(b) == "Texto com negrito no meio, relido.")
        assert relido.origem.pagina == 0 and relido.origem.caixa == (0, 83, 400, 123)
        assert painel.trecho is None                                       # a marca sai depois da troca
        assert any(c[0] == "pergunta" and "trecho marcado na página 1" in c[1] for c in t.caixas.chamadas)


def test_sem_pdf_o_painel_explica(tmp_path):
    with _Livro(tmp_path) as t:
        t.j.projeto.livro.origem.pdf = ""
        t.j.projeto.documento_editorial.metadata.pop("source_path", None)
        t.j.executar("painel_original")
        assert any("não veio de um PDF" in m for m in t.caixas.entradas())
        t.j.projeto.livro.origem.pdf = str(tmp_path / "sumiu.pdf")
        t.j.executar("painel_original")
        assert any("não está mais lá" in m for m in t.caixas.entradas())


def test_reler_a_pagina_troca_os_blocos(tmp_path, monkeypatch):
    from core.editor import abrir_pdf as ap
    from core.editorial_model import EditorialDocument

    # a "releitura": o mesmo documento, com o parágrafo da página 1 corrigido
    relido = documento_sintetico("sint")
    for pagina in relido.pages:
        for bloco in pagina.blocks:
            if getattr(bloco, "text", None) and "negrito" in (bloco.text or ""):
                pass
    json_relido = tmp_path / "relido.json"
    relido.save_json(json_relido)
    texto = json_relido.read_text(encoding="utf-8").replace("Texto com negrito no meio.", "Texto relido pelo OCR.")
    json_relido.write_text(texto, encoding="utf-8")
    EditorialDocument.load_json(json_relido)
    script = tmp_path / "leitor.py"
    script.write_text(textwrap.dedent(f"""
        import json, shutil, sys
        saida = sys.argv[sys.argv.index("-o") + 1]
        assert sys.argv[sys.argv.index("--paginas") + 1] == "1", sys.argv
        shutil.copy({str(json_relido)!r}, saida)
        print(json.dumps({{"evento": "fim", "arquivo": saida, "paginas": 1, "avisos": []}}), flush=True)
    """), encoding="utf-8")
    monkeypatch.setattr(ap, "SCRIPT", str(script))
    with _Livro(tmp_path) as t:
        j = t.j
        j.leitura_de_pdf.mostrar_progresso = False
        resultados = []
        j.leitura_de_pdf.ao_terminar = resultados.append
        _cursor_no_paragrafo(t)
        j.original.reler(camada="nunca")
        fim = time.time() + 20
        while not resultados and time.time() < fim:
            j.update()
            time.sleep(0.03)
        troca = resultados[0]
        assert troca is not None and troca.capitulos == ["Text/cap-0001.xhtml"]
        textos = [modelo.texto_de(b) for b in j.projeto.livro.capitulos[0].blocos if hasattr(b, "trechos")]
        assert "Texto relido pelo OCR." in textos and "Texto com negrito no meio." not in textos
        assert "Texto relido pelo OCR." in [modelo.texto_de(b) for b in t.texto.sincronizar().blocos
                                             if hasattr(b, "trechos")]
        # os outros capítulos não mudaram
        assert "Suspeito por motor." in [modelo.texto_de(b) for b in j.projeto.livro.capitulos[1].blocos
                                         if hasattr(b, "trechos")]
        assert any(c[0] == "pergunta" and "página 1" in c[1] for c in t.caixas.chamadas)


def test_reler_sem_origem_recusa(tmp_path):
    with _Livro(tmp_path) as t:
        titulo = t.bloco(lambda b: isinstance(b, modelo.Titulo))
        titulo.origem = None
        t.texto.ir_para(titulo.id, 0)
        t.j.executar("reler_do_pdf")
        assert any("não veio do PDF" in m for m in t.caixas.entradas())


def test_menus_e_atalhos():
    from ui.editor import atalhos, menus

    comandos = {i.comando for i in menus.EXIBIR} | {i.comando for i in menus.FERRAMENTAS}
    assert {"painel_original", "proxima_suspeita", "suspeita_anterior", "reler_do_pdf", "reler_trecho"} <= comandos
    teclas = {a.atalho: a.comando for a in atalhos.TABELA}
    assert teclas["F9"] == "painel_original" and teclas["F4"] == "proxima_suspeita"
    assert teclas["Shift+F4"] == "suspeita_anterior"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider", "-o", "addopts="]))
