"""
O editor recebe a estrutura do motor (ME-08a do motor de estrutura: M-40, M-64, M-67).

M-40: o livro aberto do documento editorial dá a cada parágrafo marcado o estilo da função (a notação
vira notação sem "Marcar lances"), ignora a marca de outra versão das regras, põe a prosa sem partida
no corpo e preenche a `Origem.leitura`; a classe vai e volta no EPUB. M-64: o "Abrir PDF" passa o modo
do motor, lido do disco na hora do pedido, e o "Reler o trecho" passa sempre `desligado`. M-67: o
livro inteiro sai da thread do Tk, e a volta se descarta se o projeto mudou.
"""

from __future__ import annotations

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.editor import abrir_pdf as ap  # noqa: E402
from core.editor import epub, importar_ir, modelo as m, xadrez  # noqa: E402
from core.editorial_model import EditorialDocument, EditorialPage  # noqa: E402
from core.estrutura.modelo import VERSAO_DA_ESTRUTURA  # noqa: E402
from test_editor_importar_ir import _bloco, _ref  # noqa: E402


def _marca(funcao, partida="", versao=VERSAO_DA_ESTRUTURA):
    return {"estrutura": {"versao": versao, "funcao": funcao, "profundidade": 0, "partida": partida,
                          "sinal": "arvore", "confianca": 1.0}}


def _documento(paragrafos, leitura="camada"):
    """Uma página com os parágrafos `(texto, marca)` em ordem; a página diz como foi lida."""
    blocos = [_bloco("doc-p0001", 0, "paragraph", k, texto, meta=marca) for k, (texto, marca) in enumerate(paragrafos)]
    pagina = EditorialPage("doc-p0001", 0, [_ref(0)], blocos, [],
                           observations={"legacy_page": {"leitura": leitura}})
    doc = EditorialDocument("doc", "Livro", "en", [pagina])
    doc.validate()
    return doc


def _paragrafos(livro):
    return [b for c in livro.capitulos for b in c.blocos if isinstance(b, m.Paragrafo)]


PARTIDA = [("Kasparov – Karpov", _marca("cabecalho_partida", "p1")),
           ("1.e4 e5 2.Nf3 Nc6 3.Bb6 a6", _marca("principal", "p1")),
           ("White is better after this.", _marca("comentario", "p1")),
           ("This book is about endgames.", _marca("comentario")),
           ("The rule: the king goes in front.", _marca("regra"))]


def test_tabela_funcao_para_estilo():
    """A tabela da M-40, só com estilos que já existem: a notação vira `notacao`, a solução `notacao`
    com classe `solucao`, o enunciado e a regra `corpo` com classe, o cabeçalho `cabecalho-diagrama`,
    o comentário de partida `comentario`; o título reconhecido num parágrafo vira `Titulo` sem dividir
    o capítulo."""
    casos = [("principal", "", ("notacao", "")), ("variante", "", ("notacao", "")), ("misto", "", ("notacao", "")),
             ("solucao", "", ("notacao", "solucao")), ("enunciado", "", ("corpo", "enunciado")),
             ("regra", "", ("corpo", "regra")), ("cabecalho_partida", "p", ("cabecalho-diagrama", "")),
             ("comentario", "p", ("comentario", "")), ("comentario", "", ("corpo", "")), ("", "", ("corpo", ""))]
    doc = _documento([(f"texto {k}", _marca(funcao, partida)) for k, (funcao, partida, _e) in enumerate(casos)]
                     + [("Um título no meio", _marca("titulo"))])
    livro, _rel = importar_ir.de_documento(doc)
    paragrafos = _paragrafos(livro)
    assert [(p.estilo, p.classe) for p in paragrafos[:-1]] == [e for *_x, e in casos]
    assert isinstance(paragrafos[-1], m.Titulo) and len(livro.capitulos) == 1
    assert all(p.estilo in m.ESTILOS_DE_PARAGRAFO for p in paragrafos[:-1])


def test_versao_diferente_ignorada():
    """A marca de outra versão das regras não vale: o parágrafo fica no estilo do tipo dele."""
    doc = _documento([("1.e4 e5 2.Nf3", _marca("principal", "p", versao=VERSAO_DA_ESTRUTURA + 1)),
                      ("1.d4 d5 2.c4", {})])
    livro, _rel = importar_ir.de_documento(doc)
    assert [p.estilo for p in _paragrafos(livro)] == ["corpo", "corpo"]


