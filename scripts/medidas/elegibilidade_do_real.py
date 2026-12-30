"""Que páginas dos livros a rede já viu no treino: a elegibilidade do real ampliado (ME-02c, L-23 (a)).

    python scripts/medidas/elegibilidade_do_real.py --controles
    python scripts/medidas/elegibilidade_do_real.py --livro "Razuvaev*/*.pdf" --passo 1 --gravar razuvaev.jsonl
    python scripts/medidas/elegibilidade_do_real.py --resumir razuvaev.jsonl

**Por que existe.** O real ampliado decide se uma melhoria entra, e só vale em página fora do treino. A
identidade do recorte é a do coletor (`coleta._impressao`, os 32×32 que a rede recebe): a página é vista
quando mais de 1% dos recortes dela (as caixas do OpenCV) têm a impressão de algum recorte da base de
treino ou das quarentenas.

**O dpi decide a medida.** A impressão só coincide na resolução em que o recorte nasceu: a página
rotulada a 300 dpi dá 96% a 300 e zero a 150 e a 200, e o *Attacking Manual*, coletado a 200, dava zero
a 300. Por isso a fração é a **máxima** entre 150, 200 e 300 dpi (e a da própria imagem, na rotulada) e
entre a caixa e ela deslocada de ±1 pixel; o recorte liso, sem tinta, não conta. Zero nesses três não
prova que a página nunca foi vista noutra resolução; o que se sabe da coleta (o nome do recorte, os
`.box` do usuário) se relata ao lado.

As impressões saem dos PNG do disco, e não do cache do k-NN, que pode não ter todos eles; ficam em
`pasta_do_real_ampliado()/impressoes.npz`, com a contagem de cada pasta, e se refazem quando ela muda.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence

import numpy as np
from PIL import Image

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from config.paths import pasta_de_treino, pasta_do_real_ampliado, pasta_dos_livros  # noqa: E402

DPIS = (150, 200, 300)
#: Acima disto a página é vista, e o livro que tem uma é parcialmente visto (L-23 (a)).
MAXIMO_VISTO = 0.01
#: Os controles: a mediana das rotuladas promovidas acima disto, e todas as do Dvoretsky abaixo de `MAXIMO_VISTO`.
MINIMO_DAS_VISTAS = 0.20
CONTROLES_POR_LADO = 6
SEMENTE = 24
#: Digitalizada e rotulada, e nunca promovida: relatada ao lado dos controles.
NAO_PROMOVIDA = "rotulada:ilovepdf_pages-to-jpg/Kasparov - The Dynamic Benko Gambit (2012)_page-0020.box:0"
QUARENTENAS = ("revisao_letras", "revisao_ocr")


# ----------------------------------------------------------------------
# As impressões da base
# ----------------------------------------------------------------------

def pastas_da_base() -> List[Path]:
    """As pastas de classe da base e das quarentenas (`revisao_*`)."""
    raizes = [pasta_de_treino()] + [RAIZ / q for q in QUARENTENAS]
    return [Path(r) for raiz in raizes if raiz.is_dir() for r, _d, _f in os.walk(raiz)]


def _impressoes_da_pasta(pasta: Path) -> set:
    import cv2

    from core.coleta import _impressao

    cv2.setNumThreads(1)
    saida = set()
    for f in os.scandir(pasta):
        if f.name.lower().endswith(".png"):
            # `imdecode`, e não `imread`, que no Windows não abre caminho com acento.
            imagem = cv2.imdecode(np.fromfile(f.path, np.uint8), cv2.IMREAD_GRAYSCALE)
            if imagem is not None:
                saida.add(_impressao(imagem))
    return saida


def impressoes_da_base(processos: int = 8) -> set:
    """As impressões distintas da base e das quarentenas, do depósito quando ele está em dia."""
    pastas = pastas_da_base()
    digital = np.array([f"{p}={sum(f.name.lower().endswith('.png') for f in os.scandir(p))}" for p in pastas])
    arquivo = pasta_do_real_ampliado() / "impressoes.npz"
    if arquivo.is_file():
        z = np.load(arquivo, allow_pickle=False)
        if np.array_equal(z["digital"], digital):
            return set(z["impressoes"].tolist())
    todas: set = set()
    if processos > 1:
        with ProcessPoolExecutor(processos) as ex:
            for s in ex.map(_impressoes_da_pasta, pastas):
                todas |= s
    else:
        for p in pastas:
            todas |= _impressoes_da_pasta(p)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    np.savez(arquivo, digital=digital, impressoes=np.array(sorted(todas)))
    return todas


# ----------------------------------------------------------------------
# A fração vista de uma página
# ----------------------------------------------------------------------

def fracao_vista(imagens: Dict[int, np.ndarray], vistas: set) -> dict:
    """A maior fração de recortes com a impressão na base, entre os dpi e os nove deslocamentos."""
    from core.coleta import _impressao
    from core.services.box_service import BoxService

    melhor = {"fracao": 0.0, "vistos": 0, "caixas": 0, "dpi": None}
    for dpi, img in sorted(imagens.items()):
        altura, largura = img.shape
        caixas = [b for b in BoxService.generate_boxes_opencv(Image.fromarray(img)) if b.x2 > b.x1 and b.y2 > b.y1]
        melhor["caixas"] = max(melhor["caixas"], len(caixas)) if melhor["dpi"] is None else melhor["caixas"]
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                n = 0
                for b in caixas:
                    r = img[max(0, b.y1 + dy):min(altura, b.y2 + dy), max(0, b.x1 + dx):min(largura, b.x2 + dx)]
                    # O recorte liso não conta: a caixa de um ponto de 2×2, deslocada, só pega papel, e a
                    # base tem um recorte todo branco.
                    n += bool(r.size) and r.min() != r.max() and _impressao(np.ascontiguousarray(r)) in vistas
                if caixas and n / len(caixas) > melhor["fracao"]:
                    melhor = {"fracao": n / len(caixas), "vistos": n, "caixas": len(caixas), "dpi": dpi}
    return melhor


def imagens_do_pdf(doc, pagina: int) -> Dict[int, np.ndarray]:
    import fitz

    saida = {}
    for dpi in DPIS:
        x = doc[pagina - 1].get_pixmap(dpi=dpi, colorspace=fitz.csGRAY, alpha=False)
        saida[dpi] = np.frombuffer(x.samples, np.uint8).reshape(x.height, x.stride)[:, :x.width].copy()
    return saida


def imagens_da_conhecida(spec: str) -> Dict[int, np.ndarray]:
    """A página de controle no dpi dela e reamostrada aos três da régua."""
    from scripts.medidas import real_ampliado as ra

    cinza, dpi, _original = ra.imagem_da_pagina(ra.Pagina.de(spec))
    saida = {dpi: cinza}
    for d in DPIS:
        if d != dpi:
            filtro = Image.Resampling.BOX if d < dpi else Image.Resampling.BICUBIC
            alvo = (round(cinza.shape[1] * d / dpi), round(cinza.shape[0] * d / dpi))
            saida[d] = np.asarray(Image.fromarray(cinza).resize(alvo, filtro))
    return saida


def paginas_de_controle(semente: int = SEMENTE) -> Dict[str, List[str]]:
    from scripts.medidas import real_ampliado as ra

    rng = random.Random(semente)
    conjunto = json.loads((RAIZ / "benchmarks" / "por_construcao" / "conjunto.json").read_text(encoding="utf-8"))
    vistas = rng.sample(list(ra.ROTULADAS_PROMOVIDAS), CONTROLES_POR_LADO)
    return {"vistas": [f"rotulada:{p}:0" for p in vistas],
            "nao_vistas": [f"dvoretsky:{p}:N4_150" for p in rng.sample(conjunto["dev"], CONTROLES_POR_LADO)]}


def controles_separam(vistas: Sequence[float], nao_vistas: Sequence[float]) -> bool:
    """A régua só vale se as promovidas dão mediana acima de 20% e nenhuma do Dvoretsky passa de 1%."""
    return bool(vistas) and bool(nao_vistas) and statistics.median(vistas) > MINIMO_DAS_VISTAS \
        and max(nao_vistas) < MAXIMO_VISTO


def resumir(linhas: Sequence[dict]) -> dict:
    """O livro pelas páginas medidas: quantas vistas, quais, e a maior fração."""
    acima = [r["pagina"] for r in linhas if r["fracao"] > MAXIMO_VISTO]
    return {"paginas": len(linhas), "vistas": len(acima), "quais": acima,
            "maior": round(max((r["fracao"] for r in linhas), default=0.0), 4),
            "parcialmente_visto": bool(acima)}


# ----------------------------------------------------------------------
# Os processos
# ----------------------------------------------------------------------

_VISTAS: set = set()
_DOC = None


def _iniciar(pdf: Optional[str]) -> None:
    global _VISTAS, _DOC
    import cv2

    cv2.setNumThreads(1)
    _VISTAS = set(np.load(pasta_do_real_ampliado() / "impressoes.npz")["impressoes"].tolist())
    if pdf:
        import fitz

        _DOC = fitz.open(pdf)


def _medir_pagina(pagina: int) -> dict:
    return {"pagina": pagina, **fracao_vista(imagens_do_pdf(_DOC, pagina), _VISTAS)}


def _medir_conhecida(spec: str) -> dict:
    return {"pagina": spec, **fracao_vista(imagens_da_conhecida(spec), _VISTAS)}


def construir_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--controles", action="store_true", help="as seis rotuladas promovidas e as seis do Dvoretsky")
    p.add_argument("--livro", metavar="PADRAO", help="o PDF, por padrão a partir de pasta_dos_livros()")
    p.add_argument("--de", type=int, default=1)
    p.add_argument("--ate", type=int, default=0, help="a última página (padrão: a do livro)")
    p.add_argument("--passo", type=int, default=1)
    p.add_argument("--gravar", metavar="JSONL", help="em pasta_do_real_ampliado()/elegibilidade/")
    p.add_argument("--resumir", metavar="JSONL")
    p.add_argument("--processos", type=int, default=6)
    return p


def main(argv: Optional[Iterable[str]] = None) -> int:
    args = construir_parser().parse_args(list(argv) if argv is not None else None)
    pasta = pasta_do_real_ampliado() / "elegibilidade"
    if args.resumir:
        linhas = [json.loads(s) for s in (pasta / args.resumir).read_text(encoding="utf-8").splitlines() if s.strip()]
        print(json.dumps(resumir(linhas)))
        return 0
    impressoes_da_base(args.processos)
    if args.controles:
        lados = paginas_de_controle()
        todas = lados["vistas"] + lados["nao_vistas"] + [NAO_PROMOVIDA]
        with ProcessPoolExecutor(args.processos, initializer=_iniciar, initargs=(None,)) as ex:
            medidas = {r["pagina"]: r for r in ex.map(_medir_conhecida, todas)}
        for r in medidas.values():
            print(json.dumps(r, ensure_ascii=False))
        separam = controles_separam([medidas[s]["fracao"] for s in lados["vistas"]],
                                    [medidas[s]["fracao"] for s in lados["nao_vistas"]])
        print(json.dumps({"separam": separam}))
        return 0 if separam else 1
    if args.livro:
        import fitz

        achados = sorted(pasta_dos_livros().glob(args.livro))
        if len(achados) != 1:
            raise SystemExit(f"{args.livro!r}: {len(achados)} arquivos em {pasta_dos_livros()}")
        paginas = range(args.de, (args.ate or fitz.open(str(achados[0])).page_count) + 1, args.passo)
        linhas = []
        with ProcessPoolExecutor(args.processos, initializer=_iniciar, initargs=(str(achados[0]),)) as ex:
            for r in ex.map(_medir_pagina, paginas):
                linhas.append(r)
        if args.gravar:
            pasta.mkdir(parents=True, exist_ok=True)
            (pasta / args.gravar).write_text("".join(json.dumps(r) + "\n" for r in linhas), encoding="utf-8",
                                             newline="\n")
        print(json.dumps(resumir(linhas)))
        return 0
    construir_parser().print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
