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



# ----------------------------------------------------------------------
# ME-08b, M-42 e M-71: as suspeitas do motor na fila
# ----------------------------------------------------------------------

COM_ILEGAL = [("Kasparov – Karpov", {}), ("1.e4 e5 2.Nf3 Nc6 3.Bb6 a6 4.Ba4", {}),
              ("White is better.", {})]

#: A D-4 do usuário (2026-12-07): o que vai à fila em `propor`, guardado antes do fixture.
from core.editorial_review import CODIGOS_NA_FILA as _D4  # noqa: E402


@pytest.fixture(autouse=True)
def _todos_os_codigos(monkeypatch):
    """O mecanismo da fila se testa com todos os códigos ligados nos dois caminhos; a D-4, que liga só o
    `lado_sugerido` pelo OCR, tem o teste dela (`test_d4_so_o_lado_sugerido_pelo_ocr`)."""
    from core import editorial_review
    from core.estrutura.modelo import CODIGOS

    todos = frozenset(CODIGOS)
    monkeypatch.setattr(editorial_review, "CODIGOS_NA_FILA", {"ocr": todos, "camada": todos})


def test_d4_so_o_lado_sugerido_pelo_ocr(monkeypatch):
    """A D-4 (o usuário, 2026-12-07): em `propor`, a fila recebe só o `lado_sugerido` das páginas lidas
    pelo OCR; o `lance_ilegal` não vai à fila em caminho nenhum, e na camada nada vai. A janela sai em
    `propor` quando as preferências não dizem."""
    from config.settings import PADRAO_DO_MOTOR, modo_do_motor
    from core import editorial_review
    from core.editorial_review import build_review_queue, vai_a_fila

    monkeypatch.setattr(editorial_review, "CODIGOS_NA_FILA", _D4)
    assert vai_a_fila("lado_sugerido", "imagem") and not vai_a_fila("lado_sugerido", "camada")
    assert not vai_a_fila("lance_ilegal", "imagem") and not vai_a_fila("lance_ilegal", "camada")
    for leitura in ("camada", "imagem"):
        assert not _do_motor(build_review_queue(_em_propor(COM_ILEGAL, leitura=leitura)))
    assert PADRAO_DO_MOTOR == "propor" and modo_do_motor({}) == "propor"


def _em_propor(paragrafos, **kw):
    doc = _documento(paragrafos, **kw)
    doc.metadata["motor_de_estrutura"] = "propor"
    return doc


def _do_motor(fila):
    return [item for item in fila.items if item.suspeita_do_motor is not None]


def test_fila_com_codigos():
    """Em `propor`, a suspeita do motor entra na fila com o código dela, a frase do código, o peso
    pré-registrado e a evidência de xadrez (a posição antes do lance, o lado, o número, o lido, as
    alternativas, o caminho e onde ele está na árvore); em `marcar`, não entra."""
    from core.editorial_review import build_review_queue

    item, = _do_motor(build_review_queue(_em_propor(COM_ILEGAL)))
    suspeita = item.suspeita_do_motor
    assert item.reason_codes == ("lance_ilegal",) and suspeita["trecho"] == "Bb6"
    assert item.motivos == ("o lance não joga na posição a que o texto chegou: Bb6 não é legal aqui",)
    evidencia = suspeita["evidencia"]
    assert evidencia["fen_antes"].startswith("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/") and evidencia["lado"] == "w"
    assert (evidencia["numero"], evidencia["lido"], evidencia["alternativas"]) == (3, "Bb6", ["Bb5"])
    assert evidencia["caminho"] == ["e4", "e5", "Nf3", "Nc6"] and evidencia["onde"] == "linha principal"
    assert not _do_motor(build_review_queue(_documento(COM_ILEGAL)))


def test_item_proprio_por_suspeita():
    """Duas suspeitas no mesmo parágrafo são dois itens, cada um com o id dele, no mesmo bloco."""
    from core.editorial_review import build_review_queue

    doc = _em_propor([("1.e4 e5 2.Nf3 Nc6 3.Bb6 a6", {}), ("Then 1.e4 e5 2.Qh5 Nc6 3.Qxf8 Nf6", {})])
    itens = _do_motor(build_review_queue(doc))
    assert len(itens) == 2 and len({i.suspeita_do_motor["id"] for i in itens}) == 2


