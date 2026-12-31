"""A página de livro do real ampliado: a imagem, o leitor independente e a referência (ME-02c, M-87).

    python scripts/medidas/real_ampliado.py --faixas livro:rubinstein:119 --lote dev
    python scripts/medidas/real_ampliado.py --referencia dev/livro-rubinstein-119
    python scripts/medidas/real_ampliado.py --registrar dev

**Por que existe.** Nas páginas de verdade conhecida da validação a verdade já vinha pronta; na página do
livro quem a faz são as sessões. Falta a ela o que as outras não pediam:

- **a imagem** sai do PDF no pixel da própria digitalização, sem reamostrar; na página que o PDF desenha
  também com letras (o ClearScan), a 300 dpi, porque ali a imagem sozinha não tem o texto;
- **o leitor independente**: a camada de texto do PDF, quando há. Onde as duas sessões concordam e ela
  discorda, o ladrilho vai também à adjudicação — o erro que as duas cometem juntas só aparece assim. Nunca
  o OCR do PyBoxEditor nem o Tesseract que ele usa;
- **a referência**: as linhas viram parágrafos, e a palavra partida no fim da linha volta inteira (§4.6d (a) e
  (b)). O léxico do idioma decide o hífen; o que ele não decide vai a uma sessão (`hifens.json` → `H.json`), e
  a junção de ladrilhos que pode ter caído dentro de uma palavra, também (`juncoes.json` → `J.json`).

O texto do livro fica em `pasta_do_real_ampliado()`; ao git vai só o SHA-256 de cada referência.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

#: A página que o PDF desenha também com letras não tem um pixel próprio: rende-se nisto.
DPI_COM_LETRAS = 300
#: O recuo que abre parágrafo e a folga à direita da linha que o fecha (× a altura mediana da linha).
RECUO = 0.6
FOLGA_NO_FIM = 2.0
#: O vão entre linhas que separa parágrafos (× o vão mediano da coluna).
VAO_DE_PARAGRAFO = 1.6
#: O texto dentro da faixa de figura (a legenda ao lado do tabuleiro, o número do capítulo): o pedaço separado do
#: resto por um vão desta largura e com altura nesta faixa (× a altura mediana da linha).
VAO_AO_LADO = 0.8
ALTURA_DE_TEXTO = (0.5, 4.0)
#: O fiapo que sobra do corte de um título alto como se fosse duas linhas (× a altura mediana).
FIAPO_DO_TITULO = 0.7
#: O vão entre algarismos que ainda pode ser o de dentro de um número (× a altura da linha).
VAO_DE_ALGARISMOS = 0.45
#: O marcador que abre item de lista: a linha seguinte, recuada, continua o item.
MARCADORES = "•◆✓■–"
#: As marcas do lado a jogar: não são texto (§4.6d (a)).
LADO_A_JOGAR = "△▲▽▼Δ"
#: As marcas de dúvida cobrem no máximo isto dos caracteres da página; acima, ela volta à adjudicação.
MAXIMO_DE_MARCAS = 0.01


def abrir(obra: str, pagina: int):
    """A página do PDF da obra do manifesto, e a obra."""
    import fitz

    from scripts.medidas import sorteio_do_real as so

    achada = next((o for o in so.carregar()["obras"] if o["id"] == obra), None)
    if achada is None:
        raise SystemExit(f"{obra!r} não é obra do manifesto do real ampliado")
    pdf = so.pdf_da_obra(achada)
    if pdf is None:
        raise SystemExit(f"{obra}: PDF ausente")
    return fitz.open(str(pdf))[pagina - 1], achada


def escala_da_pagina(page) -> float:
    """Os pixels por ponto em que a página se rende: os da imagem dela, ou os de `DPI_COM_LETRAS`."""
    imagens = [(i[2] * i[3], i[2], r) for i in page.get_images() for r in page.get_image_rects(i[0])[:1] if r.width]
    # As letras visíveis: o tipo 3 é o texto invisível, a camada de busca sobre a imagem.
    if not imagens or any(s["type"] != 3 and s["chars"] for s in page.get_texttrace()):
        return DPI_COM_LETRAS / 72
    _area, largura, onde = max(imagens, key=lambda x: x[0])
    return largura / onde.width


def imagem_do_livro(obra: str, pagina: int) -> Tuple[np.ndarray, int]:
    """A página em cinza e o dpi dela."""
    import fitz

    page, _obra = abrir(obra, pagina)
    escala = escala_da_pagina(page)
    x = page.get_pixmap(matrix=fitz.Matrix(escala, escala), colorspace=fitz.csGRAY, alpha=False)
    cinza = np.frombuffer(x.samples, np.uint8).reshape(x.height, x.stride)[:, :x.width].copy()
    return cinza, int(round(escala * 72))


def acertar_linhas(tinta: np.ndarray, linhas: Sequence) -> list:
    """As linhas da página do livro, com o texto que estava na faixa de figura e o título alto numa linha só.

    As páginas da validação não têm nenhum dos dois casos, e a geometria delas fica a que foi validada.
    """
    from dataclasses import replace

    texto = [ln.altura for ln in linhas if ln.de_texto]
    if not texto:
        return list(linhas)
    mediana = float(np.median(texto))
    saida: list = []
    for ln in linhas:
        v = saida[-1] if saida else None
        if (v is not None and v.de_texto and ln.de_texto and ln.y0 == v.y1 and v.x0 < ln.x1 and ln.x0 < v.x1
                and min(v.altura, ln.altura) < FIAPO_DO_TITULO * mediana):
            saida[-1] = replace(v, y1=ln.y1, x0=min(v.x0, ln.x0), x1=max(v.x1, ln.x1))
            continue
        saida.append(ln)
        if ln.figura:
            pedacos = _pedacos(tinta[ln.y0:ln.y1, ln.x0:ln.x1], VAO_AO_LADO * mediana)
            de_texto = [(x0, x1, y0, y1) for x0, x1, y0, y1 in pedacos
                        if ALTURA_DE_TEXTO[0] * mediana <= y1 - y0 <= ALTURA_DE_TEXTO[1] * mediana]
            if len(de_texto) == len(pedacos):
                saida.pop()
            for x0, x1, y0, y1 in _na_mesma_linha(de_texto):
                saida.append(replace(ln, y0=ln.y0 + y0, y1=ln.y0 + y1, x0=ln.x0 + x0, x1=ln.x0 + x1, figura=False))
    return [replace(ln, n=k + 1) for k, ln in enumerate(saida)]


def _pedacos(tinta: np.ndarray, vao: float) -> List[Tuple[int, int, int, int]]:
    """Os pedaços de tinta separados por um vão vertical maior que `vao`: (x0, x1, y0, y1)."""
    xs = np.flatnonzero(tinta.any(axis=0))
    if not len(xs):
        return []
    cortes = np.flatnonzero(np.diff(xs) > vao)
    saida = []
    for a, b in zip(np.r_[0, cortes + 1], np.r_[cortes, len(xs) - 1]):
        x0, x1 = int(xs[a]), int(xs[b]) + 1
        ys = np.flatnonzero(tinta[:, x0:x1].any(axis=1))
        saida.append((x0, x1, int(ys[0]), int(ys[-1]) + 1))
    return saida


def _na_mesma_linha(pedacos: Sequence[Tuple[int, int, int, int]]) -> List[Tuple[int, int, int, int]]:
    """Junta os pedaços que se sobrepõem na altura: as palavras espaçadas de uma legenda."""
    saida: List[Tuple[int, int, int, int]] = []
    for x0, x1, y0, y1 in pedacos:
        if saida and y0 < saida[-1][3] and saida[-1][2] < y1:
            a = saida[-1]
            saida[-1] = (a[0], x1, min(a[2], y0), max(a[3], y1))
        else:
            saida.append((x0, x1, y0, y1))
    return saida


# ----------------------------------------------------------------------
# O leitor independente
# ----------------------------------------------------------------------

def caracteres_da_camada(obra: str, pagina: int) -> List[Tuple[float, float, str]]:
    """Os caracteres da camada de texto, com o centro de cada um em pixels da `imagem_do_livro`; vazio sem camada."""
    page, _obra = abrir(obra, pagina)
    k = escala_da_pagina(page)
    saida = []
    for bloco in page.get_text("rawdict")["blocks"]:
        for linha in bloco.get("lines", []):
            for trecho in linha["spans"]:
                for c in trecho["chars"]:
                    x0, y0, x1, y1 = c["bbox"]
                    saida.append(((x0 + x1) / 2 * k, (y0 + y1) / 2 * k, c["c"]))
    return saida


def camada_no_ladrilho(caracteres: Sequence[Tuple[float, float, str]], y0: int, y1: int, x0: int, x1: int) -> str:
    """O texto da camada cujo centro cai no ladrilho, da esquerda para a direita."""
    dentro = sorted((x, c) for x, y, c in caracteres if x0 <= x < x1 and y0 <= y < y1)
    return " ".join("".join(c for _x, c in dentro).split())


def contestados(lidos: Dict[str, str], camada: Dict[str, str], em_disputa: Sequence[str],
                normalizar: Callable[[str], str]) -> List[Tuple[str, str]]:
    """Os ladrilhos em que A e B concordam e a camada lê outra coisa, com a leitura dela. O espaço não conta (a
    camada o põe onde quer), e o ladrilho que ela não leu não contesta."""
    fora = set(em_disputa)
    return [(rotulo, camada[rotulo]) for rotulo, lido in sorted(lidos.items())
            if rotulo not in fora and camada.get(rotulo) and normalizar(camada[rotulo]) != normalizar(lido)]


# ----------------------------------------------------------------------
# A referência
# ----------------------------------------------------------------------

def juncoes_em_duvida(tinta: np.ndarray, linhas: Sequence[dict], lados_a: Sequence, lados_b: Sequence,
                      leituras: Dict[str, str], linhas_a: Dict[int, str]) -> List[Tuple[object, object]]:
    """Os pares de ladrilhos vizinhos de B cuja junção a recomposição não sabe fazer, a ler de uma vez só.

    São três casos: o corte à força que caiu numa letra, e deixou marca de dúvida na ponta de um dos lados (o nome em
    branco sobre a faixa preta, onde não há vão); a sessão A, que viu o vão inteiro, leu colados os dois lados que o
    corte separa (a versal espaçada do cabeçalho); ou A também cortou ali, e o vão é estreito entre dois algarismos
    (o `1` magro de uma data).
    """
    por_n = {ln["n"]: ln for ln in linhas}
    cortes_de_a = {(la.linha, la.x0) for la in lados_a}
    em_ordem = sorted(lados_b, key=lambda la: (la.linha, la.x0))
    saida = []
    for a, b in zip(em_ordem, em_ordem[1:]):
        ta, tb = leituras.get(a.id, ""), leituras.get(b.id, "")
        if a.linha != b.linha or not ta or not tb:
            continue
        if b.colado:
            duvida = ta[-1] == "⟧" or tb[0] == "⟦"
        elif (b.linha, b.x0) in cortes_de_a:
            ln = por_n[b.linha]
            duvida = (ta[-1].isdigit() and tb[0].isdigit()
                      and _vao_em(tinta[ln["y0"]:ln["y1"]], b.x0) < VAO_DE_ALGARISMOS * (ln["y1"] - ln["y0"]))
        else:
            linha = linhas_a.get(b.linha, "")
            duvida = ta[-6:] + tb[:6] in linha and f"{ta[-6:]} {tb[:6]}" not in linha
        if duvida:
            saida.append((a, b))
    return saida


def _vao_em(tinta: np.ndarray, x: int) -> int:
    """A largura do vão sem tinta em volta da coluna `x`."""
    com = np.flatnonzero(tinta.any(axis=0))
    antes, depois = com[com < x], com[com >= x]
    return int(depois[0] - antes[-1] - 1) if len(antes) and len(depois) else tinta.shape[1]


def sem_lado_a_jogar(linhas: Sequence[dict], textos: Dict[int, str]) -> Dict[int, str]:
    """Os textos sem a marca do lado a jogar: a que fecha a linha logo acima da figura e a que está sozinha."""
    saida = dict(textos)
    for ln, seguinte in zip(linhas, [*linhas[1:], None]):
        texto = saida.get(ln["n"])
        if texto is None:
            continue
        limpo = texto.rstrip(LADO_A_JOGAR + " ")
        if not limpo or (seguinte is not None and seguinte["figura"]):
            saida[ln["n"]] = limpo
    return saida


def _colunas(linhas: Sequence[dict]) -> List[List[dict]]:
    """As linhas por coluna: a que volta para cima da anterior abre outra."""
    saida: List[List[dict]] = []
    for ln in linhas:
        if saida and ln["y0"] >= saida[-1][-1]["y1"]:
            saida[-1].append(ln)
        else:
            saida.append([ln])
    return saida


def _margem_direita(coluna: Sequence[dict], altura: float) -> float:
    """Onde a linha cheia da coluna termina: o fim mais à direita que ao menos duas linhas dividem."""
    fins = sorted((ln["x1"] for ln in coluna), reverse=True)
    return next((a for a, b in zip(fins, fins[1:]) if a - b <= 0.5 * altura), fins[0])


def paragrafos(linhas: Sequence[dict], textos: Dict[int, str]) -> List[List[int]]:
    """As linhas de texto em parágrafos, pela geometria: o recuo, a linha anterior que não chega à margem, o vão
    maior, ou outra coluna. Na partida em colunas e na lista, cada linha é curta, e fica uma por linha.

    Só arruma a referência: a conta do `ocr_ab` lê palavras, e a quebra de parágrafo é um espaço para ela.
    """
    uteis = [ln for ln in linhas if not (ln["figura"] or ln["coordenada"]) and textos.get(ln["n"])]
    if not uteis:
        return []
    altura = float(np.median([ln["y1"] - ln["y0"] for ln in uteis]))
    vaos = [b["y0"] - a["y1"] for c in _colunas(uteis) for a, b in zip(c, c[1:])]
    vao = max(1.0, float(np.median(vaos))) if vaos else 1.0
    saida = []
    for coluna in _colunas(uteis):
        margem = _margem_direita(coluna, altura)
        saida.append([coluna[0]["n"]])
        for a, b in zip(coluna, coluna[1:]):
            partida = _RE_FIM_PARTIDO.search(textos[a["n"]]) and textos[b["n"]][0].islower()
            longe = b["y0"] - a["y1"] > max(VAO_DE_PARAGRAFO * vao, vao + 0.5 * altura)
            item = textos[a["n"]][0] in MARCADORES
            recuada = b["x0"] - a["x0"] > RECUO * altura and not item
            curta = margem - a["x1"] > FOLGA_NO_FIM * altura
            if not partida and (longe or recuada or curta or textos[b["n"]][0] in MARCADORES[:-1]):
                saida.append([b["n"]])
            else:
                saida[-1].append(b["n"])        # a palavra partida não fecha parágrafo
    return saida


_RE_FIM_PARTIDO = re.compile(r"([^\W\d_]+)-$")
_RE_COMECO = re.compile(r"^([^\W\d_]+)")
#: O espaço entre os pontos de uma reticência: composição, e não texto (§4.6d (b)).
_RE_VAO_DA_RETICENCIA = re.compile(r"(?<=\.) +(?=\.)")


def hifen(antes: str, depois: str, conhece: Callable[[str], bool]) -> Optional[str]:
    """O que fazer com o hífen no fim da linha: `inteira` (a palavra partida), `composta` (o hífen fica), `duvida`
    ou `None`, se não há palavra partida ali. O léxico decide quando só uma das duas formas é palavra."""
    fim, comeco = _RE_FIM_PARTIDO.search(antes), _RE_COMECO.match(depois)
    if not fim or not comeco or not comeco.group(1)[0].islower():
        return None
    a, b = fim.group(1), comeco.group(1)
    inteira = conhece((a + b).lower())
    partes = len(a) > 1 and len(b) > 1 and conhece(a.lower()) and conhece(b.lower())
    if inteira != partes:
        return "inteira" if inteira else "composta"
    return "duvida"


def juntar(linhas: Sequence[Tuple[int, str]], conhece: Callable[[str], bool],
           decisoes: Dict[str, str]) -> Tuple[str, List[dict]]:
    """As linhas do parágrafo numa só, e os hífens que ninguém decidiu ainda (por linha: a de cima e a de baixo)."""
    texto = ""
    duvidas = []
    anterior: Optional[int] = None
    for n, linha in linhas:
        if not texto:
            texto, anterior = linha, n
            continue
        destino = hifen(texto, linha, conhece)
        if destino == "duvida":
            destino = decisoes.get(f"L{anterior:03d}")
            if destino is None:
                duvidas.append({"id": f"L{anterior:03d}", "de": anterior, "ate": n})
        if destino == "inteira":
            texto = texto[:-1] + linha
        elif destino == "composta" or re.search(r"\w[-–]$", texto):
            texto += linha      # "the f3-" e "pawn", ou o lance partido no traço
        else:
            texto += " " + linha
        anterior = n
    return texto, duvidas


def compor(linhas: Sequence[dict], textos: Dict[int, str], conhece: Callable[[str], bool],
           decisoes: Dict[str, str]) -> Tuple[str, List[dict]]:
    """A referência da página, um parágrafo por linha, e as dúvidas de hífen."""
    saida, duvidas = [], []
    textos = sem_lado_a_jogar(linhas, textos)
    for grupo in paragrafos(linhas, textos):
        texto, novas = juntar([(n, textos[n]) for n in grupo], conhece, decisoes)
        saida.append(_RE_VAO_DA_RETICENCIA.sub("", texto))
        duvidas += novas
    return "\n".join(saida) + "\n", duvidas


def do_idioma(idioma: str) -> Callable[[str], bool]:
    """O dicionário do idioma da obra (`en`, `pt`), só para o hífen do fim da linha."""
    from core import lexico

    return lexico.carregar_do_idioma(idioma).conhece


def sha256(caminho: Path) -> str:
    return hashlib.sha256(caminho.read_bytes()).hexdigest()


def registrar_dev(pasta: Path, caminho: Optional[Path] = None) -> Dict[str, str]:
    """Copia as referências do `dev` a `referencias/` e grava o SHA de cada uma no manifesto; para se falta alguma."""
    from config.paths import pasta_do_real_ampliado
    from scripts.medidas import sorteio_do_real as so

    caminho = caminho or so.MANIFESTO
    manifesto = so.carregar(caminho)
    destino = pasta_do_real_ampliado() / "referencias"
    em_uso = [x for g in manifesto["dev"].values() for x in g["paginas"][:g["em_uso"]]]
    faltam = [f"{x['obra']}-{x['pagina']}" for x in em_uso
              if not (pasta / f"livro-{x['obra']}-{x['pagina']}" / "referencia.txt").is_file()]
    if faltam:
        raise SystemExit("sem referência: " + ", ".join(faltam))
    destino.mkdir(parents=True, exist_ok=True)
    saida = {}
    for x in em_uso:
        nome = f"{x['obra']}-{x['pagina']}"
        arquivo = destino / f"{nome}.txt"
        arquivo.write_bytes((pasta / f"livro-{nome}" / "referencia.txt").read_bytes())
        x["referencia_sha256"] = saida[nome] = sha256(arquivo)
    so.gravar(manifesto, caminho)
    return saida


def carregar_json(caminho: Path, padrao):
    return json.loads(caminho.read_text(encoding="utf-8")) if caminho.is_file() else padrao
