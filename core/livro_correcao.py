"""
As correções do texto da linha na extração do livro: a letra que o segmentador partiu (PD-20),
a palavra de prosa reparada pela camada do PDF (PD-14), os remendos de frase, o lance descritivo,
o traço colado, a prosa normalizada, e as medidas e os inícios levados ao texto corrigido.

Saiu do `core/livro.py` na PD-35, quando ele, com 4.580 linhas, foi repartido por assunto. O
`livro.py` reexporta cada nome daqui, e quem os importava de lá continua importando. O que os
testes trocam por `monkeypatch` no `livro` (e quem chama isso) ficou lá, porque a troca vale só
para quem busca o nome no `livro`.
"""

from __future__ import annotations

import itertools
import logging
import re
from difflib import SequenceMatcher
from math import nan
from typing import List, Optional, Sequence, Tuple

from core import lexico, negrito
from core.alfabeto import idioma_normalizado
from core.livro_caixas import _ERROS_OCR_FREQUENTES, GLIFOS_DE_XADREZ
from core.livro_motor import _e_token_de_notacao
from core.log import logger, uma_vez
from core.pagina import PaginaExtraida, Paragrafo

log = logger(__name__)


#: As junções que o segmentador faz ao partir uma letra larga em duas — e as
#: que a cadeia própria lê no lugar dela (PD-20). Medido nas aberturas de lição
#: do Yusupov *Chess Evolution 1* (p. 9, 19, 29, 37, 47, 57), cuja prosa está
#: sobre trama: `tlie`, `vvith`, `niake`, `bisliop`, `qLieen`, `diagona[`,
#: `veryr`. `tl`→`d` e `cl`→`d` ficaram de fora: medidos, davam `itlf`→`idf` e
#: tornavam `tlie` ambíguo entre `the` e `die`; e `ii`→`u` dava `niide`→`nude`.
JUNCOES_DO_SEGMENTADOR = (("li", "h"), ("vv", "w"), ("ni", "m"), ("rn", "m"),
                          ("Li", "u"), ("[", "l"), ("yr", "y"))


#: Quão comum a palavra corrigida tem de ser (`wordfreq.zipf_frequency`). Com
#: 3,0 passavam `tlier`→`ther`, `vrn`→`vm`, `riinible`→`rumble`; com 3,5 sobra
#: `niar`→`mar`, uma em 175 trocas no Yusupov.
#:
#: **E a frequência sozinha não separa o vocabulário do livro**: `pawns` tem
#: 2,99, `rook` 3,10 e `diagonal` 3,36, no meio de `ther` (3,10), `vm` (3,22) e
#: `rumble` (3,43). O termo de xadrez passa pela lista do domínio
#: (`TERMOS_DA_JUNCAO`), e não pela frequência.
FREQUENCIA_MINIMA_DA_JUNCAO = 3.5


#: Os termos de xadrez que a junção aceita abaixo da frequência mínima: os de
#: `ocr_language.TERMOS_XADREZ` e os do tabuleiro que ela não tem. O plural em
#: `s` vale pelo singular.
TERMOS_DA_JUNCAO = frozenset({
    "diagonal", "file", "rank", "square", "stalemate", "fianchetto", "mating",
    "opposition", "outpost", "blockade", "exchange", "promotion", "zwischenzug",
})


def _variantes_de_juncao(palavra: str) -> set:
    """Toda troca de até três junções que não se sobrepõem."""
    posicoes = []
    for de, para in JUNCOES_DO_SEGMENTADOR:
        inicio = palavra.find(de)
        while inicio >= 0:
            posicoes.append((inicio, inicio + len(de), para))
            inicio = palavra.find(de, inicio + 1)
    saida = set()
    for k in range(1, min(3, len(posicoes)) + 1):
        for combo in itertools.combinations(sorted(posicoes), k):
            if any(a[1] > b[0] for a, b in zip(combo, combo[1:])):
                continue
            partes, ultimo = [], 0
            for inicio, fim, para in combo:
                partes.append(palavra[ultimo:inicio] + para)
                ultimo = fim
            partes.append(palavra[ultimo:])
            saida.add("".join(partes))
    return saida


