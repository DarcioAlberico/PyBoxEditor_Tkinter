"""Os tokens da notação: número de lance, lance, parênteses, NAG e resultado (ME-03, M-46).

**Por que existe.** O editor (`core/editor/xadrez.py`) e o OCR (`core/notacao.py`) tinham,
cada um, o seu dicionário de figurinas e o seu padrão de lance. A ME-03 do motor de
estrutura junta as primitivas de texto aqui, e os dois as reexportam com os nomes de hoje
(`xadrez.tokens is tokens.tokens`, `notacao.FIGURINAS is tokens.FIGURINAS`).

**O comportamento é o de antes**, fixado pela tabela de paridade
(`tests/dados/estrutura/paridade.jsonl`) — inclusive os defeitos que a ME-03b corrige, cada
um pela sua linha da lista fechada de desvios: a letra de peça fora de `KQRBN` vira lance de
peão (`Cf3` → `f3`), o `g16` vira o lance `g1` (o padrão não tem fronteira à direita), e o
`57..` vira `57.`.

`tokens(texto, *, mapa=MAPA_EN)`: o `mapa` diz quais letras são peça (o padrão, as cinco
inglesas, é o de hoje); o voto do idioma da notação (M-12, na ME-03b) passa o mapa do livro.

**As grafias de avaliação** (M-10, ME-03b): toda grafia conhecida leva a um código de
`nags.POR_CODIGO` (`GRAFIAS_DE_NAG`), inclusive as ASCII que o Tesseract e o EasyOCR escrevem
(`+/=`, `=/+`, `+/-`, `-/+`, `oo`, `−`, `⇆`, `∆`, `⊙`, `ʘ`); o texto exibido não muda. Colada ao
lance, vence a forma mais longa a partir da direita: `Qe1+-+` é xeque mais `$19`, e `Rxe4+-`, sem
outro `+` depois, é `$18` e não xeque. `N` depois de um lance completo é a novidade (`$146`), `Δ`
e `∆` são "com a ideia" (`$140`), o resultado aceita o travessão (`1–0`, `½–½`). O **NAG de lado**
(`⨀`, `⟳`, `→`, `↑`, `⯹`, `⇄`, `⨁`, `○`) não tem código no token: o código é o das brancas ou o das
negras conforme o replay (`codigo_nag_de_lado`), e sem replay o símbolo fica no comentário. O `†` e
o `‡` ficam no lance, e o replay diz se são xeque, mate ou nota (`sentido_da_cruz`, no `replay`). O
`?` colado ao último lance de uma frase interrogativa ("What about 23.Rxf7?") é `ambiguo`: o texto
fica, e nenhum NAG sai dele.
"""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Mapping

#: Figurina → letra inglesa. O livro usa um conjunto só para os dois lados (F1.1): o glifo
#: não diz a cor, quem diz é a paridade do lance, que o tabuleiro acompanha. É o dicionário
#: de `core/notacao.py`, na mesma ordem (o `_PECAS` sai dele); o editor tinha um igual.
FIGURINAS = {
    "♔": "K", "♕": "Q", "♖": "R", "♗": "B", "♘": "N",
    "♚": "K", "♛": "Q", "♜": "R", "♝": "B", "♞": "N",
}
#: Letra → figurina branca (o lado a escreve a regra do lance, não o glifo).
FIGURINA_DA_LETRA = {"K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘"}
#: Todo glifo de peça, inclusive os peões.
GLIFOS_DE_XADREZ = frozenset(FIGURINAS) | frozenset("♙♟")
#: Os sinais que também são outra coisa: não se marcam sozinhos como NAG.
NAGS_AMBIGUOS = frozenset({"=", "∞", "+", "#"})
#: As letras de peça da SAN inglesa, que é o padrão de `tokens`.
MAPA_EN: Mapping[str, str] = {"K": "K", "Q": "Q", "R": "R", "B": "B", "N": "N"}
#: As letras de peça de cada idioma da notação → a letra inglesa que o `python-chess` lê (M-12).
#: O `R` é rei em português, espanhol, italiano e francês, e torre em inglês: quem decide é o
#: inventário do livro (`inventario`), nunca o lance sozinho.
MAPAS: Mapping[str, Mapping[str, str]] = {
    "en": MAPA_EN,
    "pt": {"R": "K", "D": "Q", "T": "R", "B": "B", "C": "N"},
    "es": {"R": "K", "D": "Q", "T": "R", "A": "B", "C": "N"},
    "it": {"R": "K", "D": "Q", "T": "R", "A": "B", "C": "N"},
    "fr": {"R": "K", "D": "Q", "T": "R", "F": "B", "C": "N"},
    "de": {"K": "K", "D": "Q", "T": "R", "L": "B", "S": "N"},
    "nl": {"K": "K", "D": "Q", "T": "R", "L": "B", "P": "N"},
}
#: Os prefixos de cor da colocação de peças (`W♔d1`, `B♖h2`): en `W`/`B`, es e fr `B`/`N`, pt
#: `B`/`P`, de `W`/`S`, nl `W`/`Z`. A letra colada a uma figurina é cor, e não peça.
#: Os mapas conhecidos, pelo id: só eles usam o cache do `lance_em_san` (um dicionário de fora
#: pode mudar, e o id dele se reusar).
_MAPA_CONHECIDO: dict[int, Mapping[str, str]] = {id(m): m for m in MAPAS.values()}
PREFIXOS_DE_COR = "WBNPSZ"

