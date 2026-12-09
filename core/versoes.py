"""
As versões das bibliotecas do programa contra as do `constraints.txt` (PD-33).

A suíte e a CI rodam com as versões fixadas no `constraints.txt`; o programa, aberto com
outro Python, pode estar com outras. Medido em 2026-12-08 no Python do sistema, com que o
programa é aberto: torch 2.14 contra 2.10, PyMuPDF 1.26.6 contra 1.27.1, numpy 2.2.6 contra
2.4.2, Pillow 12.0 contra 12.1.1, e um `cv2` 4.10 que nenhum dos dois pacotes do OpenCV
registrados lá (4.12 e 4.14) instalou. O PyMuPDF já mudou o que desenha de uma versão para
outra (o `insert_image` do 2.x). A abertura escreve no log o que difere, e o defeito que só
aparece no programa aberto já tem a primeira pista anotada.

A versão vem do módulo (`__version__`) quando ele já foi carregado, porque o registro do pip
erra quando dois pacotes gravam a mesma pasta (é o caso do `cv2`); quando não foi, vem do
registro, para o torch não ser carregado só para isso. Sem o `constraints.txt` (o wheel não
o leva), não há com o que comparar, e nada se diz.
"""

from __future__ import annotations

import sys
from importlib import metadata
from pathlib import Path

from core.log import logger

log = logger(__name__)

#: `(distribuições no constraints.txt, módulo)`: o que o programa carrega para ler e exportar.
#: O OpenCV tem duas distribuições para o mesmo `cv2`; vale a primeira que estiver instalada.
BIBLIOTECAS = (
    (("torch",), "torch"),
    (("PyMuPDF",), "pymupdf"),
    (("numpy",), "numpy"),
    (("Pillow",), "PIL"),
    (("opencv-python-headless", "opencv-python"), "cv2"),
    (("easyocr",), "easyocr"),
    (("pytesseract",), "pytesseract"),
    (("chess",), "chess"),
    (("python-docx",), "docx"),
    (("fonttools",), "fontTools"),
    (("rapidfuzz",), "rapidfuzz"),
    (("wordfreq",), "wordfreq"),
)


def recurso_do_constraints() -> Path:
    """O `constraints.txt` do projeto (`config.paths.recurso`); pode não existir, no wheel."""
    from config.paths import recurso

    return recurso("constraints.txt")


def versoes_fixadas(caminho: Path) -> dict[str, str]:
    """`distribuição (minúsculas) → versão` das linhas `nome==versão` do `constraints.txt`."""
    fixadas = {}
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.split("#", 1)[0].split(";", 1)[0].strip()
        if "==" in linha:
            nome, versao = linha.split("==", 1)
            fixadas[nome.strip().lower()] = versao.strip()
    return fixadas


def _versao_instalada(distribuicoes: tuple[str, ...], modulo: str) -> tuple[str, str] | None:
    """`(distribuição, versão)` do que está instalado, ou `None` se nenhuma está."""
    carregado = sys.modules.get(modulo)
    versao_do_modulo = str(getattr(carregado, "__version__", "") or "") if carregado is not None else ""
    for distribuicao in distribuicoes:
        try:
            registrada = metadata.version(distribuicao)
        except metadata.PackageNotFoundError:
            continue
        return distribuicao, versao_do_modulo or registrada
    return None


def _mesma(instalada: str, fixada: str) -> bool:
    """`2.10.0+cpu` é a `2.10.0`; o `cv2` diz `4.13.0` da `4.13.0.92` fixada."""
    instalada = instalada.split("+", 1)[0]
    return instalada == fixada or fixada.startswith(instalada + ".")


def diferencas(caminho: Path | None = None) -> list[str]:
    """
    As bibliotecas instaladas em versão diferente da do `constraints.txt`, uma frase por
    biblioteca (`"torch 2.14.0+cpu (fixada 2.10.0)"`); vazia quando tudo bate, quando a
    biblioteca não está instalada ou quando não há `constraints.txt`.
    """
    caminho = Path(caminho) if caminho is not None else recurso_do_constraints()
    if not caminho.is_file():
        log.debug("sem %s: as versões não se comparam", caminho)
        return []
    fixadas = versoes_fixadas(caminho)
    saida = []
    for distribuicoes, modulo in BIBLIOTECAS:
        achada = _versao_instalada(distribuicoes, modulo)
        if achada is None:
            continue
        distribuicao, instalada = achada
        fixada = fixadas.get(distribuicao.lower())
        if fixada is not None and not _mesma(instalada, fixada):
            saida.append(f"{modulo if modulo == 'cv2' else distribuicao} {instalada} (fixada {fixada})")
    return saida


def avisar_diferencas(caminho: Path | None = None) -> list[str]:
    """
    Escreve no log, uma vez, o que difere do `constraints.txt` (WARNING: a leitura e a
    exportação podem sair diferentes do que a suíte mede) e devolve a lista. Uma falha
    aqui não impede a abertura: fica no log e a lista sai vazia.
    """
    try:
        lista = diferencas(caminho)
    except (OSError, ValueError) as erro:
        log.info("as versões não se compararam com o constraints.txt: %s", erro)
        return []
    if lista:
        log.warning("o programa roda com versões que a suíte não testa (constraints.txt): %s; "
                    "Python %s em %s", "; ".join(lista), sys.version.split()[0], sys.executable)
    return lista
