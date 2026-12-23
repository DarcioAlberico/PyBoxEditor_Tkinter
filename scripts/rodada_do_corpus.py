"""A rodada do corpus de referência: mede tudo, compara com a anterior, grava.

    python scripts/rodada_do_corpus.py
    python scripts/rodada_do_corpus.py --manifesto benchmarks/corpus_v2.json
    python scripts/rodada_do_corpus.py --tolerancia 0.002 --rotulo "antes do fine-tune"

Lê o manifesto congelado (`pyboxeditor.ocr-corpus/v1`), roda o leitor de
produção — `livro.extrair` com fusão por palavra, o mesmo de "Exportar Livro" —
em **cada página que tem referência humana**, mede CER e WER de prosa e notação
em separado (`ocr_ab.medir_por_dominio`) e grava o resultado em
`benchmarks/rodadas/<data>.json`.

Três coisas que o A/B página a página não dá, e que o item 6 da revisão de
2026-09-18 pede:

- **o total do corpus**, e não uma tabela por página solta: é o número que uma
  promessa comercial citaria, e ele só existe se for calculado sobre o corpus
  inteiro de uma vez;
- **a cobertura por família de layout** (`core/familias_de_pagina.py`), que diz
  o que o corpus ainda **não** mede — trinta páginas de prosa mediriam uma coisa
  só, com três casas decimais;
- **a comparação com a rodada anterior**, com saída diferente de zero quando
  alguma página piora além da tolerância. É o portão: mudança em `core/livro.py`
  se mede aqui antes de ser commitada.

Só o interpretador do `.venv` tem o torch que o modelo pede.

**A régua do motor de estrutura (ME-00a).** Desde ela:

- `--com-lexico` lê com o léxico **congelado** (`en.txt.gz` e os nomes empacotados, sem
  a lista do usuário) e com a prova visual do reparo de colagem, como a janela lê com o
  dicionário ligado; `--camada auto` lê da camada do PDF a página que ela aceita; sem
  as duas, a rodada lê como sempre leu;
- `--gravar-predicoes` grava o texto de cada página num `<rodada>.predicoes.jsonl` ao
  lado (fora do git: é texto de livro), com o SHA-256 dele e as versões de tudo que
  decide a leitura no JSON da rodada — é o que a identidade (L-02) compara;
- `--linha {conserto,melhoria}` troca o portão do CER com tolerância pela contagem de
  erros da L-01, contra cada base de `--comparar-com` (que pode vir mais de uma vez), e
  recusa base medida noutra configuração (léxico, camada, dpi, interpretador);
- `--livro PDF` lê um PDF **sem referência**, inteiro ou em `--paginas`, e grava o
  veredito da camada e as predições de cada página em `<rodadas>/livros/`;
- a pasta sai de `config.paths.pasta_das_rodadas()`, e não do cwd; o nome da rodada
  tem segundos, e a rodada não sobrescreve outra.

    python scripts/rodada_do_corpus.py --com-lexico --gravar-predicoes
    python scripts/rodada_do_corpus.py --linha conserto --comparar-com A.json --comparar-com B.json
    python scripts/rodada_do_corpus.py --livro "PDF/Dvoretsky.pdf" --camada auto --gravar-predicoes
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any, Mapping

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from config.paths import pasta_das_rodadas  # noqa: E402
from core.editorial_legacy import _variantes_de_texto  # noqa: E402
from scripts.medidas.tokens_da_regua import nag_f1  # noqa: E402
from core import familias_de_pagina  # noqa: E402
# O miolo da medida mora em `core/rodada.py` desde a PD-23, para o treino poder
# medir um peso novo sem importar script; os nomes seguem acessíveis por aqui.
from core.rodada import (  # noqa: E402,F401
    _cer_por_pagina, _erros_por_pagina, _gravar_predicoes, _ler_livro, _ler_referencia,
    _leitor_memorizado, _lexico_da_regua, _medidas_sem_saida, _medir_referencia,
    _predicao_estruturada, _sem_pdf, _totais, _versoes, identidade_do_manifesto,
    medir_paginas, paginas_do_manifesto, pioras, pioras_em_contagem)

#: A configuração que uma base de comparação tem de dividir com a rodada (L-01), com o
#: valor que uma rodada de antes da ME-00a — que não a gravava — tinha de fato.
_CONFIGURACAO_DA_IDENTIDADE = {"dpi": 300, "lexico": None, "camada": "nunca",
                              "geometria": True, "ensemble": False}


def _totais_semanticos(paginas: list[dict]) -> dict[str, dict[str, Any]]:
    """Agrega semântica por contagem, sem média de percentuais de páginas."""
    saida: dict[str, dict[str, Any]] = {}
    for nome in ("diagrams", "notation"):
        itens = [pagina.get("semantica", {}).get(nome)
                 for pagina in paginas if pagina.get("semantica", {}).get(nome)]
        if not itens:
            continue
        referencia = sum(int(item.get("referencia", 0)) for item in itens)
        predicao = sum(int(item.get("predicao", 0)) for item in itens)
        exatos = sum(int(item.get("exatos", item.get("exatas", 0)))
                    for item in itens)
        legais = sum(int(item.get("legais", 0)) for item in itens)
        total = max(referencia, predicao)
        saida[nome] = {
            "referencia": referencia, "predicao": predicao,
            "exatos": exatos, "legais": legais,
            "acuracia_exata": exatos / total if total else None,
            "acuracia_legal": legais / predicao if predicao else None,
        }
    layouts = [pagina.get("semantica", {}).get("layout")
               for pagina in paginas if pagina.get("semantica", {}).get("layout")]
    if layouts:
        saida["layout"] = {
            "paginas": len(layouts),
            "ordem_corretamente_classificada": all(
                item.get("ordem_corretamente_classificada") is True
                for item in layouts),
        }
    return saida


def _ultima_rodada(pasta: Path) -> dict | None:
    encontrada = _ultima_rodada_com_caminho(pasta)
    return encontrada[1] if encontrada is not None else None


def _carregar_rodada(caminho: Path) -> dict:
    try:
        valor = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError) as erro:
        raise ValueError(f"rodada de baseline ilegível: {caminho}") from erro
    if not isinstance(valor, dict):
        raise ValueError(f"rodada de baseline precisa ser um objeto: {caminho}")
    return valor


def _ultima_rodada_com_caminho(pasta: Path, corpus_sha256: str = ""
                               ) -> tuple[Path, dict] | None:
    """A rodada mais recente da pasta — e, com `corpus_sha256`, a mais recente **do mesmo
    corpus**: quando o manifesto muda (a ME-00c corrigiu o metadado de diagramas do
    `corpus_v2.json`), a base escolhida sozinha não pode ser uma do corpus de antes. A
    base dada à mão (`--comparar-com`) de outro corpus continua sendo recusada."""
    for caminho in sorted(pasta.glob("*.json"), reverse=True):
        rodada = _carregar_rodada(caminho)
        if not corpus_sha256 or str((rodada.get("corpus") or {}).get("corpus_sha256")
                                    or "") in ("", corpus_sha256):
            return caminho, rodada
    return None


def _validar_baseline(rodada: Mapping[str, Any], identidade: Mapping[str, Any],
                      caminho: Path) -> None:
    corpus_atual = str(identidade.get("corpus_sha256") or "")
    corpus_anterior = str(
        (rodada.get("corpus") or {}).get("corpus_sha256") or "")
    if corpus_atual and corpus_anterior and corpus_atual != corpus_anterior:
        raise ValueError(
            "baseline pertence a outro corpus: "
            f"{caminho} ({corpus_anterior} != {corpus_atual})")


def _nag_f1_das_paginas(paginas: list[dict], medidas: list[dict],
                        predicoes: list[dict]) -> dict[str, Any]:
    """O NAG-F1 sem dobra de cada página e o do corpus (M-05): vai em cada medida e no
    total, somando acertos e erros por código, e não a média das páginas."""
    texto_lido = {p["id"]: p["texto"] for p in predicoes if "id" in p}
    pagina_por_id = {p["id"]: p for p in paginas}
    total: dict[str, dict[str, int]] = {}
    for medida in medidas:
        if not medida.get("metricas") or medida["id"] not in texto_lido:
            continue
        referencia = str(_ler_referencia(pagina_por_id[medida["id"]]["referencia"])
                         .get("text", ""))
        medida["nag_f1"] = conta = nag_f1(referencia, texto_lido[medida["id"]])
        for codigo, valores in conta["por_codigo"].items():
            soma = total.setdefault(codigo, {"tp": 0, "fp": 0, "fn": 0})
            for chave in ("tp", "fp", "fn"):
                soma[chave] += valores[chave]

    def f1(conta):
        base = 2 * conta["tp"] + conta["fp"] + conta["fn"]
        return {**conta, "f1": (2 * conta["tp"] / base) if base else None}
    geral = {chave: sum(c[chave] for c in total.values()) for chave in ("tp", "fp", "fn")}
    return {"por_codigo": {c: f1(v) for c, v in sorted(total.items())}, "total": f1(geral)}


def _validar_configuracao(rodada: Mapping[str, Any], config: Mapping[str, Any],
                          caminho: Path) -> None:
    """A base foi medida na mesma configuração desta rodada? Senão, não compara.

    Comparar uma rodada com léxico com uma base sem ele, ou a 300 dpi com uma a 400, é
    medir a opção, e não a mudança. O que a base não gravou vale o padrão de então
    (`_CONFIGURACAO_DA_IDENTIDADE`); o interpretador só se compara quando as duas o têm.
    """
    anterior = rodada.get("config") or {}
    diferentes = []
    for chave, padrao in _CONFIGURACAO_DA_IDENTIDADE.items():
        antes = anterior.get(chave, padrao)
        agora = config.get(chave, padrao)
        if antes != agora:
            diferentes.append(f"{chave}: {antes!r} != {agora!r}")
    if anterior.get("interpretador") and config.get("interpretador") \
            and anterior["interpretador"] != config["interpretador"]:
        diferentes.append(f"interpretador: {anterior['interpretador']!r} "
                          f"!= {config['interpretador']!r}")
    if diferentes:
        raise ValueError(f"baseline medida noutra configuração: {caminho} ("
                         + "; ".join(diferentes) + ")")


def _falhas_de_comparacao(pioraram: list[str]) -> list[str]:
    return [f"regressão por página: {item}" for item in pioraram]


def _caminho_para_o_registro(caminho: Path) -> str:
    """O caminho relativo ao projeto, quando está nele: o JSON é versionado, e o caminho
    absoluto diria a pasta de quem rodou."""
    try:
        return caminho.resolve().relative_to(RAIZ).as_posix()
    except ValueError:
        return str(caminho)


def _agora() -> datetime.datetime:
    """A hora local que dá nome à rodada (um ponto só, para o teste fixá-la)."""
    return datetime.datetime.now()


def _servicos():
    """`(LearningService, OCRService)` com a rede carregada; levanta se ela não carrega."""
    from core.services.learning_service import LearningService
    from core.services.ocr_service import OCRService

    service = LearningService()
    if not service.load_predictor():
        raise RuntimeError(service.motivo_do_modelo())
    return service, OCRService()


def _intervalo(valor: str) -> list[int]:
    """`30` ou `10-20`, páginas visíveis, a partir de 1."""
    try:
        if "-" in valor:
            inicio, fim = (int(parte) for parte in valor.split("-", 1))
        else:
            inicio = fim = int(valor)
    except ValueError as erro:
        raise argparse.ArgumentTypeError("use N ou A-B, páginas a partir de 1") from erro
    if inicio < 1 or fim < inicio:
        raise argparse.ArgumentTypeError("use N ou A-B, com 1 ≤ A ≤ B")
    return list(range(inicio, fim + 1))


def _gravar_json(destino: Path, valor: Mapping[str, Any]) -> None:
    """Grava o JSON da rodada; **recusa** sobrescrever (M-25)."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    with open(destino, "x", encoding="utf-8", newline="\n") as arquivo:
        arquivo.write(json.dumps(valor, ensure_ascii=False, indent=1) + "\n")