#: A lista fechada das grafias de avaliação e o código de cada uma (M-10). As do mesmo código
#: são o mesmo sinal escrito de outro jeito; `±` e `⩲` são sinais diferentes.
GRAFIAS_DE_NAG: Mapping[str, int] = {
    "!": 1, "?": 2, "!!": 3, "??": 4, "!?": 5, "?!": 6, "□": 7, "=": 10, "∞": 13, "oo": 13,
    "⩲": 14, "+/=": 14, "⩱": 15, "=/+": 15, "±": 16, "+/-": 16, "∓": 17, "-/+": 17,
    "+-": 18, "+–": 18, "+−": 18, "+—": 18, "-+": 19, "–+": 19, "−+": 19, "—+": 19,
    "Δ": 140, "∆": 140, "⌓": 142, "N": 146,
}
#: Os NAG de lado: o código das brancas; o das negras é o seguinte. `⨀` (zugzwang) é de quem
#: tem a vez depois do lance; os outros, de quem jogou.
NAG_DE_LADO: Mapping[str, int] = {
    "⨀": 22, "⊙": 22, "ʘ": 22, "○": 26, "⟳": 32, "↑": 36, "→": 40, "⯹": 44,
    "⇄": 132, "⇆": 132, "⨁": 138,
}
#: As palavras que fazem de uma frase uma pergunta, nos idiomas da prosa destes livros: o `?`
#: colado ao último lance dela é pontuação, e não "lance ruim".
PERGUNTAS = frozenset({
    "what", "why", "how", "can", "could", "is", "does", "did", "should", "would", "which", "where",
    "que", "qual", "porque", "por", "será", "como", "pode",
    "wie", "warum", "was", "kann", "ist", "sollte",
    "qué", "cómo", "puede", "pourquoi", "comment", "peut",
})

_PECAS = "KQRBN" + "".join(FIGURINAS)
#: Toda letra que é peça em algum idioma, e as figurinas: o tokenizador guarda a que veio
#: (`peca_bruta`), e o mapa do livro a traduz. Antes, `Cf3` virava o lance de peão `f3`.
_PECAS_BRUTAS = "KQRBN" + "CDTLSAFP" + "".join(FIGURINAS)
#: O número de lance (M-12): o das brancas `12.`, e o das negras em todas as formas que os livros
#: usam — `12...`, `12…`, `12. ...`, `12. …`, `12 ...`, `12. . .`, `12..`. Nunca seguido de dígito
#: (`2.5-1.5` é placar, `1.5` decimal) nem colado a outro número (`1985.` é ano).
_NUMERO = (r"(?P<numero>(?<![\d.,/])\d{1,3})(?!\d)"
           r"(?P<pontos>\s*\.\s*(?:\.\.\.|…)|\.\s\.\s\.|\.\.\.|…|\.\.(?![.\d])|\s(?:\.\.\.|…)"
           r"|\.(?![.\d]))")