def _corrigir_juncoes(texto: str, lex, idioma: str = "en") -> str:
    """
    Desfaz a letra que o segmentador partiu em duas (PD-20): `tlie` → `the`,
    `vvith` → `with`, `pavvn` → `pawn`.

    Só em palavra que o léxico **não** conhece, e só quando **uma** variante,
    e uma só, é palavra conhecida e comum (`FREQUENCIA_MINIMA_DA_JUNCAO`) com
    três letras ou mais. Nome de jogador que o léxico não tem (`Nimzowitsch`)
    não vira nada, porque a variante dele também não existe; e a palavra que o
    léxico conhece nunca é tocada. Sem léxico, ou sem `wordfreq`, é o texto de
    antes.

    É das linhas que ficam com a cadeia própria (`origem == "glyph"`), onde a
    correção aproximada do `_corrigir_prosa_contextual` fica desligada de
    propósito: ali o que se desfaz é um erro de segmentação com forma
    conhecida, e não uma palavra parecida qualquer.
    """
    if not texto or lex is None or getattr(lex, "vazio", True):
        return texto
    try:
        from wordfreq import zipf_frequency
    except Exception:
        uma_vez(log, "wordfreq-juncoes", logging.WARNING,
                "sem o wordfreq, a correção das junções do segmentador (PD-20) está desligada")
        return texto
    chave = "pt" if idioma_normalizado(idioma) == "pt" else "en"
    from core.ocr_language import TERMOS_XADREZ as termos

    def corrigir(achado: "re.Match[str]") -> str:
        palavra = achado.group(0)
        if len(palavra) < 3 or not any(de in palavra for de, _ in JUNCOES_DO_SEGMENTADOR):
            return palavra
        if lex.conhece(palavra):
            return palavra
        def do_dominio(v: str) -> bool:
            base = v.lower()
            return (base in termos or base in TERMOS_DA_JUNCAO
                    or (base.endswith("s") and (base[:-1] in termos
                                                or base[:-1] in TERMOS_DA_JUNCAO)))

        boas = {v for v in _variantes_de_juncao(palavra)
                if len(v) >= 3 and lex.conhece(v)
                and (do_dominio(v) or zipf_frequency(v.lower(), chave)
                     >= FREQUENCIA_MINIMA_DA_JUNCAO)}
        return boas.pop() if len(boas) == 1 else palavra

    return re.sub(r"[A-Za-zÀ-ÿ\[]+", corrigir, texto)


#: Quanto a palavra da camada tem de se parecer com a lida para a trocar
#: (`difflib.SequenceMatcher.ratio`, PD-14). Medido nas três páginas do corpus
#: de referência com camada ClearScan (`scripts/medir_prosa_da_camada.py`):
#: sem trava, o alinhamento que cruza colunas trocava a palavra desconhecida
#: por uma conhecida de outro lugar, e a p. 34 do Yusupov piorava de 3,28% para
#: 5,74% de CER na prosa; com 0,5, nenhuma página piora, e com 0,7 a p. 47
#: devolve metade do ganho.
SEMELHANCA_DA_CAMADA = 0.5


#: A pontuação de frase que a ponta da palavra do OCR mantém quando o núcleo
#: vem da camada. Outra ponta — o `1` de `reciproca1`, o `()` de `()therwise`
#: — é pedaço da letra mal lida, e sai a ponta da camada no lugar dela.
PONTUACAO_DE_FRASE = frozenset(".,;:!?")


