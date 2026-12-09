"""
As constantes e as funções auxiliares da janela do editor que mais de um módulo dela usa
(`ui/editor/janela.py` e os mixins `janela_*.py`).

Saíram do `janela.py` na PD-35, quando a janela, com 3.584 linhas, foi repartida por assunto;
o `janela.py` as reexporta, e quem as importava de lá continua importando.
"""

from __future__ import annotations

import os
import re
import tkinter as tk
from tkinter import ttk

from core.editor import epub, estatisticas
from core.editor.modelo import Capitulo

TITULO = "Editor de livro"
CHAVE_DAS_PREFERENCIAS = "editor"
INTERVALO_DO_RASCUNHO_S = 60.0
#: A versão do layout gravado: abaixo dela, os padrões novos se aplicam uma vez (ED-16: o painel de baixo recolhido).
VERSAO_DO_LAYOUT = 16
#: A ordem lógica de tabulação da §7.1 — fixa, independente do encaixe.
ORDEM_DOS_PAINEIS = ("navegador", "sumario", "estilos", "editor", "propriedades", "xadrez", "busca", "resultados",
                     "mensagens", "validacao")
IDIOMAS = ("pt", "en", "es", "fr", "de", "it", "ru")
_RE_TAG = re.compile(r"<[^>]*>")
_RE_ID = re.compile(r'\bid\s*=\s*"([^"]*)"')


def _por_em(paned: ttk.PanedWindow, posicao: int, widget: tk.Misc) -> None:
    """`insert` numa posição do `PanedWindow` — ou `add`, porque `insert` no fim (ou no vazio) é erro no Tk."""
    if posicao >= len(paned.panes()):
        paned.add(widget, weight=1)
    else:
        paned.insert(posicao, widget, weight=1)


def _mais_novo(livro: str, rascunho: str) -> bool:
    """O `livro` foi gravado depois do `rascunho` (RG-05, R-04); sem data, não se sabe."""
    try:
        return os.path.getmtime(livro) > os.path.getmtime(rascunho)
    except OSError:
        return False


def _copiar_capitulo(de: Capitulo, para: Capitulo) -> None:
    """O que `xhtml.ler` devolveu entra no capítulo do livro (mesmo objeto, mesma posição na espinha)."""
    for campo in ("titulo", "blocos", "notas", "folhas", "idioma", "semantica", "cabeca_extra", "avisos", "namespaces"):
        setattr(para, campo, getattr(de, campo))


def _palavras_do_capitulo(cap: Capitulo) -> int:
    """A mesma contagem de `core/editor/estatisticas.py` (ED-06): notas e legendas entram (AC-ED06-5)."""
    return estatisticas.contar_capitulo(cap).palavras


def _e_texto(tipo_mime: str) -> bool:
    return tipo_mime.startswith("text/") or tipo_mime in (epub.MIME_XHTML, epub.MIME_NCX, "application/xml",
                                                          "image/svg+xml", "application/javascript")


def _nome_seguro(titulo: str) -> str:
    return "".join(c if c.isalnum() or c in " -_" else "_" for c in (titulo or "livro").strip())[:60].strip() or "livro"
