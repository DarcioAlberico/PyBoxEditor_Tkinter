"""O consenso de motores por palavra (PD-38): o voto, o motor que falta, o que não volta, e a fila."""
import threading
import time

import numpy as np
import pytest

from core.consenso import (MotorComPrazo, leituras_por_palavra, linha_votada, na_divisao_da_ancora,
                           votar)
from core.editorial_legacy import ExtratorDeLivro, OpcoesDeLeitura, leitor_de_faixa_com_ensemble
from core.editorial_suspeitas import motivos_da_linha
from core.ocr_engines import CallableAdapter

FAIXA = np.full((40, 300), 255, np.uint8)


def _registro(*palavras, conf=.8):
    caixas = [(k * 50, 0, k * 50 + 40, 30) for k in range(len(palavras))]
    return (" ".join(palavras), conf, (0, 0, 50 * len(palavras), 30),
            tuple((p, conf, c) for p, c in zip(palavras, caixas)))


class _Servico:
    """O Tesseract, o EasyOCR e o PaddleOCR com o que cada um lê; a exceção no lugar do texto se levanta."""

    def __init__(self, principal, easyocr="", paddleocr=""):
        self.principal, self.textos = principal, {"easyocr": easyocr, "paddleocr": paddleocr}
        self.chamadas = []

    def faixa(self, _imagem):
        return [self.principal] if self.principal else []

    def _ler(self, motor):
        self.chamadas.append(motor)
        if isinstance(self.textos[motor], Exception):
            raise self.textos[motor]
        return self.textos[motor], .85                   # abaixo do desempate (PD-40)

    def easyocr_linha_conf(self, *_a):
        return self._ler("easyocr")

    def paddleocr_linha_conf(self, *_a):
        return self._ler("paddleocr")

    def leitor(self):
        return leitor_de_faixa_com_ensemble(self.faixa, self, "en")


# ---------------------------------------------------------------------- o alinhamento e o voto

@pytest.mark.parametrize("palavras, texto, esperado", [
    # O motor que cola o travessão nos nomes não desalinha a linha.
    (["].Bolbochan", "—", "L.Pachman"], "J.Bolbochan-L.Pachman", ["J.Bolbochan", "-", "L.Pachman"]),
    (["o", "euss", "fim"], "o Reuss fim", ["o", "Reuss", "fim"]),
    (["uma", "xyz", "fim"], "uma coisa fim", ["uma", "coisa", "fim"]),
    (["uma", "linha", "_"], "uma linha", ["uma", "linha", ""]),
    (["ab", "cd"], "", ["", ""]),
])
def test_cada_palavra_recebe_o_que_o_outro_motor_leu_no_lugar_dela(palavras, texto, esperado):
    assert leituras_por_palavra(palavras, texto) == esperado


def test_dois_motores_que_concordam_corrigem_a_palavra_e_ela_guarda_a_caixa():
    registro = _registro("§.Tarrasch", "—", "S.Tartakower")
    (texto, conf, caixa, detalhes), trocas, disputas = linha_votada(
        registro, {"easyocr": ("S.Tarrasch _ S.Tartakower", .7), "paddleocr": ("S.Tarrasch – S.Tartakower", .9)})
    assert texto == "S.Tarrasch — S.Tartakower"
    assert [d[2] for d in detalhes] == [d[2] for d in registro[3]] and caixa == registro[2] and conf == .8
    assert detalhes[0][:2] == ("S.Tarrasch", pytest.approx(.8))
    assert [(t["de"], t["para"]) for t in trocas] == [("§.Tarrasch", "S.Tarrasch")] and disputas == []


def test_um_motor_sozinho_nao_troca_e_a_palavra_vira_disputa():
    votadas, trocas, disputas = votar(["].Bolbochan"], {"easyocr": ("T.Bolbochan", .9),
                                                        "paddleocr": ("J.Bolbochan", .85)})
    assert votadas == [("].Bolbochan", None)] and trocas == [] and disputas == ["].Bolbochan"]


def test_a_caixa_alta_nao_troca_calada():
    votadas, trocas, disputas = votar(["Uma", "linha"], {"easyocr": ("uma linha", .99)})
    assert [p for p, _c in votadas] == ["Uma", "linha"]
    assert trocas == [] and disputas == ["Uma"]


def test_o_lance_e_o_sinal_solto_nao_se_disputam():
    _votadas, trocas, disputas = votar(["25.8xc7!", "—", "wins"], {"easyocr": ("25.Bxc7l _ wins", .9),
                                                                  "paddleocr": ("25.Exc7! wins", .9)})
    assert trocas == [] and disputas == []


def test_o_sinal_que_dois_motores_nao_veem_sai():
    (texto, _c, _b, detalhes), _t, _d = linha_votada(
        _registro("uma", "linha", "_"), {"easyocr": ("uma linha", .9), "paddleocr": ("uma linha", .9)})
    assert texto == "uma linha" and [d[0] for d in detalhes] == ["uma", "linha"]


