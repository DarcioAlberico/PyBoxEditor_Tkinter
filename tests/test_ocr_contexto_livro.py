"""Regressões do OCR contextual usado na exportação de livros."""

import sys

from core import livro
from core.box_model import BoxEntry


def test_a_linha_contextual_e_casada_por_interseccao_de_coordenadas():
    linha = [BoxEntry("", 100, 200, 112, 230),
             BoxEntry("", 114, 200, 128, 230)]
    registros = [("texto certo", 0.91, (98, 198, 130, 232)),
                 ("outra coluna", 0.99, (500, 198, 540, 232))]

    assert livro._casar_linha_ocr(linha, registros, set()) == (
        0, "texto certo", 0.91)


def test_linha_detalhada_do_tesseract_mantem_o_contrato_de_casamento():
    linha = [BoxEntry("", 100, 200, 112, 230)]
    registros = [("texto certo", 0.91, (98, 198, 130, 232),
                  (("texto", 0.91, (98, 198, 118, 232)),))]

    assert livro._casar_linha_ocr(linha, registros, set()) == (
        0, "texto certo", 0.91)


def test_fragmento_curto_coberto_por_linha_contextual_e_descartado():
    linha = [BoxEntry("", 100, 200, 112, 230)]
    registros = [("Solutions", 0.96, (98, 198, 180, 232))]

    assert livro._parece_fragmento_ocr(linha, "S0l", registros)
    assert not livro._parece_fragmento_ocr(linha, "the", registros)


def test_glifo_isolado_nao_contamina_a_prosa_contextual():
    peca = chr(0x2654)
    base = "31. " + peca + "aidy - Ivkov 19..." + chr(0x2656) + "f3"
    contextual = "31. Saidy - Ivkov 19...Rf3"

    resultado = livro._preservar_glifos_de_xadrez(base, contextual)

    assert "Saidy" in resultado
    assert peca not in resultado.split("Saidy", 1)[0]
    assert chr(0x2656) in resultado


def test_glifos_sao_mesclados_na_palavra_por_coordenada():
    peca = chr(0x2655)
    base = "White 31. " + peca + "h5t and Saidy"
    contextual = "White 31. Qh5t and Saidy"
    detalhes = (
        ("White", 0.99, (100, 20, 150, 40)),
        ("31.", 0.99, (155, 20, 180, 40)),
        ("Qh5t", 0.99, (185, 20, 230, 40)),
        ("and", 0.99, (235, 20, 265, 40)),
        ("Saidy", 0.99, (270, 20, 320, 40)),
    )

    resultado = livro._preservar_glifos_por_palavra(
        base, contextual, [(10, 188.0, peca)], detalhes)

    assert resultado == "White 31. " + peca + "h5t and Saidy"


def test_glifo_falso_em_nome_e_descartado_na_mescla_por_coordenada():
    peca = chr(0x2654)
    base = "31. " + peca + "aidy - Ivkov"
    contextual = "31. Saidy - Ivkov"
    detalhes = (
        ("31.", 0.99, (100, 20, 120, 40)),
        ("Saidy", 0.99, (125, 20, 175, 40)),
        ("-", 0.99, (180, 20, 188, 40)),
        ("Ivkov", 0.99, (195, 20, 240, 40)),
    )

    resultado = livro._preservar_glifos_por_palavra(
        base, contextual, [(140, 150.0, peca)], detalhes)

    assert resultado == contextual


def test_glifo_de_promocao_fica_depois_do_sinal_de_igual():
    peca = chr(0x2655)
    base = "41. fxg1=" + peca + "+"
    contextual = "41. fxg1=W+"
    detalhes = (("41.", 0.99, (100, 20, 120, 40)),
                ("fxg1=W+", 0.99, (125, 20, 205, 40)))

    resultado = livro._preservar_glifos_por_palavra(
        base, contextual, [(9, 180.0, peca)], detalhes)

    assert resultado == "41. fxg1=" + peca + "+"


def test_corretor_contextual_corrige_erros_frequentes_sem_mudar_nome():
    resultado = livro._corrigir_prosa_contextual(
        "the full poinc. A beauciful move, but wuld rhe queen")

    assert "full point" in resultado
    assert "beautiful move" in resultado
    assert "would the queen" in resultado
    assert livro._corrigir_prosa_contextual("Jianu Saidy") == "Jianu Saidy"
    # `che`, `chen`, `chis`, `arc`, `payers` e `pointe` saíram da tabela (ME-00b, M-61):
    # sobre a camada limpa do Dvoretsky eles trocavam nome e palavra certa (`Zhu Chen`).
    assert livro._corrigir_prosa_contextual("Zhu Chen and Che played an arc") == \
        "Zhu Chen and Che played an arc"


