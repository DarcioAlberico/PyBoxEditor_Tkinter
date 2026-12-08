"""
O motor de estrutura na fachada, em modo `marcar` (ME-04c: M-18, M-39, M-65, M-81).

No `marcar`, o documento editorial ganha só a marca de estrutura de cada parágrafo
(`metadata.estrutura` e a projeção `style.chess_role`): o texto não muda, e o IR difere do do
`desligado` só nessas chaves. O motor nunca derruba a exportação (a exceção vira o `desligado`, o
cancelamento passa), e o documento reaberto recalcula a estrutura, memoizada pelo valor dos blocos.
"""

from __future__ import annotations

import json
import logging

import fitz
import pytest

from core.editorial_model import EditorialDocument, ReviewEvent
from core.editorial_pipeline import DocumentSource, EditorialPipeline, ProcessOptions
from core.estrutura import motor
from core.estrutura.itens import ItemDeTexto, Sinais
from core.ocr_runtime import CancellationToken, OCRCancelled
from core.pagina import PaginaExtraida, Paragrafo

LIVRO = [
    ["Introduction to the game.", "1.e4 e5 2.Nf3 Nc6 3.Bb5 a6", "White has a small edge here."],
    ["Here 3...Nf6 is also played, and 4.O-O Nxe4 follows.", "4.Ba4 Nf6 5.O-O Be7"],
]


def _pdf(tmp_path):
    caminho = tmp_path / "livro.pdf"
    if caminho.exists():
        return caminho                      # o mesmo arquivo nas duas leituras: o mesmo SHA
    pdf = fitz.open()
    pdf.new_page()
    pdf.save(caminho)
    pdf.close()
    return caminho


def _paginas():
    paginas = [PaginaExtraida(n, blocos=[Paragrafo(t) for t in textos]) for n, textos in enumerate(LIVRO)]
    paginas[0].blocos.insert(0, Paragrafo("Chapter 1", titulo=True, nivel=1))
    return paginas


def _documento(tmp_path, modo, legado=None, token=None):
    caminho = _pdf(tmp_path)
    return EditorialPipeline(legacy_extractor=legado or (lambda path, options, cancelamento: _paginas())).process(
        DocumentSource.from_path(caminho), ProcessOptions(use_cache=False, motor_de_estrutura=modo),
        token or CancellationToken())


def _sem_derivados(documento) -> str:
    dados = documento.to_dict()
    for pagina in dados["pages"]:
        for bloco in pagina["blocks"]:
            bloco["style"].pop("chess_role", None)
            bloco["metadata"].pop("estrutura", None)
    dados["metadata"]["source_path"] = "<origem>"
    return json.dumps(dados, sort_keys=True, ensure_ascii=False)


# ----------------------------------------------------------------------
# M-18: o marcar não muda o texto
# ----------------------------------------------------------------------

def test_marcar_nao_muda_texto(tmp_path):
    desligado, marcado = _documento(tmp_path, "desligado"), _documento(tmp_path, "marcar")
    textos = [[b.decision.value for b in p.blocks] for p in desligado.pages]
    assert [[b.decision.value for b in p.blocks] for p in marcado.pages] == textos
    assert any("estrutura" in b.metadata for p in marcado.pages for b in p.blocks)
    assert not any("estrutura" in b.metadata or "chess_role" in b.style for p in desligado.pages for b in p.blocks)


def test_diff_estrutural_do_ir(tmp_path):
    """O IR do `marcar`, sem `style.chess_role` e `metadata.estrutura` e com a origem normalizada, é
    byte a byte o do `desligado`."""
    assert _sem_derivados(_documento(tmp_path, "marcar")) == _sem_derivados(_documento(tmp_path, "desligado"))


def test_ir_sem_medida_de_execucao(tmp_path):
    texto = json.dumps(_documento(tmp_path, "marcar").to_dict(), ensure_ascii=False)
    assert "tempo_s" not in texto and "pico_mb" not in texto


# ----------------------------------------------------------------------
# M-39: o modo, a chamada na fachada e as chaves no IR
# ----------------------------------------------------------------------

