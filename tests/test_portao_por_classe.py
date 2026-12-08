"""O portão por classe do retreino (ME-02b do motor de estrutura: M-34, L-07).

Os pesos de verdade não rodam aqui: o que se prende é a estatística (o McNemar exato, o Holm, o n
mínimo pelo modelo de pareamento) e a decisão, com acertos fabricados, e a ligação com o portão do
retreino (`core/portao_do_modelo.py`).
"""

import json

import numpy as np
import pytest

from core import portao_do_modelo as portao
from core import portao_por_classe as ppc


def _acertos(rotulos, erros_por_classe):
    """Acertos fabricados: na classe c, os primeiros `erros_por_classe[c]` recortes erram."""
    vistos = {}
    saida = []
    for r in rotulos:
        k = vistos.get(r, 0)
        vistos[r] = k + 1
        saida.append(k >= erros_por_classe.get(r, 0))
    return np.array(saida)


def _rotulos(por_classe):
    return [c for c, n in por_classe.items() for _ in range(n)]


def test_a_lista_e_fechada_e_tem_as_classes_da_l07():
    lista = ppc.CLASSES_DO_PORTAO
    assert len(lista) == len(set(lista)) == 49
    for c in ["♔", "♙", "⩲", "+-", "!!", "⨀", "△", "x", "+", "#", "=", "a", "h", "1", "8", "0", "."]:
        assert c in lista
    assert "O" not in lista and "K" not in lista


def test_mcnemar_e_holm():
    assert ppc.mcnemar_unilateral(0, 0) == 1.0
    assert ppc.mcnemar_unilateral(10, 0) == pytest.approx(0.5 ** 10)
    assert ppc.mcnemar_unilateral(0, 10) == 1.0
    assert ppc.mcnemar_unilateral(5, 5) == pytest.approx(0.623046875)
    assert ppc.holm({"a": 0.01, "b": 0.04, "c": 0.03}) == pytest.approx({"a": 0.03, "b": 0.06, "c": 0.06})


def test_n_minimo_pelo_modelo_de_pareamento():
    # Com α = 0,05/30, a lista de ~30 da L-07, o modelo dá os números dela (~400 e ~600).
    alfa30 = ppc.ALFA / 30
    assert ppc.n_minimo(0.02, alfa=alfa30) == 390
    assert ppc.n_minimo(0.05, alfa=alfa30) == 580
    # Com as 49 da lista, o que vale no portão.
    assert ppc.n_minimo(0.02) == 420
    assert ppc.n_minimo(0.05) == 630
    # O efeito mínimo detectável cai com o n.
    assert ppc.efeito_minimo_detectavel(100, 0.02) > ppc.efeito_minimo_detectavel(400, 0.02)


def test_par_sintetico_que_so_cai_numa_classe():
    """Dois pesos que só diferem no `h`: o L-07 recusa e diz a classe; o L-01 no corpus não vê."""
    por_classe = {"h": 600, "e": 600, "♘": 600, "=": 600}
    rotulos = _rotulos(por_classe)
    antes = _acertos(rotulos, {"h": 12, "e": 6, "♘": 6, "=": 6})
    depois = _acertos(rotulos, {"h": 60, "e": 6, "♘": 6, "=": 6})   # +8 pontos só no h

    v = ppc.decidir(rotulos, antes, depois)

    assert v.situacao == ppc.RECUSA
    assert [c.classe for c in v.classes if c.recusa] == ["h"]
    assert v.pioras() and v.pioras()[0].startswith("h ")
    # as que não estão no conjunto ficam listadas como sem régua
    assert "♙" in v.sem_regua and "h" not in v.sem_regua


def test_classe_abaixo_do_n_minimo_nao_recusa_sozinha():
    por_classe = {"⨀": 40, "e": 600}
    rotulos = _rotulos(por_classe)
    antes = _acertos(rotulos, {})
    depois = _acertos(rotulos, {"⨀": 20})       # metade do ⨀ cai, mas são 40 recortes

    v = ppc.decidir(rotulos, antes, depois)

    assert v.situacao == ppc.PASSA
    zug = next(c for c in v.classes if c.classe == "⨀")
    assert zug.n < zug.n_minimo and zug.marcada and not zug.recusa
    assert zug.efeito_minimo is not None
    assert v.marcadas()


def test_pesos_iguais_passam():
    rotulos = _rotulos({"a": 500, "1": 500})
    certo = _acertos(rotulos, {"a": 10, "1": 5})
    v = ppc.decidir(rotulos, certo, certo)
    assert v.situacao == ppc.PASSA and not v.pioras()


