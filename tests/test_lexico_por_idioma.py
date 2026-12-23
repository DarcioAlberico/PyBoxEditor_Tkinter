"""O léxico da leitura segue o idioma do livro (PD-42).

A leitura e a janela carregavam o dicionário inglês sempre: num livro em português, 54% das palavras
certas apareciam como suspeitas. Aqui se confere a fábrica (`lexico.carregar_do_idioma`), que a
janela escolhe o idioma sem abrir pergunta, e que a exportação lê no idioma que o usuário marcou.
"""
import os
from types import SimpleNamespace

import pytest

from core import lexico, rodada
from ui.reconhecimento import Reconhecimento


@pytest.fixture(scope="module")
def portugues():
    return lexico.carregar_do_idioma("pt")


@pytest.mark.parametrize("palavra", [
    "posição", "Peões", "jogariam", "contra-ataque",        # a raiz e a flexão
    "Capablanca", "Kasparov",                               # os nomes, que o editor deixa de fora
    "zugzwang", "fianqueto", "contrajogo",                  # os termos de xadrez
    "idéia", "Idéias", "freqüente", "vôo", "heróico", "pára",   # antes do Acordo
])
def test_o_portugues_conhece_o_que_o_livro_imprime(portugues, palavra):
    assert portugues.conhece(palavra)


@pytest.mark.parametrize("palavra", ["reaiizar", "ganhnado", "posicáo", "the", "qüalquer"])
def test_o_portugues_segue_acusando_o_erro_de_leitura(portugues, palavra):
    assert not portugues.conhece(palavra)


def test_o_ingles_e_o_de_sempre():
    """O livro em inglês não pode mudar: a mesma lista, e sem a grafia antiga do português."""
    for idioma in ("en", None, "", "fr"):
        lex = lexico.carregar_do_idioma(idioma)
        assert lex == lexico.carregar() and lex.flexoes is None and not lex.grafia_antiga


def test_a_grafia_antiga_e_so_da_leitura():
    """O corretor do editor não pode passar a aceitar `idéia` num livro novo."""
    from core.editor.ortografia import Lexicos

    assert not Lexicos().carregar("pt").conhece("idéia")


def test_os_termos_sao_so_os_que_faltam():
    """Termo que o Hunspell ou os nomes já têm é linha morta na lista escrita à mão."""
    from core import afixos

    flexoes, nomes = afixos.carregar(lexico.CAMINHO_PT), lexico._ler(lexico.CAMINHO_NOMES)
    assert [t for t in lexico.TERMOS_DE_XADREZ_PT if flexoes.conhece(t) or t in nomes] == []


def test_a_lista_do_livro_entra_nos_dois_idiomas(tmp_path):
    lista = tmp_path / "livro.lexico.txt"
    lista.write_text("nimzovich\n", encoding="utf-8")
    for idioma in ("en", "pt"):
        lex = lexico.carregar_do_idioma(idioma, str(lista))
        assert lex.do_usuario == {"nimzovich"} and lex.idioma == idioma


def test_sem_o_pacote_do_portugues_nada_e_acusado(monkeypatch, tmp_path):
    monkeypatch.setattr(lexico, "CAMINHO_PT", str(tmp_path / "nada.gz"))
    lex = lexico.carregar_do_idioma("pt")
    assert lex.vazio and not lex.sinaliza


def test_a_regua_le_com_o_dicionario_do_livro():
    lex, identidade = rodada._lexico_da_regua("pt")
    assert lex.idioma == "pt" and not lex.do_usuario
    assert identidade["sha256_palavras"] == rodada._sha256_de_arquivo(lexico.CAMINHO_PT)


# ---------------------------------------------------------------------- a janela

@pytest.fixture
def carregados(monkeypatch):
    """A fábrica no lugar de um dublê barato, que anota o que foi pedido."""
    pedidos = []

    def carregar(idioma, caminho_usuario=None):
        pedidos.append(idioma)
        return lexico.Lexico(palavras={"x"}, idioma="pt" if idioma == "pt" else "en")
    monkeypatch.setattr(lexico, "carregar_do_idioma", carregar)
    return pedidos


def _sessao(da_camada, resposta=None, is_pdf=True):
    """`(reconhecimento, janela, perguntas)` com um documento aberto."""
    perguntas = []

    def idioma_do_livro(caminho, perguntar=True):
        if da_camada is not None or not perguntar:
            return da_camada, da_camada is not None
        perguntas.append(caminho)
        return resposta, False
    janela = SimpleNamespace(
        _lexico=None, _idioma=None, _cache_suspeitas=("velha", ["velha"]), _caminho_do_lexico=lambda: None,
        _idioma_do_livro=idioma_do_livro, session=SimpleNamespace(path="livro.pdf", is_pdf=is_pdf))
    return Reconhecimento(janela), janela, perguntas


def test_a_janela_le_o_idioma_na_camada_e_nao_pergunta(carregados):
    sessao, janela, perguntas = _sessao("pt")
    assert sessao.lexico_da_sessao().idioma == "pt"
    assert sessao.lexico_da_sessao() is janela._lexico
    assert carregados == ["pt"] and perguntas == []


def test_a_digitalizacao_abre_em_ingles_e_segue_a_resposta(carregados):
    """Desenhar a página não abre pergunta; quando uma ação a faz, o dicionário acompanha."""
    sessao, janela, perguntas = _sessao(None, resposta="pt")
    lex = sessao.lexico_da_sessao()
    assert lex.idioma == "en" and perguntas == []
    lex.do_usuario.add("botvinnik")
    assert sessao.idioma_da_sessao() == "pt" and perguntas == ["livro.pdf"]
    assert sessao.lexico_da_sessao().idioma == "pt"
    assert "botvinnik" in sessao.lexico_da_sessao().do_usuario
    assert janela._cache_suspeitas == (None, [])


def test_a_imagem_solta_fica_com_o_ingles(carregados):
    sessao, _janela, perguntas = _sessao("pt", is_pdf=False)
    assert sessao.lexico_da_sessao().idioma == "en" and perguntas == []


def test_o_pdf_que_nao_abre_fica_com_o_ingles(carregados):
    sessao, janela, _perguntas = _sessao(None)

    def quebra(*_a, **_k):
        raise RuntimeError("PDF estragado")
    janela._idioma_do_livro = quebra
    assert sessao.lexico_da_sessao().idioma == "en"


def test_a_exportacao_no_outro_idioma_nao_troca_o_da_sessao(carregados):
    sessao, janela, _perguntas = _sessao("en")
    sessao.lexico_da_sessao().do_usuario.add("botvinnik")
    da_exportacao = sessao.lexico_da_sessao("pt")
    assert da_exportacao.idioma == "pt" and "botvinnik" in da_exportacao.do_usuario
    assert sessao.lexico_da_sessao().idioma == "en" and janela._lexico.idioma == "en"
    assert sessao.lexico_da_sessao("en") is janela._lexico


def test_o_pacote_do_portugues_esta_na_lista_do_que_se_distribui():
    from scripts.verificar_empacotamento import RECURSOS_OBRIGATORIOS

    assert "pt.hunspell.gz" in {os.path.basename(str(r)) for r in RECURSOS_OBRIGATORIOS}
