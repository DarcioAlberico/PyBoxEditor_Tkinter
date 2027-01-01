"""As obras e o sorteio das páginas do real ampliado (ME-02c, M-86 e L-23 do motor de estrutura).

    python scripts/medidas/real_ampliado.py --sortear          # o `dev`, por semente pública
    python scripts/medidas/real_ampliado.py --sortear-teste    # o `teste`, pelo sal: por uma sessão anotadora

**Por que existe.** O real ampliado decide se uma melhoria de leitura entra, e só decide se as páginas
saem de uma regra escrita antes delas. As regras moram no manifesto (`benchmarks/real_ampliado/
manifesto.json`): as obras, com o SHA-256 de cada arquivo, o miolo e as páginas de fora. Este módulo as
cumpre e grava o resultado no mesmo arquivo.

**O `dev` é público; o `teste` não aparece.** Do `teste` o manifesto só guarda a contagem e o HMAC da
lista, e o programa só imprime isso: quem implementa a melhoria não pode saber em que páginas ela vai
ser julgada. A lista se refaz do sal, que fica em `gabarito_trancado_dir()`, fora do git.

**As reservas.** Cada grupo sorteia de saída as `RESERVA` páginas de cada lado e usa as `EM_USO`
primeiras; o resto entra em lotes, se a L-23 (b) pedir mais. Sorteadas depois, as do `dev` diriam onde o
`teste` não está.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import random
import secrets
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from config.paths import gabarito_trancado_dir, pasta_dos_livros

RAIZ = Path(__file__).resolve().parents[2]
MANIFESTO = RAIZ / "benchmarks" / "real_ampliado" / "manifesto.json"
ESQUEMA = "pyboxeditor.real-ampliado/v1"
SEMENTE = 24
#: As páginas de cada lado que cada família sorteia, e as que se transcrevem primeiro (M-86: 6 por
#: família, metade em cada lado, até 10).
RESERVA = 5
EM_USO = 3
#: As do livro parcialmente visto, que só descreve: um lote, no `dev`.
DO_PARCIAL = 2
#: A página do `teste` fica a isto, no mínimo, de toda página do `dev` da mesma obra, usada ou reservada.
DISTANCIA = 20
#: A página tem texto corrido se tem isto de linhas com tinta própria. Na amostra de 96 páginas, a quase
#: vazia, em que a sombra da borda conta como linha, e a de exercícios dão até 10; as outras, 12 ou mais.
LINHAS_CHEIAS_MINIMAS = 12
#: A linha cheia: as colunas com tinta somam isto × a altura mediana da linha.
TINTA_DA_LINHA = 5
DPI_DA_CONTAGEM = 200

Pagina = Tuple[str, int]


def carregar(caminho: Path = MANIFESTO) -> dict:
    manifesto = json.loads(caminho.read_text(encoding="utf-8"))
    if manifesto.get("esquema") != ESQUEMA:
        raise ValueError(f"{caminho.name}: esquema {manifesto.get('esquema')!r}, e não {ESQUEMA!r}")
    return manifesto


def gravar(manifesto: dict, caminho: Path = MANIFESTO) -> None:
    caminho.write_text(json.dumps(manifesto, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def pdf_da_obra(obra: dict, pasta: Optional[Path] = None) -> Optional[Path]:
    """O arquivo da obra em `pasta_dos_livros()`, achado pelo SHA-256 do primeiro da lista; `None` sem ele.

    O de outro SHA é outra edição ou outra digitalização: a página de mesmo número não é a mesma.
    """
    from core.coleta import sha256_do_arquivo

    pasta = pasta or pasta_dos_livros()
    for pdf in sorted(pasta.rglob("*.pdf")) if pasta.is_dir() else []:
        if sha256_do_arquivo(str(pdf)) == obra["arquivos"][0]:
            return pdf
    return None


def linhas_cheias(cinza: np.ndarray) -> int:
    """As linhas de texto com tinta própria de ao menos `TINTA_DA_LINHA` alturas: a sombra e o número não contam."""
    from scripts.medidas import real_ampliado as ra

    tinta = ra.tinta_da_pagina(ra.sem_moldura(cinza))
    linhas = [ln for ln in ra.linhas_da_pagina(tinta) if ln.de_texto]
    if not linhas:
        return 0
    altura = float(np.median([ln.y1 - ln.y0 for ln in linhas]))
    return sum(int(tinta[ln.y0:ln.y1, ln.x0:ln.x1].any(axis=0).sum()) >= TINTA_DA_LINHA * altura for ln in linhas)


def tem_texto_corrido(manifesto: dict) -> Callable[[Pagina], bool]:
    """O teste da página, sobre os PDFs das obras; para se falta algum, porque o sorteio sairia outro."""
    import fitz

    documentos = {}
    for obra in manifesto["obras"]:
        pdf = pdf_da_obra(obra)
        if pdf is None:
            raise SystemExit(f"{obra['id']}: o PDF do manifesto não está em {pasta_dos_livros()}")
        documentos[obra["id"]] = fitz.open(str(pdf))

    def serve(pagina: Pagina) -> bool:
        x = documentos[pagina[0]][pagina[1] - 1].get_pixmap(dpi=DPI_DA_CONTAGEM, colorspace=fitz.csGRAY, alpha=False)
        cinza = np.frombuffer(x.samples, np.uint8).reshape(x.height, x.stride)[:, :x.width].copy()
        return linhas_cheias(cinza) >= LINHAS_CHEIAS_MINIMAS

    return serve


def grupos(manifesto: dict) -> Dict[str, List[dict]]:
    """As obras da régua por família tipográfica, na ordem do manifesto."""
    saida: Dict[str, List[dict]] = {}
    for obra in manifesto["obras"]:
        if obra["estrato"] == "regua":
            saida.setdefault(obra["familia"], []).append(obra)
    return saida


def candidatas(obra: dict) -> List[int]:
    """As páginas do miolo, a partir de 1, menos as de fora (as de outra régua e as vistas no treino)."""
    a, b = obra["miolo"]
    return [p for p in range(a, b + 1) if p not in set(obra["fora"])]


def _repartir(filas: Dict[str, List[int]], ordem: Sequence[str], quantas: int,
              serve: Callable[[Pagina], bool]) -> Tuple[List[Pagina], List[Pagina]]:
    """`quantas` páginas, uma de cada obra em rodízio pela `ordem`; e as resorteadas, sem texto corrido."""
    escolhidas: List[Pagina] = []
    fora: List[Pagina] = []
    restam = {obra: iter(fila) for obra, fila in filas.items()}
    vivas = list(ordem)
    while vivas and len(escolhidas) < quantas:
        obra = vivas.pop(0)
        for p in restam[obra]:
            if serve((obra, p)):
                escolhidas.append((obra, p))
                vivas.append(obra)
                break
            fora.append((obra, p))
    if len(escolhidas) < quantas:
        raise SystemExit(f"{', '.join(ordem)}: só {len(escolhidas)} das {quantas} páginas pedidas")
    return escolhidas, fora


def sortear_dev(manifesto: dict, serve: Callable[[Pagina], bool]) -> dict:
    """O `dev` de cada família (`RESERVA`, das quais `EM_USO` em uso) e o lote do livro parcialmente visto."""
    def do_grupo(nome: str, obras: Sequence[dict], quantas: int, em_uso: int) -> dict:
        rng = random.Random(f"{manifesto['semente']}:{nome}")
        ordem = rng.sample([o["id"] for o in obras], len(obras))
        filas = {o["id"]: rng.sample(candidatas(o), len(candidatas(o))) for o in obras}
        paginas, fora = _repartir(filas, ordem, quantas, serve)
        return {"em_uso": em_uso, "resorteadas": len(fora),
                "paginas": [{"obra": o, "pagina": p, "referencia_sha256": None} for o, p in paginas]}

    saida = {nome: do_grupo(nome, obras, RESERVA, EM_USO) for nome, obras in grupos(manifesto).items()}
    for obra in manifesto["obras"]:
        if obra["estrato"] == "parcialmente_visto":
            saida[obra["familia"]] = do_grupo(obra["familia"], [obra], DO_PARCIAL, DO_PARCIAL)
    return saida


def _hmac(sal: bytes, texto: str) -> str:
    return hmac.new(sal, texto.encode("utf-8"), hashlib.sha256).hexdigest()


def sortear_teste(manifesto: dict, sal: bytes, serve: Callable[[Pagina], bool]) -> Dict[str, List[Pagina]]:
    """O `teste` de cada família, pela ordem do HMAC, a ≥ `DISTANCIA` páginas de todo o `dev` da mesma obra."""
    if not manifesto.get("dev"):
        raise SystemExit("o `dev` se sorteia antes: o `teste` fica longe dele")
    do_dev: Dict[str, List[int]] = {}
    for grupo in manifesto["dev"].values():
        for x in grupo["paginas"]:
            do_dev.setdefault(x["obra"], []).append(x["pagina"])
    saida = {}
    for nome, obras in grupos(manifesto).items():
        filas = {o["id"]: sorted((p for p in candidatas(o)
                                  if all(abs(p - d) >= DISTANCIA for d in do_dev.get(o["id"], []))),
                                 key=lambda p, o=o: _hmac(sal, f"{o['id']}:{p}")) for o in obras}
        ordem = sorted(filas, key=lambda i: _hmac(sal, f"obra:{i}"))
        saida[nome], _fora = _repartir(filas, ordem, RESERVA, serve)
    return saida


def compromisso(teste: Dict[str, List[Pagina]], sal: bytes) -> dict:
    """O que o git guarda do `teste`: quantas páginas e o HMAC da lista inteira, com a reserva."""
    lista = json.dumps({nome: [list(p) for p in paginas] for nome, paginas in sorted(teste.items())})
    return {"familias": len(teste), "por_familia": RESERVA, "em_uso": EM_USO, "hmac": _hmac(sal, lista)}


def sal_do_real(gerar: bool = False) -> bytes:
    """O sal do `teste`, em `gabarito_trancado_dir()`; gerado uma vez, e nunca impresso."""
    arquivo = gabarito_trancado_dir() / "real_ampliado.sal"
    if not arquivo.is_file():
        if not gerar:
            raise SystemExit("sem o sal do real ampliado: a sessão anotadora o gera no --sortear-teste")
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(secrets.token_hex(32), encoding="utf-8")
    return arquivo.read_text(encoding="utf-8").strip().encode("ascii")


def comando_dev(caminho: Path = MANIFESTO) -> dict:
    manifesto = carregar(caminho)
    if manifesto.get("dev"):
        raise SystemExit("o `dev` já está sorteado: outro sorteio não o refaz")
    manifesto["dev"] = sortear_dev(manifesto, tem_texto_corrido(manifesto))
    gravar(manifesto, caminho)
    return manifesto["dev"]


def comando_teste(caminho: Path = MANIFESTO) -> dict:
    """Sorteia o `teste` e grava o compromisso; com ele já gravado, só confere que a lista é a mesma."""
    manifesto = carregar(caminho)
    antes = manifesto.get("teste")
    sal = sal_do_real(gerar=not antes)
    agora = compromisso(sortear_teste(manifesto, sal, tem_texto_corrido(manifesto)), sal)
    if antes:
        if antes["hmac"] != agora["hmac"]:
            raise SystemExit("a lista do `teste` não confere com o HMAC do manifesto")
        return antes
    manifesto["teste"] = agora
    gravar(manifesto, caminho)
    return agora
