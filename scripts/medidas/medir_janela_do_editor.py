"""
A régua da janela do editor de livros (ED-19; `docs/SPEC_EDITOR_SIGIL.md` §6): quanto
espaço cada região ganha em cada vista.

    python scripts/medidas/medir_janela_do_editor.py livro.epub [capitulo.xhtml]
           [--geometria 1280x648] [--capturas pasta]

Abre o editor como o `appy.py --editor` abre — processo DPI-aware no Windows, `tk
scaling` do monitor (sem isso a janela sai 25% maior e as medidas não valem) —, com um
`settings.json` temporário (o layout de quem abre pela primeira vez), na geometria que o
`appy` escolhe para a tela ou na dada. Passa pelas vistas Texto, Texto com a prévia
(`F10`, ED-21), Código, Dividido e Dividido com `Ctrl+F` e imprime, em JSON, a largura e
a altura do navegador, da coluna da direita, do editor ativo, da prévia e dos dois campos
da busca (`null` quando a região não está na tela). Com `--capturas`, grava um PNG por
vista (só no Windows, pelo `ImageGrab`).

Existe para que toda fase da série ED-19…ED-26 registre o antes e o depois com o mesmo
instrumento; a linha de base de 2026-12-03 está na spec, §2.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import tkinter as tk

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

#: `(nome, comando da vista, abre a busca, abre a prévia)`; `texto_previa` desde a ED-21.
VISTAS = (("texto", "modo_texto", False, False), ("texto_previa", "modo_texto", False, True),
          ("codigo", "modo_codigo", False, False), ("dividido", "modo_dividido", False, False),
          ("dividido_busca", "modo_dividido", True, False))


def _medida(widget) -> list[int] | None:
    if widget is None:
        return None
    try:
        if not widget.winfo_ismapped():
            return None
        return [widget.winfo_width(), widget.winfo_height()]
    except tk.TclError:
        return None


def _coluna(janela, coluna) -> list[int] | None:
    """
    A largura de uma coluna lateral pelas divisórias da janela (a largura na tela). O
    `winfo_width` do widget pode ficar com o tamanho de antes de a divisória mudar — medido:
    361 px com a divisória em 285 —, e a captura mostra a da divisória.
    """
    panes = list(janela.paned.panes())
    if str(coluna) not in panes or len(panes) < 2:
        return None
    altura = janela.paned.winfo_height()
    if panes.index(str(coluna)) == 0:
        return [int(janela.paned.sashpos(0)), altura]
    return [int(janela.paned.winfo_width() - janela.paned.sashpos(len(panes) - 2)), altura]


def _procurar(raiz, classe: str):
    """O primeiro widget mapeado da classe Python `classe` debaixo de `raiz`."""
    pilha = [raiz]
    while pilha:
        w = pilha.pop(0)
        if type(w).__name__ == classe and w.winfo_ismapped():
            return w
        pilha.extend(w.winfo_children())
    return None


def medir(janela) -> dict:
    """As medidas da vista que está na tela agora (depois de o Tk assentar as divisórias)."""
    for _ in range(3):
        janela.update()
        janela.after(100)
    janela.update_idletasks()
    editor = janela.editor_ativo()
    return {
        "janela": _medida(janela),
        "navegador": _coluna(janela, janela.esquerda),
        "coluna_direita": _coluna(janela, janela.direita),
        "editor": _medida(getattr(editor, "texto", None)),
        "previa": _medida(_procurar(janela, "Previa")),
        "campo_localizar": _medida(janela.busca.campo_texto),
        "campo_substituir": _medida(janela.busca.campo_substituto),
        "divisorias": [int(janela.paned.sashpos(k)) for k in range(len(janela.paned.panes()) - 1)],
    }


def _declarar_dpi() -> None:
    if sys.platform != "win32":
        return
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        ctypes.windll.user32.SetProcessDPIAware()


def _capturar(janela, pasta: str, nome: str) -> None:
    if sys.platform != "win32":
        return
    from PIL import ImageGrab

    # A captura é da tela, não da janela: o editor vai por cima de tudo antes, senão o PNG
    # pega a janela que o usuário estiver usando na frente dele.
    janela.attributes("-topmost", True)
    janela.lift()
    janela.update()
    janela.after(150)
    janela.update()
    x, y = janela.winfo_rootx(), janela.winfo_rooty()
    largura, altura = janela.winfo_width(), janela.winfo_height()
    ImageGrab.grab(bbox=(x, y, x + largura, y + altura), all_screens=True).save(os.path.join(pasta, nome + ".png"))


def principal(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("livro")
    parser.add_argument("capitulo", nargs="?", default=None)
    parser.add_argument("--geometria", default=None, help="LxA (padrão: a que o appy escolhe para a tela)")
    parser.add_argument("--capturas", default=None, help="pasta para um PNG por vista (Windows)")
    args = parser.parse_args(argv)

    _declarar_dpi()
    import appy
    from config.settings import Settings
    from ui.editor.janela import JanelaDoEditor

    pasta_tmp = tempfile.mkdtemp(prefix="medir_janela_")
    caminho_settings = os.path.join(pasta_tmp, "settings.json")
    with open(caminho_settings, "w", encoding="utf-8", newline="\n") as f:
        f.write("{}")

    root = tk.Tk()
    root.tk.call("tk", "scaling", root.winfo_fpixels("1i") / 72.0)
    root.withdraw()
    janela = JanelaDoEditor(root, ao_fechar=root.destroy, settings=Settings(caminho_settings))
    geometria = (args.geometria + "+0+0") if args.geometria else appy._geometria_que_cabe(root)
    janela.geometry(geometria)
    janela.executar("abrir", args.livro)
    if args.capitulo:
        janela.abrir_capitulo(args.capitulo, "texto")
    if args.capturas:
        os.makedirs(args.capturas, exist_ok=True)

    resultado: dict = {"geometria": geometria, "livro": os.path.basename(args.livro),
                       "capitulo": args.capitulo, "vistas": {}}
    for nome, comando, busca, previa in VISTAS:
        janela.executar(comando)
        if previa and janela.aba_ativa().dados.get("previa") is None:
            janela.executar("previa")
        if busca:
            janela.executar("localizar")
        janela.update()
        janela.after(400)                      # a prévia redesenha 300 ms depois
        janela.update()
        resultado["vistas"][nome] = medir(janela)
        if args.capturas:
            _capturar(janela, args.capturas, nome)
    janela.caixas.pergunta = lambda *a, **k: False
    janela.fechar()
    try:
        root.destroy()
    except tk.TclError:
        pass
    print(json.dumps(resultado, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(principal())