def test_dispensar_mantem_o_status():
    """Dispensar tira a suspeita da fila e não muda o bloco: nem valor, nem status, nem motivos."""
    from core.editorial_review import ReviewJournal, ReviewSession

    sessao = ReviewSession(_em_propor(COM_ILEGAL), journal=ReviewJournal())
    item, = _do_motor(sessao.queue)
    _, antes = sessao._block(item.target_id)
    status, motivos, valor = antes.decision.status, tuple(antes.decision.reason_codes), antes.decision.value
    sessao.dispensar(item.target_id, item.suspeita_do_motor["id"])
    _, depois = sessao._block(item.target_id)
    assert (depois.decision.status, tuple(depois.decision.reason_codes), depois.decision.value) == \
        (status, motivos, valor)
    assert not _do_motor(sessao.queue)


def test_dispensada_nao_volta_ao_recalcular(tmp_path):
    """A dispensa vai ao diário: a sessão reaberta do diário, com o motor recalculado do texto, não mostra
    a suspeita de novo (o id é estável)."""
    from core.editorial_adapters import _MEMORIA_DA_ESTRUTURA
    from core.editorial_review import ReviewJournal, ReviewSession

    diario = tmp_path / "doc.review.jsonl"
    sessao = ReviewSession(_em_propor(COM_ILEGAL), journal=ReviewJournal(diario))
    item, = _do_motor(sessao.queue)
    sessao.dispensar(item.target_id, item.suspeita_do_motor["id"])
    _MEMORIA_DA_ESTRUTURA.clear()
    reaberta = ReviewSession.from_journal(_em_propor(COM_ILEGAL), ReviewJournal(diario))
    assert not _do_motor(reaberta.queue)


def test_nunca_rejected():
    """Dispensar nunca é rejeitar: o bloco não sai do livro, e o evento leva o status de antes."""
    from core.editorial_review import ReviewJournal, ReviewSession

    diario = ReviewJournal()
    sessao = ReviewSession(_em_propor(COM_ILEGAL), journal=diario)
    item, = _do_motor(sessao.queue)
    sessao.dispensar(item.target_id, item.suspeita_do_motor["id"])
    evento, = diario.read()
    assert evento.status != "rejected" and evento.status == evento.before_status


def test_duas_dispensas_no_mesmo_bloco():
    """Duas suspeitas dispensadas no mesmo bloco ficam as duas fora da fila (a união dos ids)."""
    from core.editorial_review import CHAVE_DAS_DISPENSADAS, ReviewJournal, ReviewSession

    doc = _em_propor([("1.e4 e5 2.Nf3 Nc6 3.Bb6 a6 (3.Qh7 Nf6) 4.Ba4", {})])
    sessao = ReviewSession(doc, journal=ReviewJournal())
    itens = _do_motor(sessao.queue)
    assert len(itens) == 2 and itens[0].target_id == itens[1].target_id
    for item in itens:
        sessao.dispensar(item.target_id, item.suspeita_do_motor["id"])
    assert not _do_motor(sessao.queue)
    _, bloco = sessao._block(itens[0].target_id)
    assert sorted(bloco.metadata[CHAVE_DAS_DISPENSADAS]) == sorted(i.suspeita_do_motor["id"] for i in itens)


def test_lote_exclui_o_motor():
    """"Aceitar semelhantes" não leva a suspeita do motor, e a suspeita não tem semelhantes."""
    from core.editorial_review import ReviewJournal, ReviewSession

    sessao = ReviewSession(_em_propor(COM_ILEGAL), journal=ReviewJournal())
    item, = _do_motor(sessao.queue)
    assert sessao.semelhantes(item.target_id) == [] or all(
        i.suspeita_do_motor is None for i in sessao.queue.items if i.target_id in sessao.semelhantes(item.target_id))
    assert item.assinatura == (item.kind, ())