# ---------------------------------------------------------------------- o motor que falta

def test_o_motor_ausente_e_tentado_uma_vez_e_nao_marca_a_linha(caplog):
    servico = _Servico(_registro("uma", "linha"), "uma linha", RuntimeError("não instalado"))
    ler = servico.leitor()
    with caplog.at_level("WARNING", logger="pyboxeditor"):
        for _ in range(5):
            [registro] = ler(FAIXA)
    assert servico.chamadas.count("paddleocr") == 1 and servico.chamadas.count("easyocr") == 5
    assert len([r for r in caplog.records if "paddleocr" in r.getMessage()]) == 1
    assert "não instalado" in registro[4]["errors"]["paddleocr"]
    assert registro[4]["review_required"] is False
    assert motivos_da_linha({"texto": "uma linha", "fonte": "fusao", "primario": "line",
                             "dominio": "prose", "semelhanca": 1.0, "ensemble": registro[4]}) == []


def test_sem_outro_motor_a_leitura_sai_como_o_principal_a_deu():
    falta = RuntimeError("não instalado")
    principal = _registro("uma", "linha")
    assert _Servico(principal, falta, falta).leitor()(FAIXA) == [principal]


def test_a_falha_isolada_nao_desliga_o_motor_que_ja_respondeu():
    respostas = iter(["a", ValueError("x"), "b", ValueError("x"), ValueError("x"), ValueError("x"), "c"])

    def ler(_imagem):
        r = next(respostas)
        if isinstance(r, Exception):
            raise r
        return r, .9

    motor = MotorComPrazo(CallableAdapter("m", ler))
    lidas = [motor.ler(FAIXA)[0] for _ in range(7)]
    assert [h.text if h else None for h in lidas] == ["a", None, "b", None, None, None, None]
    assert "ValueError" in motor.motivo


def test_o_motor_que_nao_volta_sai_do_consenso_no_prazo():
    solta = threading.Event()
    motor = MotorComPrazo(CallableAdapter("preso", lambda _i: (solta.wait(20), ("", 0))[1]),
                          prazo_da_carga=.1)
    inicio = time.perf_counter()
    assert motor.ler(FAIXA)[0] is None and motor.ler(FAIXA)[0] is None
    solta.set()
    assert time.perf_counter() - inicio < 5
    assert "não respondeu" in motor.motivo


# ---------------------------------------------------------------------- a faixa e a fila

def test_a_disputa_vai_a_fila_com_o_que_cada_motor_leu():
    [registro] = _Servico(_registro("].Bolbochan"), "T.Bolbochan", "J.Bolbochan").leitor()(FAIXA)
    assert registro[4]["review_required"] is True and registro[4]["disputed"] == ["].Bolbochan"]
    motivos = motivos_da_linha({"texto": "].Bolbochan", "fonte": "fusao", "primario": "line",
                                "dominio": "prose", "semelhanca": 1.0, "ensemble": registro[4]})
    frase = next(m.frase for m in motivos if m.codigo == "ensemble_conflict")
    assert "PaddleOCR «J.Bolbochan»" in frase and "EasyOCR «T.Bolbochan»" in frase


def test_a_faixa_que_o_principal_nao_leu_fica_com_o_que_os_outros_concordam():
    [registro] = _Servico(None, "A.Yusupov", "A.Yusupov").leitor()(FAIXA)
    assert registro[0] == "A.Yusupov" and registro[4]["review_required"] is False
    [registro] = _Servico(None, "LAYusupov", "A.Yusupov").leitor()(FAIXA)
    assert registro[0] == "" and registro[4]["review_required"] is True


def test_das_linhas_da_faixa_vota_a_mais_larga():
    servico = _Servico(None, "a linha larga", "a linha larga")
    curta, larga = ("cisco", .3, (0, 0, 20, 10), ()), _registro("a", "1inha", "larga")
    servico.faixa = lambda _imagem: [curta, larga]
    [registro] = servico.leitor()(FAIXA)
    assert registro[0] == "a linha larga"


def test_o_modelo_de_linha_entrega_a_faixa_no_formato_do_leitor(monkeypatch):
    """`(texto, confiança)` cru derrubava `_registro_da_faixa`, com o consenso e sem ele."""
    monkeypatch.setattr("core.linha_trainer.modelo_utilizavel", lambda *a, **k: (True, "ok"))

    class Servico(_Servico):
        def linha_treinada_conf(self, *_a):
            return "uma linha", .9

        def tesseract_linha_conf(self, *_a):
            return "uma linha", .9

    class Aprendizado:
        def load_predictor(self):
            return True

        def leitor_de_texto(self, _idioma):
            return lambda recorte, referencia=None: ("a", 1.0)

    for consenso in (False, True):
        opcoes = OpcoesDeLeitura(modelo_de_linha=True, usar_ensemble=consenso)
        ler = ExtratorDeLivro(Aprendizado(), Servico(None, "uma linha", "uma linha"), opcoes)._leitores()[2]
        [registro] = ler(FAIXA)
        assert registro[:3] == ("uma linha", .9, (0, 0, 300, 40))


