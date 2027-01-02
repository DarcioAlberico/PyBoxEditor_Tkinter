"""
O traço da notação longa (`f7–f5`): achá-lo dentro do box colado e reconhecê-lo solto.

**Por que existe.** No *Akiba Rubinstein* (Razuvaev e Murakhveri) os lances são impressos por
extenso, e o travessão encosta na letra e no algarismo ao lado: `2–d` e `7–f5` saem num box só.
O separador de glifos colados corta no **centro** do vale de tinta, e ali o vale é o traço
inteiro: sobravam meio traço com o `2` e meio com o `d`, o árbitro recusava, e a rede lia o box
inteiro como uma letra larga (`e8–e` saía `Wh`, `7–d` saía `M`). O traço que já saía solto lia de
0,1 a 0,4, porque o recorte esticado para 32×32 é uma mancha sem forma, e caía no piso de
confiança: `f7–f5` saía `f7f5`.

**A régua é o desenho**: um risco deitado, fino, à meia altura da linha e comprido ao menos meia
letra. É o que separa o traço da serifa, do pé da peça e do braço do `T`, que correm no alto ou
embaixo.
"""

from typing import Dict, List, Sequence, Tuple

import numpy as np

from core.box_model import BoxEntry

#: O comprimento mínimo do risco, em larguras de letra. Medido em 43 traços colados das três
#: páginas do Rubinstein e no que mais tem um risco deitado em 24 páginas de outros livros: o
#: traço vai de 0,93 a 2,03, e a travessa do `H` e o braço do `+`, até 0,70; o hífen de `0-0` do
#: Kasparov tem 0,68.
COMPRIMENTO = 0.6
#: A partir daqui o risco é traço ainda que a rede leia bem o box inteiro: `g6–` lê `g6` com
#: 1,00 e o traço some sem deixar rastro.
COMPRIMENTO_CERTO = 0.9
#: ... e o mais curto só vale se a rede lê o box inteiro abaixo disto: o `H` lê 1,00, o `+`
#: de 0,88 a 1,00.
MAL_LIDO = 0.8
#: ... e o risco, colado ou solto, é ao menos tantas vezes mais comprido que espesso. Os 43 traços
#: colados do Rubinstein vão de 5,2 a 8,8; as letras falhadas do Xadrez Básico (página de 1 bit,
#: com a largura de referência puxada a 5 px pelos respingos), de 0,7 a 2,3.
ACHATADO = 2.5
#: A espessura do risco, em alturas do box: a do meio dele, e a de uma coluna qualquer. A página
#: de 96 dpi ampliada para 300 engrossa o risco em degraus de 3 px, e só numa parte dele.
ESPESSURA, ESPESSURA_DA_COLUNA = 0.25, 0.34
#: A letra não é mais larga que isto, em alturas do box. A largura de referência é a mediana da
#: linha, e numa linha curta quase toda colada (`39. c4–c5 g6–g5`) ela é a dos colados.
LETRA_MAXIMA = 0.8
#: Onde ele corre, da base para cima, em alturas do box: o pé e o topo ficam de fora. Medido de
#: 0,28 (entre algarismos) a 0,68 (ao lado do `g`, que desce); a travessa do `t` fica a 0,71.
FAIXA = (0.2, 0.7)
#: Quanto a borda do risco anda, de ponta a ponta, em alturas do box: o mesmo degrau. É o que
#: separa o traço da curva do `s`, que desce.
DEGRAU = 0.14
#: O que sobra de um lado do risco e é mais estreito que isto, em larguras de letra, é a lasca
#: do glifo vizinho que entrou no box, e não um glifo: fica de fora das peças. Junto do traço,
#: o bico do `7` lhe dava a altura de uma letra.
PONTA = 0.2

#: O traço solto: a largura, em alturas das letras da linha.
LARGURA_SOLTO = (0.25, 1.6)
#: ... e a altura em que corre, em alturas das letras altas da linha.
FAIXA_SOLTO = (0.15, 0.65)
#: Com menos boxes altos que isto a linha não tem altura de letra que preste.
MINIMO_DE_LETRAS = 2
#: O que a rede pode ter lido para o traço já estar certo.
TRACOS = "-–—−"


def riscos(recorte_bin: np.ndarray, largura_de_letra: float) -> List[Tuple[int, int]]:
    """`[(início, fim)]`, em colunas: os trechos do recorte em que só há um risco deitado."""
    tinta = recorte_bin > 0
    altura, largura = tinta.shape
    if not altura or not largura:
        return []
    quantos = tinta.sum(axis=0)
    topo = tinta.argmax(axis=0)
    pe = altura - tinta[::-1].argmax(axis=0)
    meio = altura - (topo + pe) / 2.0
    fina = ((quantos > 0) & (pe - topo == quantos) & (quantos <= ESPESSURA_DA_COLUNA * altura)
            & (meio >= FAIXA[0] * altura) & (meio <= FAIXA[1] * altura))
    degrau = max(1, round(DEGRAU * altura))
    achados, inicio = [], None
    for x in range(largura + 1):
        if x < largura and fina[x]:
            if inicio is None:
                inicio = x
                continue
            if np.ptp(topo[inicio:x + 1]) <= degrau and np.ptp(pe[inicio:x + 1]) <= degrau:
                continue
        if inicio is not None and x - inicio >= COMPRIMENTO * largura_de_letra:
            espessura = float(np.median(quantos[inicio:x]))
            if espessura <= ESPESSURA * altura and x - inicio >= ACHATADO * espessura:
                achados.append((inicio, x))
        inicio = x if x < largura and fina[x] else None
    return achados