#: O número sem ponto (`1 ♖e1!` da Nunn), só no livro em que ele é a forma dominante.
_NUMERO_SEM_PONTO = r"(?P<numero_nu>(?<![\d.,/])\d{1,3})(?=\s+[" + "".join(FIGURINAS) + r"KQRBNCDTLSAFPOo0a-h])"
#: As grafias que se colam ao lance ou ficam soltas logo depois dele, a mais longa primeiro.
_GRAFIA = (r"\+/=|=/\+|\+/-|-/\+|[+][-–−—](?![-–−—+])|[-–−—][+]|[!?]{1,2}"
           r"|[±∓⩱⩲=∞□⨀⊙ʘ⇄⇆⌓△▼⯹⟳↑→⨁○Δ∆]")
#: Colado ao lance, também o `oo` e o `N` da novidade (que não é peça: nada de casa depois).
_SUFIXO = r"(?P<sufixo>" + _GRAFIA + r"|oo(?![A-Za-z])|N(?![A-Za-z0-9]))?"
#: O xeque colado: o `+` seguido de `-+` é xeque (`Qe1+-+` = xeque e `$19`); seguido de um traço
#: só (`Rxe4+-`) ou de `/` (`+/=`) é avaliação, e não xeque. O `†` e o `‡` vão ao replay.
_XEQUE = r"(?:\+(?=[-–−—]\+)|[+#†‡](?![-–−—/]))?"


#: A captura: `x`, `:` e `×` (M-12).
_CAPTURA = "[x:×]"
#: O fim do lance: nada de dígito nem minúscula colados (`g16` não é o lance `g1`, M-12).
_FRONTEIRA = r"(?![0-9a-z])"


#: O `e.p.` colado ou separado por um espaço do lance de peão (M-12); o replay não precisa dele.
_EN_PASSANT = r"(?:\s?e\.\s?p\.)"


def _promocao(pecas: str) -> str:
    """A promoção nas quatro formas dos livros (M-12): `=X`, `X`, `(X)` e `/X`."""
    return r"(?:=?[" + pecas + r"]|\([" + pecas + r"]\)|/[" + pecas + r"])"


def _lance(nome: str, pecas: str = _PECAS) -> str:
    """O padrão de um lance num grupo chamado `nome`: a algébrica longa (`e2-e4`, `e2 – e4`,
    `Ng1-f3`, `e5xd6`) como um token só, a SAN (letra ou figurina), o roque, a promoção, o xeque.
    A promoção só vale na primeira ou na última fila: `e4N` é o lance `e4` com a novidade."""
    promocao = _promocao(pecas)
    return (r"(?P<" + nome + r">(?:[" + pecas + r"]?[a-h][1-8]\s?[-–—" + _CAPTURA[1:-1] + r"]\s?[a-h]"
            + r"(?:[18]" + promocao + r"|[1-8])"
            + r"|[" + pecas + r"][a-h]?[1-8]?" + _CAPTURA + r"?[a-h][1-8]"
            + r"|[a-h]" + _CAPTURA + r"?[a-h]?(?:[18]" + promocao + r"|[1-8]" + _EN_PASSANT + r"?)"
            + r"|[Oo0]-[Oo0](?:-[Oo0])?)"
            + _XEQUE + r")")


#: A notação **descritiva** (M-12), que o motor reconhece e deixa fora do replay e do inventário:
#: a inglesa (`P-K4`, `N-KB3`, `B-N5`, `PxP`, `QPxB`, `Kt-KB3`) e a portuguesa e a espanhola
#: (`P4R`, `C3BR`, `T1BD`, `B5C`, `RxP`, `PDxB`). A coluna sozinha (`TR`, `CD`) não entra: no
#: texto ela é sigla tanto quanto coluna. A captura de peça por peça (`BxN`) só com o `x`; com o
#: traço, só para uma casa (`N-B` sozinho não é lance).
_DESCRITIVA = (
    r"(?<![A-Za-z0-9])(?:"
    # inglesa: [qualificador] peça, traço até a casa ou captura de peça
    r"(?:[KQ][RBN]?)?(?:Kt|[KQRBNP])(?:/[KQ]?[RBN]?[1-8])?"
    r"(?:-(?:[KQ][RBN]?|[RBN])[1-8]|x(?:[KQ][RBN]?)?(?:Kt|[KQRBNP])(?:[1-8])?)"
    # portuguesa e espanhola: peça, fila e coluna; ou captura de peça
    r"|[RDTBCAP](?:[1-8](?:[TCBA][RD]?|[RD])|(?:[TCBA]?[RD])?x[RDTBCAP](?:[TCBA]?[RD])?)"
    r")(?:ch|[+#])?(?![A-Za-z0-9])")


