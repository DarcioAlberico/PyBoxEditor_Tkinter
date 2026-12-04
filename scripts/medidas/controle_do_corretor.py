"""O controle negativo do corretor de prosa: quantas palavras certas a parte lexical troca.

    python scripts/medidas/controle_do_corretor.py                   # os PDFs da PD-20
    python scripts/medidas/controle_do_corretor.py livro.pdf outro.pdf --json saida.json

**Por que existe** (ME-00b do motor de estrutura, M-61). A parte lexical do corretor — a
tabela direta e a busca aproximada — fez 21 trocas, todas erradas, sobre a camada limpa do
Dvoretsky: capturas destruídas (`5.bxc7+–` → `5.bc7+–`) e palavra certa trocada por palavra
do dicionário (`misjudging` → `judging`, `Zhu Chen` → `Zhu Then`). O controle é o da PD-20,
que as junções do segmentador passaram com zero trocas em 228 mil palavras: texto **certo**,
e toda troca é erro. Com as regras da M-61 a busca ainda fez 15 trocas em 165 mil palavras
e saiu; o que o script mede desde então é a tabela direta (`livro._corrigir_palavras`).

**O que lê.** A camada de texto dos PDFs nascidos digitais — por padrão os três da PD-20, o
Dvoretsky, o Aagaard e o Nunn —, só nas páginas que `pdf_nativo.avaliar_pagina` aceita (as
cópias ClearScan do Nunn e do Aagaard são recusadas: lá a camada é OCR, e uma troca pode
estar certa). Cada parágrafo passa pelas normalizações (`livro._normalizar_prosa`, que não
contam) e depois pela parte lexical; conta-se token a token o que ela mudou. Sai 0 com
zero trocas, 1 com alguma, e imprime cada uma.

O registro da fase escreve o nome e o SHA-256 de cada PDF, que o JSON (`--json`) também leva.
Os PDFs são do usuário e não entram no git.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from config.paths import projeto_dir  # noqa: E402

#: Os PDFs do controle da PD-20, achados pelo começo do nome da pasta em `PDF/`.
PDFS_DA_PD20 = ("Dvoretsky - Dvoretsky's Endgame Manual",
                "Aagaard - Grandmaster Preparation - Calculation",
                "Nunn - Secrets of Rook Endings")


def pdfs_da_pd20() -> list[Path]:
    """Os PDFs da PD-20 na pasta `PDF/` do projeto (os que existirem nesta máquina)."""
    pasta = projeto_dir() / "PDF"
    achados = []
    for prefixo in PDFS_DA_PD20:
        candidatos = sorted(p for d in pasta.glob(prefixo + "*") if d.is_dir()
                            for p in d.glob("*.pdf"))
        if candidatos:
            achados.append(candidatos[0])
    return achados


def trocas_do_texto(texto: str, idioma: str) -> list[tuple[str, str]]:
    """As trocas que a parte lexical faz num texto já certo: `(antes, depois)` por token."""
    from core import livro

    normalizado = livro._normalizar_prosa(texto, idioma)
    corrigido = livro._corrigir_palavras(normalizado, idioma)
    antes, depois = normalizado.split(" "), corrigido.split(" ")
    if len(antes) != len(depois):
        return [(normalizado, corrigido)]
    return [(a, d) for a, d in zip(antes, depois) if a != d]


def controlar(pdf: Path, idioma: str = "en") -> dict:
    """O controle num PDF: páginas aceitas, palavras lidas e as trocas, com o contexto."""
    from core import pdf_nativo

    extracao = pdf_nativo.extrair(str(pdf), idioma=idioma, diagramas="recorte")
    palavras = 0
    trocas = []
    for pagina in extracao.paginas:
        for bloco in pagina.blocos:
            texto = getattr(bloco, "texto", None)
            if not isinstance(texto, str) or not texto.strip():
                continue
            palavras += len(texto.split())
            for antes, depois in trocas_do_texto(texto, idioma):
                trocas.append({"pagina": pagina.numero + 1, "antes": antes, "depois": depois})
    return {"arquivo": pdf.name, "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
            "paginas_aceitas": len(extracao.paginas), "paginas": len(extracao.vereditos),
            "palavras": palavras, "trocas": trocas}


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdfs", type=Path, nargs="*",
                        help="os PDFs; sem nenhum, os três da PD-20 em PDF/")
    parser.add_argument("--idioma", default="en")
    parser.add_argument("--json", type=Path, default=None, help="grava o resultado em JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        reconfigurar = getattr(fluxo, "reconfigure", None)
        if callable(reconfigurar):
            reconfigurar(encoding="utf-8", errors="replace")
    args = construir_parser().parse_args(argv)
    pdfs = args.pdfs or pdfs_da_pd20()
    if not pdfs:
        print("nenhum PDF: passe os caminhos, ou ponha os da PD-20 em PDF/")
        return 2
    resultados = []
    for pdf in pdfs:
        resultado = controlar(pdf, args.idioma)
        resultados.append(resultado)
        print(f"{resultado['arquivo']} (sha256 {resultado['sha256'][:12]}): "
              f"{resultado['paginas_aceitas']} de {resultado['paginas']} página(s) da camada, "
              f"{resultado['palavras']} palavras, {len(resultado['trocas'])} troca(s)")
        contadas = collections.Counter((t["antes"], t["depois"]) for t in resultado["trocas"])
        for (antes, depois), n in contadas.most_common():
            paginas = sorted({t["pagina"] for t in resultado["trocas"]
                              if (t["antes"], t["depois"]) == (antes, depois)})
            print(f"  {antes!r} → {depois!r} ×{n} (p. {', '.join(map(str, paginas[:8]))})")
    total = sum(len(r["trocas"]) for r in resultados)
    palavras = sum(r["palavras"] for r in resultados)
    print(f"\ntotal: {total} troca(s) em {palavras} palavras de texto certo")
    if args.json:
        args.json.write_text(json.dumps({"pdfs": resultados, "trocas": total,
                                         "palavras": palavras}, ensure_ascii=False, indent=1)
                             + "\n", encoding="utf-8")
    return 0 if total == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