def test_fachada_chama_no_livro_inteiro(tmp_path, monkeypatch):
    """O `estruturar` se chama uma vez, sobre os itens de todas as páginas."""
    chamadas = []
    original = motor.estruturar

    def espiao(itens, **kw):
        chamadas.append([getattr(i, "texto", None) for i in itens])
        return original(itens, **kw)

    monkeypatch.setattr(motor, "estruturar", espiao)
    _documento(tmp_path, "marcar")
    assert len(chamadas) == 1
    assert chamadas[0] == ["Chapter 1"] + [t for textos in LIVRO for t in textos]
    _documento(tmp_path, "desligado")
    assert len(chamadas) == 1


def test_ida_e_volta_do_ir(tmp_path):
    """As chaves novas vão e voltam pelo `save_json`/`from_dict`, com o schema `v1`; e o documento
    com elas abre como o de antes (a validação e a volta ao leitor ignoram `style`/`metadata` que não
    conhecem — é o que deixa desfazer a fase)."""
    from core.editorial_adapters import blocos_de_volta

    documento = _documento(tmp_path, "marcar")
    caminho = documento.save_json(tmp_path / "doc.json")
    de_volta = EditorialDocument.load_json(caminho)
    assert de_volta.to_dict() == documento.to_dict()
    assert json.loads(caminho.read_text(encoding="utf-8"))["schema"] == "pyboxeditor.editorial-document/v1"
    de_volta.validate()
    paragrafos = [legado for page in de_volta.pages for _b, legado in blocos_de_volta(page)]
    assert all(not hasattr(p, "chess_role") and not hasattr(p, "estrutura") for p in paragrafos)


def test_valor_mudado_apaga_derivados(tmp_path):
    documento = _documento(tmp_path, "marcar")
    pagina = documento.pages[0]
    bloco = next(b for b in pagina.blocks if b.decision.value.startswith("1.e4"))
    assert "estrutura" in bloco.metadata and "chess_role" in bloco.style
    evento = ReviewEvent("ev-1", documento.document_id, pagina.page_id, bloco.id, bloco.decision.value,
                         "1.e4 e5 2.Nf3 Nc6 3.Bc4", "reviewed", ("edit",), "usuario", "2026-12-05T00:00:00Z")
    editado = documento.apply_review(evento)
    novo = next(b for b in editado.pages[0].blocks if b.id == bloco.id)
    assert "estrutura" not in novo.metadata and "chess_role" not in novo.style


def test_chave_desconhecida_vira_desligado(caplog):
    from config.settings import modo_do_motor

    # Sem a chave, o padrão da D-4 (ME-08b): `propor`; o valor desconhecido continua `desligado`.
    assert modo_do_motor({}) == "propor" and modo_do_motor(None) == "propor"
    assert modo_do_motor({"motor_de_estrutura": "marcar"}) == "marcar"
    with caplog.at_level(logging.WARNING):
        assert modo_do_motor({"motor_de_estrutura": "aplicar-tudo"}) == "desligado"
    assert "desconhecido" in caplog.text
    with pytest.raises(ValueError):
        ProcessOptions(motor_de_estrutura="aplicar-tudo")


def test_chess_role_e_projecao_da_marca(tmp_path):
    """A `style.chess_role` de cada bloco é a função da `metadata.estrutura` dele, com a versão das
    regras; o parágrafo que abre a partida é `principal`, a prosa é `comentario`."""
    from core.estrutura.modelo import VERSAO_DA_ESTRUTURA

    blocos = [b for p in _documento(tmp_path, "marcar").pages for b in p.blocks]
    marcados = [b for b in blocos if "estrutura" in b.metadata]
    assert marcados and all(b.style["chess_role"] == b.metadata["estrutura"]["funcao"] for b in marcados)
    assert all(b.metadata["estrutura"]["versao"] == VERSAO_DA_ESTRUTURA for b in marcados)
    funcao = {b.decision.value: b.metadata["estrutura"]["funcao"] for b in marcados}
    assert funcao["1.e4 e5 2.Nf3 Nc6 3.Bb5 a6"] == "principal"
    assert funcao["White has a small edge here."] == "comentario"
    assert funcao["Chapter 1"] == "titulo"
    assert funcao["Here 3...Nf6 is also played, and 4.O-O Nxe4 follows."] in ("variante", "misto")


