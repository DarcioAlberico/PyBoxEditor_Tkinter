"""A/B da leitura de livro: cadeia própria, linha do motor, fusão por palavra.

    python scripts/ab_ocr_livro.py "PDF/.../livro.pdf" --paginas 30
    python scripts/ab_ocr_livro.py livro.pdf --paginas 30 31 --modos glifo palavra

Roda as páginas pedidas pelo `livro.extrair` de produção, uma vez por modo, e
grava o texto e o registro de roteamento de cada uma em `--saida`. Com uma
referência em `--referencia/pNNN.txt` (ver `preview_ocr/referencia/LEIA-ME.txt`),
imprime CER e WER de **prosa e notação em separado** (`ocr_ab.medir_por_dominio`)
para cada modo — que é o que a OCR-11 pede: o número que diz de qual dos dois
leitores é o defeito. Sem referência, grava o rascunho dela a partir do modo
`palavra`, para ser revisado à mão.

Os três modos são os três valores de `fusao`/`ler_pagina` de `extrair_pagina`:

- `glifo`: só a cadeia própria (`ler_pagina=None`), o pipeline de antes;
- `linha`: a linha inteira do Tesseract substitui a âncora e as figurinas são
  repostas por coordenada (`fusao="linha"`);
- `palavra`: lance da âncora, prosa do motor, token a token (`fusao="palavra"`).

Nos dois modos com motor, a linha que a passada de página não devolveu é
lida pela faixa dela (`ler_faixa`, `--psm 7`).

O Tesseract roda **uma** vez por página, e não uma por modo: a leitura é
memorizada pelos bytes da imagem, para os modos `linha` e `palavra` comparem o
mesmo registro. Só o interpretador do `.venv` tem o torch que o modelo pede.

**Desde a ME-00a** (o motor de estrutura) os leitores são os da exportação
(`ExtratorDeLivro._leitores`, `OpcoesDeLeitura.kwargs`), e não uma cópia; `--com-lexico`
lê com o léxico congelado e a prova visual do reparo, `--camada auto` lê da camada do PDF
a página que ela aceita, e `--gravar-predicoes` grava `predicoes.jsonl` em `--saida`,
com o SHA-256 e as versões no `relatorio.json`. Sem as três, o A/B lê como sempre leu.
"""

from __future__ import annotations

import argparse
import collections
import dataclasses
import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from core import livro  # noqa: E402
from core.ocr_ab import medir_por_dominio  # noqa: E402
from core.editorial_legacy import _variantes_de_texto  # noqa: E402
from scripts.medidas.tokens_da_regua import nag_f1  # noqa: E402
from core.rodada import (  # noqa: E402,F401
    _disjuntor_disparou, _gravar_predicoes, _leitor_memorizado, _leitores_da_regua, _lexico_da_regua,
    _opcoes_da_regua, _predicao_gravavel, _versoes)

MODOS = ("glifo", "linha", "palavra")


def _extrair(pdf: Path, numeros, classificar, ler, ler_faixa, opcoes, modo: str):
    """As páginas lidas num modo, com as opções da régua (as da exportação)."""
    if modo == "glifo":
        return livro.extrair(str(pdf), classificar, paginas=numeros, **opcoes.kwargs())
    opcoes = dataclasses.replace(opcoes, fusao="palavra" if modo == "palavra" else "linha")
    return livro.extrair(str(pdf), classificar, paginas=numeros,
                         ler_pagina=ler, ler_faixa=ler_faixa, **opcoes.kwargs())


def _percentual(valor: float) -> str:
    return f"{valor * 100:6.2f}%"


def _resumo_do_roteamento(pagina) -> dict:
    por_dominio = collections.Counter(
        (r["dominio"], r["fonte"]) for r in pagina.roteamento)
    # Rejeitada é a linha que o motor leu e ficou com a cadeia: a semelhança
    # baixa sozinha não diz — a linha sobre trama e a linha sem âncora são
    # aceitas sem ela (`_motor_le_a_trama`, `_motor_sem_ancora`).
    rejeitadas = [r for r in pagina.roteamento
                  if r["semelhanca"] is not None
                  and r["semelhanca"] < livro.SEMELHANCA_MINIMA_DA_LINHA
                  and r["fonte"] == "glyph"]
    return {"linhas": len(pagina.roteamento),
            "por_dominio_e_fonte": {f"{d}/{f}": n for (d, f), n
                                    in sorted(por_dominio.items())},
            "linhas_do_motor_rejeitadas": [
                {"semelhanca": round(r["semelhanca"], 2),
                 "ancora": r["ancora"], "linha_ocr": r["linha_ocr"]}
                for r in rejeitadas]}


