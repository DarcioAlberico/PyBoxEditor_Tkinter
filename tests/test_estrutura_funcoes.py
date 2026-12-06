"""
A função da linha na árvore: principal, variante e comentário (ME-04a do motor de estrutura, M-13).

Os parênteses e o número que retrocede decidem o que é variante; o `(D)` é o diagrama, e não uma
variante vazia; o rótulo de ramo (`a)`, `A1)`, `W3a)`) abre irmãos no número que vem a seguir, e não
fecha nada; o `n)` cujo lance não tem onde jogar é número de exercício; o `)` sozinho no começo do
parágrafo é o fecho que caiu na linha seguinte; e, no bloco `a) / b)`, o parágrafo sem rótulo que
volta ao ponto do ramo é a principal (retomada).
"""

from __future__ import annotations

import json
from pathlib import Path

from core.estrutura import arvore
from core.estrutura.itens import ItemDeDiagrama, ItemDeTexto, ItemDeTitulo, Sinais

FORMAS = json.loads((Path(__file__).parent / "dados" / "estrutura" / "formas.json").read_text(encoding="utf-8"))
_SINAIS = Sinais(None, None, None, None, "", "editor", "notacao")


def _arvore(*partes):
    itens = []
    for k, p in enumerate(partes):
        if p.startswith("t:"):
            itens.append(ItemDeTitulo(p[2:], 1, None))
        elif p.startswith("d:"):
            itens.append(ItemDeDiagrama(p[2:], None, "", "", "", "", (), None))
        else:
            itens.append(ItemDeTexto(p, (0, k), _SINAIS))
    return arvore.arvore_do_livro(itens)


def _linha(variante):
    return [lance.san for lance in variante.lances]


def _ramos(variante):
    return {lance.san: [(_linha(v), v.rotulo, v.coordenada) for v in filhas]
            for lance, filhas in zip(variante.lances, variante.filhas) if filhas}


def test_formas():
    """Os rótulos das formas reais da Nunn (`W2)`, `W3)`, `W3a)`) são rótulos de ramo, e nenhuma
    linha das duas páginas derruba a árvore."""
    rotulos = [arvore.rotulo_de_ramo(texto) for texto in FORMAS["nunn_p237"]]
    assert {"W2", "W3", "W3a"} <= set(rotulos)
    assert arvore.rotulo_de_ramo("e4) 2.Nf3") == ""
    for livro in ("nunn_p237", "aagaard_p30"):
        arvore.arvore_do_livro([ItemDeTexto(t, (0, k), _SINAIS) for k, t in enumerate(FORMAS[livro])])


def test_D_e_diagrama():
    """O `(D)` não é variante vazia: a linha segue."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 (D) 2...Nc6 3.Bb5").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5"]
    assert _ramos(partida.principal) == {}


def test_rotulo_de_ramo():
    """`a)` e `b)` abrem irmãos no ponto do número, e o `)` do rótulo não fecha nada; sem retomada,
    os ramos rotulados são coordenados (§4.6c (d))."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb5", "a) 3...a6 4.Ba4 Nf6", "b) 3...Nf6 4.O-O").partidas
    assert _linha(partida.principal)[:5] == ["e4", "e5", "Nf3", "Nc6", "Bb5"]
    linha_a = _linha(partida.principal)[5:]
    assert linha_a == ["a6", "Ba4", "Nf6"]
    (ramo_b,) = _ramos(partida.principal)["a6"]
    assert ramo_b[0] == ["Nf6", "O-O"] and ramo_b[1] == "b"


def test_numero_de_exercicio_nao_e_ramo():
    """`2)` cujo lance não tem candidata na partida corrente é número de exercício: abre a partida
    do exercício, e não um ramo da anterior."""
    saida = _arvore("t:Soluções", "1) 1.e4 e5 2.Nf3 Nc6", "d:8/8/8/4k3/8/8/4K3/8 w - - 0 1",
                    "2) 41.Kd3 Kd5 42.Ke3")
    assert [_linha(p.principal) for p in saida.partidas] == [["e4", "e5", "Nf3", "Nc6"],
                                                             ["Kd3", "Kd5", "Ke3"]]
    assert not [s for s in saida.suspeitas if s.codigo in ("lance_ilegal", "numero_fora_de_ordem")]


