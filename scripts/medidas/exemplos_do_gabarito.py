"""O sorteio dos exemplos do gabarito do agente no Dvoretsky pela camada (ME-01 do motor de estrutura, M-74).

    python scripts/medidas/exemplos_do_gabarito.py "PDF/Dvoretsky…/….pdf" --pacote pasta_fora_do_git

**Por que existe.** O gabarito do agente são 20 **exemplos** da camada do Dvoretsky (o texto e o FEN são
exatos), cada um do diagrama até o próximo delimitador (outro diagrama ou um título), sorteados por
semente entre capítulos. Metade é **aberta**: este script a sorteia com a semente pública, um exemplo
por capítulo, e grava no git só a lista — página, índice, prefixo de até 30 caracteres, SHA do texto e
caixa de cada parágrafo, e o diagrama (`benchmarks/estrutura/gabarito_do_agente/sorteio_aberto.json`).
O **pacote** para quem anota, com o texto dos parágrafos, vai a uma pasta fora do git (`--pacote`): é o
que se entrega às duas anotações cegas, sem nada da saída do motor. A outra metade é **trancada**:
uma sessão anotadora a sorteia entre os capítulos que sobram, com o sal do usuário (`--sal`), e quem
implementa não sabe quais são.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from pathlib import Path
from typing import Optional

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from scripts import validar_gabarito_estrutura as vg  # noqa: E402

SEMENTE_ABERTA = 74
EXEMPLOS_ABERTOS = 10
_RE_CAPITULO = re.compile(r"^Chapter (\d+)\b")
_RE_LANCE_NUMERADO = re.compile(r"\d{1,3}\.(?:\.\.)?\s?[KQRBN♔♕♖♗♘a-hO0]")


def exemplos(paginas) -> list[dict]:
    """Os exemplos do livro: de cada diagrama com FEN até o próximo diagrama ou título, com o capítulo
    (o último título "Chapter N") e só os que têm algum lance numerado."""
    from core.pagina import Figura, Paragrafo

    saida, atual, capitulo = [], None, 0
    for pagina in paginas:
        for indice, bloco in enumerate(pagina.blocos):
            if isinstance(bloco, Paragrafo) and bloco.titulo:
                m = _RE_CAPITULO.match(bloco.texto.strip())
                if m:
                    capitulo = int(m.group(1))
                atual = None
                continue
            if isinstance(bloco, Figura):
                atual = None
                if bloco.fen:
                    atual = {"capitulo": capitulo, "paginas": [pagina.numero + 1],
                             "diagrama": {"pagina": pagina.numero + 1, "fen": bloco.fen,
                                          "caixa": list(bloco.caixa) if bloco.caixa else None,
                                          "orientacao": "brancas" if bloco.orientacao == "branca" else "pretas"},
                             "paragrafos": []}
                    saida.append(atual)
                continue
            if atual is not None and isinstance(bloco, Paragrafo) and bloco.texto.strip():
                if pagina.numero + 1 not in atual["paginas"]:
                    atual["paginas"].append(pagina.numero + 1)
                atual["paragrafos"].append({"pagina": pagina.numero + 1, "indice": indice, "texto": bloco.texto,
                                            "caixa": list(bloco.caixa) if getattr(bloco, "caixa", None) else None})
    return [e for e in saida if e["capitulo"] and any(_RE_LANCE_NUMERADO.search(p["texto"]) for p in e["paragrafos"])]


def sortear(todos: list[dict], semente: int, quantos: int, fora: set = frozenset()) -> list[dict]:
    """Um exemplo por capítulo, em capítulos distintos e fora de `fora`, pela semente."""
    sorteio = random.Random(semente)
    capitulos = sorted({e["capitulo"] for e in todos} - set(fora))
    sorteio.shuffle(capitulos)
    escolhidos = []
    for capitulo in capitulos[:quantos]:
        do_capitulo = [e for e in todos if e["capitulo"] == capitulo]
        escolhidos.append(sorteio.choice(do_capitulo))
    return escolhidos


def _sem_texto(exemplo: dict, nome: str) -> dict:
    return {"exemplo": nome, "capitulo": exemplo["capitulo"], "paginas": exemplo["paginas"],
            "diagrama": exemplo["diagrama"],
            "paragrafos": [{"pagina": p["pagina"], "indice": p["indice"], "prefixo": p["texto"][:vg.PREFIXO_MAXIMO],
                            "sha": vg.sha_do_texto(p["texto"]), "caixa": p["caixa"]} for p in exemplo["paragrafos"]]}


def main(argv: Optional[list[str]] = None) -> int:
    from core import pdf_nativo

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--pacote", type=Path, required=True, help="pasta fora do git para o texto dos exemplos")
    parser.add_argument("--sal", default=None, help="o sal do usuário: sorteia os trancados (sessão anotadora)")
    args = parser.parse_args(argv)
    todos = exemplos(pdf_nativo.extrair(str(args.pdf), diagramas="recorte").paginas)
    abertos = sortear(todos, SEMENTE_ABERTA, EXEMPLOS_ABERTOS)
    if args.sal:
        semente = int(hashlib.sha256(args.sal.encode("utf-8")).hexdigest()[:12], 16)
        escolhidos = sortear(todos, semente, EXEMPLOS_ABERTOS, fora={e["capitulo"] for e in abertos})
        prefixo = "trancado"
    else:
        escolhidos, prefixo = abertos, "aberto"
    args.pacote.mkdir(parents=True, exist_ok=True)
    nomes = [f"dvoretsky-{prefixo}-{k:02d}" for k in range(1, len(escolhidos) + 1)]
    (args.pacote / f"pacote_{prefixo}.json").write_text(json.dumps(
        [{"exemplo": nome, **e} for nome, e in zip(nomes, escolhidos)], ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8", newline="\n")
    if not args.sal:
        destino = RAIZ / "benchmarks" / "estrutura" / "gabarito_do_agente"
        destino.mkdir(parents=True, exist_ok=True)
        sorteio = {"livro": args.pdf.name, "semente": SEMENTE_ABERTA,
                   "exemplos": [_sem_texto(e, n) for n, e in zip(nomes, escolhidos)]}
        (destino / "sorteio_aberto.json").write_text(json.dumps(sorteio, ensure_ascii=False, indent=1) + "\n",
                                                     encoding="utf-8", newline="\n")
    print(f"{len(todos)} exemplos no livro; {len(escolhidos)} {prefixo}s, capítulos "
          f"{sorted(e['capitulo'] for e in escolhidos) if not args.sal else '(ocultos)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
