"""A página do livro no real ampliado (ME-02c, M-87): o texto que a projeção deixava dentro da faixa de figura volta a
ser linha; onde as duas sessões concordam e a camada do PDF discorda, o ladrilho vai à adjudicação, sem o OCR do
programa; e as linhas viram parágrafos, com a palavra partida inteira. Páginas e textos são sintéticos.
"""
from __future__ import annotations

import json
from dataclasses import asdict

import fitz
import numpy as np
import pytest

from scripts.medidas import pagina_do_livro as livro
from scripts.medidas import real_ampliado as ra
from scripts.medidas import sorteio_do_real as so


def _linha(n, y0, x0=40, x1=640, altura=20, figura=False, coordenada=False):
    return asdict(ra.Linha(n, y0, y0 + altura, x0, x1, figura, coordenada))


def _conhece(*palavras):
    return lambda palavra: palavra in palavras


# ----------------------------------------------------------------------
# A imagem e as linhas
# ----------------------------------------------------------------------

def _pdf(tmp_path, monkeypatch, com_letras):
    doc = fitz.open()
    page = doc.new_page(width=360, height=540)
    pix = fitz.Pixmap(fitz.csGRAY, fitz.IRect(0, 0, 750, 1125), False)
    pix.clear_with(255)
    page.insert_image(page.rect, pixmap=pix, keep_proportion=False)
    page.insert_text((72, 100), "Kf3 wins", fontsize=12, render_mode=0 if com_letras else 3)
    doc.save(tmp_path / "x.pdf")
    monkeypatch.setattr(so, "carregar", lambda *a: {"obras": [{"id": "obra-1", "idioma": "en"}]})
    monkeypatch.setattr(so, "pdf_da_obra", lambda obra: tmp_path / "x.pdf")


@pytest.mark.parametrize("com_letras,largura,dpi", [(False, 750, 150), (True, 1500, 300)])
def test_a_pagina_sai_no_pixel_da_digitalizacao(tmp_path, monkeypatch, com_letras, largura, dpi):
    """A camada invisível de busca não conta como letra; a letra desenhada pede 300 dpi."""
    _pdf(tmp_path, monkeypatch, com_letras)
    pagina = ra.Pagina.de("livro:obra-1:1")
    cinza, grade, original = ra.imagem_da_pagina(pagina)
    assert pagina.nome == "livro-obra-1-1"
    assert (cinza.shape[1], grade, original) == (largura, dpi, dpi)


def test_a_camada_cai_no_ladrilho_pela_posicao(tmp_path, monkeypatch):
    _pdf(tmp_path, monkeypatch, com_letras=False)
    c = livro.caracteres_da_camada("obra-1", 1)
    assert livro.camada_no_ladrilho(c, 150, 230, 100, 700) == "Kf3 wins"
    assert livro.camada_no_ladrilho(c, 300, 380, 100, 700) == ""


def test_legenda_ao_lado_do_tabuleiro_e_numero_do_capitulo_sao_texto():
    tinta = np.zeros((500, 700), dtype=bool)
    tinta[100:300, 40:240] = True       # o tabuleiro
    tinta[280:300, 280:320] = True      # a legenda, em duas palavras
    tinta[280:300, 345:380] = True
    tinta[120:122, 600:602] = True      # um cisco
    tinta[400:460, 40:70] = True        # o número do capítulo
    linhas = [ra.Linha(1, 50, 70, 40, 640), ra.Linha(2, 100, 300, 40, 602, figura=True),
              ra.Linha(3, 400, 460, 40, 70, figura=True)]
    saida = livro.acertar_linhas(tinta, linhas)
    assert [(x.n, x.figura, x.y0, x.y1, x.x0, x.x1) for x in saida] == [
        (1, False, 50, 70, 40, 640), (2, True, 100, 300, 40, 602), (3, False, 280, 300, 280, 380),
        (4, False, 400, 460, 40, 70)]


def test_titulo_alto_partido_volta_a_uma_linha():
    linhas = [ra.Linha(1, 10, 22, 40, 300), ra.Linha(2, 22, 60, 40, 400), ra.Linha(3, 90, 110, 40, 640),
              ra.Linha(4, 110, 130, 40, 640), ra.Linha(5, 150, 170, 40, 640)]
    saida = livro.acertar_linhas(np.zeros((200, 700), dtype=bool), linhas)
    assert [(x.y0, x.y1) for x in saida] == [(10, 60), (90, 110), (110, 130), (150, 170)]
    assert saida[0].x1 == 400


# ----------------------------------------------------------------------
# O leitor independente
# ----------------------------------------------------------------------

