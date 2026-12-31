"""O real ampliado: as páginas que a transcrição do agente lê, e a conta dela (ME-02c: M-86, M-87).

    python scripts/medidas/real_ampliado.py --faixas dvoretsky:175:N4_150 --lote piloto
    python scripts/medidas/real_ampliado.py --faixas "rotulada:Box/AAGAARD - Practical Chess Defence.box" --lote piloto
    python scripts/medidas/real_ampliado.py --releitura piloto/dvoretsky-175-N4_150
    python scripts/medidas/real_ampliado.py --disputas piloto/dvoretsky-175-N4_150
    python scripts/medidas/real_ampliado.py --validar piloto/dvoretsky-175-N4_150
    python scripts/medidas/real_ampliado.py --validacao
    python scripts/medidas/real_ampliado.py --auditoria validacao/dvoretsky-175-N0

**Por que existe.** Desde a v2.1 da spec, a régua que decide se uma melhoria de leitura entra (L-03) é
o real ampliado: páginas digitalizadas dos livros do usuário, fora do treino, transcritas por duas
sessões de agente que nunca veem saída de OCR (M-87, o manual da §4.6d). Este módulo faz o que fica
entre a página e as sessões, e nada do que as sessões veem chama o OCR — as linhas saem da projeção horizontal da
própria página, e os ladrilhos, dos vãos da projeção vertical dentro de cada linha:

- **`--faixas`**: as folhas que as sessões leem, na pasta `pasta_do_real_ampliado()/<lote>/<página>/`.
  A sessão **A** lê, em ordem, ladrilhos de até meia linha a 4× o pixel original (`A/`); a sessão
  **B** lê, embaralhados e com rótulos que não dizem a ordem, ladrilhos de até ¼ de linha a 8× (`B/`),
  sem contexto de partida; `A8/` tem cada linha em ladrilhos a 8×, em ordem, para a releitura das
  figurinas e dos sinais. A faixa de diagrama (mais de 2,5× a altura mediana da linha) e a de
  coordenadas colada nela não viram ladrilho. Os fios e as molduras em volta do nome da
  partida saem da página antes (`sem_moldura`). O `ladrilhos.json` guarda só a geometria.
- **`--releitura`**: depois de `A.json` e `B.json`, as linhas em que uma das duas leu figurina ou sinal,
  com as folhas de `A8/` que A relê (`releitura.json`); a releitura volta como `A8.json`, linha → texto.
- **`--disputas`**: junta as leituras (`A.json`, `B.json` e a releitura `A8.json`, cada uma um objeto
  rótulo → texto), recompõe as linhas, alinha A e B por caractere e grava, para cada ladrilho de B em
  que as duas discordam, a imagem do ladrilho e as duas leituras em ordem sorteada, sem a autoria
  (`disputas.json`, `disputas/`), e o acordo bruto (`acordo.json`). Na junção colada de B (o corte à
  força numa linha apertada), o espaço é o da linha de A, que viu o vão inteiro.
- **`--auditoria`** (a decisão do usuário de 2026-12-08 sobre a verdade do `.box`): cada ladrilho em que
  a transcrição adjudicada difere da verdade vai a uma sessão nova, D, com a imagem nítida (a página
  no maior pixel que há) e as duas leituras sem a autoria, misturado a canários — ladrilhos em que as
  duas concordam, com uma confusão plantada numa das leituras (`auditoria.json`, `auditoria/`; a chave
  em `auditoria_chave.json`). A resposta volta como `D.json`, id → 1, 2 ou nenhuma.
- **`--validar`**: compõe a transcrição adjudicada (as leituras em que A e B concordam e as decisões da
  adjudicação, `C.json`) e a conta contra a verdade conhecida — a camada do Dvoretsky ou o `.box` do
  usuário, comparado sem espaço —: a distância de edição ÷ os caracteres da verdade, com toda marca de
  dúvida (`⟦?⟧`, ou as leituras admitidas) contada como discordância, por família (L-22). Com `D.json`,
  também a conta contra a verdade auditada: se D acertou todos os canários, o caso em que ela escolheu
  a leitura da transcrição sai da verdade (atribuído a ela, listado à parte). Grava só números
  (`medida.json`); a verdade nunca vai a disco fora da folha da auditoria.
- **`--validacao`**: as leituras de página da validação da L-22, pelo sorteio do registro, e os
  caracteres da verdade nelas por família (só números).
- **`--referencia`** e **`--registrar`**: na página do livro (`livro:<obra>:<página>`), a transcrição
  adjudicada em parágrafos (`referencia.txt`) e o SHA-256 dela no manifesto (`pagina_do_livro.py`).
- **`--rodada dev`**: o programa lê as páginas transcritas, e saem os erros por família e por domínio, a
  regra por família da L-22 e o tamanho da L-23 (b) (`rodada_do_real.py`). É o único passo que chama o OCR.

A ME-02c começou pelo piloto da L-22 (duas páginas de verdade conhecida), seguiu pela validação e pelo sorteio
(`sorteio_do_real.py`); a consulta selada ao `teste` entra nos passos seguintes. As
páginas `composta:<n>` são as dos pares de confusão (`pares_de_confusao.py`).
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from config.paths import pasta_do_real_ampliado  # noqa: E402

#: Quantas vezes o pixel da página original cada sessão recebe (§4.6d (e)), até o teto em dpi: a página
#: de 300 dpi vai a 600 e a 1.200, como a de 150 (a v2.2 da spec, pela decisão do usuário de 2026-12-08;
#: a 4× e 8× do pixel de 300, uma folha de B levava um ladrilho só, e a validação custava o dobro).
AMPLIACAO_A = 4
AMPLIACAO_B = 8
DPI_MAXIMO_A = 600
DPI_MAXIMO_B = 1200
#: A largura máxima de um ladrilho na folha, em pixels: o visor do agente reduz o que passa disso.
LARGURA_DA_FOLHA = 1400
#: A área máxima de uma folha (o visor reduz acima de ~1,15 megapixel).
AREA_DA_FOLHA = 1_100_000
#: A coluna do rótulo, à esquerda de cada ladrilho.
MARGEM_DO_ROTULO = 110
#: A faixa mais alta que isto (× a altura mediana da linha) é figura: o diagrama sai da transcrição.
FIGURA = 2.5
#: O fio (a régua, a moldura do nome da partida) é um componente mais largo que isto (× a altura da linha).
LARGURA_DO_FIO = 4
#: A faixa entre isto e `FIGURA` é de duas linhas coladas, e se parte no vale da projeção.
DUAS_LINHAS = 1.6
#: O vão que corta um ladrilho sem dúvida de que é entre palavras (× a altura da linha). Na p312 do
#: Dvoretsky, o maior vão dentro de palavra é 0,25 (o do ponto à figurina, em "16.♘xd6") e o menor
#: entre palavras, 0,18; 32 dos 164 vãos entre palavras ficam abaixo de 0,3 e não cortam.
VAO_DE_PALAVRA = 0.3
#: Na linha apertada sem vão de palavra no alcance da folha, o corte vai ao vão mais largo, e se junta
#: com espaço a partir disto (o meio da faixa em que os dois se misturam na p312: 1 vão entre palavras
#: abaixo, 6 dentro de palavra acima, os da figurina).
VAO_DE_ESPACO = 0.2
#: A semente das degradações do por construção (a mesma do `medir_por_construcao`).
SEMENTE_DA_DEGRADACAO = 2
#: A marca de dúvida da §4.6d (d): `⟦?⟧` ou as leituras admitidas, `⟦±|⩲⟧`.
_RE_MARCA = re.compile(r"⟦[^⟧]*⟧")
_NAO_LIDO = "�"
#: Os sinais da tabela fechada da §4.6d (c) que não são pontuação (o `!` e o `?` são).
_SINAIS = frozenset("□■∞⩲⩱±∓⨀○↑→⇄Δ△†✝½+#=")

#: As rotuladas promovidas ao treino — a impressão do coletor de ≥ 90% dos recortes do `.box` na base,
#: medida em 2026-12-07 (registro da ME-02c) —, cuja verdade é a do `.box` do usuário na L-22.
ROTULADAS_PROMOVIDAS: Tuple[str, ...] = tuple(
    f"ilovepdf_pages-to-jpg/Kasparov - The Dynamic Benko Gambit (2012)_page-{p:04d}.box" for p in (13, 14, 22, 33, 57)
) + ("Box/Kasparov - The Dynamic Benko Gambit (2012)_page-0108.box", "Box/AAGAARD - Practical Chess Defence.box",
     "Box/AAGAARD - Practical Chess Defence_pg11.box")
#: O dpi da imagem que não o traz no arquivo. As duas *Practical Chess Defence* (1160×1696) são do mesmo
#: escaneamento: o passo da linha do corpo na pg11 (33 px) contra o da Kasparov, da mesma editora e no
#: mesmo corpo (52 px a 300 dpi), dá 190 dpi. As outras sem dpi ficam com 300.
DPI_SEM_METADADO: Dict[str, int] = {
    "Box/AAGAARD - Practical Chess Defence.box": 190,
    "Box/AAGAARD - Practical Chess Defence_pg11.box": 190,
}
#: As páginas do piloto, fora da validação: a geometria se acertou nelas.
PAGINAS_DO_PILOTO = ("dvoretsky:312:N4_150", f"rotulada:{ROTULADAS_PROMOVIDAS[0]}:150")
#: As páginas da primeira validação (v2.2, semente 22, `43b05a4`), fora da segunda: as 16 do Dvoretsky, lidas
#: ou não, e as rotuladas cuja conta já se viu.
PAGINAS_DA_PRIMEIRA = frozenset(
    [str(p) for p in (320, 355, 396, 347, 402, 304, 412, 532, 192, 465, 210, 653, 553, 298, 440, 189)]
    + [ROTULADAS_PROMOVIDAS[2], ROTULADAS_PROMOVIDAS[3]])
#: Os níveis do Dvoretsky na validação, repartidos em ciclo pela ordem do sorteio (4, 3 e 3). O N4_134 saiu na
#: v2.3: a degradação apaga a barra de 12% a 90% dos `e`, e a página real de letra menor não os perde.
NIVEIS_DA_VALIDACAO = ("N0", "N1", "N4_150")
#: As rotuladas de cada validação, no máximo.
MAXIMO_DE_ROTULADAS = 6
#: A página com menos linhas de texto que isto se resorteia, contada.
LINHAS_MINIMAS = 15
#: O n por família que a L-22 pede às páginas de validação; abaixo dele, mais páginas do Dvoretsky, de
#: 2 em 2, pela ordem do mesmo sorteio, até `MAXIMO_DO_DVORETSKY`.
N_POR_FAMILIA = 300
MAXIMO_DO_DVORETSKY = 20

#: A ampliação da imagem nítida que a auditoria cega da verdade vê (× o pixel da página nítida).
AMPLIACAO_DA_AUDITORIA = 4
#: Os canários de cada página na auditoria: no mínimo isto, e no mínimo tantos quanto os casos reais.
CANARIOS_POR_PAGINA = 10
#: As confusões que a auditoria planta nos canários: os pares de confusão da L-22, as do piloto (a
#: ligadura perdida, o ponto lido vírgula) e as de letra e algarismo parecidos. A troca que a
#: normalização da conta desfaz (o `0-0` do roque) não serve, e o canário vai à seguinte.
CONFUSOES_PLANTADAS: Tuple[Tuple[str, str], ...] = (
    ("ffi", "ff"), ("fi", "f"), ("ti", "t"), (".", ","), (",", "."), ("rn", "m"), ("m", "rn"),
    ("l", "1"), ("1", "l"), ("0", "O"), ("=", ":"), ("e", "c"), ("c", "e"), ("3", "8"), ("8", "3"),
    ("5", "6"), ("6", "5"), ("!", "?"), ("?", "!"), ("±", "⩲"), ("⩲", "±"), ("∓", "⩱"), ("⩱", "∓"),
    ("♗", "♘"), ("♘", "♗"), ("♔", "♕"), ("♕", "♔"), ("⨀", "O"), ("+", ""),
)


# ----------------------------------------------------------------------
# A geometria: linhas e ladrilhos pela projeção da página
# ----------------------------------------------------------------------

@dataclass
class Linha:
    n: int
    y0: int
    y1: int
    x0: int
    x1: int
    figura: bool = False
    coordenada: bool = False

    @property
    def altura(self) -> int:
        return self.y1 - self.y0

    @property
    def de_texto(self) -> bool:
        return not (self.figura or self.coordenada)


@dataclass
class Ladrilho:
    id: str
    linha: int
    x0: int
    x1: int
    ordem: int
    #: O ladrilho continua o anterior sem espaço (a palavra mais larga que a folha, cortada à força).
    colado: bool = False


def tinta_da_pagina(cinza: np.ndarray) -> np.ndarray:
    """O que é tinta, pelo limiar de Otsu da própria página."""
    from core.por_construcao import limiar_de_otsu

    return np.asarray(cinza) < limiar_de_otsu(np.asarray(cinza, dtype=np.uint8))


def _na_borda(ys: np.ndarray, xs: np.ndarray, x: int, y: int, w: int, h: int, faixa: float) -> bool:
    """O componente só tem pixels na borda da própria caixa: um fio, ou a moldura fechada em volta do texto."""
    dentro = (xs >= x + faixa) & (xs < x + w - faixa) & (ys >= y + faixa) & (ys < y + h - faixa)
    return not dentro.any()


def moldura_da_pagina(tinta: np.ndarray) -> np.ndarray:
    """Os pixels dos fios e das molduras de uma ou duas linhas, que não são texto (ME-02c).

    O Dvoretsky põe o nome da partida numa moldura arredondada. O fio dela entrava na faixa da linha e
    tapava os vãos entre as palavras: o ladrilho se cortava no meio de uma letra ("M. ⟦I|D⟧"), e os
    pedaços do canto viravam linhas. Um fio é o componente largo e baixo; a moldura, o que só tem pixels
    na borda; os cantos soltos, os pedaços que ficam na ponta de um par de fios. O quadro do diagrama é
    mais alto que isto e não entra.
    """
    import cv2

    fora = np.zeros_like(tinta, dtype=bool)
    alturas = [ln.altura for ln in linhas_da_pagina(tinta) if ln.de_texto]
    if not alturas:
        return fora
    mediana = float(np.median(alturas))
    _n, rotulos, dados, _c = cv2.connectedComponentsWithStats(tinta.astype(np.uint8), connectivity=8)
    caixas = [tuple(int(v) for v in d[:4]) for d in dados]
    fios: List[Tuple[int, int, int, int]] = []
    for i, (x, y, w, h) in enumerate(caixas):
        if i == 0 or w < LARGURA_DO_FIO * mediana or h > FIGURA * mediana:
            continue
        ys, xs = np.nonzero(rotulos[y:y + h, x:x + w] == i)
        if h <= 0.35 * mediana or _na_borda(ys, xs, 0, 0, w, h, 0.35 * mediana):
            fora[y:y + h, x:x + w] |= rotulos[y:y + h, x:x + w] == i
            fios.append((x, y, w, h))
    for a, (x, y, w, _h) in enumerate(fios):
        for x2, y2, w2, h2 in fios[a + 1:]:
            comum = min(x + w, x2 + w2) - max(x, x2)
            y0, y1 = min(y, y2), max(y, y2 + h2)
            if comum < 0.9 * max(w, w2) or y1 - y0 > FIGURA * mediana:
                continue
            esquerda, direita = min(x, x2), max(x + w, x2 + w2)
            for i, (cx, cy, cw, ch) in enumerate(caixas):
                if i == 0 or cy < y0 - 0.2 * mediana or cy + ch > y1 + 0.2 * mediana:
                    continue
                na_esquerda = cx >= esquerda - 0.7 * mediana and cx + cw <= esquerda + 0.25 * mediana
                na_direita = cx >= direita - 0.25 * mediana and cx + cw <= direita + 0.7 * mediana
                if na_esquerda or na_direita:
                    fora[cy:cy + ch, cx:cx + cw] |= rotulos[cy:cy + ch, cx:cx + cw] == i
    return fora


def sem_moldura(cinza: np.ndarray) -> np.ndarray:
    """A página com os fios e as molduras em branco (`moldura_da_pagina`); a mesma, se não há nenhum."""
    import cv2

    fora = moldura_da_pagina(tinta_da_pagina(cinza))
    if not fora.any():
        return cinza
    # Um pixel a mais em volta: o cinza da borda do fio.
    halo = cv2.dilate(fora.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    limpa = np.array(cinza, copy=True)
    limpa[fora | (halo & ~tinta_da_pagina(cinza))] = 255
    return limpa


def _corridas(marcas: np.ndarray) -> List[Tuple[int, int]]:
    """As corridas de `True` de um vetor, como (início, fim exclusivo)."""
    m = np.concatenate([[False], np.asarray(marcas, dtype=bool), [False]])
    d = np.flatnonzero(np.diff(m.astype(np.int8)))
    return list(zip(d[0::2].tolist(), d[1::2].tolist()))


def _partir_no_vale(perfil: np.ndarray, y0: int, y1: int, mediana: float) -> List[Tuple[int, int]]:
    """Parte a faixa de duas (ou mais) linhas coladas na linha de menos tinta do meio."""
    if y1 - y0 < DUAS_LINHAS * mediana:
        return [(y0, y1)]
    a = y0 + int(0.6 * mediana)
    b = y1 - int(0.6 * mediana)
    if b <= a:
        return [(y0, y1)]
    corte = a + int(np.argmin(perfil[a:b]))
    return _partir_no_vale(perfil, y0, corte, mediana) + _partir_no_vale(perfil, corte, y1, mediana)


def colunas_da_pagina(tinta: np.ndarray) -> List[Tuple[int, int]]:
    """As colunas de texto pelo vão vertical que atravessa a página (a medianiz).

    O vão conta se quase nenhuma linha de pixel tem tinta nele (até 1% da altura: o título que
    atravessa as duas colunas não o apaga), se tem ao menos 1,5% da largura e se deixa ao menos 20% da
    mancha de cada lado.
    """
    altura, largura = tinta.shape
    perfil = tinta.sum(axis=0)
    xs = np.flatnonzero(perfil)
    if not len(xs):
        return [(0, largura)]
    a, b = int(xs[0]), int(xs[-1]) + 1
    vazias = perfil[a:b] <= max(1, int(0.01 * altura))
    cortes = [a + (s + e) // 2 for s, e in _corridas(vazias)
              if e - s >= max(8, int(0.015 * largura)) and s >= 0.2 * (b - a) and (b - a) - e >= 0.2 * (b - a)]
    limites = [a] + cortes + [b]
    return list(zip(limites[:-1], limites[1:]))


def linhas_da_pagina(tinta: np.ndarray) -> List[Linha]:
    """As linhas da página, coluna por coluna e de cima para baixo (a ordem de leitura da §4.6d (a))."""
    linhas: List[Linha] = []
    for x0, x1 in colunas_da_pagina(tinta):
        for ln in linhas_da_coluna(tinta[:, x0:x1]):
            linhas.append(Linha(len(linhas) + 1, ln.y0, ln.y1, ln.x0 + x0, ln.x1 + x0, ln.figura, ln.coordenada))
    return linhas


def linhas_da_coluna(tinta: np.ndarray) -> List[Linha]:
    """As linhas de uma coluna pela projeção horizontal da tinta, sem a segmentação do OCR.

    Uma linha é uma corrida de linhas de pixel com tinta; o fiapo (o acento solto, o sublinhado) se
    junta à vizinha ou sai; a faixa de duas linhas coladas se parte no vale; a faixa muito alta é
    figura, e a faixa logo abaixo dela, dentro da largura dela, a das coordenadas.
    """
    altura, largura = tinta.shape
    perfil = tinta.sum(axis=1)
    minimo = max(1, int(0.002 * largura))
    corridas = _corridas(perfil >= minimo)
    if not corridas:
        return []
    alturas = [b - a for a, b in corridas if b - a >= 4]
    mediana = float(np.median(alturas)) if alturas else 1.0
    # O fiapo vai à vizinha mais perto, se está colado; senão, sai.
    juntas: List[List[int]] = []
    for a, b in corridas:
        if b - a < 0.4 * mediana and juntas and a - juntas[-1][1] < 0.5 * mediana:
            juntas[-1][1] = b
        elif juntas and juntas[-1][1] - juntas[-1][0] < 0.4 * mediana and a - juntas[-1][1] < 0.5 * mediana:
            juntas[-1][1] = b
        else:
            juntas.append([a, b])
    juntas = [j for j in juntas if j[1] - j[0] >= 0.4 * mediana]
    alturas = [b - a for a, b in juntas]
    mediana = float(np.median(alturas)) if alturas else mediana
    faixas: List[Tuple[int, int]] = []
    for a, b in juntas:
        if b - a > FIGURA * mediana:
            faixas.append((a, b))
        else:
            faixas.extend(_partir_no_vale(perfil, a, b, mediana))
    linhas = []
    for a, b in faixas:
        colunas = np.flatnonzero(tinta[a:b].any(axis=0))
        if not len(colunas):
            continue
        linhas.append(Linha(len(linhas) + 1, a, b, int(colunas[0]), int(colunas[-1]) + 1,
                            figura=(b - a) > FIGURA * mediana))
    # A linha de coordenadas (`a b c … h`) fica logo abaixo da figura e dentro da largura dela; a
    # legenda ("7-42", "W") fica mais longe, o título acima de um quadro ("Tragicomedies") fica acima,
    # e o texto corrido é mais largo que o tabuleiro.
    for i, ln in enumerate(linhas[1:], start=1):
        v = linhas[i - 1]
        vao = ln.y0 - v.y1
        dentro = ln.x0 >= v.x0 - 0.5 * mediana and ln.x1 <= v.x1 + 0.5 * mediana
        if v.figura and not ln.figura and 0 <= vao < 0.6 * mediana and dentro:
            ln.coordenada = True
    return linhas


def cortes_da_linha(tinta: np.ndarray, linha: Linha, largura_maxima: int,
                    largura_limite: Optional[int] = None) -> List[Tuple[int, int, bool]]:
    """Os pedaços da linha, `(x0, x1, colado)`, cortados nos vãos entre palavras, cada um com até
    `largura_maxima`.

    Corta o vão de `VAO_DE_PALAVRA` para cima, o que é sem dúvida entre palavras: o corte entre letras
    poria, quando as leituras se juntam, um espaço que não está na página. O corte vai ao vão mais à
    direita que cabe; sem ele, ao primeiro depois do máximo que cabe na folha (`largura_limite`); sem
    nenhum (a linha apertada), ao vão mais largo da segunda metade do alcance — nunca no meio de uma
    letra —, e o pedaço seguinte sai `colado` (junta-se sem espaço) se o vão é menor que
    `VAO_DE_ESPACO`.
    """
    # Só a tinta da coluna da linha: a da coluna vizinha, na mesma altura, não é desta linha.
    colunas = np.zeros(tinta.shape[1], dtype=bool)
    colunas[linha.x0:linha.x1] = tinta[linha.y0:linha.y1, linha.x0:linha.x1].any(axis=0)
    xs = np.flatnonzero(colunas)
    if not len(xs):
        return []
    inicio, fim = int(xs[0]), int(xs[-1]) + 1
    todos = [(inicio + (a + b) // 2, b - a) for a, b in _corridas(~colunas[inicio:fim])]
    vaos = [v for v, w in todos if w >= max(2, VAO_DE_PALAVRA * linha.altura)]
    largura_maxima = max(1, int(largura_maxima))
    limite = max(largura_maxima, int(largura_limite or largura_maxima))
    pedacos: List[Tuple[int, int, bool]] = []
    x, colado = inicio, False
    while x < fim:
        if fim - x <= largura_maxima:
            pedacos.append((x, fim, colado))
            break
        cabem = [v for v in vaos if x < v <= x + largura_maxima]
        depois = [v for v in vaos if x + largura_maxima < v <= x + limite]
        if cabem or depois:
            corte, proximo_colado = (cabem[-1] if cabem else depois[0]), False
        elif fim - x <= limite:
            pedacos.append((x, fim, colado))
            break
        else:
            alcance = [(v, w) for v, w in todos if x + limite // 2 < v <= x + limite]
            if alcance:
                corte, largura = max(alcance, key=lambda vw: (vw[1], vw[0]))
                proximo_colado = largura < VAO_DE_ESPACO * linha.altura
            else:
                corte, proximo_colado = x + limite, True
        pedacos.append((x, corte, colado))
        resto = np.flatnonzero(colunas[corte:fim])
        if not len(resto):
            break
        x, colado = corte + int(resto[0]), proximo_colado
    return pedacos


def ladrilhos(tinta: np.ndarray, linhas: Sequence[Linha], escala_a: float, escala_b: float,
              semente: int) -> Tuple[List[Ladrilho], List[Ladrilho]]:
    """Os ladrilhos de A (até meia linha, ou o que cabe na folha) e de B (até ¼ de linha).

    O ¼ é da linha cheia da página (o percentil 90 das larguras), não da linha curta. Os rótulos de B
    são um sorteio: não dizem a ordem de leitura.
    """
    de_texto = [ln for ln in linhas if ln.de_texto]
    if not de_texto:
        return [], []
    cheia = float(np.percentile([ln.x1 - ln.x0 for ln in de_texto], 90))
    maximo_a = min(cheia / 2, LARGURA_DA_FOLHA / escala_a)
    maximo_b = min(cheia / 4, LARGURA_DA_FOLHA / escala_b)
    limite_a, limite_b = LARGURA_DA_FOLHA / escala_a, LARGURA_DA_FOLHA / escala_b
    lados_a: List[Ladrilho] = []
    pedacos_b: List[Tuple[int, int, int, bool]] = []
    for ln in de_texto:
        for k, (x0, x1, colado) in enumerate(cortes_da_linha(tinta, ln, maximo_a, limite_a)):
            lados_a.append(Ladrilho(f"A{len(lados_a) + 1:03d}", ln.n, x0, x1, k, colado))
        for x0, x1, colado in cortes_da_linha(tinta, ln, maximo_b, limite_b):
            pedacos_b.append((ln.n, x0, x1, colado))
    numeros = list(range(100, 100 + 9 * len(pedacos_b) + 1))
    sorteados = random.Random(semente).sample(numeros, len(pedacos_b))
    lados_b = []
    por_linha: Dict[int, int] = {}
    for (n, x0, x1, colado), numero in zip(pedacos_b, sorteados):
        lados_b.append(Ladrilho(f"B{numero}", n, x0, x1, por_linha.get(n, 0), colado))
        por_linha[n] = por_linha.get(n, 0) + 1
    return lados_a, lados_b


def recorte(cinza: np.ndarray, linha: Linha, x0: int, x1: int, escala: float) -> Image.Image:
    """O ladrilho ampliado, com uma folga branca de 15% da altura da linha em volta.

    A folga é papel em branco, não a página: a da página traria o pedaço da palavra vizinha ou da
    linha de cima, e quem lê o ladrilho sem contexto o leria como parte dele.
    """
    folga = max(1, int(round(0.15 * linha.altura)))
    miolo = np.asarray(cinza[linha.y0:linha.y1, x0:x1], dtype=np.uint8)
    papel = np.full((miolo.shape[0] + 2 * folga, miolo.shape[1] + 2 * folga), 255, dtype=np.uint8)
    papel[folga:folga + miolo.shape[0], folga:folga + miolo.shape[1]] = miolo
    img = Image.fromarray(papel, "L")
    return img.resize((max(1, round(img.width * escala)), max(1, round(img.height * escala))),
                      Image.Resampling.LANCZOS)


def _fonte(tamanho: int):
    try:
        return ImageFont.load_default(size=tamanho)
    except TypeError:  # Pillow sem fonte escalável: a de bitmap serve
        return ImageFont.load_default()


def folhas(imagens: Sequence[Tuple[str, Image.Image]]) -> List[Tuple[Image.Image, List[str]]]:
    """Empilha os ladrilhos em folhas de até `AREA_DA_FOLHA`, cada um com o rótulo à esquerda."""
    fonte = _fonte(28)
    saida: List[Tuple[Image.Image, List[str]]] = []
    lote: List[Tuple[str, Image.Image]] = []

    def fechar():
        if not lote:
            return
        largura = MARGEM_DO_ROTULO + max(im.width for _r, im in lote)
        altura = sum(im.height + 12 for _r, im in lote)
        folha = Image.new("L", (largura, altura), 255)
        desenho = ImageDraw.Draw(folha)
        y = 0
        for rotulo, im in lote:
            desenho.rectangle((0, y, MARGEM_DO_ROTULO - 8, y + im.height), fill=225)
            desenho.text((6, y + max(0, im.height // 2 - 16)), rotulo, fill=0, font=fonte)
            folha.paste(im, (MARGEM_DO_ROTULO, y))
            desenho.line((0, y + im.height + 6, largura, y + im.height + 6), fill=170, width=2)
            y += im.height + 12
        saida.append((folha, [r for r, _im in lote]))
        lote.clear()

    for rotulo, im in imagens:
        largura = MARGEM_DO_ROTULO + max([im.width] + [i.width for _r, i in lote])
        altura = sum(i.height + 12 for _r, i in lote) + im.height + 12
        if lote and largura * altura > AREA_DA_FOLHA:
            fechar()
        lote.append((rotulo, im))
    fechar()
    return saida


# ----------------------------------------------------------------------
# As páginas: a imagem e a verdade conhecida
# ----------------------------------------------------------------------

@dataclass
class Pagina:
    """Uma página de verdade conhecida: `dvoretsky:<página>:<nível>`, `rotulada:<.box>[:<dpi>]` ou
    `composta:<n>` (os pares de confusão) — ou a do real ampliado, `livro:<obra>:<página do PDF>`,
    cuja verdade as sessões é que fazem.

    Na rotulada, o dpi é o da reamostragem binarizada (150 por padrão); `0` é a imagem como foi
    digitalizada, a nítida.
    """

    tipo: str
    origem: str
    nivel: str = ""
    dpi: int = 150

    @classmethod
    def de(cls, texto: str) -> "Pagina":
        tipo, _, resto = texto.partition(":")
        if tipo == "dvoretsky":
            pagina, nivel = resto.split(":")
            return cls("dvoretsky", str(int(pagina)), nivel)
        if tipo == "rotulada":
            m = re.match(r"^(.*?)(?::(\d+))?$", resto)
            return cls("rotulada", m.group(1), "", int(m.group(2) or 150))
        if tipo == "composta":
            return cls("composta", str(int(resto)))
        if tipo == "livro":
            obra, _, n = resto.rpartition(":")
            return cls("livro", obra, str(int(n)), 0)
        raise SystemExit(f"página {texto!r}: use dvoretsky:<página>:<nível>, rotulada:<.box>[:<dpi>], composta:<n> "
                         "ou livro:<obra>:<página>")

    @property
    def nome(self) -> str:
        if self.tipo == "dvoretsky":
            return f"dvoretsky-{self.origem}-{self.nivel}"
        if self.tipo == "composta":
            return f"composta-{self.origem}"
        if self.tipo == "livro":
            return f"livro-{self.origem}-{self.nivel}"
        base = re.sub(r"[^0-9A-Za-z]+", "-", Path(self.origem).stem).strip("-").lower()
        return f"rotulada-{base}-{self.dpi or 'nitida'}"


def _pdf_do_dvoretsky():
    import fitz

    from scripts.medidas.medir_por_construcao import pdf_do_dvoretsky

    return fitz.open(str(pdf_do_dvoretsky()))


def _caixa_da_rotulada(caixa: str) -> Path:
    """O `.box` pelo caminho dado, a partir da raiz do projeto (nunca do cwd)."""
    return (RAIZ / caixa).resolve()


def _imagem_da_rotulada(caixa: str) -> str:
    from core.calibracao_de_pagina import paginas_rotuladas

    alvo = _caixa_da_rotulada(caixa)
    for imagem, box in paginas_rotuladas(str(RAIZ)):
        if (RAIZ / box).resolve() == alvo:
            return imagem
    raise SystemExit(f"a imagem de {caixa} não foi achada")


def _dpi_da_rotulada(caixa: str, img: Image.Image) -> int:
    """O dpi da imagem rotulada: o do arquivo; sem ele, o de `DPI_SEM_METADADO`, ou 300."""
    if img.info.get("dpi"):
        return int(round(img.info["dpi"][0])) or 300
    rel = _caixa_da_rotulada(caixa).relative_to(RAIZ.resolve()).as_posix()
    return DPI_SEM_METADADO.get(rel, 300)


def _reamostra(pagina: Pagina, dpi: int) -> bool:
    return 0 < pagina.dpi < dpi


def _em_1_bit(img: Image.Image, dpi: int, novo: int) -> np.ndarray:
    """A imagem reamostrada do `dpi` ao `novo` e binarizada, como uma digitalização em 1 bit."""
    from core.por_construcao import limiar_de_otsu

    pequena = img.resize((round(img.width * novo / dpi), round(img.height * novo / dpi)), Image.Resampling.BOX)
    arr = np.asarray(pequena, dtype=np.uint8)
    return np.where(arr < limiar_de_otsu(arr), 0, 255).astype(np.uint8)


def imagem_da_pagina(pagina: Pagina) -> Tuple[np.ndarray, int, int]:
    """A página como as sessões a leem: (cinza, dpi da grade, dpi original)."""
    from core import por_construcao as pc

    if pagina.tipo == "composta":
        from scripts.medidas import pares_de_confusao as pares

        cinza, _verdade = pares.compor(int(pagina.origem))
        return _em_1_bit(Image.fromarray(cinza), pares.DPI, pagina.dpi), pagina.dpi, pagina.dpi
    if pagina.tipo == "livro":
        from scripts.medidas import pagina_do_livro as livro

        cinza, dpi = livro.imagem_do_livro(pagina.origem, int(pagina.nivel))
        return cinza, dpi, dpi
    if pagina.tipo == "dvoretsky":
        doc = _pdf_do_dvoretsky()
        n = int(pagina.origem)
        cinza, _afim = pc.degradar(pc.pagina_limpa(doc[n - 1]), pagina.nivel, SEMENTE_DA_DEGRADACAO, n)
        return cinza, pc.DPI, pc.NIVEIS[pagina.nivel].nativo or pc.DPI
    img = Image.open(_imagem_da_rotulada(pagina.origem))
    dpi = _dpi_da_rotulada(pagina.origem, img)
    img = img.convert("L")
    if _reamostra(pagina, dpi):
        return _em_1_bit(img, dpi, pagina.dpi), pagina.dpi, pagina.dpi
    return np.asarray(img, dtype=np.uint8), dpi, dpi


def imagem_nitida(pagina: Pagina) -> Tuple[np.ndarray, int]:
    """A página no maior pixel que há, a que a auditoria vê: o Dvoretsky limpo (o N0, a 300 dpi, na
    mesma grade dos níveis, que não giram) e a rotulada como foi digitalizada."""
    if pagina.tipo == "dvoretsky":
        from core import por_construcao as pc

        return pc.pagina_limpa(_pdf_do_dvoretsky()[int(pagina.origem) - 1]), pc.DPI
    img = Image.open(_imagem_da_rotulada(pagina.origem))
    return np.asarray(img.convert("L"), dtype=np.uint8), _dpi_da_rotulada(pagina.origem, img)


def verdade_da_pagina(pagina: Pagina) -> Tuple[List[Tuple[Tuple[float, float, float, float], str]], bool]:
    """A verdade em pedaços com caixa na grade da imagem, e se a conta é sem espaço (o `.box`)."""
    if pagina.tipo == "composta":
        from scripts.medidas import pares_de_confusao as pares

        _cinza, verdade = pares.compor(int(pagina.origem))
        k = pagina.dpi / pares.DPI
        return [(tuple(v * k for v in caixa), texto) for caixa, texto in verdade], False
    if pagina.tipo == "dvoretsky":
        from core import por_construcao as pc

        doc = _pdf_do_dvoretsky()
        v = pc.verdade_da_pagina(doc[int(pagina.origem) - 1])
        return [(ln.caixa, ln.texto) for ln in v.linhas], False
    from core.avaliacao_pagina import carregar_box

    original = Image.open(_imagem_da_rotulada(pagina.origem))
    dpi = _dpi_da_rotulada(pagina.origem, original)
    escala = pagina.dpi / dpi if _reamostra(pagina, dpi) else 1.0
    caixas = carregar_box(str(_caixa_da_rotulada(pagina.origem)), original.height)
    return [((b.x1 * escala, b.y1 * escala, b.x2 * escala, b.y2 * escala), b.char) for b in caixas], True


def verdade_por_linha(pedacos, linhas: Sequence[Linha]) -> Tuple[Dict[int, str], int]:
    """A verdade de cada linha de texto da projeção (pelo centro de cada pedaço), e os caracteres que
    caem fora de toda linha de texto (na figura, nas coordenadas, na margem), contados."""
    por_linha: Dict[int, List[Tuple[float, str]]] = {}
    fora = 0
    de_texto = [ln for ln in linhas if ln.de_texto]
    for (x0, y0, x1, y1), texto in pedacos:
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        dona = next((ln for ln in de_texto if ln.y0 <= cy < ln.y1
                     and ln.x0 - ln.altura <= cx < ln.x1 + ln.altura), None)
        if dona is None:
            fora += len(texto.strip())
            continue
        por_linha.setdefault(dona.n, []).append((x0, texto))
    return {n: " ".join(t for _x, t in sorted(por_linha[n])) for n in sorted(por_linha)}, fora


def verdade_nas_linhas(pedacos, linhas: Sequence[Linha]) -> Tuple[str, int]:
    """A verdade na ordem das linhas da projeção, e os caracteres fora de toda linha de texto."""
    por_linha, fora = verdade_por_linha(pedacos, linhas)
    return "\n".join(por_linha[n] for n in sorted(por_linha)), fora


# ----------------------------------------------------------------------
# As leituras: recompor, disputar, adjudicar
# ----------------------------------------------------------------------

def _espaco(texto: str) -> str:
    return " ".join(texto.split())


def _separadores(partes: Sequence[Tuple[bool, str]], referencia: Optional[str] = None) -> List[str]:
    """O que vai antes de cada parte da linha, `(colado, texto)` na ordem: nada antes da primeira com
    texto, um espaço entre ladrilhos (que se cortam no vão entre palavras) e nada antes do `colado` —
    salvo quando a `referencia`, a linha da outra sessão, que viu o vão inteiro, fica mais perto com
    um espaço ali. O ladrilho de B cortado à força não mostra o vão a quem o lê; o de A, mais largo,
    mostra."""
    seps: List[str] = []
    havia = False
    for colado, t in partes:
        seps.append(" " if (t and havia and not colado) else "")
        havia = havia or bool(t)
    if referencia is None:
        return seps
    from rapidfuzz.distance import Levenshtein

    ref = _espaco(referencia)
    textos = [t for _c, t in partes]
    havia_antes = [any(textos[:i]) for i in range(len(partes))]
    for i in reversed(range(len(partes))):
        colado, t = partes[i]
        if not (colado and t and havia_antes[i]):
            continue
        sem = _espaco("".join(s + x for s, x in zip(seps, textos)))
        seps[i] = " "
        com = _espaco("".join(s + x for s, x in zip(seps, textos)))
        if Levenshtein.distance(com, ref) >= Levenshtein.distance(sem, ref):
            seps[i] = ""
    return seps


def recompor(leituras: Dict[str, str], lados: Sequence[Ladrilho],
             referencia: Optional[Dict[int, str]] = None) -> Dict[int, str]:
    """As linhas a partir das leituras dos ladrilhos, pela posição (o embaralhado volta à ordem), com os
    separadores de `_separadores`; a `referencia` (as linhas de A) decide o espaço na junção colada."""
    por_linha: Dict[int, List[Ladrilho]] = {}
    for la in lados:
        por_linha.setdefault(la.linha, []).append(la)
    linhas = {}
    for n, lista in por_linha.items():
        lista = sorted(lista, key=lambda la: la.x0)
        partes = [(la.colado, _espaco(leituras.get(la.id, ""))) for la in lista]
        seps = _separadores(partes, referencia.get(n) if referencia is not None else None)
        linhas[n] = _espaco("".join(s + t for s, (_c, t) in zip(seps, partes)))
    return linhas


def _mapa(b: str, a: str) -> List[int]:
    """Para cada posição de `b` (0..len(b)), a posição correspondente em `a`, pelo alinhamento."""
    from rapidfuzz.distance import Levenshtein

    mapa = [0] * (len(b) + 1)
    for op in Levenshtein.opcodes(b, a):
        for i in range(op.src_start, op.src_end + 1):
            if op.tag in ("equal",):
                mapa[i] = op.dest_start + (i - op.src_start)
            elif op.tag == "replace":
                largura = max(1, op.src_end - op.src_start)
                mapa[i] = op.dest_start + round((i - op.src_start) * (op.dest_end - op.dest_start) / largura)
            elif op.tag == "delete":
                mapa[i] = op.dest_start
            else:  # insert: o que se inseriu fica com o ladrilho da esquerda
                mapa[i] = op.dest_end if i == op.src_start else mapa[i]
    return mapa


def trechos_de_b(leituras_b: Dict[str, str], lados_b: Sequence[Ladrilho],
                 referencia: Optional[Dict[int, str]] = None) -> Dict[int, List[Tuple[str, int, int]]]:
    """Por linha, cada ladrilho de B com o intervalo dele na linha recomposta (a mesma de `recompor`,
    com a mesma `referencia`)."""
    saida: Dict[int, List[Tuple[str, int, int]]] = {}
    por_linha: Dict[int, List[Ladrilho]] = {}
    for la in lados_b:
        por_linha.setdefault(la.linha, []).append(la)
    for n, lista in por_linha.items():
        lista = sorted(lista, key=lambda x: x.x0)
        partes = [(la.colado, _espaco(leituras_b.get(la.id, ""))) for la in lista]
        seps = _separadores(partes, referencia.get(n) if referencia is not None else None)
        pos = 0
        trechos = []
        for la, sep, (_c, t) in zip(lista, seps, partes):
            pos += len(sep)
            trechos.append((la.id, pos, pos + len(t)))
            pos += len(t)
        saida[n] = trechos
    return saida


def disputas(linhas_a: Dict[int, str], leituras_b: Dict[str, str], lados_b: Sequence[Ladrilho],
             semente: int) -> Tuple[List[dict], dict]:
    """Os ladrilhos de B em que a leitura de A difere, com as duas leituras em ordem sorteada.

    A leitura de A de um ladrilho é o trecho da linha de A que o alinhamento por caractere põe sob
    ele. Nada diz qual leitura é de quem. Devolve também o acordo bruto, por caractere. O espaço na
    junção colada de B é o de A (`_separadores`): B não viu esse vão, e ele conta como acordo.
    """
    from rapidfuzz.distance import Levenshtein

    rng = random.Random(semente)
    linhas_b = recompor(leituras_b, lados_b, linhas_a)
    saida: List[dict] = []
    caracteres = discordantes = 0
    for n, trechos in sorted(trechos_de_b(leituras_b, lados_b, linhas_a).items()):
        b = linhas_b.get(n, "")
        a = _espaco(linhas_a.get(n, ""))
        caracteres += max(len(a), len(b))
        discordantes += Levenshtein.distance(b, a)
        mapa = _mapa(b, a)
        for k, (rotulo, s, e) in enumerate(trechos):
            inicio = mapa[s]
            fim = mapa[e] if k + 1 < len(trechos) else len(a)
            if k == 0:
                inicio = 0
            trecho_a = a[inicio:fim].strip()
            trecho_b = b[s:e].strip()
            if trecho_a == trecho_b:
                continue
            leituras = [trecho_b, trecho_a]
            rng.shuffle(leituras)
            saida.append({"id": f"D{len(saida) + 1:03d}", "ladrilho": rotulo, "linha": n, "leituras": leituras})
    acordo = {"caracteres": caracteres, "discordantes": discordantes,
              "por_mil": round(1000 * discordantes / caracteres, 2) if caracteres else None,
              "ladrilhos_em_disputa": len(saida), "ladrilhos": len(lados_b)}
    return saida, acordo


def finais(leituras_b: Dict[str, str], lados_b: Sequence[Ladrilho], disputas_: Sequence[dict],
           decisoes: Dict[str, str]) -> Dict[str, str]:
    """A leitura final de cada ladrilho de B: a comum, onde A e B concordam; a da adjudicação, onde não
    (a falta de decisão vira `⟦?⟧`)."""
    saida = {la.id: _espaco(leituras_b.get(la.id, "")) for la in lados_b}
    for d in disputas_:
        saida[d["ladrilho"]] = _espaco(decisoes.get(d["id"], "⟦?⟧"))
    return saida


def adjudicada(leituras_b: Dict[str, str], lados_b: Sequence[Ladrilho], disputas_: Sequence[dict],
               decisoes: Dict[str, str], referencia: Optional[Dict[int, str]] = None) -> Dict[int, str]:
    """A transcrição final, linha a linha (`finais` recompostos, a junção colada pela `referencia`)."""
    return recompor(finais(leituras_b, lados_b, disputas_, decisoes), lados_b, referencia)


# ----------------------------------------------------------------------
# A conta contra a verdade (L-22)
# ----------------------------------------------------------------------

FAMILIAS = ("letra", "algarismo", "figurina", "sinal", "pontuação", "caixa", "espaço")


def familia(c: str, outro: Optional[str] = None) -> str:
    """A família da L-22: a de `pc.classe_do_caractere`, com o "símbolo" chamado sinal e a troca de
    caixa (a mesma letra, outra caixa) à parte."""
    from core.por_construcao import classe_do_caractere

    if outro is not None and c.isalpha() and outro.isalpha() and c != outro and c.lower() == outro.lower():
        return "caixa"
    if c in _SINAIS:   # o `Δ` da ideia é letra grega para o Python, e sinal no livro
        return "sinal"
    classe = classe_do_caractere(c)
    return "sinal" if classe == "símbolo" else classe


#: As equivalências da conta (§4.6d (c)): grafias de um mesmo sinal, que se juntam nos dois lados depois
#: da tipografia (`†` já virou `+`, o traço já virou `-`) e antes da conta; a transcrição não as troca.
EQUIVALENCIAS: Tuple[Tuple[str, str], ...] = (
    ("△", "Δ"), ("✝", "+"), ("O-O-O", "0-0-0"), ("O-O", "0-0"),
    ("+/=", "⩲"), ("=/+", "⩱"), ("+/-", "±"), ("-/+", "∓"),
    # A figurina numa cor só: a impressa cheia se escreve com o código da branca.
    ("♚", "♔"), ("♛", "♕"), ("♜", "♖"), ("♝", "♗"), ("♞", "♘"), ("♟", "♙"),
)
#: A convenção de rótulo que escreve a figurina com a letra da peça: nas páginas dela (`figurina_como_letra`),
#: a conta junta as duas nos dois lados, depois das equivalências.
FIGURINA_PARA_LETRA = str.maketrans({"♔": "K", "♕": "Q", "♖": "R", "♗": "B", "♘": "N", "♙": "P"})


def figurina_como_letra(pagina: Pagina, pedacos) -> bool:
    """Se a verdade da página escreve a figurina impressa com a letra da peça: a rotulada cujo `.box`
    não tem figurina nenhuma (na Kasparov p14, a impressão tem a notação em figurina e o `.box`, em
    `K Q R B N`). É convenção do rótulo, não erro de leitura de ninguém, e a conta a desfaz nos dois
    lados."""
    return pagina.tipo == "rotulada" and not any(c in "♔♕♖♗♘♙♚♛♜♝♞♟" for _cx, t in pedacos for c in t)


def normalizar(texto: str, sem_espaco: bool, como_letra: bool = False) -> str:
    from core.ocr_ab import normalizar_tipografia

    t = _RE_MARCA.sub(_NAO_LIDO, normalizar_tipografia(texto))
    for de, para in EQUIVALENCIAS:
        t = t.replace(de, para)
    if como_letra:
        t = t.translate(FIGURINA_PARA_LETRA)
    return "".join(t.split()) if sem_espaco else _espaco(t)


def contar(verdade: str, transcricao: str, sem_espaco: bool = False, como_letra: bool = False) -> dict:
    """A discordância por caractere: a distância de edição ÷ os caracteres da verdade, por família.

    A marca de dúvida nunca casa com a verdade: conta como discordância (L-22).
    """
    from rapidfuzz.distance import Levenshtein

    ref = normalizar(verdade, sem_espaco, como_letra)
    hip = normalizar(transcricao, sem_espaco, como_letra)
    por_familia = {f: {"caracteres": 0, "erros": 0} for f in FAMILIAS}
    for c in ref:
        por_familia[familia(c)]["caracteres"] += 1
        if c.isalpha():
            por_familia["caixa"]["caracteres"] += 1
    pares: Dict[str, int] = {}
    marcas = hip.count(_NAO_LIDO)
    for op in Levenshtein.editops(ref, hip):
        if op.tag == "replace":
            certo, lido = ref[op.src_pos], hip[op.dest_pos]
            f = familia(certo, lido)
        elif op.tag == "delete":
            certo, lido = ref[op.src_pos], ""
            f = familia(certo)
        else:
            certo, lido = "", hip[op.dest_pos]
            f = familia(lido)
        por_familia[f]["erros"] += 1
        chave = f"{certo}→{lido}"
        pares[chave] = pares.get(chave, 0) + 1
    erros = sum(v["erros"] for v in por_familia.values())
    return {"caracteres": len(ref), "erros": erros,
            "por_mil": round(1000 * erros / len(ref), 3) if ref else None,
            "marcas": marcas, "por_familia": por_familia,
            "pares": dict(sorted(pares.items(), key=lambda kv: -kv[1]))}


# ----------------------------------------------------------------------
# A auditoria cega da verdade conhecida (a decisão do usuário de 2026-12-08)
# ----------------------------------------------------------------------

def comparacao_por_ladrilho(lados_b: Sequence[Ladrilho], finais_: Dict[str, str], verdade: Dict[int, str],
                            sem_espaco: bool, referencia: Optional[Dict[int, str]] = None,
                            como_letra: bool = False) -> List[dict]:
    """Para cada ladrilho de B: a leitura final normalizada (`lida`), o trecho da verdade normalizada da
    linha que o alinhamento por caractere põe sob ele (`verdade`) e o intervalo desse trecho na linha
    (`ini`, `fim`), sem os espaços das pontas."""
    por_linha: Dict[int, List[Ladrilho]] = {}
    for la in lados_b:
        por_linha.setdefault(la.linha, []).append(la)
    saida: List[dict] = []
    for n, lista in sorted(por_linha.items()):
        lista = sorted(lista, key=lambda la: la.x0)
        partes = [(la.colado, _espaco(finais_.get(la.id, ""))) for la in lista]
        seps = _separadores(partes, referencia.get(n) if referencia is not None else None)
        hip, trechos = "", []
        for la, sep, (_c, t) in zip(lista, seps, partes):
            t = normalizar(t, sem_espaco, como_letra)
            if t and hip and sep and not sem_espaco:
                hip += " "
            trechos.append((la, len(hip), len(hip) + len(t)))
            hip += t
        ref = normalizar(verdade.get(n, ""), sem_espaco, como_letra)
        mapa = _mapa(hip, ref)
        for k, (la, s, e) in enumerate(trechos):
            ini = 0 if k == 0 else mapa[s]
            fim = len(ref) if k == len(trechos) - 1 else max(ini, mapa[e])
            while ini < fim and ref[ini] == " ":
                ini += 1
            while fim > ini and ref[fim - 1] == " ":
                fim -= 1
            saida.append({"linha": n, "ladrilho": la.id, "lida": hip[s:e], "verdade": ref[ini:fim],
                          "ini": ini, "fim": fim})
    return saida


def plantar(texto: str, rng: random.Random, sem_espaco: bool, como_letra: bool = False) -> Optional[str]:
    """O texto com uma confusão de `CONFUSOES_PLANTADAS`, sorteada entre as que cabem nele e que a
    normalização da conta não desfaz; `None` se nenhuma serve."""
    opcoes = [(de, para) for de, para in CONFUSOES_PLANTADAS if de in texto]
    rng.shuffle(opcoes)
    for de, para in opcoes:
        p = rng.choice([m.start() for m in re.finditer(re.escape(de), texto)])
        novo = texto[:p] + para + texto[p + len(de):]
        if novo.strip() and normalizar(novo, sem_espaco, como_letra) != normalizar(texto, sem_espaco, como_letra):
            return novo
    return None


def casos_da_auditoria(comparacao: Sequence[dict], sem_espaco: bool, semente: int,
                       como_letra: bool = False) -> Tuple[List[dict], dict]:
    """Os casos da auditoria cega e a chave deles.

    Caso **real**: o ladrilho em que a transcrição adjudicada difere da verdade, sem marca de dúvida
    (a marca conta sempre). **Canário**: um ladrilho em que as duas concordam, com uma das leituras
    trocada por uma confusão plantada — no mínimo `CANARIOS_POR_PAGINA`, e no mínimo tantos quanto os
    reais. Os casos vão misturados, em ordem sorteada, cada um com as duas leituras em ordem sorteada:
    nada neles diz qual é a transcrição, qual é a verdade nem qual é o canário (`casos` só tem o id e
    as leituras; o resto fica na `chave`, que a sessão nunca vê).
    """
    rng = random.Random(semente)
    reais = [c for c in comparacao if c["lida"] != c["verdade"] and _NAO_LIDO not in c["lida"]]
    iguais = [c for c in comparacao if c["lida"] == c["verdade"] and len(c["lida"].strip()) >= 3]
    quantos = max(CANARIOS_POR_PAGINA, len(reais))
    itens = [("real", c, [c["lida"], c["verdade"]]) for c in reais]
    canarios = 0
    for c in rng.sample(iguais, len(iguais)):
        if canarios >= quantos:
            break
        plantada = plantar(c["lida"], rng, sem_espaco, como_letra)
        if plantada is not None:
            itens.append(("canario", c, [c["lida"], plantada]))
            canarios += 1
    rng.shuffle(itens)
    casos: List[dict] = []
    chave: Dict[str, dict] = {}
    for i, (tipo, c, leituras) in enumerate(itens):
        ordem = [0, 1]
        rng.shuffle(ordem)
        id_ = f"V{i + 1:03d}"
        casos.append({"id": id_, "leituras": [leituras[j] for j in ordem]})
        # A posição (1 ou 2) da leitura que é a transcrição, no real, ou a do impresso, no canário.
        chave[id_] = {"tipo": tipo, "ladrilho": c["ladrilho"], "linha": c["linha"],
                      "marcada": ordem.index(0) + 1}
    return casos, chave


def escolha(resposta) -> Optional[int]:
    """A leitura que a sessão da auditoria escolheu (1 ou 2); qualquer outra resposta é nenhuma."""
    r = str(resposta if resposta is not None else "").strip().strip('"').strip()
    return int(r) if r in ("1", "2") else None


def aplicar_auditoria(comparacao: Sequence[dict], verdade: Dict[int, str], chave: Dict[str, dict],
                      decisoes: Dict[str, str], sem_espaco: bool, como_letra: bool = False) -> Tuple[str, dict]:
    """A verdade auditada e o resumo da auditoria.

    O **portão**: a sessão que erra um canário (escolhe o plantado, ou nenhuma) não atribui nada. Com
    ele aberto, o caso real em que ela escolhe a leitura da transcrição é **atribuído à verdade**: a
    verdade normalizada daquele ladrilho vira a leitura da transcrição. Escolhida a verdade, ou
    nenhuma, a discordância fica.
    """
    canarios = [i for i, k in chave.items() if k["tipo"] == "canario"]
    certos = sum(1 for i in canarios if escolha(decisoes.get(i)) == chave[i]["marcada"])
    portao = bool(canarios) and certos == len(canarios)
    atribuidos = {k["ladrilho"] for i, k in chave.items()
                  if portao and k["tipo"] == "real" and escolha(decisoes.get(i)) == k["marcada"]}
    linhas = {n: normalizar(t, sem_espaco, como_letra) for n, t in verdade.items()}
    # Do fim para o começo da linha, pela ordem dos ladrilhos: o pedaço que falta inteiro na verdade tem o
    # mesmo `ini` do seguinte, e ordenar só por `ini` o punha depois dele (12 erros da conta na Kasparov p33).
    for c in reversed([c for c in comparacao if c["ladrilho"] in atribuidos]):
        ref = linhas.get(c["linha"], "")
        linhas[c["linha"]] = ref[:c["ini"]] + c["lida"] + ref[c["fim"]:]
    corrigida = "\n".join(linhas[n] for n in sorted(linhas))
    reais = [i for i, k in chave.items() if k["tipo"] == "real"]
    escolhas = {i: escolha(decisoes.get(i)) for i in reais}
    resumo = {"casos": len(reais), "canarios": len(canarios), "canarios_certos": certos, "portao": portao,
              "escolheu_a_verdade": sum(1 for i in reais if escolhas[i] not in (None, chave[i]["marcada"])),
              "nenhuma": sum(1 for i in reais if escolhas[i] is None),
              "atribuidos_a_verdade": len(atribuidos)}
    return corrigida, resumo


# ----------------------------------------------------------------------
# A linha de comando
# ----------------------------------------------------------------------

def _gravar(caminho: Path, dado) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dado, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def _ler(caminho: Path):
    return json.loads(caminho.read_text(encoding="utf-8"))


def escalas(dpi_original: float, dpi_da_grade: float) -> Tuple[float, float]:
    """As escalas de A e de B sobre a grade da imagem: 4× e 8× o pixel original, até 600 e 1.200 dpi."""
    return (min(AMPLIACAO_A * dpi_original, DPI_MAXIMO_A) / dpi_da_grade,
            min(AMPLIACAO_B * dpi_original, DPI_MAXIMO_B) / dpi_da_grade)


def faixas(pagina: Pagina, pasta: Path, semente: int) -> dict:
    """Grava as folhas de A, de B e da releitura, e a geometria; devolve o resumo."""
    cinza, dpi_da_grade, dpi_original = imagem_da_pagina(pagina)
    cinza = sem_moldura(cinza)
    tinta = tinta_da_pagina(cinza)
    linhas = linhas_da_pagina(tinta)
    if pagina.tipo == "livro":
        from scripts.medidas import pagina_do_livro as livro

        linhas = livro.acertar_linhas(tinta, linhas)
    escala_a, escala_b = escalas(dpi_original, dpi_da_grade)
    lados_a, lados_b = ladrilhos(tinta, linhas, escala_a, escala_b, semente)
    por_n = {ln.n: ln for ln in linhas}
    resumo = {"pagina": asdict(pagina), "dpi_da_grade": dpi_da_grade, "dpi_original": dpi_original,
              "escalas": {"A": escala_a, "B": escala_b}, "semente": semente,
              "linhas": [asdict(ln) for ln in linhas], "A": [asdict(x) for x in lados_a],
              "B": [asdict(x) for x in lados_b], "folhas": {"A": [], "B": [], "A8": {}}}
    for nome, lados, escala, ordem in (("A", lados_a, escala_a, False), ("B", lados_b, escala_b, True)):
        lista = list(lados)
        if ordem:
            random.Random(semente + 1).shuffle(lista)
        imagens = [(la.id, recorte(cinza, por_n[la.linha], la.x0, la.x1, escala)) for la in lista]
        for k, (folha, rotulos) in enumerate(folhas(imagens)):
            arquivo = pasta / nome / f"{nome}_{k + 1:02d}.png"
            arquivo.parent.mkdir(parents=True, exist_ok=True)
            folha.save(arquivo)
            resumo["folhas"][nome].append({"arquivo": f"{nome}/{arquivo.name}", "rotulos": rotulos})
    for ln in linhas:
        if not ln.de_texto:
            continue
        da_linha = sorted((la for la in lados_b if la.linha == ln.n), key=lambda la: la.x0)
        imagens = [(f"L{ln.n:03d}-{k + 1}", recorte(cinza, ln, la.x0, la.x1, escala_b))
                   for k, la in enumerate(da_linha)]
        arquivos = []
        for k, (folha, _rotulos) in enumerate(folhas(imagens)):
            arquivo = pasta / "A8" / f"L{ln.n:03d}_{k + 1}.png"
            arquivo.parent.mkdir(parents=True, exist_ok=True)
            folha.save(arquivo)
            arquivos.append(f"A8/{arquivo.name}")
        resumo["folhas"]["A8"][f"L{ln.n:03d}"] = arquivos
    _gravar(pasta / "ladrilhos.json", resumo)
    return resumo


def _lados(resumo: dict, nome: str) -> List[Ladrilho]:
    return [Ladrilho(**x) for x in resumo[nome]]


def _linhas_de_a(pasta: Path, resumo: dict) -> Dict[int, str]:
    linhas = recompor(_ler(pasta / "A.json"), _lados(resumo, "A"))
    if (pasta / "A8.json").exists():
        for rotulo, texto in _ler(pasta / "A8.json").items():
            linhas[int(rotulo.lstrip("L"))] = _espaco(texto)
    return linhas


def pede_releitura(texto: str) -> bool:
    """Se a linha tem figurina ou sinal (o `!` e o `?` do NAG também): a §4.6d (e) os relê a 8×."""
    return any(c in "!?" or familia(c) in ("figurina", "sinal") for c in texto)


def releitura(pasta: Path) -> Dict[str, List[str]]:
    """As linhas em que A ou B leu figurina ou sinal, com as folhas de `A8/` de cada uma
    (`releitura.json`): A as relê inteiras a 8×, e a releitura (`A8.json`) toma o lugar da linha."""
    resumo = _ler(pasta / "ladrilhos.json")
    linhas_a = recompor(_ler(pasta / "A.json"), _lados(resumo, "A"))
    linhas_b = recompor(_ler(pasta / "B.json"), _lados(resumo, "B"))
    saida = {rotulo: arquivos for rotulo, arquivos in resumo["folhas"]["A8"].items()
             if pede_releitura(linhas_a.get(int(rotulo.lstrip("L")), ""))
             or pede_releitura(linhas_b.get(int(rotulo.lstrip("L")), ""))}
    _gravar(pasta / "releitura.json", saida)
    return saida


def _contestar(pagina: Pagina, resumo: dict, leituras_b: Dict[str, str], lista: List[dict]) -> int:
    """Acrescenta às disputas os ladrilhos em que A e B concordam e a camada do PDF lê outra coisa (M-87)."""
    from scripts.medidas import pagina_do_livro as livro

    caracteres = livro.caracteres_da_camada(pagina.origem, int(pagina.nivel))
    if not caracteres:
        return 0
    por_n = {x["n"]: x for x in resumo["linhas"]}
    por_id = {la.id: la for la in _lados(resumo, "B")}
    camada = {r: livro.camada_no_ladrilho(caracteres, por_n[la.linha]["y0"], por_n[la.linha]["y1"], la.x0, la.x1)
              for r, la in por_id.items()}
    lidos = {r: _espaco(leituras_b.get(r, "")) for r in por_id}
    novos = livro.contestados(lidos, camada, [d["ladrilho"] for d in lista], lambda t: normalizar(t, True))
    rng = random.Random(resumo["semente"] + 3)
    for rotulo, outra in novos:
        leituras = [lidos[rotulo], outra]
        rng.shuffle(leituras)
        lista.append({"id": f"D{len(lista) + 1:03d}", "ladrilho": rotulo, "linha": por_id[rotulo].linha,
                      "leituras": leituras})
    return len(novos)


def gravar_disputas(pasta: Path) -> dict:
    resumo = _ler(pasta / "ladrilhos.json")
    pagina = Pagina(**resumo["pagina"])
    lados_b = _lados(resumo, "B")
    leituras_b = _ler(pasta / "B.json")
    lista, acordo = disputas(_linhas_de_a(pasta, resumo), leituras_b, lados_b, resumo["semente"] + 2)
    if pagina.tipo == "livro":
        acordo["contestados_pela_camada"] = _contestar(pagina, resumo, leituras_b, lista)
    cinza, _g, _o = imagem_da_pagina(pagina)
    por_n = {x["n"]: Linha(**x) for x in resumo["linhas"]}
    por_id = {la.id: la for la in lados_b}
    for d in lista:
        la = por_id[d["ladrilho"]]
        folha, _r = folhas([(d["id"], recorte(cinza, por_n[la.linha], la.x0, la.x1, resumo["escalas"]["B"]))])[0]
        (pasta / "disputas").mkdir(parents=True, exist_ok=True)
        folha.save(pasta / "disputas" / f"{d['id']}.png")
    _gravar(pasta / "disputas.json", [{"id": d["id"], "imagem": f"disputas/{d['id']}.png",
                                       "leituras": d["leituras"]} for d in lista])
    _gravar(pasta / "disputas_ladrilhos.json", {d["id"]: d["ladrilho"] for d in lista})
    _gravar(pasta / "acordo.json", acordo)
    return acordo


def _finais_da_pasta(pasta: Path, resumo: dict) -> Dict[str, str]:
    """As leituras finais dos ladrilhos de B: as de B com as decisões da adjudicação (`C.json`)."""
    lados_b = _lados(resumo, "B")
    lista = _ler(pasta / "disputas.json") if (pasta / "disputas.json").exists() else []
    ladrilho_de = _ler(pasta / "disputas_ladrilhos.json") if lista else {}
    disp = [{"id": d["id"], "ladrilho": ladrilho_de[d["id"]]} for d in lista]
    decisoes = _ler(pasta / "C.json") if (pasta / "C.json").exists() else {}
    return finais(_ler(pasta / "B.json"), lados_b, disp, decisoes)


def _juncoes(pasta: Path, resumo: dict, leituras: Dict[str, str]) -> int:
    """Põe em `leituras` o texto dos pares de ladrilhos vizinhos que uma sessão leu inteiros (`J.json`), e grava o que
    falta ler: `juncoes.json`, com o recorte dos dois lados do corte. Devolve quantos faltam."""
    from scripts.medidas import pagina_do_livro as livro

    cinza = imagem_da_pagina(Pagina(**resumo["pagina"]))[0]
    pares = livro.juncoes_em_duvida(tinta_da_pagina(sem_moldura(cinza)), resumo["linhas"], _lados(resumo, "A"),
                                    _lados(resumo, "B"), leituras, _linhas_de_a(pasta, resumo))
    decisoes = livro.carregar_json(pasta / "J.json", {})
    por_n = {x["n"]: Linha(**x) for x in resumo["linhas"]}
    faltam = []
    for k, (a, b) in enumerate(pares):
        rotulo = f"J{k + 1:03d}"
        if rotulo not in decisoes:
            imagem = folhas([(rotulo, recorte(cinza, por_n[a.linha], a.x0, b.x1, resumo["escalas"]["B"]))])[0][0]
            (pasta / "juncoes").mkdir(exist_ok=True)
            imagem.save(pasta / "juncoes" / f"{rotulo}.png")
            faltam.append({"id": rotulo, "imagem": f"juncoes/{rotulo}.png",
                           "leituras": [f"{leituras[a.id]} {leituras[b.id]}", leituras[a.id] + leituras[b.id]]})
        else:
            leituras[a.id], leituras[b.id] = _espaco(decisoes[rotulo]), ""
    _gravar(pasta / "juncoes.json", faltam)
    return len(faltam)


def gravar_referencia(pasta: Path) -> dict:
    """A transcrição adjudicada da página do livro em parágrafos (`referencia.txt`), as dúvidas de hífen que
    faltam decidir (`hifens.json`; as respostas em `H.json`) e as marcas por família. Não grava a referência
    com dúvida de hífen ou de junção aberta nem com marca acima do teto da M-87."""
    from scripts.medidas import pagina_do_livro as livro
    from scripts.medidas import sorteio_do_real as so

    resumo = _ler(pasta / "ladrilhos.json")
    pagina = Pagina(**resumo["pagina"])
    if pagina.tipo != "livro":
        raise SystemExit(f"{pasta.name}: só a página do livro vira referência")
    if _ler(pasta / "disputas.json") and not (pasta / "C.json").exists():
        raise SystemExit(f"{pasta.name}: falta a adjudicação (C.json)")
    leituras = _finais_da_pasta(pasta, resumo)
    juncoes = _juncoes(pasta, resumo, leituras)
    linhas = recompor(leituras, _lados(resumo, "B"), _linhas_de_a(pasta, resumo))
    com_texto: Dict[int, List[Ladrilho]] = {}
    for la in _lados(resumo, "B"):
        if leituras[la.id]:
            com_texto.setdefault(la.linha, []).append(la)
    # O cisco na margem alarga a linha; o parágrafo se decide pela extensão do que tem texto.
    geometria = [dict(ln, x0=min(la.x0 for la in com_texto[ln["n"]]), x1=max(la.x1 for la in com_texto[ln["n"]]))
                 if ln["n"] in com_texto else ln for ln in resumo["linhas"]]
    idioma = next(o["idioma"] for o in so.carregar()["obras"] if o["id"] == pagina.origem)
    texto, duvidas = livro.compor(geometria, linhas, livro.do_idioma(idioma),
                                  livro.carregar_json(pasta / "H.json", {}))
    _gravar(pasta / "hifens.json", [{"id": d["id"], "linhas": [linhas[d["de"]], linhas[d["ate"]]]} for d in duvidas])
    marcas = _RE_MARCA.findall(texto)
    caracteres = len(_RE_MARCA.sub("?", texto).replace("\n", ""))
    r = {"caracteres": caracteres, "marcas": len(marcas), "hifens_em_duvida": len(duvidas),
         "juncoes_em_duvida": juncoes,
         "gravada": not duvidas and not juncoes and len(marcas) <= livro.MAXIMO_DE_MARCAS * caracteres}
    if r["gravada"]:
        (pasta / "referencia.txt").write_text(texto, encoding="utf-8", newline="\n")
        r["sha256"] = livro.sha256(pasta / "referencia.txt")
    _gravar(pasta / "referencia.json", r)
    return r


def _comparacao_da_pasta(pasta: Path, resumo: dict) -> Tuple[List[dict], Dict[int, str], bool, bool]:
    """A comparação por ladrilho, a verdade por linha, se a conta é sem espaço e se é com a figurina
    como letra."""
    pagina = Pagina(**resumo["pagina"])
    linhas = [Linha(**x) for x in resumo["linhas"]]
    pedacos, sem_espaco = verdade_da_pagina(pagina)
    como_letra = figurina_como_letra(pagina, pedacos)
    verdade, _fora = verdade_por_linha(pedacos, linhas)
    comparacao = comparacao_por_ladrilho(_lados(resumo, "B"), _finais_da_pasta(pasta, resumo), verdade,
                                         sem_espaco, _linhas_de_a(pasta, resumo), como_letra)
    return comparacao, verdade, sem_espaco, como_letra


def gravar_auditoria(pasta: Path) -> dict:
    """A folha da auditoria cega: a imagem nítida de cada caso (`auditoria/`), os casos com as duas
    leituras sem a autoria (`auditoria.json`) e a chave (`auditoria_chave.json`), que só a conta lê."""
    resumo = _ler(pasta / "ladrilhos.json")
    pagina = Pagina(**resumo["pagina"])
    comparacao, _verdade, sem_espaco, como_letra = _comparacao_da_pasta(pasta, resumo)
    casos, chave = casos_da_auditoria(comparacao, sem_espaco, resumo["semente"] + 3, como_letra)
    nitida, dpi_nitido = imagem_nitida(pagina)
    k = dpi_nitido / resumo["dpi_da_grade"]
    por_n = {x["n"]: Linha(**x) for x in resumo["linhas"]}
    por_id = {la.id: la for la in _lados(resumo, "B")}
    (pasta / "auditoria").mkdir(parents=True, exist_ok=True)
    for caso in casos:
        la = por_id[chave[caso["id"]]["ladrilho"]]
        ln = por_n[la.linha]
        grande = Linha(ln.n, int(ln.y0 * k), int(np.ceil(ln.y1 * k)), int(ln.x0 * k), int(np.ceil(ln.x1 * k)))
        x0, x1 = int(la.x0 * k), int(np.ceil(la.x1 * k))
        escala = min(float(AMPLIACAO_DA_AUDITORIA), DPI_MAXIMO_B / dpi_nitido,
                     LARGURA_DA_FOLHA / max(1.0, 1.3 * (x1 - x0)))
        folha, _r = folhas([(caso["id"], recorte(nitida, grande, x0, x1, escala))])[0]
        folha.save(pasta / "auditoria" / f"{caso['id']}.png")
        caso["imagem"] = f"auditoria/{caso['id']}.png"
    _gravar(pasta / "auditoria.json", {"sem_espaco": sem_espaco, "figurina_como_letra": como_letra, "casos": casos})
    _gravar(pasta / "auditoria_chave.json", chave)
    return {"casos": sum(1 for x in chave.values() if x["tipo"] == "real"),
            "canarios": sum(1 for x in chave.values() if x["tipo"] == "canario"), "sem_espaco": sem_espaco}


def validar(pasta: Path) -> dict:
    resumo = _ler(pasta / "ladrilhos.json")
    pagina = Pagina(**resumo["pagina"])
    linhas = [Linha(**x) for x in resumo["linhas"]]
    lados_a, lados_b = _lados(resumo, "A"), _lados(resumo, "B")
    leituras_b = _ler(pasta / "B.json")
    linhas_a = _linhas_de_a(pasta, resumo)
    pedacos, sem_espaco = verdade_da_pagina(pagina)
    como_letra = figurina_como_letra(pagina, pedacos)
    verdade, fora = verdade_nas_linhas(pedacos, linhas)

    def texto(por_linha: Dict[int, str]) -> str:
        return "\n".join(por_linha.get(ln.n, "") for ln in linhas if ln.de_texto)

    def conta(ref: str, hip: str) -> dict:
        return contar(ref, hip, sem_espaco, como_letra)

    medida = {"pagina": pagina.nome, "caracteres_fora_das_linhas": fora,
              "linhas_de_texto": sum(ln.de_texto for ln in linhas),
              "A": conta(verdade, texto(linhas_a)),
              "A_sem_releitura": conta(verdade, texto(recompor(_ler(pasta / "A.json"), lados_a))),
              "B": conta(verdade, texto(recompor(leituras_b, lados_b, linhas_a))),
              "sem_espaco": sem_espaco, "figurina_como_letra": como_letra}
    if (pasta / "C.json").exists():
        transcricao = texto(recompor(_finais_da_pasta(pasta, resumo), lados_b, linhas_a))
        medida["adjudicada"] = conta(verdade, transcricao)
        if (pasta / "D.json").exists() and (pasta / "auditoria_chave.json").exists():
            comparacao, por_linha, _s, _c = _comparacao_da_pasta(pasta, resumo)
            corrigida, auditoria = aplicar_auditoria(comparacao, por_linha, _ler(pasta / "auditoria_chave.json"),
                                                     _ler(pasta / "D.json"), sem_espaco, como_letra)
            # O que a auditoria tirou da verdade, por família e por par (o `.box` errado, listado à parte).
            auditoria["atribuido"] = conta(verdade, corrigida)
            medida["auditoria"] = auditoria
            medida["auditada"] = conta(corrigida, transcricao)
    if (pasta / "acordo.json").exists():
        medida["acordo_bruto"] = _ler(pasta / "acordo.json")
    _gravar(pasta / "medida.json", medida)
    return medida


# ----------------------------------------------------------------------
# A validação (L-22, passo 2 da ME-02c): as páginas
# ----------------------------------------------------------------------

def linhas_de_texto(spec: str) -> int:
    """As linhas de texto da página pela projeção (a regra do resorteio)."""
    cinza, _g, _o = imagem_da_pagina(Pagina.de(spec))
    return sum(ln.de_texto for ln in linhas_da_pagina(tinta_da_pagina(sem_moldura(cinza))))


def paginas_da_validacao(semente: int = 23, contar_linhas=linhas_de_texto,
                         por_familia=None) -> Tuple[List[str], List[str]]:
    """As leituras de página da validação, pelo sorteio escrito no registro da ME-02c, e as resorteadas.

    Fora as do piloto e as da primeira validação (`PAGINAS_DA_PRIMEIRA`): 10 do Dvoretsky, sorteadas no
    `dev` do por construção e repartidas em ciclo, pela ordem do sorteio, entre `NIVEIS_DA_VALIDACAO`;
    as rotuladas promovidas que sobram, até 6, cada uma duas vezes — reamostrada a 150 dpi em 1 bit e
    nítida (`:0`). A página com menos de `LINHAS_MINIMAS` linhas de texto (a rotulada, contada a 150
    dpi) dá lugar à seguinte do sorteio, e fica contada. Com `por_familia` (leitura → caracteres da
    verdade por família), a família abaixo de `N_POR_FAMILIA` nas leituras traz mais páginas do
    Dvoretsky, de 2 em 2, na ordem do sorteio, até `MAXIMO_DO_DVORETSKY`.
    """
    rng = random.Random(semente)
    conjunto = json.loads((RAIZ / "benchmarks" / "por_construcao" / "conjunto.json").read_text(encoding="utf-8"))
    do_piloto = {p.split(":")[1] for p in PAGINAS_DO_PILOTO} | PAGINAS_DA_PRIMEIRA
    dvoretsky: List[str] = []
    resorteadas: List[str] = []
    candidatas = [p for p in conjunto["dev"] if str(p) not in do_piloto]
    ordem = iter(rng.sample(candidatas, len(candidatas)))

    def mais(quantas: int) -> None:
        alvo = len(dvoretsky) + quantas
        for p in ordem:
            spec = f"dvoretsky:{p}:{NIVEIS_DA_VALIDACAO[len(dvoretsky) % len(NIVEIS_DA_VALIDACAO)]}"
            (dvoretsky if contar_linhas(spec) >= LINHAS_MINIMAS else resorteadas).append(spec)
            if len(dvoretsky) == alvo:
                return

    mais(10)
    rotuladas = [b for b in ROTULADAS_PROMOVIDAS if b not in do_piloto]
    tomadas: List[str] = []
    for b in rng.sample(rotuladas, len(rotuladas)):
        if len(tomadas) == MAXIMO_DE_ROTULADAS:
            break
        (tomadas if contar_linhas(f"rotulada:{b}:150") >= LINHAS_MINIMAS else resorteadas).append(b)
    duplas = [s for b in tomadas for s in (f"rotulada:{b}:150", f"rotulada:{b}:0")]
    vistas: Dict[str, Dict[str, int]] = {}
    while por_familia is not None and len(dvoretsky) < MAXIMO_DO_DVORETSKY:
        for s in dvoretsky + duplas:
            if s not in vistas:
                vistas[s] = por_familia(s)
        contagens = [vistas[s] for s in dvoretsky + duplas]
        if all(sum(c[f] for c in contagens) >= N_POR_FAMILIA for f in FAMILIAS):
            break
        antes = len(dvoretsky)
        mais(2)
        if len(dvoretsky) == antes:
            break
    return dvoretsky + duplas, resorteadas


def caracteres_por_familia(spec: str) -> Dict[str, int]:
    """Os caracteres da verdade da página nas linhas de texto, por família da L-22 (o espaço não conta
    na rotulada: o `.box` não o tem)."""
    pagina = Pagina.de(spec)
    cinza, _g, _o = imagem_da_pagina(pagina)
    linhas = linhas_da_pagina(tinta_da_pagina(sem_moldura(cinza)))
    pedacos, sem_espaco = verdade_da_pagina(pagina)
    verdade, _fora = verdade_nas_linhas(pedacos, linhas)
    conta = contar(verdade, verdade, sem_espaco, figurina_como_letra(pagina, pedacos))
    return {f: v["caracteres"] for f, v in conta["por_familia"].items()}


def construir_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--faixas", metavar="PAGINA",
                   help="dvoretsky:<página>:<nível>, rotulada:<.box>[:<dpi>], composta:<n> ou livro:<obra>:<página>: "
                        "grava as folhas")
    p.add_argument("--lote", default="piloto", help="a subpasta de pasta_do_real_ampliado() (padrão: piloto)")
    p.add_argument("--semente", type=int, default=23, help="o sorteio, o embaralhamento de B e a ordem das leituras")
    p.add_argument("--releitura", metavar="PASTA", help="<lote>/<página>: as linhas que A relê a 8×")
    p.add_argument("--disputas", metavar="PASTA", help="<lote>/<página>: as disputas entre A e B")
    p.add_argument("--auditoria", metavar="PASTA",
                   help="<lote>/<página>: a folha da auditoria cega da verdade, com os canários")
    p.add_argument("--validar", metavar="PASTA", help="<lote>/<página>: a conta contra a verdade conhecida")
    p.add_argument("--referencia", metavar="PASTA", help="<lote>/livro-<obra>-<página>: a referência em parágrafos")
    p.add_argument("--registrar", metavar="LOTE", help="o SHA-256 das referências do `dev` no manifesto")
    p.add_argument("--rodada", choices=("dev",), help="a leitura do programa nas páginas transcritas, e a conta")
    p.add_argument("--braco", choices=("producao", "recusado"), default="producao", help="o peso da --rodada")
    p.add_argument("--validacao", action="store_true",
                   help="o sorteio das páginas da validação da L-22 e os caracteres da verdade por família")
    p.add_argument("--sortear", action="store_true", help="o `dev` do real ampliado, pelas regras do manifesto")
    p.add_argument("--sortear-teste", action="store_true",
                   help="o `teste`, pelo sal: grava e imprime só a contagem e o HMAC da lista")
    return p


def main(argv: Optional[Iterable[str]] = None) -> int:
    args = construir_parser().parse_args(list(argv) if argv is not None else None)
    if args.faixas:
        pagina = Pagina.de(args.faixas)
        pasta = pasta_do_real_ampliado() / args.lote / pagina.nome
        r = faixas(pagina, pasta, args.semente)
        print(json.dumps({"pasta": str(pasta), "linhas": len(r["linhas"]),
                          "de_texto": sum(1 for x in r["linhas"] if not (x["figura"] or x["coordenada"])),
                          "A": len(r["A"]), "B": len(r["B"]),
                          "folhas": {k: len(v) for k, v in r["folhas"].items()}}, ensure_ascii=False))
    elif args.releitura:
        print(json.dumps(releitura(pasta_do_real_ampliado() / args.releitura), ensure_ascii=False))
    elif args.disputas:
        print(json.dumps(gravar_disputas(pasta_do_real_ampliado() / args.disputas), ensure_ascii=False))
    elif args.referencia:
        print(json.dumps(gravar_referencia(pasta_do_real_ampliado() / args.referencia), ensure_ascii=False))
    elif args.registrar:
        from scripts.medidas import pagina_do_livro as livro

        print(json.dumps(livro.registrar_dev(pasta_do_real_ampliado() / args.registrar), indent=1))
    elif args.rodada:
        from scripts.medidas import rodada_do_real as rr

        r = rr.comando(args.rodada, args.braco)
        print(json.dumps({k: v for k, v in r.items() if k not in ("por_pagina", "versoes")}, ensure_ascii=False,
                         indent=1))
    elif args.auditoria:
        print(json.dumps(gravar_auditoria(pasta_do_real_ampliado() / args.auditoria), ensure_ascii=False))
    elif args.validacao:
        escolhidas, resorteadas = paginas_da_validacao(args.semente, por_familia=caracteres_por_familia)
        familias = {spec: caracteres_por_familia(spec) for spec in escolhidas}
        total = {f: sum(v[f] for v in familias.values()) for f in FAMILIAS}
        print(json.dumps({"paginas": escolhidas, "resorteadas": resorteadas, "por_familia": total,
                          "por_pagina": familias}, ensure_ascii=False, indent=1))
    elif args.sortear or args.sortear_teste:
        from scripts.medidas import sorteio_do_real as so

        r = so.comando_dev() if args.sortear else so.comando_teste()
        print(json.dumps(r, ensure_ascii=False, indent=1))
    elif args.validar:
        m = validar(pasta_do_real_ampliado() / args.validar)
        print(json.dumps({k: (v if not isinstance(v, dict) else {kk: vv for kk, vv in v.items() if kk != "pares"})
                          for k, v in m.items()}, ensure_ascii=False, indent=1))
    else:
        construir_parser().print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