def test_frase_e_peso_para_cada_codigo():
    """Cada um dos 19 códigos e cada motivo da `partida_parcial` têm frase (o `descrever` não devolve o
    código cru) e peso pré-registrado; o `lance_ilegal` pesa 0,60 e o `diagrama_difere` 0,80."""
    from core.editorial_suspeitas import MOTIVOS, PESOS, descrever
    from core.estrutura.modelo import CLASSE_DO_MOTIVO, CODIGOS

    for codigo in CODIGOS:
        assert codigo in MOTIVOS and codigo in PESOS, codigo
        assert descrever(codigo, mensagem="x") != codigo
    for motivo in CLASSE_DO_MOTIVO:
        assert f"partida_parcial:{motivo}" in MOTIVOS, motivo
    assert (PESOS["lance_ilegal"], PESOS["diagrama_difere"]) == (0.60, 0.80)


def test_ordem_relativa_de_hoje():
    """Os itens de hoje saem na mesma ordem relativa com o motor em `propor` (τ = 1)."""
    from core.editorial_review import build_review_queue
    from test_editor_importar_ir import documento_sintetico

    doc = documento_sintetico()
    hoje = [i.target_id for i in build_review_queue(doc).items]
    doc.metadata["motor_de_estrutura"] = "propor"
    com_o_motor = [i.target_id for i in build_review_queue(doc).items if i.suspeita_do_motor is None]
    assert com_o_motor == hoje
    doc = _em_propor(COM_ILEGAL)
    assert [i.target_id for i in build_review_queue(doc).items if i.suspeita_do_motor is None] == \
        [i.target_id for i in build_review_queue(doc, motor=False).items]


def test_gate_ignora_o_motor():
    """O gate de release não conta a suspeita do motor (até a D-4): o mesmo resultado com e sem
    `propor`."""
    from core.editorial_quality_gate import validar_documento

    sem = validar_documento(_documento(COM_ILEGAL), exigir_resolvido=True)
    com = validar_documento(_em_propor(COM_ILEGAL), exigir_resolvido=True)
    assert (sem.valid, sem.errors, sem.metrics) == (com.valid, com.errors, com.metrics)


def test_fila_limitada(monkeypatch):
    """No máximo `TETO_POR_CODIGO_E_CAPITULO` itens por código e capítulo; o último diz quantos
    ficaram fora."""
    from core import editorial_review
    from core.editorial_review import build_review_queue

    monkeypatch.setattr(editorial_review, "TETO_POR_CODIGO_E_CAPITULO", 2)
    paragrafos = [(f"{k + 1}. Then 1.e4 e5 2.Nf3 Nc6 3.Bb6 a6", {}) for k in range(5)]
    itens = _do_motor(build_review_queue(_em_propor(paragrafos)))
    assert len(itens) == 2
    assert any("e mais 3 suspeita(s)" in m for i in itens for m in i.motivos)


def test_um_log_por_codigo(caplog):
    """Nenhum log por suspeita: um INFO por código e por livro, por mais que a fila se monte."""
    import logging

    from core.editorial_review import build_review_queue
    from core.log import esquecer

    esquecer()
    doc = _em_propor([(f"{k + 1}. Then 1.e4 e5 2.Nf3 Nc6 3.Bb6 a6", {}) for k in range(4)])
    with caplog.at_level(logging.INFO, logger="pyboxeditor.core.editorial_review"):
        build_review_queue(doc)
        build_review_queue(doc)
    linhas = [r.getMessage() for r in caplog.records if "motor de estrutura" in r.getMessage()]
    assert len(linhas) == 1 and "4 suspeita(s) lance_ilegal" in linhas[0]


def test_glifo_sem_mapa_na_fila():
    """M-71: num livro de figurinas, a minúscula colada a um lance ("♘f3f") é um glifo que o mapa
    não traduziu: o lance some do replay, e a fila mostra `glifo_de_figurina_sem_mapa`."""
    from core.editorial_review import build_review_queue

    doc = _em_propor([("1.e4 e5 2.♘f3f ♞c6 3.♗b5 a6", {}), ("4.♗a4 ♞f6 5.0-0 ♗e7", {})])
    codigos = [i.reason_codes[0] for i in _do_motor(build_review_queue(doc))]
    assert "glifo_de_figurina_sem_mapa" in codigos
    item = next(i for i in _do_motor(build_review_queue(doc)) if i.reason_codes == ("glifo_de_figurina_sem_mapa",))
    assert item.suspeita_do_motor["trecho"] == "♘f3f"



# ----------------------------------------------------------------------
# ME-08b, M-43 e M-48: o relatório e o motor no "Exportar → Livro"
# ----------------------------------------------------------------------