def _pontas_casam(lido: str, outro: str) -> bool:
    """As duas palavras se encaixam de ponta a ponta (PD-14)?

    Recusa o par em que uma delas tem duas letras ou mais **sobrando** numa
    ponta que a outra não tem: é pedaço, e não leitura errada. Na listagem do
    Nunn e do Yusupov era `ofstud` → `study` (sumia o `of`), `theresult` →
    `result`, `J.Nunn` → `Nunn`, `Zamodiakin` → `akin` — e no outro sentido
    `lity` → `possibility`, que duplicaria o `possibi` da linha de cima. A troca
    de letra por letra (`hrstly` → `firstly`, `h` por `fi`) sobra dos dois lados
    e passa.
    """
    from difflib import SequenceMatcher

    blocos = [b for b in SequenceMatcher(None, lido.lower(), outro.lower())
              .get_matching_blocks() if b.size]
    if not blocos:
        return False
    primeiro, ultimo = blocos[0], blocos[-1]
    cabeca = (primeiro.a, primeiro.b)
    cauda = (len(lido) - ultimo.a - ultimo.size, len(outro) - ultimo.b - ultimo.size)
    for sobra_lido, sobra_outro in (cabeca, cauda):
        if (sobra_lido >= 2 and sobra_outro == 0) or (sobra_outro >= 2 and sobra_lido == 0):
            return False
    return True


def reparar_pela_camada(pagina: "PaginaExtraida", texto_da_camada: str,
                        lex) -> int:
    """
    Conserta a palavra de prosa que o OCR leu e o léxico não conhece com a da
    camada do ClearScan, alinhada a ela (PD-14). Devolve quantas trocou.

    A F110 registrou o que o ClearScan deixa no PDF: prosa quase limpa e
    notação ilegível. A página inteira da camada perde para o OCR — a notação
    dela é lixo, e a ordem de leitura dela cruza colunas e tabelas —, mas a
    palavra dela ganha onde o OCR errou. Trocar só essa palavra, e só com as
    três travas, é o que a medida sustentou: prosa de 13,29% para 8,76% de CER
    nas três páginas, e nenhuma pior.

    As travas: a palavra lida é de prosa (`_dominio_do_token`), o léxico não a
    conhece, a da camada ele conhece, e as duas se parecem
    (`SEMELHANCA_DA_CAMADA`). Troca-se só o núcleo — a pontuação das pontas é
    a que o OCR leu —, e os vetores do parágrafo (`pesos`, `lacunas`, os
    começos de linha) andam junto.
    """
    from difflib import SequenceMatcher

    from core.ocr_ab import _dominio_do_token, alinhar_tokens, normalizar_tipografia

    if lex is None or getattr(lex, "vazio", True) or not texto_da_camada:
        return 0
    da_camada = normalizar_tipografia(texto_da_camada).split()
    if not da_camada:
        return 0

    # Os tokens da página, com de onde vieram: (parágrafo, índice do token).
    paragrafos = [b for b in pagina.blocos if isinstance(b, Paragrafo)]
    origem, lidos = [], []
    for k, p in enumerate(paragrafos):
        for j, token in enumerate(p.texto.split(" ")):
            if token:
                origem.append((k, j))
                normal = normalizar_tipografia(token).split()
                lidos.append(normal[0] if len(normal) == 1 else token)

    trocas: dict = {}
    posicao = 0
    for lido, da_outra in alinhar_tokens(lidos, da_camada):
        if lido is None:
            continue
        indice = posicao
        posicao += 1
        if da_outra is None or _dominio_do_token(lido) != "prose":
            continue
        nucleo_lido, ini = lexico.nucleo(lido)
        nucleo_outro, _ini = lexico.nucleo(da_outra)
        if (not nucleo_lido or not nucleo_outro or nucleo_lido == nucleo_outro
                or lex.conhece(nucleo_lido) or not lex.conhece(nucleo_outro)):
            continue
        if (SequenceMatcher(None, nucleo_lido.lower(),
                            nucleo_outro.lower()).ratio() < SEMELHANCA_DA_CAMADA
                or not _pontas_casam(nucleo_lido, nucleo_outro)):
            continue
        trocas[origem[indice]] = da_outra

    for k, p in enumerate(paragrafos):
        tokens = p.texto.split(" ")
        mudou = False
        for j, token in enumerate(tokens):
            novo = trocas.get((k, j))
            if novo is None:
                continue
            nucleo_lido, ini = lexico.nucleo(token)
            nucleo_novo, ini_novo = lexico.nucleo(novo)
            antes, depois = token[:ini], token[ini + len(nucleo_lido):]
            antes_novo = novo[:ini_novo]
            depois_novo = novo[ini_novo + len(nucleo_novo):]
            # A ponta do OCR fica se é pontuação de frase ou se a camada tem a
            # mesma; senão é pedaço de letra, e fica a da camada.
            if antes != antes_novo and not set(antes) <= PONTUACAO_DE_FRASE:
                antes = antes_novo
            if depois != depois_novo and not set(depois) <= PONTUACAO_DE_FRASE:
                depois = depois_novo
            tokens[j] = antes + nucleo_novo + depois
            mudou = True
        if not mudou:
            continue
        antigo, texto = p.texto, " ".join(tokens)
        # O começo de cada linha impressa é começo de token: mapeia-se pelo
        # índice do token, que a troca não muda.
        comeco_do_token, pos = {}, 0
        for j, token in enumerate(antigo.split(" ")):
            comeco_do_token[pos] = j
            pos += len(token) + 1
        comeco_novo, pos = {}, 0
        for j, token in enumerate(tokens):
            comeco_novo[j] = pos
            pos += len(token) + 1
        p.inicios = [comeco_novo.get(comeco_do_token.get(i, -1), i)
                     for i in p.inicios]
        if p.pesos is not None and len(p.pesos) == len(antigo):
            pesos, lacunas = _transferir_medidas(
                antigo, texto, list(p.pesos),
                list(p.lacunas) if p.lacunas is not None else [nan] * len(antigo))
            p.pesos = negrito.vetor(pesos)
            if p.lacunas is not None:
                p.lacunas = negrito.vetor(lacunas)
        p.texto = texto
    return len(trocas)


