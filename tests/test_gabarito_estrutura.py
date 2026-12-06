"""
O gabarito de estrutura e o protocolo de julgamento (ME-01 do motor de estrutura, M-07, M-74, M-75).

O validador recusa o gabarito que não pode estar certo (FEN, lado, função, âncora, PGN) e o que leva
texto de livro; o protocolo mede duas anotações independentes (κ por função, árvore exata) e guarda os
exemplos trancados sem que quem implementa os veja.
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from scripts import validar_gabarito_estrutura as vg  # noqa: E402

TEXTO_1 = "1.♔d5! (1.♔e6? g5–+) 1...g5 2.♔e4"
TEXTO_2 = "2...♔g4 3.♔e3 and White holds."


def _exemplo() -> dict:
    return {
        "exemplo": "brinquedo-ex01", "paginas": [37], "conferido": False, "conferido_por": "agente",
        "paragrafos": [
            {"pagina": 37, "indice": 4, "prefixo": TEXTO_1[:30], "sha": vg.sha_do_texto(TEXTO_1),
             "caixa": [50, 300, 400, 320], "funcao": "principal", "profundidade": 0, "partida": "p1"},
            {"pagina": 37, "indice": 5, "prefixo": TEXTO_2[:30], "sha": vg.sha_do_texto(TEXTO_2),
             "caixa": [50, 330, 400, 350], "funcao": "misto", "profundidade": 0, "partida": "p1"}],
        "diagramas": [{"pagina": 37, "caixa": [60, 80, 300, 290], "fen": "8/8/8/4k3/8/8/4K3/8", "tipo": "posicao",
                       "lado": "w", "orientacao": "brancas", "ancora": None, "motivo": "abre_partida"}],
        "partidas": [{"id": "p1", "pgn": '[FEN "8/8/8/4k3/8/8/4K3/8 w - - 0 1"]\n[SetUp "1"]\n\n1. Kd3 { p. 37 } *',
                      "inicio": {"fen": "8/8/8/4k3/8/8/4K3/8 w - - 0 1", "numero": 1, "lado": "w", "pilha": []},
                      "continua_em": None}],
        "exercicios": [],
    }


def test_validador():
    """O exemplo bom passa; cada defeito sai com o seu erro; e todo gabarito do repositório valida."""
    assert vg.validar(_exemplo(), referencia=[TEXTO_1, TEXTO_2, "outro"]) == []
    ruim = _exemplo()
    ruim["paragrafos"][0]["funcao"] = "jogada"
    ruim["diagramas"][0]["lado"] = "x"
    ruim["partidas"][0]["pgn"] = "1. e4 e5 2. Ke5 *"
    ruim["diagramas"][0]["ancora"] = {"partida": "p9", "caminho": [], "meio_lance": 0}
    erros = vg.validar(ruim)
    assert any("função fora" in e for e in erros) and any("lado fora" in e for e in erros)
    assert any("não reabre" in e for e in erros) and any("partida que não existe" in e for e in erros)
    assert any("SHA não está" in e for e in vg.validar(_exemplo(), referencia=["outro texto"]))
    assert vg.main([str(p) for p in vg.gabaritos()]) == 0


def test_ilustrativo_valido():
    """O diagrama sem os dois reis é `ilustrativo`: basta ter as 64 casas; como `posicao`, é inválido."""
    exemplo = _exemplo()
    exemplo["diagramas"][0]["fen"] = "8/8/8/4k3/8/8/8/8"
    exemplo["diagramas"][0]["tipo"] = "ilustrativo"
    assert vg.validar(exemplo) == []
    exemplo["diagramas"][0]["tipo"] = "posicao"
    assert any("inválido" in e for e in vg.validar(exemplo))


def test_lado_desconhecido_fora_do_fen_exato():
    exemplo = _exemplo()
    assert vg.denominador_do_fen_exato(exemplo) == 1
    exemplo["diagramas"][0]["lado"] = "?"
    assert vg.validar(exemplo) == [] and vg.denominador_do_fen_exato(exemplo) == 0
    exemplo["diagramas"][0]["lado"] = "b"
    exemplo["diagramas"][0]["tipo"] = "ilustrativo"
    assert vg.denominador_do_fen_exato(exemplo) == 0


def test_exemplo_atravessa_a_pagina():
    """O exemplo vai do diagrama ao próximo delimitador, e anota todas as páginas que cobre."""
    exemplo = _exemplo()
    exemplo["paragrafos"][1]["pagina"] = 38
    assert any("não está em `paginas`" in e for e in vg.validar(exemplo))
    exemplo["paginas"] = [37, 38]
    assert vg.validar(exemplo) == []


def test_sem_texto_de_livro():
    """O gabarito não leva texto de livro (M-74): o prefixo e os comentários do PGN têm no máximo 30
    caracteres, e nenhum gabarito do repositório passa disso."""
    longo = copy.deepcopy(_exemplo())
    longo["paragrafos"][0]["prefixo"] = TEXTO_1
    assert any("texto de livro" in e for e in vg.validar(longo))
    comentado = _exemplo()
    comentado["partidas"][0]["pgn"] = comentado["partidas"][0]["pgn"].replace("{ p. 37 }", "{ " + TEXTO_2 * 2 + " }")
    assert any("texto de livro" in e for e in vg.validar(comentado))
    for caminho in vg.gabaritos():
        import json
        gabarito = json.loads(caminho.read_text(encoding="utf-8"))
        assert all(len(p["prefixo"]) <= vg.PREFIXO_MAXIMO for p in gabarito["paragrafos"]), caminho.name


# ----------------------------------------------------------------------
# M-75: o protocolo de julgamento e os trancados
# ----------------------------------------------------------------------

def test_protocolo_de_julgamento():
    """O κ de duas anotações de brinquedo bate com o calculado à mão; o pacote cego não leva nada da
    saída do motor; a árvore exata ignora a ordem entre irmãos e os comentários."""
    from scripts.medidas import julgamento

    # À mão: 10 parágrafos, 8 iguais (p_o = 0,8); a e b têm 6 principal e 4 comentário cada;
    # p_e = 0,6·0,6 + 0,4·0,4 = 0,52; κ = (0,8 − 0,52) / 0,48 = 0,58333…
    a = ["principal"] * 6 + ["comentario"] * 4
    b = ["principal"] * 5 + ["comentario"] + ["comentario"] * 3 + ["principal"]
    assert round(julgamento.kappa(a, b), 4) == 0.5833
    cego = julgamento.pacote_cego(_exemplo())
    assert all(chave not in p for p in cego["paragrafos"] for chave in julgamento.CHAVES_DO_MOTOR)
    assert all({"sha", "prefixo", "pagina"} <= set(p) for p in cego["paragrafos"])
    assert julgamento.arvore_exata("1. e4 e5 (1... c5) (1... e6) 2. Nf3 *", "1. e4 { x } e5 (1... e6) (1... c5) 2. Nf3 *")
    assert julgamento.distancia_em_lances("1. e4 e5 2. Nf3 *", "1. e4 e5 2. Nc3 *") == 2
    outra = _exemplo()
    outra["paragrafos"][1]["funcao"] = "comentario"
    resultado = julgamento.comparar(_exemplo(), outra)
    assert resultado["arvores_exatas"] == 1 and [d["b"] for d in resultado["divergencias"]] == ["comentario"]


def test_trancadas_so_agregados(tmp_path):
    """A anotação trancada vai ofuscada para fora do repositório; o registro só tem SHA (as páginas
    com sal); a chave errada não abre; e a medida dá só agregados, nunca a diferença por parágrafo."""
    from scripts.medidas import julgamento

    registro = tmp_path / "trancadas.json"
    pasta = tmp_path / "fora"
    julgamento.trancar([_exemplo()], [37], sal="sal-do-usuario", chave=b"chave", pasta=pasta, destino=registro)
    gravado = registro.read_text(encoding="utf-8")
    import json

    conteudo = json.loads(gravado)
    assert set(conteudo) == {"anotacoes", "paginas", "gravado"}
    assert len(conteudo["paginas"]) == 64 and all(len(s) == 64 for s in conteudo["anotacoes"])
    assert "brinquedo" not in gravado and TEXTO_1[:10] not in gravado
    assert TEXTO_1[:10].encode("utf-8") not in next(pasta.iterdir()).read_bytes()
    assert julgamento.abrir(b"chave", pasta=pasta, origem=registro) == [_exemplo()]
    import pytest

    with pytest.raises(ValueError):
        julgamento.abrir(b"errada", pasta=pasta, origem=registro)
    medida = julgamento.agregados([_exemplo()], {"brinquedo-ex01": ["[FEN \"8/8/8/4k3/8/8/4K3/8 w - - 0 1\"]\n"
                                                                    "[SetUp \"1\"]\n\n1. Kd3 *"]})
    assert set(medida) == {"exemplos", "partidas", "arvores_exatas", "distancia_em_lances"}
    assert medida["arvores_exatas"] == 1


def test_segunda_abertura_exige_motivo(tmp_path):
    import pytest

    from scripts.medidas import julgamento

    aberturas = tmp_path / "abertas.jsonl"
    julgamento.registrar_abertura("ME-04a", None, aberturas)
    with pytest.raises(SystemExit):
        julgamento.registrar_abertura("ME-04a", None, aberturas)
    julgamento.registrar_abertura("ME-04a", "a árvore mudou na M-20", aberturas)
    julgamento.registrar_abertura("ME-04b", None, aberturas)
    linhas = aberturas.read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 3 and "a árvore mudou" in linhas[1]


def test_montar_o_gabarito_do_agente():
    """O gabarito do agente junta o sorteio sem texto (SHA, prefixo, caixa, FEN) e a anotação, e
    valida."""
    from scripts.medidas import julgamento

    exemplo = _exemplo()
    sorteado = {"exemplo": exemplo["exemplo"], "paginas": [37],
                "diagrama": {"pagina": 37, "fen": "8/8/8/4k3/8/8/4K3/8", "caixa": [60, 80, 300, 290],
                             "orientacao": "brancas"},
                "paragrafos": [{k: p[k] for k in ("pagina", "indice", "prefixo", "sha", "caixa")}
                               for p in exemplo["paragrafos"]]}
    anotacao = {"exemplo": exemplo["exemplo"],
                "paragrafos": [{k: p[k] for k in ("pagina", "indice", "funcao", "profundidade", "partida")}
                               for p in exemplo["paragrafos"]],
                "diagrama": {"tipo": "posicao", "lado": "w", "ancora": None, "motivo": "abre_partida"},
                "partidas": exemplo["partidas"]}
    gabarito = julgamento.montar(sorteado, anotacao, "Livro/livro.pdf")
    assert vg.validar(gabarito) == []
    assert [p["funcao"] for p in gabarito["paragrafos"]] == ["principal", "misto"]
    assert gabarito["conferido"] is False and gabarito["conferido_por"] == "agente"


def test_arvore_do_motor_so_no_exemplo():
    """A árvore do motor se compara só com os lances dos parágrafos do exemplo: a linha para no
    primeiro lance de outro item, e, se a principal sai inteira, a primeira alternativa que sobra
    toma o lugar dela."""
    from core.estrutura import arvore
    from core.estrutura.itens import ItemDeTexto, Sinais
    from scripts.medidas import julgamento

    sinais = Sinais(None, None, None, None, "", "editor", "notacao")
    itens = [ItemDeTexto("1.e4 e5 2.Nf3 (2.Bc4 Nc6)", (0, 0), sinais), ItemDeTexto("2...Nc6 3.Bb5", (0, 1), sinais)]
    partida, = arvore.arvore_do_livro(itens).partidas
    podada = julgamento.podar(partida.principal, {0})
    assert [lance.san for lance in podada.lances] == ["e4", "e5", "Nf3"]
    assert [[lance.san for lance in v.lances] for v in podada.filhas[2]] == [["Bc4", "Nc6"]]
    so_o_segundo = julgamento.podar(partida.principal, {1})
    assert so_o_segundo.lances == ()


def test_macro_f1_das_funcoes():
    """O macro-F1 da L-19 (ME-06), calculado à mão: classes do gabarito `principal` (2 de 2, e um
    falso positivo vindo do `misto`: F1 = 4/5) e `misto` (0 de 1: F1 = 0) → 0,4; nos agregados, só
    com as funções do motor, e sem a diferença por parágrafo."""
    from scripts.medidas import julgamento

    assert julgamento.macro_f1([("principal", "principal"), ("principal", "principal"), ("misto", "principal")]) == 0.4
    assert julgamento.macro_f1([]) is None
    exemplo = _exemplo()
    funcoes = {"brinquedo-ex01": {exemplo["paragrafos"][0]["sha"]: "principal",
                                  exemplo["paragrafos"][1]["sha"]: "comentario"}}
    medida = julgamento.agregados([exemplo], {}, funcoes)
    assert (medida["paragrafos"], medida["funcoes_iguais"], medida["macro_f1_funcoes"]) == (2, 1, 0.5)
    assert not any(isinstance(v, (list, dict)) for v in medida.values())