def construir_parser() -> argparse.ArgumentParser:
    """O parser do A/B, importável sem rodar nada (M-01)."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--paginas", nargs="+", type=int, default=[30],
                        help="páginas visíveis, começando em 1")
    parser.add_argument("--modos", nargs="+", choices=MODOS, default=list(MODOS))
    parser.add_argument("--idioma", default="en")
    parser.add_argument("--saida", type=Path, default=Path("preview_ocr/ab"))
    parser.add_argument("--referencia", type=Path,
                        default=Path("preview_ocr/referencia"))
    parser.add_argument("--sem-geometria", action="store_true",
                        help="lê sem a caixa pela geometria da linha (F112), "
                             "que a exportação liga")
    parser.add_argument("--com-lexico", action="store_true",
                        help="lê com o léxico congelado e a prova visual do reparo, "
                             "como a janela com o dicionário ligado")
    parser.add_argument("--camada", choices=("nunca", "auto"), default="nunca",
                        help="auto: a página que a camada do PDF aceita sai dela (F110)")
    parser.add_argument("--gravar-predicoes", action="store_true",
                        help="grava predicoes.jsonl em --saida e as versões no relatório")
    parser.add_argument("--variante", dest="variantes", action="append", default=[],
                        metavar="NOME=VALOR",
                        help="uma variante de leitura (M-84; repetível); sem nenhuma, a de hoje")
    return parser


def _servicos():
    """`(LearningService, OCRService)` com a rede carregada; levanta se ela não carrega."""
    from core.services.learning_service import LearningService
    from core.services.ocr_service import OCRService

    service = LearningService()
    if not service.load_predictor():
        raise RuntimeError(service.motivo_do_modelo())
    return service, OCRService()


def main(argv: list[str] | None = None) -> int:
    args = construir_parser().parse_args(argv)
    variantes = _variantes_de_texto(args.variantes)

    if not args.pdf.exists():
        raise FileNotFoundError(args.pdf)
    if any(numero < 1 for numero in args.paginas):
        raise ValueError("páginas começam em 1")

    service, ocr_service = _servicos()
    lex = probabilidade = identidade_do_lexico = None
    if args.com_lexico:
        lex, identidade_do_lexico = _lexico_da_regua(args.idioma)
        probabilidade = service.probabilidade_de
    opcoes = _opcoes_da_regua(args.idioma, service, geometria=not args.sem_geometria,
                              camada=args.camada, lex=lex, probabilidade=probabilidade,
                              variantes=variantes)
    classificar, ler, ler_faixa = _leitores_da_regua(service, ocr_service, opcoes)
    numeros = [numero - 1 for numero in args.paginas]

    textos: dict[str, dict[int, str]] = {}
    tempos: dict[str, float] = {}
    roteamentos: dict[str, dict[int, dict]] = {}
    predicoes: list[dict] = []
    disjuntores: list[bool] = []
    for modo in args.modos:
        inicio = time.time()
        paginas = _extrair(args.pdf, numeros, classificar, ler, ler_faixa, opcoes, modo)
        tempos[modo] = time.time() - inicio
        textos[modo] = {}
        roteamentos[modo] = {}
        pasta = args.saida / modo
        pasta.mkdir(parents=True, exist_ok=True)
        for numero, pagina in zip(args.paginas, paginas):
            predicoes.append(_predicao_gravavel(pagina, modo=modo, pagina=numero))
            disjuntores.append(_disjuntor_disparou(pagina))
            textos[modo][numero] = pagina.texto
            (pasta / f"p{numero:03d}.txt").write_text(pagina.texto + "\n",
                                                      encoding="utf-8")
            (pasta / f"p{numero:03d}_roteamento.json").write_text(
                json.dumps(pagina.roteamento, ensure_ascii=False, indent=1) + "\n",
                encoding="utf-8")
            roteamentos[modo][numero] = _resumo_do_roteamento(pagina)
        print(f"{modo:8s} {tempos[modo]:5.1f}s  ->  {pasta}")

    relatorio: dict = {"pdf": str(args.pdf), "paginas": args.paginas,
                       "modos": args.modos, "tempo_s": tempos,
                       "roteamento": roteamentos, "metricas": {}}
    if args.gravar_predicoes:
        args.saida.mkdir(parents=True, exist_ok=True)
        destino_predicoes = args.saida / "predicoes.jsonl"
        # O A/B regrava a pasta dele a cada execução (os textos também); a rodada, não.
        destino_predicoes.unlink(missing_ok=True)
        relatorio["config"] = {"idioma": args.idioma, "camada": args.camada,
                               "lexico": identidade_do_lexico,
                               "geometria": not args.sem_geometria,
                               "interpretador": sys.executable,
                               "variantes": variantes.identidade()}
        relatorio["versoes"] = _versoes(service, ocr_service, args.idioma)
        relatorio["predicoes"] = {"arquivo": destino_predicoes.name,
                                  "sha256": _gravar_predicoes(destino_predicoes, predicoes)}
        relatorio["falhas"] = [{"modo": p["modo"], "pagina": p["pagina"], "falha": p["falha"]}
                               for p in predicoes if p["falha"]]
        relatorio["disjuntor_disparou"] = any(disjuntores)
    for numero in args.paginas:
        caminho = args.referencia / f"p{numero:03d}.txt"
        if not caminho.exists():
            modo_base = "palavra" if "palavra" in textos else args.modos[-1]
            rascunho = args.referencia / f"p{numero:03d}.rascunho.txt"
            rascunho.parent.mkdir(parents=True, exist_ok=True)
            rascunho.write_text(textos[modo_base][numero] + "\n", encoding="utf-8")
            print(f"\npágina {numero}: sem referência em {caminho}; rascunho do "
                  f"modo {modo_base} gravado em {rascunho} — revise-o à mão e "
                  f"renomeie para {caminho.name}.")
            continue
        referencia = caminho.read_text(encoding="utf-8")
        print(f"\npágina {numero} — contra {caminho}")
        print(f"{'modo':8s} {'CER prosa':>10s} {'WER prosa':>10s} "
              f"{'CER notação':>12s} {'WER notação':>12s} {'CER total':>10s}")
        for modo in args.modos:
            contas = medir_por_dominio(referencia, textos[modo][numero])
            relatorio["metricas"].setdefault(str(numero), {})[modo] = contas
            # O NAG-F1 sem dobra (M-05): `±` e `⩲` são códigos diferentes.
            relatorio.setdefault("nag_f1", {}).setdefault(str(numero), {})[modo] = nag_f1(
                referencia, textos[modo][numero])
            print(f"{modo:8s} {_percentual(contas['prose']['cer']):>10s} "
                  f"{_percentual(contas['prose']['wer']):>10s} "
                  f"{_percentual(contas['notation']['cer']):>12s} "
                  f"{_percentual(contas['notation']['wer']):>12s} "
                  f"{_percentual(contas['total']['cer']):>10s}")
        print(f"tokens de referência: prosa "
              f"{contas['prose']['tokens']}, notação {contas['notation']['tokens']}")

    for modo in ("palavra", "linha"):
        if modo not in roteamentos:
            continue
        for numero, resumo in roteamentos[modo].items():
            print(f"\nroteamento ({modo}, página {numero}): "
                  f"{resumo['por_dominio_e_fonte']}")
            for item in resumo["linhas_do_motor_rejeitadas"]:
                print(f"  rejeitada ({item['semelhanca']:.2f}): "
                      f"{item['ancora'][:50]!r} vs {item['linha_ocr'][:50]!r}")

    args.saida.mkdir(parents=True, exist_ok=True)
    destino = args.saida / "relatorio.json"
    destino.write_text(json.dumps(relatorio, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8")
    print(f"\nrelatório: {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
