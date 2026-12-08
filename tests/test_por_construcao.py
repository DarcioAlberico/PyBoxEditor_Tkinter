"""O corpus por construção (ME-02a do motor de estrutura: M-03, M-09, M-26, M-69).

As páginas sintéticas são montadas aqui, em `tmp_path` ou em memória, só com `insert_font` e
`insert_text`, com a `SkakNew-Figurine` e a `NotoSansSymbols2` do repositório: nenhum livro.
"""

import json
import os
from dataclasses import fields
from types import SimpleNamespace

import fitz
import numpy as np
import pytest

from config.paths import recurso
from core import coleta
from core import por_construcao as pc


def _pagina_de_figurina(doc=None):
    """`12.♘f3 ±` com a peça e o símbolo na SkakNew, e `The ♘c5 is good` com a peça na Noto."""
    doc = doc or fitz.open()
    page = doc.new_page(width=300, height=200)
    page.insert_font(fontname="skak", fontfile=str(recurso("fonts/SkakNew-Figurine.otf")))
    page.insert_font(fontname="noto", fontfile=str(recurso("assets/fonts/NotoSansSymbols2-Regular.ttf")))
    x = 20.0
    for texto, fonte in (("12.", "helv"), ("N", "skak"), ("f3 ", "helv"), ("c", "skak")):
        page.insert_text((x, 40), texto, fontname=fonte, fontsize=11)
        x += fitz.get_text_length(texto, fontname="helv", fontsize=11) if fonte == "helv" else 9
    page.insert_text((20, 80), "The ", fontname="helv", fontsize=11)
    page.insert_text((44, 80), "\u2658", fontname="noto", fontsize=11)
    page.insert_text((56, 80), "c5 is good", fontname="helv", fontsize=11)
    return doc, page


def test_rotulo_vem_do_mapa():
    """O glifo da fonte de figurina vale o que o mapa dela diz, e não a letra da tecla (M-03)."""
    _doc, page = _pagina_de_figurina()
    verdade = pc.verdade_da_pagina(page)
    assert verdade.fora is None
    textos = [ln.texto for ln in verdade.linhas]
    assert textos == ["12.♘f3 ±", "The ♘c5 is good"]
    # O `N` e o `c` da SkakNew são o cavalo e o `±`; o `c` da Helvetica segue `c`.
    assert [g.texto for g in verdade.linhas[0].glifos] == ["1", "2", ".", "♘", "f", "3", "±"]
    assert [g.texto for g in verdade.linhas[1].glifos][3:5] == ["♘", "c"]
    # As caixas estão em pixels a 300 dpi: a primeira linha começa perto de x = 20 pt.
    assert verdade.linhas[0].caixa[0] == pytest.approx(20 * 300 / 72, abs=6)


def test_niveis_reproduziveis(tmp_path):
    """A mesma semente dá os mesmos pixels; outra semente muda os níveis com sorteio (M-03, §4.6b)."""
    doc, page = _pagina_de_figurina()
    caminho = tmp_path / "sintetica.pdf"
    doc.save(str(caminho))
    page = fitz.open(str(caminho))[0]
    limpa = pc.pagina_limpa(page)
    mascara = pc.mascara_da_trama(page, limpa.shape)
    for nivel in pc.NIVEIS:
        a, afim_a = pc.degradar(limpa, nivel, 2, 41, mascara_da_trama=mascara)
        b, afim_b = pc.degradar(limpa, nivel, 2, 41, mascara_da_trama=mascara)
        assert a.shape == limpa.shape and a.dtype == np.uint8
        assert pc.sha_da_imagem(a) == pc.sha_da_imagem(b), nivel
        assert np.allclose(afim_a, afim_b)
        # A afim que leva a verdade é a mesma que a degradação aplicou, sem degradar de novo.
        assert np.allclose(pc.afim_do_nivel(nivel, 2, 41, limpa.shape), afim_a), nivel
    # N2 e N3 sorteiam o giro, o ruído e a tinta: outra semente, outra imagem.
    for nivel in ("N2", "N3"):
        assert pc.sha_da_imagem(pc.degradar(limpa, nivel, 2, 41)[0]) != \
            pc.sha_da_imagem(pc.degradar(limpa, nivel, 7, 41)[0])
    # N0 é a página limpa; os outros níveis a mudam.
    assert pc.sha_da_imagem(pc.degradar(limpa, "N0", 2, 41)[0]) == pc.sha_da_imagem(limpa)
    for nivel in ("N1", "N4_150", "N4_134"):
        assert pc.sha_da_imagem(pc.degradar(limpa, nivel, 2, 41)[0]) != pc.sha_da_imagem(limpa), nivel