def test_fecha_na_linha_seguinte():
    """O `)` sozinho no começo do parágrafo é o fecho de uma variante que caiu na linha seguinte."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 (2.Bc4 Nf6 3.d3", ") 2...Nc6 3.Bb5").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5"]
    assert _ramos(partida.principal)["Nf3"][0][0] == ["Bc4", "Nf6", "d3"]


def test_continuacao_sem_rotulo():
    """O parágrafo sem rótulo cujo número continua o ramo aberto o continua; o que volta ao ponto
    do ramo é a principal (retomada), e os ramos rotulados ficam como irmãos dela."""
    partida, = _arvore("t:P", "1.e4 e5 2.Nf3 Nc6 3.Bb5", "a) 3...a6 4.Ba4", "4...Nf6 5.O-O",
                       "b) 3...d6 4.d4", "3...Nf6 4.O-O Nxe4").partidas
    assert _linha(partida.principal) == ["e4", "e5", "Nf3", "Nc6", "Bb5", "Nf6", "O-O", "Nxe4"]
    ramos = _ramos(partida.principal)["Nf6"]
    assert (["a6", "Ba4", "Nf6", "O-O"], "a", False) in ramos
    assert (["d6", "d4"], "b", False) in ramos


# ----------------------------------------------------------------------
# ME-06, M-14: a tipografia da camada no `Paragrafo` e no IR
# ----------------------------------------------------------------------

def test_paragrafo_montado_a_mao():
    """Os campos novos (corpo, recuo, fonte) vêm por último e com padrão: o parágrafo montado à mão,
    por posição ou por palavra-chave, e a subclasse com campos próprios (o `ParagrafoExportado` do
    AbbyChessCraft) continuam montando, sem tipografia."""
    from dataclasses import dataclass, field, fields

    from core.pagina import Paragrafo

    simples = Paragrafo("texto", False, 2)
    assert (simples.corpo, simples.recuo, simples.fonte) == (None, None, "")
    assert [f.name for f in fields(Paragrafo)][-3:] == ["corpo", "recuo", "fonte"]

    @dataclass
    class Exportado(Paragrafo):
        duvidosos: list = field(default_factory=list)

    exportado = Exportado(texto="x", negrito=[(0, 1)], duvidosos=[(0, 1)], corpo=9.5)
    assert (exportado.corpo, exportado.recuo, exportado.fonte, exportado.duvidosos) == (9.5, None, "", [(0, 1)])


def _linha_impressa(texto, x0, y0, corpo=10.0, fonte="ABCDEF+Minion-Regular"):
    from core import pdf_nativo

    glifos = [pdf_nativo._Glifo(c, x0 + 5.0 * k, y0, x0 + 5.0 * (k + 1), y0 + corpo, y0 + 0.8 * corpo, corpo,
                                fonte, False, (0, 0)) for k, c in enumerate(texto)]
    return pdf_nativo._Linha(glifos, texto, [False] * len(texto), 0, x0, y0, x0 + 5.0 * len(texto), y0 + corpo,
                             y0 + 0.8 * corpo, corpo, [False] * len(texto))


def _pagina_de_linhas(margem):
    """Uma coluna com a margem em `margem`: um parágrafo recuado de 10,9 pt, outro na margem."""
    from core import pdf_nativo

    recuo = 10.9
    textos = [(recuo, "Recuada abre o primeiro paragrafo da coluna"), (0, "e segue na margem da coluna toda"),
              (0, "e acaba aqui."), (recuo, "Outra recuada abre o segundo paragrafo daqui"),
              (0, "com mais uma linha na margem."), (0, "e a ultima.")]
    linhas = [_linha_impressa(t, margem + dx, 100.0 + 12.0 * k) for k, (dx, t) in enumerate(textos)]
    return pdf_nativo._paragrafos(linhas, pdf_nativo._metricas(linhas), 1.0, None)


def test_recuo_relativo_a_margem():
    """O recuo vai em corpos a partir da margem da coluna: a página par e a ímpar, com margens
    diferentes, dão o mesmo recuo; o corpo vai em pontos, e a fonte sem o prefixo de subconjunto."""
    par, impar = _pagina_de_linhas(50.0), _pagina_de_linhas(72.0)
    assert [p.recuo for p in par] == [p.recuo for p in impar] == [1.09, 1.09]
    assert {p.corpo for p in par + impar} == {10.0}
    assert {p.fonte for p in par + impar} == {"Minion-Regular"}


def test_tipografia_ida_e_volta_no_ir():
    """O IR leva `style["typography"]` só quando a camada leu a tipografia, e a volta a repõe (senão
    o documento reaberto perde o sinal da M-15); a junção conserva a primeira linha de antes."""
    from core import pdf_nativo
    from core.editorial_adapters import blocos_de_volta, pagina_extraida_para_pagina
    from core.pagina import PaginaExtraida, Paragrafo

    antes = Paragrafo("the game went 12.Qc3 Re6+", corpo=9.5, recuo=1.09, fonte="Minion-Regular")
    depois = Paragrafo("and then 13.Kf7 won.", corpo=9.0, recuo=0.0, fonte="Minion-Italic")
    paginas = [PaginaExtraida(numero=10, blocos=[Paragrafo("Title.", titulo=True), antes]),
               PaginaExtraida(numero=11, blocos=[depois, Paragrafo("Next.")])]
    assert pdf_nativo.juntar_entre_paginas(paginas) == 1
    assert (antes.corpo, antes.recuo, antes.fonte) == (9.5, 1.09, "Minion-Regular")
    ir = pagina_extraida_para_pagina(paginas[0])
    assert [b.style.get("typography") for b in ir.blocks] == [
        None, {"size": 9.5, "indent": 1.09, "font": "Minion-Regular"}]
    _bloco, volta = blocos_de_volta(ir)[1]
    assert (volta.corpo, volta.recuo, volta.fonte) == (9.5, 1.09, "Minion-Regular")
    _bloco, titulo = blocos_de_volta(ir)[0]
    assert (titulo.corpo, titulo.recuo, titulo.fonte) == (None, None, "")


def test_papel_tem_precedencia():
    """M-45: o parágrafo com `papel` do IR (cabeçalho, rodapé, legenda) não entra no motor nem recebe
    função; o mesmo texto sem `papel` recebe a dele."""
    from core.estrutura import da_pagina
    from core.estrutura.motor import estruturar
    from core.pagina import PaginaExtraida, Paragrafo

    def marcas(papel):
        pagina = PaginaExtraida(numero=3, blocos=[Paragrafo("Game 1", titulo=True),
                                                  Paragrafo("1.e4 e5 2.Nf3 Nc6", papel=papel),
                                                  Paragrafo("3.Bb5 a6")])
        itens, chaves = da_pagina.itens_e_chaves([pagina])
        estrutura = estruturar(itens, idioma="en", modo="marcar")
        return {chaves[k]: m.funcao for k, m in estrutura.marcas.items()}

    assert (3, 1) not in marcas("caption")
    assert marcas("caption")[(3, 2)] == "comentario"
    assert marcas("")[(3, 1)] == "principal"


# ----------------------------------------------------------------------
# ME-06, M-15 e M-16: a função pela tipografia da camada, o cabeçalho e a legenda
# ----------------------------------------------------------------------

def _marcas(*itens):
    from core.estrutura.motor import estruturar

    estrutura = estruturar(list(itens), idioma="en", modo="marcar")
    return {k: m.funcao for k, m in estrutura.marcas.items()}, estrutura


def test_ocr_ignora_tipografia():
    """M-15: o negrito e o recuo só são sinal de função na camada. O mesmo "K.Behting 1906", aberto em
    negrito e recuado como linha centrada, é `cabecalho_partida` na camada e não é no OCR nem no
    editor; o recuo sozinho, abaixo do limiar calibrado, não decide nada."""
    from core.estrutura.itens import Sinais

    def item(leitura, negrito, recuo):
        return ItemDeTexto("K.Behting 1906", (0, 0), Sinais(negrito, None, 14.56, recuo, "Times-Bold", leitura, ""))

    assert _marcas(item("camada", True, 0.76))[0] == {0: "cabecalho_partida"}
    assert _marcas(item("camada", False, 4.9))[0] == {0: "cabecalho_partida"}
    assert _marcas(item("camada", False, 0.76))[0] == {0: "comentario"}
    for leitura in ("imagem", "editor"):
        assert _marcas(item(leitura, True, 4.9))[0] == {0: "comentario"}, leitura


def test_limiares_da_m15_congelados():
    """Os limiares da M-15 no código são os do arquivo congelado antes de abrir os trancados."""
    from core.estrutura import funcoes

    congelados = json.loads((Path(__file__).parents[1] / "benchmarks" / "estrutura" / "limiares_m15.json")
                            .read_text(encoding="utf-8"))
    assert funcoes.RECUO_DE_DESTAQUE == congelados["recuo_de_destaque"]
    assert funcoes.CORPO_DE_DESTAQUE == congelados["corpo_de_destaque"]


def test_legenda_e_cabecalho_vencem_a_arvore():
    """A marca da legenda ("16-46 W?") não é texto do parágrafo e não tem função (§4.6c (f)); o título
    de estudo ("Grigoriev 1937") e o cabeçalho com os dois jogadores são `cabecalho_partida`, nunca
    `titulo`, e dão os campos, com a âncora, à partida que começa logo depois (invariante 23)."""
    marcas, estrutura = _marcas(
        ItemDeTitulo("Grigoriev 1937", 2, None), ItemDeDiagrama("8/8/8/8/8/k7/8/K7 w - - 0 1", None, "", "", "", "", (),
                                                                None),
        ItemDeTexto("16-46 W?", (0, 2), _SINAIS), ItemDeTexto("1.Kb1 Kb3 2.Kc1", (0, 3), _SINAIS),
        ItemDeTitulo("Chapter 2", 1, None), ItemDeTexto("Kasparov – Karpov, Moscow 1985", (0, 5), _SINAIS),
        ItemDeTexto("1.e4 c5 2.Nf3", (0, 6), _SINAIS))
    assert marcas[0] == "cabecalho_partida" and 2 not in marcas and marcas[4] == "titulo"
    assert marcas[5] == "cabecalho_partida"
    com_cabecalho = [p for p in estrutura.partidas if p.cabecalho]
    assert len(com_cabecalho) == 2
    kasparov = next(p for p in com_cabecalho if "brancas" in p.cabecalho)
    texto = "Kasparov – Karpov, Moscow 1985"
    for campo in kasparov.cabecalho.values():
        assert texto[campo.ancora.inicio:campo.ancora.fim] == campo.valor and not campo.confirmado
    assert {k: c.valor for k, c in kasparov.cabecalho.items()} == {
        "brancas": "Kasparov", "pretas": "Karpov", "lugar": "Moscow", "ano": "1985"}
    assert estrutura.marcas[5].partida == kasparov.id
