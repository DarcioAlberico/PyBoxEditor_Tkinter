"""A fila de suspeitas de páginas reais, para conferir a régua contra o impresso.

    python scripts/fila_de_suspeitas.py "PDF/.../livro.pdf" --paginas 30
    python scripts/fila_de_suspeitas.py livro.pdf --paginas 34 47 --limite 4

Lê as páginas pedidas com o leitor de produção pela fachada editorial
(`core.editorial_legacy.pipeline_de_producao` — o mesmo caminho do menu
"Documento editorial") e imprime a fila de revisão de cada uma: os blocos
que entraram, por que entraram (em frase), e as linhas suspeitas com a
leitura da cadeia própria e a do motor. Com `--referencia`, marca cada linha
suspeita que **não** está na referência humana (`pNNN.txt`, ver
`preview_ocr/referencia/LEIA-ME.txt`) como acerto da régua — e conta, do
lado de lá, as linhas erradas que a régua deixou passar. É o instrumento do
aceite do item 2 da lista de `docs/REVISAO_MODOS_OCR.md`: "a fila contém os
resíduos e mais nada além de N por página". Só o interpretador do `.venv`
tem o torch que o modelo pede.

Com `--motor` (ME-08b do motor de estrutura, M-83), a leitura roda em `propor`, e cada suspeita do
motor na fila ganha o veredito **dela** — e não o da linha, que daria à suspeita o crédito do erro de
outro token: no lance, o trecho lido é alinhado ao token da referência (`alinhar_tokens`, o mesmo
alinhamento do A/B) e é **acerto** quando difere dele, e **útil** quando a primeira alternativa é a
referência; no `diagrama_difere`, a figura se casa por IoU com o diagrama do gabarito da página
(`benchmarks/estrutura/<exemplo>.json`, M-06/M-07) e é acerto quando o FEN lido difere do gabarito.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from core.editorial_legacy import OpcoesDeLeitura, pipeline_de_producao  # noqa: E402
from core.editorial_pipeline import DocumentSource, ProcessOptions  # noqa: E402
from core.editorial_review import build_review_queue  # noqa: E402
from core.ocr_ab import alinhar_tokens, normalizar_tipografia  # noqa: E402

_RE_NUMERO_DE_LANCE = re.compile(r"^\d{1,3}\.{1,3}")


def _sem_numero(token: str) -> str:
    """O token sem o número de lance colado ("23.Txe5" → "Txe5") e sem a tipografia do A/B."""
    return _RE_NUMERO_DE_LANCE.sub("", " ".join(normalizar_tipografia(token).split()))


def _tokens_com_posicao(texto: str) -> list[tuple[str, int, int]]:
    return [(m.group(0), m.start(), m.end()) for m in re.finditer(r"\S+", texto)]


def veredito_por_suspeita(textos_da_pagina: list[tuple[str, str]], alvo: str, inicio: int, fim: int,
                          referencia: str, alternativas: list[str] = ()) -> dict:
    """O veredito de uma suspeita de lance (M-83): `textos_da_pagina` são `(bloco, texto)` na ordem da
    página; a suspeita está no bloco `alvo`, em `[inicio:fim]`. Alinha os tokens da página inteira aos
    da referência e olha o token que contém o trecho: **acerto** se o lido difere do token da
    referência (a suspeita apontou um erro de leitura), **útil** se a primeira alternativa é ele.
    `None` no acerto quando o token não se alinha a nada."""
    predicao, onde = [], None
    for bloco, texto in textos_da_pagina:
        for token, a, z in _tokens_com_posicao(texto):
            if bloco == alvo and a <= inicio < z and onde is None:
                onde = len(predicao)
            predicao.append(token)
    referencia_tokens = normalizar_tipografia(referencia).split()
    if onde is None:
        return {"acerto": None, "util": False, "lido": "", "referencia": None}
    k, lido_token = -1, predicao[onde]
    for ref, pred in alinhar_tokens(referencia_tokens, predicao):
        if pred is not None:
            k += 1
        if pred is not None and k == onde:
            if ref is None:
                return {"acerto": None, "util": False, "lido": lido_token, "referencia": None}
            certo = _sem_numero(ref)
            lido = _sem_numero(lido_token)
            util = bool(alternativas) and _sem_numero(alternativas[0]).rstrip("+#!?") == certo.rstrip("+#!?")
            return {"acerto": lido != certo, "util": util, "lido": lido_token, "referencia": ref}
    return {"acerto": None, "util": False, "lido": lido_token, "referencia": None}


def _iou(a, b) -> float:
    if not a or not b:
        return 0.0
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    uniao = a[2] * a[3] + b[2] * b[3] - inter
    return inter / uniao if uniao else 0.0


def veredito_do_diagrama(fen_lido: str, caixa, gabarito: list[dict], piso: float = 0.5) -> dict:
    """O veredito do `diagrama_difere` (M-83): a figura casa por IoU (≥ `piso`) com um diagrama do
    gabarito; é acerto quando as casas lidas diferem das do gabarito. Sem par, `None`."""
    melhor = max(gabarito, key=lambda d: _iou(caixa, d.get("caixa")), default=None)
    if melhor is None or _iou(caixa, melhor.get("caixa")) < piso:
        return {"acerto": None, "gabarito": None}
    certo = str(melhor.get("fen") or "").split(" ")[0]
    return {"acerto": str(fen_lido or "").split(" ")[0] != certo, "gabarito": certo}


def _na_referencia(texto: str, referencia: str) -> bool:
    """A linha está na referência como está (ignorando a tipografia que o
    A/B também ignora e as quebras de linha)?"""
    alvo = " ".join(normalizar_tipografia(texto).split())
    # Inteira, e não como prefixo: `35.♔h3 1` está dentro de `35.♔h3 1–0`.
    return bool(alvo) and f" {alvo} " in f" {referencia} "


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--paginas", nargs="+", type=int, default=[30],
                        help="páginas visíveis, começando em 1")
    parser.add_argument("--idioma", default="en")
    parser.add_argument("--limite", type=int, default=0,
                        help="teto de itens por página (0 = todos)")
    parser.add_argument("--referencia", type=Path, default=None,
                        help="pasta com pNNN.txt para conferir as linhas suspeitas")
    parser.add_argument("--saida", type=Path, default=None,
                        help="grava a fila em JSON")
    parser.add_argument("--motor", action="store_true",
                        help="lê em `propor` e dá a cada suspeita do motor o veredito dela (M-83)")
    parser.add_argument("--gabarito", type=Path, default=None,
                        help="o gabarito da página (benchmarks/estrutura/<exemplo>.json), para o diagrama_difere")
    return parser


def main() -> int:
    parser = construir_parser()
    args = parser.parse_args()
    if not args.pdf.exists():
        raise FileNotFoundError(args.pdf)

    from core.services.learning_service import LearningService
    from core.services.ocr_service import OCRService

    pipeline, extrator = pipeline_de_producao(
        LearningService(), OCRService(),
        OpcoesDeLeitura(idioma=args.idioma, diagramas="render"))
    documento = pipeline.process(
        DocumentSource.from_path(args.pdf),
        ProcessOptions(language=args.idioma, use_cache=False,
                       page_indices=tuple(n - 1 for n in args.paginas),
                       motor_de_estrutura="propor" if args.motor else "desligado"))
    fila = build_review_queue(documento, limite_por_pagina=args.limite or None)
    inteira = build_review_queue(documento)

    resumo = {}
    for numero in args.paginas:
        referencia = ""
        if args.referencia is not None:
            caminho = args.referencia / f"p{numero:03d}.txt"
            if caminho.exists():
                referencia = " ".join(normalizar_tipografia(
                    caminho.read_text(encoding="utf-8")).split())
        pagina = next(p for p in documento.pages if p.page_index == numero - 1)
        itens = fila.filter(page_index=numero - 1).items
        todos = inteira.filter(page_index=numero - 1).items
        blocos = len(pagina.blocks)
        print(f"\n=== página {numero}: {len(itens)} de {blocos} blocos na fila"
              f"{'' if len(todos) == len(itens) else f' (de {len(todos)} suspeitos)'} ===")
        acertos = falsos = 0
        suspeitas_ids = set()
        textos = [(b.id, b.decision.value if isinstance(b.decision.value, str) else "")
                  for b in sorted(pagina.blocks, key=lambda b: b.order)]
        gabarito_dos_diagramas = []
        if args.gabarito is not None and args.gabarito.exists():
            gabarito_dos_diagramas = json.loads(args.gabarito.read_text(encoding="utf-8")).get("diagramas") or []
        for item in itens:
            suspeita = item.suspeita_do_motor
            if suspeita is not None:
                if suspeita["codigo"] == "diagrama_difere":
                    fen = item.value.get("fen", "") if isinstance(item.value, dict) else ""
                    veredito = veredito_do_diagrama(fen, item.bbox, gabarito_dos_diagramas)
                else:
                    veredito = veredito_por_suspeita(textos, item.target_id, suspeita["inicio"], suspeita["fim"],
                                                     referencia, suspeita.get("alternativas") or [])
                suspeita_veredito = dict(veredito)
                item.metadata["veredito_do_motor"] = suspeita_veredito
                print(f"[{item.severity:3d}] MOTOR {suspeita['codigo']}: «{suspeita['trecho']}» → "
                      f"{veredito}")
                continue
            print(f"[{item.severity:3d}] {item.kind:10s} conf={item.confidence:.2f} "
                  f"{item.status}")
            for motivo in item.motivos:
                print(f"       • {motivo}")
            for linha in item.linhas_suspeitas:
                suspeitas_ids.add(linha.evidence_id)
                veredito = ""
                if referencia:
                    certa = _na_referencia(linha.texto, referencia)
                    veredito = "  [linha CERTA na referência]" if certa else "  [erro real]"
                    acertos += 0 if certa else 1
                    falsos += 1 if certa else 0
                print(f"       ~ {linha.texto!r}{veredito}")
                print(f"           cadeia: {linha.ancora!r}")
                print(f"           motor : {linha.motor!r}")
                for motivo in linha.motivos:
                    print(f"           → {motivo}")
        escapadas = []
        if referencia:
            for block in pagina.blocks:
                for meta in block.metadata.get("linhas", ()):
                    if meta["evidence_id"] in suspeitas_ids or not meta["texto"].strip():
                        continue
                    if not _na_referencia(meta["texto"], referencia):
                        escapadas.append(meta["texto"])
            print(f"\n  régua: {acertos} linha(s) suspeita(s) com erro real, {falsos} "
                  f"falso(s) positivo(s); {len(escapadas)} linha(s) erradas fora da fila:")
            for texto in escapadas:
                print(f"    - {texto!r}")
        resumo[numero] = {"blocos": blocos, "na_fila": len(itens), "suspeitos": len(todos),
                          "erros_reais": acertos, "falsos_positivos": falsos,
                          "escapadas": escapadas,
                          "itens": [item.to_dict() for item in itens]}
    if args.saida is not None:
        args.saida.parent.mkdir(parents=True, exist_ok=True)
        args.saida.write_text(json.dumps(resumo, ensure_ascii=False, indent=1) + "\n",
                              encoding="utf-8")
        print(f"\nfila gravada em {args.saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