def test_pdf_ao_editor_sem_marcar_lances():
    """O livro recém-importado tem a árvore do editor sem "Marcar lances": o "Validar" acha o lance
    ilegal da partida; a `Origem` diz que a página foi lida pela camada, e o nome do cabeçalho vai às
    tags do PGN; lido pelo OCR, vai a comentário."""
    from core.editor import pgn_io

    livro, _rel = importar_ir.de_documento(_documento(PARTIDA))
    blocos = livro.capitulos[0].blocos
    assert [p.mensagem for p in xadrez.validar(blocos)] == ["Bb6 não é legal aqui; talvez Bb5"]
    assert {p.origem.leitura for p in _paragrafos(livro)} == {"camada"}
    assert '[White "Kasparov"]' in pgn_io.texto_do_livro(livro)
    ocr, _rel = importar_ir.de_documento(_documento(PARTIDA, leitura="imagem"))
    assert {p.origem.leitura for p in _paragrafos(ocr)} == {"ocr"}
    texto = pgn_io.texto_do_livro(ocr)
    assert '[White "?"]' in texto and "White: Kasparov" in texto


def test_prosa_sem_partida_e_corpo():
    """A introdução e o índice (prosa sem partida) ficam no corpo: zero problemas no "Validar" e zero
    partidas no PGN, mesmo com nomes e casas na prosa."""
    from core.editor import pgn_io

    doc = _documento([("Introduction", _marca("comentario")),
                      ("Kasparov played 23.Rxe5 in the famous game; the knight on f3 is a theme.",
                       _marca("comentario")),
                      ("Index of Players: Kasparov 12, 45; Karpov 13.", _marca("comentario"))])
    livro, _rel = importar_ir.de_documento(doc)
    assert {p.estilo for p in _paragrafos(livro)} == {"corpo"}
    assert xadrez.validar(livro.capitulos[0].blocos) == []
    relatorio = pgn_io.RelatorioDeConversao(formato="pgn")
    pgn_io.texto_do_capitulo(livro.capitulos[0], livro, relatorio)
    assert relatorio.metadados["partidas"] == 0


def test_classe_ida_e_volta(tmp_path):
    """A classe da função (`solucao`, `enunciado`, `regra`) e a leitura da `Origem` vão e voltam no
    EPUB do editor; o DOCX guarda o estilo e não tem onde guardar a classe livre (SPEC_EDITOR §10.7)."""
    from core.editor import docx_io

    doc = _documento([("1.Ra8#", _marca("solucao")), ("White to play and win.", _marca("enunciado")),
                      ("The king goes in front.", _marca("regra")), ("1.e4 e5", _marca("principal", "p"))])
    livro, _rel = importar_ir.de_documento(doc)
    caminho = str(tmp_path / "livro.epub")
    epub.escrever(livro, caminho)
    relido, _r = epub.ler(caminho)
    assert [(p.estilo, p.classe) for p in _paragrafos(relido)] == \
        [("notacao", "solucao"), ("corpo", "enunciado"), ("corpo", "regra"), ("notacao", "")]
    assert {p.origem.leitura for p in _paragrafos(relido)} == {"camada"}
    pytest.importorskip("docx")
    docx = str(tmp_path / "livro.docx")
    docx_io.escrever(livro, docx)
    do_word, _r = docx_io.ler(docx)
    assert [p.estilo for p in _paragrafos(do_word) if not isinstance(p, m.Titulo)][:4] == \
        ["notacao", "corpo", "corpo", "notacao"]


def test_abrir_pdf_passa_o_modo(tmp_path):
    """O `Pedido` leva o modo do motor e o `comando` o passa ao `pdf_para_editor`, que o aceita."""
    from scripts import pdf_para_editor

    pdf = str(tmp_path / "livro.pdf")
    pedido = ap.Pedido(pdf=pdf, paginas=[1, 2], motor_de_estrutura="marcar")
    argv = ap.comando(pedido, python="python")
    assert argv[argv.index("--motor-de-estrutura") + 1] == "marcar"
    assert "--motor-de-estrutura" not in ap.comando(ap.Pedido(pdf=pdf, paginas=[1]), python="python")
    args = pdf_para_editor.construir_parser().parse_args(argv[2:])
    assert args.motor_de_estrutura == "marcar"


def test_modo_lido_do_disco_na_hora(tmp_path, monkeypatch):
    """O "Abrir PDF" lê o modo das preferências no disco na hora do pedido, e não do `Settings` que a
    janela leu quando abriu (a janela principal pode tê-lo mudado depois)."""
    from config.settings import CHAVE_DO_MOTOR, Settings
    from ui.editor.pdf import LeituraDePdf

    caminho = tmp_path / "settings.json"
    caminho.write_text(json.dumps({CHAVE_DO_MOTOR: "desligado"}), encoding="utf-8")

    class Janela:
        settings = Settings(str(caminho))

    leitura = LeituraDePdf.__new__(LeituraDePdf)
    leitura.j = Janela()
    assert leitura._modo_do_motor() == "desligado"
    caminho.write_text(json.dumps({CHAVE_DO_MOTOR: "marcar"}), encoding="utf-8")   # a janela principal mudou
    assert Janela.settings.get(CHAVE_DO_MOTOR) == "desligado"                       # a cópia do editor é velha
    assert leitura._modo_do_motor() == "marcar"


