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
"""

from __future__ import annotations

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

_PECAS = "KQRBN" + "".join(FIGURINAS)
_NUMERO = r"(?P<numero>\d{1,3})(?P<pontos>\.\.\.|…|\.)"
_SUFIXO = r"(?P<sufixo>[!?]{1,2}|[±∓⩱⩲=∞□⨀⇄⌓△▼]|\+-|-\+)?"


def _lance(nome: str, pecas: str = _PECAS) -> str:
    """O padrão de um lance SAN (letra ou figurina, roque, promoção, xeque), num grupo chamado `nome`."""
    return (r"(?P<" + nome + r">(?:[" + pecas + r"][a-h]?[1-8]?x?[a-h][1-8]|[a-h]x?[a-h]?[1-8](?:=?[" + pecas
            + r"])?|[Oo0]-[Oo0](?:-[Oo0])?)[+#]?)")


def _padrao_do_token(pecas: str) -> re.Pattern:
    return re.compile(
        r"(?P<abre>[(\[])|(?P<fecha>[)\]])|" + _NUMERO + r"(?:\s*" + _lance("lance_do_numero", pecas) + r")?|"
        + _lance("lance", pecas) + _SUFIXO
        + r"|(?P<resultado>1-0|0-1|½-½|1/2-1/2|\*)|(?P<nag>[!?]{1,2}|[±∓⩱⩲=∞□⨀⇄⌓△▼⯹]|\+-|-\+)(?![\w])")


_RE_TOKEN = _padrao_do_token(_PECAS)


@lru_cache(maxsize=16)
def _padrao_do_mapa(letras: str) -> re.Pattern:
    return _padrao_do_token(letras + "".join(FIGURINAS))


@dataclass
class Token:
    tipo: str            # "numero" | "lance" | "abre" | "fecha" | "nag" | "resultado"
    texto: str
    inicio: int
    fim: int
    numero: int | None = None
    lado: str = ""       # do número: "w" (`23.`) ou "b" (`23…`); do lance, o que o número disse


def tokens(texto: str, *, mapa: Mapping[str, str] = MAPA_EN) -> list[Token]:
    """Os tokens de notação de um texto, na ordem, com o deslocamento de cada um."""
    padrao = _RE_TOKEN if mapa is MAPA_EN else _padrao_do_mapa("".join(mapa))
    saida: list[Token] = []
    for m in padrao.finditer(texto):
        if m.group("abre"):
            saida.append(Token("abre", m.group("abre"), m.start(), m.end()))
        elif m.group("fecha"):
            saida.append(Token("fecha", m.group("fecha"), m.start(), m.end()))
        elif m.group("numero"):
            lado = "b" if m.group("pontos") in ("...", "…") else "w"
            fim_do_numero = m.start("pontos") + len(m.group("pontos"))
            saida.append(Token("numero", texto[m.start():fim_do_numero], m.start(), fim_do_numero,
                               int(m.group("numero")), lado))
            if m.group("lance_do_numero"):
                saida.append(Token("lance", m.group("lance_do_numero"), m.start("lance_do_numero"),
                                   m.end("lance_do_numero"), int(m.group("numero")), lado))
        elif m.group("lance"):
            lance = Token("lance", m.group("lance"), m.start("lance"), m.end("lance"))
            saida.append(lance)
            if m.group("sufixo"):
                saida.append(Token("nag", m.group("sufixo"), m.start("sufixo"), m.end("sufixo")))
        elif m.group("resultado"):
            saida.append(Token("resultado", m.group("resultado"), m.start(), m.end()))
        elif m.group("nag"):
            saida.append(Token("nag", m.group("nag"), m.start(), m.end()))
    return saida


def lance_em_san(texto: str) -> str:
    """`♘f3` → `Nf3`, `0-0` → `O-O`, `e8=♕+` → `e8=Q+` — o que o `python-chess` lê."""
    saida = "".join(FIGURINAS.get(c, c) for c in texto)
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
    """O código do NAG de um símbolo unívoco (`⩲` → 14); `None` para os ambíguos (`=`, `∞`) e
    os que não são NAG. Não se chama `codigo_do_simbolo`, que é nome público da paleta."""
    return _codigos().get(simbolo)
