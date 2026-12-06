"""O cabeçalho de partida: "Kasparov – Karpov", com a procedência (ME-03, M-46; ME-06, M-16).

**Por que existe.** O editor reconhecia o cabeçalho "Nome – Nome" com um padrão próprio
(`core/editor/xadrez.py`, para sugerir `papel="jogador"` e a chave de índice). O motor de
estrutura também precisa dele — o cabeçalho de partida é uma das funções de parágrafo (M-15) e
vira sugestão com procedência, nunca tag gravada sem o usuário. Na ME-03 só o padrão veio para
cá, com o comportamento de então; o editor o reexporta (`xadrez._RE_CABECALHO is RE_CABECALHO`), e
a árvore o usa como delimitador (M-20 (g)).

**A gramática de campos** (ME-06, M-16): `campos(texto)` devolve os campos de um cabeçalho, cada um
com a âncora no texto (o `valor` é sempre `texto[inicio:fim]`, invariante 23) — os jogadores, com
iniciais antes (`G.Kasparov`) ou depois (`Kasparov,G`), o rating `(2740)`, o ECO `[B44]`, o
resultado, o evento ou o lugar e o ano; o autor e o ano no cabeçalho de estudo ("K.Behting 1906").
O cabeçalho começa no começo do texto (depois do número do exercício, "11/6."): o nome citado no
meio da prosa, ou dentro de um parêntese de variante ("(13...Bd6 14.Nf5 Kasparov – Karpov, Moscow
1985)"), não é cabeçalho. O hífen sem espaço só separa jogadores entre dois nomes, e nunca nos
nomes de abertura que têm nome de gente (Caro-Kann, Nimzo-Indian…). Sem evidência, vazio; um lado
só (um nome e um traço) não sai. O núcleo não conhece jogador nenhum: a chave de índice e a tabela
de grafias (`core/dados/grafias_de_jogadores.json`) ficam no editor. O texto impresso nunca muda.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

#: A forma de casa num dos nomes (`Bd3`, `e4`, `♗c2`): então não é cabeçalho, é lance (M-50).
_CASA = r"(?<![A-Za-z0-9])[^\s\d–—-]?x?[a-h][1-8](?![0-9A-Za-z])"
#: "Nome – Nome", com o traço curto, o longo ou o hífen entre os dois, cada nome de 2 a 60
#: caracteres sem traço, e o resto da linha começando por parêntese, colchete, vírgula ou nada.
#: Nenhum dos dois nomes tem forma de casa: `3. Bd3 – Bc2` são lances, e não um cabeçalho (M-50).
RE_CABECALHO = re.compile(r"^\s*(?![^–—-]*" + _CASA + r")(?P<a>[^–—-]{2,60}?)\s+[–—-]\s+"
                          r"(?![^–—(\[,-]*" + _CASA + r")(?P<b>[^–—-]{2,60}?)\s*(?:\(|\[|,|$)")

#: "Game 12", "Partida 12": o número da partida sozinho no parágrafo é delimitador da M-20 (d), por
#: padrão próprio (no OCR o título não se detecta, F111).
RE_PARTIDA_NUMERADA = re.compile(r"^\s*(?:Game|Partida|Partie|Partita|Spiel|Partie)\s+\d{1,4}\s*[.:]?\s*$", re.I)

_MAIUSCULA = "A-ZÀ-ÖØ-ÞĀĂĄĆĈĊČĎĐĒĔĖĘĚĜĞĠĢĤĦĨĪĬĮİĴĶĹĻĽĿŁŃŅŇŊŌŎŐŒŔŖŘŚŜŞŠŢŤŦŨŪŬŮŰŲŴŶŸŹŻŽ"
_MINUSCULA = "a-zß-öø-ÿāăąćĉċčďđēĕėęěĝğġģĥħĩīĭįıĵķĺļľŀłńņňŋōŏőœŕŗřśŝşšţťŧũūŭůűųŵŷźżž'’"
_SOBRENOME = rf"[{_MAIUSCULA}][{_MINUSCULA}]+(?:-[{_MAIUSCULA}][{_MINUSCULA}]+)?"
_INICIAIS = rf"(?:[{_MAIUSCULA}]\.\s?(?:-?[{_MAIUSCULA}]\.\s?)?)"
#: Um nome de jogador: as iniciais antes (`G.Kasparov`, `R.Réti`) ou depois (`Kasparov,G`,
#: `Karpov, A.`), ou o sobrenome sozinho (`Kramnik`).
_INICIAIS_DEPOIS = rf"(?:,\s?[{_MAIUSCULA}]\.?(?:[{_MAIUSCULA}]\.?)?(?![{_MAIUSCULA}{_MINUSCULA}]))"
_NOME = rf"(?:{_INICIAIS}{_SOBRENOME}|{_SOBRENOME}{_INICIAIS_DEPOIS}?)"
_RATING = r"\((?P<{0}>\d{{4}})\)"
_ANO = r"(?<!\d)(?:1[5-9]\d\d|20\d\d)(?!\d)"
#: As cores e as palavras que abrem frase não são nome de gente ("White – Black", "After 1.e4").
_NAO_SAO_NOMES: Final[frozenset[str]] = frozenset({
    "White", "Black", "Brancas", "Pretas", "Blancas", "Negras", "Weiss", "Schwarz", "Blancs", "Noirs",
    "The", "This", "That", "After", "Here", "There", "Now", "Then", "But", "And", "Or", "If", "In", "On",
    "Chapter", "Capítulo", "Diagram", "Diagrama", "Exercise", "Exercício", "Solution", "Solução", "Test",
    "Game", "Partida", "Position", "Posição", "Example", "Exemplo", "See", "Veja",
})
#: As aberturas com nome de gente: o hífen sem espaço entre os dois nomes não separa jogadores.
ABERTURAS_COM_NOME: Final[frozenset[str]] = frozenset({
    "Caro-Kann", "Nimzo-Indian", "Nimzo-Larsen", "Richter-Rauzer", "Smith-Morra", "Schliemann-Jaenisch",
    "Max-Lange", "Ruy-Lopez", "Bogo-Indian", "Kan-Paulsen", "Steinitz-Rosenthal", "Two-Knights",
    "Cozio-Steinitz", "Göring-Gambit", "Muzio-Gambit", "Rubinstein-Nimzowitsch", "Sveshnikov-Pelikan",
    "Lasker-Pelikan", "Fried-Liver", "Traxler-Wilkes", "Wilkes-Barre", "Panov-Botvinnik", "Pirc-Robatsch",
    "Rossolimo-Moscow", "Torre-Petrosian", "Trompowsky-Larsen",
})
_PREFIXO_DE_NUMERO = re.compile(r"^\s*(?:\d{1,3}(?:[./–-]\d{1,3})?\.?\s+)?")
#: O nome por extenso das brancas, "Sobrenome, Prenome" ("Kasparov, Garry – Karpov"), só colado ao traço:
#: depois do segundo nome a vírgula é do lugar ("Kramnik-Kasparov, London 2000"), e ele fica de fora.
_NOME_POR_EXTENSO = rf"{_SOBRENOME},\s?{_SOBRENOME}(?=\s*(?:\(\d{{4}}\)\s*)?(?:[–—]|-\s))"
_RE_JOGADORES = re.compile(
    rf"(?P<brancas>{_NOME}|{_NOME_POR_EXTENSO})(?:\s*{_RATING.format('rating_brancas')})?"
    rf"(?:\s*[–—]\s*|\s+-\s+|(?P<hifen>-))"
    rf"(?P<pretas>{_NOME})(?![{_MINUSCULA}])(?:\s*{_RATING.format('rating_pretas')})?")
_RE_AUTOR = re.compile(rf"(?P<autor>{_NOME})(?:\s*,)?\s+(?P<ano>{_ANO})(?!\s*[–—-])")
_RE_ECO = re.compile(r"[\[(](?P<eco>[A-E]\d\d)[\])]")
_RE_RESULTADO = re.compile(r"(?<![\d½])(?P<resultado>1-0|0-1|½-½|1/2-1/2)(?:\s?\(\d+\))?(?![\d½])")
_RE_LUGAR_E_ANO = re.compile(rf"(?:\s*,\s*|\s+)(?:(?P<lugar>[^,\d()\[\]]{{2,60}}?)\s+)?(?P<ano>{_ANO})")
_PALAVRAS_DE_EVENTO = re.compile(r"\b(?:ch|Ch|championship|Championship|Olympiad|ol|Ol|Cup|Memorial|tt|op|"
                                 r"Open|tournament|Tournament|match|Match|zt|izt|IZT|Candidates|corr|blitz|rapid)\b")


@dataclass(frozen=True)
class Campo:
    """Um campo do cabeçalho com a âncora no texto: `texto[inicio:fim] == valor`."""

    nome: str
    valor: str
    inicio: int
    fim: int


def campos(texto: str) -> tuple[Campo, ...]:
    """Os campos do cabeçalho que começa o `texto`, cada um com a âncora; vazio sem evidência.

    `nome` ∈ `brancas`, `pretas`, `rating_brancas`, `rating_pretas`, `autor`, `eco`, `resultado`,
    `evento`, `lugar`, `ano`. Os jogadores saem os dois ou nenhum; o autor só com o ano."""
    texto = str(texto or "")
    inicio = _PREFIXO_DE_NUMERO.match(texto).end()
    if inicio >= len(texto) or texto[inicio] in "([{":
        return ()
    saida: list[Campo] = []

    def campo(nome: str, m: re.Match, grupo: str = "") -> None:
        a, z = m.span(grupo or nome)
        if a >= 0 and z > a:
            saida.append(Campo(nome, texto[a:z], a, z))

    m = _RE_JOGADORES.match(texto, inicio)
    if m is not None and _jogadores_validos(m):
        for nome in ("brancas", "rating_brancas", "pretas", "rating_pretas"):
            if m.group(nome):
                campo(nome, m)
        resto = m.end()
    else:
        m = _RE_AUTOR.match(texto, inicio)
        if m is None or _sobrenome(m.group("autor")) in _NAO_SAO_NOMES:
            return ()
        campo("autor", m)
        campo("ano", m)
        resto = m.end()
    # Depois dos nomes: o lugar ou o evento e o ano (", London 2000", ", USSR ch 1931"), o ECO e o
    # resultado — só no que sobra do cabeçalho, até o primeiro lance (o texto que segue não é dele).
    fim_do_cabecalho = _fim_do_cabecalho(texto, resto)
    if not any(c.nome == "ano" for c in saida):
        lugar = _RE_LUGAR_E_ANO.match(texto, resto, fim_do_cabecalho)
        if lugar is not None:
            if lugar.group("lugar") and lugar.group("lugar").strip():
                a, z = lugar.span("lugar")
                nome = "evento" if _PALAVRAS_DE_EVENTO.search(lugar.group("lugar")) else "lugar"
                saida.append(Campo(nome, texto[a:z], a, z))
            campo("ano", lugar)
    for regex, nome in ((_RE_ECO, "eco"), (_RE_RESULTADO, "resultado")):
        achado = regex.search(texto, resto, fim_do_cabecalho)
        if achado is not None:
            campo(nome, achado)
    return tuple(sorted(saida, key=lambda c: c.inicio))


def _sobrenome(nome: str) -> str:
    """O sobrenome de um nome impresso: sem as iniciais de antes nem as de depois da vírgula."""
    nome = nome.split(",")[0].strip()
    return re.sub(rf"^{_INICIAIS}", "", nome).strip()


def _jogadores_validos(m: re.Match) -> bool:
    """Os dois nomes são de gente: nenhuma cor nem palavra de frase, nenhuma forma de casa, e o hífen
    sem espaço não é o de uma abertura com nome de gente."""
    brancas, pretas = _sobrenome(m.group("brancas")), _sobrenome(m.group("pretas"))
    if brancas in _NAO_SAO_NOMES or pretas in _NAO_SAO_NOMES:
        return False
    if re.search(_CASA, m.group(0)):
        return False
    if m.group("hifen") is not None:
        juntos = f"{brancas}-{pretas}"
        if juntos in ABERTURAS_COM_NOME or any(juntos.startswith(a) for a in ABERTURAS_COM_NOME):
            return False
    return True


#: O que acaba o cabeçalho: o primeiro número de lance ("1.e4", "23...").
_RE_PRIMEIRO_LANCE = re.compile(r"(?<![\d/])\d{1,3}\s?\.(?:\.\.|…)?\s?(?=[A-Za-zÀ-ÿ♔-♟O0])")


def _fim_do_cabecalho(texto: str, desde: int) -> int:
    m = _RE_PRIMEIRO_LANCE.search(texto, desde)
    return m.start() if m is not None else len(texto)