def _padrao_do_token(pecas: str, sem_ponto: bool = False) -> re.Pattern:
    return re.compile(
        # O `(D)` é o diagrama no meio do texto (M-12), e não um parêntese.
        r"(?P<diagrama>\(D\))|(?P<abre>[(\[])|(?P<fecha>[)\]])|"
        + _NUMERO + r"(?:\s*" + _lance("lance_do_numero", pecas)
        + _SUFIXO.replace("sufixo", "sufixo_do_numero") + _FRONTEIRA + r")?|"
        + (_NUMERO_SEM_PONTO + r"|" if sem_ponto else "")
        # A colocação de peças: a letra de cor colada à figurina (`W♔d1`), que não é lance.
        + r"(?P<colocacao>(?<![A-Za-z])[" + PREFIXOS_DE_COR + r"][" + "".join(FIGURINAS) + r"♙♟][a-h][1-8])|"
        + r"(?P<descritiva>" + _DESCRITIVA + r")|"
        # O lance quebrado: a figurina separada da casa (`♘ g8`), só candidato, nunca jogado.
        + r"(?P<quebrado>(?<![A-Za-z])[" + "".join(FIGURINAS) + r"]\s+" + _CAPTURA + r"?\s?[a-h][1-8]"
        + _FRONTEIRA + r")|"
        + _lance("lance", pecas) + _SUFIXO + _FRONTEIRA
        # O `$n` do PGN (ME-09): o NAG que o usuário marcou no editor com o código dele.
        + r"|(?P<resultado>1[-–—]0|0[-–—]1|½[-–—]½|1/2[-–—]1/2|\*)|(?P<nag>" + _GRAFIA + r"|\$\d{1,3})(?![\w])")


_RE_TOKEN = _padrao_do_token(_PECAS_BRUTAS)
_RE_TOKEN_SEM_PONTO = _padrao_do_token(_PECAS_BRUTAS, sem_ponto=True)


@dataclass
class Token:
    tipo: str            # "numero" | "lance" | "abre" | "fecha" | "nag" | "resultado"
    texto: str
    inicio: int
    fim: int
    numero: int | None = None
    lado: str = ""       # do número: "w" (`23.`) ou "b" (`23…`); do lance, o que o número disse
    #: O `?` de pergunta (M-10): o texto fica, e nenhum NAG sai dele.
    ambiguo: bool = False
    #: A letra de peça (ou a figurina) como veio, sem tradução (M-12); "" no lance de peão.
    peca_bruta: str = ""
    #: O lance na SAN inglesa, pelo mapa do livro; "" quando a letra não é peça nesse mapa.
    san: str = ""