def test_reler_trecho_desligado_e_recalcula(tmp_path, monkeypatch):
    """O "Reler o trecho" e o "Reler a página" pedem a leitura com o motor desligado (veriam um
    fragmento); o editor recalcula a árvore sobre o livro dele, porque a memória é do texto."""
    import ui.editor.original as original

    pedidos = []

    class Leitura:
        def iniciar(self, pedido, ao_fim=None):
            pedidos.append(pedido)

    class Painel:
        trecho, pagina = (0, 0, 10, 10), 0

        def dpi(self, _pagina):
            return 300

    controlador = original.Original.__new__(original.Original)
    controlador.painel = Painel()
    controlador.j = type("J", (), {"leitura_de_pdf": Leitura(), "_preferencia": lambda *_a: {},
                                   "caixas": None})()
    monkeypatch.setattr(controlador, "a_vista", lambda: True, raising=False)
    monkeypatch.setattr(controlador, "_pdf", lambda: str(tmp_path / "livro.pdf"), raising=False)
    monkeypatch.setattr(controlador, "_page_id", lambda _p: "doc-p0001", raising=False)
    monkeypatch.setattr(original.co, "recortar_pagina", lambda *a: (0, 0, 10, 10))
    controlador.reler_trecho(camada="auto", confirmar=False)
    assert [p.motor_de_estrutura for p in pedidos] == ["desligado"]
    assert "--motor-de-estrutura" not in ap.comando(pedidos[0], python="python")
    # O recálculo: a árvore do editor é a do texto de agora (a memória se chaveia pelo texto).
    blocos = [m.Paragrafo(trechos=[m.Trecho(texto="1.e4 e5 2.Nf3 Nc6 3.Bb6")], estilo="notacao")]
    assert len(xadrez.validar(blocos)) == 1
    blocos[0].trechos[0].texto = "1.e4 e5 2.Nf3 Nc6 3.Bb5"
    assert xadrez.validar(blocos) == []


def _janela_com_livro():
    from editor_ambiente import Janela

    return Janela()


def test_livro_inteiro_fora_da_thread():
    """"Validar notação do livro" não valida na thread do Tk: passa ao `j.task` uma função pura
    (`problemas_do_livro`) sobre a foto dos blocos; a volta mostra os Resultados. Com outra tarefa em
    curso, a ação diz "Aguarde"."""
    with _janela_com_livro() as t:
        j = t.j
        chamadas = []

        class Espiao:
            def start(self, fn, on_done=None, on_error=None, on_cancel=None, **_kw):
                chamadas.append(fn)
                on_done(fn(None))
                return True

            def is_running(self):
                return False

            def shutdown(self):
                return None

        class Ocupada(Espiao):
            def start(self, *a, **k):
                return False

        original = j.task
        try:
            j.task = Espiao()
            assert j.executar("validar_notacao_livro") is None and len(chamadas) == 1
            assert j.campos["aviso"].cget("text").startswith("Validação da notação no livro")
            j.task = Ocupada()
            j.executar("validar_notacao_livro")
            assert "Aguarde" in j.campos["aviso"].cget("text")
        finally:
            j.task = original


def test_volta_descartada_se_o_projeto_mudou():
    """A volta da tarefa confere a geração do projeto: se outro livro foi aberto (ou o projeto
    fechou) enquanto ela corria, o resultado não aparece."""
    with _janela_com_livro() as t:
        j = t.j
        guardadas = []

        class Adiada:
            def start(self, fn, on_done=None, **_kw):
                guardadas.append((fn, on_done))
                return True

            def is_running(self):
                return False

            def shutdown(self):
                return None

        original = j.task
        try:
            j.task = Adiada()
            j.executar("validar_notacao_livro")
            j.resultados.definir([], "antes")
            j.geracao_do_projeto += 1                      # outro projeto entrou no meio
            fn, on_done = guardadas[0]
            on_done([("Text/x.xhtml", xadrez.Problema(0, "b", 0, 1, "x", "", "um problema"))])
            assert j.resultados.itens == [] and j.xadrez_controlador.ultimo_do_livro == []
        finally:
            j.task = original


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider", "-o", "addopts="]))