#: Os remendos de frase, por idioma (RG-16b, R-23): padrões observados na prosa **inglesa**
#: do Aagaard e do Yusupov, que valiam para todo livro — `tu andas bem` saía `tu and as bem`.
#:
#: A segmentação de caixas pode perder mais de um espaço dentro da mesma palavra. São frases
#: editoriais vistas no livro, e permanecem deliberadamente específicas: não se deve separar
#: nomes ou tokens de notação por uma heurística geral.
REMENDOS_DE_FRASE = {"en": tuple((re.compile(de), para) for de, para in (
    (r"\bwhere a a strike\b", "where a strike"),
    (r"\bit ss actually\b", "it is actually"),
    (r"\bremain an the bench\b", "remain on the bench"),
    (r"\bBlackhasto\b", "Black has to"),
    (r"\bBlackreturnsby\b", "Black returns by"),
    (r"\bstrongattack\b", "strong attack"),
    (r"\bandas\b", "and as"),
    (r"\bthiswas\b", "this was"),
    (r"\ba a (child|nice|strong|gain)\b", r"a \1"),
    (r"\bWhen I I finally\b", "When I finally"),
    (r"\bAack and Defence\b", "Attack and Defence"),
    (r"\bAgainnot\b", "Again not"),
    (r"\butonce\b", "once"),
    (r"\bBelow\s*! have\b", "Below I have"),
    (r"\bzame\b", "game"),
    (r"\bTused to think\b", "I used to think"),
))}


def _corrigir_frases_de_prosa(texto: str, idioma: str = "en") -> str:
    """Corrige padrões de frase que podem atravessar uma quebra impressa, os do idioma."""
    for padrao, troca in REMENDOS_DE_FRASE.get(idioma_normalizado(idioma) or "en", ()):
        texto = padrao.sub(troca, texto)
    return texto


