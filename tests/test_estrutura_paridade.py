"""
A função única não muda o que o editor e o OCR fazem (ME-03 do motor de estrutura, M-46).

A ME-03 tira as primitivas de texto da notação de `core/editor/xadrez.py` e de
`core/notacao.py` para `core/estrutura/`. Antes de mexer, `scripts/medidas/gravar_paridade.py`
gravou em `tests/dados/estrutura/paridade.jsonl` o que cada função devolvia — os tokens, a
linha de jogo, a validação, a posição, o PGN, marcar lances e NAGs, as conversões de figurina,
o custo da troca e o melhor lance legal —, **com os defeitos de hoje**. Este teste roda tudo
de novo e compara.

Uma linha que muda de propósito (a ME-03b e a ME-04a corrigem os defeitos) leva `desvio`
(um requisito da lista fechada; dois, juntos por `+`, quando a ME-09 mudou o PGN de uma linha que já
tinha desvio), `saida_desvio` e o `teste` que prova o desvio. O teste
falha quando a linha sem marca difere de `saida`; quando a marcada difere de `saida_desvio`;
quando o requisito está fora da lista; quando o teste citado não existe; e quando a marca
está morta (a saída voltou à de antes).
"""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from scripts.medidas import gravar_paridade as paridade  # noqa: E402

#: Os desvios que a série admite (spec §4.2): fora desta lista, mudança é regressão.
DESVIOS_ADMITIDOS = {"M-20", "M-21", "M-49", "M-50", "M-12", "M-13", "M-10", "M-41"}


def _linhas(caminho: Path) -> tuple[dict, list[dict]]:
    linhas = [json.loads(linha) for linha in caminho.read_text(encoding="utf-8").splitlines()
              if linha.strip()]
    return linhas[0]["cabecalho"], linhas[1:]


def _teste_existe(nodeid: str) -> bool:
    arquivo, _sep, nome = nodeid.partition("::")
    caminho = RAIZ / arquivo
    if not caminho.is_file():
        return False
    arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    nomes = {n.name for n in arvore.body if isinstance(n, ast.FunctionDef)}
    for classe in arvore.body:
        if isinstance(classe, ast.ClassDef) and classe.name.startswith("Test"):
            nomes |= {n.name for n in classe.body if isinstance(n, ast.FunctionDef)}
    return nome.split("[")[0] in nomes


def test_a_tabela_cobre_todos_os_casos():
    cabecalho, linhas = _linhas(paridade.TABELA)
    assert cabecalho["casos"] == len(linhas)
    gravados = {linha["id"] for linha in linhas}
    assert {caso["id"] for caso in paridade.casos()} == gravados


@pytest.mark.parametrize("linha", _linhas(paridade.TABELA)[1], ids=lambda linha: linha["id"])
def test_paridade(linha):
    agora = paridade.calcular(linha)
    if "desvio" not in linha:
        assert agora == linha["saida"], f"{linha['id']}: a saída mudou sem `desvio` marcado"
        return
    assert all(d in DESVIOS_ADMITIDOS for d in linha["desvio"].split("+")), f"desvio fora da lista: {linha['desvio']}"
    assert _teste_existe(linha["teste"]), f"o teste do desvio não existe: {linha['teste']}"
    assert agora != linha["saida"], f"{linha['id']}: marca morta (a saída voltou à antiga)"
    assert agora == linha["saida_desvio"], f"{linha['id']}: o desvio não é o marcado"


@pytest.mark.slow
def test_paridade_do_kasparov():
    """O EPUB do Kasparov inteiro, contra a tabela gravada fora do git."""
    tabela, epub = paridade.tabela_do_kasparov(), paridade.kasparov_epub()
    if not tabela.exists() or not epub.exists():
        pytest.skip("sem o Kasparov ou sem a tabela dele nesta máquina")
    _cabecalho, linhas = _linhas(tabela)
    agora = {caso["id"]: caso for caso in paridade.casos_do_kasparov(epub)}
    for linha in linhas:
        assert agora[linha["id"]]["saida"] == linha["saida"], linha["id"]


def test_identidade_dos_reexportados():
    """O editor e o OCR reexportam os nomes do núcleo, e não cópias: `monkeypatch` de uma
    primitiva se faz no módulo do núcleo, e vale para os dois."""
    from core import notacao
    from core.editor import xadrez
    from core.estrutura import tokens

    assert xadrez.FIGURINAS is notacao.FIGURINAS is tokens.FIGURINAS
    assert notacao.GLIFOS_DE_XADREZ is tokens.GLIFOS_DE_XADREZ
    for nome in ("FIGURINA_DA_LETRA", "NAGS_AMBIGUOS", "Token", "tokens", "lance_em_san",
                 "_codigo_do_simbolo", "_RE_TOKEN", "_PECAS"):
        assert getattr(xadrez, nome) is getattr(tokens, nome), nome
    from core.estrutura import cabecalho
    assert xadrez._RE_CABECALHO is cabecalho.RE_CABECALHO
    from core.estrutura import replay
    assert xadrez.Linha is replay.LinhaDeJogo
    for nome in ("custo_da_troca", "CUSTO_INSERIR", "CUSTO_REMOVER", "_jogar", "_novo_board",
                 "_posicao_do_fen"):
        assert getattr(xadrez, nome) is getattr(replay, nome), nome
    assert notacao.custo_da_troca is replay.custo_da_troca


def test_desempate_por_prefixo_obrigatorio(monkeypatch):
    """`melhor_lance_legal` do núcleo não tem padrão para o desempate: o editor pede `True`
    e o OCR `False`, e as duas cópias de antes já eram funções diferentes (M-46)."""
    import chess

    from core import notacao
    from core.editor import xadrez
    from core.estrutura import replay

    board = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3")
    with pytest.raises(TypeError):
        replay.melhor_lance_legal(board, "Bb6", None)
    pedidos = []
    original = replay.melhor_lance_legal

    def espiao(*args, **kwargs):
        pedidos.append(kwargs["desempate_por_prefixo"])
        return original(*args, **kwargs)
    monkeypatch.setattr(replay, "melhor_lance_legal", espiao)
    # O editor chama o núcleo pelo nome que importou; o `notacao`, pelo módulo.
    monkeypatch.setattr(xadrez, "_melhor_lance_legal", espiao)
    assert xadrez.melhor_lance_legal(board, "Bb6")[0] == "Bb5"
    melhor, empatados, _custo = notacao._melhor_lance_legal(board, "Bb6", [1.0] * 3)
    assert pedidos == [True, False]
    assert len(empatados) > 1


def test_segundo_tempo():
    """O segundo tempo da função única (M-82): `segmentos`, `posicao_apos`, `validar`, `sugerir`,
    `legenda_sugerida`, o índice e o PGN do editor saem da árvore do núcleo, e a tabela de paridade
    só difere nas linhas marcadas com um desvio da lista fechada."""
    _cabecalho, linhas = _linhas(paridade.TABELA)
    do_editor = [linha for linha in linhas if linha["funcao"] in ("cenario", "indice_partidas")]
    assert len(do_editor) >= 20
    for linha in do_editor:
        agora = paridade.calcular(linha)
        if "desvio" in linha:
            assert all(d in DESVIOS_ADMITIDOS for d in linha["desvio"].split("+")), linha["id"]
            assert agora == linha["saida_desvio"], linha["id"]
        else:
            assert agora == linha["saida"], linha["id"]