def test_leitor_independente_nao_e_o_ocr(monkeypatch, tmp_path):
    """O ladrilho em que A e B concordam e a camada discorda vira disputa, e nem o OCR do programa nem o Tesseract são
    chamados."""
    import pytesseract

    from core.services.ocr_service import OCRService

    def falha(*_a, **_k):
        raise AssertionError("o leitor independente chamou o OCR")

    for nome in ("image_to_string", "image_to_data", "image_to_boxes"):
        monkeypatch.setattr(pytesseract, nome, falha)
    monkeypatch.setattr(OCRService, "__init__", falha)
    monkeypatch.setattr(ra, "imagem_da_pagina", lambda p: (np.full((100, 700), 255, np.uint8), 150, 150))
    camada = [(50 + 10 * k, 20, c) for k, c in enumerate("Rook")] + [(350 + 10 * k, 20, c) for k, c in enumerate("wius")]
    monkeypatch.setattr(livro, "caracteres_da_camada", lambda obra, pagina: camada)
    lados = [ra.Ladrilho("B7", 1, 40, 300, 0), ra.Ladrilho("B3", 1, 340, 640, 1)]
    resumo = {"pagina": asdict(ra.Pagina.de("livro:obra-1:1")), "linhas": [_linha(1, 10)], "semente": 23,
              "A": [asdict(ra.Ladrilho("A001", 1, 40, 640, 0))], "B": [asdict(x) for x in lados],
              "escalas": {"A": 4, "B": 8}, "folhas": {}}
    for nome, dado in (("ladrilhos", resumo), ("A", {"A001": "Rook wins"}), ("B", {"B7": "Rook", "B3": "wins"})):
        (tmp_path / f"{nome}.json").write_text(json.dumps(dado), encoding="utf-8")
    acordo = ra.gravar_disputas(tmp_path)
    disputas = json.loads((tmp_path / "disputas.json").read_text(encoding="utf-8"))
    assert acordo["discordantes"] == 0 and acordo["contestados_pela_camada"] == 1
    assert [sorted(d["leituras"]) for d in disputas] == [["wins", "wius"]]
    assert set(disputas[0]) == {"id", "imagem", "leituras"}, "a adjudicação não sabe de quem é a leitura"


def test_espaco_e_ladrilho_que_a_camada_nao_leu_nao_contestam():
    lidos = {"B1": "Rook wins", "B2": "Kf3", "B3": "h4"}
    camada = {"B1": "Rookwins", "B2": "", "B3": "h5"}
    sem_espaco = "".join
    assert livro.contestados(lidos, camada, ["B3"], lambda t: sem_espaco(t.split())) == []
    assert livro.contestados(lidos, camada, [], lambda t: sem_espaco(t.split())) == [("B3", "h5")]


# ----------------------------------------------------------------------
# A referência
# ----------------------------------------------------------------------

@pytest.mark.parametrize("antes,depois,palavras,destino", [
    ("the position is sharp-", "er, yet", ("sharper", "sharp"), "inteira"),
    ("an excellent set-", "up. Then", ("set", "up"), "composta"),
    ("the co-", "operation", ("co", "operation", "cooperation"), "duvida"),
    ("the Zzy-", "wox", (), "duvida"),
    ("the f3-", "pawn", ("pawn",), None),
    ("Nimzo-", "Indian", (), None),
    ("no hyphen", "here", (), None),
])
def test_hifen_do_fim_da_linha(antes, depois, palavras, destino):
    assert livro.hifen(antes, depois, _conhece(*palavras)) == destino


def test_duvida_de_hifen_espera_a_decisao():
    linhas = [(4, "they co-"), (5, "operate on the f3-"), (6, "pawn")]
    texto, duvidas = livro.juntar(linhas, _conhece("co", "operate", "cooperate"), {})
    assert [d["id"] for d in duvidas] == ["L004"]
    assert livro.juntar(linhas, _conhece(), {"L004": "inteira"}) == ("they cooperate on the f3-pawn", [])
    assert livro.juntar(linhas, _conhece(), {"L004": "composta"}) == ("they co-operate on the f3-pawn", [])


def test_paragrafos_pela_geometria_e_o_que_nao_e_texto_sai():
    linhas = [_linha(1, 10, x1=300), _linha(2, 40, altura=100, figura=True), _linha(3, 142, coordenada=True),
              _linha(4, 200, x0=60), _linha(5, 225), _linha(6, 250, x1=400), _linha(7, 275), _linha(8, 340),
              _linha(9, 10, x0=700, x1=1300)]
    textos = {1: "Diagram 1 △", 4: "White has a strong at-", 5: "tack and", 6: "wins.", 7: "Black resigned.",
              8: "Far below", 9: "Other column"}
    texto, duvidas = livro.compor(linhas, textos, _conhece("attack"), {})
    assert not duvidas
    assert texto.splitlines() == ["Diagram 1", "White has a strong attack and wins.", "Black resigned.", "Far below",
                                  "Other column"]


