"""Os símbolos dados a segmentação certa, nas páginas rotuladas e nos níveis do corpus por construção
(ME-02a do motor de estrutura: M-03, M-04 e a calibração da L-09; ME-02b: o conjunto do portão por classe).

    python scripts/medidas/medir_simbolos.py --paginas dev --rotulo simbolos_dev
    python scripts/medidas/medir_simbolos.py --portao --rotulo portao_dev
    python scripts/medidas/medir_simbolos.py --par custom_model_X.pth model_meta_X.json \
        custom_model_Y.pth model_meta_Y.json --rotulo par_11_09

**O conjunto do portão** (`--portao`, ME-02b, L-07): os recortes das classes de
`portao_por_classe.CLASSES_DO_PORTAO` no `dev`, nos seis níveis, pela mesma segmentação certa, no máximo
200 por classe e por nível (semente 2), gravados no depósito (`portao_por_classe.pasta_do_conjunto()`);
no `benchmarks/` vai só a contagem por classe, o erro do peso de produção e o n mínimo de cada uma.
`--par` lê o conjunto com os dois pesos e grava o veredito do L-07.

**A fonte vista** (`--fontes`, ME-02b, M-51): cada face de fonte da máquina (o Windows, `assets/fonts/` e
as `fonts/` do git, fora a `SimbolosDeXadrez.ttf` e as de `cmap` só de símbolo) que desenha alguma classe
de interesse — as 16 da lista sem real e as que validam a L-13 — tem as 24 variantes de cada classe
comparadas, pelo pHash, com a base de treino e as quarentenas da mesma classe do modelo; o par sai
`vista`, `nao_vista` ou `desconhecida` (`por_construcao.classificar_fontes`), com a régua calibrada na
Times New Roman. O índice dos pHash da base e a medida completa vão ao depósito; ao git, o resumo
(`resumo_das_fontes`).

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


def construir_portao(paginas: List[int], niveis: List[str], pdf: Path, livro_sha256: str):
    """O conjunto do portão por classe: os recortes da lista no real, com o teto por classe e nível."""
    import fitz

    from core import portao_por_classe as ppc
    from core.box_model import BoxEntry

    doc = fitz.open(pdf)
    imagens, rotulos, nivs = [], [], []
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
            rec, rot = ppc.recortes_casados(img, rotulados)
            imagens.extend(rec)
            rotulos.extend(rot)
            nivs.extend([nivel] * len(rot))
    ficam = ppc.limitar(rotulos, nivs)
    return ppc.ConjuntoDoPortao(
        np.stack([imagens[i] for i in ficam]) if ficam else np.zeros((0, 32, 32), np.uint8),
        [rotulos[i] for i in ficam], [ppc.REAL] * len(ficam), [nivs[i] for i in ficam],
        {"livro_sha256": livro_sha256, "paginas": paginas, "niveis": niveis,
         "semente_da_degradacao": SEMENTE_DA_DEGRADACAO, "teto_por_classe_e_nivel": ppc.TETO_POR_CLASSE_E_NIVEL,
         "semente": ppc.SEMENTE, "antes_do_teto": dict(Counter(rotulos))})


def tabela_do_portao(conjunto, certo: np.ndarray) -> Dict[str, dict]:
    """Por classe da lista: n, o erro do peso e o n mínimo (ou o efeito mínimo detectável abaixo dele)."""
    from core import portao_por_classe as ppc

    saida = {}
    for classe in ppc.CLASSES_DO_PORTAO:
        idx = [i for i, r in enumerate(conjunto.rotulos) if r == classe]
        if not idx:
            saida[classe] = {"n": 0, "regua": None}
            continue
        erro = float(1.0 - certo[idx].mean())
        minimo = ppc.n_minimo(erro)
        linha = {"n": len(idx), "regua": conjunto.reguas[idx[0]], "erro": round(erro, 4), "n_minimo": minimo,
                 "decide": minimo is not None and len(idx) >= minimo}
        if not linha["decide"]:
            linha["efeito_minimo"] = ppc.efeito_minimo_detectavel(len(idx), erro)
        saida[classe] = linha
    return saida


def julgar_par(anterior: tuple, novo: tuple) -> dict:
    """O L-07 de um par de pesos no conjunto do portão gravado."""
    from dataclasses import asdict

    from core import portao_por_classe as ppc

    conjunto = ppc.carregar()
    if conjunto is None:
        raise SystemExit(f"sem o conjunto do portão em {ppc.pasta_do_conjunto()}: rode --portao primeiro")
    v = ppc.avaliar(anterior, novo, conjunto)
    return {"anterior": mpc_sha(anterior[0]), "novo": mpc_sha(novo[0]), "situacao": v.situacao,
            "recusam": [c.classe for c in v.classes if c.recusa],
            "marcadas": [c.classe for c in v.classes if c.marcada], "sem_regua": v.sem_regua,
            "classes": [asdict(c) for c in v.classes]}


def mpc_sha(caminho) -> str:
    from scripts.medidas import medir_por_construcao as mpc

    return mpc.sha256_do_arquivo(Path(caminho))[:16]


FONTE_DA_CALIBRACAO = "times.ttf#0"
PROIBIDAS = frozenset({"simbolosdexadrez.ttf"})
EXTENSOES_DE_FONTE = (".ttf", ".otf", ".ttc")
MINIMO_DE_VARIANTES_COM_TINTA = 12


def classes_de_interesse(simbolos_dev: dict) -> tuple:
    """(as da lista sem real, as que validam a L-13): recall ≥ 0,90 ou n ≥ 800 no real, somados os níveis."""
    from core import portao_por_classe as ppc

    n: Counter = Counter()
    certos: Counter = Counter()
    for r in simbolos_dev["niveis"].values():
        for c, linha in (r.get("por_classe") or {}).items():
            n[c] += linha["n"]
            certos[c] += round(linha["recall"] * linha["n"])
    sem_real = [c for c in ppc.CLASSES_DO_PORTAO if not n[c]]
    validam = [c for c in ppc.CLASSES_DO_PORTAO if n[c] and (certos[c] / n[c] >= 0.90 or n[c] >= 800)]
    return sem_real, validam


def arquivos_de_fonte() -> List[Path]:
    import os
    import subprocess

    pastas = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts", RAIZ / "assets" / "fonts"]
    saida = [p for pasta in pastas if pasta.is_dir() for p in sorted(pasta.iterdir())
             if p.suffix.lower() in EXTENSOES_DE_FONTE]
    rastreadas = subprocess.run(["git", "ls-files", "fonts"], cwd=RAIZ, capture_output=True, text=True,
                                encoding="utf-8").stdout.split("\n")
    saida += [RAIZ / r for r in rastreadas if r and Path(r).suffix.lower() in EXTENSOES_DE_FONTE]
    return [p for p in saida if p.name.lower() not in PROIBIDAS]


def faces_candidatas(interesse: List[str]) -> List[dict]:
    """As faces com `cmap` Unicode que tem todos os códigos de alguma classe de interesse."""
    from fontTools.ttLib import TTCollection, TTFont

    saida = []
    for arquivo in arquivos_de_fonte():
        try:
            faces = (TTCollection(str(arquivo), lazy=True).fonts if arquivo.suffix.lower() == ".ttc"
                     else [TTFont(str(arquivo), lazy=True)])
        except Exception as erro:
            log.info("a fonte %s não abriu no fontTools: %s", arquivo.name, erro)
            continue
        for indice, face in enumerate(faces):
            try:
                tabelas = [face["cmap"].getcmap(3, 1), face["cmap"].getcmap(3, 10)]
                nome = face["name"].getDebugName(4) or arquivo.stem
            except Exception as erro:
                log.info("a face %s#%s sem cmap legível: %s", arquivo.name, indice, erro)
                continue
            codigos = set()
            for tabela in tabelas:
                if tabela is not None:
                    codigos |= set(tabela.cmap)
            if not codigos:
                continue   # só cmap de símbolo (3,0): a Wingdings, a Symbol
            classes = [c for c in interesse if all(ord(ch) in codigos for ch in c)]
            if not classes:
                continue
            saida.append({"chave": f"{arquivo.name.lower()}#{indice}", "arquivo": str(arquivo), "indice": indice,
                          "nome": nome, "sha256": mpc_sha_inteiro(arquivo), "classes": classes,
                          "letras": "".join(c for c in "abcdefghijklmnopqrstuvwxyz" if ord(c) in codigos)})
    return saida


def mpc_sha_inteiro(caminho) -> str:
    from scripts.medidas import medir_por_construcao as mpc

    return mpc.sha256_do_arquivo(Path(caminho))


def indice_da_base() -> Dict[str, np.ndarray]:
    """O pHash de cada recorte da base de treino e das quarentenas, pela classe do modelo; no depósito."""
    import hashlib

    import cv2

    from config.paths import deposito_de_predicoes, pasta_de_treino
    from core.avaliacao_pagina import normalizar
    from core.learner import folder_to_char

    pastas = [pasta_de_treino(), RAIZ / "revisao_ocr", RAIZ / "revisao_letras"]
    arquivos: Dict[str, List[Path]] = {}
    for pasta in pastas:
        if not pasta.is_dir():
            continue
        for sub in sorted(p for p in pasta.iterdir() if p.is_dir()):
            try:
                classe = normalizar(folder_to_char(sub.name, strict=True))
            except Exception:
                continue
            arquivos.setdefault(classe, []).extend(sorted(sub.glob("*.png")))
    impressao = hashlib.sha256("\n".join(f"{c}\t{len(v)}\t{v[-1].name if v else ''}"
                                         for c, v in sorted(arquivos.items())).encode("utf-8")).hexdigest()
    cache = deposito_de_predicoes() / "fonte_vista" / f"base_{impressao[:16]}.npz"
    if cache.is_file():
        with np.load(cache, allow_pickle=False) as z:
            return {str(c): z[f"h{i}"] for i, c in enumerate(z["classes"])}
    saida: Dict[str, np.ndarray] = {}
    for classe, lista in arquivos.items():
        hashes = []
        for arq in lista:
            img = cv2.imdecode(np.fromfile(str(arq), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
            if img is not None and img.size:
                hashes.append(pc.phash(cv2.resize(img, (32, 32))))
        saida[classe] = np.array(hashes, dtype=np.uint64)
    cache.parent.mkdir(parents=True, exist_ok=True)
    classes = sorted(saida)
    np.savez(cache, classes=np.array(classes), **{f"h{i}": saida[c] for i, c in enumerate(classes)})
    log.info("índice da base: %d classes, %d recortes", len(saida), sum(len(v) for v in saida.values()))
    return saida


def medir_fontes(simbolos_dev: dict) -> dict:
    """A M-51: cada (face, classe) contra a base, a calibração na Times, e as quatro do renderizado."""
    from core.avaliacao_pagina import normalizar

    sem_real, validam = classes_de_interesse(simbolos_dev)
    letras = list("abcdefghijklmnopqrstuvwxyz")
    base = indice_da_base()
    faces = faces_candidatas(sem_real + validam + [c for c in letras if c not in validam])
    fracoes: Dict[str, Dict[str, float]] = {}
    variantes: Dict[str, Dict[str, int]] = {}
    for face in faces:
        alvo = [c for c in face["classes"] if c in sem_real or c in validam]
        if face["chave"] == FONTE_DA_CALIBRACAO:
            alvo += [c for c in letras if c not in alvo and c in face["letras"]]
        fracoes[face["chave"]], variantes[face["chave"]] = {}, {}
        for classe in alvo:
            vs = pc.variantes_do_glifo((face["arquivo"], face["indice"]), classe, rotulo=f"{face['chave']}|{classe}")
            if len(vs) < MINIMO_DE_VARIANTES_COM_TINTA:
                continue   # a fonte não desenha a classe: glifo vazio
            variantes[face["chave"]][classe] = len(vs)
            fracoes[face["chave"]][classe] = pc.fracao_com_gemeo([pc.phash(v) for v in vs],
                                                                 base.get(normalizar(classe)))
    classes = pc.classificar_fontes(fracoes, FONTE_DA_CALIBRACAO)
    times = fracoes.get(FONTE_DA_CALIBRACAO, {})
    calibracao = {"fonte": FONTE_DA_CALIBRACAO, "vale": pc.calibracao_vale(times),
                  "letras_vistas": sum(pc.classe_da_fonte(times.get(c, 0.0)) == pc.VISTA for c in letras)}
    ranking = sorted(((sum(classes[f["chave"]].get(c) == pc.NAO_VISTA for c in sem_real), f["chave"])
                      for f in faces), key=lambda x: (-x[0], x[1]))
    escolhidas = [chave for n, chave in ranking[:4] if n > 0]
    return {"sem_real": sem_real, "validam": validam, "calibracao": calibracao,
            "base": {c: int(len(v)) for c, v in sorted(base.items())},
            "fontes": [{**{k: f[k] for k in ("chave", "nome", "sha256")},
                        "classes": {c: {"f": round(fracoes[f["chave"]][c], 4), "variantes": variantes[f["chave"]][c],
                                        "classe": classes[f["chave"]][c]} for c in fracoes[f["chave"]]}}
                       for f in faces],
            "escolhidas": escolhidas}


def resumo_das_fontes(saida: dict) -> dict:
    """O que vai ao git da medida da M-51: o f de cada par e as variantes só quando faltam, o SHA de cada
    face e a contagem das classes; o completo (com a classe de cada par) fica no depósito."""
    fontes = []
    for f in saida["fontes"]:
        classes = f["classes"]
        fontes.append({"chave": f["chave"], "nome": f["nome"], "sha256": f["sha256"],
                       "f": {c: v["f"] for c, v in classes.items()},
                       "variantes_com_tinta": {c: v["variantes"] for c, v in classes.items()
                                               if v["variantes"] < len(pc.CORPOS_DAS_VARIANTES) * len(pc.NIVEIS)},
                       "pares": dict(Counter(v["classe"] for v in classes.values()))})
    return {**{k: v for k, v in saida.items() if k != "fontes"}, "fontes": fontes,
            "pares": dict(Counter(v["classe"] for f in saida["fontes"] for v in f["classes"].values()))}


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
    ap.add_argument("--portao", action="store_true",
                    help="grava o conjunto do portão por classe (L-07) e o n mínimo de cada classe")
    ap.add_argument("--par", nargs=4, metavar=("PTH_ANTERIOR", "META_ANTERIOR", "PTH_NOVO", "META_NOVO"),
                    help="o L-07 de um par de pesos no conjunto do portão gravado")
    ap.add_argument("--fontes", action="store_true",
                    help="a fonte vista da M-51: cada face de fonte contra a base de treino, calibrada na Times")
    args = ap.parse_args(argv)

    if args.fontes:
        from scripts.medidas import medir_por_construcao as mpc_

        inicio = time.time()
        with open(mpc_.PASTA_DE_SAIDA / "simbolos_dev.json", encoding="utf-8") as f:
            saida = medir_fontes(json.load(f))
        saida["segundos"] = round(time.time() - inicio, 1)
        from config.paths import deposito_de_predicoes

        mpc_.gravar_json(deposito_de_predicoes() / "fonte_vista" / f"{args.rotulo}.json", saida)
        mpc_.gravar_json(mpc_.PASTA_DE_SAIDA / f"{args.rotulo}.json", resumo_das_fontes(saida))
        print(json.dumps({"calibracao": saida["calibracao"], "faces": len(saida["fontes"]),
                          "escolhidas": saida["escolhidas"]}, ensure_ascii=False))
        return 0
    if args.par:
        saida = julgar_par((Path(args.par[0]), Path(args.par[1])), (Path(args.par[2]), Path(args.par[3])))
        mpc.gravar_json(mpc.PASTA_DE_SAIDA / f"{args.rotulo}.json", saida)
        print(json.dumps({k: saida[k] for k in ("situacao", "recusam", "marcadas")}, ensure_ascii=False))
        return 0
    pc.conferir_versoes()
    conjunto = mpc.carregar_conjunto()
    paginas = mpc.paginas_pedidas(conjunto, args.paginas)
    pdf = mpc.pdf_do_dvoretsky(args.pdf)
    if mpc.sha256_do_arquivo(pdf) != conjunto["livro_sha256"]:
        raise SystemExit("o PDF não é o do conjunto (SHA-256 diferente)")
    model, meta, device = carregar_modelo(args.modelo, args.meta)
    inicio = time.time()
    if args.portao:
        from core import portao_por_classe as ppc

        niveis_pedidos = [n for n in args.niveis.split(",") if n]
        conjunto = construir_portao(paginas, niveis_pedidos, pdf, conjunto["livro_sha256"])
        pasta = ppc.gravar(conjunto)
        tabela = tabela_do_portao(conjunto, ppc.acertos(model, meta, device, conjunto))
        saida = {"peso": mpc.sha256_do_arquivo(Path(args.modelo))[:16], "paginas": args.paginas,
                 "recortes": len(conjunto), "antes_do_teto": conjunto.dados["antes_do_teto"],
                 "classes": tabela, "segundos": round(time.time() - inicio, 1)}
        mpc.gravar_json(mpc.PASTA_DE_SAIDA / f"{args.rotulo}.json", saida)
        print(f"{len(conjunto)} recortes em {pasta}")
        print(json.dumps({c: (r["n"], r.get("n_minimo")) for c, r in tabela.items()}, ensure_ascii=False))
        return 0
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