def test_funcao_da_camada_recusada():
    """A verdade da camada só diz o que a fonte prova; a função do parágrafo não é verdade (M-09)."""
    for campo in ("funcao", "papel", "titulo", "legenda", "enunciado"):
        with pytest.raises(pc.CampoNaoProvado):
            pc.exigir_campo_provado(campo)
    for campo in pc.CAMPOS_PROVADOS:
        pc.exigir_campo_provado(campo)
    # E o que a verdade carrega é só isso: a linha não tem campo de função.
    assert {f.name for f in fields(pc.LinhaDaVerdade)} <= pc.CAMPOS_PROVADOS
    _doc, page = _pagina_de_figurina()
    linha = pc.verdade_da_pagina(page).linhas[0]
    assert not hasattr(linha, "funcao") and not hasattr(linha, "papel")


def test_casamento_hungaro():
    """IoU ≥ 0,5, a melhor atribuição global, o 1:n e os dois baldes fora do CER (M-09)."""
    verdade = [(0, 0, 100, 10), (0, 20, 100, 30), (0, 40, 100, 50), (0, 60, 100, 70)]
    lidas = [
        (0, 21, 100, 31),    # a segunda linha
        (2, 1, 98, 11),      # a primeira
        (0, 40, 48, 50),     # a terceira, partida em duas
        (52, 40, 100, 50),
        (200, 200, 260, 210),  # espúria
    ]
    r = pc.casar(verdade, lidas)
    pares = {p.verdade: sorted(p.lidas) for p in r.pares}
    assert pares == {0: [1], 1: [0], 2: [2, 3]}
    assert r.sem_linha == [3]
    assert r.linha_espuria == [4]
    # Abaixo de 0,5 de IoU não casa: vai aos dois baldes.
    r = pc.casar([(0, 0, 100, 10)], [(0, 6, 100, 16)])
    assert r.pares == [] and r.sem_linha == [0] and r.linha_espuria == [0]
    # O húngaro acha o ótimo global, e não o guloso: o guloso daria 0→0 e deixaria 1 sem par.
    custo = np.array([[0.1, 0.2], [0.15, 0.9]])
    assert sorted(pc.hungaro(custo)) == [(0, 1), (1, 0)]
    # O τ de Kendall da ordem: 1 na ordem certa, -1 na invertida.
    assert pc.tau_de_kendall([0, 1, 2, 3]) == 1.0
    assert pc.tau_de_kendall([3, 2, 1, 0]) == -1.0


def test_glifo_fora_do_mapa_sai():
    """A página com um glifo que o mapa não decifra sai do conjunto, com o motivo (M-09)."""
    doc = fitz.open()
    page = doc.new_page(width=300, height=200)
    page.insert_font(fontname="skak", fontfile=str(recurso("fonts/SkakNew-Figurine.otf")))
    page.insert_text((20, 40), "1.e4 ", fontname="helv", fontsize=11)
    page.insert_text((50, 40), "W", fontname="skak", fontsize=11)  # a SkakNew não tem o `W`
    verdade = pc.verdade_da_pagina(page)
    assert verdade.fora and verdade.linhas == []
    # A regra, glifo a glifo: a letra fora do mapa da figurina sai; a de coluna e a área privada também.
    assert "fora do mapa" in pc._fora_do_mapa(SimpleNamespace(c="W", fonte="ABCDEF+SkakNew-Figurine"))
    assert pc._fora_do_mapa(SimpleNamespace(c="e", fonte="SkakNew-Figurine")) is None
    assert pc._fora_do_mapa(SimpleNamespace(c="N", fonte="SkakNew-Figurine")) is None
    assert "área privada" in pc._fora_do_mapa(SimpleNamespace(c="\ue000", fonte="Helvetica"))
    assert pc._fora_do_mapa(SimpleNamespace(c="W", fonte="Helvetica")) is None
    # A página limpa entra.
    _doc, limpa = _pagina_de_figurina()
    assert pc.verdade_da_pagina(limpa).fora is None


def test_deposito_reaproveita(tmp_path):
    """A mesma chave não se lê duas vezes, nem em outro processo; o commit não entra na chave (M-69)."""
    versoes = {"tesseract": "5.4", "python": {"executavel": "C:/x/python.exe", "versao": "3.13.1"},
               "pesos": {"glifos": "6b613d"}, "commit": "aaaa", "mudancas_sem_commit": False}
    chave = pc.chave_do_deposito("sha-da-imagem", versoes, "hash-da-leitura")
    chamadas = []

    def ler():
        chamadas.append(1)
        return {"linhas": [["1.e4", [0, 0, 10, 10], "notation", 0]], "texto": "1.e4"}

    deposito = pc.Deposito(tmp_path)
    primeira = deposito.ler(chave, ler)
    segunda = deposito.ler(chave, ler)
    assert primeira == segunda and len(chamadas) == 1
    assert (deposito.lidas, deposito.reaproveitadas) == (1, 1)
    # Outro processo, a mesma pasta: reaproveita.
    outro = pc.Deposito(tmp_path)
    assert outro.ler(chave, ler) == primeira and len(chamadas) == 1
    # O commit e o caminho do interpretador não mudam a leitura; o peso e a imagem, sim.
    mesmo = {**versoes, "commit": "bbbb", "python": {"executavel": "D:/y/python.exe", "versao": "3.13.1"}}
    assert pc.chave_do_deposito("sha-da-imagem", mesmo, "hash-da-leitura") == chave
    assert pc.chave_do_deposito("sha-da-imagem", {**versoes, "pesos": {"glifos": "1a5300"}},
                                "hash-da-leitura") != chave
    assert pc.chave_do_deposito("outra-imagem", versoes, "hash-da-leitura") != chave
    assert pc.chave_do_deposito("sha-da-imagem", versoes, "outro-codigo") != chave
    # O padrão é a pasta da suíte, nunca a do usuário (tests/conftest.py).
    assert str(pc.Deposito().pasta) == os.environ["PYBOXEDITOR_DEPOSITO_DIR"]