# ----------------------------------------------------------------------
# M-65: o motor nunca derruba a exportação
# ----------------------------------------------------------------------

def test_excecao_degrada(tmp_path, monkeypatch, caplog):
    def quebra(itens, **kw):
        raise RuntimeError("defeito de propósito")

    monkeypatch.setattr(motor, "estruturar", quebra)
    with caplog.at_level(logging.WARNING):
        marcado = _documento(tmp_path, "marcar")
    assert "motor de estrutura falhou" in caplog.text
    monkeypatch.undo()
    desligado = _documento(tmp_path, "desligado")
    marcado.metadata["source_path"] = desligado.metadata["source_path"]
    assert json.dumps(marcado.to_dict(), sort_keys=True) == json.dumps(desligado.to_dict(), sort_keys=True)


def test_erro_num_item_deixa_a_partida_parcial(monkeypatch):
    """O erro dentro de um item deixa a partida dele `parcial`/`erro_interno`; as outras seguem."""
    from core.estrutura import arvore
    from core.estrutura.itens import ItemDeTitulo

    original = arvore._Arvore.item_de_texto

    def quebra_no_segundo(self, texto, *a, **kw):
        if texto.startswith("3.Bb5"):
            raise RuntimeError("defeito de propósito")
        return original(self, texto, *a, **kw)

    monkeypatch.setattr(arvore._Arvore, "item_de_texto", quebra_no_segundo)
    sinais = Sinais(None, None, None, None, "", "camada", "")
    itens = [ItemDeTitulo("A", 1, None), ItemDeTexto("1.e4 e5 2.Nf3 Nc6", (0, 1), sinais),
             ItemDeTexto("3.Bb5 a6", (0, 2), sinais), ItemDeTitulo("B", 1, None),
             ItemDeTexto("1.d4 d5 2.c4 e6", (0, 4), sinais)]
    primeira, segunda = motor.estruturar(itens, idioma="en", modo="marcar").partidas
    assert (primeira.estado, primeira.motivo) == ("parcial", "erro_interno")
    assert segunda.estado == "integra"


def test_livro_sem_lance():
    """O livro só de prosa: nenhuma partida, nenhuma suspeita, e as marcas de comentário."""
    sinais = Sinais(None, None, None, None, "", "camada", "")
    estrutura = motor.estruturar([ItemDeTexto("Just prose.", (0, 0), sinais),
                                  ItemDeTexto("More prose here.", (0, 1), sinais)], idioma="en", modo="marcar")
    assert estrutura.partidas == () and estrutura.suspeitas == ()
    assert {m.funcao for m in estrutura.marcas.values()} == {"comentario"}
    assert motor.estruturar([], idioma="en", modo="marcar").marcas == {}


def test_cancelar_no_meio(tmp_path):
    """O cancelamento que chega no meio do motor sai da fachada como `OCRCancelled`, e não vira o
    `desligado` nem `erro_interno`."""
    class Token(CancellationToken):
        def __init__(self):
            super().__init__()
            self.chamadas = 0

        def raise_if_cancelled(self):
            self.chamadas += 1
            if self.chamadas == 4:                   # já dentro do motor (a fachada chamou antes)
                raise OCRCancelled("cancelado no meio do motor")

    with pytest.raises(OCRCancelled):
        _documento(tmp_path, "marcar", token=Token())
    vezes = []

    def cancelar():
        vezes.append(1)
        if len(vezes) == 3:
            raise OCRCancelled("cancelado")

    sinais = Sinais(None, None, None, None, "", "camada", "")
    with pytest.raises(OCRCancelled):
        motor.estruturar([ItemDeTexto(f"{n}.e4", (0, n), sinais) for n in range(1, 6)], idioma="en",
                         modo="marcar", cancelar=cancelar)