def test_lista_e_partida_em_colunas_ficam_uma_por_linha():
    linhas = [_linha(1, 10), _linha(2, 40, x1=400), _linha(3, 70, x1=300), _linha(4, 100), _linha(5, 130, x1=305)]
    textos = {1: "The full line", 2: "goes on:", 3: "1.e4 e5", 4: "• An item that", 5: "hangs"}
    linhas[4]["x0"] = 60
    assert livro.compor(linhas, textos, _conhece(), {})[0].splitlines() == [
        "The full line goes on:", "1.e4 e5", "• An item that hangs"]


def test_corte_dentro_da_palavra_vai_a_uma_sessao(tmp_path, monkeypatch):
    """`FOOTST|EPS`, que A leu inteiro, e `191|1`, que as duas cortaram; o vão largo entre algarismos não pergunta."""
    monkeypatch.setattr(so, "carregar", lambda *a: {"obras": [{"id": "obra-1", "idioma": "en"}]})
    cinza = np.full((200, 700), 255, np.uint8)
    for y, corte in ((25, 306), (50, 306), (75, 330)):
        cinza[y:y + 20, 40:300] = 0
        cinza[y:y + 20, corte:600] = 0
    monkeypatch.setattr(ra, "imagem_da_pagina", lambda p: (cinza, 150, 150))
    monkeypatch.setattr(ra, "sem_moldura", lambda c: c)
    lados = {1: ("FOOTST", "EPS"), 2: ("Londres, 191", "1"), 3: ("c5", "2.c3")}
    _pasta_adjudicada(tmp_path, {n: "" for n in lados})
    r = json.loads((tmp_path / "ladrilhos.json").read_text(encoding="utf-8"))
    r["B"] = [asdict(ra.Ladrilho(f"B{n}{k}", n, 40 + 263 * k, 303 + 300 * k, k)) for n in lados for k in (0, 1)]
    r["A"] = [asdict(ra.Ladrilho("A1", 1, 40, 603, 0))] + [
        asdict(ra.Ladrilho(f"A{n}{k}", n, 40 + 263 * k, 303 + 300 * k, k)) for n in (2, 3) for k in (0, 1)]
    a = {"A1": "FOOTSTEPS", **{f"A{n}{k}": lados[n][k] for n in (2, 3) for k in (0, 1)}}
    b = {f"B{n}{k}": lados[n][k] for n in lados for k in (0, 1)}
    for nome, dado in (("ladrilhos", r), ("A", a), ("B", b)):
        (tmp_path / f"{nome}.json").write_text(json.dumps(dado), encoding="utf-8")
    assert ra.gravar_referencia(tmp_path)["gravada"] is False
    faltam = json.loads((tmp_path / "juncoes.json").read_text(encoding="utf-8"))
    assert [x["leituras"] for x in faltam] == [["FOOTST EPS", "FOOTSTEPS"], ["Londres, 191 1", "Londres, 1911"]]
    (tmp_path / "J.json").write_text(json.dumps({"J001": "FOOTSTEPS", "J002": "Londres, 1911"}), encoding="utf-8")
    assert ra.gravar_referencia(tmp_path)["gravada"] is True
    texto = (tmp_path / "referencia.txt").read_text(encoding="utf-8")
    assert texto.split() == ["FOOTSTEPS", "Londres,", "1911", "c5", "2.c3"]


def test_corte_no_meio_da_letra_tambem_vai():
    linhas = [_linha(1, 10)]
    lados = [ra.Ladrilho("B1", 1, 40, 300, 0), ra.Ladrilho("B2", 1, 300, 640, 1, colado=True)]
    tinta = np.ones((60, 700), dtype=bool)
    for a, b, quantas in (("Rubinstei⟦n|m⟧", "– R", 1), ("Rubin", "stein", 0)):
        assert len(livro.juncoes_em_duvida(tinta, linhas, lados, lados, {"B1": a, "B2": b}, {})) == quantas


def test_reticencia_espacada_e_a_mesma_reticencia():
    linhas = [_linha(1, 10), _linha(2, 40)]
    texto, _d = livro.compor(linhas, {1: "28. . . . ♘a4–c5", 2: "White won. Then 29. ♘e4"}, _conhece(), {})
    assert " ".join(texto.split()) == "28.... ♘a4–c5 White won. Then 29. ♘e4"


