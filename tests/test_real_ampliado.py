"""O real ampliado (ME-02c do motor de estrutura, M-86 e M-87): as folhas que as sessões de agente
leem saem da projeção da própria página, sem o OCR; os ladrilhos sem contexto voltam à ordem pela
posição, e a junção colada toma o espaço da linha de A; o acordo se conta por caractere; a
adjudicação e a auditoria cega da verdade não veem a autoria, e a auditoria só tira da verdade com
os canários todos certos; a conta da L-22 trata a marca de dúvida como discordância; e a validação
sorteia as páginas fora das do piloto.

A página dos testes é sintética: retângulos de tinta no lugar das letras, com o vão entre letras
estreito e o entre palavras largo, uma figura e a linha de coordenadas logo abaixo dela.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from scripts.medidas import real_ampliado as ra
from scripts.medidas import sorteio_do_real as so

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


def test_juncao_colada_pela_leitura_de_a():
    # B cortou à força no vão estreito entre "isolated" e "pawns": B não viu o vão, A viu.
    lados = [ra.Ladrilho("B4", 1, 0, 10, 0), ra.Ladrilho("B8", 1, 11, 20, 1, colado=True),
             ra.Ladrilho("B6", 1, 30, 40, 2), ra.Ladrilho("B1", 1, 41, 50, 3, colado=True)]
    leituras = {"B4": "the isolated", "B8": "pawns on", "B6": "dange", "B1": "rous."}
    assert ra.recompor(leituras, lados) == {1: "the isolatedpawns on dangerous."}
    linhas_a = {1: "the isolated pawns on dangerous."}
    assert ra.recompor(leituras, lados, linhas_a) == {1: "the isolated pawns on dangerous."}
    # Sem linha de A para a linha, ou com A lendo junto, fica sem espaço.
    assert ra.recompor(leituras, lados, {2: "outra"}) == {1: "the isolatedpawns on dangerous."}
    assert ra.recompor(leituras, lados, {1: "the isolatedpawns on dange rous."}) == \
        {1: "the isolatedpawns on dange rous."}
    # Os trechos de B seguem a mesma recomposição.
    linha = ra.recompor(leituras, lados, linhas_a)[1]
    for rotulo, s, e in ra.trechos_de_b(leituras, lados, linhas_a)[1]:
        assert linha[s:e] == leituras[rotulo]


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


def _comparacao(sem_espaco=False):
    """Duas linhas de ladrilhos de B: em todos a transcrição e a verdade concordam, menos num."""
    linhas = [["Black", "has", "achieved", "a", "promising", "variety", "of", "the", "gambit.", "He",
               "has", "two", "difficult", "bishops"],
              ["The", "resulting", "pawn", "structure", "is", "favourable", "for", "Black.", "White's",
               "a-pawn", "is", "exposed", "to", "pressure", "25.♕b1", "♕d4+", "26.♔h2", "±"]]
    lados, finais, verdade = [], {}, {}
    for n, palavras in enumerate(linhas, start=1):
        for k, p in enumerate(palavras):
            la = ra.Ladrilho(f"B{100 * n + k}", n, 20 * k, 20 * k + 15, k)
            lados.append(la)
            finais[la.id] = p
        verdade[n] = " ".join(palavras)
    verdade[1] = verdade[1].replace("difficult", "difcult")   # o `.box` sem o `fi` da ligadura
    return ra.comparacao_por_ladrilho(lados, finais, verdade, sem_espaco), verdade


def test_auditoria_cega_com_canarios():
    comparacao, _verdade = _comparacao()
    assert [(c["lida"], c["verdade"]) for c in comparacao if c["lida"] != c["verdade"]] == \
        [("difficult", "difcult")]
    casos, chave = ra.casos_da_auditoria(comparacao, False, semente=7)
    reais = [i for i, k in chave.items() if k["tipo"] == "real"]
    canarios = [i for i, k in chave.items() if k["tipo"] == "canario"]
    assert len(reais) == 1 and len(canarios) == ra.CANARIOS_POR_PAGINA
    # A folha não diz a autoria nem o tipo: só o id e as duas leituras.
    for caso in casos:
        assert set(caso) == {"id", "leituras"} and len(caso["leituras"]) == 2
    por_id = {c["id"]: c for c in casos}
    assert sorted(por_id[reais[0]]["leituras"]) == ["difcult", "difficult"]
    assert por_id[reais[0]]["leituras"][chave[reais[0]]["marcada"] - 1] == "difficult"
    # O canário: uma leitura certa (a marcada) e uma plantada, que a normalização não desfaz.
    for i in canarios:
        certa = por_id[i]["leituras"][chave[i]["marcada"] - 1]
        plantada = por_id[i]["leituras"][2 - chave[i]["marcada"]]
        assert ra.normalizar(certa, False) != ra.normalizar(plantada, False)
    # A ordem sorteada põe a marcada ora em 1, ora em 2.
    assert {k["marcada"] for k in chave.values()} == {1, 2}


def test_portao_dos_canarios():
    comparacao, verdade = _comparacao()
    casos, chave = ra.casos_da_auditoria(comparacao, False, semente=7)
    real = next(i for i, k in chave.items() if k["tipo"] == "real")
    acerta = {i: str(k["marcada"]) for i, k in chave.items()}   # escolhe sempre a marcada
    corrigida, resumo = ra.aplicar_auditoria(comparacao, verdade, chave, acerta, False)
    assert resumo["portao"] and resumo["atribuidos_a_verdade"] == 1
    transcricao = " ".join(c["lida"] for c in comparacao)
    assert ra.contar(corrigida, transcricao)["erros"] == 0
    assert ra.contar(" ".join(verdade.values()), transcricao)["erros"] == 2
    # Um canário errado fecha o portão: nada sai da verdade.
    um_canario = next(i for i, k in chave.items() if k["tipo"] == "canario")
    errado = dict(acerta, **{um_canario: str(3 - chave[um_canario]["marcada"])})
    corrigida, resumo = ra.aplicar_auditoria(comparacao, verdade, chave, errado, False)
    assert not resumo["portao"] and resumo["atribuidos_a_verdade"] == 0
    assert ra.contar(corrigida, transcricao)["erros"] == 2
    # Escolhida a verdade, ou nenhuma, a discordância fica.
    for resposta in (str(3 - chave[real]["marcada"]), "⟦?⟧"):
        corrigida, resumo = ra.aplicar_auditoria(comparacao, verdade, chave, dict(acerta, **{real: resposta}), False)
        assert resumo["portao"] and resumo["atribuidos_a_verdade"] == 0
        assert ra.contar(corrigida, transcricao)["erros"] == 2


def test_auditoria_do_box_sem_espaco():
    comparacao, verdade = _comparacao(sem_espaco=True)
    _casos, chave = ra.casos_da_auditoria(comparacao, True, semente=3)
    acerta = {i: str(k["marcada"]) for i, k in chave.items()}
    corrigida, resumo = ra.aplicar_auditoria(comparacao, verdade, chave, acerta, True)
    assert resumo["atribuidos_a_verdade"] == 1 and " " not in corrigida
    assert ra.contar(corrigida, " ".join(c["lida"] for c in comparacao), sem_espaco=True)["erros"] == 0


def test_validacao_sorteada_fora_do_piloto():
    poucas = set()

    def contar_linhas(spec):
        return 10 if spec in poucas else 40

    escolhidas, resorteadas = ra.paginas_da_validacao(23, contar_linhas)
    assert resorteadas == [] and escolhidas == ra.paginas_da_validacao(23, contar_linhas)[0]
    dvoretsky = [s for s in escolhidas if s.startswith("dvoretsky:")]
    rotuladas = [s for s in escolhidas if s.startswith("rotulada:")]
    assert len(dvoretsky) == 10 and len(rotuladas) == 10 and not set(escolhidas) & set(ra.PAGINAS_DO_PILOTO)
    assert "dvoretsky:312:" not in " ".join(dvoretsky)
    # Nem as da primeira validação, cuja conta já se viu (v2.3).
    assert not {s.split(":")[1] for s in escolhidas} & ra.PAGINAS_DA_PRIMEIRA
    niveis = [s.split(":")[2] for s in dvoretsky]
    assert {n: niveis.count(n) for n in ra.NIVEIS_DA_VALIDACAO} == {"N0": 4, "N1": 3, "N4_150": 3}
    caixas = [s.rsplit(":", 1) for s in rotuladas]
    assert all(c[0][len("rotulada:"):] != ra.ROTULADAS_PROMOVIDAS[0] for c in caixas)
    assert sorted(d for _c, d in caixas) == ["0"] * 5 + ["150"] * 5   # cada uma reamostrada e nítida
    # A página curta dá lugar à seguinte do sorteio, e fica contada.
    poucas.add(dvoretsky[0])
    outras, resorteadas = ra.paginas_da_validacao(23, contar_linhas)
    assert resorteadas == [dvoretsky[0]] and dvoretsky[0] not in outras and len(outras) == 20
    # A família abaixo do n da L-22 traz mais Dvoretsky, de 2 em 2, na ordem do sorteio, até o teto.
    poucas.clear()

    def familias(sinais_por_pagina):
        return lambda spec: {f: (sinais_por_pagina if f == "sinal" else 1000) for f in ra.FAMILIAS}

    com_mais, _r = ra.paginas_da_validacao(23, contar_linhas, familias(14))   # 20 leituras × 14 < 300
    assert com_mais[:10] == dvoretsky and len([s for s in com_mais if s.startswith("dvoretsky:")]) == 12
    no_teto, _r = ra.paginas_da_validacao(23, contar_linhas, familias(0))
    assert len([s for s in no_teto if s.startswith("dvoretsky:")]) == ra.MAXIMO_DO_DVORETSKY
    assert ra.paginas_da_validacao(23, contar_linhas, familias(100))[0] == escolhidas


def test_figurina_como_letra_so_na_convencao_do_box():
    rotulada, dvoretsky = ra.Pagina("rotulada", "x.box"), ra.Pagina("dvoretsky", "175", "N0")
    letras = [((0, 0, 1, 1), "Q"), ((1, 0, 2, 1), "a"), ((2, 0, 3, 1), "4")]
    assert ra.figurina_como_letra(rotulada, letras)
    assert not ra.figurina_como_letra(rotulada, letras + [((3, 0, 4, 1), "♘")])
    assert not ra.figurina_como_letra(dvoretsky, letras)
    # Nessas páginas a figurina lida casa com a letra do rótulo; a peça errada continua erro.
    assert ra.contar("14.Qa4 Nd7", "14.♕a4 ♘d7", como_letra=True)["erros"] == 0
    assert ra.contar("14.Qa4 Nd7", "14.♕a4 ♗d7", como_letra=True)["erros"] == 1
    assert ra.contar("14.Qa4 Nd7", "14.♕a4 ♘d7")["erros"] == 2


def test_ampliacao_ate_600_e_1200_dpi():
    # A página de 150 dpi (e a do N4, na grade de 300): 4× e 8× o pixel, 600 e 1.200 dpi.
    assert ra.escalas(150, 150) == (4, 8) and ra.escalas(150, 300) == (2, 4)
    # A de 134 dpi fica nos 4× (536 dpi); a de 300 dpi para no teto, sem passar de 600 e 1.200.
    assert ra.escalas(134, 300) == pytest.approx((4 * 134 / 300, 8 * 134 / 300))
    assert ra.escalas(300, 300) == (2, 4)
    assert ra.escalas(190, 190) == pytest.approx((600 / 190, 1200 / 190))


def test_rotulada_nitida_e_dpi_sem_metadado():
    nitida = ra.Pagina.de("rotulada:Box/AAGAARD - Practical Chess Defence_pg11.box:0")
    assert nitida.dpi == 0 and nitida.nome.endswith("-nitida")
    assert not ra._reamostra(nitida, 190) and ra._reamostra(ra.Pagina.de("rotulada:x.box"), 190)

    class SemDpi:
        info: dict = {}

    assert ra._dpi_da_rotulada("Box/AAGAARD - Practical Chess Defence_pg11.box", SemDpi()) == 190
    assert ra._dpi_da_rotulada("Box/boxes.box", SemDpi()) == 300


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
    assert p.parse_args(["--auditoria", "validacao/x"]).auditoria == "validacao/x"
    assert p.parse_args(["--validacao"]).validacao is True
    assert p.parse_args([]).semente == 23


def test_auditoria_do_pedaco_que_falta_inteiro_no_box():
    """A Kasparov p33: o `.box` não tem o segundo `0-0`, e o pedaço vazio começa onde começa o seguinte.

    A verdade corrigida saía com os dois trocados, e a conta dava 6 erros onde a leitura estava certa.
    """
    lidas = ["11.0-0", "0-0", "12.Qc2", "Rfb8"]
    comparacao = [{"linha": 1, "ladrilho": f"B{k}", "lida": lida, "verdade": certa, "ini": ini, "fim": fim}
                  for k, (lida, certa, ini, fim) in enumerate(
                      zip(lidas, ["11.0-0", "", "1.Qc2", "Rf"], [0, 6, 6, 11], [6, 6, 11, 13]))]
    chave = {f"V{k}": {"tipo": "real", "ladrilho": f"B{k}", "linha": 1, "marcada": 1} for k in (1, 2, 3)}
    chave["V9"] = {"tipo": "canario", "ladrilho": "B0", "linha": 1, "marcada": 1}
    corrigida, resumo = ra.aplicar_auditoria(comparacao, {1: "11.0-01.Qc2Rf"}, chave, dict.fromkeys(chave, "1"), True)
    assert resumo["atribuidos_a_verdade"] == 3
    assert corrigida == "".join(lidas)


def _pagina_com_moldura(fechada):
    """Dez linhas de quatro "palavras" (blocos de "letras"), a sexta dentro de uma moldura."""
    cinza = np.full((1000, 900), 255, dtype=np.uint8)
    palavras = []
    for n in range(10):
        y = 60 + 90 * n
        for p in range(4):
            x = 160 + 130 * p + 25 * (n % 4)      # desalinhadas: alinhadas, seriam duas colunas
            for letra in range(4):
                cinza[y:y + 36, x + 20 * letra:x + 20 * letra + 14] = 0
            palavras.append((y, x))
    y0, y1 = 60 + 90 * 5 - 14, 60 + 90 * 5 + 50
    cinza[y0:y0 + 3, 130:780] = 0
    cinza[y1:y1 + 3, 130:780] = 0
    if fechada:
        cinza[y0:y1, 130:133] = 0
        cinza[y0:y1, 777:780] = 0
    else:                                   # os cantos soltos da página degradada
        cinza[y0 + 8:y1 - 6, 116:122] = 0
        cinza[y0 + 8:y0 + 24, 790:794] = 0
    return cinza, palavras


@pytest.mark.parametrize("fechada", [True, False])
def test_a_moldura_sai_e_o_texto_fica(fechada):
    """O nome da partida numa moldura (Dvoretsky p210): o fio tapava os vãos e o corte caía numa letra."""
    cinza, palavras = _pagina_com_moldura(fechada)
    limpa = ra.sem_moldura(cinza)
    so_texto = np.full_like(cinza, 255)
    for y, x in palavras:
        for letra in range(4):
            so_texto[y:y + 36, x + 20 * letra:x + 20 * letra + 14] = 0
    assert (limpa == so_texto).all()
    tinta = ra.tinta_da_pagina(limpa)
    linhas = ra.linhas_da_pagina(tinta)
    assert len(linhas) == 10
    _a, lados_b = ra.ladrilhos(tinta, linhas, 1, 1, semente=1)
    assert not any(la.colado for la in lados_b)


def test_sem_moldura_a_pagina_nao_muda(pagina_sintetica):
    cinza, _palavras = _pagina_com_moldura(True)
    cinza[60 + 90 * 5 - 14:60 + 90 * 5 + 60] = 255
    assert ra.sem_moldura(cinza) is cinza


def test_o_quadro_do_diagrama_nao_e_moldura():
    cinza, _palavras = _pagina_com_moldura(False)
    cinza[500:900, 100:800] = 255
    for a, b in ((500, 503), (897, 900)):
        cinza[a:b, 100:800] = 0
    cinza[500:900, 100:103] = 0
    cinza[500:900, 797:800] = 0
    assert not ra.moldura_da_pagina(ra.tinta_da_pagina(cinza))[500:900].any()


def test_promover_recusa_o_livro_de_regua(tmp_path, monkeypatch):
    """A quarentena pode ser mais velha que a recusa: o recorte com o SHA de livro de régua no nome não
    entra na base, e fica onde está mesmo com `apagar`; o de outro livro, e o sem origem, entram."""
    import cv2

    from core import coleta
    from core.learner import CharacterLearner

    regua, outro = "ab" * 32, "cd" * 32
    manifesto = tmp_path / "recusados.json"
    manifesto.write_text(json.dumps({"livros": [{"sha256": regua.upper(), "regua": "real ampliado"}]}), encoding="utf-8")
    monkeypatch.setenv("PYBOXEDITOR_PROVENIENCIA", str(manifesto))
    quarentena = tmp_path / "revisao" / "lower_a"
    quarentena.mkdir(parents=True)
    nomes = [f"c050_p0001_o{regua[:16]}_00000001.png", f"c050_p0001_o{outro[:16]}_00000002.png",
             "c050_p0001_00000003.png"]
    for k, nome in enumerate(nomes):
        imagem = np.full((20, 20), 200, np.uint8)
        imagem[4:12, 4 + 2 * k:10 + 2 * k] = 0
        cv2.imwrite(str(quarentena / nome), imagem)
    base = tmp_path / "base"
    r = coleta.promover(str(tmp_path / "revisao"), learner=CharacterLearner(data_dir=str(base)), apagar=True)
    assert (r.aprendidos, r.de_regua) == (2, 1)
    assert [p.name for p in quarentena.iterdir()] == [nomes[0]]
    assert not any(regua[:16] in p.name for p in base.rglob("*.png"))


def test_pasta_dos_livros_reapontada_pela_suite(monkeypatch):
    from config.paths import pasta_dos_livros, projeto_dir

    assert pasta_dos_livros() == Path(os.environ["PYBOXEDITOR_LIVROS_DIR"])
    monkeypatch.delenv("PYBOXEDITOR_LIVROS_DIR")
    assert pasta_dos_livros() == projeto_dir() / "PDF"


# ----------------------------------------------------------------------
# As obras e o sorteio (passo 3 da ME-02c)
# ----------------------------------------------------------------------

def _obra(nome: str, familia: str, miolo, estrato="regua", fora=()):
    return {"id": nome, "familia": familia, "estrato": estrato, "miolo": list(miolo), "fora": list(fora),
            "arquivos": [nome * 4]}


def _manifesto_de_prova() -> dict:
    return {"esquema": so.ESQUEMA, "semente": 24, "dev": None, "teste": None,
            "obras": [_obra("a", "X", (10, 200), fora=(30,)), _obra("b", "X", (5, 150)), _obra("c", "Y", (1, 400)),
                      _obra("d", "Z", (1, 90), estrato="parcialmente_visto", fora=(4, 8))]}


def test_sorteio_reproduzivel():
    """O `dev` sai da semente e das regras: o mesmo a cada vez, no miolo, sem as páginas de fora nem as sem texto."""
    m = _manifesto_de_prova()
    def serve(p):
        return p[1] % 3 != 0

    dev = so.sortear_dev(m, serve)
    assert dev == so.sortear_dev(m, serve) != so.sortear_dev({**m, "semente": 25}, serve)
    assert {k: (len(g["paginas"]), g["em_uso"]) for k, g in dev.items()} == {"X": (5, 3), "Y": (5, 3), "Z": (2, 2)}
    obras = {o["id"]: o for o in m["obras"]}
    for grupo in dev.values():
        for x in grupo["paginas"]:
            assert x["pagina"] in so.candidatas(obras[x["obra"]]) and x["pagina"] % 3 and x["referencia_sha256"] is None
    # Em rodízio: as três em uso da família de duas obras não são de uma só.
    assert {x["obra"] for x in dev["X"]["paginas"][:2]} == {"a", "b"}
    assert sum(g["resorteadas"] for g in dev.values()) > 0
    with pytest.raises(SystemExit):
        so.sortear_dev(m, lambda p: False)


def test_teste_pelo_hmac_a_20_paginas_do_dev():
    """O `teste` sai do sal, longe do `dev` inteiro (com a reserva); o git só leva a contagem e o HMAC."""
    m = _manifesto_de_prova()
    with pytest.raises(SystemExit):
        so.sortear_teste(m, b"sal", lambda p: True)
    m["dev"] = so.sortear_dev(m, lambda p: True)
    teste = so.sortear_teste(m, b"sal", lambda p: True)
    assert teste == so.sortear_teste(m, b"sal", lambda p: True) != so.sortear_teste(m, b"outro", lambda p: True)
    assert {k: len(v) for k, v in teste.items()} == {"X": 5, "Y": 5}  # o parcialmente visto não entra
    do_dev = [(x["obra"], x["pagina"]) for g in m["dev"].values() for x in g["paginas"]]
    for obra, p in [x for v in teste.values() for x in v]:
        assert all(abs(p - q) >= so.DISTANCIA for o, q in do_dev if o == obra)
    c = so.compromisso(teste, b"sal")
    assert set(c) == {"familias", "por_familia", "em_uso", "hmac"} and len(c["hmac"]) == 64
    assert c["hmac"] != so.compromisso(teste, b"outro")["hmac"]


def test_o_teste_sorteado_nao_aparece_e_nao_se_refaz(tmp_path, monkeypatch, capsys):
    """O `--sortear-teste` só mostra a contagem e o HMAC; rodado de novo, confere a lista em vez de trocá-la."""
    monkeypatch.setenv("PYBOXEDITOR_TRANCADO_DIR", str(tmp_path / "trancado"))
    monkeypatch.setattr(so, "tem_texto_corrido", lambda manifesto: lambda p: True)
    caminho = tmp_path / "manifesto.json"
    so.gravar(_manifesto_de_prova(), caminho)
    dev = so.comando_dev(caminho)
    with pytest.raises(SystemExit):
        so.comando_dev(caminho)
    primeiro = so.comando_teste(caminho)
    assert so.comando_teste(caminho) == primeiro == so.carregar(caminho)["teste"]
    assert so.carregar(caminho)["dev"] == dev and "obra" not in json.dumps(primeiro)
    assert (tmp_path / "trancado" / "real_ampliado.sal").is_file() and capsys.readouterr().out == ""
    (tmp_path / "trancado" / "real_ampliado.sal").write_text("00" * 32, encoding="utf-8")
    with pytest.raises(SystemExit):
        so.comando_teste(caminho)
    # Sem o sal, com a lista já comprometida, não se gera outro.
    (tmp_path / "trancado" / "real_ampliado.sal").unlink()
    with pytest.raises(SystemExit):
        so.comando_teste(caminho)


def test_pdf_de_outro_sha_e_ausente(tmp_path):
    from core.coleta import sha256_do_arquivo

    (tmp_path / "livro").mkdir()
    pdf = tmp_path / "livro" / "a.pdf"
    pdf.write_bytes(b"%PDF-1.4 uma edicao")
    sha = sha256_do_arquivo(str(pdf))
    assert so.pdf_da_obra({"arquivos": [sha, "outra"]}, tmp_path) == pdf
    assert so.pdf_da_obra({"arquivos": ["0" * 64, sha]}, tmp_path) is None
    assert so.pdf_da_obra({"arquivos": [sha]}, tmp_path / "nao_ha") is None


def test_linha_cheia_nao_conta_a_sombra_da_borda():
    from PIL import ImageDraw, ImageFont

    img = Image.new("L", (900, 1200), 255)
    desenho = ImageDraw.Draw(img)
    fonte = ImageFont.load_default(26)
    for k in range(13):
        desenho.text((120, 80 + 45 * k), "White wins the pawn ending with", fill=0, font=fonte)
    cheias = so.linhas_cheias(np.asarray(img))
    for k in range(8):  # um cisco por linha, na borda
        desenho.rectangle((60, 750 + 45 * k, 66, 770 + 45 * k), fill=0)
    assert cheias == 13 == so.linhas_cheias(np.asarray(img))
    assert so.linhas_cheias(np.full((400, 300), 255, np.uint8)) == 0


def test_toda_a_obra_recusada():
    """Todo arquivo de toda obra do manifesto está recusado inteiro: nada dele entra mais na base."""
    from config.paths import manifesto_de_proveniencia
    from core.coleta import livros_recusados

    recusados = livros_recusados(str(manifesto_de_proveniencia()))
    m = so.carregar()
    assert not [sha for o in m["obras"] for sha in o["arquivos"] if sha not in recusados]
    da_regua = [o for o in m["obras"] if o["estrato"] == "regua"]
    assert len(da_regua) >= 4 and len(so.grupos(m)) >= 2
    for o in m["obras"]:
        assert all(len(s) == 64 for s in o["arquivos"]) and o["idioma"] in ("en", "pt")
        assert o["elegibilidade"]["examinadas"] >= 10
        assert (o["elegibilidade"]["vistas"] == 0) == (o["estrato"] == "regua"), o["id"]


def test_sem_texto_de_livro_no_repositorio():
    """No git, só o manifesto e os números do `dev`: sem referência nem leitura, e do `teste` nada além da
    contagem e do HMAC."""
    pasta = so.MANIFESTO.parent
    assert {p.name for p in pasta.iterdir()} <= {"manifesto.json", "dev_producao.json", "dev_recusado.json"}
    for arquivo in pasta.glob("dev_*.json"):
        r = json.loads(arquivo.read_text(encoding="utf-8"))
        assert "textos" not in r
        assert all(len(lado) <= 3 for g in ("regua", "descritivo") for par, _n in r[g]["pares_mais_frequentes"]
                   for lado in par.split("→", 1))
    m = so.carregar()
    assert m["consultas_ao_teste"] == 0 and m["m"] == 6
    assert set(m["teste"] or {}) <= {"familias", "por_familia", "em_uso", "hmac"}
    for grupo in (m["dev"] or {}).values():
        for x in grupo["paginas"]:
            assert set(x) == {"obra", "pagina", "referencia_sha256"}
            assert x["referencia_sha256"] is None or len(x["referencia_sha256"]) == 64