def test_corretor_contextual_so_troca_palavra_toda_em_minusculas():
    """A tabela direta vale só em token todo em minúsculas (ME-00b, M-61): `Whice` no
    começo da frase fica, como o `IC` de um torneio não vira `IT`."""
    resultado = livro._corrigir_prosa_contextual(
        "whice exploits the outpost; Whice earns one poinc at the IC."
    )

    assert resultado == "white exploits the outpost; Whice earns one point at the IC."


def test_corretor_nao_toca_token_com_figurina():
    """O token com figurina fica com a cadeia (ME-00b, M-61): a figurina falsa colada à
    palavra (`♗tisfaction`) só saía quando a parte lexical corrigia o resto, e essa parte
    não olha mais token com figurina ou dígito."""
    resultado = livro._corrigir_prosa_contextual(
        "immediate tactical ♗tisfaction. tisfaction"
    )

    assert resultado == "immediate tactical ♗tisfaction. satisfaction"


def test_corretor_corrige_erros_de_prosa_contextuais_observados_no_aagaard():
    resultado = livro._corrigir_prosa_contextual(
        "where a a strike is likely; it ss actually a chance "
        "to apitalise while men remain an the bench."
    )

    assert resultado == (
        "where a strike is likely; it is actually a chance "
        "to capitalise while men remain on the bench."
    )


def test_corretor_reinsere_espacos_perdidos_em_prosa_do_aagaard():
    resultado = livro._corrigir_prosa_contextual(
        "Blackhasto find a move; thiswas strongattack andas the defence "
        "was not ready; Blackreturnsby committing the same mistake."
    )

    assert resultado == (
        "Black has to find a move; this was strong attack and as the defence "
        "was not ready; Black returns by committing the same mistake."
    )


def test_corretor_remove_repeticoes_de_artigo_e_letra_do_aagaard():
    resultado = livro._corrigir_prosa_contextual(
        "a a child; allowed a a nice finish; had a a strong attack; "
        "with a a gain of tempo; When I I finally met Artur; Aack and Defence."
    )

    assert resultado == (
        "a child; allowed a nice finish; had a strong attack; "
        "with a gain of tempo; When I finally met Artur; Attack and Defence."
    )


def test_corretor_remove_espaco_antes_de_pontuacao():
    resultado = livro._corrigir_prosa_contextual(
        "The rook was on c1 , but 21.♖h1 ! was possible; play ...d6 next."
    )

    assert resultado == (
        "The rook was on c1, but 21.♖h1! was possible; play ...d6 next."
    )


def test_corretor_recola_casa_separada_da_figurina():
    resultado = livro._corrigir_prosa_contextual(
        "The move 17.♖e 1! was followed by 20.♖ h 1!? in the variation."
    )

    assert resultado == (
        "The move 17.♖e1! was followed by 20.♖h1!? in the variation."
    )


def test_corretor_corrige_erros_curto_de_prosa_observados_no_aagaard():
    resultado = livro._corrigir_prosa_contextual(
        "Againnot the most aggressive option; utonce the pawn is surrendered. "
        "Below ! have given a short narrative about how the zame continued."
    )

    assert resultado == (
        "Again not the most aggressive option; once the pawn is surrendered. "
        "Below I have given a short narrative about how the game continued."
    )
    assert livro._corrigir_frases_de_prosa("Below ! have continued.") == (
        "Below I have continued."
    )


def test_correcao_de_frase_atravessa_quebra_de_linha_do_paragrafo():
    linhas = [
        livro.Linha(0, 0, 10, "though it", 0),
        livro.Linha(20, 0, 10, "ss actually a mistake", 0),
    ]

    paragrafo = livro._paragrafo_de(linhas)

    assert paragrafo.texto == "though it is actually a mistake"


def test_trocas_diretas_nao_dependem_do_vocabulario_de_frequencia(monkeypatch):
    # A tabela desta fonte vale sem `wordfreq`: o corretor não usa mais vocabulário de
    # frequência nenhum (a busca aproximada saiu na ME-00b do motor de estrutura).
    monkeypatch.setitem(sys.modules, "wordfreq", None)
    monkeypatch.setitem(sys.modules, "rapidfuzz", None)

    resultado = livro._corrigir_prosa_contextual("whice exploits rhe outpost; a nice movc")

    assert resultado == "white exploits the outpost; a nice movc"