def _estrutura_de(*textos):
    from core.estrutura.motor import estruturar

    itens = _itens_de_texto(*textos)
    return estruturar(itens, idioma="en", modo="marcar"), itens


def _itens_de_texto(*textos):
    from core.estrutura.itens import ItemDeTexto, ItemDeTitulo, Sinais

    sinais = Sinais(None, None, None, None, "", "camada", "")
    return [ItemDeTitulo(t[2:], 1, None) if t.startswith("t:") else ItemDeTexto(t, (46, k), sinais)
            for k, t in enumerate(textos)]


def test_relatorio():
    """No topo do relatório, frases para o usuário: as partidas lidas inteiras e as que param — a
    primeira com a página e o trecho —, os lances que o PGN deixa de fora depois da parada, os itens na
    fila, o convite ao editor e o tempo; "motor falhou" e "motor cancelado" quando é o caso."""
    from core.estrutura.relatorio import frases_do_motor, numeros_do_motor

    estrutura, itens = _estrutura_de("t:Um", "1.e4 e5 2.Nf3 Nc6", "t:Dois", "1.d4 d5 2.c4 e6 3.Qh7 Nf6",
                                     "3.Nc3 Nf6 4.Bg5 Be7")
    frases = frases_do_motor(estrutura, itens=itens, na_fila=3, tempo_s=1.25, abrir_no_editor=True)
    assert frases[0] == "1 partida(s) lida(s) inteira(s); 1 param num lance — a primeira na p. 47, em «Qh7»."
    assert "3 item(ns) do motor na fila de revisão." in frases
    assert any(f.startswith("Lances perdidos por truncamento") and f.endswith(": 4.") for f in frases)
    assert "2 partida(s) estruturada(s); para vê-las, Abrir no editor." in frases
    assert frases[-1] == "Tempo do motor de estrutura: 1.2 s."
    assert frases_do_motor(None, falhou=True)[0].startswith("Motor de estrutura falhou")
    assert frases_do_motor(None, cancelado=True)[0].startswith("Motor de estrutura cancelado")
    assert frases_do_motor(None) == []
    assert numeros_do_motor(estrutura)["partidas"] == {"integra": 1, "parcial": 1}


def test_relatorio_sem_metrica_de_referencia():
    """Nenhuma frase precisa de referência: nada de CER, de precisão, de acerto ou de porcentagem — o
    motor só sabe o que o texto joga."""
    from core.estrutura.relatorio import frases_do_motor

    estrutura, itens = _estrutura_de("t:Um", "1.e4 e5 2.Nf3 Nc6 3.Bb6 a6")
    texto = " ".join(frases_do_motor(estrutura, itens=itens, na_fila=1, tempo_s=0.5, abrir_no_editor=True)).lower()
    for proibida in ("cer", "precis", "acerto", "%", "erro de caractere"):
        assert proibida not in texto, proibida


class _ComOMotor:
    """Preferências só com o modo do motor."""

    def __init__(self, modo):
        self.modo = modo

    def get(self, chave, padrao=None):
        from config.settings import CHAVE_DO_MOTOR

        return self.modo if chave == CHAVE_DO_MOTOR else padrao

    def set(self, chave, valor):
        pass

    def save(self):
        pass


def _exportar(tmp_path, nome, modo, monkeypatch, coletar=False):
    from test_f26_livro import _App, _pdf_de_uma_pagina

    entrada = str(tmp_path / "livro.pdf")
    if not os.path.exists(entrada):
        _pdf_de_uma_pagina(entrada, "1.e4 e5 2.Nf3")
    saida = str(tmp_path / nome)
    with _App(entrada, saida, coletar=coletar) as app:
        app.win._configuracoes = lambda: _ComOMotor(modo)
        app.rodar()
        assert not app.erros, app.erros
        return saida, app.avisos