#: O lance em notação descritiva portuguesa: peça (Rei, Dama, Torre, Bispo,
#: Cavalo, Peão), a ala ou a coluna de origem quando o livro a dá (`TD`, `PBD`),
#: a fila e a coluna de destino (`4R`, `3BR`, `5C`, `1BD`) — `P4R`, `C3BR`,
#: `TD1D`, `B5CR`, `D4T+`. A captura (`BxC`, `PxP`) não tem fila, e não entra.
#: O peão nunca vai à primeira fila: `PIC` e `PITR` da amostra não são `P1C`
#: nem `P1TR`, e o `I` ali é outra coisa.
RE_LANCE_DESCRITIVO = re.compile(
    r"(?:[RDTBC](?:[TCB]?[RD]|[TCB])?[1-8]|P(?:[TCB]?[RD]|[TCB])?[2-8])"
    r"(?:[TCB][RD]?|[RD])[+#!?]*")


#: O que o motor escreve no lugar da fila: o `1` lido `I` ou `l`, o `5` lido
#: `S`, o `4` lido `A`, o `2` lido `Z`. O `8` lido `B` fica de fora — `B` é
#: peça e coluna, e a troca seria um palpite.
_FILA_CONFUNDIDA = {"I": "1", "l": "1", "|": "1", "S": "5", "A": "4", "Z": "2"}


#: O que prova que a linha é de lances: o número de lance (`12.`) ou outro
#: lance descritivo íntegro.
_RE_CONTEXTO_DE_LANCE = re.compile(r"(?<![\w.])\d{1,3}\.(?!\d)")


def _corrigir_lances_descritivos(texto: str) -> str:
    """Devolve a fila ao lance descritivo que o motor leu com letra no lugar.

    O *Xadrez Básico* inteiro está em notação descritiva, e o Tesseract lê a
    fila como letra: `TIBD; 2. TIC+, RIT` por `T1BD; 2. T1C+, R1T`, `BSCR`
    por `B5CR`, `DAT+` por `D4T+`, `PABD` por `P4BD` — 18 lances em 60
    páginas da amostra. Troca **um** caractere de `_FILA_CONFUNDIDA`, e só
    quando o token, todo em maiúsculas, não é lance descritivo e passa a ser
    (`RE_LANCE_DESCRITIVO`). E só em linha de lances — com número de lance ou
    outro lance descritivo íntegro —, para que um `DAD` ou um `RIR` de título
    nunca vire `D4D` ou `R1R`.
    """
    tokens = texto.split(" ")
    nucleos = [re.match(r"^(.*?)([,;:.)\]]*)$", t).groups() for t in tokens]
    if not (_RE_CONTEXTO_DE_LANCE.search(texto)
            or any(RE_LANCE_DESCRITIVO.fullmatch(n) for n, _p in nucleos)):
        return texto
    saida = []
    for token, (nucleo, pontuacao) in zip(tokens, nucleos):
        if (len(nucleo) >= 3 and not RE_LANCE_DESCRITIVO.fullmatch(nucleo)
                and re.fullmatch(r"[A-Z|l1-8+#!?]+", nucleo)):
            trocas = [nucleo[:i] + _FILA_CONFUNDIDA[c] + nucleo[i + 1:]
                      for i, c in enumerate(nucleo) if c in _FILA_CONFUNDIDA]
            validas = [t for t in trocas if RE_LANCE_DESCRITIVO.fullmatch(t)]
            if len(validas) == 1:
                token = validas[0] + pontuacao
        saida.append(token)
    return " ".join(saida)


#: O traço entre palavras que tem espaço de um lado tem espaço dos dois. Na
#: p. 237 do Nunn, `and wins – see diagram` saía `and wins —see diagram`: a
#: cadeia e o motor perdem o espaço *depois* do traço — o vão ali é mais curto
#: que o de antes — e nenhum dos dois o perde antes. Só a meia-risca e o
#: travessão (U+2013, U+2014), e só entre letras: o hífen (`a-file`), o
#: resultado (`1–0`, `½–½`), a avaliação (`–+`) e o número ficam como estão,
#: e o travessão fechado dos dois lados (`word—word`) também.
RE_TRACO_COLADO_DEPOIS = re.compile(r"(?<=\s)([–—])(?=[^\W\d_])")


