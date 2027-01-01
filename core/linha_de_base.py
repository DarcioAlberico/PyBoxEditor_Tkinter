"""
As linhas de base da página, para a segmentação saber em que linha de texto cada peça está.

**Por que existe.** `BoxService.merge_vertical_boxes` cola o pingo na haste olhando só
distâncias. Em *The Hedgehog* (Suba, 2000) o entrelinha é tão justo que a vírgula fica a 5 px
do glifo de baixo, dentro da folga do pingo, e a perna do `g` entra na altura da coroa da
dama impressa embaixo: `,` + `8`, `g` + `♕` e `)` + `♔` saíam num box só, que ainda crescia
sobre os vizinhos (`age♕b`).

**A régua é a linha de base**, medida nos vizinhos da peça, e não na página: o título, a
legenda e a outra coluna têm a deles. A peça de cima que **alcança** a sua linha de base e a
de baixo que começa **depois** dela são de linhas diferentes. O pingo do `i`, o acento, a parte
de cima de `:`, `;`, `!`, `?` e da letra partida ao meio ficam todos acima da linha de base da
própria linha, e continuam fundindo.
"""

from bisect import bisect_left
from typing import List, Optional, Sequence, Tuple

import cv2
import numpy as np

from core.box_model import BoxEntry

#: Até onde se procuram vizinhos, na horizontal, em alturas de x.
ALCANCE = 14
#: ... e ao menos um deles tem de estar perto assim: cinco traços do hachurado de um diagrama,
#: na outra coluna do Watson (*Secrets of Modern Chess Strategy*), eram a linha de um pingo, e no
#: Kotov (*The Science of Strategy*) a outra coluna está a 4,8.
ALCANCE_DO_MAIS_PERTO = 3.5
#: Quantos vizinhos precisam pousar na mesma altura para haver linha de base.
MINIMO_DE_VIZINHOS = 3
#: O quanto as bases dos vizinhos variam, em alturas de x: o `o` passa um pouco da linha, e a
#: página pode estar torta alguns décimos de grau.
TOLERANCIA = 0.15
#: O vizinho tem de ter altura de letra, em alturas de x: o ponto, a vírgula e o hífen não
#: dizem onde a linha pousa, e o diagrama também não.
ALTURA_DE_LETRA = (0.8, 2.6)
#: Até onde, acima de uma altura, se procura a linha de base de que ela é só o **pé das pernas**,
#: em alturas de x. Três `g`, `y` ou parênteses perto um do outro pousam juntos uns 0,45 abaixo
#: da linha, e sem isto passavam por linha de base: o topo do bispo de baixo, que começa ali,
#: era separado do corpo dele.
ALCANCE_DA_PERNA = 0.8
#: O corpo sob o pingo: a altura mínima e a distância máxima, em alturas de x (a de
#: `BoxService.FOLGA_DE_DIACRITICO`).
CORPO_DO_PINGO, FOLGA_DO_PINGO = 0.6, 0.4
#: O sinal curto sobre a letra, com os dois juntos até esta altura, em alturas de x, é o pingo
#: dela: o `i` inteiro dá 1,45, e a vírgula com a letra alta da linha de baixo, o entrelinha
#: todo mais a vírgula (1,6 no Suba). Vale mais que os vizinhos, que junto à calha podem ser os
#: da outra coluna, com as linhas em outra altura.
ALTURA_DO_I = 1.5
#: Até onde, abaixo da linha de base, vão a cedilha e o ponto do `?` fora do lugar, em alturas de
#: x: 0,5 no Pachman. As aspas da linha de baixo acabam a 0,8.
FUNDO_DO_SINAL = 0.6
#: O fio vertical é mais fino que isto, em alturas de x: 5 a 8 px, e o `l` com serifa tem 10.
LARGURA_DO_FIO = 0.3
#: O box sobre duas linhas: o que passa da primeira linha de base, em alturas de x. A perna do
#: `g` e o rabo do `Q` passam uns 0,5.
ALEM_DA_LINHA = 1.0
#: ... e o que fica acima dela: sem isto a figurina, que começa na perna da linha de cima,
#: passaria por duas linhas.
ACIMA_DA_BASE = 0.6
#: O corte fica depois da perna, e não no meio dela: a haste do `y` e do `j` é mais fina que o
#: encontro com a coroa da dama, e ali a perna ficava com a dama. Em alturas de x.
FUNDO_DA_PERNA = 0.3
#: O contato entre duas linhas é fino: nos 54 medidos em 48 páginas do Suba, de 0 a 11 px de
#: tinta na altura mais estreita, com altura de x de 25 a 29. A haste da capitular de duas linhas
#: é mais grossa que isto, e não se parte.
CONTATO_MAXIMO = 0.5
#: A peça mais fina que isto é respingo do corte; o ponto final mede 5 px a 300 dpi.
RESPINGO_PX = 3