def tokens(texto: str, *, mapa: Mapping[str, str] = MAPA_EN,
           numero_sem_ponto: bool = False) -> list[Token]:
    """Os tokens de notação de um texto, na ordem, com o deslocamento de cada um.

    A forma do lance não depende do idioma: toda letra de peça de qualquer idioma é achada e
    guardada (`peca_bruta`). O `mapa` só traduz: o `san` de cada lance sai por ele, e a letra que
    o mapa não tem fica sem `san` — ela nunca vira lance de peão. `numero_sem_ponto` liga o número
    sem ponto (`1 ♖e1!`), que só vale no livro em que ele é a forma dominante (`inventario`)."""
    saida: list[Token] = []
    padrao = _RE_TOKEN_SEM_PONTO if numero_sem_ponto else _RE_TOKEN
    for m in padrao.finditer(texto):
        # Os ramos do padrão se excluem, e o último grupo que casou diz qual foi (L-16: perguntar
        # grupo por grupo, e o `groupdict` do número sem ponto, custava um terço do tokenizador).
        ramo = _RAMO_DO_GRUPO[m.lastgroup]
        if ramo == "numero":
            pontos = m.group("pontos")
            lado = "b" if ("…" in pontos or pontos.count(".") >= 2) else "w"
            fim_do_numero = m.start("pontos") + len(pontos)
            numero = int(m.group("numero"))
            saida.append(Token("numero", texto[m.start():fim_do_numero], m.start(), fim_do_numero, numero, lado))
            lance = m.group("lance_do_numero")
            if lance:
                saida.append(_token_de_lance(lance, m.start("lance_do_numero"), m.end("lance_do_numero"), mapa,
                                             numero, lado))
                sufixo = m.group("sufixo_do_numero")
                if sufixo:
                    saida.append(Token("nag", sufixo, m.start("sufixo_do_numero"), m.end("sufixo_do_numero")))
        elif ramo == "lance":
            saida.append(_token_de_lance(m.group("lance"), m.start("lance"), m.end("lance"), mapa))
            sufixo = m.group("sufixo")
            if sufixo:
                saida.append(Token("nag", sufixo, m.start("sufixo"), m.end("sufixo")))
        elif ramo == "numero_nu":
            saida.append(Token("numero", m.group("numero_nu"), m.start(), m.end(), int(m.group("numero_nu")), "w"))
        else:
            saida.append(Token(_TIPO_DO_RAMO.get(ramo, ramo), m.group(ramo), m.start(), m.end()))
    _marcar_perguntas(texto, saida)
    return saida


#: O ramo do padrão do token pelo último grupo que casou (`Match.lastgroup`): o número fecha nos
#: pontos, no lance colado ou no sufixo dele; o lance, nele ou no sufixo.
_RAMO_DO_GRUPO = {"abre": "abre", "fecha": "fecha", "diagrama": "diagrama", "numero": "numero",
                  "pontos": "numero", "lance_do_numero": "numero", "sufixo_do_numero": "numero",
                  "numero_nu": "numero_nu", "descritiva": "descritiva", "quebrado": "quebrado",
                  "colocacao": "colocacao", "lance": "lance", "sufixo": "lance", "resultado": "resultado",
                  "nag": "nag"}
#: O tipo do token de cada ramo, quando não é o nome do ramo.
_TIPO_DO_RAMO = {"quebrado": "lance_quebrado"}


def _token_de_lance(texto: str, inicio: int, fim: int, mapa: Mapping[str, str],
                    numero: int | None = None, lado: str = "") -> Token:
    bruta = texto[0] if texto[0] in _PECAS_BRUTAS else ""
    san = lance_em_san(texto, mapa)
    traduzivel = not bruta or bruta in FIGURINAS or bruta in mapa
    return Token("lance", texto, inicio, fim, numero, lado, peca_bruta=bruta,
                 san=san if traduzivel else "")


#: A pontuação seguida de espaço, que fecha a frase (o ponto de `23.` não fecha).
_RE_FIM_DA_PERGUNTA = re.compile(r"[.!?\n]\s")


def _marcar_perguntas(texto: str, saida: list[Token]) -> None:
    """O `?` colado ao último lance de uma frase interrogativa é pontuação (M-10).

    Os fins de frase se acham uma vez no texto, e não no começo dele a cada `?` (L-16): o padrão tem
    dois caracteres fixos, e os achados em `texto[:n]` são os do texto inteiro que acabam até `n`."""
    fins_de_frase: list[int] | None = None
    for i, token in enumerate(saida):
        if token.tipo != "nag" or token.texto != "?" or i == 0 or saida[i - 1].tipo != "lance":
            continue
        if saida[i - 1].fim != token.inicio:
            continue
        depois = texto[token.fim:token.fim + 2]
        if depois.strip() and not depois[:1].isspace():
            continue
        # O começo da frase: a pontuação seguida de espaço (o ponto de `23.` não fecha frase).
        if fins_de_frase is None:
            fins_de_frase = [m.end() for m in _RE_FIM_DA_PERGUNTA.finditer(texto)]
        antes = bisect.bisect_right(fins_de_frase, saida[i - 1].inicio)
        inicio_da_frase = fins_de_frase[antes - 1] if antes else 0
        palavras = re.findall(r"[A-Za-zÀ-ÿ]+", texto[inicio_da_frase:saida[i - 1].inicio].lower())
        if palavras and palavras[0] in PERGUNTAS:
            token.ambiguo = True


