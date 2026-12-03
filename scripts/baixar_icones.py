"""
Baixa os SVG dos ícones das barras do editor (ED-23) do Lucide, na versão fixada em
`ui/editor/icones.py` (`VERSAO_LUCIDE`), para `ui/editor/icones/`, com a licença ao lado.

    python scripts/baixar_icones.py            # baixa só os que faltam e redesenha os PNG
    python scripts/baixar_icones.py --todos    # baixa de novo todos

Roda uma vez, por quem mantém o projeto (os SVG ficam no git); o programa não baixa nada. A
fonte é o pacote `lucide-static` pelo CDN do jsDelivr — só os arquivos da lista, não o
pacote de 60 MB. Cada arquivo é conferido antes de gravar: tem de ser um `<svg>` pequeno, sem
`<script>`, e é gravado em UTF-8 com LF. Depois, cada SVG vira um PNG por tema da janela
(`ui/tema.py`, na cor `texto` do tema) e por tamanho (`icones.TAMANHOS`), que é o que o editor
lê — ele não importa o PyMuPDF.
"""

from __future__ import annotations

import argparse
import os
import sys
import urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from ui import tema  # noqa: E402
from ui.editor.icones import ICONES, PASTA, TAMANHOS, VERSAO_LUCIDE, desenhar  # noqa: E402

BASE = f"https://cdn.jsdelivr.net/npm/lucide-static@{VERSAO_LUCIDE}"
#: O tamanho máximo aceito de um SVG (os do Lucide têm < 1 KB).
TETO = 16 * 1024


def baixar(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=30) as resposta:
        dados = resposta.read(TETO + 1)
    if len(dados) > TETO:
        raise ValueError(f"{url}: maior que {TETO} bytes")
    return dados


def conferir_svg(nome: str, dados: bytes) -> str:
    texto = dados.decode("utf-8")
    if "<svg" not in texto or "<script" in texto.lower():
        raise ValueError(f"{nome}: não é um SVG simples")
    return texto.replace("\r\n", "\n")


def principal(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--todos", action="store_true", help="baixa de novo os que já existem")
    args = parser.parse_args(argv)
    pasta = os.path.join(RAIZ, *PASTA.split("/"))
    os.makedirs(pasta, exist_ok=True)
    licenca = os.path.join(pasta, "LICENCA-lucide.txt")
    if args.todos or not os.path.exists(licenca):
        texto = baixar(f"{BASE}/LICENSE").decode("utf-8").replace("\r\n", "\n")
        with open(licenca, "w", encoding="utf-8", newline="\n") as f:
            f.write(f"Ícones do Lucide {VERSAO_LUCIDE} (https://lucide.dev), pacote lucide-static.\n\n{texto}")
        print("licença", licenca)
    for nome in sorted(set(ICONES.values())):
        destino = os.path.join(pasta, f"{nome}.svg")
        if os.path.exists(destino) and not args.todos:
            continue
        texto = conferir_svg(nome, baixar(f"{BASE}/icons/{nome}.svg"))
        with open(destino, "w", encoding="utf-8", newline="\n") as f:
            f.write(texto)
        print("ok", nome, len(texto))
    n = 0
    for nome in sorted(set(ICONES.values())):
        with open(os.path.join(pasta, f"{nome}.svg"), encoding="utf-8") as f:
            svg = f.read()
        for nome_do_tema, tokens in tema.TEMAS_DA_JANELA.items():
            for tamanho in TAMANHOS:
                destino = os.path.join(pasta, "png", nome_do_tema, str(tamanho), f"{nome}.png")
                os.makedirs(os.path.dirname(destino), exist_ok=True)
                with open(destino, "wb") as f:
                    f.write(desenhar(svg, tamanho, tokens["texto"]))
                n += 1
    print(n, "PNG desenhados")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