class LinhasDeBase:
    """As bases das letras da página, prontas para perguntar pela linha de uma peça."""

    def __init__(self, boxes: Sequence[BoxEntry], altura_x: float):
        self.altura_x = max(1.0, float(altura_x))
        self.tolerancia = max(2.0, TOLERANCIA * self.altura_x)
        self.contato_maximo = CONTATO_MAXIMO * self.altura_x
        baixo, alto = (f * self.altura_x for f in ALTURA_DE_LETRA)
        self._letras = sorted(((b.y2, b.x1, b.x2, b.y1) for b in boxes
                               if baixo <= b.y2 - b.y1 <= alto and not getattr(b, "angulo", 0)))
        self._bases = [letra[0] for letra in self._letras]
        self._corpos = sorted((b.y1, b.x1, b.x2) for b in boxes
                              if b.y2 - b.y1 >= CORPO_DO_PINGO * self.altura_x)
        self._topos = [corpo[0] for corpo in self._corpos]

    def da_peca(self, x1: int, y1: int, x2: int, y2: int) -> Optional[float]:
        """A linha de base que a peça alcança, ou `None`.

        É a altura em que mais vizinhos pousam, entre o topo da peça e o pé dela. A própria
        peça não conta, e o vizinho tem de começar acima da linha que se mede: o que começa no
        pé da peça é da linha de baixo.
        """
        meio, alcance = (x1 + x2) / 2, ALCANCE * self.altura_x
        inicio = bisect_left(self._bases, y1 - ALCANCE_DA_PERNA * self.altura_x)
        fim = bisect_left(self._bases, y2 + self.tolerancia + 1)
        perto, vizinhas = set(), []
        for base, a, b, topo in self._letras[inicio:fim]:
            if abs((a + b) / 2 - meio) > alcance or (a, topo, b, base) == (x1, y1, x2, y2):
                continue
            vizinhas.append(base)
            if max(a - x2, x1 - b) <= ALCANCE_DO_MAIS_PERTO * self.altura_x:
                perto.add(base)
        melhor, quantas = self._mais_povoada(vizinhas[bisect_left(vizinhas, y1):])
        if quantas < MINIMO_DE_VIZINHOS or not any(
                abs(base - melhor) <= self.tolerancia for base in perto):
            return None
        acima = [base for base in vizinhas
                 if melhor - ALCANCE_DA_PERNA * self.altura_x <= base < melhor - self.tolerancia]
        return None if self._mais_povoada(acima)[1] >= quantas else melhor

    def _mais_povoada(self, bases: List[int]) -> tuple:
        """`(altura, quantas)` da faixa de `tolerancia` com mais bases (em ordem)."""
        melhor, quantas, i = 0.0, 0, 0
        for j, base in enumerate(bases):
            while base - bases[i] > self.tolerancia:
                i += 1
            if j - i + 1 > quantas:
                quantas, melhor = j - i + 1, float(bases[(i + j) // 2])
        return melhor, quantas

    def separa(self, cima: BoxEntry, baixo: BoxEntry) -> bool:
        """Passa uma linha de base entre as duas peças: são de linhas de texto diferentes.

        A de cima alcança a linha dela (`da_peca`), e a de baixo começa depois da linha. A de
        baixo que é curta e acaba perto da linha só é da outra com a letra dela logo embaixo
        (`_tem_corpo`): o ponto do `!` e do `?` cai às vezes abaixo da linha, e a cedilha sempre. O fio
        entre as colunas, partido pela impressão, também não se separa: inteiro ele é comprido
        demais para ser letra, e sai; em pedaços seria lido.
        """
        if self._e_fio(cima) and self._e_fio(baixo):
            return False
        if (cima.y2 - cima.y1 < ALTURA_DE_LETRA[0] * self.altura_x <= baixo.y2 - baixo.y1
                and baixo.y2 - cima.y1 <= ALTURA_DO_I * self.altura_x):
            return False
        base = self.da_peca(cima.x1, cima.y1, cima.x2, cima.y2)
        if base is None or baixo.y1 <= base:
            return False
        if baixo.y2 - baixo.y1 >= ALTURA_DE_LETRA[0] * self.altura_x:
            return True
        if baixo.x2 - baixo.x1 > ALTURA_DE_LETRA[1] * self.altura_x:       # o fio deitado
            return True
        if baixo.y2 - base > FUNDO_DO_SINAL * self.altura_x:               # as aspas
            return True
        return baixo.y1 - base > self.tolerancia and self._tem_corpo(baixo)

    def _e_fio(self, b: BoxEntry) -> bool:
        return b.x2 - b.x1 <= LARGURA_DO_FIO * self.altura_x < b.y2 - b.y1

    def _tem_corpo(self, pingo: BoxEntry) -> bool:
        """Há uma letra logo abaixo da peça curta, à distância de um diacrítico, sob ela."""
        inicio = bisect_left(self._topos, pingo.y2 - self.tolerancia)
        fim = bisect_left(self._topos, pingo.y2 + FOLGA_DO_PINGO * self.altura_x + 1)
        return any(min(x2, pingo.x2) > max(x1, pingo.x1)
                   for _topo, x1, x2 in self._corpos[inicio:fim])

    def entre_as_linhas(self, b: BoxEntry) -> Optional[Tuple[int, int]]:
        """Onde cortar o box cuja tinta toca duas linhas de texto: `(início, fim)`, em alturas
        da página, da faixa entre a linha de base de cima e o corpo da de baixo; ou `None`, se
        o box é de uma linha só.

        As duas linhas de base têm de existir: sem a de baixo, o que passa da linha é perna,
        capitular ou desenho.
        """
        if self._e_fio(b):
            return None
        cima = self.da_peca(b.x1, b.y1, b.x2, b.y2 - int(ALEM_DA_LINHA * self.altura_x))
        if cima is None or cima - b.y1 < ACIMA_DA_BASE * self.altura_x:
            return None
        baixo = self.da_peca(b.x1, int(cima + ACIMA_DA_BASE * self.altura_x), b.x2, b.y2)
        if baixo is None or baixo - cima < ALEM_DA_LINHA * self.altura_x:
            return None
        if b.y2 - baixo > ACIMA_DA_BASE * self.altura_x:       # três linhas: capitular, desenho
            return None
        inicio = int(cima + FUNDO_DA_PERNA * self.altura_x)
        fim = int(baixo - ACIMA_DA_BASE * self.altura_x)
        return (inicio, fim) if fim > inicio else None


def partir_entre_linhas(b: BoxEntry, binaria: np.ndarray, faixa: Tuple[int, int],
                        contato_maximo: float, outros: Sequence[BoxEntry] = ()) -> List[List[BoxEntry]]:
    """`[peças de cima, peças de baixo]`: a tinta do box partida na altura de menos tinta da
    `faixa`, uma peça justa por componente.

    Só entra a tinta que é do box: o retângulo dele cobre também um canto dos vizinhos (o
    componente que continua fora dele) e os boxes que já existem dentro dele (`outros`). Com
    mais de `contato_maximo` px de tinta na altura mais fina, não é contato: lista vazia. E
    também quando um dos lados fica sem tinta: o box fica como estava, e nenhum glifo some.
    """
    tinta = _tinta_propria(b, binaria, outros)
    inicio, fim = faixa[0] - b.y1, faixa[1] - b.y1
    por_linha = tinta[inicio:fim].sum(axis=1)
    if por_linha.min() > contato_maximo:
        return []
    menores = np.nonzero(por_linha == por_linha.min())[0]
    acaba = comeca = inicio + int(menores[len(menores) // 2])
    if menores[-1] - menores[0] >= contato_maximo and len(menores) == menores[-1] - menores[0] + 1:
        # Uma ponte comprida e fina, no entrelinha folgado: não é de nenhum dos dois glifos.
        acaba, comeca = inicio + int(menores[0]), inicio + int(menores[-1]) + 1
    cima = _pecas(b, tinta[:acaba], b.y1, acaba - 1)
    baixo = _pecas(b, tinta[comeca:], b.y1 + comeca, 0)
    return [cima, baixo] if cima and baixo else []


def _tinta_propria(b: BoxEntry, binaria: np.ndarray, outros: Sequence[BoxEntry]) -> np.ndarray:
    """A tinta do retângulo de `b` sem a dos vizinhos, em 0 e 1."""
    y0, x0 = max(0, b.y1 - 1), max(0, b.x1 - 1)
    janela = (binaria[y0:b.y2 + 1, x0:b.x2 + 1] > 0).astype(np.uint8)
    for o in outros:
        if o is not b and b.x1 <= o.x1 and o.x2 <= b.x2 and b.y1 <= o.y1 and o.y2 <= b.y2:
            janela[o.y1 - y0:o.y2 - y0, o.x1 - x0:o.x2 - x0] = 0
    _n, rotulos, medidas, _c = cv2.connectedComponentsWithStats(janela, connectivity=8)
    dentro = np.zeros(janela.shape, bool)
    dentro[b.y1 - y0:b.y2 - y0, b.x1 - x0:b.x2 - x0] = True
    de_fora = set(np.unique(rotulos[~dentro]))
    if len(medidas) > 1:                    # o maior é o do box, ainda que passe um px dele
        de_fora.discard(1 + int(medidas[1:, cv2.CC_STAT_AREA].argmax()))
    janela[np.isin(rotulos, list(de_fora))] = 0
    return janela[b.y1 - y0:b.y2 - y0, b.x1 - x0:b.x2 - x0]


def _pecas(b: BoxEntry, tinta: np.ndarray, topo: int, junto_ao_corte: int) -> List[BoxEntry]:
    """Um box por componente de `tinta`, de cima para baixo, menos o respingo do corte: a peça
    fina que toca a linha `junto_ao_corte`. O hífen fino longe dele fica."""
    _n, _rotulos, medidas, _c = cv2.connectedComponentsWithStats(tinta, connectivity=8)
    return sorted((BoxEntry(b.char, b.x1 + int(x), topo + int(y), b.x1 + int(x + w),
                            topo + int(y + h), negativo=b.negativo,
                            moldura=getattr(b, "moldura", False))
                   for x, y, w, h, _area in medidas[1:]
                   if min(w, h) >= (RESPINGO_PX if y <= junto_ao_corte < y + h else 2)),
                  key=lambda p: (p.y1, p.x1))
