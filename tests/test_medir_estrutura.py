"""
A régua de estrutura (ME-00c do motor de estrutura): o tokenizador e o replay da base.

O motor de estrutura vai ser medido por um instrumento que não usa o motor: os lances
saem do tokenizador da régua (`scripts/medidas/tokens_da_regua.py`, M-27), e a base é um
replay estrito dos tokens (`scripts/medidas/medir_estrutura.py`, M-08). Estes testes
prendem as formas que o tokenizador tem de ver e as que não pode ver (o ano, o placar, a
casa na prosa), que `core/` nunca importa a régua, o replay num livro sintético de três
páginas e a contagem de glifos sem tradução (M-53).
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

import chess
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from scripts.medidas import medir_estrutura as me  # noqa: E402
from scripts.medidas import tokens_da_regua as regua  # noqa: E402


def _lances(texto):
    return [(t.lance, t.estrato) for t in regua.tokens(texto) if t.tipo == "lance"]


def _numeros(texto):
    return [(t.numero, t.negras) for t in regua.tokens(texto) if t.tipo == "numero"]


# ----------------------------------------------------------------------
# M-27: o tokenizador da régua
# ----------------------------------------------------------------------

def test_core_nao_importa_a_regua():
    """A régua é do instrumento: nenhum módulo de `core/` a importa (regra sobre os
    arquivos inteiros, pelo AST)."""
    proibidos = ("tokens_da_regua", "medir_estrutura", "scripts.medidas", "scripts")
    achados = []
    for arquivo in sorted((RAIZ / "core").rglob("*.py")):
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            nomes = []
            if isinstance(no, ast.Import):
                nomes = [a.name for a in no.names]
            elif isinstance(no, ast.ImportFrom) and no.module:
                nomes = [no.module] + [f"{no.module}.{a.name}" for a in no.names]
            for nome in nomes:
                if any(nome == p or nome.startswith(p + ".") or nome.endswith("." + p)
                       for p in proibidos):
                    achados.append(f"{arquivo.relative_to(RAIZ)}: {nome}")
    assert not achados, achados


def test_ano_nao_e_lance():
    assert regua.tokens("Kasparov 1985.") == []
    assert _numeros("in 1985. Then 1.e4") == [(1, False)]


def test_placar_nao_e_lance():
    assert regua.tokens("won the match 2.5-1.5 after") == []


def test_numero_das_negras_com_espaco():
    for texto in ("12. ... Bd6", "12...Bd6", "12…Bd6", "12 ... Bd6"):
        assert _numeros(texto) == [(12, True)], texto
        assert _lances(texto) == [("Bd6", "ancorado")], texto


def test_algebrica_longa_um_token():
    assert _lances("1. e2 – e4 e7-e5 2.Ng1-f3 e5xd6") == [
        ("e2–e4", "ancorado"), ("e7-e5", "ancorado"), ("Ng1-f3", "ancorado"),
        ("e5xd6", "ancorado")]


def test_numero_sem_ponto():
    """O `1 e4 e5 2 Nf3` (e o `1 ♖e1!` da Nunn): o número sem ponto vale seguido de lance."""
    assert _numeros("1 e4 e5 2 Nf3") == [(1, False), (2, False)]
    assert _lances("1 e4 e5 2 Nf3") == [("e4", "ancorado"), ("e5", "ancorado"),
                                       ("Nf3", "ancorado")]
    assert _lances("1 ♖e1! wins") == [("♖e1", "ancorado")]
    # Sem lance logo depois, o número é só número.
    assert _numeros("chapter 3 of the book") == []


def test_descritiva_fora_de_A():
    """A descritiva tem estrato próprio e fica fora dos lances achados (A)."""
    texto = "1 P-K4 P-K4 2 N-KB3 N-QB3"
    assert [t.estrato for t in regua.tokens(texto) if t.tipo == "descritiva"] == \
        ["descritiva"] * 4
    assert regua.lances_achados(texto) == []


def test_casa_em_prosa_e_solta():
    assert _lances("the knight on f3 is strong") == [("f3", "solto")]
    # Fora de trecho ancorado, a figurina tem estrato próprio, e entra em A.
    assert _lances("the move ♘f3 is strong") == [("♘f3", "figurina")]
    assert [t.lance for t in regua.lances_achados("on f3 and ♘f3")] == ["♘f3"]
    # Mais de três palavras depois do último lance, o trecho fecha.
    assert _lances("1.e4 and now the knight goes to f3") == [("e4", "ancorado"),
                                                            ("f3", "solto")]


def test_nag_colado_e_promocao():
    tokens = [t for t in regua.tokens("5.bxc7+– Qf7+ e8=Q axb8(N) c1/R 0-0 o-o-o")
              if t.tipo == "lance"]
    assert [(t.lance, t.xeque, t.nags) for t in tokens] == [
        ("bxc7", "", (18,)), ("Qf7", "+", ()), ("e8=Q", "", ()), ("axb8(N)", "", ()),
        ("c1/R", "", ()), ("0-0", "", ()), ("o-o-o", "", ())]


def test_regua_tem_identidade():
    assert regua.sha256_da_regua() == __import__("hashlib").sha256(
        (RAIZ / "scripts" / "medidas" / "tokens_da_regua.py").read_bytes()).hexdigest()


# ----------------------------------------------------------------------
# M-08: o replay da base num livro sintético
# ----------------------------------------------------------------------

def _livro_sintetico():
    depois = chess.Board()
    for lance in ("e4", "e5", "Nf3", "Nc6"):
        depois.push_san(lance)
    outro = "k7/8/8/8/8/8/8/K7 w - - 0 1"
    return [
        me.Bloco(1, "titulo", texto="Chapter 1"),
        me.Bloco(1, "texto", texto="1.e4 e5 2.Nf3 Nc6 and now"),
        me.Bloco(2, "figura", fen=depois.fen()),
        me.Bloco(2, "texto", texto="3.Bb5 a6 4.Qh8 Nf6 5.O-O on f3 is fine. P-K4"),
        me.Bloco(2, "texto", texto="4.Ba4 Nf6 5.O-O Be7"),
        me.Bloco(3, "figura", fen=outro),
        me.Bloco(3, "texto", texto="1.Kb1 Ka7 2.Kc2 Kb6 3.Kd3"),
        me.Bloco(3, "texto", texto="Then ♔e4 and 7.Kf5"),
    ]


def test_livro_sintetico_de_tres_paginas():
    medida = me.medir_blocos(_livro_sintetico(), semente=3)
    # A: 14 da página 1–2, 5 da página 3, mais `♔e4` (figurina) e `Kf5`.
    assert medida["estratos"] == {"ancorado": 20, "figurina": 1, "descritiva": 1}
    assert medida["achados"] == 21
    baldes = medida["baldes"]
    # `4.Qh8` falha; `Nf6 5.O-O f3` ficam abandonados até o `4.` que casa; `7.Kf5` não
    # casa com a posição (a 4 das brancas) e para o replay.
    assert baldes == {"sem_posicao": 0, "tentado": 17, "jogado": 15, "abandonado": 4,
                      "nao_ancorado": 0, "jogado_lido": 15, "jogado_por_proposta": 0}
    assert medida["rendimento"] == pytest.approx(15 / 21)
    assert medida["cobertura"] == pytest.approx(17 / 21)
    assert medida["legalidade"] == pytest.approx(15 / 17)
    # A primeira figura repete a posição do texto; a segunda abre outro exemplo, e a base,
    # que não sabe disso, a dá por `difere` (com o número de casas).
    assert medida["ligacao"]["vereditos"] == {"confere": 1, "difere": 1}
    assert medida["ligacao"]["ligacao"] == 0.5
    assert sum(medida["ligacao"]["difere_por_casas"].values()) == 1
    # Depois da primeira figura o texto segue no `3.` (continua o `2...` de antes); depois
    # da segunda, recomeça no `1.`.
    assert medida["ligacao"]["divisao"] == {"continua": 1, "recomeca": 1}
    assert medida["ligacao"]["vereditos_por_divisao"]["continua"] == {"confere": 1}
    # O controle (B): cada trecho jogado da raiz do outro diagrama não entra.
    assert medida["controle_b"]["testados"] == 2
    assert medida["controle_b"]["raiz_errada_aceita"] == 0
    assert medida["controle_a"]["perturbados"] >= 0
    assert medida["regua"] == regua.sha256_da_regua()


def test_raiz_da_figura_tenta_os_dois_lados_e_o_roque():
    figura = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R"
    # Sem número, a figurina escolhe o lado: `♗c4` só as brancas jogam.
    blocos = [me.Bloco(1, "figura", fen=figura),
              me.Bloco(1, "texto", texto="♗c4 ♗c5 and 4.O-O")]
    resultado = me.replay_estrito(blocos)
    assert [b for b, _t in resultado.eventos] == ["jogado"] * 3
    assert resultado.jogados["escolhidos"] == 1 and resultado.jogados["candidata_unica"] == 2


def test_replay_volta_pela_variante():
    """O número que já passou rebobina para a posição dele (é como a variante volta)."""
    blocos = [me.Bloco(1, "titulo", texto="x"),
              me.Bloco(1, "texto", texto="1.e4 e5 2.Nf3 (2.Bc4 Nf6) 2...Nc6")]
    resultado = me.replay_estrito(blocos)
    assert [b for b, _t in resultado.eventos] == ["jogado"] * 6


def test_san_em_ingles():
    assert me.san_em_ingles("♘xe5") == "Nxe5"
    assert me.san_em_ingles("Cf3", "pt") == "Nf3"
    assert me.san_em_ingles("Dxd8", "pt") == "Qxd8"
    assert me.san_em_ingles("e8(D)", "pt") == "e8=Q"
    assert me.san_em_ingles("0-0-0") == "O-O-O"
    assert me.san_em_ingles("e5:d6") == "e5xd6"


# ----------------------------------------------------------------------
# M-53: os glifos sem tradução
# ----------------------------------------------------------------------

def test_glifo_sem_traducao_contado():
    """O caractere de fonte de figurina que o mapa dela não tem passa como letra, e a régua
    o conta; o que está no mapa, os dígitos e `+`/`-` não contam."""
    from core import pdf_nativo

    mapa = pdf_nativo.mapa_de_figurina("SemFigNormal")
    fora = next(c for c in "abcdefghijklmnopqrstuvwxyzXYZ" if c not in mapa)
    dentro = next(iter(mapa))
    conta = me.contar_sem_traducao([
        ("SemFigNormal", f"{dentro}{dentro}12+-{fora}{fora}"),
        ("TimesNewRoman", "abcdef"),
        ("Merida-Diagram", "qQ+*"),
    ])
    assert conta["por_fonte"]["SemFigNormal"] == 2
    assert conta["exemplos"]["SemFigNormal"] == fora
    assert "TimesNewRoman" not in conta["por_fonte"]
    # Uma fonte de xadrez sem mapa conhecido: tudo que não é dígito nem sinal conta.
    assert pdf_nativo._fonte_de_xadrez_sem_mapa("SomeChessFontXYZ")
    assert me.contar_sem_traducao([("SomeChessFontXYZ", "Kab1+")])["total"] == 3


def test_adaptador_do_texto_para_o_analisar():
    caixas = me.caixas_do_texto("1.e4 e5")
    assert "".join(c.char for c in caixas) == "1.e4e5"
    assert caixas[2].x1 > caixas[1].x2


# ----------------------------------------------------------------------
# M-80: a régua dos tokens da ME-03b
# ----------------------------------------------------------------------

def test_medir_tokens_sintetico():
    """A régua dos tokens joga pelo tokenizador do núcleo, conta o falso jogado e o lado
    trocado, e o `comparar` acusa cada uma das quatro regras e a tokenização."""
    from scripts.medidas import medir_tokens as mt

    blocos = mt._blocos_de_texto("1.e4 e5 2.Nf3 Nc6 3.Bb5")
    jogados, trocados = mt._jogados(blocos)
    assert jogados == ["e4", "e5", "Nf3", "Nc6", "Bb5"] and trocados == 0
    assert mt._iguais("1.e4 e5 2.Nf3", "1.e4 e5 2.Nf3") == (3, 3)
    assert mt._iguais("1.e4 e5 2.Nf3", "1.e4 c5 2.Nf3") == (2, 3)
    assert mt.controle_negativo() == {texto: 0 for texto in mt.CONTROLES_NEGATIVOS}
    base = {"paginas": {"p": {"jogados_referencia": 5, "jogados_leitura": 5, "falso_jogado": 0,
                              "lado_trocado_referencia": 0, "lado_trocado_leitura": 0,
                              "tokenizacao": {"iguais": 10, "da_referencia": 10}}},
            "controle_negativo": {}, "kasparov": {"jogados": 100, "lado_trocado": 0}}
    pior = {"paginas": {"p": {"jogados_referencia": 5, "jogados_leitura": 4, "falso_jogado": 1,
                              "lado_trocado_referencia": 0, "lado_trocado_leitura": 1,
                              "tokenizacao": {"iguais": 8, "da_referencia": 9}}},
            "controle_negativo": {"x": 1}, "kasparov": {"jogados": 99, "lado_trocado": 1}}
    falhas = mt.comparar(base, pior)
    assert len(falhas) == 7
    assert mt.comparar(base, base) == []


# ----------------------------------------------------------------------
# ME-04a, M-73: o relatório de estrutura
# ----------------------------------------------------------------------

def _livro_do_relatorio():
    from core.estrutura import arvore
    from core.estrutura.itens import ItemDeTexto, ItemDeTitulo, Sinais

    sinais = Sinais(None, None, None, None, "", "camada", "")
    textos = ["t:Partida 1", "1.e4 e5 2.Nf3 Nc6 3.Bb5 (3.Bc4 Bc5) 3...a6 If 4.Bxc6 dxc6, but 4.Ba4 Nf6",
              "t:Partida 2", "1.d4 d5 2.c4 e6 3.Nc3 Nf6 4.Bg9 Be7", "t:Partida 3",
              "1.e4 c5 2.Nf3 d6 (2...Nc6 3.d4) 3.d4 cxd4 4.Nxd4 Nf6 5.Nc3 a6"]
    itens = [ItemDeTitulo(t[2:], 1, None) if t.startswith("t:") else ItemDeTexto(t, (k, 0), sinais)
             for k, t in enumerate(textos)]
    return itens, arvore.arvore_do_livro(itens)


def test_relatorio_de_estrutura_sintetico():
    from scripts.medidas import relatorio_de_estrutura as rel

    itens, saida = _livro_do_relatorio()
    sorteio = rel.amostra(saida, itens, semente=1)
    texto = rel.relatorio(saida, itens, "sintetico.pdf", "camada", sorteio)
    assert "## Partidas" in texto and "## Decisões arriscadas" in texto and "## Amostra para julgar" in texto
    assert "Bg9" in texto                                     # a primeira falha, com o texto lido
    assert "### hipotese (1)" in texto
    assert texto.count("[ ] sim") == 3 * (len(sorteio["ramos"]) + len(sorteio["partidas"]))
    assert rel.wilson(48, 50) == (0.87, 0.99)


def test_relatorio_pgn_ida_e_volta():
    """O PGN de cada partida, com `{p. N}` em cada lance, volta igual pelo python-chess."""
    import io

    import chess.pgn

    from scripts.medidas import relatorio_de_estrutura as rel

    _itens, saida = _livro_do_relatorio()
    primeira = saida.partidas[0]
    assert rel.pgn_ida_e_volta(primeira)
    jogo = chess.pgn.read_game(io.StringIO(rel.pgn_da_partida(primeira)))
    assert [m.uci() for m in jogo.mainline_moves()][:5] == ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5"]
    assert jogo.next().comment == "p. 2"
    no_bb5 = jogo.next().next().next().next()
    assert [v.san() for v in no_bb5.variations] == ["Bb5", "Bc4"]
    assert all(rel.pgn_ida_e_volta(p) for p in saida.partidas if p.principal.lances)


def test_amostra_por_semente():
    """A mesma semente sorteia os mesmos ramos e partidas, com a âncora pelo SHA do texto; outra
    semente, outros."""
    from scripts.medidas import relatorio_de_estrutura as rel

    itens, saida = _livro_do_relatorio()
    a = rel.amostra(saida, itens, semente=7, ramos=1, partidas=2)
    assert a == rel.amostra(saida, itens, semente=7, ramos=1, partidas=2)
    assert len(a["ramos"]) == 1 and len(a["partidas"]) == 2 and len(a["ramos"][0]["sha"]) == 16
    sorteios = {json.dumps(rel.amostra(saida, itens, semente=s, ramos=1, partidas=1)) for s in range(12)}
    assert len(sorteios) > 1


def test_medir_motor_sintetico():
    """O motor pela mesma régua (L-04): os baldes por lance achado, o rendimento, a fração
    `nao_ancorado`, a da partida descritiva e os dois controles, na mesma entrada da base."""
    blocos = [me.Bloco(1, "titulo", texto="Partida"),
              me.Bloco(1, "texto", texto="1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 4.Ba4 Nf6 5.O-O Be7"),
              me.Bloco(2, "texto", texto="The knight on f3 is strong.")]
    medida = me.medir_motor(blocos)
    assert medida["achados"] == 10 and medida["baldes"]["jogado"] == 10
    assert medida["rendimento"] == 1.0 and medida["fracao_nao_ancorado"] == 0
    assert medida["fracao_em_descritiva"] == 0
    assert medida["controle_a"]["perturbados"] >= 1
    assert set(medida["controle_b"]) >= {"testados", "raiz_errada_aceita", "taxa"}


# ----------------------------------------------------------------------
# M-52, a primeira metade: o domínio da régua congelado (ME-11a)
# ----------------------------------------------------------------------

#: Os tokens que a G-9 da spec diz que a gramática de hoje recusa, e que a nova vai aceitar.
_DA_G9 = ("Rxe4+–", "+–", "–+", "Nf3□", "Nf3N", "⇄", "Δ")
#: Tokens que a gramática de hoje já dá como notação, ou como prosa.
_DE_HOJE = {"e8♕": "notation", "1.e4": "notation", "25...": "notation", "±": "notation",
            "+-": "notation", "1-0": "notation", "f3": "notation", "O-O-O+": "notation",
            "and": "prose", "Kasparov": "prose", "a1]d": "prose", "1.s": "prose"}


def test_dominio_da_regua_congelado(monkeypatch):
    """O domínio que o A/B e a rodada dão a um token não segue a gramática da leitura.

    A M-52 vai trocar a gramática de `notacao.e_token_de_notacao`; se o `ocr_ab` seguisse a troca, o
    CER de notação mudaria de régua junto com a leitura que ele mede. Aqui a gramática da leitura é
    trocada por uma que aceita tudo, e o domínio da régua fica o de hoje.
    """
    from core import notacao, ocr_ab, rodada

    class _Lida:
        roteamento = [{"texto": "and the knight Nf3N", "dominio": "notation", "fonte": "glyph"}]

    def dominios():
        return {t: ocr_ab._dominio_do_token(t) for t in (*_DA_G9, *_DE_HOJE)}

    hoje = {**{t: "prose" for t in _DA_G9}, **_DE_HOJE}
    assert dominios() == hoje
    assert rodada._fracao_da_cadeia(_Lida(), "and the knight Nf3N")["por_motivo"] == {
        "dominio_notation": 16}

    tudo = re.compile(r".*")
    monkeypatch.setattr(notacao, "RE_LANCE_ESTRITO", tudo)
    monkeypatch.setattr(notacao, "RE_SINAL_DE_AVALIACAO", tudo)
    monkeypatch.setattr(notacao, "RE_NUMERO_DE_LANCE", tudo)
    monkeypatch.setattr(notacao, "RE_RESULTADO", tudo)
    assert notacao.e_token_de_notacao("and"), "a gramática da leitura não mudou: o teste não mede nada"
    assert dominios() == hoje, "o domínio da régua seguiu a gramática da leitura"

    # A conta de prosa da rodada também é régua: os quatro tokens são prosa (16 caracteres), na
    # linha que a cadeia leu como notação e na referência alinhada a ela.
    conta = rodada._fracao_da_cadeia(_Lida(), "and the knight Nf3N")
    assert conta["por_motivo"] == {"dominio_notation": 16}, conta
    assert conta["prosa_em_linha_de_notacao"] == 16, conta

