"""
A fusão, palavra a palavra, da leitura do modelo (a âncora) com a do motor de linha na extração
do livro: o lance alinhado e com as lacunas preenchidas, os espaços do motor, o lixo da trama
descartado e os glifos de xadrez preservados dentro da palavra.

Saiu do `core/livro.py` na PD-35, quando ele, com 4.580 linhas, foi repartido por assunto. O
`livro.py` reexporta cada nome daqui, e quem os importava de lá continua importando. O que os
testes trocam por `monkeypatch` no `livro` (e quem chama isso) ficou lá, porque a troca vale só
para quem busca o nome no `livro`.
"""

from __future__ import annotations

import re
from typing import List, Optional, Sequence, Tuple

from core import lexico, notacao
from core.box_model import BoxEntry
from core.livro_caixas import GLIFOS_DE_XADREZ
from core.livro_motor import (CONFIANCA_MINIMA_DA_PALAVRA, SOBREPOSICAO_MINIMA_DE_PALAVRA, _e_token_de_notacao,
                              _sobreposicao)

#: O que pode entrar num lance vindo do motor de linha: letra de casa ou de
#: peça em SAN, dígito, captura, promoção, xeque, mate, anotação e avaliação.
#: Figurina não — o motor não a tem —, e letra fora disto é lixo dele.
_ALFABETO_DO_LANCE = frozenset("abcdefgh12345678xKQRBNO+#!?=-–—.")


#: O traço que o motor escreve vira o da cadeia — o `–` de `+–`, que é o que o
#: livro imprime; o Tesseract devolve `—` ou `-` conforme o humor.
_TRACOS_DO_MOTOR = {"—": "–", "-": "–"}


