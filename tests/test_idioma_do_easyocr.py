"""O EasyOCR lê com o modelo do idioma do livro (PD-39): o inglês não tem letra acentuada."""
from types import SimpleNamespace

import numpy as np
import pytest

from core.services.ocr_service import OCRService, idiomas_do_easyocr
from tests.acoes_falsas import janela_das_acoes, tarefa
from ui.reconhecimento import Reconhecimento


def test_o_idioma_do_livro_escolhe_o_modelo():
    assert idiomas_do_easyocr("pt") == ("pt",)
    assert idiomas_do_easyocr("en") == ("en",)
    # Imagem solta: ninguém disse o idioma, e fica como sempre foi.
    assert idiomas_do_easyocr(None) == ("en",)


@pytest.mark.parametrize("opcoes, esperado", [
    ({}, ("en",)),
    ({"idioma": "pt"}, ("pt",)),
    ({"idioma": "pt", "easyocr_languages": ("en",)}, ("en",)),
])
def test_o_ultimo_elo_da_cadeia_abre_o_leitor_do_idioma(monkeypatch, opcoes, esperado):
    servico, abertos = OCRService(), []
    monkeypatch.setattr(servico, "_init_easyocr", lambda idiomas, gpu=False: abertos.append(idiomas))
    monkeypatch.setattr(servico, "_ler_easyocr", lambda leitor, recorte: ("ç", .9))
    assert servico.fallback_chain(np.zeros((20, 12), np.uint8), **opcoes) == ("ç", "easyocr", .9)
    assert abertos == [esperado]


@pytest.mark.parametrize("acao", ["generate_and_fill_neural", "generate_and_fill_combined",
                                  "auto_fill_characters_linha"])
@pytest.mark.parametrize("idioma, esperado", [("pt", ("pt",)), (None, ("en",))])
def test_a_leitura_por_linha_vai_no_idioma_do_documento(acao, idioma, esperado):
    janela, pedidos = janela_das_acoes()
    janela.idioma_da_sessao = lambda: idioma
    getattr(Reconhecimento(janela), acao)()
    (_titulo, _preparar, _resumo, opcoes), = pedidos
    assert opcoes["languages"] == esperado


def _janela_do_easyocr(boxes):
    lidos, perguntas = [], []

    def ler(justo, languages=("en",), contexto=None):
        lidos.append(languages)
        return "ç", .9

    janela, pedidos = janela_das_acoes()
    janela.boxes = boxes
    janela.FONTE_EASYOCR_DISCORDA = "easyocr_discorda"
    janela.idioma_da_sessao = lambda: perguntas.append(1) or "pt"
    janela.ocr_service.easyocr_ocr_conf = ler
    janela.learning_service.predict_learner = lambda justo: ("ç", .9)
    janela._preencher_boxes = lambda titulo, preparar, resumo: pedidos.append(preparar)
    return janela, pedidos, lidos, perguntas


def test_a_leitura_por_caractere_tambem():
    janela, pedidos, lidos, _perguntas = _janela_do_easyocr(["box"])
    Reconhecimento(janela).auto_fill_characters_easyocr()
    assert pedidos[0](tarefa())("justo", "contexto") == ("ç", "easyocr_so", .9)
    Reconhecimento(janela).auto_fill_characters_linha()
    pedidos[1][1](tarefa(), np.zeros((60, 100)), {}, {})(SimpleNamespace())
    assert lidos == [("pt",), ("pt",)]


def test_sem_box_nao_se_pergunta_o_idioma():
    janela, _pedidos, _lidos, perguntas = _janela_do_easyocr([])
    Reconhecimento(janela).auto_fill_characters_easyocr()
    assert perguntas == []
