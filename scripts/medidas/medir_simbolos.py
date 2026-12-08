"""Os símbolos dados a segmentação certa, nas páginas rotuladas e nos níveis do corpus por construção
(ME-02a do motor de estrutura: M-03, M-04 e a calibração da L-09).

    python scripts/medidas/medir_simbolos.py --paginas dev --rotulo simbolos_dev

**A mesma régua dos dois lados.** A taxa de acerto "dada a segmentação certa" é a de
`calibracao_de_pagina.coletar`: as caixas do OpenCV (`BoxService.generate_boxes_opencv`), casadas com
as rotuladas pelo `avaliacao_pagina.comparar` (o centro dentro, o IoU desempata), e só os pares contam.
Nas páginas rotuladas, o rótulo é o do `.box`; no corpus por construção, é o glifo da camada pelo mapa
da fonte (`por_construcao.verdade_da_pagina`), com a caixa levada pela afim do nível. O glifo cujo
rótulo não é classe do modelo vai ao balde `segmentacao`; o glifo sem caixa casada, ao `sem_box`.

Por nível sai a acurácia, a precisão e o recall por classe, a confusão por par, e o AUROC e o ECE
(a temperatura do `model_meta.json`) por família — letra, algarismo, figurina, símbolo, pontuação.

**A calibração da L-09**: cada página rotulada recebe o nível de acurácia mais próxima da dela; a que
cai fora do intervalo dos níveis (mais certa que o mais leve ou mais errada que o mais pesado) para a
fase, e vai ao usuário. As páginas de régua (`config.paths.manifesto_de_proveniencia`) não entram.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from core import por_construcao as pc  # noqa: E402
from core.log import logger  # noqa: E402

log = logger(__name__)

SEMENTE_DA_DEGRADACAO = 2


def _num(x) -> Optional[float]:
    """O número para o JSON; o NaN (AUROC sem erro nenhum, ou sem acerto) sai `None`."""
    x = float(x)
    return None if x != x else round(x, 6)


def familia(c: str) -> str:
    classe = pc.classe_do_caractere(c[0]) if c else "símbolo"
    return "símbolo" if classe == "espaço" else classe


def _aceitaveis(meta: dict) -> Dict[str, List[int]]:
    from core.avaliacao_pagina import normalizar

    saida: Dict[str, List[int]] = {}
    for k, c in meta["idx_to_char"].items():
        saida.setdefault(normalizar(c), []).append(int(k))
    return saida


def medir_boxes(model, meta, device, img: np.ndarray, rotulados) -> dict:
    """Os pares (logits, rótulo) de uma página dada a segmentação certa, e os dois baldes."""
    from PIL import Image

    from core.avaliacao_pagina import comparar, normalizar
    from core.calibracao_de_pagina import _logits
    from core.services.box_service import BoxService

    aceitaveis = _aceitaveis(meta)
    boxes = BoxService.generate_boxes_opencv(Image.fromarray(img), separar_colados=True)
    if not boxes:
        return {"logits": np.zeros((0, meta["num_classes"])), "rotulos": [], "originais": [], "segmentacao": 0,
                "sem_box": len(rotulados)}
    lg = _logits(model, device, [img[b.y1:b.y2, b.x1:b.x2] for b in boxes])
    pares = comparar(boxes, rotulados).pares
    linhas, rotulos, originais, segmentacao = [], [], [], 0
    for i, j in pares:
        rotulo = normalizar(rotulados[j].char)
        if rotulo not in aceitaveis:
            segmentacao += 1
            continue
        linhas.append(lg[i])
        rotulos.append(rotulo)
        originais.append(rotulados[j].char)
    return {"logits": np.stack(linhas) if linhas else np.zeros((0, meta["num_classes"])),
            "rotulos": rotulos, "originais": originais, "segmentacao": segmentacao,
            "sem_box": len(rotulados) - len(pares)}


def resumir(partes: List[dict], meta: dict) -> dict:
    """Acurácia, AUROC e ECE (geral e por família), precisão e recall por classe, a confusão por par."""
    from core import calibracao

    aceitaveis = _aceitaveis(meta)
    idx_to_char = {int(k): v for k, v in meta["idx_to_char"].items()}
    temperatura = float(meta.get("temperatura") or 1.0)
    logits = np.concatenate([p["logits"] for p in partes]) if partes else np.zeros((0, 1))
    rotulos = [r for p in partes for r in p["rotulos"]]
    # O caractere antes da equivalência: a figurina (♔) e a letra (K) são a mesma classe do modelo, mas
    # famílias e confusões diferentes.
    originais = [o for p in partes for o in p["originais"]]
    n = len(rotulos)
    saida = {"n": n, "segmentacao": sum(p["segmentacao"] for p in partes),
             "sem_box": sum(p["sem_box"] for p in partes), "temperatura": round(temperatura, 4)}
    if not n:
        return saida
    mascaras = np.zeros((n, meta["num_classes"]), dtype=bool)
    for k, r in enumerate(rotulos):
        mascaras[k, aceitaveis[r]] = True
    previsto = logits.argmax(axis=1)
    certo = mascaras[np.arange(n), previsto]
    geral = calibracao.resumo(logits, mascaras, temperatura)
    saida.update({"acuracia": _num(certo.mean()), "ece": _num(geral["ece"]), "auroc": _num(geral["auroc"])})
    por_familia = {}
    fam = np.array([familia(o) for o in originais])
    for f in sorted(set(fam)):
        sel = fam == f
        r = calibracao.resumo(logits[sel], mascaras[sel], temperatura)
        por_familia[f] = {"n": int(sel.sum()), "acuracia": _num(certo[sel].mean()), "ece": _num(r["ece"]),
                          "auroc": _num(r["auroc"])}
    saida["por_familia"] = por_familia
    recall: Dict[str, List[int]] = defaultdict(lambda: [0, 0])
    precisao: Dict[str, List[int]] = defaultdict(lambda: [0, 0])
    confusao: Counter = Counter()
    for k, o in enumerate(originais):
        lido = idx_to_char.get(int(previsto[k]), "?")
        recall[o][0] += int(certo[k])
        recall[o][1] += 1
        precisao[lido][0] += int(certo[k])
        precisao[lido][1] += 1
        if not certo[k]:
            confusao[f"{o}→{lido}"] += 1
    saida["por_classe"] = {c: {"n": t, "recall": round(a / t, 4),
                               "precisao": (round(precisao[c][0] / precisao[c][1], 4)
                                            if precisao[c][1] else None)}
                           for c, (a, t) in sorted(recall.items())}
    saida["confusao"] = sorted(confusao.items(), key=lambda kv: (-kv[1], kv[0]))[:20]
    return saida


def rotuladas(model, meta, device) -> Dict[str, dict]:
    """Cada página rotulada (menos as de régua), medida pela mesma régua."""
    from PIL import Image

    from core import coleta
    from core.avaliacao_pagina import carregar_box
    from core.calibracao_de_pagina import MIN_ROTULADOS, paginas_rotuladas

    recusados = coleta.livros_recusados()
    saida = {}
    for imagem, caminho_box in paginas_rotuladas(str(RAIZ)):
        nome = Path(imagem).name
        if coleta.sha256_do_arquivo(imagem) in recusados:
            log.info("a página rotulada %s é de régua: fica fora da calibração", nome)
            continue
        img = Image.open(imagem).convert("L")
        rotulados = carregar_box(caminho_box, img.size[1])
        if len(rotulados) < MIN_ROTULADOS:
            continue
        saida[nome] = resumir([medir_boxes(model, meta, device, np.array(img), rotulados)], meta)
    return saida


def por_construcao(model, meta, device, paginas: List[int], niveis: List[str], pdf: Path) -> Dict[str, dict]:
    import fitz

    from core.box_model import BoxEntry

    doc = fitz.open(pdf)
    partes: Dict[str, List[dict]] = {n: [] for n in niveis}
    for pagina in paginas:
        page = doc[pagina - 1]
        verdade = pc.verdade_da_pagina(page)
        limpa = pc.pagina_limpa(page)
        mascara = pc.mascara_da_trama(page, limpa.shape)
        for nivel in niveis:
            img, afim = pc.degradar(limpa, nivel, SEMENTE_DA_DEGRADACAO, pagina, mascara_da_trama=mascara)
            levada = verdade.levada(afim)
            rotulados = [BoxEntry(g.texto, int(g.caixa[0]), int(g.caixa[1]),
                                  int(round(g.caixa[2])), int(round(g.caixa[3])))
                         for ln in levada.linhas for g in ln.glifos]
            partes[nivel].append(medir_boxes(model, meta, device, img, rotulados))
    return {nivel: resumir(partes[nivel], meta) for nivel in niveis}


def calibrar(reais: Dict[str, dict], niveis: Dict[str, dict]) -> dict:
    """A L-09: o nível de acurácia mais próxima de cada página rotulada, e as que caem fora."""
    acuracias = {n: r["acuracia"] for n, r in niveis.items() if "acuracia" in r}
    minimo, maximo = min(acuracias.values()), max(acuracias.values())
    saida = {}
    for nome, r in reais.items():
        if "acuracia" not in r:
            continue
        a = r["acuracia"]
        saida[nome] = {"acuracia": a, "n": r["n"],
                       "nivel": min(acuracias, key=lambda n: abs(acuracias[n] - a)),
                       "fora": a > maximo or a < minimo}
    return {"intervalo_dos_niveis": [minimo, maximo], "paginas": saida,
            "fora": sorted(n for n, r in saida.items() if r["fora"])}


def main(argv: Optional[List[str]] = None) -> int:
    from scripts.medidas import medir_por_construcao as mpc
    from scripts.medidas.calibrar_modelo import carregar_modelo

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--paginas", default="dev")
    ap.add_argument("--niveis", default=",".join(pc.NIVEIS))
    ap.add_argument("--modelo", default=str(RAIZ / "custom_model.pth"))
    ap.add_argument("--meta", default=str(RAIZ / "model_meta.json"))
    ap.add_argument("--pdf")
    ap.add_argument("--rotulo", required=True)
    args = ap.parse_args(argv)

    pc.conferir_versoes()
    conjunto = mpc.carregar_conjunto()
    paginas = mpc.paginas_pedidas(conjunto, args.paginas)
    pdf = mpc.pdf_do_dvoretsky(args.pdf)
    if mpc.sha256_do_arquivo(pdf) != conjunto["livro_sha256"]:
        raise SystemExit("o PDF não é o do conjunto (SHA-256 diferente)")
    model, meta, device = carregar_modelo(args.modelo, args.meta)
    inicio = time.time()
    reais = rotuladas(model, meta, device)
    niveis = por_construcao(model, meta, device, paginas, [n for n in args.niveis.split(",") if n], pdf)
    saida = {"peso": mpc.sha256_do_arquivo(Path(args.modelo))[:16], "paginas": args.paginas,
             "semente": SEMENTE_DA_DEGRADACAO, "niveis": niveis, "rotuladas": reais,
             "calibracao": calibrar(reais, niveis), "segundos": round(time.time() - inicio, 1)}
    mpc.gravar_json(mpc.PASTA_DE_SAIDA / f"{args.rotulo}.json", saida)
    print(json.dumps({"niveis": {n: r.get("acuracia") for n, r in niveis.items()},
                      "calibracao": saida["calibracao"]}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