def test_exportar_livro_chama_motor(tmp_path, monkeypatch):
    """Com o modo `propor`, o "Exportar → Livro" chama o motor no trabalho, **depois** de o livro e o
    índice da coleta estarem gravados, e as frases dele abrem o relatório; no `desligado`, não chama."""
    from core import coleta
    from ui import exportacao

    ordem = []
    original = exportacao.conferir_estrutura
    gravar_indice = coleta.Coletor.gravar_indice

    def espiao(paginas, modo, idioma, handle):
        ordem.append(("motor", modo, os.path.exists(str(tmp_path / "a.epub"))))
        return original(paginas, modo, idioma, handle)

    def indice(self):
        ordem.append(("indice",))
        return gravar_indice(self)

    monkeypatch.setattr(exportacao, "conferir_estrutura", espiao)
    monkeypatch.setattr(coleta.Coletor, "gravar_indice", indice)
    monkeypatch.setenv("PYBOXEDITOR_TRAINING_DIR", str(tmp_path / "treino"))
    _saida, avisos = _exportar(tmp_path, "a.epub", "propor", monkeypatch, coletar=True)
    assert ordem == [("indice",), ("motor", "propor", True)]
    assert "partida(s) lida(s) inteira(s)" in avisos[0].splitlines()[0]
    ordem.clear()
    _exportar(tmp_path, "b.epub", "desligado", monkeypatch)
    assert ordem == [("motor", "desligado", True)]


def test_epub_docx_identicos_em_propor(tmp_path, monkeypatch):
    """O motor não muda o livro: o EPUB e o DOCX do "Exportar → Livro" saem idênticos byte a byte em
    `desligado`, `marcar` e `propor` (com o instante fixo)."""
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")
    for formato in ("epub", "docx"):
        bytes_ = {modo: open(_exportar(tmp_path, f"{modo}.{formato}", modo, monkeypatch)[0], "rb").read()
                  for modo in ("desligado", "marcar", "propor")}
        assert bytes_["desligado"] == bytes_["marcar"] == bytes_["propor"], formato


def test_cancelar_no_motor_mantem_o_livro_e_o_indice(tmp_path, monkeypatch):
    """O Cancelar durante o motor não perde o livro nem o índice da coleta, gravados antes; o relatório
    diz "motor cancelado"."""
    from core.estrutura import motor
    from core.services.task_service import Cancelled

    def cancela(*_a, **_k):
        raise Cancelled("cancelado no motor")

    monkeypatch.setattr(motor, "estruturar", cancela)
    monkeypatch.setenv("PYBOXEDITOR_TRAINING_DIR", str(tmp_path / "treino"))
    saida, avisos = _exportar(tmp_path, "c.epub", "propor", monkeypatch, coletar=True)
    assert os.path.getsize(saida) > 0
    assert avisos[0].splitlines()[0].startswith("Motor de estrutura cancelado")



def test_janela_da_fila_com_o_motor():
    """Na janela da fila, a suspeita do motor é uma linha com o código na última coluna, o tabuleiro
    antes do lance e o "Dispensar" (botão e tecla `X`, uma letra solta: a mesma no X11), que a tira da
    fila; no item de hoje, o "Dispensar" fica desabilitado."""
    from conftest import raiz_tk
    from core.editorial_review import ReviewJournal, ReviewSession
    from ui.dialogo_revisao_editorial import DialogoRevisaoEditorial

    raiz = raiz_tk()
    if raiz is None:
        pytest.skip("sem display")
    sessao = ReviewSession(_em_propor(COM_ILEGAL), journal=ReviewJournal())
    janela = DialogoRevisaoEditorial(raiz, sessao)
    try:
        linhas = {i: janela.tree.item(i)["values"] for i in janela.tree.get_children()}
        do_motor = [i for i, v in linhas.items() if v[5] == "lance_ilegal"]
        assert len(do_motor) == 1 and "|" in do_motor[0]
        janela.deiconify()
        janela.focus_force()
        janela.tree.selection_set(do_motor[0])
        janela._show_selected()
        assert str(janela.lbl_tabuleiros.cget("image")) and "lido «Bb6»" in janela.lbl_tabuleiros.cget("text")
        assert "disabled" not in janela.botoes["Dispensar"].state()
        # A tecla é uma letra solta, ligada na janela (a mesma no X11); a entrega pelo Tk depende do foco
        # que os testes anteriores deixam, e o caminho dela é o `_atalho`.
        assert "x" in janela.bind()
        janela.tree.focus_set()
        janela._atalho(janela._dispensar)
        janela.update()
        assert not [i for i in janela.tree.get_children() if janela.tree.item(i)["values"][5] == "lance_ilegal"]
    finally:
        janela.destroy()


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider", "-o", "addopts="]))
