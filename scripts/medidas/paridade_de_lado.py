"""A paridade de lado do motor de estrutura (M-24; ME-05b, limiar 3) com o conjunto versionado.

    python scripts/medidas/paridade_de_lado.py livro.pdf --conjunto benchmarks/estrutura/lados_dvoretsky.json
    python scripts/medidas/paridade_de_lado.py yusupov.pdf --caminho ocr --paginas 30-45 \\
        --conjunto benchmarks/estrutura/lados_yusupov.json [--json saida.json]

**Por que existe.** O conjunto de conferência do lado (`benchmarks/estrutura/lados_*.json`, gravado pelo
`medir_estrutura.py --lados` na ME-00c e recontado na ME-00e) lista cada figura cujo lado veio da
legenda (a letra W/B do Dvoretsky, o triângulo do Yusupov), com o lado do primeiro lance numerado
depois dela. A M-24 diz que a legenda vence o lance: o lado que a ligação escolhe para essas figuras
tem de ser o da legenda — também nas que o conjunto dá como "discordam" (o lance é de uma hipótese do
outro lado) —, sem nenhum `lado_sugerido` contra ela, e o motor não escreve na `Figura`. Este script
lê o livro pelo mesmo caminho do conjunto, roda o `estruturar` em `marcar` e confere figura por figura,
casando pela página (a partir de 1) e pela ordem da figura na página, como o conjunto as numera.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path
from typing import Optional

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))


def numeracao_das_figuras(paginas) -> dict:
    """`(número da página, ordem do bloco)` → `(página a partir de 1, ordem da figura na página)`: a
    numeração do conjunto (`medir_estrutura.lados_pela_legenda`), que conta toda figura da página."""
    from core.pagina import Figura

    saida = {}
    for pagina in paginas:
        na_pagina = 0
        for ordem, bloco in enumerate(pagina.blocos):
            if isinstance(bloco, Figura):
                na_pagina += 1
                saida[(int(pagina.numero), ordem)] = (int(pagina.numero) + 1, na_pagina)
    return saida


def paridade(paginas, conjunto: dict, idioma: str = "en") -> dict:
    """A paridade das figuras do conjunto com o lado que a ligação escolhe; e se alguma `Figura` mudou."""
    from core.estrutura import da_pagina
    from core.estrutura.motor import estruturar

    antes = copy.deepcopy([[(b.fen, getattr(b, "lado_a_jogar", None), getattr(b, "lado_origem", ""))
                            for b in p.blocos if hasattr(b, "fen")] for p in paginas])
    itens, chaves = da_pagina.itens_e_chaves(paginas)
    estrutura = estruturar(itens, idioma=idioma, modo="marcar")
    depois = [[(b.fen, getattr(b, "lado_a_jogar", None), getattr(b, "lado_origem", ""))
               for b in p.blocos if hasattr(b, "fen")] for p in paginas]
    numeracao = numeracao_das_figuras(paginas)
    por_figura = {numeracao[chaves[lig.figura]]: lig for lig in estrutura.ligacoes
                  if chaves[lig.figura] in numeracao}
    sugeridos = {numeracao[chaves[s.ancora.item]]: s.alternativas[0] for s in estrutura.suspeitas
                 if s.codigo == "lado_sugerido" and 0 <= s.ancora.item < len(chaves)
                 and chaves[s.ancora.item] in numeracao}
    linhas, divergem = [], []
    for figura in conjunto["figuras"]:
        chave = (figura["pagina"], figura["figura"])
        ligacao = por_figura.get(chave)
        lado = ligacao.lado if ligacao is not None else None
        linha = {"pagina": chave[0], "figura": chave[1], "legenda": figura["legenda"],
                 "primeiro_lance": figura["primeiro_lance"], "lado_do_motor": lado,
                 "lado_sugerido": sugeridos.get(chave)}
        linhas.append(linha)
        if lado != figura["legenda"] or linha["lado_sugerido"] is not None:
            divergem.append(linha)
    com_lance = [x for x in linhas if x["primeiro_lance"]]
    discordantes = [x for x in com_lance if x["primeiro_lance"] != x["legenda"]]
    return {
        "contagem": {
            "legendas": len(linhas),
            "ligadas": sum(1 for x in linhas if x["lado_do_motor"] is not None),
            "lado_igual_a_legenda": sum(1 for x in linhas if x["lado_do_motor"] == x["legenda"]),
            "com_lance_numerado": len(com_lance),
            "discordam_no_conjunto": len(discordantes),
            "discordantes_com_o_lado_da_legenda": sum(1 for x in discordantes
                                                       if x["lado_do_motor"] == x["legenda"]),
            "lado_sugerido_contra_a_legenda": sum(1 for x in linhas if x["lado_sugerido"] is not None),
            "figuras_mudadas_pelo_motor": sum(1 for a, d in zip(antes, depois) if a != d),
        },
        "divergem": divergem,
    }


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--conjunto", type=Path, required=True)
    parser.add_argument("--caminho", choices=("camada", "ocr"), default="camada")
    parser.add_argument("--paginas", default=None, help="intervalo a partir de 1, como 30-45")
    parser.add_argument("--idioma", default="en")
    parser.add_argument("--json", type=Path, default=None)
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    from scripts.medidas.medir_estrutura import ler_livro

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = construir_parser().parse_args(argv)
    paginas = None
    if args.paginas:
        inicio, _sep, fim = args.paginas.partition("-")
        paginas = list(range(int(inicio) - 1, int(fim or inicio)))
    conjunto = json.loads(args.conjunto.read_text(encoding="utf-8"))
    lidas = ler_livro(args.pdf, args.caminho, paginas, args.idioma)
    saida = {"livro": {"arquivo": args.pdf.name,
                       "sha256": hashlib.sha256(args.pdf.read_bytes()).hexdigest()},
             "conjunto": args.conjunto.name, "caminho": args.caminho, "paginas": args.paginas or "todas",
             **paridade(lidas, conjunto, args.idioma)}
    print(json.dumps(saida["contagem"], ensure_ascii=False))
    for linha in saida["divergem"]:
        print("  diverge:", json.dumps(linha, ensure_ascii=False))
    if args.json:
        args.json.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
