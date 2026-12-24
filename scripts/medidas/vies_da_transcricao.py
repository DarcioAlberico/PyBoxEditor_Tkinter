"""O viés da transcrição entre dois pesos: o par de 11-09 lido nas páginas da validação (ME-02c, L-22, 2c).

    python scripts/medidas/vies_da_transcricao.py --ler producao validacao/dvoretsky-393-N0 …
    python scripts/medidas/vies_da_transcricao.py --ler recusado validacao/dvoretsky-393-N0 …
    python scripts/medidas/vies_da_transcricao.py --medir validacao/dvoretsky-393-N0 …

**Por que existe.** A transcrição do agente decide se um braço é melhor que o outro. Ela pode errar
pouco e ainda assim enganar, se errar do lado de um deles. Aqui os dois pesos do par de 11-09 — o de
produção e o recusado — leem as mesmas páginas de verdade conhecida, e os erros de cada um se contam
duas vezes: contra a verdade auditada e contra a transcrição adjudicada. Passa quando a diferença
entre os dois pesos é a mesma nas duas contas, a menos de `MAXIMO_DA_DIFERENCA` erros, e quando os erros
da transcrição que repetem o de algum peso não passam de `MAXIMO_DE_COINCIDENCIAS` a cada mil.

- **`--ler`**: o braço (de `medir_por_construcao.BRACOS`) lê a imagem de cada página, sem camada, e as
  linhas com a caixa ficam em `braco_<nome>.json` na pasta da página. A que já está lida não se repete.
- **`--medir`**: só depois da validação da página (`medida.json`); grava só números.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from config.paths import pasta_do_real_ampliado  # noqa: E402
from scripts.medidas import real_ampliado as ra  # noqa: E402

BRACOS = ("producao", "recusado")
#: |Δ do agente − Δ da conhecida|, em erros, no total das páginas.
MAXIMO_DA_DIFERENCA = 2
#: Os erros da transcrição que repetem o de algum braço, a cada mil caracteres da verdade.
MAXIMO_DE_COINCIDENCIAS = 0.2


def ler(braco: str, pastas: Sequence[Path]) -> None:
    from core.por_construcao import DPI
    from scripts.medidas.medir_por_construcao import Leitor

    leitor = Leitor(braco)
    for pasta in pastas:
        destino = pasta / f"braco_{braco}.json"
        if destino.exists():
            continue
        pagina = ra.Pagina(**ra._ler(pasta / "ladrilhos.json")["pagina"])
        cinza, dpi_da_grade, _original = ra.imagem_da_pagina(pagina)
        lida = leitor.ler(cinza, dpi_da_grade)
        if lida["falha"] or lida["motor_indisponivel"]:
            raise SystemExit(f"{pasta.name}: {lida['falha'] or lida['motor_indisponivel']}")
        # O leitor rasteriza a página a `DPI`; a caixa volta à grade da imagem que as sessões leram.
        k = dpi_da_grade / DPI
        linhas = [[texto, [v * k for v in caixa]] for texto, caixa, _dominio, _coluna in lida["linhas"]]
        ra._gravar(destino, {"braco": braco, "peso": leitor.peso.name, "segundos": lida["segundos"], "linhas": linhas})
        print(f"{braco} {pasta.name}: {len(linhas)} linhas, {lida['segundos']} s", flush=True)


def operacoes(ref: str, hip: str) -> Set[Tuple[str, int, str]]:
    """As operações de edição de `ref` a `hip`: o tipo, a posição em `ref` e o caractere posto."""
    from rapidfuzz.distance import Levenshtein

    return {(op.tag, op.src_pos, "" if op.tag == "delete" else hip[op.dest_pos])
            for op in Levenshtein.editops(ref, hip)}


def textos_da_pagina(pasta: Path) -> dict:
    """A verdade auditada (a crua, onde a auditoria não correu), a transcrição adjudicada e a leitura de
    cada braço, na ordem das linhas da projeção e na normalização da L-22."""
    resumo = ra._ler(pasta / "ladrilhos.json")
    linhas = [ra.Linha(**x) for x in resumo["linhas"]]
    comparacao, verdade, sem_espaco, como_letra = ra._comparacao_da_pasta(pasta, resumo)
    conhecida = "\n".join(verdade[n] for n in sorted(verdade))
    if (pasta / "D.json").exists():
        conhecida, _resumo = ra.aplicar_auditoria(comparacao, verdade, ra._ler(pasta / "auditoria_chave.json"),
                                                  ra._ler(pasta / "D.json"), sem_espaco, como_letra)
    por_linha = ra.recompor(ra._finais_da_pasta(pasta, resumo), ra._lados(resumo, "B"), ra._linhas_de_a(pasta, resumo))

    def norma(texto: str) -> str:
        return ra.normalizar(texto, sem_espaco, como_letra)

    saida = {"conhecida": norma(conhecida), "fora": {},
             "transcricao": norma("\n".join(por_linha.get(ln.n, "") for ln in linhas if ln.de_texto))}
    for braco in BRACOS:
        pedacos = [(tuple(caixa), texto) for texto, caixa in ra._ler(pasta / f"braco_{braco}.json")["linhas"]]
        texto, saida["fora"][braco] = ra.verdade_nas_linhas(pedacos, linhas)
        saida[braco] = norma(texto)
    return saida


def medir_textos(paginas: Sequence[dict]) -> dict:
    """O Δ dos dois braços pelas duas verdades, as coincidências e o veredito."""
    from rapidfuzz.distance import Levenshtein

    erros = {v: {b: 0 for b in BRACOS} for v in ("conhecida", "transcricao")}
    caracteres = da_transcricao = coincidencias = 0
    fora = {b: 0 for b in BRACOS}
    for p in paginas:
        caracteres += len(p["conhecida"])
        for v in erros:
            for b in BRACOS:
                erros[v][b] += Levenshtein.distance(p[v], p[b])
        do_agente = operacoes(p["conhecida"], p["transcricao"])
        dos_bracos = set().union(*(operacoes(p["conhecida"], p[b]) for b in BRACOS))
        da_transcricao += len(do_agente)
        coincidencias += len(do_agente & dos_bracos)
        for b in BRACOS:
            fora[b] += p["fora"][b]
    delta = {v: e["recusado"] - e["producao"] for v, e in erros.items()}
    diferenca = abs(delta["transcricao"] - delta["conhecida"])
    por_mil = 1000 * coincidencias / caracteres if caracteres else 0.0
    return {"paginas": len(paginas), "caracteres": caracteres, "erros": erros, "delta": delta,
            "diferenca": diferenca, "erros_da_transcricao": da_transcricao, "coincidencias": coincidencias,
            "coincidencias_por_mil": round(por_mil, 3), "fora_das_linhas": fora,
            "passa": diferenca <= MAXIMO_DA_DIFERENCA and por_mil <= MAXIMO_DE_COINCIDENCIAS}


def medir(pastas: Sequence[Path]) -> dict:
    paginas: List[dict] = [textos_da_pagina(p) for p in pastas]
    por_pagina: Dict[str, dict] = {}
    for pasta, textos in zip(pastas, paginas):
        m = medir_textos([textos])
        por_pagina[pasta.name] = {k: m[k] for k in ("caracteres", "erros", "delta", "diferenca", "coincidencias")}
    return {**medir_textos(paginas), "por_pagina": por_pagina}


def main(argv: Optional[Iterable[str]] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    modo = p.add_mutually_exclusive_group(required=True)
    modo.add_argument("--ler", choices=BRACOS, help="o braço lê as páginas")
    modo.add_argument("--medir", action="store_true", help="a conta dos dois braços pelas duas verdades")
    p.add_argument("pastas", nargs="+", metavar="PASTA", help="<lote>/<página>")
    args = p.parse_args(list(argv) if argv is not None else None)
    pastas = [pasta_do_real_ampliado() / x for x in args.pastas]
    if args.ler:
        ler(args.ler, pastas)
    else:
        print(json.dumps(medir(pastas), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
