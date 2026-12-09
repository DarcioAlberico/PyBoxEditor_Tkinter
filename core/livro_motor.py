"""
O motor de linha (o Tesseract) na extração do livro: o domínio da linha (prosa ou notação), o
número de lance e a prosa colados pelo OCR, a semelhança com a âncora, quando a palavra do
motor vale sobre a trama, a faixa lida com a falha registrada e o disjuntor que desiste do
motor para o resto do livro (F124).

Saiu do `core/livro.py` na PD-35, quando ele, com 4.580 linhas, foi repartido por assunto. O
`livro.py` reexporta cada nome daqui, e quem os importava de lá continua importando. O que os
testes trocam por `monkeypatch` no `livro` (e quem chama isso) ficou lá, porque a troca vale só
para quem busca o nome no `livro`.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Callable, List, Optional, Tuple

import numpy as np

from core import notacao
from core.livro_caixas import GLIFOS_DE_XADREZ
from core.services.box_service import BoxService

# ----------------------------------------------------------------------
# Roteamento por domínio, palavra a palavra (OCR-11 e OCR-12 em produção)
# ----------------------------------------------------------------------
#
# A F114 mediu os dois leitores nas faixas destes livros: a cadeia própria
# acerta 97,6% dos boxes, e o melhor motor de linha, 88,4% — e a diferença é a
# figurina, que o modelo latino do Tesseract não tem e **omite**. Na prosa a
# conta inverte: `1n.ssed b.s cbance` contra `missed his chance`. Só que a
# linha destes livros é mista — `25.♖xc7! Amazingly Gashimov missed his
# chance` —, então a escolha não é por linha: é por palavra. O lance fica com
# a cadeia própria, que é a autoridade geométrica (um item por box); a palavra
# de prosa fica com o motor de linha, que tem contexto. Quem decide o que é
# lance é a forma do token da âncora — `notacao.e_token_de_notacao` —, e a
# decisão de cada linha fica registrada em `PaginaExtraida.roteamento`, que é
# o que `scripts/ab_ocr_livro.py` lê.

_e_token_de_notacao = notacao.e_token_de_notacao


#: O domínio de uma linha, pelo que a âncora tem dentro. Cada um vira um tipo
#: de região do `OCRRouter`, que é quem diz qual leitor é o principal: a linha
#: só de lances nem paga o motor contextual, e a de prosa (ou mista) o paga e
#: funde palavra a palavra.
TIPO_DE_REGIAO_POR_DOMINIO = {"notation": "notation", "prose": "body",
                              "mixed": "body", "unknown": "unknown"}


def _dominio_da_linha(texto: str) -> str:
    """`notation`, `prose`, `mixed` ou `unknown`, contando os tokens."""
    lances = palavras = 0
    for token in str(texto or "").split():
        if _e_token_de_notacao(token):
            lances += 1
        elif sum(c.isalpha() for c in token) >= 2:
            palavras += 1
    if lances and not palavras:
        return "notation"
    if palavras and not lances:
        return "prose"
    if lances and palavras:
        return "mixed"
    return "unknown"


#: Um número de lance partido do lance por um espaço falso: `1 .♘f6!`,
#: `1 ...♕xe2`, `1 1.♕g7`. O `1` em negrito do Chess Evolution 1 tem a tinta
#: estreita e o avanço largo, e o vão até o ponto (8–12 px) passa da régua
#: do espaço (6–8 px) — geometricamente é espaço; lexicalmente, um inteiro
#: solto seguido de ponto e lance (ou de dígitos, ponto e lance) só pode ser
#: número de lance. O ponto tem de ter algo depois: `2012 .` partido em
#: `201 2 .` com um respingo lido como ponto não é `2.`.
#:
#: O `l` e o `I` entram como dígito: a cadeia lê o `1` do Chess Evolution 1
#: como `l` (`l ...♘g4!`, `1 l .♘xf4+`), e um `l` solto na frente de
#: reticências e lance não é letra. Sai como `1`.
RE_NUMERO_PARTIDO = re.compile(r"(?<![^\s(])([0-9lI]{1,2}) (?=(?:[0-9lI]{1,2})?\.{1,3}[^.\s])")


#: O parêntese partido do número de lance por um espaço falso: `( 1...♔h6`,
#: `( 1 ♖e1!)`. Nas células da tabela do Nunn a régua do espaço é a de poucos
#: boxes, e o `(` sai solto cinco vezes na página; um `(` sozinho na frente de
#: um número de lance só pode ser o parêntese da variante.
RE_PARENTESE_PARTIDO = re.compile(r"(?<!\S)\( (?=[0-9lI]{1,3}[. ])")


#: A reticência do lance das pretas partida por um espaço: `1. ..♖d2`,
#: `1.. .♖h2`. Três pontos com um espaço no meio, logo depois de um dígito,
#: não são dois sinais de pontuação.
RE_RETICENCIA_PARTIDA = re.compile(r"(?<=[0-9lI ])(?:\. (?=\.\.)|\.\. (?=\.))")


#: A reticência do lance das pretas com um ponto a menos: `1..♖b2?`. No
#: Nunn (p. 237) o terceiro ponto encosta na torre, o box dele é o da
#: figurina (36 px contra os 7 de cada ponto), e o classificador lê só `♖`,
#: a 1,00. Dois pontos entre o número e o lance não são notação de livro
#: nenhum: na camada dos PDFs nascidos digitais, `N..` antes de lance sai
#: uma vez em 6.368 no Dvoretsky e uma em 1.927 no Nunn, contra o `N...`. O
#: lance depois é o que autoriza — figurina, peça e casa, ou roque.
RE_RETICENCIA_CURTA = re.compile(
    r"(?<![\w.])[0-9]{1,3}\.\.(?=[♔♕♖♗♘♙♚♛♜♝♞♟]|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8]|O-O)")


#: O ponto único do lance das brancas que a figurina ou o dígito engoliu:
#: `25♖xc7!` (o ponto encosta na torre, box de 34 px) e `26♕g5` (encosta no
#: `6`, box de 30 px contra os 18 do `2`), na p. 30 do Aagaard. Sem o ponto o
#: número nem é número de lance para `notacao.RE_NUMERO`. Mas o ponto é
#: estilo do livro: o Nunn imprime `2 ♖e8!`, com espaço, e ali o que se
#: perdeu seria o espaço. Por isso a linha decide — o ponto volta só onde
#: ela mesma tem um lance das brancas com ponto (`RE_LANCE_COM_PONTO`) e
#: nenhum número solto antes de figurina (`RE_LANCE_COM_ESPACO`).
RE_PONTO_ENGOLIDO = re.compile(r"(?<![\w.])[0-9]{1,3}(?=[♔♕♖♗♘])")


RE_LANCE_COM_PONTO = re.compile(
    r"(?<![\w.])[0-9]{1,3}\.(?=[♔♕♖♗♘]|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8]|O-O)")


RE_LANCE_COM_ESPACO = re.compile(r"(?<![\w.])[0-9]{1,3} (?=[♔♕♖♗♘])")


#: O `!`/`?` partido do lance por um espaço: `♖e8 !`, `♖e1 !)`. O sinal de
#: anotação é do lance que o precede; solto, depois de casa, xeque ou
#: figurina, ele nunca é outra coisa.
RE_SINAL_PARTIDO = re.compile(r"(?<=[a-h1-8+#♔♕♖♗♘♙♚♛♜♝♞♟]) (?=[!?]{1,2}(?:[)\s]|$))")


#: O `l` (ou `I`) que é o `1` do lance das pretas: `(l...♖a2!)`, `l...e5`.
#: Sem letra antes e com a reticência **e um lance** depois — a figurina, ou
#: peça e casa —, não há leitura em que seja letra. O `I...` de um diálogo
#: em prosa não tem lance depois da reticência.
RE_L_QUE_E_UM = re.compile(
    r"(?<![A-Za-z])[lI](?=\.{3}(?:[♔♕♖♗♘♙♚♛♜♝♞♟]|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8]))")


def _colar_numero_de_lance(texto: str, pesos: List[Optional[float]],
                           lacunas: List[Optional[float]], caixas: List[int]):
    """Tira o espaço falso entre o número de lance e o lance, nos quatro
    vetores ao mesmo tempo — o espaço é um item deles, com box `-1`. Roda
    até estabilizar, porque `1 l .♘xf4+` cola em dois passos. Também devolve
    o ponto do lance que a figurina ou o dígito engoliu: o terceiro da
    reticência (`RE_RETICENCIA_CURTA`) e o único das brancas, quando a linha
    usa ponto (`RE_PONTO_ENGOLIDO`)."""
    saida, pesos, lacunas, caixas = list(texto), list(pesos), list(lacunas), list(caixas)

    def tirar_espaco(posicao: int) -> None:
        if posicao < len(saida) and saida[posicao] == " ":
            del saida[posicao]
            for vetor in (pesos, lacunas, caixas):
                if posicao < len(vetor):
                    del vetor[posicao]

    # As colagens que sobravam nas células do Nunn, **antes** do número: o
    # parêntese solto na frente dele (`( 1...`), a reticência com espaço no
    # meio (`1 . ..♖d2`) e o sinal partido do lance (`♖e8 !`). Cada uma tira
    # um espaço, e os quatro vetores acompanham; o `l` que é `1` vem no fim.
    for regra in (RE_PARENTESE_PARTIDO, RE_RETICENCIA_PARTIDA, RE_SINAL_PARTIDO):
        atual = "".join(saida)
        for m in reversed(list(regra.finditer(atual))):
            tirar_espaco(m.end() - 1)

    for _passo in range(3):
        atual = "".join(saida)
        achados = [m for m in RE_NUMERO_PARTIDO.finditer(atual)
                   if len(m.group(1)) + len(re.match(r"[0-9lI]*", atual[m.end():]).group(0)) <= 3]
        if not achados:
            break
        for m in reversed(achados):
            posicao = m.end(1)
            if saida[posicao] != " ":
                continue
            tirar_espaco(posicao)
            for k in range(m.start(1), m.end(1)):
                if saida[k] in "lI":
                    saida[k] = "1"
    # O ponto que a figurina engoliu volta como os espaços das outras regras:
    # sem box (`-1`) e sem medida.
    atual = "".join(saida)
    pontos = [m.end() for m in RE_RETICENCIA_CURTA.finditer(atual)]
    if RE_LANCE_COM_PONTO.search(atual) and not RE_LANCE_COM_ESPACO.search(atual):
        pontos += [m.end() for m in RE_PONTO_ENGOLIDO.finditer(atual)]
    for posicao in sorted(pontos, reverse=True):
        saida.insert(posicao, ".")
        for vetor, vazio in ((pesos, None), (lacunas, None), (caixas, -1)):
            vetor.insert(min(posicao, len(vetor)), vazio)
    atual = "".join(saida)
    for m in RE_L_QUE_E_UM.finditer(atual):
        saida[m.start()] = "1"
    return "".join(saida), pesos, lacunas, caixas


#: O que separa a prosa colada ao lance, na frente do lance: o parêntese da
#: variante, o número de lance ou a figurina. `W:W1n(1♖d1!)` parte no `(`;
#: `Draw(1...♖h2!)` idem. É onde o token deixa de ser palavra e passa a ser
#: lance — e o pedaço da frente precisa ser palavra (duas letras, sem
#: figurina), senão não é prosa colada: `T♕` e `W♔d1` ficam inteiros.
RE_COMECO_DE_LANCE = re.compile(
    r"\((?=[0-9lI♔♕♖♗♘♙♚♛♜♝♞♟])|(?<![0-9])[0-9]{1,3}\.{1,3}(?=\S)|[♔♕♖♗♘♙♚♛♜♝♞♟]")


#: O lance que fica depois do corte, com o parêntese e o número opcionais: é
#: o que autoriza partir. `(1♖d1!)`, `(1...♖h2!)`, `♖e8!`, `1 ♖e1!)`.
RE_LANCE_DEPOIS_DO_CORTE = re.compile(
    r"^\(?(?:[0-9lI]{1,3}\.{0,3} ?)?"
    r"(?:[♔♕♖♗♘♙♚♛♜♝♞♟KQRBN][a-h]?[1-8]?x?[a-h][1-8]|[a-h]x?[a-h][1-8]|[a-h][1-8])")


def _partir_prosa_colada_ao_lance(texto: str, pesos: List[Optional[float]],
                                  lacunas: List[Optional[float]],
                                  caixas: List[int]):
    """Abre um espaço entre a prosa e o lance que a cadeia colou num token só.

    `W:W1n(1♖d1!)` e `Draw(1...♖h2!)` são um token para a cadeia porque a
    régua do espaço da célula é a de poucos boxes; e para a fusão o token com
    figurina é lance inteiro — ficava com a âncora, com o motor lendo `W:`
    `Win` `(1` a 0,9 no mesmo lugar. Partido em `W:W1n` + `(1♖d1!)`, a prosa
    vai para o motor e o lance fica, que é a regra de sempre.

    Só parte o token que **não** tem forma de lance inteiro, num ponto onde o
    que vem depois tem (`RE_LANCE_DEPOIS_DO_CORTE`) e o que vem antes é
    palavra: duas letras no mínimo, sem figurina. O espaço entra nos quatro
    vetores como os outros — `None` na medida, `-1` no box.
    """
    saida, pesos, lacunas, caixas = list(texto), list(pesos), list(lacunas), list(caixas)
    atual = "".join(saida)
    cortes = []
    for m in re.finditer(r"\S+", atual):
        token = m.group(0)
        if not any(c in GLIFOS_DE_XADREZ for c in token):
            continue
        nucleo = token.strip(notacao._PONTUACAO_DE_BORDA)
        if notacao.RE_LANCE_ESTRITO.match(nucleo):
            continue
        for inicio in RE_COMECO_DE_LANCE.finditer(token):
            k = inicio.start()
            cabeca, cauda = token[:k], token[k:]
            if (k == 0 or sum(c.isalpha() for c in cabeca) < 2
                    or any(c in GLIFOS_DE_XADREZ for c in cabeca)):
                continue
            if RE_LANCE_DEPOIS_DO_CORTE.match(cauda):
                cortes.append(m.start() + k)
                break
    for posicao in reversed(cortes):
        saida.insert(posicao, " ")
        pesos.insert(posicao, None)
        lacunas.insert(posicao, None)
        caixas.insert(posicao, -1)
    return "".join(saida), pesos, lacunas, caixas


def _semelhanca_de_linha(ancora: str, linha: str) -> float:
    """Quanto as duas leituras concordam, olhando só letras e dígitos.

    A figurina fica de fora porque o motor de linha não a tem; o espaço, porque
    a cadeia própria e o Tesseract o abrem em lugares diferentes. O que sobra é
    o que os dois leem, e é o suficiente para separar a mesma linha lida duas
    vezes (0,7–0,9) da linha errada (abaixo de 0,4).
    """
    def nucleo(texto: str) -> str:
        return "".join(c for c in str(texto or "").casefold() if c.isalnum())
    a, b = nucleo(ancora), nucleo(linha)
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


#: A guia do sumário — seis pontos ou mais em série, juntos ou espaçados.
RE_GUIA_DE_SUMARIO = re.compile(r"\.(?:\s?\.){5,}")


def _cobertura_da_ancora(ancora: str, linha: str) -> float:
    """Quanto da âncora o motor leu, olhando só letras e dígitos.

    É a régua da linha com guia de sumário, no lugar da semelhança. A guia
    some da âncora (ponto não é letra), mas o motor a lê como letras —
    `Introdução... eeeataterraraearararererrr`, `Erros de estratégia... cer
    ieereeena` no sumário do *Xadrez Vitorioso* —, e o lixo dele derruba a
    semelhança das duas leituras inteiras para 0,15–0,44, abaixo de
    `SEMELHANCA_MINIMA_DA_LINHA`, com o título certo dentro. A fração da
    âncora que aparece no motor não paga pelo que o motor tem a mais.
    """
    def nucleo(texto: str) -> str:
        return "".join(c for c in str(texto or "").casefold() if c.isalnum())
    a, b = nucleo(ancora), nucleo(linha)
    if not a or not b:
        return 0.0
    blocos = SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
    return sum(bloco.size for bloco in blocos) / len(a)


#: Abaixo desta semelhança o registro do motor não é esta linha: é a vizinha,
#: ou o lixo da segunda passada sobre a trama, e a âncora fica como está.
SEMELHANCA_MINIMA_DA_LINHA = 0.5


#: Abaixo deste piso a linha inteira do motor não tem evidência suficiente
#: para sobrescrever a leitura que conserva os glifos (modo `linha`). É baixo
#: o bastante para aceitar linhas mistas, e recusa as dominadas por diagrama.
CONFIANCA_MINIMA_DA_LINHA = 0.45


#: O piso da palavra, no modo `palavra`. Medido na página 30 do Aagaard: a
#: palavra de prosa do Tesseract fica em 0,95 de mediana, e o lance que ele
#: lê sem a figurina (`27.Eg7t`, `Hh8`) fica em 0,0–0,4 — e é ele que puxa a
#: média da linha para baixo de `CONFIANCA_MINIMA_DA_LINHA` e escondia o
#: `is just mate` que estava certo no meio dos lances.
CONFIANCA_MINIMA_DA_PALAVRA = 0.5


#: Fração da palavra mais estreita que precisa coincidir, em x, para a
#: palavra do motor e o token da âncora serem a mesma coisa impressa.
SOBREPOSICAO_MINIMA_DE_PALAVRA = 0.5


def _sobreposicao(a1: float, a2: float, b1: float, b2: float) -> float:
    comum = min(a2, b2) - max(a1, b1)
    if comum <= 0:
        return 0.0
    return comum / max(1.0, min(a2 - a1, b2 - b1))


#: A palavra do motor que vale como leitura da faixa sobre trama. Medido no
#: painel do Chess Evolution 1 (p. 47), com a faixa limpa: a palavra impressa
#: sai a 0,94–0,96 (`Two`, `methods`, `How`, `force`) e o lixo da trama a
#: 0,00–0,39 (`ER`, `oe`, `SEE EE ER I ST`, `‘AURIS`). O `¥` da marca de
#: verificação fica no meio (0,62–0,75), e não tem letra.
CONFIANCA_DA_PALAVRA_NA_TRAMA = 0.8


def _motor_le_a_trama(detalhes) -> bool:
    """As palavras do motor a `CONFIANCA_DA_PALAVRA_NA_TRAMA` carregam a faixa?

    Metade das letras, ao menos, e duas no mínimo: `¥ Two methods Bee` tem
    10 letras confiantes em 13, e `SEE EE ER I ST` nenhuma.
    """
    confiantes = total = 0
    for detalhe in detalhes or ():
        if len(detalhe) < 2:
            continue
        letras = sum(c.isalpha() for c in str(detalhe[0] or ""))
        total += letras
        if float(detalhe[1] or 0.0) >= CONFIANCA_DA_PALAVRA_NA_TRAMA:
            confiantes += letras
    return confiantes >= 2 and confiantes * 2 >= total


def _motor_sem_ancora(confianca_ocr: float) -> bool:
    """A linha que a cadeia derrubou inteira é do motor, se ele a leu com confiança.

    Sem âncora não há semelhança a medir nem letra a exigir: o `*` das duas
    células da tabela do Nunn (p. 237) é um box só, a cadeia o derruba, o
    motor lê a faixa a 0,92 — e a compatibilidade o recusava por não ter
    letra e por semelhança zero com o nada. O piso é o da palavra impressa
    sobre trama (`CONFIANCA_DA_PALAVRA_NA_TRAMA`), e separa pelo mesmo vão:
    nas quatro páginas de referência, os registros sem âncora em que o motor
    leu alguma coisa são o `*` a 0,92 (duas vezes) e o lixo da trama da p. 47
    do Chess Evolution 1 a 0,00–0,53 (`ER`, `oe`, `-`, `et © ie`, `SEE EE ER
    I ST`), 34 registros.
    """
    return confianca_ocr >= CONFIANCA_DA_PALAVRA_NA_TRAMA


def _compatibilidade_da_linha(ancora: str, texto_ocr: str, confianca_ocr: float,
                              detalhes, fusao: str, *,
                              trama: bool = False) -> Tuple[float, bool]:
    """`(semelhança, aceita?)` de um registro do motor para esta âncora.

    A fusão por palavra tem o piso de cada palavra e só pede a semelhança; a
    troca da linha inteira precisa do piso da linha, porque não tem outro.
    Sem âncora — a cadeia derrubou a linha inteira — o motor decide sozinho,
    pela confiança (`_motor_sem_ancora`).

    Com `trama`, o registro é o da faixa desta linha lida sobre meio-tom, e
    a semelhança deixa de decidir: a âncora sobre trama não é evidência de
    nada — a cadeia lê `T♕ eas` onde está impresso `Two methods` (0,35 de
    semelhança), e `🗸 H f0ee an` para `How to force an` (0,48). O que decide
    é o motor lendo a faixa limpa com confiança (`_motor_le_a_trama`). Só
    vale para a faixa, e nunca para o registro da passada de página: aquele
    pode ser a linha vizinha, e é a semelhança que o pega.
    """
    semelhanca = _semelhanca_de_linha(ancora, texto_ocr)
    if RE_GUIA_DE_SUMARIO.search(ancora):
        semelhanca = max(semelhanca, _cobertura_da_ancora(ancora, texto_ocr))
    por_palavra = fusao == "palavra" and bool(detalhes)
    tem_letra = any(char.isalpha() for char in texto_ocr)
    aceita = (tem_letra
              and semelhanca >= SEMELHANCA_MINIMA_DA_LINHA
              and (por_palavra or confianca_ocr >= CONFIANCA_MINIMA_DA_LINHA))
    if not aceita and trama and por_palavra and tem_letra:
        aceita = _motor_le_a_trama(detalhes)
    if not aceita and not ancora.strip() and texto_ocr.strip():
        aceita = _motor_sem_ancora(confianca_ocr)
    return semelhanca, aceita


#: A faixa da linha, para o motor, cresce até isto em larguras medianas de
#: box para cada lado, além dos boxes: onde a cadeia perdeu o fim da linha
#: — `Combining both meth`, os três boxes de `ods` derrubados na trama —, o
#: motor ainda vê o que está impresso. Três é o que uma sílaba mede; a coluna
#: vizinha fica a mais que isso.
FOLGA_DA_FAIXA_EM_LARGURAS = 3.0


#: A faixa está sobre trama quando os pontos — o componente com menos de
#: `BoxService.TRAMA_ALTURA_PX` nos dois eixos, o mesmo ponto que a página
#: tira da binária — são mais que isto vezes os outros componentes. Na faixa
#: do painel do Chess Evolution 1 são dezenas por letra (545 pontos para 15
#: letras). **Era relativo à altura mediana dos boxes** (um quarto dela), e
#: a linha feita de filetes da tabela do Nunn (p. 237) o desmentiu: o box
#: mediano é o filete de 177 px, um quarto é 44, e as letras da fila (30 px)
#: passavam por ponto — 97 de 102 —, e a fila inteira por trama. O ponto tem
#: tamanho físico, e é o da página: nas faixas do painel as duas réguas
#: contam quase o mesmo (545 e 557; 1.225 e 1.239).
TRAMA_NA_FAIXA = 3.0


def _binaria_da_trama(miolo: np.ndarray):
    """`(binária, sobre trama?)` do miolo de uma faixa — Otsu, e a conta dos
    pontos contra os outros componentes (`TRAMA_NA_FAIXA`)."""
    import cv2

    if miolo.size == 0:
        return None, False
    _, binaria = cv2.threshold(miolo, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    total, _rotulos, medidas, _c = cv2.connectedComponentsWithStats(binaria, connectivity=8)
    if total <= 1:
        return binaria, False
    lado = BoxService.TRAMA_ALTURA_PX
    pontos = int(((medidas[1:, cv2.CC_STAT_HEIGHT] < lado)
                  & (medidas[1:, cv2.CC_STAT_WIDTH] < lado)).sum())
    outros = total - 1 - pontos
    return binaria, pontos >= TRAMA_NA_FAIXA * max(1, outros)


#: Depois de quantas falhas seguidas do motor de faixa a página para de pedi-lo.
#: A indisponibilidade (executável, idioma) desliga na primeira, sem contar:
#: a segunda chamada falharia igual, e são uma por linha. A falha comum — um
#: recorte que o motor não engoliu — precisa se repetir: isolada, não desliga
#: nada, e três seguidas são um defeito que vai se repetir na linha seguinte.
FALHAS_DE_FAIXA_ATE_DESISTIR = 3


def _ler_faixa_registrando(ler_faixa: Callable, falhas: List[str]) -> Callable:
    """Embrulha `ler_faixa` para que a falha dele **fique registrada** em
    `falhas` em vez de sumir: o recorte que ele não leu devolve `[]` e a linha
    fica com a âncora, como antes — mas a página sabe que o motor faltou.
    A indisponibilidade (`MotorIndisponivel`) desliga o motor para o resto da
    página na primeira vez; a falha comum precisa se repetir
    `FALHAS_DE_FAIXA_ATE_DESISTIR` vezes seguidas."""
    from core.services.ocr_service import MotorIndisponivel

    estado = {"desligado": False, "seguidas": 0}

    def ler(faixa):
        if estado["desligado"]:
            return []
        try:
            registros = ler_faixa(faixa)
        except MotorIndisponivel as erro:
            estado["desligado"] = True
            falhas.append(f"faixa: {erro.motivo}")
            return []
        except Exception as erro:  # noqa: BLE001 — registrada, e a linha segue
            estado["seguidas"] += 1
            if estado["seguidas"] >= FALHAS_DE_FAIXA_ATE_DESISTIR:
                estado["desligado"] = True
            falhas.append(f"faixa: {type(erro).__name__}: {erro}")
            return []
        estado["seguidas"] = 0
        return registros
    return ler


#: Quantas páginas seguidas o motor pode passar do prazo antes de o livro
#: desistir dele (F124). Uma é a página que o Tesseract não fecha — a trama que
#: a análise de layout não resolve —, e a página seguinte ainda paga o motor;
#: duas seguidas são o executável que não volta, e cada página a mais custaria
#: o prazo inteiro da página e o de três faixas antes de seguir sem ele.
PAGINAS_SEM_RESPOSTA_ATE_DESISTIR = 2


#: O fim do motivo que o disjuntor grava em `PaginaExtraida.motor_indisponivel`: é por ele
#: que a rodada sabe que a medida dependeu do relógio (M-84, L-02).
_DESLIGADO_PELO_DISJUNTOR = "desligado para o resto do livro"


def _disjuntor_do_motor(ler_pagina: Optional[Callable],
                        ler_faixa: Optional[Callable]):
    """`(ler_pagina, ler_faixa)` que desistem do motor **para o resto do livro**
    depois de `PAGINAS_SEM_RESPOSTA_ATE_DESISTIR` páginas seguidas sem resposta
    no prazo (`TesseractSemResposta`, F124).

    Desistir é levantar `MotorIndisponivel` sem chamar o motor, e os dois já
    sabem o que fazer com ela: a página registra e segue com a cadeia própria, e
    a faixa se desliga na primeira (`_ler_faixa_registrando`). O estado é do
    livro, e não da página, porque é o livro que pagaria o prazo página a
    página; e uma página que responde zera a conta.
    """
    from core.services.ocr_service import MotorIndisponivel, TesseractSemResposta

    estado = {"seguidas": 0, "motivo": ""}

    def desligado():
        if estado["motivo"]:
            raise MotorIndisponivel("Tesseract", estado["motivo"])

    def pagina(img):
        desligado()
        try:
            registros = ler_pagina(img)
        except TesseractSemResposta as erro:
            estado["seguidas"] += 1
            if estado["seguidas"] >= PAGINAS_SEM_RESPOSTA_ATE_DESISTIR:
                estado["motivo"] = (f"{erro} em {estado['seguidas']} páginas "
                                    f"seguidas; {_DESLIGADO_PELO_DISJUNTOR}")
            raise
        estado["seguidas"] = 0
        return registros

    def faixa(img):
        desligado()
        return ler_faixa(img)

    return (None if ler_pagina is None else pagina,
            None if ler_faixa is None else faixa)


class _DetalhesDaFaixa(tuple):
    """Detalhes compatíveis com a tupla antiga, com evidência opcional."""

    def __new__(cls, valores, metadata=None):
        objeto = super().__new__(cls, valores)
        objeto.metadata = metadata
        return objeto