def _destino_livre(pasta: Path, nome: str, sufixos: tuple[str, ...]) -> list[Path]:
    """Os caminhos da rodada, ou `FileExistsError` se algum já existe."""
    destinos = [pasta / (nome + sufixo) for sufixo in sufixos]
    for destino in destinos:
        if destino.exists():
            raise FileExistsError(f"a rodada não sobrescreve outra: {destino}")
    return destinos


def _configuracao(args, identidade_do_lexico) -> dict[str, Any]:
    return {
        "dpi": args.dpi,
        "fusao": "palavra",
        "diagramas": "recorte",
        "geometria": not args.sem_geometria,
        "ensemble": bool(args.usar_ensemble),
        "lexico": identidade_do_lexico,
        "camada": args.camada,
        "diagramas_lidos": args.diagramas,
        "interpretador": sys.executable,
        "variantes": args.variantes.identidade(),
    }


def _leitura_por_opcao(args, service, idioma="en"):
    """`(lex, probabilidade, identidade do léxico)` que `--com-lexico` pede."""
    if not args.com_lexico:
        return None, None, None
    lex, identidade = _lexico_da_regua(idioma)
    return lex, service.probabilidade_de, identidade


def _rodar_livro(args, rodadas: Path) -> int:
    """`--livro`: um PDF sem referência, com o veredito da camada e as predições (M-78)."""
    pdf = args.livro
    if not pdf.exists():
        raise FileNotFoundError(pdf)
    paginas = sorted({n - 1 for intervalo in (args.paginas or []) for n in intervalo}) or None
    service, ocr_service = _servicos()
    lex, probabilidade, identidade_do_lexico = _leitura_por_opcao(args, service, args.idioma)
    nome = f"{pdf.stem}-{_agora().strftime('%Y-%m-%d-%H%M%S')}"
    pasta = rodadas / "livros"
    destino, destino_predicoes = _destino_livre(pasta, nome, (".json", ".predicoes.jsonl"))
    inicio = time.time()
    medidas, predicoes = _ler_livro(
        pdf, service, ocr_service, paginas=paginas, idioma=args.idioma, dpi=args.dpi,
        camada=args.camada, lex=lex, probabilidade=probabilidade,
        geometria=not args.sem_geometria, ensemble=args.usar_ensemble,
        variantes=args.variantes, diagramas=args.diagramas)
    saida: dict[str, Any] = {
        "data": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "rotulo": args.rotulo,
        "livro": {"arquivo": pdf.name, "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
                  "paginas": [p + 1 for p in paginas] if paginas is not None else "todas"},
        "idioma": args.idioma,
        "config": _configuracao(args, identidade_do_lexico),
        "versoes": _versoes(service, ocr_service, args.idioma),
        "tempo_s": round(time.time() - inicio, 1),
        "paginas": medidas,
        "falhas": [m["pagina"] for m in medidas if m["falha"]],
        "disjuntor_disparou": any(m["disjuntor"] for m in medidas),
        "da_camada": sum(1 for m in medidas if m["leitura"] == "camada"),
    }
    if args.gravar_predicoes:
        pasta.mkdir(parents=True, exist_ok=True)
        saida["predicoes"] = {"arquivo": destino_predicoes.name,
                              "sha256": _gravar_predicoes(destino_predicoes, predicoes)}
    _gravar_json(destino, saida)
    print(f"{pdf.name}: {len(medidas)} página(s), {saida['da_camada']} da camada, "
          f"{len(saida['falhas'])} com falha, {saida['tempo_s']:.0f} s")
    print(f"rodada: {destino}")
    if args.gravar_predicoes:
        print(f"predições: {destino_predicoes} (sha256 {saida['predicoes']['sha256'][:12]})")
    if saida["disjuntor_disparou"]:
        print("o disjuntor do Tesseract disparou: a leitura dependeu do relógio, e a "
              "identidade não vale")
    return 1 if saida["falhas"] or saida["disjuntor_disparou"] else 0


