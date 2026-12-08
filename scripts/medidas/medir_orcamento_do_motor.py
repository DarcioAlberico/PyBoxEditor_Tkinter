"""O orçamento do motor de estrutura (L-16): o `estruturar` contra o `extrair` do PDF nascido digital.

    python scripts/medidas/medir_orcamento_do_motor.py "PDF/Dvoretsky…/….pdf" --json l16.json

**Por que existe** (ME-05b do motor de estrutura, L-16 da spec). O teto do motor é uma fração do
tempo da leitura do livro (≤ 10% do `pdf_nativo.extrair` no Dvoretsky) e um pico de memória extra
(≤ 150 MB). Até a ME-05b ele se media por scripts de sessão, cada um do seu jeito; este fixa o
método, para a base e o depois saírem do mesmo instrumento:

- o `extrair` do livro, uma vez (`diagramas="recorte"`, como a fachada da camada), cronometrado;
- os itens pela `da_pagina.itens_e_chaves`, e o `estruturar` em `marcar` sobre eles `--vezes`
  vezes, valendo **o melhor**: a fração é ele dividido pelo `extrair` da mesma rodada;
- o pico do `tracemalloc` numa passada à parte (ele deixa tudo mais lento, M-43);
- o SHA-256 de uma forma canônica da `EstruturaDoLivro` inteira (L-02: um corte de custo não muda
  a saída). A forma canônica ordena os dicionários e os conjuntos, cuja ordem de iteração pode mudar
  de um processo para outro, e guarda a ordem das tuplas e das listas.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import platform
import sys
import time
import tracemalloc
from pathlib import Path
from typing import Any, Optional

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

#: O teto da L-16: a fração do `extrair` e o pico extra em MB.
TETO_DA_FRACAO = 0.10
TETO_DO_PICO_MB = 150.0


def canonico(valor: Any) -> Any:
    """Uma forma do valor que se compara entre processos: dataclasses por nome e campos,
    dicionários e conjuntos ordenados pela forma canônica dos elementos."""
    if dataclasses.is_dataclass(valor) and not isinstance(valor, type):
        return (type(valor).__name__,
                tuple((f.name, canonico(getattr(valor, f.name))) for f in dataclasses.fields(valor)))
    if isinstance(valor, dict):
        return ("dict", tuple(sorted(((canonico(k), canonico(v)) for k, v in valor.items()), key=repr)))
    if isinstance(valor, (set, frozenset)):
        return ("set", tuple(sorted((canonico(x) for x in valor), key=repr)))
    if isinstance(valor, (list, tuple)):
        return (type(valor).__name__, tuple(canonico(x) for x in valor))
    if isinstance(valor, float):
        return repr(valor)
    return valor


def sha_da_estrutura(estrutura: Any) -> str:
    return hashlib.sha256(repr(canonico(estrutura)).encode("utf-8")).hexdigest()


def medir(pdf: Path, vezes: int = 3, idioma: str = "en") -> dict:
    from core import pdf_nativo
    from core.estrutura import da_pagina
    from core.estrutura.motor import estruturar

    t0 = time.perf_counter()
    paginas = pdf_nativo.extrair(str(pdf), diagramas="recorte").paginas
    t_extrair = time.perf_counter() - t0
    itens, _chaves = da_pagina.itens_e_chaves(paginas)
    tempos, estrutura = [], None
    for _ in range(max(1, vezes)):
        t0 = time.perf_counter()
        estrutura = estruturar(itens, idioma=idioma, modo="marcar")
        tempos.append(time.perf_counter() - t0)
    tracemalloc.start()
    estruturar(itens, idioma=idioma, modo="marcar")
    pico = tracemalloc.get_traced_memory()[1] / 2**20
    tracemalloc.stop()
    melhor = min(tempos)
    return {
        "pdf": pdf.name, "paginas": len(paginas), "itens": len(itens),
        "t_extrair_s": round(t_extrair, 2), "t_estruturar_s": [round(t, 3) for t in tempos],
        "melhor_s": round(melhor, 3), "fracao": round(melhor / t_extrair, 4),
        "pico_mb": round(pico, 1), "sha": sha_da_estrutura(estrutura),
        "partidas": len(estrutura.partidas), "suspeitas": len(estrutura.suspeitas),
        "jogado_lido": estrutura.contagens.get("jogado_lido", 0),
        "passa": melhor / t_extrair <= TETO_DA_FRACAO and pico <= TETO_DO_PICO_MB,
        "python": platform.python_version(),
    }


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", type=Path, help="o PDF nascido digital (o Dvoretsky na L-16)")
    parser.add_argument("--vezes", type=int, default=3, help="quantas vezes o estruturar roda (vale o melhor)")
    parser.add_argument("--idioma", default="en", help="o idioma da prosa do livro")
    parser.add_argument("--json", type=Path, help="grava o resultado neste arquivo")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = construir_parser().parse_args(argv)
    resultado = medir(args.pdf, args.vezes, args.idioma)
    texto = json.dumps(resultado, ensure_ascii=False, indent=1)
    sys.stdout.write(texto + "\n")
    if args.json:
        args.json.write_text(texto + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
