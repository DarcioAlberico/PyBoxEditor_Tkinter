"""
O núcleo do motor de estrutura é puro e não arrasta o OCR para o editor (ME-03, M-29).

O editor de livros roda num processo sem OCR (DEC-07 do editor): abre sem `cv2`, `numpy`, `fitz`,
`PIL`, `torch`. O núcleo do motor de estrutura (`core/estrutura/`) é importado pelo editor e pelo
OCR (`core.notacao` reexporta as figurinas dele), e por isso só pode importar a biblioteca padrão,
o `python-chess`, `core.nags` e `core.log` — e o `core.pagina` só no adaptador do leitor
(`da_pagina.py`, a partir da ME-04a). As regras sobre os arquivos inteiros leem o disco pelo AST;
as de processo rodam num subprocesso limpo.
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
NUCLEO = RAIZ / "core" / "estrutura"

#: O que o núcleo pode importar além da biblioteca padrão (spec §4.1).
PERMITIDOS = {"chess", "core.nags", "core.log", "core.estrutura"}
#: O que só o adaptador do leitor pode importar.
SO_NO_ADAPTADOR = {"core.pagina"}

PESADOS = ("numpy", "cv2", "fitz", "PIL", "torch", "core.notacao", "core.box_model")


def _importados(arquivo: Path) -> set[str]:
    nomes = set()
    for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
        if isinstance(no, ast.Import):
            nomes |= {a.name for a in no.names}
        elif isinstance(no, ast.ImportFrom) and no.module and not no.level:
            # `from core import nags` é o `core.nags`, e não o `core` inteiro.
            nomes |= {f"{no.module}.{a.name}" for a in no.names}
    return nomes


def _permitido(nome: str, arquivo: Path) -> bool:
    raiz = nome.split(".")[0]
    if raiz == "typing" or raiz == "__future__":
        return True
    if raiz in sys.stdlib_module_names or raiz == "__future__":
        return True
    if any(nome == p or nome.startswith(p + ".") for p in PERMITIDOS):
        return True
    return arquivo.name == "da_pagina.py" and any(nome == p or nome.startswith(p + ".") for p in SO_NO_ADAPTADOR)


def test_lista_permitida():
    proibidos = [f"{arquivo.name}: {nome}" for arquivo in sorted(NUCLEO.glob("*.py"))
                 for nome in sorted(_importados(arquivo)) if not _permitido(nome, arquivo)]
    assert not proibidos, proibidos


def _carregados(codigo: str) -> list[str]:
    programa = codigo + "\nimport json, sys\nprint(json.dumps(sorted(sys.modules)))"
    saida = subprocess.run([sys.executable, "-c", programa], capture_output=True, text=True,
                           cwd=RAIZ, timeout=120)
    assert saida.returncode == 0, saida.stderr
    return json.loads(saida.stdout.strip().splitlines()[-1])


def test_editor_sem_ocr():
    """O núcleo e o xadrez do editor sobem sem nenhum leitor de imagem."""
    carregados = _carregados("import core.estrutura.tokens, core.estrutura.replay, "
                             "core.estrutura.cabecalho, core.estrutura.itens, core.editor.xadrez, "
                             "core.editor.estrutura_do_livro")
    pesados = [m for m in carregados if m.split(".")[0] in PESADOS or m in PESADOS]
    assert not pesados, pesados


def test_sem_ciclo_novo():
    """`core.notacao` importa o núcleo, e o núcleo nunca o `notacao`: os dois sentidos sobem."""
    _carregados("import core.notacao\nimport core.estrutura.tokens")
    _carregados("import core.estrutura.tokens, core.estrutura.replay\nimport core.notacao")


def test_init_nao_carrega_o_motor():
    """`import core.notacao` traz as primitivas que ele usa (os tokens e o replay, a conta do
    melhor lance legal) e mais nada do núcleo: nem os itens, nem o motor."""
    carregados = _carregados("import core.notacao")
    do_nucleo = sorted(m for m in carregados if m.startswith("core.estrutura."))
    assert do_nucleo == ["core.estrutura.replay", "core.estrutura.tokens"], do_nucleo


def test_sem_chamada_a_sem_glifo():
    """O `core.nags` carrega o `fitz` tarde, em `sem_glifo`: o núcleo nunca a chama."""
    chamadas = [f"{arquivo.name}:{no.lineno}" for arquivo in sorted(NUCLEO.glob("*.py"))
                for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8")))
                if isinstance(no, ast.Attribute) and no.attr == "sem_glifo"
                or isinstance(no, ast.Name) and no.id == "sem_glifo"]
    assert not chamadas, chamadas