def falhas_de_qualidade(totais: dict[str, dict[str, float]],
                        cobertura: dict[str, object], *,
                        max_cer_total: float | None = None,
                        max_cer_prose: float | None = None,
                        max_cer_notation: float | None = None,
                        exigir_cobertura: bool = False,
                        semanticas: Mapping[str, Mapping[str, Any]] | None = None,
                        min_diagram_exact: float | None = None,
                        min_diagram_legal: float | None = None,
                        min_notation_exact: float | None = None,
                        min_notation_legal: float | None = None,
                        exigir_ordem_layout: bool = False) -> list[str]:
    """Aplica limites absolutos opcionais à rodada já calculada.

    A comparação com a rodada anterior detecta regressão; este gate responde
    outra pergunta: ``esta`` saída está abaixo do limite aceitável? Os limites
    são opt-in porque um corpus em expansão pode ser medido sem ainda estar
    pronto para release. Quando um limite é informado, a métrica ausente é
    falha explícita, nunca um zero conveniente.
    """
    limites = {
        "total": (max_cer_total, "total"),
        "prose": (max_cer_prose, "prosa"),
        "notation": (max_cer_notation, "notação"),
    }
    falhas: list[str] = []
    for dominio, (limite, rotulo) in limites.items():
        if limite is None:
            continue
        limite = float(limite)
        if limite < 0:
            raise ValueError(f"limite de CER inválido para {rotulo}: {limite}")
        medidas = totais.get(dominio)
        if not isinstance(medidas, dict) or "cer" not in medidas:
            falhas.append(f"métrica ausente para CER {rotulo}")
            continue
        atual = float(medidas["cer"])
        if atual > limite:
            falhas.append(
                f"CER {rotulo} {atual:.2%} excede limite {limite:.2%}")
    if exigir_cobertura:
        faltando = [str(item) for item in (cobertura.get("faltando") or ())]
        if faltando:
            falhas.append("cobertura insuficiente: " + ", ".join(faltando))

    semanticas = semanticas or {}

    def exigir_semantica(nome: str, chave: str, limite: float | None,
                         rotulo: str) -> None:
        if limite is None:
            return
        limite = float(limite)
        if not 0.0 <= limite <= 1.0:
            raise ValueError(f"limite semântico inválido para {rotulo}: {limite}")
        valor = semanticas.get(nome, {}).get(chave)
        if valor is None:
            falhas.append(f"métrica semântica ausente para {rotulo}")
        elif float(valor) < limite:
            falhas.append(f"{rotulo} {float(valor):.2%} abaixo do limite {limite:.2%}")

    exigir_semantica("diagrams", "acuracia_exata", min_diagram_exact,
                     "FEN exato")
    exigir_semantica("diagrams", "acuracia_legal", min_diagram_legal,
                     "legalidade de diagramas")
    exigir_semantica("notation", "acuracia_exata", min_notation_exact,
                     "notação exata")
    exigir_semantica("notation", "acuracia_legal", min_notation_legal,
                     "legalidade de notação")
    if exigir_ordem_layout:
        ordem = semanticas.get("layout", {}).get(
            "ordem_corretamente_classificada")
        if ordem is not True:
            falhas.append("ordem de layout incorreta ou métrica ausente")
    return falhas