def test_marca_do_lado_a_jogar_so_sai_junto_da_figura():
    linhas = [_linha(1, 10), _linha(2, 40), _linha(3, 70, altura=100, figura=True), _linha(4, 150)]
    textos = {1: "with the idea Δ", 2: "Diagram 2 ▼", 4: "▼"}
    assert livro.sem_lado_a_jogar(linhas, textos) == {1: "with the idea Δ", 2: "Diagram 2", 4: ""}


def _pasta_adjudicada(pasta, lidos, disputas=(), **respostas):
    pasta.mkdir(parents=True, exist_ok=True)
    lados = [asdict(ra.Ladrilho(f"B{k}", k, 40, 640, k)) for k in lidos]
    resumo = {"pagina": asdict(ra.Pagina.de("livro:obra-1:1")), "linhas": [_linha(k, 25 * k) for k in lidos],
              "semente": 23, "escalas": {"A": 4, "B": 8}, "A": [dict(x, id=x["id"].replace("B", "A")) for x in lados], "B": lados}
    arquivos = {"ladrilhos": resumo, "A": {f"A{k}": t for k, t in lidos.items()},
                "B": {f"B{k}": t for k, t in lidos.items()}, "disputas": list(disputas),
                "disputas_ladrilhos": {d["id"]: "B1" for d in disputas}, **respostas}
    for nome, dado in arquivos.items():
        (pasta / f"{nome}.json").write_text(json.dumps(dado), encoding="utf-8")


def test_referencia_espera_adjudicacao_hifen_e_teto_de_marcas(tmp_path, monkeypatch):
    monkeypatch.setattr(ra, "imagem_da_pagina", lambda p: (np.full((100, 700), 255, np.uint8), 150, 150))
    monkeypatch.setattr(so, "carregar", lambda *a: {"obras": [{"id": "obra-1", "idioma": "en"}]})
    monkeypatch.setattr(livro, "do_idioma", lambda idioma: _conhece())
    lidos = {1: "They zzy-", 2: "wox " + "word " * 50}
    disputa = [{"id": "D001", "leituras": ["a", "b"]}]
    _pasta_adjudicada(tmp_path / "a", lidos, disputa)
    with pytest.raises(SystemExit):
        ra.gravar_referencia(tmp_path / "a")
    _pasta_adjudicada(tmp_path / "a", lidos, disputa, C={"D001": "They zzy-"})
    r = ra.gravar_referencia(tmp_path / "a")
    assert (r["hifens_em_duvida"], r["gravada"]) == (1, False)
    assert not (tmp_path / "a" / "referencia.txt").exists()
    _pasta_adjudicada(tmp_path / "a", lidos, disputa, C={"D001": "They zzy-"}, H={"L001": "inteira"})
    r = ra.gravar_referencia(tmp_path / "a")
    assert r["gravada"] and (tmp_path / "a" / "referencia.txt").read_text(encoding="utf-8").startswith("They zzywox w")
    _pasta_adjudicada(tmp_path / "b", {1: "one ⟦?⟧ word"})
    r = ra.gravar_referencia(tmp_path / "b")
    assert (r["marcas"], r["gravada"]) == (1, False)


def test_registrar_dev_grava_o_sha_e_para_se_falta_pagina(tmp_path, monkeypatch):
    monkeypatch.setenv("PYBOXEDITOR_REAL_AMPLIADO_DIR", str(tmp_path / "real"))
    paginas = [{"obra": "obra-1", "pagina": n, "referencia_sha256": None} for n in (3, 9, 12)]
    manifesto = tmp_path / "manifesto.json"
    so.gravar({"esquema": so.ESQUEMA, "dev": {"Casa": {"em_uso": 2, "paginas": paginas}}}, manifesto)
    lote = tmp_path / "lote"
    for n in (3, 9):
        with pytest.raises(SystemExit):
            livro.registrar_dev(lote, manifesto)
        (lote / f"livro-obra-1-{n}").mkdir(parents=True)
        (lote / f"livro-obra-1-{n}" / "referencia.txt").write_text(f"page {n}\n", encoding="utf-8", newline="\n")
    shas = livro.registrar_dev(lote, manifesto)
    gravadas = json.loads(manifesto.read_text(encoding="utf-8"))["dev"]["Casa"]["paginas"]
    assert [p["referencia_sha256"] for p in gravadas] == [shas["obra-1-3"], shas["obra-1-9"], None]
    assert "page" not in manifesto.read_text(encoding="utf-8")
    assert livro.sha256(tmp_path / "real" / "referencias" / "obra-1-9.txt") == shas["obra-1-9"]
