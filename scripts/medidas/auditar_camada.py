"""A auditoria da verdade da camada (ME-02a do motor de estrutura: L-11, pelo protocolo da M-75).

    python scripts/medidas/auditar_camada.py folhas --saida <pasta fora do repositório>
    python scripts/medidas/auditar_camada.py medir <pasta> anotacao_a.json anotacao_b.json

**Por que existe.** O corpus por construção mede a leitura contra a camada do PDF; se a camada errar,
a régua mede o erro dela. A L-11 confere: nas 20 páginas da auditoria (`conjunto.json`, semente 11),
**≤ 1 discrepância a cada 1.000 caracteres** da verdade, e os 20 FEN à vista.

**O que o agente julga** (M-75): não 30 mil caracteres a olho, só as **discordâncias** entre a camada
e uma leitura independente dela — o Tesseract, linha a linha, na página limpa a 300 dpi (`--psm 7`). A
linha em que os dois concordam (depois da tipografia normalizada) se aceita: duas fontes independentes
dizem o mesmo. A linha em que discordam vai a uma **folha**: o recorte impresso da linha, e embaixo o
texto da verdade desenhado numa fonte comum, com o número da linha; o texto da verdade vai também ao
índice. O agente diz, por linha, quantos caracteres da verdade diferem do impresso. Os FEN vão a folhas
à parte: o diagrama impresso ao lado do desenho do FEN da verdade.

Duas anotações independentes (`medir`): o κ de Cohen da decisão "a linha tem discrepância" e da "o FEN
é igual" (≥ 0,8, M-75), as divergências listadas para o usuário, e a taxa por 1.000 caracteres (a
média das duas anotações, sobre todos os caracteres das 20 páginas). As folhas são texto de livro:
moram fora do repositório; o git leva só os números.
"""

from __future__ import annotations

import argparse
import io
import json
import random
import sys
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from core import por_construcao as pc  # noqa: E402
from core.log import logger  # noqa: E402

log = logger(__name__)

SEMENTE_DOS_FEN, N_FEN = 11, 20
LINHAS_POR_FOLHA = 10
LARGURA_DA_FOLHA = 1600
MARGEM = 8

_FONTES = (r"C:\Windows\Fonts\seguisym.ttf", r"C:\Windows\Fonts\segoeui.ttf",
           str(RAIZ / "assets" / "fonts" / "NotoSansSymbols2-Regular.ttf"), r"C:\Windows\Fonts\arial.ttf")


class Desenhista:
    """Desenha um texto com a primeira fonte que tem cada caractere (o PIL não faz o fallback)."""

    def __init__(self, tamanho: int = 30):
        from fontTools.ttLib import TTFont
        from PIL import ImageFont

        self.fontes = []
        for caminho in _FONTES:
            if Path(caminho).is_file():
                cmap = TTFont(caminho, fontNumber=0).getBestCmap() or {}
                self.fontes.append((ImageFont.truetype(caminho, tamanho), set(cmap)))
        if not self.fontes:
            raise SystemExit("nenhuma fonte para desenhar a verdade")

    def fonte_de(self, c: str):
        return next((f for f, cmap in self.fontes if ord(c) in cmap), self.fontes[0][0])

    def desenhar(self, draw, xy: Tuple[int, int], texto: str, cor=(0, 0, 160)) -> None:
        x, y = xy
        for c in texto:
            fonte = self.fonte_de(c)
            draw.text((x, y), c, font=fonte, fill=cor)
            x += int(round(fonte.getlength(c)))


def ler_linha(img: np.ndarray, caixa) -> str:
    import pytesseract
    from PIL import Image

    from core.services.ocr_service import OCRService

    OCRService._configurar_tesseract(pytesseract)
    x0, y0, x1, y1 = (int(round(v)) for v in caixa)
    recorte = img[max(0, y0 - MARGEM):y1 + MARGEM, max(0, x0 - MARGEM):x1 + MARGEM]
    return pytesseract.image_to_string(Image.fromarray(recorte), lang="eng", config="--psm 7").strip()


def _igual(a: str, b: str) -> bool:
    from core.ocr_ab import normalizar_tipografia

    return " ".join(normalizar_tipografia(a).split()) == " ".join(normalizar_tipografia(b).split())