def test_sha_divergente_para():
    """A imagem regerada pela semente com outro SHA para a medida (M-69)."""
    _doc, page = _pagina_de_figurina()
    img = pc.degradar(pc.pagina_limpa(page), "N2", 2, 41)[0]
    sha = pc.conferir_sha(None, img, "41|N2|2")
    assert pc.conferir_sha(sha, img, "41|N2|2") == sha
    outra = img.copy()
    outra[0, 0] = 255 - outra[0, 0]
    with pytest.raises(pc.ShaDivergente):
        pc.conferir_sha(sha, outra, "41|N2|2")


def _recorte():
    imagem = np.full((24, 16), 255, np.uint8)
    imagem[4:20, 5:11] = 0
    return imagem


def test_coletor_recusa_corpus(tmp_path, monkeypatch):
    """O livro de régua, pelo SHA no manifesto, não deixa recorte nenhum na quarentena (M-26)."""
    pdf = tmp_path / "livro_da_regua.pdf"
    doc, _page = _pagina_de_figurina()
    doc.save(str(pdf))
    sha = coleta.sha256_do_arquivo(str(pdf))
    manifesto = tmp_path / "proveniencia.json"
    manifesto.write_text(json.dumps({"livros": [{"sha256": sha.upper(), "regua": "falsa"}]}), encoding="utf-8")
    monkeypatch.setenv("PYBOXEDITOR_PROVENIENCIA", str(manifesto))

    recusado = coleta.Coletor(pasta=str(tmp_path / "revisao"), origem="livro_da_regua.pdf", origem_sha256=sha)
    assert recusado(_recorte(), "a", 0.1, 0) is None
    assert recusado.total == 0 and recusado.recusados_pela_origem == 1 and recusado.descartados == 1
    assert not (tmp_path / "revisao").exists()
    assert "régua" in recusado.resumo()
    # Outro livro, a mesma coleta: grava.
    aceito = coleta.Coletor(pasta=str(tmp_path / "revisao"), origem="outro.pdf", origem_sha256="f" * 64)
    assert aceito(_recorte(), "a", 0.1, 0) is not None and aceito.total == 1
    # Sem o manifesto (o wheel), não recusa nada.
    monkeypatch.setenv("PYBOXEDITOR_PROVENIENCIA", str(tmp_path / "nao_existe.json"))
    assert coleta.livros_recusados() == frozenset()


def test_manifesto_cobre_os_corpora():
    """O manifesto versionado tem os livros do corpus real e o do por construção (M-26)."""
    from config.paths import manifesto_de_proveniencia, manifesto_do_corpus, projeto_dir

    recusados = coleta.livros_recusados(str(manifesto_de_proveniencia()))
    with open(manifesto_do_corpus(), encoding="utf-8") as f:
        corpus = json.load(f)
    for documento in corpus["documents"]:
        assert documento["metadata"]["source_pdf_sha256"] in recusados, documento["id"]
    conjunto = projeto_dir() / "benchmarks" / "por_construcao" / "conjunto.json"
    with open(conjunto, encoding="utf-8") as f:
        assert json.load(f)["livro_sha256"] in recusados


def test_promover_preserva_a_origem(tmp_path):
    """O SHA do livro vai no nome do recorte e chega à base pela promoção (M-26)."""
    sha = "0123456789abcdef" + "9" * 48
    coletor = coleta.Coletor(pasta=str(tmp_path / "revisao"), origem="livro.pdf", origem_sha256=sha,
                             livros_de_regua=frozenset())
    caminho = coletor(_recorte(), "a", 0.1, 4)
    assert caminho and f"_o{sha[:coleta.DIGITOS_DA_ORIGEM]}_" in os.path.basename(caminho)
    base = tmp_path / "base"
    promocao = coleta.promover(str(tmp_path / "revisao"), data_dir=str(base))
    assert promocao.aprendidos == 1
    na_base = [nome for _raiz, _pastas, nomes in os.walk(base) for nome in nomes if nome.endswith(".png")]
    assert len(na_base) == 1 and f"_o{sha[:coleta.DIGITOS_DA_ORIGEM]}_" in na_base[0]