# ---------------------------------------------------------------------- o PaddleOCR desempata (PD-40)

@pytest.mark.parametrize("conf, esperado", [(.95, "J.Podgorny"), (.85, "].Podgorny")])
def test_o_paddle_com_confianca_troca_a_palavra_que_ninguem_confirma(conf, esperado):
    [(palavra, _conf)], trocas, disputas = votar(
        ["].Podgorny"], {"easyocr": ("Podgorny", .6), "paddleocr": ("J.Podgorny", conf)})
    assert palavra == esperado
    assert bool(trocas) is (conf >= .9) and bool(disputas) is (conf < .9)


@pytest.mark.parametrize("palavra, lida", [
    ("Pass", "→Pass"),               # a seta não é letra
    ("Excellent,", "Excellent."),    # a pontuação do principal vale o mesmo
    ("innik", "innik-"),             # o traço colado na borda
    ("de", ""),
    ("f3-De5,", "f3e5,"),            # duas casas: é uma manobra
])
def test_o_desempate_so_muda_letra_ou_digito(palavra, lida):
    votadas, trocas, _disputas = votar([palavra], {"paddleocr": (lida, .99)})
    assert votadas == [(palavra, None)] and trocas == []


def test_a_palavra_que_outro_motor_confirma_nao_se_desempata():
    votadas, trocas, _d = votar(["Kasparov"], {"easyocr": ("Kasparov", .5), "paddleocr": ("Karpov", .99)})
    assert votadas == [("Kasparov", None)] and trocas == []


def test_a_troca_de_um_motor_so_segue_para_a_revisao():
    servico = _Servico(_registro("].Podgorny"), "Podgorny", "J.Podgorny")
    servico.paddleocr_linha_conf = lambda *_a: ("J.Podgorny", .99)
    [registro] = servico.leitor()(FAIXA)
    assert registro[0] == "J.Podgorny" and registro[4]["disputed"] == []
    assert registro[4]["review_required"] is True


def test_a_faixa_em_branco_do_tesseract_fica_com_o_paddle():
    servico = _Servico(None, "DIF EValleio Pons _ I.Sokolov", "")
    servico.paddleocr_linha_conf = lambda *_a: ("F.Vallejo Pons - I.Sokolov", .97)
    [registro] = servico.leitor()(FAIXA)
    assert registro[:2] == ("F.Vallejo Pons - I.Sokolov", .97)
    assert registro[4]["review_required"] is True


@pytest.mark.parametrize("ancora, lida, esperado", [
    ("A.Yusupov — G.Aguamov", "A. Yusupov - G.Agzamov", "A.Yusupov — G.Agzamov"),
    ("VKorchnoi — YEstrin T", "V.Korchnoi-Y.Estrin", "V.Korchnoi — Y.Estrin"),
    ("* VAnand — VTopalov", "V.Anand - V.Topalov", "V.Anand — V.Topalov"),
    ("movirnentos ♘f3–♘e5, bons", "movimentos f3-e5, bons", "movimentos ♘f3–♘e5, bons"),
    ("9 pontos.......... ⮞Pass rnark", "9 pontosPass mark", "9 pontos.......... ⮞Pass mark"),
])
def test_a_divisao_e_os_lances_sao_da_cadeia_e_as_letras_do_motor(ancora, lida, esperado):
    assert na_divisao_da_ancora(ancora, lida) == esperado


def test_a_linha_do_livro_junta_as_letras_do_paddle_e_o_travessao_da_cadeia(monkeypatch):
    """O caminho inteiro: a cadeia lê `EVdleio`, o Tesseract nada, e o livro sai com o nome certo."""
    from core import livro
    from core.box_model import BoxEntry
    from core.ocr_routing import OCRRouter

    ancora = "EVdleio Pons — I.Sokolov"
    linha = [BoxEntry("x", 10 + 12 * i, 10, 20 + 12 * i, 30) for i in range(len(ancora))]
    monkeypatch.setattr(livro, "_texto_da_linha", lambda *a, **k: (
        ancora, 0, [None] * len(ancora), [None] * len(ancora), list(range(len(ancora)))))
    texto, *_resto, registro = livro._ler_linha(
        np.full((60, 400), 255, np.uint8), linha, None, .5, None, 1, rotulo="l0", ordem=0,
        roteador=OCRRouter(), registros_ocr=[], usados_ocr=set(), fusao="palavra", idioma_ocr="en",
        ler_faixa=lambda _f: [("F.Vallejo Pons - I.Sokolov", .97, (0, 0, 300, 40), (), {})])
    assert texto == "F.Vallejo Pons — I.Sokolov" and registro["fonte"] == "line"
