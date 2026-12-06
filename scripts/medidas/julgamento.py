"""O protocolo do julgamento do agente e os exemplos trancados (ME-01 do motor de estrutura, M-75).

    python scripts/medidas/julgamento.py --comparar a.json b.json      # κ e árvore exata de duas anotações
    python scripts/medidas/julgamento.py --medir-trancadas --fase ME-04a
    python scripts/medidas/julgamento.py --medir-trancadas --fase ME-04a --reabrir "motivo"
    python scripts/medidas/julgamento.py --medir-abertos                # os mesmos agregados nos abertos

**Por que existe.** Quando não há o julgamento do usuário, a série julga "à vista" com o agente, e o
agente pode se enganar ou se adaptar ao que mede. O protocolo:

- **duas anotações independentes** de cada exemplo, por quem não vê a saída do motor nem a outra
  anotação (o `pacote_cego` é o que se entrega); o κ de Cohen por função de parágrafo (casados pelo
  SHA do texto) e a concordância exata de árvore se registram; κ ≥ 0,8, e as divergências vão ao
  usuário;
- **os exemplos trancados**: uma sessão anotadora, distinta da que implementa, anota e não commita;
  as anotações vão a `config.paths.gabarito_trancado_dir()`, fora do repositório, ofuscadas por
  HMAC-SHA256 em modo contador (biblioteca padrão), com a chave numa variável que o usuário define só
  na rodada (`PYBOXEDITOR_CHAVE_TRANCADA`); no git fica só `benchmarks/estrutura/trancadas.json` — o
  SHA de cada anotação e o SHA, com sal, da lista de páginas (o sal fica com o usuário: quem implementa
  não sabe nem quais são). `--medir-trancadas` confere os SHA e imprime **só agregados**, nunca a
  diferença por parágrafo; cada abertura vai a `benchmarks/estrutura/trancadas_abertas.jsonl` com o
  commit e a fase, e a segunda abertura na mesma fase exige `--reabrir "motivo"`.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import hashlib
import hmac
import io
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Iterable, Optional

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

TRANCADAS = RAIZ / "benchmarks" / "estrutura" / "trancadas.json"
ABERTURAS = RAIZ / "benchmarks" / "estrutura" / "trancadas_abertas.jsonl"
VARIAVEL_DA_CHAVE = "PYBOXEDITOR_CHAVE_TRANCADA"
KAPPA_MINIMO = 0.8
#: O que o pacote cego nunca leva: nada da saída do motor nem da outra anotação.
CHAVES_DO_MOTOR = ("funcao", "profundidade", "partida", "partidas", "suspeitas", "ancora", "diagramas_motor")


# ----------------------------------------------------------------------
# Duas anotações: κ por função e árvore exata
# ----------------------------------------------------------------------

def kappa(a: list[str], b: list[str]) -> float:
    """O κ de Cohen de duas rotulagens do mesmo conjunto."""
    if len(a) != len(b) or not a:
        raise ValueError("as rotulagens precisam ter o mesmo tamanho, e não ser vazias")
    n = len(a)
    observado = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    esperado = sum(ca[r] * cb[r] for r in set(ca) | set(cb)) / (n * n)
    return 1.0 if esperado == 1 else (observado - esperado) / (1 - esperado)


def _arvore(pgn: str) -> frozenset:
    """A árvore de um PGN como conjunto de caminhos (SAN da raiz a cada nó): a ordem entre ramos
    irmãos não conta (os coordenados da §4.6c (d)), nem os comentários."""
    import chess.pgn

    jogo = chess.pgn.read_game(io.StringIO(pgn))
    if jogo is None:
        return frozenset()
    caminhos, pilha = set(), [(jogo, ())]
    while pilha:
        no, caminho = pilha.pop()
        for filho in no.variations:
            novo = caminho + (filho.san(),)
            caminhos.add(novo)
            pilha.append((filho, novo))
    return frozenset(caminhos)


def arvore_exata(pgn_a: str, pgn_b: str) -> bool:
    return _arvore(pgn_a) == _arvore(pgn_b)


def distancia_em_lances(pgn_a: str, pgn_b: str) -> int:
    """Os nós que uma árvore tem e a outra não (a distância da medida de árvore, §5)."""
    return len(_arvore(pgn_a) ^ _arvore(pgn_b))


def comparar(a: dict, b: dict) -> dict:
    """O κ por função (parágrafos casados pelo SHA), a árvore exata das partidas de mesmo `id` e as
    divergências — que vão ao usuário, com a regra citada."""
    funcoes_b = {p["sha"]: p["funcao"] for p in b["paragrafos"]}
    pares = [(p["funcao"], funcoes_b[p["sha"]]) for p in a["paragrafos"] if p["sha"] in funcoes_b]
    pgns_b = {p["id"]: p["pgn"] for p in b["partidas"]}
    arvores = [arvore_exata(p["pgn"], pgns_b[p["id"]]) for p in a["partidas"] if p["id"] in pgns_b]
    divergencias = [{"sha": p["sha"][:12], "prefixo": p["prefixo"], "a": p["funcao"], "b": funcoes_b[p["sha"]]}
                    for p in a["paragrafos"] if p["sha"] in funcoes_b and p["funcao"] != funcoes_b[p["sha"]]]
    return {"kappa": kappa([x for x, _ in pares], [y for _, y in pares]) if pares else None,
            "paragrafos": len(pares), "arvores": len(arvores), "arvores_exatas": sum(arvores),
            "divergencias": divergencias}


def pacote_cego(exemplo: dict) -> dict:
    """O que se entrega a quem anota: as páginas e os parágrafos (o texto se rederiva da fonte),
    sem nada da saída do motor nem da outra anotação."""
    return {"exemplo": exemplo["exemplo"], "paginas": list(exemplo["paginas"]),
            "paragrafos": [{k: v for k, v in p.items() if k not in CHAVES_DO_MOTOR} for p in exemplo["paragrafos"]]}


def montar(sorteado: dict, anotacao: dict, livro: str) -> dict:
    """O gabarito de um exemplo: o que o sorteio guardou sem texto (página, índice, prefixo, SHA e
    caixa de cada parágrafo; o FEN, a caixa e a orientação do diagrama) com o que a anotação diz
    (função, profundidade e partida de cada parágrafo; tipo, lado e âncora do diagrama; as partidas)."""
    por_paragrafo = {(p["pagina"], p["indice"]): p for p in anotacao["paragrafos"]}
    paragrafos = []
    for p in sorteado["paragrafos"]:
        anotado = por_paragrafo.get((p["pagina"], p["indice"]), {})
        paragrafos.append({**p, "funcao": anotado.get("funcao", ""), "profundidade": anotado.get("profundidade", 0),
                           "partida": anotado.get("partida")})
    diagrama = {**sorteado["diagrama"], **{k: v for k, v in anotacao["diagrama"].items()
                                           if k in ("tipo", "lado", "ancora", "motivo")}}
    return {"exemplo": sorteado["exemplo"], "livro": {"arquivo": livro}, "paginas": sorteado["paginas"],
            "conferido": False, "conferido_por": "agente", "paragrafos": paragrafos, "diagramas": [diagrama],
            "partidas": anotacao["partidas"], "exercicios": []}


# ----------------------------------------------------------------------
# Os trancados
# ----------------------------------------------------------------------

def _fluxo(chave: bytes, rotulo: str, tamanho: int) -> bytes:
    """O fluxo de HMAC-SHA256 em modo contador."""
    saida = bytearray()
    contador = 0
    while len(saida) < tamanho:
        saida += hmac.new(chave, f"{rotulo}|{contador}".encode(), hashlib.sha256).digest()
        contador += 1
    return bytes(saida[:tamanho])


def ofuscar(dados: bytes, chave: bytes, rotulo: str) -> bytes:
    return bytes(x ^ y for x, y in zip(dados, _fluxo(chave, rotulo, len(dados))))


desofuscar = ofuscar


def _sha(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


def _canonico(anotacao: dict) -> bytes:
    return json.dumps(anotacao, ensure_ascii=False, sort_keys=True).encode("utf-8")


def trancar(anotacoes: list[dict], paginas: list[int], sal: str, chave: bytes,
            pasta: Optional[Path] = None, destino: Path = TRANCADAS) -> dict:
    """Guarda as anotações ofuscadas fora do repositório e grava, no repositório, só os SHA: o de
    cada anotação e o da lista de páginas com o sal."""
    from config.paths import gabarito_trancado_dir

    pasta = pasta or gabarito_trancado_dir()
    pasta.mkdir(parents=True, exist_ok=True)
    shas = []
    for anotacao in anotacoes:
        dados = _canonico(anotacao)
        sha = _sha(dados)
        (pasta / f"{sha[:16]}.bin").write_bytes(ofuscar(dados, chave, sha[:16]))
        shas.append(sha)
    registro = {"anotacoes": shas,
                "paginas": _sha((sal + json.dumps(sorted(paginas))).encode("utf-8")),
                "gravado": datetime.date.today().isoformat()}
    destino.write_text(json.dumps(registro, indent=1) + "\n", encoding="utf-8", newline="\n")
    return registro


def abrir(chave: bytes, pasta: Optional[Path] = None, origem: Path = TRANCADAS) -> list[dict]:
    """As anotações trancadas, conferidas pelo SHA (a chave errada ou o arquivo mexido falham)."""
    from config.paths import gabarito_trancado_dir

    pasta = pasta or gabarito_trancado_dir()
    registro = json.loads(origem.read_text(encoding="utf-8"))
    saida = []
    for sha in registro["anotacoes"]:
        dados = desofuscar((pasta / f"{sha[:16]}.bin").read_bytes(), chave, sha[:16])
        if _sha(dados) != sha:
            raise ValueError("a anotação trancada não confere com o SHA (chave errada ou arquivo mexido)")
        saida.append(json.loads(dados.decode("utf-8")))
    return saida


def _commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=RAIZ, capture_output=True,
                              text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def registrar_abertura(fase: str, reabrir: Optional[str], aberturas: Path = ABERTURAS) -> dict:
    """Cada abertura vai ao registro com o commit e a fase; a segunda na mesma fase exige motivo."""
    anteriores = []
    if aberturas.exists():
        anteriores = [json.loads(linha) for linha in aberturas.read_text(encoding="utf-8").splitlines()
                      if linha.strip()]
    if any(a["fase"] == fase for a in anteriores) and not reabrir:
        raise SystemExit(f"os trancados já foram abertos na {fase}: a segunda abertura exige --reabrir \"motivo\"")
    entrada = {"fase": fase, "commit": _commit(), "quando": datetime.datetime.now().isoformat(timespec="seconds"),
               "motivo": reabrir or ""}
    with open(aberturas, "a", encoding="utf-8", newline="\n") as arquivo:
        arquivo.write(json.dumps(entrada, ensure_ascii=False) + "\n")
    return entrada


def macro_f1(pares: Iterable[tuple[str, str]]) -> Optional[float]:
    """O macro-F1 das funções de parágrafo, `(gabarito, motor)` por par, sobre as classes que o
    gabarito tem (a classe que só o motor dá entra como falso positivo das outras): a métrica da
    L-19 na ME-06 (o δ de −0,05 contra o da ME-04a)."""
    pares = list(pares)
    classes = sorted({g for g, _m in pares})
    if not classes:
        return None
    f1s = []
    for c in classes:
        tp = sum(1 for g, m in pares if g == c and m == c)
        fp = sum(1 for g, m in pares if g != c and m == c)
        fn = sum(1 for g, m in pares if g == c and m != c)
        f1s.append(2 * tp / (2 * tp + fp + fn))
    return round(sum(f1s) / len(f1s), 4)


def agregados(gabaritos: Iterable[dict], arvores_do_motor: dict[str, list[str]],
              funcoes_do_motor: Optional[dict[str, dict[str, str]]] = None) -> dict:
    """Só os agregados de uma medida nos trancados (nunca a diferença por parágrafo): quantos
    exemplos, quantas partidas, quantas com a árvore do motor exata e a distância somada; com as
    funções do motor (`{exemplo: {sha do parágrafo: função}}`, ME-06), os parágrafos e o macro-F1."""
    gabaritos = list(gabaritos)
    exemplos = partidas = exatas = distancia = 0
    pares: list[tuple[str, str]] = []
    for gabarito in gabaritos:
        if funcoes_do_motor is not None:
            do_motor_f = funcoes_do_motor.get(gabarito["exemplo"], {})
            pares.extend((p["funcao"], do_motor_f.get(p["sha"], "")) for p in gabarito["paragrafos"])
        exemplos += 1
        do_motor = arvores_do_motor.get(gabarito["exemplo"], [])
        for k, partida in enumerate(gabarito["partidas"]):
            partidas += 1
            motor = do_motor[k] if k < len(do_motor) else ""
            exatas += arvore_exata(partida["pgn"], motor)
            distancia += distancia_em_lances(partida["pgn"], motor)
    saida = {"exemplos": exemplos, "partidas": partidas, "arvores_exatas": exatas, "distancia_em_lances": distancia}
    if funcoes_do_motor is not None:
        saida.update({"paragrafos": len(pares), "funcoes_iguais": sum(g == m for g, m in pares),
                      "macro_f1_funcoes": macro_f1(pares)})
    return saida


def funcoes_do_motor(gabaritos: Iterable[dict]) -> dict[str, dict[str, str]]:
    """A função que o motor dá a cada parágrafo de cada exemplo, pelo SHA do texto (o gabarito só
    tem prefixo, SHA e caixa): as páginas lidas pela camada, o adaptador de produção (`da_pagina`) e o
    `estruturar` em `marcar`; o parágrafo sem marca (a legenda) é `""`."""
    from core import pdf_nativo
    from core.estrutura import da_pagina
    from core.estrutura.motor import estruturar
    from core.pagina import Paragrafo
    from scripts.validar_gabarito_estrutura import sha_do_texto

    saida = {}
    for gabarito in gabaritos:
        pdf = RAIZ / "PDF" / gabarito["livro"]["arquivo"]
        lidas = pdf_nativo.extrair(str(pdf), [p - 1 for p in gabarito["paginas"]], diagramas="recorte").paginas
        itens, chaves = da_pagina.itens_e_chaves(lidas)
        marcas = {chaves[k]: m.funcao for k, m in estruturar(itens, idioma="en", modo="marcar").marcas.items()}
        saida[gabarito["exemplo"]] = {sha_do_texto(b.texto): marcas.get((int(p.numero), k), "")
                                      for p in lidas for k, b in enumerate(p.blocos) if isinstance(b, Paragrafo)}
    return saida


def arvores_do_motor(gabaritos: Iterable[dict]) -> dict[str, list[str]]:
    """O PGN das partidas que o motor monta em cada exemplo: o texto se rederiva das páginas do PDF
    pela camada (o gabarito só tem prefixo, SHA e caixa)."""
    from core import pdf_nativo
    from core.estrutura import arvore
    from scripts.medidas.relatorio_de_estrutura import itens_das_paginas, pgn_da_partida

    saida = {}
    for gabarito in gabaritos:
        pdf = RAIZ / "PDF" / gabarito["livro"]["arquivo"]
        lidas = pdf_nativo.extrair(str(pdf), [p - 1 for p in gabarito["paginas"]], diagramas="recorte").paginas
        itens = itens_das_paginas(lidas)
        estrutura = arvore.arvore_do_livro(itens)
        # Só os lances dos parágrafos do exemplo: o que o motor joga depois do delimitador (a
        # partida que segue no próximo diagrama) é de outro exemplo.
        do_exemplo = {(p["pagina"], p["indice"]) for p in gabarito["paragrafos"]}
        permitidos = {k for k, item in enumerate(itens) if isinstance(getattr(item, "chave", None), tuple)
                      and (item.chave[0] + 1, item.chave[1]) in do_exemplo}
        podadas = [dataclasses.replace(p, principal=podar(p.principal, permitidos)) for p in estrutura.partidas]
        saida[gabarito["exemplo"]] = [pgn_da_partida(p) for p in podadas if p.principal.lances]
    return saida


def podar(variante, permitidos: set):
    """A variante só com os lances cujos itens estão em `permitidos`: a linha para no primeiro
    lance de fora; se a principal some, a primeira alternativa que sobra toma o lugar dela."""
    from core.estrutura.modelo import Variante

    lances, filhas = [], []
    for lance, alternativas in zip(variante.lances, variante.filhas):
        sobram = tuple(v for v in (podar(a, permitidos) for a in alternativas) if v.lances)
        if lance.ancora.item not in permitidos:
            if not lances and sobram:
                primeira = sobram[0]
                return dataclasses.replace(primeira, filhas=((*primeira.filhas[0], *sobram[1:]),
                                                             *primeira.filhas[1:]))
            break
        lances.append(lance)
        filhas.append(sobram)
    return Variante(tuple(lances), tuple(filhas), variante.comentario_inicial, variante.nags_iniciais,
                    variante.rotulo, variante.coordenada)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--comparar", nargs=2, type=Path, metavar=("A", "B"))
    parser.add_argument("--medir-trancadas", action="store_true")
    parser.add_argument("--medir-abertos", action="store_true",
                        help="os mesmos agregados nos 10 exemplos abertos (a calibração da M-15, ME-06)")
    parser.add_argument("--trancar", type=Path, default=None, metavar="PASTA",
                        help="tranca os gabaritos da pasta (a sessão anotadora): pede --sal e a chave na variável")
    parser.add_argument("--sal", default=None)
    parser.add_argument("--fase", default="")
    parser.add_argument("--reabrir", default=None, metavar="MOTIVO")
    args = parser.parse_args(argv)
    if args.comparar:
        a, b = (json.loads(p.read_text(encoding="utf-8")) for p in args.comparar)
        resultado = comparar(a, b)
        print(json.dumps(resultado, ensure_ascii=False, indent=1))
        return 0 if resultado["kappa"] is not None and resultado["kappa"] >= KAPPA_MINIMO else 1
    if args.trancar:
        chave = os.environ.get(VARIAVEL_DA_CHAVE)
        if not chave or not args.sal:
            raise SystemExit(f"--trancar pede --sal e a chave em {VARIAVEL_DA_CHAVE}")
        gabaritos = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(args.trancar.glob("*.json"))]
        paginas = sorted({pagina for g in gabaritos for pagina in g["paginas"]})
        registro = trancar(gabaritos, paginas, args.sal, chave.encode("utf-8"))
        print(f"{len(registro['anotacoes'])} anotações trancadas; o registro está em {TRANCADAS}")
        return 0
    if args.medir_trancadas:
        chave = os.environ.get(VARIAVEL_DA_CHAVE)
        if not chave or not args.fase:
            raise SystemExit(f"--medir-trancadas pede --fase e a chave em {VARIAVEL_DA_CHAVE}")
        gabaritos = abrir(chave.encode("utf-8"))
        registrar_abertura(args.fase, args.reabrir)
        print(json.dumps(agregados(gabaritos, arvores_do_motor(gabaritos), funcoes_do_motor(gabaritos)), indent=1))
        return 0
    if args.medir_abertos:
        pasta = RAIZ / "benchmarks" / "estrutura" / "gabarito_do_agente"
        gabaritos = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(pasta.glob("dvoretsky-aberto-*.json"))]
        print(json.dumps(agregados(gabaritos, arvores_do_motor(gabaritos), funcoes_do_motor(gabaritos)), indent=1))
        return 0
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
