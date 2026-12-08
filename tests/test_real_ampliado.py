"""O real ampliado (ME-02c do motor de estrutura, M-86 e M-87): as folhas que as sessões de agente
leem saem da projeção da própria página, sem o OCR; os ladrilhos sem contexto voltam à ordem pela
posição; o acordo se conta por caractere; a adjudicação não vê a autoria; e a conta da L-22 trata a
marca de dúvida como discordância.

A página dos testes é sintética: retângulos de tinta no lugar das letras, com o vão entre letras
estreito e o entre palavras largo, uma figura e a linha de coordenadas logo abaixo dela.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pytest

from scripts.medidas import real_ampliado as ra

ALTURA = 20
LETRA, ENTRE_LETRAS, ENTRE_PALAVRAS = 8, 2, 12


def _pagina_sintetica():
    """A página em cinza e, por linha de texto, as palavras com a extensão de cada uma."""
    cinza = np.full((760, 700), 255, dtype=np.uint8)
    palavras = {}
    rng = np.random.default_rng(5)

    def linha(y, x0, largura):
        x, lista = x0, []
        while x + 6 * LETRA < x0 + largura:
            n = int(rng.integers(2, 7))
            inicio = x
            for _ in range(n):
                cinza[y:y + ALTURA, x:x + LETRA] = 0
                x += LETRA + ENTRE_LETRAS
            lista.append((inicio, x - ENTRE_LETRAS))
            x += ENTRE_PALAVRAS - ENTRE_LETRAS
        return lista

    ys = [20 + 35 * k for k in range(10)]
    for y in ys:
        palavras[y] = linha(y, 40, 600)
    # A figura (o tabuleiro) e a linha de coordenadas colada embaixo, dentro da largura dela.
    cinza[400:520, 100:300] = 0
    for k in range(8):
        cinza[524:536, 110 + 23 * k:118 + 23 * k] = 0
    for y in (580, 615, 650):
        palavras[y] = linha(y, 40, 600)
    return cinza, palavras


@pytest.fixture
def pagina_sintetica(monkeypatch):
    cinza, palavras = _pagina_sintetica()
    monkeypatch.setattr(ra, "imagem_da_pagina", lambda pagina: (cinza, 150, 150))
    return cinza, palavras


def _leituras(lados, linhas, palavras):
    """A leitura perfeita de cada ladrilho: o nome das palavras que caem nele."""
    por_n = {ln.n: ln for ln in linhas}
    saida = {}
    for la in lados:
        ln = por_n[la.linha]
        nomes = [f"w{ln.y0}x{a}" for a, b in palavras[ln.y0] if a >= la.x0 and b <= la.x1]
        saida[la.id] = " ".join(nomes)
    return saida


def _linhas_certas(linhas, palavras):
    return {ln.n: " ".join(f"w{ln.y0}x{a}" for a, _b in palavras[ln.y0]) for ln in linhas if ln.de_texto}


def test_faixas_sem_segmentacao_do_ocr(pagina_sintetica, monkeypatch, tmp_path):
    def falha(*_a, **_k):
        raise AssertionError("o real ampliado não pode chamar o OCR")

    monkeypatch.setattr("core.livro.extrair", falha)
    monkeypatch.setattr("core.services.ocr_service.OCRService", falha)
    resumo = ra.faixas(ra.Pagina("rotulada", "sintetica.box"), tmp_path, 22)

    linhas = [ra.Linha(**x) for x in resumo["linhas"]]
    assert sum(ln.de_texto for ln in linhas) == 13
    assert [ln.figura for ln in linhas].count(True) == 1
    assert [ln.coordenada for ln in linhas].count(True) == 1
    assert (tmp_path / "A" / "A_01.png").exists() and (tmp_path / "B" / "B_01.png").exists()
    assert len(resumo["folhas"]["A8"]) == 13
    # O ladrilhos.json guarda só a geometria: nenhuma leitura.
    gravado = json.loads((tmp_path / "ladrilhos.json").read_text(encoding="utf-8"))
    assert set(gravado["A"][0]) == {"id", "linha", "x0", "x1", "ordem", "colado"}


def test_coordenadas_so_abaixo_da_figura():
    tinta = np.zeros((400, 400), dtype=bool)
    for y in (20, 50, 80):
        tinta[y:y + ALTURA, 20:380] = True
    tinta[130:142, 120:280] = True   # o título acima do quadro, estreito e colado nele
    tinta[146:266, 100:300] = True   # a figura
    tinta[270:282, 110:290] = True   # as coordenadas
    tinta[320:340, 20:380] = True
    linhas = ra.linhas_da_pagina(tinta)
    figura = next(ln for ln in linhas if ln.figura)
    acima = next(ln for ln in linhas if ln.y1 <= figura.y0 and ln.y0 >= 130)
    abaixo = next(ln for ln in linhas if ln.y0 >= figura.y1 and ln.y1 <= 290)
    assert abaixo.coordenada and not acima.coordenada


def test_ladrilhos_sem_contexto_recompostos(pagina_sintetica):
    cinza, palavras = pagina_sintetica
    tinta = ra.tinta_da_pagina(cinza)
    linhas = ra.linhas_da_pagina(tinta)
    lados_a, lados_b = ra.ladrilhos(tinta, linhas, 4, 8, semente=22)
    cheia = float(np.percentile([ln.x1 - ln.x0 for ln in linhas if ln.de_texto], 90))
    assert all(la.x1 - la.x0 <= cheia / 4 for la in lados_b)
    assert len(lados_b) > len(lados_a)
    # O rótulo de B não diz a ordem de leitura.
    numeros = [int(la.id[1:]) for la in lados_b]
    assert numeros != sorted(numeros)
    # O corte só no vão entre palavras: nenhum ladrilho parte uma palavra.
    por_n = {ln.n: ln for ln in linhas}
    for la in lados_a + lados_b:
        for a, b in palavras[por_n[la.linha].y0]:
            assert b <= la.x0 or a >= la.x1 or (a >= la.x0 and b <= la.x1)
    # Lidos embaralhados, voltam à linha em ordem.
    leituras = _leituras(lados_b, linhas, palavras)
    embaralhadas = dict(sorted(leituras.items(), key=lambda kv: kv[0]))
    assert ra.recompor(embaralhadas, lados_b) == _linhas_certas(linhas, palavras)
    assert ra.recompor(_leituras(lados_a, linhas, palavras), lados_a) == _linhas_certas(linhas, palavras)


def test_ladrilho_colado_junta_sem_espaco():
    lados = [ra.Ladrilho("B7", 1, 0, 10, 0), ra.Ladrilho("B3", 1, 12, 20, 1, colado=True),
             ra.Ladrilho("B5", 1, 30, 40, 2)]
    assert ra.recompor({"B7": "danger", "B3": "ous,", "B5": "since"}, lados) == {1: "dangerous, since"}
    trechos = ra.trechos_de_b({"B7": "danger", "B3": "ous,", "B5": "since"}, lados)[1]
    assert [(s, e) for _r, s, e in trechos] == [(0, 6), (6, 10), (11, 16)]


def test_linha_apertada_corta_no_vao_mais_largo():
    tinta = np.zeros((40, 400), dtype=bool)
    x = 0
    for k in range(30):   # trinta letras sem vão de palavra; o 15º vão, um pouco mais largo
        tinta[10:30, x:x + 8] = True
        x += 8 + (3 if k == 14 else 2)
    linha = ra.Linha(1, 10, 30, 0, x)
    pedacos = ra.cortes_da_linha(tinta, linha, 100, 150)
    assert len(pedacos) > 1
    for x0, x1, _colado in pedacos:
        assert not (tinta[10:30, x0].any() and tinta[10:30, x0 - 1].any())   # nunca no meio da letra
    assert pedacos[0][1] == 8 * 15 + 2 * 14 + 1   # no meio do vão mais largo
    assert all(colado for _x0, _x1, colado in pedacos[1:])   # 3 px < 0,2 × 20: junta sem espaço


def test_acordo_por_caractere():
    lados = [ra.Ladrilho("B9", 1, 0, 10, 0), ra.Ladrilho("B2", 1, 12, 20, 1)]
    lista, acordo = ra.disputas({1: "abc dxf"}, {"B9": "abc", "B2": "def"}, lados, semente=1)
    assert acordo["caracteres"] == 7 and acordo["discordantes"] == 1
    assert acordo["ladrilhos_em_disputa"] == 1 and acordo["ladrilhos"] == 2
    assert lista[0]["ladrilho"] == "B2" and sorted(lista[0]["leituras"]) == ["def", "dxf"]


def test_adjudicacao_cega_a_autoria(pagina_sintetica, tmp_path):
    cinza, palavras = pagina_sintetica
    resumo = ra.faixas(ra.Pagina("rotulada", "sintetica.box"), tmp_path, 22)
    linhas = [ra.Linha(**x) for x in resumo["linhas"]]
    lados_a = [ra.Ladrilho(**x) for x in resumo["A"]]
    lados_b = [ra.Ladrilho(**x) for x in resumo["B"]]
    leituras_a = _leituras(lados_a, linhas, palavras)
    leituras_b = _leituras(lados_b, linhas, palavras)
    # B erra uma letra em cada ladrilho de número par.
    for la in lados_b:
        if int(la.id[1:]) % 2 == 0 and leituras_b[la.id]:
            leituras_b[la.id] = "B-errou " + leituras_b[la.id]
    (tmp_path / "A.json").write_text(json.dumps(leituras_a), encoding="utf-8")
    (tmp_path / "B.json").write_text(json.dumps(leituras_b), encoding="utf-8")

    ra.gravar_disputas(tmp_path)
    gravadas = json.loads((tmp_path / "disputas.json").read_text(encoding="utf-8"))
    assert gravadas, "o teste precisa de disputas"
    for d in gravadas:
        assert set(d) == {"id", "imagem", "leituras"}
        assert (tmp_path / d["imagem"]).exists()
    # A ordem das leituras é sorteada: a de B vem às vezes primeiro, às vezes depois.
    primeiro_b = [d["leituras"][0].startswith("B-errou") for d in gravadas]
    assert any(primeiro_b) and not all(primeiro_b)
    # A falta de decisão vira marca de dúvida.
    ladrilho_de = json.loads((tmp_path / "disputas_ladrilhos.json").read_text(encoding="utf-8"))
    disp = [{"id": d["id"], "ladrilho": ladrilho_de[d["id"]]} for d in gravadas]
    final = ra.adjudicada(leituras_b, lados_b, disp, {})
    assert sum(t.count("⟦?⟧") for t in final.values()) == len(gravadas)


def test_marca_de_duvida_conta_como_discordancia():
    assert ra.contar("abc", "abc")["erros"] == 0
    m = ra.contar("abc", "a⟦b|c⟧c")
    assert m["erros"] == 1 and m["marcas"] == 1
    assert ra.contar("abc", "a⟦?⟧c")["erros"] == 1


def test_familias_caixa_e_espaco():
    m = ra.contar("Abc d", "abcd")
    assert m["por_familia"]["caixa"]["erros"] == 1
    assert m["por_familia"]["espaço"]["erros"] == 1
    assert ra.contar("Ab c", "Abc", sem_espaco=True)["erros"] == 0


def test_equivalencias_so_na_conta():
    assert ra.contar("0-0 3.h4 △ ♔e1 +–", "O-O 3.h4 Δ ♚e1 +-")["erros"] == 0
    assert ra.contar("a3∓", "a3-/+")["erros"] == 0
    assert ra.contar("♔e1", "♕e1")["por_familia"]["figurina"]["erros"] == 1


def test_releitura_pede_figurina_e_sinal(tmp_path):
    assert ra.pede_releitura("8.♔g2 ♔f6")
    assert ra.pede_releitura("13.c5!") and ra.pede_releitura("a3–+") and ra.pede_releitura("Δ 3.h4")
    assert not ra.pede_releitura("The queenside barrier is erected, and")


def test_pasta_reapontada_pela_suite(monkeypatch):
    from config.paths import data_dir, pasta_do_real_ampliado
    from tests.conftest import PASTA_DE_DADOS_DA_SUITE

    pasta = pasta_do_real_ampliado()
    assert pasta == Path(os.environ["PYBOXEDITOR_REAL_AMPLIADO_DIR"])
    assert Path(os.path.realpath(pasta)).is_relative_to(Path(PASTA_DE_DADOS_DA_SUITE))
    monkeypatch.delenv("PYBOXEDITOR_REAL_AMPLIADO_DIR")
    assert pasta_do_real_ampliado() == data_dir() / "real_ampliado"


def test_parser_tem_os_passos():
    p = ra.construir_parser()
    assert p.parse_args(["--releitura", "piloto/x"]).releitura == "piloto/x"
    assert p.parse_args(["--disputas", "piloto/x"]).disputas == "piloto/x"
    assert p.parse_args(["--validar", "piloto/x"]).validar == "piloto/x"
    assert p.parse_args([]).semente == 22