def _percentual(valor: float) -> str:
    return f"{valor * 100:6.2f}%"


def _limite_semantico(valor: str) -> float:
    try:
        limite = float(valor)
    except ValueError as erro:
        raise argparse.ArgumentTypeError("use um valor entre 0 e 1") from erro
    if not 0.0 <= limite <= 1.0:
        raise argparse.ArgumentTypeError("use um valor entre 0 e 1")
    return limite


def configurar_saida_terminal(stream=None):
    """Mantém relatórios Unicode imprimíveis em consoles Windows legados."""
    stream = stream or sys.stdout
    reconfigure = getattr(stream, "reconfigure", None)
    if callable(reconfigure):
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass
    return stream


def construir_parser() -> argparse.ArgumentParser:
    """O parser da rodada, importável sem rodar nada (M-01: a M-47 o lê pelo AST)."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifesto", type=Path,
                        default=RAIZ / "benchmarks" / "corpus_v2.json")
    parser.add_argument("--rodadas", type=Path, default=None,
                        help="a pasta das rodadas; sem ela, config.paths.pasta_das_rodadas()")
    parser.add_argument("--comparar-com", type=Path, default=None, action="append",
                        help="JSON de base (pode vir mais de uma vez: a da fase e a da "
                             "série); sem ele usa a última rodada da pasta")
    parser.add_argument("--linha", choices=("conserto", "melhoria"), default=None,
                        help="o portão da L-01 em contagem de erros, em vez do CER com "
                             "tolerância: conserto (o total sobe até 2) ou melhoria "
                             "(não sobe); nenhuma página ganha mais de 1 erro")
    parser.add_argument("--com-lexico", action="store_true",
                        help="lê com o léxico congelado e a prova visual do reparo, "
                             "como a janela com o dicionário ligado")
    parser.add_argument("--camada", choices=("nunca", "auto"), default="nunca",
                        help="auto: a página que a camada do PDF aceita sai dela (F110)")
    parser.add_argument("--gravar-predicoes", action="store_true",
                        help="grava o texto de cada página em <rodada>.predicoes.jsonl, "
                             "fora do git, e as versões no JSON")
    parser.add_argument("--livro", type=Path, default=None,
                        help="lê este PDF sem referência (inteiro ou em --paginas) e "
                             "grava o veredito da camada e as predições")
    parser.add_argument("--paginas", type=_intervalo, nargs="+", default=None,
                        help="com --livro: páginas visíveis, N ou A-B")
    parser.add_argument("--idioma", default="en", help="com --livro: o idioma do PDF")
    parser.add_argument("--diagramas", choices=("recorte", "render"), default="recorte",
                        help="render: lê o FEN de cada diagrama e o casa por IoU com a "
                             "referência .json (M-06); recorte, o de sempre, não lê")
    parser.add_argument("--variante", dest="variantes", action="append", default=[],
                        metavar="NOME=VALOR",
                        help="uma variante de leitura (M-84; repetível, tesseract.dpi=400); "
                             "sem nenhuma, a leitura de hoje")
    parser.add_argument("--tolerancia", type=float, default=0.001,
                        help="quanto o CER de uma página pode piorar sem "
                             "derrubar a rodada (0,001 = 0,1 ponto percentual)")
    parser.add_argument("--rotulo", default="",
                        help="uma linha sobre o que esta rodada estava medindo")
    parser.add_argument("--minimo-por-familia", type=int, default=3)
    parser.add_argument("--max-cer-total", type=float, default=None,
                        help="falha se o CER total do corpus exceder este limite")
    parser.add_argument("--max-cer-prosa", type=float, default=None,
                        help="falha se o CER de prosa exceder este limite")
    parser.add_argument("--max-cer-notacao", type=float, default=None,
                        help="falha se o CER de notação exceder este limite")
    parser.add_argument("--min-fen-exato", type=_limite_semantico, default=None)
    parser.add_argument("--min-fen-legal", type=_limite_semantico, default=None)
    parser.add_argument("--min-notacao-exata", type=_limite_semantico, default=None)
    parser.add_argument("--min-notacao-legal", type=_limite_semantico, default=None)
    parser.add_argument("--exigir-ordem-layout", action="store_true")
    parser.add_argument("--exigir-cobertura", action="store_true",
                        help="falha se alguma família tiver menos páginas que --minimo-por-familia")
    parser.add_argument("--dpi", type=int, default=300)
    parser.add_argument("--usar-ensemble", action="store_true",
                        help="mede o consenso de engines nas faixas de fallback")
    parser.add_argument("--sem-geometria", action="store_true",
                        help="lê sem a caixa pela geometria da linha (F112), "
                             "que a exportação liga — para o A/B dela")
    return parser


def main(argv: list[str] | None = None) -> int:
    configurar_saida_terminal()
    args = construir_parser().parse_args(argv)
    args.variantes = _variantes_de_texto(args.variantes)
    rodadas = args.rodadas or pasta_das_rodadas()
    if args.livro is not None:
        return _rodar_livro(args, rodadas)
    if args.paginas is not None:
        raise SystemExit("--paginas só vale com --livro: o corpus mede as páginas do manifesto")

    if not args.manifesto.exists():
        raise FileNotFoundError(args.manifesto)
    identidade = identidade_do_manifesto(args.manifesto)
    paginas = paginas_do_manifesto(args.manifesto)
    if not paginas:
        raise SystemExit("o manifesto não tem página com referência")

    nome = _agora().strftime("%Y-%m-%d-%H%M%S")
    destino, destino_predicoes = _destino_livre(rodadas, nome, (".json", ".predicoes.jsonl"))
    service, ocr_service = _servicos()
    lex, probabilidade, identidade_do_lexico = _leitura_por_opcao(args, service)
    config = _configuracao(args, identidade_do_lexico)

    inicio = time.time()
    predicoes: list[dict] = []
    medidas = medir_paginas(paginas, service, ocr_service, dpi=args.dpi,
                            ensemble=args.usar_ensemble,
                            geometria=not args.sem_geometria, avisar=print,
                            camada=args.camada, lex=lex, probabilidade=probabilidade,
                            predicoes=predicoes, variantes=args.variantes,
                            diagramas=args.diagramas)
    nags = _nag_f1_das_paginas(paginas, medidas, predicoes)
    disjuntor = any(medida.get("disjuntor") for medida in medidas)

    totais = _totais(medidas)
    semanticas = _totais_semanticos(medidas)
    cobertura = familias_de_pagina.resumo(
        medidas, minimo=args.minimo_por_familia)
    limites = {
        "max_cer_total": args.max_cer_total,
        "max_cer_prosa": args.max_cer_prosa,
        "max_cer_notacao": args.max_cer_notacao,
        "min_fen_exato": args.min_fen_exato,
        "min_fen_legal": args.min_fen_legal,
        "min_notacao_exata": args.min_notacao_exata,
        "min_notacao_legal": args.min_notacao_legal,
        "exigir_ordem_layout": args.exigir_ordem_layout,
    }
    falhas_qualidade = falhas_de_qualidade(
        totais, cobertura, max_cer_total=args.max_cer_total,
        max_cer_prose=args.max_cer_prosa,
        max_cer_notation=args.max_cer_notacao,
        exigir_cobertura=args.exigir_cobertura,
        semanticas=semanticas,
        min_diagram_exact=args.min_fen_exato,
        min_diagram_legal=args.min_fen_legal,
        min_notation_exact=args.min_notacao_exata,
        min_notation_legal=args.min_notacao_legal,
        exigir_ordem_layout=args.exigir_ordem_layout,
    )
    falhas_qualidade.extend(
        f"{medida['id']}: {medida['erro']}"
        for medida in medidas if medida.get("erro"))
    if disjuntor:
        # M-84: o disjuntor de uma rodada e não o da outra mede o prazo, e não a mudança.
        falhas_qualidade.append("o disjuntor do Tesseract disparou: o par não vale")
    if args.comparar_com:
        bases = [(caminho.resolve(), _carregar_rodada(caminho.resolve()))
                 for caminho in args.comparar_com]
    else:
        encontrada = _ultima_rodada_com_caminho(
            rodadas, str(identidade.get("corpus_sha256") or ""))
        bases = [(encontrada[0].resolve(), encontrada[1])] if encontrada else []
    pioraram: list[str] = []
    comparacoes = []
    for baseline_path, anterior in bases:
        _validar_baseline(anterior, identidade, baseline_path)
        if args.linha:
            # A L-01 compara contagens: só vale entre medidas da mesma configuração. O
            # portão de antes (CER com tolerância) segue sem esta conferência.
            _validar_configuracao(anterior, config, baseline_path)
            antes_da_base = _erros_por_pagina(anterior)
            desta = pioras_em_contagem(medidas, antes_da_base, args.linha)
        else:
            antes_da_base = _cer_por_pagina(anterior)
            desta = pioras(medidas, antes_da_base, args.tolerancia)
        pioraram.extend(f"[{baseline_path.name}] {linha}" if len(bases) > 1 else linha
                        for linha in desta)
        comparacoes.append({"baseline": str(baseline_path),
                            "matched_pages": len(antes_da_base), "pioras": desta})
    baseline_path, anterior = bases[0] if bases else (None, None)
    antes = _cer_por_pagina(anterior)
    falhas_comparacao = _falhas_de_comparacao(pioraram)
    falhas_gate = [*falhas_qualidade, *falhas_comparacao]

    rodada = {
        "data": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "rotulo": args.rotulo,
        "manifesto": _caminho_para_o_registro(args.manifesto),
        "corpus": identidade,
        "engine": ("livro.extrair+ensemble" if args.usar_ensemble
                    else "livro.extrair"),
        "config": config,
        "versoes": _versoes(service, ocr_service, paginas[0]["idioma"]),
        "comparison": {
            "baseline": str(baseline_path) if baseline_path else None,
            "baseline_corpus_sha256": (
                str((anterior.get("corpus") or {}).get("corpus_sha256") or "")
                if anterior else None),
            "matched_pages": len(antes),
            "linha": args.linha,
            "bases": comparacoes,
        },
        "tempo_s": round(time.time() - inicio, 1),
        "disjuntor_disparou": disjuntor,
        "paginas": medidas,
        "totais": totais,
        "nag_f1": nags,
        "semanticas": semanticas,
        "cobertura": cobertura,
        "quality_gate": {
            "enabled": bool(args.exigir_cobertura or any(
                valor is not None for chave, valor in limites.items()
                if chave != "exigir_ordem_layout")
                 or args.exigir_ordem_layout or anterior is not None
                 or bool(falhas_gate)),
            "passed": not falhas_gate,
            "limits": limites,
            "require_coverage": bool(args.exigir_cobertura),
            "failures": falhas_gate,
        },
    }
    print(f"{'página':28s} {'família':14s} {'CER prosa':>10s} {'CER notação':>12s} "
          f"{'CER total':>10s} {'antes':>10s}")
    for medida in medidas:
        if not medida.get("metricas"):
            print(f"{medida['id']:28s} {medida.get('erro', 'sem métrica')}")
            continue
        contas = medida["metricas"]
        cer = float(contas["total"]["cer"])
        anterior_da_pagina = antes.get(medida["id"])
        print(f"{medida['id']:28s} {medida['principal']:14s} "
              f"{_percentual(contas['prose']['cer']):>10s} "
              f"{_percentual(contas['notation']['cer']):>12s} "
              f"{_percentual(cer):>10s} "
              f"{_percentual(anterior_da_pagina) if anterior_da_pagina is not None else '—':>10s}")

    totais = rodada["totais"]
    print(f"\ncorpus ({len(medidas)} página(s)): CER total "
          f"{_percentual(totais['total']['cer'])}  prosa "
          f"{_percentual(totais['prose']['cer'])}  notação "
          f"{_percentual(totais['notation']['cer'])}")
    if semanticas.get("diagrams"):
        diagramas = semanticas["diagrams"]
        print("semântica: FEN exato "
              f"{_percentual(float(diagramas['acuracia_exata'] or 0))}  "
              "legalidade "
              f"{_percentual(float(diagramas['acuracia_legal'] or 0))}")
    if semanticas.get("notation"):
        notacao = semanticas["notation"]
        print("semântica: notação exata "
              f"{_percentual(float(notacao['acuracia_exata'] or 0))}  "
              "legalidade "
              f"{_percentual(float(notacao['acuracia_legal'] or 0))}")
    cobertura = rodada["cobertura"]
    print("cobertura por família: "
          + ", ".join(f"{familia} {n}" for familia, n in cobertura["cobertura"].items()))
    if cobertura["faltando"]:
        print(f"famílias com menos de {cobertura['minimo_por_familia']} páginas: "
              + ", ".join(cobertura["faltando"])
              + "  ← é o que o corpus ainda não mede")
    for documento, faltantes in cobertura.get("faltando_por_livro", {}).items():
        if faltantes:
            print(f"  {documento}: faltam " + ", ".join(faltantes))
    if falhas_gate:
        print("GATE DE QUALIDADE REPROVADO:")
        for falha in falhas_gate:
            print(f"  {falha}")

    if args.gravar_predicoes:
        rodadas.mkdir(parents=True, exist_ok=True)
        rodada["predicoes"] = {"arquivo": destino_predicoes.name,
                               "sha256": _gravar_predicoes(destino_predicoes, predicoes)}
    _gravar_json(destino, rodada)
    print(f"rodada: {destino}")
    if args.gravar_predicoes:
        print(f"predições: {destino_predicoes} "
              f"(sha256 {rodada['predicoes']['sha256'][:12]})")

    if pioraram:
        if args.linha:
            print(f"\nPIOROU além da L-01 (linha de {args.linha}):")
        else:
            print("\nPIOROU além da tolerância "
                  f"({args.tolerancia * 100:.2f} ponto(s) percentual(is)):")
        for linha in pioraram:
            print(f"  {linha}")
        return 1
    if falhas_gate:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