RE_TRACO_COLADO_ANTES = re.compile(r"(?<=[^\W\d_])([–—])(?=\s)")


def _espacar_traco(texto: str) -> str:
    """O traço espaçado de um lado só fica espaçado dos dois (`RE_TRACO_COLADO_DEPOIS`)."""
    texto = RE_TRACO_COLADO_DEPOIS.sub(r"\1 ", texto)
    return RE_TRACO_COLADO_ANTES.sub(r" \1", texto)


def _corrigir_prosa_contextual(texto: str, idioma: str = "en") -> str:
    """Corrige os erros tipográficos claros da prosa, sem tocar em nome nem em lance.

    **Duas partes** (ME-00b do motor de estrutura, M-61). As **normalizações**
    (`_normalizar_prosa`) — o `¥` da trama, o espaço antes da pontuação, o traço, a
    figurina com a casa, as frases — não dependem de vocabulário. A **parte lexical**
    (`_corrigir_palavras`) é a tabela direta das deformações desta fonte no Tesseract.

    **A busca aproximada saiu.** Ela trocava a palavra rara pela comum mais parecida do
    vocabulário de frequência (wordfreq, 100 mil palavras) e, sobre a camada limpa do
    Dvoretsky, fez 21 trocas, todas erradas (`5.bxc7+–` → `5.bc7+–`, `misjudging` →
    `judging`); com as regras da M-61 — o token com dígito ou figurina de fora, só em
    palavra que o léxico não conhece — ainda fez 15 em 165 mil palavras (`guideposts` →
    `deposits`, `rook-versusknight` → `rook-overnight`), e no corpus de referência não
    fazia troca nenhuma. A tabela direta passou o mesmo controle com zero trocas
    (`scripts/medidas/controle_do_corretor.py`).
    """
    if not texto:
        return texto
    return _corrigir_palavras(_normalizar_prosa(texto, idioma), idioma)


def _normalizar_prosa(texto: str, idioma: str = "en") -> str:
    """A parte do corretor de prosa que não depende de vocabulário (M-61): o `¥` da
    trama, o espaço antes da pontuação, o traço, a figurina com a casa, os resíduos
    `=`/`~`, as frases, o lance descritivo em português."""
    if not texto:
        return texto
    # A trama da coluna de conteúdo faz o Tesseract devolver marcas de
    # verificação como ``¥``/replacement-character. Elas não são texto e não
    # podem contaminar a prosa depois que a linha contextual foi escolhida.
    texto = (str(texto).replace("\ufffd", "")
             .replace("\xa5", "")
             .replace("�", ""))
    # A caixa de pontuação pode ficar separada do token pelo OCR. Espaço
    # depois de um ponto continua preservado; só removemos o espaço espúrio
    # imediatamente antes de pontuação editorial.
    texto = re.sub(r"\s+([,!?;:])", r"\1", texto)
    texto = re.sub(r"\s+\.(?!\.)", ".", texto)
    texto = _espacar_traco(texto)
    # A figurina e a casa pertencem ao mesmo token de notação. O OCR às vezes
    # abre a caixa em ``♖e 1`` ou ``♖ h 1``; a regra fica limitada a glifo de
    # xadrez + coluna + linha para não colar palavras da prosa.
    pecas = re.escape("".join(GLIFOS_DE_XADREZ))
    texto = re.sub(r"([" + pecas + r"])\s*([a-h])\s*([1-8])",
                   r"\1\2\3", texto)
    if not re.search(r"\d", texto):
        # ``=`` e ``~`` soltos são resíduos da mesma textura; preservamos ``=``
        # quando a linha contém lances, onde ele pode ser promoção.
        texto = re.sub(r"(?<!\w)[=~|]+(?!\w)", " ", texto)
    idioma = idioma_normalizado(idioma) or "en"
    if idioma == "en":
        texto = re.sub(r"\bof['’]a\b", "of a", texto, flags=re.IGNORECASE)
    texto = _corrigir_frases_de_prosa(texto, idioma)
    texto = re.sub(r"\s+", " ", texto).strip()
    if idioma == "pt":
        texto = _corrigir_lances_descritivos(texto)
    return texto