def partes(box: BoxEntry, imagem_bin: np.ndarray, largura_de_letra: float,
           confianca_do_inteiro) -> List[Tuple[BoxEntry, bool]]:
    """`[(peça, é_traço)]` do box com um traço colado, da esquerda para a direita, ou lista vazia.

    O corte cai nas **duas pontas** do traço, e cada peça vem justa na tinta dela: o traço com
    a altura de box do algarismo voltaria a ser uma mancha no alto do recorte da rede.
    `confianca_do_inteiro()` só é chamada quando o comprimento do risco não basta.
    """
    recorte = imagem_bin[box.y1:box.y2, box.x1:box.x2]
    largura_de_letra = min(largura_de_letra, LETRA_MAXIMA * (box.y2 - box.y1))
    achados = riscos(recorte, largura_de_letra)
    if achados and max(f - i for i, f in achados) < COMPRIMENTO_CERTO * largura_de_letra:
        achados = achados if confianca_do_inteiro() < MAL_LIDO else []
    if not achados:
        return []
    ponta = max(2, int(PONTA * largura_de_letra))
    largura, limites, aqui = box.x2 - box.x1, [], 0
    for inicio, fim in achados:
        if limites and inicio - aqui <= ponta:      # o degrau no meio do mesmo traço
            limites[-1] = (limites[-1][0], fim, True)
        else:
            if inicio - aqui > ponta:
                limites.append((aqui, inicio, False))
            limites.append((inicio, fim, True))
        aqui = fim
    if largura - aqui > ponta:
        limites.append((aqui, largura, False))
    if len(limites) < 2:
        return []
    return [(_justa(box, recorte, inicio, fim, traco), traco) for inicio, fim, traco in limites]


def _justa(box: BoxEntry, recorte: np.ndarray, inicio: int, fim: int, traco: bool) -> BoxEntry:
    """As colunas de `inicio` a `fim` do box, com a altura da tinta que há nelas; a do traço, só
    onde a tinta corre por metade dele: a ponta de uma serifa vizinha lhe daria o dobro."""
    por_linha = (recorte[:, inicio:fim] > 0).sum(axis=1)
    linhas = np.flatnonzero(por_linha >= ((fim - inicio) / 2.0 if traco else 1))
    if not len(linhas):
        linhas = np.flatnonzero(por_linha)
    topo, pe = (int(linhas[0]), int(linhas[-1]) + 1) if len(linhas) else (0, recorte.shape[0])
    return BoxEntry(box.char, box.x1 + inicio, box.y1 + topo, box.x1 + fim, box.y1 + pe,
                    negativo=box.negativo)


def soltos(linha: Sequence[BoxEntry], leituras: Sequence[Tuple[str, float]],
           piso: float) -> Dict[int, Tuple[str, float]]:
    """`{índice: (caractere, confiança)}` dos boxes da linha que são um traço pelo desenho e que
    a rede leu abaixo do `piso`, ou seja, que o livro apagaria.

    A leitura sai com a confiança do piso, e não com 1,0: passa, e não finge que a rede viu. A
    que a rede leu acima do piso não muda, e o risco com outro box em cima ou embaixo é metade
    de um `=`, e não traço.
    """
    altas = [b for b in linha if b.y2 - b.y1 >= 0.6 * max(c.y2 - c.y1 for c in linha)]
    if len(altas) < MINIMO_DE_LETRAS:
        return {}
    altura = float(np.median([b.y2 - b.y1 for b in altas]))
    saida = {}
    for i, (b, (char, confianca)) in enumerate(zip(linha, leituras)):
        largura, espessura = b.x2 - b.x1, b.y2 - b.y1
        if confianca >= piso or getattr(b, "angulo", 0) or largura < ACHATADO * espessura:
            continue
        if (espessura > ESPESSURA * altura
                or not LARGURA_SOLTO[0] * altura <= largura <= LARGURA_SOLTO[1] * altura):
            continue
        perto = sorted(altas, key=lambda c: abs(c.x1 + c.x2 - b.x1 - b.x2))[:3]
        corre = (float(np.median([c.y2 for c in perto])) - (b.y1 + b.y2) / 2.0) / altura
        if not FAIXA_SOLTO[0] <= corre <= FAIXA_SOLTO[1]:
            continue
        if any(c is not b and min(c.x2, b.x2) - max(c.x1, b.x1) > 0.5 * largura for c in linha):
            continue
        saida[i] = (char if char and char in TRACOS else "-", piso)
    return saida