def folhas(saida: Path, pdf: Path, paginas: List[int]) -> dict:
    import fitz
    from PIL import Image, ImageDraw

    from core import render_diagrama

    saida.mkdir(parents=True, exist_ok=True)
    desenhista = Desenhista()
    doc = fitz.open(pdf)
    indice = {"paginas": paginas, "linhas": {}, "fens": {}, "folhas": [], "caracteres": 0,
              "caracteres_em_acordo": 0, "linhas_em_acordo": 0}
    pendentes: List[Tuple[str, Image.Image]] = []
    diagramas = []
    for pagina in paginas:
        page = doc[pagina - 1]
        verdade = pc.verdade_da_pagina(page)
        limpa = pc.pagina_limpa(page)
        for k, ln in enumerate(verdade.linhas):
            indice["caracteres"] += len(ln.texto)
            tesseract = ler_linha(limpa, ln.caixa)
            if _igual(ln.texto, tesseract):
                indice["caracteres_em_acordo"] += len(ln.texto)
                indice["linhas_em_acordo"] += 1
                continue
            ident = f"p{pagina}-L{k:02d}"
            indice["linhas"][ident] = {"texto": ln.texto, "caracteres": len(ln.texto)}
            x0, y0, x1, y1 = (int(round(v)) for v in ln.caixa)
            recorte = Image.fromarray(limpa[max(0, y0 - MARGEM):y1 + MARGEM, max(0, x0 - MARGEM):x1 + MARGEM])
            pendentes.append((ident, recorte))
        for j, (fen, caixa) in enumerate(verdade.fens):
            diagramas.append((f"p{pagina}-D{j}", fen, caixa, limpa))
    # As folhas das linhas: o recorte e, embaixo, a verdade desenhada.
    for n in range(0, len(pendentes), LINHAS_POR_FOLHA):
        lote = pendentes[n:n + LINHAS_POR_FOLHA]
        alturas = [min(recorte.height, 160) + 60 for _ident, recorte in lote]
        folha = Image.new("RGB", (LARGURA_DA_FOLHA, sum(alturas) + 20), "white")
        draw = ImageDraw.Draw(folha)
        y = 10
        for (ident, recorte), altura in zip(lote, alturas):
            escala = min(1.0, (LARGURA_DA_FOLHA - 200) / recorte.width, 160 / recorte.height)
            r = recorte.resize((max(1, int(recorte.width * escala)), max(1, int(recorte.height * escala))))
            draw.text((10, y + 4), ident, fill=(160, 0, 0), font=desenhista.fontes[0][0].font_variant(size=20))
            folha.paste(r.convert("RGB"), (190, y))
            desenhista.desenhar(draw, (190, y + r.height + 8), indice["linhas"][ident]["texto"])
            draw.line([(0, y + altura - 4), (LARGURA_DA_FOLHA, y + altura - 4)], fill=(200, 200, 200))
            y += altura
        nome = f"linhas_{n // LINHAS_POR_FOLHA + 1:02d}.png"
        folha.save(saida / nome)
        indice["folhas"].append({"arquivo": nome, "linhas": [ident for ident, _r in lote]})
    # Os FEN: 20 sorteados entre os diagramas das páginas, o impresso ao lado do desenho da verdade.
    escolhidos = sorted(random.Random(SEMENTE_DOS_FEN).sample(range(len(diagramas)), min(N_FEN, len(diagramas))))
    for k in escolhidos:
        ident, fen, caixa, limpa = diagramas[k]
        x0, y0, x1, y1 = (int(round(v)) for v in caixa)
        impresso = Image.fromarray(limpa[max(0, y0 - 30):y1 + 30, max(0, x0 - 30):x1 + 30]).convert("RGB")
        png, _l, _a = render_diagrama.desenhar(fen, lado_px=impresso.height, coordenadas=True)


        desenho = Image.open(io.BytesIO(png)).convert("RGB")
        folha = Image.new("RGB", (impresso.width + desenho.width + 60, max(impresso.height, desenho.height) + 50),
                          "white")
        folha.paste(impresso, (10, 40))
        folha.paste(desenho, (impresso.width + 50, 40))
        ImageDraw.Draw(folha).text((10, 8), f"{ident}  (à esquerda o impresso; à direita o FEN da verdade, "
                                            f"brancas embaixo)", fill=(160, 0, 0),
                                   font=desenhista.fontes[0][0].font_variant(size=22))
        nome = f"fen_{ident}.png"
        folha.save(saida / nome)
        indice["fens"][ident] = {"fen": fen, "arquivo": nome}
    with open(saida / "indice.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(indice, f, ensure_ascii=False, indent=1)
    return {"linhas_julgadas": len(indice["linhas"]), "linhas_em_acordo": indice["linhas_em_acordo"],
            "caracteres": indice["caracteres"], "caracteres_em_acordo": indice["caracteres_em_acordo"],
            "folhas": len(indice["folhas"]), "fens": len(indice["fens"]), "diagramas": len(diagramas)}


def kappa(a: List[bool], b: List[bool]) -> Optional[float]:
    """O κ de Cohen de duas decisões binárias; `None` sem variação nenhuma (os dois sempre iguais)."""
    n = len(a)
    if not n:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return None if pe == 1 else round((po - pe) / (1 - pe), 4)


def medir(pasta: Path, anotacoes: List[Path]) -> dict:
    with open(pasta / "indice.json", encoding="utf-8") as f:
        indice = json.load(f)
    a, b = ([json.loads(p.read_text(encoding="utf-8")) for p in anotacoes] + [None])[:2]
    linhas = sorted(indice["linhas"])
    fens = sorted(indice["fens"])

    def disc(anot, ident) -> int:
        return int(anot["linhas"].get(ident, {}).get("discrepancias", 0))

    def fen_igual(anot, ident) -> bool:
        return bool(anot["fens"].get(ident, {}).get("igual", True))

    resultado = {"caracteres": indice["caracteres"], "linhas_julgadas": len(linhas), "fens": len(fens)}
    por_anotacao = []
    for anot in (a, b):
        if anot is None:
            continue
        d = sum(disc(anot, i) for i in linhas)
        por_anotacao.append({"discrepancias": d, "por_mil": round(1000 * d / indice["caracteres"], 4),
                             "fens_diferentes": sum(not fen_igual(anot, i) for i in fens)})
    resultado["anotacoes"] = por_anotacao
    resultado["por_mil"] = round(sum(x["por_mil"] for x in por_anotacao) / len(por_anotacao), 4)
    if b is not None:
        resultado["kappa_linhas"] = kappa([disc(a, i) > 0 for i in linhas], [disc(b, i) > 0 for i in linhas])
        resultado["kappa_fens"] = kappa([fen_igual(a, i) for i in fens], [fen_igual(b, i) for i in fens])
        resultado["acordo_linhas"] = round(sum((disc(a, i) > 0) == (disc(b, i) > 0) for i in linhas)
                                           / max(1, len(linhas)), 4)
        resultado["divergencias"] = ([i for i in linhas if (disc(a, i) > 0) != (disc(b, i) > 0)]
                                     + [i for i in fens if fen_igual(a, i) != fen_igual(b, i)])
    resultado["passa"] = resultado["por_mil"] <= 1.0
    return resultado


def main(argv: Optional[List[str]] = None) -> int:
    from scripts.medidas import medir_por_construcao as mpc

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="comando", required=True)
    p = sub.add_parser("folhas")
    p.add_argument("--saida", type=Path, required=True)
    p.add_argument("--pdf")
    p = sub.add_parser("medir")
    p.add_argument("pasta", type=Path)
    p.add_argument("anotacoes", type=Path, nargs="+")
    args = ap.parse_args(argv)
    if args.comando == "folhas":
        if RAIZ in args.saida.resolve().parents:
            raise SystemExit("as folhas são texto de livro: grave fora do repositório")
        conjunto = mpc.carregar_conjunto()
        resumo = folhas(args.saida, mpc.pdf_do_dvoretsky(args.pdf), conjunto["auditoria"])
    else:
        resumo = medir(args.pasta, args.anotacoes)
    print(json.dumps(resumo, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
