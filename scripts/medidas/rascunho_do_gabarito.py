"""O rascunho do gabarito de estrutura das 4 páginas do corpus, gerado pelo programa (ME-01, M-07).

    python scripts/medidas/rascunho_do_gabarito.py            # grava benchmarks/estrutura/<página>.json

**Por que existe.** O gabarito de estrutura é do usuário (D-1): ele confere cada exemplo contra o
impresso, e só `conferido: true` conta. Para que conferir custe menos que anotar do zero, o programa
escreve um **rascunho**, com `conferido: false` — o instrumento **não conta** página não conferida. De
cada linha da referência de texto (`benchmarks/corpus_v2/references/`) sai um parágrafo, só com o
prefixo de até 30 caracteres e o SHA-256 do texto (o formato não leva texto de livro); a função se
estima pela notação ancorada (M-50) e pela profundidade dos parênteses — `principal` com lance fora de
parêntese, `variante` só dentro, `misto` com mais da metade de prosa, `comentario` sem lance —; as
partidas, pela árvore do motor (`core/estrutura/arvore.py`). As 4 páginas começam no meio da partida,
sem `1.` nem diagrama de raiz: quase nada joga nelas, e as partidas do rascunho saem vazias. Os
diagramas ficam para o usuário (a referência de texto não tem o FEN).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from scripts import validar_gabarito_estrutura as vg  # noqa: E402

_YUSUPOV = ("Artur Yusupov - Chess Evolution 1 - The Fundamentals (Quality Chess 2011) - editable/"
            "Artur Yusupov - Chess Evolution 1 - The Fundamentals (Quality Chess 2011) - editable.pdf")
#: As 4 páginas: o id, a referência, o PDF (relativo a `PDF/`) e o índice da página.
PAGINAS = {
    "aagaard-calculation-p030": ("aagaard_calculation_p030.txt",
                                 "Aagaard - Grandmaster Preparation - Calculation (2012) (2)/"
                                 "Aagaard - Grandmaster Preparation - Calculation (2012) (2).pdf", 30),
    "nunn-rook-endings-p237": ("nunn_rook_endings_p237.txt",
                               "Nunn - Secrets of Rook Endings (1999)/Nunn - Secrets of Rook Endings (1999).pdf", 237),
    "yusupov-evolution-1-p034": ("yusupov_evolution_1_p034.txt", _YUSUPOV, 34),
    "yusupov-evolution-1-p047": ("yusupov_evolution_1_p047.txt", _YUSUPOV, 47),
}


def _funcao(texto: str, toks, sim) -> tuple[str, int]:
    """A função estimada e a profundidade de um parágrafo, pela notação ancorada."""
    profundidade, fora, dentro = 0, 0, 0
    menor = None
    for t, s in zip(toks, sim):
        if t.tipo == "abre":
            profundidade += 1
        elif t.tipo == "fecha":
            profundidade = max(0, profundidade - 1)
        elif t.tipo == "lance" and s:
            menor = profundidade if menor is None else min(menor, profundidade)
            if profundidade == 0:
                fora += 1
            else:
                dentro += 1
    if not fora and not dentro:
        return "comentario", 0
    palavras = re.findall(r"[^\W\d_]{3,}", texto)
    if len(palavras) > (fora + dentro):
        return "misto", menor or 0
    return ("principal" if fora else "variante"), menor or 0


def rascunho(pid: str) -> dict:
    from core.estrutura import arvore
    from core.estrutura.itens import ItemDeTexto, Sinais
    from core.estrutura.replay import ancorados
    from core.estrutura.tokens import tokens
    from scripts.medidas.relatorio_de_estrutura import jogo_da_partida

    referencia, pdf, pagina = PAGINAS[pid]
    linhas = [linha for linha in (RAIZ / "benchmarks" / "corpus_v2" / "references" / referencia)
              .read_text(encoding="utf-8").splitlines() if linha.strip()]
    sinais = Sinais(None, None, None, None, "", "imagem", "")
    itens = [ItemDeTexto(linha, (pagina, k), sinais) for k, linha in enumerate(linhas)]
    estrutura = arvore.arvore_do_livro(itens)
    paragrafos = []
    for k, linha in enumerate(linhas):
        toks = tokens(linha)
        funcao, profundidade = _funcao(linha, toks, ancorados(linha, toks))
        paragrafos.append({"pagina": pagina, "indice": k, "prefixo": linha[:vg.PREFIXO_MAXIMO],
                           "sha": vg.sha_do_texto(linha), "caixa": None, "funcao": funcao,
                           "profundidade": profundidade, "partida": None})
    partidas = []
    for n, partida in enumerate((p for p in estrutura.partidas if p.principal.lances), 1):
        jogo = jogo_da_partida(partida)
        board = jogo.board()
        partidas.append({"id": f"p{n}", "pgn": str(jogo),
                         "inicio": {"fen": board.fen(), "numero": board.fullmove_number,
                                    "lado": "w" if board.turn else "b", "pilha": []},
                         "continua_em": None})
    return {"exemplo": pid, "livro": {"arquivo": pdf}, "referencia": referencia, "paginas": [pagina],
            "conferido": False, "conferido_por": None, "paragrafos": paragrafos, "diagramas": [],
            "partidas": partidas, "exercicios": []}


def main() -> int:
    for pid in PAGINAS:
        gabarito = rascunho(pid)
        erros = vg.validar(gabarito, vg.referencia_de(gabarito))
        destino = RAIZ / "benchmarks" / "estrutura" / f"{pid}.json"
        destino.write_text(json.dumps(gabarito, ensure_ascii=False, indent=1) + "\n", encoding="utf-8",
                           newline="\n")
        funcoes = {}
        for p in gabarito["paragrafos"]:
            funcoes[p["funcao"]] = funcoes.get(p["funcao"], 0) + 1
        print(f"{destino.name}: {len(gabarito['paragrafos'])} parágrafos {funcoes}, "
              f"{len(gabarito['partidas'])} partidas; {'ok' if not erros else erros}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