def test_coletor_de_ciclos_volta_como_estava():
    """O motor desliga o coletor de ciclos enquanto roda (L-16) e o devolve como o achou — ligado ou
    desligado —, também quando o cancelamento o interrompe."""
    import gc

    sinais = Sinais(None, None, None, None, "", "camada", "")
    itens = [ItemDeTexto(f"{n}.e4", (0, n), sinais) for n in range(1, 4)]
    durante = []

    def cancelar(parar: bool = False):
        durante.append(gc.isenabled())
        if parar:
            raise OCRCancelled("cancelado")

    ligado = gc.isenabled()
    try:
        gc.enable()
        motor.estruturar(itens, idioma="en", modo="marcar", cancelar=cancelar)
        assert gc.isenabled() and durante and not any(durante)
        with pytest.raises(OCRCancelled):
            motor.estruturar(itens, idioma="en", modo="marcar", cancelar=lambda: cancelar(True))
        assert gc.isenabled()
        gc.disable()
        motor.estruturar(itens, idioma="en", modo="marcar")
        assert not gc.isenabled()
    finally:
        if ligado:
            gc.enable()
        else:
            gc.disable()


# ----------------------------------------------------------------------
# M-81: o documento reaberto
# ----------------------------------------------------------------------

def test_estrutura_do_documento_reaberto(tmp_path):
    """A estrutura do documento salvo e reaberto é a mesma que a fachada calculou das páginas."""
    from core.editorial_adapters import estrutura_do_documento

    documento = _documento(tmp_path, "marcar")
    reaberto = EditorialDocument.load_json(documento.save_json(tmp_path / "doc.json"))
    estrutura = estrutura_do_documento(reaberto)
    da_fachada = motor.estruturar(_itens_do_livro(), idioma="en", modo="marcar")
    assert estrutura.partidas == da_fachada.partidas
    assert estrutura.marcas == da_fachada.marcas


def _itens_do_livro():
    from core.estrutura import da_pagina

    return da_pagina.itens_das_paginas(_paginas())


def test_memo_invalida_quando_o_valor_muda(tmp_path):
    from core.editorial_adapters import estrutura_do_documento

    documento = _documento(tmp_path, "marcar")
    primeira = estrutura_do_documento(documento)
    assert estrutura_do_documento(documento) is primeira          # da memória
    pagina = documento.pages[0]
    bloco = next(b for b in pagina.blocks if b.decision.value.startswith("1.e4"))
    evento = ReviewEvent("ev-1", documento.document_id, pagina.page_id, bloco.id, bloco.decision.value,
                         "1.d4 d5 2.c4 e6", "reviewed", ("edit",), "usuario", "2026-12-05T00:00:00Z")
    nova = estrutura_do_documento(documento.apply_review(evento))
    assert nova is not primeira
    assert nova.partidas[0].principal.lances[0].san == "d4"



def test_process_por_pagina_desligado():
    """O caminho por página da fachada (sem o leitor de produção) fica `desligado` mesmo com o modo
    pedido: só o `_process_legacy` tem a lista inteira de páginas."""
    from core.editorial_pipeline import SourcePage

    fonte = DocumentSource.from_pages([SourcePage(0, None, text_layer="1.e4 e5 2.Nf3 Nc6")], source_id="paginas")
    documento = EditorialPipeline().process(fonte, ProcessOptions(use_cache=False, motor_de_estrutura="marcar"))
    assert not any("estrutura" in b.metadata or "chess_role" in b.style for p in documento.pages for b in p.blocks)


def test_tokens_do_inventario_sao_os_da_arvore():
    """A árvore reaproveita os tokens do inventário (L-16): sem o número sem ponto, eles são os do
    `tokens` menos os números só de dígitos — em todas as formas da fixture e num texto com os dois."""
    from core.estrutura import arvore
    from core.estrutura.tokens import MAPAS, tokens
    from tests.test_estrutura_replay import FORMAS

    textos = [t for livro in ("nunn_p237", "aagaard_p30") for t in FORMAS[livro]]
    textos.append("1 ♖e1! ♔d7 2.♖e2 12 ♔c3 e4 1998 and 3...♔c6")
    for texto in textos:
        do_inventario = {texto: tokens(texto, numero_sem_ponto=True)}
        assert arvore._tokens_do_inventario(do_inventario, texto, MAPAS["en"], False) == tokens(texto)
        assert arvore._tokens_do_inventario(do_inventario, texto, MAPAS["en"], True) == tokens(
            texto, numero_sem_ponto=True)
        assert arvore._tokens_do_inventario(do_inventario, texto, MAPAS["pt"], False) is None