def _alinhar_lance(ancora: Sequence[str], palavra: str) -> Optional[List[str]]:
    """Alinha os itens da âncora de um lance à palavra do motor, e devolve o
    que o motor leu em cada lacuna.

    `ancora` é a lista de itens do token: um caractere por item, `"\\0"` na
    lacuna (o box que a cadeia derrubou) e a figurina como está. A figurina e
    a lacuna são curingas de um ou dois caracteres do motor — o Tesseract
    escreve a figurina como uma ou duas letras (`Wf` para ♕) e a lacuna pode
    ser uma ligadura (`ex`). Programação dinâmica: troca, inserção e remoção
    custam 2; a figurina casa de graça; a lacuna que recebe algo custa 1 e a
    vazia (o motor também não viu) custa 2 — assim, no empate, a letra do
    motor vai para a figurina, e não para a lacuna ao lado dela. Devolve
    `None` quando a palavra não é esta — mais de um quinto de edições fora
    das lacunas.
    """
    n, m = len(ancora), len(palavra)
    INF = 10 ** 6
    custo = [[INF] * (m + 1) for _ in range(n + 1)]
    origem: List[List[Optional[Tuple[int, int]]]] = [[None] * (m + 1) for _ in range(n + 1)]
    custo[0][0] = 0
    for j in range(1, m + 1):
        custo[0][j] = 2 * j
        origem[0][j] = (0, j - 1)
    for i in range(1, n + 1):
        item = ancora[i - 1]
        lacuna = item == "\0"
        curinga = lacuna or item in GLIFOS_DE_XADREZ
        consumo = 1 if lacuna else 0
        for j in range(0, m + 1):
            melhor, de = custo[i - 1][j] + 2, (i - 1, j)          # remoção
            if j and custo[i][j - 1] + 2 < melhor:                # inserção
                melhor, de = custo[i][j - 1] + 2, (i, j - 1)
            if j:
                troca = consumo if curinga else (0 if palavra[j - 1] == item else 2)
                if custo[i - 1][j - 1] + troca < melhor:
                    melhor, de = custo[i - 1][j - 1] + troca, (i - 1, j - 1)
            if curinga and j >= 2 and custo[i - 1][j - 2] + consumo < melhor:
                melhor, de = custo[i - 1][j - 2] + consumo, (i - 1, j - 2)
            custo[i][j] = melhor
            origem[i][j] = de
    edicoes_fora = 0
    lidas: List[str] = []
    i, j = n, m
    while i or j:
        pi, pj = origem[i][j]
        if pi == i - 1 and i:
            item = ancora[i - 1]
            trecho = palavra[pj:j]
            if item == "\0":
                lidas.append(trecho)
            elif item not in GLIFOS_DE_XADREZ and trecho != item:
                edicoes_fora += 1
        elif pi == i:
            edicoes_fora += 1
        i, j = pi, pj
    lidas.reverse()
    if edicoes_fora > max(1, len(ancora) // 5):
        return None
    return lidas


def _preencher_lacunas_do_lance(token: str, indices: Sequence[int],
                                linha: Sequence[BoxEntry], caixas_usadas: set,
                                palavra: str) -> Optional[str]:
    """O lance com os boxes derrubados preenchidos pelo motor de linha.

    A cadeia derruba o caractere abaixo de `CONF_MINIMA`, e no lance isso é
    sistemático em dois lugares medidos: o `–` de `+–` (0,40–0,44 no Chess
    Evolution 1) e a ligadura `ex` de `exf4` (0,43). O box derrubado é a
    evidência de que há um glifo ali; o que ele é, o motor de linha diz
    melhor que a cadeia hesitando — e só entra o que cabe no alfabeto do
    lance, e só se o lance inteiro continuar com forma de lance.
    """
    if not palavra or not indices:
        return None
    primeiro, ultimo = min(indices), max(indices)
    larguras = sorted(b.x2 - b.x1 for b in linha) or [1]
    encostado = larguras[len(larguras) // 2] * 0.6
    derrubados = [j for j in range(primeiro, ultimo + 1) if j not in caixas_usadas]
    # A lacuna encostada ao token, de um lado ou do outro, também é dele:
    # o `–` de `+–` vem depois do último caractere lido.
    for j in (primeiro - 1, ultimo + 1):
        if (0 <= j < len(linha) and j not in caixas_usadas
                and (linha[j].x1 - linha[j - 1].x2 if j > primeiro
                     else linha[j + 1].x1 - linha[j].x2) < encostado):
            derrubados.append(j)
    if not derrubados:
        return None
    itens: List[str] = []
    por_box = {}
    for posicao, indice in enumerate(indices):
        por_box.setdefault(indice, []).append(token[posicao])
    ordem = sorted(set(indices) | set(derrubados))
    for j in ordem:
        itens.extend(por_box.get(j, ["\0"]))
    lidas = _alinhar_lance(itens, palavra)
    if lidas is None or not any(lidas):
        return None
    if any(c not in _ALFABETO_DO_LANCE for lida in lidas for c in lida):
        return None
    saida: List[str] = []
    k = 0
    for item in itens:
        if item == "\0":
            saida.append("".join(_TRACOS_DO_MOTOR.get(c, c) for c in lidas[k]))
            k += 1
        else:
            saida.append(item)
    novo = "".join(saida)
    return novo if novo != token and _e_token_de_notacao(novo) else None


def _lance_sem_casa(token: str) -> bool:
    """O token que é lance só pela figurina: sem casa e sem número de lance.

    `T♕`, `ex♕fange`, `♕` — a figurina que a cadeia vê num ponto de trama.
    O lance de verdade tem casa (`♘e4`), ou é o número dele (`2.♘` com a
    casa derrubada, que `_preencher_lacunas_do_lance` completa).
    """
    return (any(c in GLIFOS_DE_XADREZ for c in token)
            and notacao.RE_CASA.search(token) is None
            and not token[:1].isdigit())


#: As letras que um lance pode ter: a coluna e a captura. As de peça são
#: maiúsculas, e a figurina é o glifo; qualquer outra minúscula não é de lance.
_LETRAS_DE_LANCE = frozenset("abcdefghx")


def _figurina_dentro_de_palavra(token: str) -> bool:
    """O lance sem casa que é, na verdade, uma palavra com um glifo no meio.

    A cadeia lê o `Ag` de `D'Agostini`, no cabeçalho do *Xadrez Básico* (a
    fonte maior, com o traço fino partido na digitalização), como `♗x`, e o
    token `D'♗xostiii` passava por lance — tem figurina e não tem casa — e
    ficava com a âncora contra o `D'Agostini` do motor, em quase toda página
    ímpar. O lance sem casa de verdade é a figurina com a coluna ou a
    captura cuja casa caiu (`♘x`, `♘bd`, `♘bxd`): nenhuma letra fora de
    `a`–`h` e `x`. Duas ou mais delas (`o`, `s`, `t`, `i` em `♗xostiii`)
    fazem do token uma palavra, e ele vai ao motor como prosa — mas só onde
    o motor leu uma palavra confiante no mesmo lugar, como na trama.

    Sem dígito, porque palavra não tem: a linha do *A Estratégia no Xadrez*
    que a cadeia leu como um token só, de asteriscos, lances e prosa colados
    (`*e**7* *2*1**.♖**e*d**1* … *p*r*e*s**s*ã*o*`), também tem as letras,
    e mandá-la ao motor trocava o lixo com os lances dentro pela prosa sem
    eles.
    """
    if not _lance_sem_casa(token) or any(c.isdigit() for c in token):
        return False
    estranhas = sum(1 for c in token
                    if c.isalpha() and c.islower() and c not in _LETRAS_DE_LANCE)
    return estranhas >= 2


#: Onde o espaço do motor **não** entra num lance: entre a peça e a casa
#: (`♖d1`), entre a letra e o dígito da casa (`d1`), depois da captura
#: (`xd1`) e da promoção (`=♕`). O motor separa `(1` de `&d1!)` porque o
#: livro imprime `1 ♖d1!` com espaço; o que ele nunca separa, se separar, é
#: leitura errada dele, e o lance da âncora vale mais.
_NAO_PARTE_DEPOIS_DE = frozenset("KQRBNx=-–—" + "".join(sorted(GLIFOS_DE_XADREZ)))


#: E onde ele não entra pela pontuação: antes do ponto do número de lance, do
#: `!`/`?`, do xeque, do parêntese que fecha, da vírgula — e em volta do
#: traço, que é o do roque (`O-O`) e o do resultado (`1–0`, `½–½`): o motor
#: perde o traço fino com frequência e devolve duas palavras.
_PONTUACAO_QUE_COLA = frozenset(".!?)+#,;:…-–—")


def _espacos_do_motor(texto_token: str, caixas_do_token: Sequence[int],
                      linha: Sequence[BoxEntry],
                      palavras: Sequence[Tuple[float, float]]) -> str:
    """Repõe no lance o espaço que o motor viu e a cadeia não.

    O lance é da âncora, mas a régua do espaço da cadeia é a mediana da
    linha — numa célula de três boxes ela não diz nada, e `(1 ♖d1!)` sai
    `(1♖d1!)`. O motor tem as caixas das palavras dele: onde duas palavras
    do motor cobrem o mesmo token da âncora e o vão entre elas cai num vão
    entre dois boxes da âncora, ali havia espaço impresso. É evidência
    geométrica dos dois lados, e só ela: o token continua o da cadeia,
    caractere por caractere.
    """
    if " " in texto_token or len(caixas_do_token) != len(texto_token):
        return texto_token
    indices = [c for c in caixas_do_token if 0 <= c < len(linha)]
    if len(indices) < 2:
        return texto_token
    x1 = min(linha[i].x1 for i in indices)
    x2 = max(linha[i].x2 for i in indices)
    cobrem = sorted((px1, px2) for px1, px2 in palavras
                    if _sobreposicao(x1, x2, px1, px2) > 0
                    and min(x2, px2) - max(x1, px1) > 0)
    if len(cobrem) < 2:
        return texto_token
    vaos_do_motor = [(a[1], b[0]) for a, b in zip(cobrem, cobrem[1:])
                     if b[0] > a[1]]
    if not vaos_do_motor:
        return texto_token
    cortes = []
    for k in range(1, len(texto_token)):
        antes, depois = caixas_do_token[k - 1], caixas_do_token[k]
        if not (0 <= antes < len(linha) and 0 <= depois < len(linha)):
            continue
        if antes == depois:
            continue
        vao = (linha[antes].x2, linha[depois].x1)
        if vao[1] <= vao[0]:
            continue
        centro = (vao[0] + vao[1]) / 2.0
        if not any(inicio <= centro <= fim for inicio, fim in vaos_do_motor):
            continue
        anterior, atual = texto_token[k - 1], texto_token[k]
        if anterior in _NAO_PARTE_DEPOIS_DE or anterior in "(.,":
            continue
        # Espaço nunca vem antes de pontuação (`21 .♗xc6` não existe; o motor
        # leu `21 b` e o vão caiu antes do ponto), nem parte um número.
        if atual in _PONTUACAO_QUE_COLA or (anterior.isdigit() and atual.isdigit()):
            continue
        if anterior in "abcdefgh" and atual in "12345678":
            continue
        cortes.append(k)
    if not cortes:
        return texto_token
    partes = []
    ultimo = 0
    for k in cortes:
        partes.append(texto_token[ultimo:k])
        ultimo = k
    partes.append(texto_token[ultimo:])
    return " ".join(partes)


def _lixo_da_trama(palavra: str) -> bool:
    """A palavra do motor sem letra nem dígito, sobre trama, é a trama.

    No painel de conteúdo do Chess Evolution 1 (p. 47) o Tesseract devolve,
    entre as palavras impressas, o que fez dos pontos do meio-tom e da marca
    de verificação: `)` depois de `CHAPTER` (o `5` impresso), `-` depois de
    `pieces.`, `»`, `¥` e `'` no lugar do ✓, `! -..:` no fim da linha. Nada
    disso é texto, e a fusão punha na linha o que passava pela confiança
    (`CHAPTER )`, `pieces. -`). Pior: o `¥` que cobre a marca da âncora
    consumia o token dela, e o 🗸 que a cadeia tinha lido certo sumia —
    `_corrigir_prosa_contextual` já tirava o `¥` da linha pronta, tarde
    demais para a âncora. Fora da trama a palavra solta de pontuação fica
    como sempre ficou: o travessão entre nomes é do motor.
    """
    return not any(c.isalnum() for c in palavra)


#: O traço e a aspa de cada leitor num só, um caractere por um, para comparar as letras.
_MESMO_SINAL = str.maketrans({"–": "-", "—": "-", "‘": "'", "’": "'", "“": '"', "”": '"'})

#: As palavras de uma letra só, por idioma: o dicionário não as traz (`lexico.MIN_PARTE`).
_PALAVRAS_DE_UMA_LETRA = {"en": frozenset("aAI"), "pt": frozenset("aAeEoOàÀéÉ")}


def _separadas_pelo_motor(token: str, palavras: Sequence[str]) -> bool:
    """As `palavras` do motor são o `token` da âncora, letra por letra, com o espaço que falta?

    A primeira de cada par precisa de duas letras: `A.` + `Yusupov` e `4.` + `Transferência` são o
    nome e o item que o livro imprime colados.
    """
    return (len(palavras) > 1
            and "".join(palavras).translate(_MESMO_SINAL) == token.translate(_MESMO_SINAL)
            and all(sum(c.isalpha() for c in p) > 1 for p in palavras[:-1])
            and any(c.isalpha() for c in palavras[-1]))


def _separada_pela_ancora(palavra: str, tokens: Sequence[str],
                          lex: Optional["lexico.Lexico"], idioma: str) -> Optional[str]:
    """A `palavra` do motor com os espaços que a âncora viu nela, ou `None`.

    O dicionário decide, porque a âncora também parte a palavra boa (`j ust`, `fi nd`): a colada
    não pode existir, e cada pedaço tem de existir.
    """
    if lex is None or lex.vazio or len(tokens) < 2:
        return None
    if "".join(tokens).translate(_MESMO_SINAL) != palavra.translate(_MESMO_SINAL):
        return None
    inteira = lexico.nucleo(palavra)[0]
    if not inteira.isalpha() or lex.conhece(inteira):
        return None
    de_uma = _PALAVRAS_DE_UMA_LETRA.get(idioma, frozenset())
    for token in tokens:
        parte = lexico.nucleo(token)[0]
        if not (parte in de_uma if len(parte) < 2 else lex.conhece(parte)):
            return None
    pedacos, cursor = [], 0
    for token in tokens:
        pedacos.append(palavra[cursor:cursor + len(token)])
        cursor += len(token)
    return " ".join(pedacos)


def _fundir_por_palavra(texto: str, caixas: Sequence[int],
                        linha: Sequence[BoxEntry], detalhes, *,
                        so_lacunas: bool = False,
                        trama: bool = False,
                        lex: Optional["lexico.Lexico"] = None,
                        idioma: str = "en") -> Tuple[str, dict]:
    """Monta a linha token a token: lance da âncora, prosa do motor de linha.

    `texto` e `caixas` são os de `_texto_da_linha` — o caractere e o box de
    onde ele saiu —, e `detalhes` são as palavras do motor com as caixas delas,
    `(texto, confiança, (x1, y1, x2, y2))`. A caminhada é pela âncora, que é
    quem tem um item por box: cada token dela ou tem forma de lance e fica, ou
    é trocado pelas palavras do motor que ocupam o mesmo lugar em x. A palavra
    do motor que não coincide com token nenhum entra no lugar dela — é o
    caractere que a confiança derrubou, e que o motor ainda leu. Duas ficam
    de fora: a que está abaixo de `CONFIANCA_MINIMA_DA_PALAVRA`, que é o lance
    que o motor leu sem a figurina, e a que está fora da faixa vertical da
    linha, porque um registro do Tesseract às vezes traz duas linhas impressas
    dentro de uma.

    O lance fica com a âncora, mas **as lacunas dele são preenchidas pelo
    motor** (`_preencher_lacunas_do_lance`): o box derrubado pela confiança
    dentro do lance, ou encostado a ele, recebe o que o motor leu ali, se
    couber no alfabeto do lance. Para isso vale a palavra fraca do motor —
    o lance sem figurina sai dele a 0,3 —, que para a prosa fica de fora.
    Com `so_lacunas` é só isto que acontece: é o que a linha só de notação
    pede ao motor, e nada mais.

    Com `trama` a linha está sobre meio-tom, e **o lance sem casa vai para o
    motor como prosa** (`_lance_sem_casa`): a figurina ali é o que a cadeia
    fez de um ponto de trama — `T♕` para `Two`, `ex♕fange` para `exchange`
    —, e como lance ela ficava com a âncora e nunca passava pelo motor, que
    lê a faixa limpa a 0,7–0,96. O lance com casa continua sendo da âncora,
    trama ou não. Fora da trama nada muda: a figurina solta na prosa (`the
    ♘ is strong`) é da cadeia, que é a única que a escreve.

    Por fim, o token de lance ainda pode ganhar de volta **o espaço que só o
    motor viu** (`_espacos_do_motor`): a régua de espaço da cadeia é a
    mediana da linha, e numa célula de poucos boxes ela cola `(1 ♖d1!)` em
    `(1♖d1!)` — o motor tem as caixas das duas palavras e enxerga o vão que a
    régua não vê. Só onde o vão dele cai num vão entre boxes da âncora, e
    nunca antes de pontuação nem entre peça e casa.

    **Na prosa, o espaço também vem de quem o viu** (PD-41). A palavra fraca do
    motor não troca a da âncora, mas separa a que ela colou, se as letras são as
    mesmas (`_separadas_pelo_motor`): `rook` e `is` a 0,12 saíam `rookis`. E a
    que o motor colou (`atempo`, `witha`) ganha os espaços da âncora, se o
    dicionário `lex` confirma (`_separada_pela_ancora`).
    """
    y_topo = min(b.y1 for b in linha)
    y_base = max(b.y2 for b in linha)
    palavras = []
    todas = []
    fora_da_faixa = fracas = lixo_da_trama = 0
    for detalhe in detalhes:
        if len(detalhe) < 3:
            continue
        palavra = str(detalhe[0] or "").strip()
        caixa = detalhe[2]
        if not palavra or len(caixa) < 4:
            continue
        if trama and _lixo_da_trama(palavra):
            lixo_da_trama += 1
            continue
        x1, y1, x2, y2 = (float(v) for v in caixa[:4])
        if _sobreposicao(y_topo, y_base, y1, y2) < SOBREPOSICAO_MINIMA_DE_PALAVRA:
            fora_da_faixa += 1
            continue
        todas.append((x1, x2, palavra))
        if float(detalhe[1] or 0.0) < CONFIANCA_MINIMA_DA_PALAVRA:
            fracas += 1
            continue
        palavras.append((x1, x2, palavra))
    palavras.sort()
    todas.sort()
    if so_lacunas:
        palavras = []
    estatisticas = {"tokens_da_ancora": 0, "palavras_do_motor": 0,
                    "palavras_fora_da_faixa": fora_da_faixa,
                    "palavras_fracas": fracas, "lacunas_preenchidas": 0,
                    "lixo_da_trama": lixo_da_trama}
    if not todas:
        return texto, estatisticas

    caixas_usadas = {c for c in caixas if c >= 0}
    tokens = []
    for token in re.finditer(r"\S+", texto):
        ordem = [caixas[k] for k in range(token.start(), token.end())
                 if k < len(caixas) and 0 <= caixas[k] < len(linha)]
        if not ordem:
            continue
        x1 = min(linha[i].x1 for i in ordem)
        x2 = max(linha[i].x2 for i in ordem)
        sobrepostas = [j for j, (px1, px2, _p) in enumerate(palavras)
                       if _sobreposicao(x1, x2, px1, px2)
                       >= SOBREPOSICAO_MINIMA_DE_PALAVRA]
        texto_token = token.group(0)
        e_lance = _e_token_de_notacao(texto_token)
        if e_lance:
            vizinhas = "".join(p for px1, px2, p in todas
                               if _sobreposicao(x1, x2, px1, px2)
                               >= SOBREPOSICAO_MINIMA_DE_PALAVRA)
            preenchido = _preencher_lacunas_do_lance(
                texto_token, ordem, linha, caixas_usadas, vizinhas)
            if preenchido is not None:
                texto_token = preenchido
                estatisticas["lacunas_preenchidas"] += 1
            if not so_lacunas:
                espacado = _espacos_do_motor(
                    texto_token, [caixas[k] for k in range(token.start(), token.end())
                                  if k < len(caixas)],
                    linha, [(px1, px2) for px1, px2, _p in todas])
                if espacado != texto_token:
                    texto_token = espacado
                    estatisticas["espacos_do_motor"] = (
                        estatisticas.get("espacos_do_motor", 0) + 1)
            # Depois de preencher: o `♘xe` com o `4` derrubado ganha a casa
            # e continua lance. O que não ganhou, sobre trama, é prosa — e
            # só quando o motor leu alguma coisa ali; sem palavra do motor
            # a âncora é o que existe, de qualquer jeito.
            if trama and sobrepostas and _lance_sem_casa(texto_token):
                e_lance = False
                estatisticas["lances_sem_casa"] = (
                    estatisticas.get("lances_sem_casa", 0) + 1)
            elif sobrepostas and _figurina_dentro_de_palavra(texto_token):
                e_lance = False
                estatisticas["figurinas_na_palavra"] = (
                    estatisticas.get("figurinas_na_palavra", 0) + 1)
        elif not sobrepostas:
            doutras = [p for px1, px2, p in todas
                       if _sobreposicao(x1, x2, px1, px2) >= SOBREPOSICAO_MINIMA_DE_PALAVRA]
            if _separadas_pelo_motor(texto_token, doutras):
                texto_token = " ".join(doutras)
                estatisticas["coladas_separadas"] = estatisticas.get("coladas_separadas", 0) + 1
        tokens.append((x1, texto_token, sobrepostas, e_lance))

    da_ancora: dict = {}
    for _x1, token, sobrepostas, e_lance in tokens:
        for j in sobrepostas:
            da_ancora.setdefault(j, []).append(None if e_lance else token)
    for j, partes in da_ancora.items():
        separada = (None if None in partes
                    else _separada_pela_ancora(palavras[j][2], partes, lex, idioma))
        if separada:
            palavras[j] = (*palavras[j][:2], separada)
            estatisticas["coladas_separadas"] = estatisticas.get("coladas_separadas", 0) + 1

    itens = []
    consumida_por: dict = {}
    # A palavra do motor que toca um lance é do lance, antes de qualquer
    # prosa olhar para ela: o Tesseract às vezes cola os dois (`after:25.g4?`),
    # e usá-la na prosa escreveria o lance duas vezes.
    for _x1, _token, sobrepostas, e_lance in tokens:
        if e_lance:
            for j in sobrepostas:
                consumida_por.setdefault(j, "ancora")
    for x1, token, sobrepostas, e_lance in tokens:
        if e_lance:
            itens.append((x1, token))
            estatisticas["tokens_da_ancora"] += 1
            continue
        novas = [j for j in sobrepostas if j not in consumida_por]
        if novas:
            for j in novas:
                itens.append((palavras[j][0], palavras[j][2]))
                consumida_por[j] = "motor"
            estatisticas["palavras_do_motor"] += len(novas)
        elif not sobrepostas or all(consumida_por[j] == "ancora"
                                    for j in sobrepostas):
            # Sem palavra do motor neste lugar — ou a que havia foi para um
            # lance vizinho —, a âncora é o que existe.
            itens.append((x1, token))
            estatisticas["tokens_da_ancora"] += 1
        # Todas consumidas por um token de prosa anterior: é a segunda metade
        # de uma palavra que o motor leu inteira, e ela já saiu.
    for j, (px1, _px2, palavra) in enumerate(palavras):
        if j not in consumida_por:
            itens.append((px1, palavra))
            estatisticas["palavras_do_motor"] += 1
    itens.sort(key=lambda item: item[0])
    return " ".join(texto_item for _x, texto_item in itens), estatisticas


def _casar_linha_ocr(linha: Sequence[BoxEntry], registros, usados: set[int]):
    """Encontra a linha do OCR de página que cobre os mesmos boxes.

    O detector interno continua sendo a autoridade sobre a geometria. O OCR de
    contexto só fornece a palavra e, por isso, a associação exige interseção
    vertical e horizontal. Isso evita que uma linha da coluna vizinha seja
    aplicada silenciosamente, algo especialmente importante em livros de duas
    colunas.
    """
    if not linha:
        return None
    x1 = min(b.x1 for b in linha)
    y1 = min(b.y1 for b in linha)
    x2 = max(b.x2 for b in linha)
    y2 = max(b.y2 for b in linha)
    largura = max(1, x2 - x1)
    altura = max(1, y2 - y1)
    melhor = None
    melhor_pontuacao = -1.0
    for indice, registro in enumerate(registros):
        if indice in usados or len(registro) < 3:
            continue
        _texto, confianca, caixa = registro[:3]
        if len(caixa) < 4:
            continue
        rx1, ry1, rx2, ry2 = caixa[:4]
        ix = max(0, min(x2, rx2) - max(x1, rx1))
        iy = max(0, min(y2, ry2) - max(y1, ry1))
        if iy < 0.25 * altura or ix < 0.10 * largura:
            continue
        cobertura_x = ix / largura
        cobertura_y = iy / altura
        distancia = abs((rx1 + rx2) / 2 - (x1 + x2) / 2) / largura
        pontuacao = 2.0 * cobertura_y + cobertura_x - 0.15 * distancia
        if pontuacao > melhor_pontuacao:
            melhor_pontuacao = pontuacao
            melhor = (indice, str(_texto or "").strip(), float(confianca or 0.0))
    return melhor


#: O vão que separa a coluna vizinha da linha, entre duas palavras do motor, em larguras medianas de box. No
#: Yusupov a legenda e o texto ao lado estão a mais de 6; duas palavras da mesma linha, a menos de 2.
VAO_DE_OUTRA_COLUNA = 3.0


def _partir_registro_na_coluna(registro, linha: Sequence[BoxEntry], colunas: Sequence[Tuple[int, int]],
                               tabuleiros: Sequence[Tuple[int, int, int, int]] = ()):
    """`(o registro só com o que é desta linha, o resto ou None)`.

    O Tesseract lê a página inteira, e na coluna estreita de diagramas ao lado do texto ele junta as duas
    numa linha só: `Contents` com `Bishop endings`, a legenda `Diagram 16-9` com o lance da direita, as
    coordenadas `abcdefgh` com a prosa, e até o desenho do tabuleiro lido como letra (`WY If`). O registro
    casava com a linha da direita pela altura, e a fusão punha no texto toda palavra que não coincidia com
    nada (PD-48).

    Sai a palavra dentro de um tabuleiro, e sai o grupo de palavras que está fora da coluna da linha (a
    união das que ela toca) **e** separado por um vão de `VAO_DE_OUTRA_COLUNA`. Só a coluna não basta: o
    segmentador às vezes parte numa calha a linha que a atravessa (o cabeçalho do Attacking Manual, a p. 192
    do Darcy Lima), e ali a palavra seguinte, a um espaço de distância, é da mesma linha impressa. O resto
    volta como registro próprio: é a linha da coluna vizinha, que ainda vai procurar por ele. O registro sem
    caixa de palavra, e o que não tem o que tirar, voltam como vieram.
    """
    detalhes = registro[3] if len(registro) > 3 else ()
    if not linha or not detalhes or any(len(d) < 3 or len(d[2]) < 4 for d in detalhes):
        return registro, None
    x1, x2 = min(b.x1 for b in linha), max(b.x2 for b in linha)
    dela = [c for c in colunas if c[0] < x2 and c[1] > x1]
    inicio, fim = min([x1] + [c[0] for c in dela]), max([x2] + [c[1] for c in dela])
    larguras = sorted(b.x2 - b.x1 for b in linha)
    vao = VAO_DE_OUTRA_COLUNA * larguras[len(larguras) // 2]

    def centro(k: int) -> Tuple[float, float]:
        caixa = detalhes[k][2]
        return (caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2

    def no_tabuleiro(k: int) -> bool:
        x, y = centro(k)
        return any(t[0] < x < t[2] and t[1] < y < t[3] for t in tabuleiros)

    fora = {k for k in range(len(detalhes)) if no_tabuleiro(k)}
    grupos: List[List[int]] = []
    pe = 0.0
    for k in sorted(set(range(len(detalhes))) - fora, key=lambda k: detalhes[k][2][0]):
        if not grupos or detalhes[k][2][0] - pe > vao:
            grupos.append([])
            pe = detalhes[k][2][2]
        grupos[-1].append(k)
        pe = max(pe, detalhes[k][2][2])
    for grupo in grupos:
        if not any(inicio <= centro(k)[0] <= fim for k in grupo):
            fora.update(grupo)
    if not fora:
        return registro, None

    def juntar(indices):
        palavras = [detalhes[k] for k in indices]
        if not palavras:
            return "", 0.0, registro[2], ()
        caixas = [d[2] for d in palavras]
        return (" ".join(str(d[0]) for d in palavras),
                sum(float(d[1] or 0.0) for d in palavras) / len(palavras),
                (min(c[0] for c in caixas), min(c[1] for c in caixas),
                 max(c[2] for c in caixas), max(c[3] for c in caixas)), tuple(palavras))

    return juntar([k for k in range(len(detalhes)) if k not in fora]), juntar(sorted(fora))


_PALAVRAS_CURTAS_OCR = frozenset(
    "a an and as at be by do for he if in is it no of on or so the to we".split()
)


def _parece_fragmento_ocr(linha: Sequence[BoxEntry], texto: str,
                          registros) -> bool:
    """Identifica sobra curta do detector interno coberta por uma linha OCR.

    Em fontes ornamentadas uma única linha como ``Solutions`` pode ser
    quebrada pelo detector de glifos em ``S0l``/``u``/``tl0ns``. O registro do
    Tesseract já cobre a faixa inteira, mas o contrato de uso único deixa as
    sobras no fallback neural. Palavras curtas reais e lances continuam
    protegidos por listas/réguas explícitas.
    """
    valor = str(texto or "").strip()
    if not valor or len(valor) > 5 or valor.casefold() in _PALAVRAS_CURTAS_OCR:
        return False
    if (any(char in GLIFOS_DE_XADREZ for char in valor)
            or re.search(r"[a-h][1-8]", valor, re.IGNORECASE)):
        return False
    return _casar_linha_ocr(linha, registros, set()) is not None


def _preservar_glifos_de_xadrez(texto_base: str, texto_contextual: str) -> str:
    """Põe os glifos reconhecidos pela rede especializada na prosa contextual.

    Tesseract é muito forte em letras, mas não possui as peças Unicode do
    livro no seu modelo latino: normalmente escreve ``Q``/``B``/``N`` no lugar
    delas. A posição relativa na linha é estável o bastante para substituir o
    caractere correspondente, sem trocar a frase inteira pelo OCR de glifo.
    """
    contextual = str(texto_contextual or "").strip()
    base = str(texto_base or "")
    # A CNN de glifos pode confundir uma letra maiúscula com uma peça quando
    # ela aparece isolada (por exemplo, ``♔idy`` para ``Saidy``). Só levamos a
    # peça para a prosa contextual quando o mesmo token tem a forma de uma
    # jogada: uma casa de xadrez, um número de lance ou uma promoção.
    pecas = []
    deslocamento = 0
    for token in re.findall(r"\S+", base):
        tem_casa = bool(re.search(r"[a-h][1-8]", token, re.IGNORECASE))
        tem_lance = bool(re.search(r"\d", token))
        if tem_casa or tem_lance:
            for indice, char in enumerate(token):
                if char in GLIFOS_DE_XADREZ:
                    pecas.append((deslocamento + indice, char))
        deslocamento += len(token)
    if not pecas or not contextual:
        return contextual
    posicoes = [indice for indice, char in enumerate(contextual) if not char.isspace()]
    if not posicoes:
        return contextual
    saida = list(contextual)
    total_base = max(1, len(base.replace(" ", "")) - 1)
    total_contexto = len(posicoes) - 1
    anteriores = set()
    for indice, char in pecas:
        alvo = round(indice * total_contexto / total_base)
        alvo = max(0, min(total_contexto, alvo))
        # Mantém a ordem mesmo quando duas peças caem no mesmo ponto devido a
        # uma leitura contextual mais curta.
        while alvo in anteriores and alvo < total_contexto:
            alvo += 1
        anteriores.add(alvo)
        saida[posicoes[alvo]] = char
    return "".join(saida)


def _preservar_glifos_por_palavra(
        texto_base: str, texto_contextual: str,
        glifos: Sequence[Tuple[int, float, str]], detalhes=()) -> str:
    """Mescla as peças internas na palavra contextual correspondente.

    A versão antiga distribuía todos os glifos pela linha inteira. Isso era
    frágil: uma diferença de uma palavra no Tesseract deslocava todas as
    peças seguintes para outra palavra. Aqui a coordenada horizontal do box
    especializado escolhe primeiro a palavra do OCR contextual e só então a
    posição relativa dentro dela.

    ``glifos`` contém posição no texto interno, centro X na página e caractere.
    ``detalhes`` é a sequência opcional de palavras do Tesseract, no formato
    ``(texto, confiança, (x1, y1, x2, y2))``. A coordenada escolhe a palavra e
    a posição dentro do box escolhe o caractere. Sem detalhes, conservamos o
    algoritmo antigo para manter compatibilidade com leitores externos.
    """
    if not detalhes:
        return _preservar_glifos_de_xadrez(texto_base, texto_contextual)
    contextual = str(texto_contextual or "").strip()
    if not contextual or not glifos:
        return contextual

    # Só peças dentro de tokens que têm evidência de nota ou lance entram na
    # mescla. Sem esta guarda, uma classificação isolada de uma letra comum
    # (por exemplo, o S de ``Saidy``) poderia virar uma peça Unicode.
    tokens_base = list(re.finditer(r"\S+", str(texto_base or "")))
    glifos_validos = []
    for posicao, centro_x, glifo in glifos:
        token = next((achado for achado in tokens_base
                      if achado.start() <= posicao < achado.end()), None)
        if token is None:
            continue
        palavra = token.group(0)
        if (re.search(r"[a-h][1-8]", palavra, re.IGNORECASE)
                or re.search(r"\d", palavra)):
            glifos_validos.append((float(centro_x), glifo, posicao))
    if not glifos_validos:
        return contextual

    palavras = []
    cursor = 0
    for detalhe in detalhes:
        if len(detalhe) < 3:
            continue
        palavra = str(detalhe[0] or "").strip()
        caixa = detalhe[2]
        if not palavra or len(caixa) < 4:
            continue
        inicio = contextual.find(palavra, cursor)
        if inicio < 0:
            # O Tesseract pode devolver uma palavra com pontuação diferente;
            # a ordem ainda é útil, então não força uma posição inexistente.
            inicio = cursor
        fim = min(len(contextual), inicio + len(palavra))
        palavras.append((inicio, fim, palavra, tuple(float(v) for v in caixa[:4])))
        cursor = fim
    if not palavras:
        return contextual

    saida = list(contextual)
    ocupados = set()
    for centro_x, glifo, posicao in glifos_validos:
        candidatos = []
        for indice, (inicio, fim, palavra, caixa) in enumerate(palavras):
            x1, _y1, x2, _y2 = caixa
            largura = max(1.0, x2 - x1)
            distancia = 0.0 if x1 <= centro_x <= x2 else min(
                abs(centro_x - x1), abs(centro_x - x2)) / largura
            # Uma peça não pode saltar para uma coluna muito distante. A
            # tolerância cobre pequenas diferenças entre os boxes internos e
            # o box de palavra do Tesseract, sem atravessar a coluna vizinha.
            if distancia <= 1.25:
                candidatos.append((distancia, indice, inicio, fim, palavra, caixa))
        if not candidatos:
            continue
        escolhido_candidato = min(candidatos)
        _distancia, indice, inicio, fim, palavra, caixa = escolhido_candidato
        # O detector interno às vezes não abre espaço entre ``35...`` e a
        # jogada seguinte, enquanto o Tesseract abre. Nessa fronteira o box da
        # peça pode ainda tocar o token puramente numérico; se há um token à
        # direita próximo, ele é a jogada correta e não o número do lance.
        if (re.fullmatch(r"\d+[.]*", palavra)
                and posicao > 0
                and str(texto_base)[posicao - 1] in ".0123456789"):
            a_direita = [item for item in candidatos if item[2] > inicio
                         and item[2] <= fim + 60]
            if a_direita:
                escolhido_candidato = min(
                    a_direita, key=lambda item: (item[2] - inicio, item[0]))
                _distancia, indice, inicio, fim, palavra, caixa = \
                    escolhido_candidato
        x1, _y1, x2, _y2 = caixa
        alvos = [i for i in range(inicio, fim)
                 if not contextual[i].isspace()]
        if not alvos:
            continue
        # A posição relativa no box da palavra escolhe o caractere. O índice
        # usa também pontuação: em ``37...@h8`` o ``@`` é a leitura contextual
        # da peça e, em ``35.Qh2``, a peça está depois de ``35.``. Usar apenas
        # letras/números deslocaria ambos os casos. ``floor`` modela as faixas
        # de cada caractere melhor que ``round`` para o pequeno box de uma peça
        # no início de ``Wh5t``.
        x1, _y1, x2, _y2 = caixa
        proporcao = max(0.0, min(0.999999,
                                 (centro_x - x1) / max(1.0, x2 - x1)))
        inicio_promocao = palavra.rfind("=")
        if inicio_promocao >= 0:
            depois_do_igual = [item for item in alvos
                               if item > inicio + inicio_promocao]
            alvo = depois_do_igual[0] if depois_do_igual else alvos[-1]
        else:
            alvo = alvos[int(proporcao * len(alvos))]
        # Duas caixas internas podem cair no mesmo caractere em uma palavra
        # curta (``Qh5+``). Procura a posição vizinha antes de desistir.
        ordem = sorted(alvos, key=lambda item: abs(item - alvo))
        escolhido = next((item for item in ordem if item not in ocupados), None)
        if escolhido is None:
            continue
        saida[escolhido] = glifo
        ocupados.add(escolhido)
    return "".join(saida)