def test_conjunto_grava_carrega_e_limita(tmp_path):
    imagens = np.arange(6 * 32 * 32, dtype=np.uint8).reshape(6, 32, 32)
    conjunto = ppc.ConjuntoDoPortao(imagens, ["a", "a", "a", "h", "h", "♘"], [ppc.REAL] * 6,
                                    ["N0", "N0", "N1", "N0", "N0", "N0"], {"livro_sha256": "x"})
    ppc.gravar(conjunto, tmp_path)
    lido = ppc.carregar(tmp_path)
    assert lido.rotulos == conjunto.rotulos and lido.dados == {"livro_sha256": "x"}
    assert np.array_equal(lido.imagens, imagens)
    assert ppc.carregar(tmp_path / "nada") is None
    # no máximo 1 por (classe, nível): o sorteio é reproduzível e guarda a ordem
    ficam = ppc.limitar(conjunto.rotulos, conjunto.niveis, teto=1)
    assert ficam == ppc.limitar(conjunto.rotulos, conjunto.niveis, teto=1)
    assert len(ficam) == 4 and ficam == sorted(ficam)


def _par(pasta, nome, conteudo):
    pth = pasta / f"{nome}.pth"
    meta = pasta / ("model_meta.json" if nome == "custom_model" else f"{nome}.json")
    pth.write_bytes(conteudo)
    meta.write_text(json.dumps({"de": conteudo.decode()}), encoding="utf-8")
    return pth, meta


def _medida(pid, erros, caracteres=1000):
    contas = {"caracteres": caracteres, "erros_de_caractere": erros,
              "tokens": 100, "erros": 0, "cer": erros / caracteres, "wer": 0.0}
    return {"id": pid, "metricas": {"prose": dict(contas), "notation": dict(contas), "total": dict(contas)}}


def test_portao_do_retreino_recusa_pela_classe_com_o_corpus_igual(tmp_path):
    pth, meta = _par(tmp_path, "custom_model", b"velho")
    anterior = portao.guardar_anterior(pth, meta)
    _par(tmp_path, "custom_model", b"novo")
    manifesto = tmp_path / "corpus.json"
    manifesto.write_text("{}", encoding="utf-8")
    rotulos = _rotulos({"h": 600, "e": 600})
    conjunto = ppc.ConjuntoDoPortao(np.zeros((1200, 32, 32), np.uint8), rotulos, [ppc.REAL] * 1200,
                                    ["N0"] * 1200)
    por_conteudo = {b"velho": _acertos(rotulos, {"h": 12}), b"novo": _acertos(rotulos, {"h": 60})}

    def medir_classes(model_path, _meta, _conjunto):
        return por_conteudo[model_path.read_bytes()]

    v = portao.avaliar(pth, meta, anterior, manifesto=manifesto,
                       medir=lambda *_a: [_medida("p1", 10)],
                       por_classe=lambda a, n: ppc.avaliar(a, n, conjunto, medir=medir_classes))

    assert v.situacao == portao.RECUSADO
    assert v.pioras and all(p.startswith("classe h ") for p in v.pioras)
    assert pth.read_bytes() == b"velho"
    assert "RECUSADO" in v.mensagem()


def test_portao_por_classe_so_recusa_nunca_promove(tmp_path):
    """Sem o corpus medido, as classes passando não promovem: o peso fica sem medida."""
    pth, meta = _par(tmp_path, "custom_model", b"velho")
    anterior = portao.guardar_anterior(pth, meta)
    _par(tmp_path, "custom_model", b"novo")
    passa = ppc.VereditoPorClasse(ppc.PASSA)

    v = portao.avaliar(pth, meta, anterior, manifesto=tmp_path / "nao_ha.json",
                       por_classe=lambda *_a: passa)

    assert v.situacao == portao.SEM_MEDIDA and pth.read_bytes() == b"novo"
    assert "nao_ha.json" in v.motivo


def test_sem_conjunto_na_maquina_o_l07_fica_sem_medida(tmp_path, monkeypatch):
    monkeypatch.setattr(ppc, "pasta_do_conjunto", lambda: tmp_path / "vazio")
    v = ppc.avaliar(("a.pth", "a.json"), ("b.pth", "b.json"),
                    medir=lambda *_a: pytest.fail("mediu sem conjunto"))
    assert v.situacao == ppc.SEM_MEDIDA and "não está nesta máquina" in v.motivo