#: O cache do `lance_em_san` por mapa conhecido (os de `MAPAS`): o mesmo lance se repete milhares
#: de vezes num livro, e a conversão custava 3 s no Dvoretsky (ME-04a, L-16).
_CACHE_DO_SAN: dict[int, dict[str, str]] = {}
_TETO_DO_CACHE = 200_000


def lance_em_san(texto: str, mapa: Mapping[str, str] = MAPA_EN) -> str:
    conhecido = _MAPA_CONHECIDO.get(id(mapa))
    if conhecido is not mapa:
        return _lance_em_san(texto, mapa)
    cache = _CACHE_DO_SAN.setdefault(id(mapa), {})
    saida = cache.get(texto)
    if saida is None:
        saida = _lance_em_san(texto, mapa)
        if len(cache) < _TETO_DO_CACHE:
            cache[texto] = saida
    return saida


def _lance_em_san(texto: str, mapa: Mapping[str, str] = MAPA_EN) -> str:
    """`♘f3` → `Nf3`, `0-0` → `O-O`, `e8=♕+` → `e8=Q+` — o que o `python-chess` lê. A cruz
    (`†`/`‡`) sai do lance: o replay é quem diz se ela é xeque, mate ou nota. A letra de peça e a
    da promoção passam pelo `mapa` do idioma (`Cf3` → `Nf3` em português); a que ele não tem
    fica como veio, e o `python-chess` a recusa — antes ela sumia, e `Cf3` virava `f3`."""
    saida = "".join(FIGURINAS.get(c, c) for c in texto).rstrip("†‡").replace(":", "x").replace("×", "x")
    saida = re.sub(_EN_PASSANT, "", saida)
    if mapa is not MAPA_EN and saida[:1] in mapa:
        saida = mapa[saida[0]] + saida[1:]
    # A promoção nas quatro formas (`e8Q`, `e8(Q)`, `e8/Q`) vira `e8=Q`, com a letra do idioma.
    promocao = re.search(r"(?<=[a-h][18])(?:=|/|\()?([A-Z])\)?", saida)
    if promocao:
        letra = mapa.get(promocao.group(1), promocao.group(1)) if mapa is not MAPA_EN else promocao.group(1)
        saida = saida[:promocao.start()] + "=" + letra + saida[promocao.end():]
    saida = re.sub(r"^[0o]-[0o](-[0o])?", lambda m: m.group(0).upper().replace("0", "O"), saida)
    return saida


@lru_cache(maxsize=1)
def _codigos() -> dict[str, int]:
    from core import nags

    contagem: dict[str, list[int]] = {}
    for nag in nags.TABELA:
        if nag.simbolo:
            contagem.setdefault(nag.simbolo, []).append(nag.codigo)
    return {s: codigos[0] for s, codigos in contagem.items()
            if len(codigos) == 1 and s not in NAGS_AMBIGUOS}


def _codigo_do_simbolo() -> dict[str, int]:
    """símbolo → código do NAG, só para os unívocos (o `POR_CODIGO` invertido, §11.6 do editor).

    Uma cópia nova a cada chamada, como antes: quem a recebe pode mexer nela."""
    return dict(_codigos())


def codigo_nag(simbolo: str) -> int | None:
    """O código do NAG de uma grafia (`⩲` e `+/=` → 14); `None` para os ambíguos (`=`, `∞`,
    `oo`), para os NAG de lado (o código deles sai do replay, `codigo_nag_de_lado`) e para o que
    não é NAG. Não se chama `codigo_do_simbolo`, que é nome público da paleta."""
    if simbolo in NAG_DE_LADO or simbolo in NAGS_AMBIGUOS or simbolo == "oo":
        return None
    if simbolo.startswith("$") and simbolo[1:].isdigit():
        return int(simbolo[1:])                     # o `$n` do PGN (ME-09)
    if simbolo in GRAFIAS_DE_NAG:
        return GRAFIAS_DE_NAG[simbolo]
    return _codigos().get(simbolo)


