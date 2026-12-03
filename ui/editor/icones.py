"""
Os ícones das barras do editor de livros (ED-23, `docs/SPEC_EDITOR_SIGIL.md` S-10; decisão
D-1 do usuário: o conjunto livre Lucide, licença ISC).

Os SVG ficam em `ui/editor/icones/` (baixados uma vez por `scripts/baixar_icones.py`, com a
versão fixada e a licença ao lado), e o mesmo script os desenha em PNG
(`icones/png/<tema>/<tamanho>/<nome>.png`), um por tema da janela (na cor `texto` dele) e por
tamanho. O editor só lê os PNG: **não importa o PyMuPDF para abrir** (DEC-07; a primeira
tentativa desenhava na hora e os testes de módulos pesados a recusaram). O tamanho segue a
escala da tela (16 px a 100%, 20 a 125%), como o `sizeMenuIcons` do Sigil. Sem o PNG, o botão
fica com o texto de sempre: nada quebra por faltar um ícone.
"""

from __future__ import annotations

import tkinter as tk

from config.paths import recurso
from core.log import logger

log = logger(__name__)

#: A versão do Lucide de onde os SVG vieram (`scripts/baixar_icones.py`).
VERSAO_LUCIDE = "1.87.0"
#: A pasta dos SVG, relativa ao projeto (`config.paths.recurso`).
PASTA = "ui/editor/icones"
#: comando da barra → nome do ícone no Lucide. Os N/I/S/T e as vistas Texto/Código/Dividido
#: continuam em texto: a letra já é o ícone, e a vista diz melhor por extenso.
ICONES = {
    "novo": "file-plus", "abrir": "folder-open", "salvar": "save",
    "desfazer": "undo-2", "refazer": "redo-2",
    "alinhar_esquerda": "align-left", "alinhar_centro": "align-center", "alinhar_direita": "align-right",
    "justificar": "align-justify", "marcadores": "list", "numeracao": "list-ordered",
    "fonte": "type", "limpar_caractere": "remove-formatting",
    "bem_formado": "circle-check", "consertar": "wrench", "reformatar": "wand-sparkles",
    "comentar": "message-square-code", "autocompletar": "text-cursor-input", "inserir_link": "link",
    "dividir_capitulo": "scissors", "clipes": "clipboard-list",
}
#: O tamanho do ícone a 100% (96 dpi); os outros saem da escala.
TAMANHO_BASE = 16
#: Os tamanhos desenhados em PNG (100%, 125%, 150% e 200% da escala).
TAMANHOS = (16, 20, 24, 32)


def tamanho_para(escala: float) -> int:
    """O tamanho do ícone para a escala da tela (1,0 = 96 dpi): o da lista mais perto de 16 × escala."""
    alvo = TAMANHO_BASE * max(0.5, float(escala))
    return min(TAMANHOS, key=lambda t: (abs(t - alvo), t))


def escala_de(widget: tk.Misc) -> float:
    try:
        return float(widget.winfo_fpixels("1i")) / 96.0
    except tk.TclError:
        return 1.0


def caminho_do_svg(nome: str):
    return recurso(f"{PASTA}/{nome}.svg")


def caminho_do_png(nome: str, tema: str, tamanho: int):
    return recurso(f"{PASTA}/png/{tema}/{tamanho}/{nome}.png")


class Icones:
    """As imagens dos ícones, em cache por (nome, tema, tamanho): um `PhotoImage` por combinação."""

    def __init__(self) -> None:
        self._cache: dict[tuple[str, str, int], tk.PhotoImage] = {}

    def imagem(self, widget: tk.Misc, comando: str, tema: str, tamanho: int | None = None) -> tk.PhotoImage | None:
        nome = ICONES.get(comando)
        if nome is None:
            return None
        tamanho = tamanho or tamanho_para(escala_de(widget))
        chave = (nome, tema, tamanho)
        if chave in self._cache:
            return self._cache[chave]
        caminho = caminho_do_png(nome, tema, tamanho)
        try:
            imagem = tk.PhotoImage(master=widget, file=str(caminho))
        except tk.TclError as erro:
            log.info("ícone %s sem o PNG (%s): o botão fica com o texto", nome, erro)
            return None
        self._cache[chave] = imagem
        return imagem


def desenhar(svg: str, tamanho: int, cor: str) -> bytes:
    """
    O SVG do Lucide (traço em `currentColor`, grade de 24) num PNG `tamanho`×`tamanho` com fundo
    transparente. Só o `scripts/baixar_icones.py` chama (o PyMuPDF não entra no editor).
    """
    import fitz

    dados = svg.replace("currentColor", cor).encode("utf-8")
    with fitz.open(stream=dados, filetype="svg") as doc:
        pagina = doc[0]
        escala = tamanho / max(pagina.rect.width, 1.0)
        pix = pagina.get_pixmap(matrix=fitz.Matrix(escala, escala), alpha=True)
        return pix.tobytes("png")


ICONES_DA_JANELA = Icones()

__all__ = ["ICONES", "VERSAO_LUCIDE", "PASTA", "TAMANHOS", "Icones", "ICONES_DA_JANELA", "tamanho_para",
           "desenhar", "escala_de", "caminho_do_svg", "caminho_do_png"]
