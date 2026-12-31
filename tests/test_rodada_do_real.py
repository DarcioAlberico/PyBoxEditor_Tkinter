"""A leitura de produção do `dev` do real ampliado (ME-02c, passo 5; M-86, L-22 e L-23 (b)): o manifesto
derivado só aceita a referência e o PDF do SHA escrito; a conta junta as grafias de um mesmo sinal; a
regra por família e o tamanho seguem as fórmulas da spec; e o livro parcialmente visto fica fora delas.
"""
from __future__ import annotations

import json

import pytest

from scripts.medidas import rodada_do_real as rr
from scripts.medidas.pagina_do_livro import sha256


def _manifesto(tmp_path, texto="1.♘f3 d5\n"):
    referencias = tmp_path / "referencias"
    referencias.mkdir(exist_ok=True)
    paginas = {}
    for obra, numeros in (("a", (30, 12)), ("b", (7,)), ("c", (5,))):
        for n in numeros:
            arquivo = referencias / f"{obra}-{n}.txt"
            arquivo.write_text(texto, encoding="utf-8", newline="\n")
            paginas.setdefault(obra, []).append({"obra": obra, "pagina": n, "referencia_sha256": sha256(arquivo)})
    reserva = {"obra": "a", "pagina": 99, "referencia_sha256": None}
    obras = [{"id": i, "livro": i.upper(), "idioma": idioma, "familia": f, "estrato": e, "arquivos": [i * 64, "x"]}
             for i, idioma, f, e in (("a", "en", "F1", "regua"), ("b", "en", "F2", "regua"),
                                     ("c", "pt", "F3", "descritivo"))]
    return {"obras": obras, "dev": {
        "F1": {"em_uso": 2, "paginas": paginas["a"] + [reserva]}, "F2": {"em_uso": 1, "paginas": paginas["b"]},
        "F3": {"em_uso": 1, "paginas": paginas["c"]}}}, referencias


def test_manifesto_derivado_da_rodada(tmp_path):
    from core.rodada import paginas_do_manifesto

    manifesto, referencias = _manifesto(tmp_path)
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF")
    derivado = rr.manifesto_derivado(manifesto, {"a" * 64: pdf}, referencias)
    caminho = tmp_path / "derivado.json"
    caminho.write_text(json.dumps(derivado), encoding="utf-8")
    paginas = paginas_do_manifesto(caminho)
    # A página em reserva não entra, e a página 12 do livro é o índice 11.
    assert [(p["id"], p["page_index"] - p["page_index_base"]) for p in paginas] == [
        ("a-12", 11), ("a-30", 29), ("b-7", 6), ("c-5", 4)]
    assert paginas[0]["pdf"] == pdf.resolve() and not paginas[2]["pdf"].exists()
    assert {d["split"] for d in derivado["documents"]} == {"holdout"}
    assert {d["metadata"]["divisao"] for d in derivado["documents"]} == {"dev"}


def test_referencia_de_outro_sha_para(tmp_path):
    manifesto, referencias = _manifesto(tmp_path)
    (referencias / "b-7.txt").write_text("outra", encoding="utf-8")
    with pytest.raises(SystemExit, match="b-7"):
        rr.manifesto_derivado(manifesto, {}, referencias)
    (referencias / "b-7.txt").unlink()
    with pytest.raises(SystemExit, match="b-7"):
        rr.manifesto_derivado(manifesto, {}, referencias)


def test_grafias_de_um_mesmo_sinal_nao_sao_erro():
    m = rr.medir_pagina("12.♘f3† △ and 0-0 said¹⁹", "12.♘f3+ Δ and O-O said19")
    assert m["erros"] == 0 and m["total"]["erros"] == 0 and m["lances"]["erros"] == 0


def test_reticencia_espacada_nao_e_erro():
    m = rr.medir_pagina("28....♘a4-c5 and ...♘xe3", "28. . . .♘a4-c5 and . . .♘xe3")
    assert m["erros"] == 0 and m["por_familia"]["espaço"]["erros"] == 0 and m["lances"]["erros"] == 0


def test_lance_inexato_e_a_mais():
    r = rr.lances_inexatos("1.♘f3 d5 2.♗g5!?", "1.♘f3 d5 2.♗g5!")
    assert r == {"n": 3, "erros": 1, "a_mais": 0}
    assert rr.lances_inexatos("1.♘f3 d5", "1.♘f3 d5 2.♗g5")["a_mais"] == 1
    assert rr.lances_inexatos("1.♘f3 d5", "")["erros"] == 2


def test_regra_por_familia_compara_com_um_decimo():
    familias = {f: {"caracteres": 1000, "erros": 0} for f in rr.VALIDACAO_DA_L22}
    familias["letra"] = {"caracteres": 1000, "erros": 6}      # o limite da transcrição é 0,55 a cada 1.000
    familias["algarismo"] = {"caracteres": 1000, "erros": 12}  # e o do algarismo, 1,26
    r = rr.regra_por_familia([{"por_familia": familias}])
    assert r["letra"]["limite_da_transcricao_por_mil"] == 0.55 and r["letra"]["passa"]
    assert r["algarismo"]["limite_da_transcricao_por_mil"] == 1.26 and not r["algarismo"]["passa"]
    assert not r["caixa"]["passa"]


def test_tamanho_e_efeito_de_desenho():
    iguais = [{"n": 100, "erros": 10}] * 3
    assert rr.efeito_de_desenho(iguais) == 1.0
    assert rr.efeito_de_desenho([{"n": 100, "erros": 0}, {"n": 100, "erros": 20}]) == 20.0
    t = rr.tamanho(iguais, 3)
    assert t["hoje"] == {"erros": 30.0, "mde": 19.2, "mde_relativo": 0.639, "basta": False}
    assert t["no_maximo"]["erros"] == 50.0
    assert rr.tamanho([{"n": 900, "erros": 90}] * 2, 3)["hoje"]["basta"]


def test_troca_de_sinal_enumerada():
    assert rr.troca_de_sinal([1, 1, 1, 1, 1, 1]) == 2 / 64
    assert rr.troca_de_sinal([1, -1]) == 1.0


def test_livro_parcialmente_visto_fora_da_regra(tmp_path):
    manifesto, _referencias = _manifesto(tmp_path)
    boa, ruim = rr.medir_pagina("1.♘f3 word", "1.♘f3 word"), rr.medir_pagina("1.♘f3 palavra", "xxx")
    r = rr.resumir({"a-12": boa, "a-30": boa, "b-7": boa, "c-5": ruim}, manifesto)
    assert r["regua"]["total"]["erros"] == 0 and r["descritivo"]["total"]["erros"] > 0
    assert all(f["erros"] == 0 for f in r["regra_por_familia"].values())
    assert r["tamanho"]["ME-14"]["erros"] == 0