def _corrigir_palavras(texto: str, idioma: str = "en") -> str:
    """A parte lexical do corretor de prosa (M-61): a tabela direta, token a token, sobre
    o texto já normalizado.

    - O token com dígito ou figurina fica: é lance, casa ou número, e não prosa (o
      `5.bxc7+–` escapava de `_e_token_de_notacao` pelo `+–` colado). Por isso também
      não sai mais a figurina falsa colada à palavra (`♗tisfaction`).
    - A tabela só vale em palavra toda em minúsculas: nome, cabeçalho e sigla ficam
      (`Che`, `IC`).
    """
    if not texto:
        return texto
    idioma = idioma_normalizado(idioma) or "en"
    # As trocas diretas são deformações de palavras inglesas (`buc` → `but`).
    erros = _ERROS_OCR_FREQUENTES if idioma == "en" else {}
    if not erros:
        return texto

    def corrigir(match: re.Match[str]) -> str:
        palavra = match.group(0)
        if not palavra.islower():
            return palavra
        return erros.get(palavra, palavra)

    def corrigir_token(token: str) -> str:
        if _e_token_de_notacao(token) or any(c.isdigit() or c in GLIFOS_DE_XADREZ
                                              for c in token):
            return token
        return re.sub(r"[A-Za-zÀ-ÿ]+", corrigir, token)

    return " ".join(corrigir_token(token) for token in texto.split(" "))


def _origem_de_cada_caractere(texto_antigo: str, texto_novo: str) -> List[Optional[int]]:
    """De que índice de `texto_antigo` veio cada caractere de `texto_novo` — `None` no que
    a correção acrescentou."""
    origem: List[Optional[int]] = [None] * len(texto_novo)
    matcher = SequenceMatcher(None, texto_antigo, texto_novo, autojunk=False)
    for _tag, inicio_a, fim_a, inicio_n, fim_n in matcher.get_opcodes():
        if inicio_a >= fim_a or inicio_n >= fim_n:
            continue
        for indice_novo in range(inicio_n, fim_n):
            proporcao = (indice_novo - inicio_n) / max(1, fim_n - inicio_n)
            origem[indice_novo] = min(fim_a - 1,
                                      inicio_a + int(proporcao * (fim_a - inicio_a)))
    return origem


def _transferir_medidas(texto_antigo: str, texto_novo: str,
                        *medidas: Sequence, vazio=None) -> Tuple[List, ...]:
    """As medidas de `texto_antigo` (negrito, lacunas, o box de cada caractere) no passo de
    `texto_novo`: uma lista por vetor, com `vazio` no caractere que a correção acrescentou
    e no que o vetor não alcança."""
    origem = _origem_de_cada_caractere(texto_antigo, texto_novo)
    return tuple([vetor[o] if o is not None and o < len(vetor) else vazio for o in origem]
                 for vetor in medidas)


def _transferir_inicios(texto_antigo: str, texto_novo: str, inicios: Sequence[int]) -> List[int]:
    """O começo de cada linha impressa, no passo do texto corrigido: o primeiro caractere
    que veio dali ou de depois."""
    origem = _origem_de_cada_caractere(texto_antigo, texto_novo)
    return [0 if i == 0 else next((n for n, o in enumerate(origem) if o is not None and o >= i),
                                  len(texto_novo))
            for i in inicios]
