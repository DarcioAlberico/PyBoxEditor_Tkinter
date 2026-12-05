"""A contagem que decide a M-58 do motor de estrutura (o resgate pelo replay; ME-05b, PD-29).

    python scripts/medidas/contar_resgate.py documento.json [--json saida.json]

**Por que existe.** A M-58 resgataria o diagrama que o porteiro barrou quando a leitura candidata
dele (ME-05a) é igual à posição do replay, com a raiz aprovada e todos os lances `jogado_lido`. Antes
de implementá-la, conta-se num livro quantos barrados ao menos **casam com alguma posição da árvore**
do motor — um teto mais largo que a condição: com ≤ 1, a M-58 fica transferida (PD-29), e é este
script que a reabre num livro novo.

A entrada é o documento editorial lido com o motor ligado (`scripts/processar_editorial.py livro.pdf
--motor-de-estrutura marcar -o documento.json`): as figuras levam a candidata, e a árvore se
recalcula do documento (`editorial_adapters.estrutura_do_documento`). Barrado é a figura recortada
cuja candidata traz o motivo do porteiro.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))


def posicoes_da_arvore(estrutura) -> set:
    """Os `board_fen` de todas as posições das partidas: a raiz e a de depois de cada lance."""
    import chess

    posicoes: set = set()

    def andar(board, variante):
        for lance, filhas in zip(variante.lances, variante.filhas):
            for filha in filhas:
                andar(board.copy(stack=False), filha)
            board.push_san(lance.san)
            posicoes.add(board.board_fen())

    for partida in estrutura.partidas:
        board = chess.Board(partida.fen_inicial)
        posicoes.add(board.board_fen())
        andar(board, partida.principal)
    return posicoes


def barrados(documento) -> list[dict]:
    """As figuras que o porteiro mandou para o recorte e que têm a candidata."""
    saida = []
    for page in documento.pages:
        for block in page.blocks:
            valor = block.decision.value
            if not isinstance(valor, dict) or not isinstance(valor.get("candidate"), dict):
                continue
            candidata = valor["candidate"]
            if valor.get("origin") != "recorte" or not candidata.get("reason"):
                continue
            saida.append({"pagina": page.page_index + 1, "bloco": block.id,
                          "board_fen": str(candidata.get("fen") or "").split(" ")[0],
                          "motivo": candidata.get("reason")})
    return saida


def contar(documento) -> dict:
    from core.editorial_adapters import estrutura_do_documento

    lista = barrados(documento)
    posicoes = posicoes_da_arvore(estrutura_do_documento(documento))
    casam = [b for b in lista if b["board_fen"] and b["board_fen"] in posicoes]
    return {"barrados": len(lista), "posicoes_da_arvore": len(posicoes), "casam": len(casam),
            "m58": "transferida" if len(casam) <= 1 else "implementar", "lista": lista,
            "que_casam": casam}


def main(argv: Optional[list[str]] = None) -> int:
    from core.editorial_model import EditorialDocument

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("documento", type=Path)
    parser.add_argument("--json", type=Path, default=None)
    args = parser.parse_args(argv)
    resultado = contar(EditorialDocument.load_json(args.documento))
    texto = json.dumps(resultado, ensure_ascii=False, indent=1)
    if args.json:
        args.json.write_text(texto, encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in resultado.items() if k not in ("lista", "que_casam")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