def codigo_nag_de_lado(simbolo: str, *, brancas_jogaram: bool) -> int | None:
    """O código de um NAG de lado depois de um lance: o das brancas ou o das negras (o seguinte).
    `⨀` (zugzwang) é de quem tem a vez depois do lance; os outros, de quem jogou."""
    base = NAG_DE_LADO.get(simbolo)
    if base is None:
        return None
    brancas = (not brancas_jogaram) if base == 22 else brancas_jogaram
    return base if brancas else base + 1


# ----------------------------------------------------------------------
# O idioma da notação, pelo inventário de letras (M-12)
# ----------------------------------------------------------------------

#: Quantos lances com letra o inventário pede para decidir; abaixo disto, com a maioria em
#: figurina, o livro é de figurinas.
LANCES_PARA_DECIDIR = 20
FRACAO_DE_FIGURINA = 0.8


@dataclass(frozen=True)
class Inventario:
    """O idioma da notação de um livro, e como se chegou a ele."""

    idioma: str              # "en", "pt"… ; "figurina"; ou "" quando indeciso
    mapa: Mapping[str, str]
    letras: tuple[str, ...]  # as letras de peça vistas
    com_letra: int
    com_figurina: int
    indeciso: bool
    #: O número sem ponto (`1 ♖e1!`) é a forma dominante do livro (M-12)?
    numero_sem_ponto: bool = False


def inventario(textos, *, tokenizados: dict | None = None) -> Inventario:
    """O idioma da notação pelo **inventário de letras**, sem replay (M-12).

    Contam só os lances com letra de peça. O idioma é o cujo conjunto de letras **contém todas** as
    vistas (`{D, T, R, B}` dá português; `Q` ou `N` dá inglês). Com menos de `LANCES_PARA_DECIDIR`
    lances com letra e ≥ 80% dos lances em figurina, o livro é de figurinas (e não indeciso). O
    resíduo — `{R, B}`, que é inglês e português ao mesmo tempo — fica indeciso, com o mapa inglês:
    o desempate pela legalidade é do replay (M-20 (i), na ME-04a). O `R` não decide sozinho.

    `tokenizados`, quando vem, recebe os tokens de cada texto (com o mapa inglês e o número sem
    ponto): a árvore os reaproveita em vez de tokenizar o livro de novo (L-16, ME-04c)."""
    vistas: dict[str, int] = {}
    com_letra = com_figurina = 0
    # Uma tokenização só, com o número sem ponto ligado: o número com ponto e os lances saem
    # iguais aos de sem ele, e o sem ponto se distingue pelo texto (só dígitos).
    com_ponto = sem_ponto = 0
    for texto in textos:
        toks = tokens(texto, numero_sem_ponto=True)
        if tokenizados is not None:
            tokenizados[texto] = toks
        for token in toks:
            if token.tipo == "numero":
                if token.texto.isdigit():
                    sem_ponto += 1
                else:
                    com_ponto += 1
                continue
            if token.tipo != "lance" or not token.peca_bruta:
                continue
            if token.peca_bruta in FIGURINAS:
                com_figurina += 1
                continue
            com_letra += 1
            vistas[token.peca_bruta] = vistas.get(token.peca_bruta, 0) + 1
    dominante = sem_ponto > com_ponto
    letras = tuple(sorted(vistas))
    total = com_letra + com_figurina
    if com_letra < LANCES_PARA_DECIDIR and total and com_figurina / total >= FRACAO_DE_FIGURINA:
        return Inventario("figurina", MAPA_EN, letras, com_letra, com_figurina, False, dominante)
    candidatos = [idioma for idioma, mapa in MAPAS.items() if set(vistas) <= set(mapa)]
    mapas_distintos = {tuple(sorted(MAPAS[i].items())) for i in candidatos}
    if len(mapas_distintos) == 1:
        return Inventario(candidatos[0], MAPAS[candidatos[0]], letras, com_letra, com_figurina, False,
                          dominante)
    if not candidatos:
        # Letras de dois idiomas (ruído do OCR, citação): o que cobre mais lances vistos.
        melhor = max(MAPAS, key=lambda i: sum(n for c, n in vistas.items() if c in MAPAS[i]))
        return Inventario(melhor, MAPAS[melhor], letras, com_letra, com_figurina, True, dominante)
    return Inventario("", MAPA_EN, letras, com_letra, com_figurina, True, dominante)
