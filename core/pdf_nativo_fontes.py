"""
O vocabulário e as fontes da camada do PDF nascido digital (F110): os modos de leitura, a fonte
e o produtor de OCR, os mapas de figurina e de diagrama por fonte, o glifo sem Unicode lido pelo
nome e a figurina que vem como imagem na linha.

Saiu do `core/pdf_nativo.py` na PD-35, quando ele, com 3.223 linhas, foi repartido por
assunto. O `pdf_nativo.py` reexporta cada nome daqui, e quem os importava de lá (o
AbbyChessCraft entre eles) continua importando. O que os testes e as medidas trocam no
`pdf_nativo` (e quem chama isso) ficou lá, porque a troca vale só para quem busca o nome nele.
"""

from __future__ import annotations

import os
import re
import statistics
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, Optional, Sequence, Tuple

import fitz

from core import render_diagrama

# ----------------------------------------------------------------------
# O vocabulário
# ----------------------------------------------------------------------

#: `PaginaExtraida.leitura` da página que veio daqui, e da que veio do OCR.
LEITURA_CAMADA = "camada"


LEITURA_IMAGEM = "imagem"


#: Os três valores de `livro.extrair(camada=...)`.
#:
#: `"nunca"` é o padrão da API, e não é timidez: os instrumentos que medem o
#: OCR (`ab_ocr_livro.py`, `rodada_do_corpus.py`) chamam `livro.extrair`, e uma
#: página que passasse a vir da camada mudaria o número deles sem mudar o
#: leitor. Quem quer o livro — a exportação, o documento editorial — pede
#: `"auto"`. `"sempre"` é a mão do usuário sobre a régua: lê da camada toda
#: página que tem texto, inclusive o OCR de fábrica que a régua recusaria.
MODOS = ("nunca", "auto", "sempre")


#: O começo do motivo da recusa da página do ClearScan — ver `Veredito.clearscan`.
MOTIVO_CLEARSCAN = "fonte sintetizada pelo OCR"


#: As bandeiras da extração: o espaço entra como caractere (é ele que separa
#: palavra em livro composto), o que está fora da página não entra, e a
#: ligadura sai desfeita — `ﬁ` vira `fi`, que é o que o dicionário conhece.
FLAGS_DO_TEXTO = fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_MEDIABOX_CLIP


#: Menos que isto de caracteres visíveis e a página não tem camada de texto —
#: é a capa, a página em branco, a página que é só foto. Ela vai para o OCR,
#: que sabe fazer dela uma figura (`livro.extrair_pagina`, página de imagem).
CARACTERES_MINIMOS = 10


#: A fração de caracteres com cara de OCR de fábrica que a régua tolera.
#:
#: **Não é zero porque o livro nascido digital também tem o seu resíduo**, e
#: o que decide não é o resíduo. Medido: o Yusupov do ClearScan tem 27
#: caracteres invisíveis em 1.750 (1,5%) e *todos os outros* numa fonte `Fd`; o
#: Dvoretsky tem zero dos dois. Dois por cento separa os dois mundos com folga
#: dos dois lados.
LIMITE_DE_OCR = 0.02


#: Abaixo deste corpo, em pontos, o glifo é resíduo de composição e não texto.
#:
#: Medido no Dvoretsky: cada casa do diagrama vem acompanhada de um espaço de
#: **0,7 pt** em Chess-Merida (81.472 deles no livro), que não desenha nada e
#: dobraria a contagem de casas.
TAMANHO_MINIMO = 2.0


#: A fração da área da página que uma imagem precisa cobrir para a página ser
#: uma digitalização com texto por cima.
COBERTURA_DE_DIGITALIZACAO = 0.85


#: Fração do texto que pode estar fora da horizontal antes de a régua recusar.
#: O texto girado é do `core/vertical.py`, que lê a imagem.
LIMITE_DE_GIRADOS = 0.2


# ----------------------------------------------------------------------
# As fontes, pelo nome
# ----------------------------------------------------------------------

_SUBCONJUNTO = re.compile(r"^[A-Z]{6}\+")


def _chave(nome: str) -> str:
    """O nome da fonte sem subconjunto e sem pontuação: `ABCDEF+Chess-Merida` → `chessmerida`."""
    return re.sub(r"[^0-9a-z]", "", _SUBCONJUNTO.sub("", str(nome or "")).lower())


#: As fontes que o ClearScan do Acrobat sintetiza a partir do glifo
#: digitalizado — `Fd350139`, `Fd543593`. Os três livros "editáveis" do corpus
#: as têm, e o Unicode delas é o que o OCR do Acrobat achou.
_CLEARSCAN = re.compile(r"^fd\d+$")


#: Fontes que só existem numa camada de OCR: a invisível do Acrobat, a do
#: Tesseract (`GlyphLessFont`).
FONTES_DE_OCR = frozenset({"hiddenhorzocr", "hiddenvertocr", "glyphlessfont"})


#: Programas cujo carimbo em `producer`/`creator` diz que o texto do PDF saiu
#: de um reconhecimento. O Paper Capture é o do ClearScan e o da camada
#: invisível do Acrobat.
PRODUTORES_DE_OCR = ("paper capture", "clearscan", "finereader", "abbyy",
                     "tesseract", "ocrmypdf", "omnipage", "readiris")


def fonte_de_ocr(nome: str) -> bool:
    """A fonte é das que um OCR de fábrica escreve?"""
    chave = _chave(nome)
    return bool(_CLEARSCAN.match(chave)) or chave in FONTES_DE_OCR


def produtor_de_ocr(carimbo: str) -> Optional[str]:
    """O programa de OCR que o carimbo do PDF denuncia, ou `None`."""
    baixo = str(carimbo or "").lower()
    for nome in PRODUTORES_DE_OCR:
        if nome in baixo:
            return nome
    return None


def produtor(doc: fitz.Document) -> str:
    """`producer` e `creator` do PDF, juntos — os dois carimbam o OCR."""
    meta = doc.metadata or {}
    return " ".join(p for p in (meta.get("producer"), meta.get("creator")) if p)


# ----------------------------------------------------------------------
# A figurina do texto corrido
# ----------------------------------------------------------------------

#: A codificação das figurinas do ChessBase, **medida na chave de símbolos do
#: próprio Dvoretsky** (p. 788, "Signs and Symbols", que imprime cada símbolo
#: na `SemFigNormal` ao lado do que ele quer dizer) e no uso: `R+§ vs R+§` é
#: "torre e peão contra torre e peão", e o `…` da `SemFig` abre `(… 3...cxb6)`,
#: que é "com a ideia de" — as reticências dos lances vêm em Times.
#:
#: **O ponto de código de chegada é o da barra rápida** (`core/nags.py`), e não
#: o da Wikipedia: `Δ` e não `∆`, `⇄` e não `⇆`. É a mesma regra que impede duas
#: classes ensinando o mesmo símbolo ao modelo.
#:
#: O `+–`/`–+` fica com o travessão: é o que o livro imprime e o que o leitor
#: de imagem escreve (`livro._TRACOS_DO_MOTOR`). Caractere da fonte que não está
#: aqui passa como veio — ele é o que o PDF diz, e inventar tradução seria pior.
FIGURINAS_CHESSBASE = {
    "K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "§": "♙",
    "²": "⩲", "³": "⩱", "µ": "∓", "™": "□", "…": "Δ", "„": "⇄",
}


#: A codificação "SP" do ChessBase — `SPTimeFig`, `SPAriesFig`, `FigurineCB
#: TimeSP`, `FigurineCB AriesSP` —, que a Quality Chess usa nos livros e nas
#: newsletters: a peça mora em `¢£¤¥¦` (rei, dama, cavalo, bispo, torre) e não na
#: letra. **Medida no Odds & Ends (2012)**, recortando a 300 dpi um exemplo de
#: cada caractere que a fonte escreve no livro inteiro e lendo o desenho:
#: `©` é o `=` sobre o `∞` (compensação), `¹` o segmento (melhor é), `÷` o
#: infinito, `ƒ` a seta para cima (iniciativa), `‚` a seta (ataque), `‡` o
#: círculo com ponto (zugzwang), `‘` a seta dupla (coluna) e `”` o quadrado
#: partido (centro). O `μ` grego de uma página do `SPAriesFig` é o `µ`.
#: Os pontos de chegada são os de `core/nags.py`, como no mapa de cima.
FIGURINAS_CHESSBASE_SP = {
    "¢": "♔", "£": "♕", "¦": "♖", "¥": "♗", "¤": "♘", "§": "♙",
    "©": "⯹", "²": "⩲", "³": "⩱", "µ": "∓", "μ": "∓", "¹": "⌓", "÷": "∞",
    "ƒ": "↑", "‚": "→", "„": "⇄", "…": "Δ", "‡": "⨀", "™": "□",
    "‘": "⇔", "”": "⊞",
}


#: A fonte de figurina genérica: só as maiúsculas são peça (F2.3, o `Bb5` que
#: virava `♗♝5`). É o que o perfil `10_figurina_unica` faz com as figurinas.
FIGURINAS_SIMPLES = {"K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "P": "♙"}


#: A `SkakNew-Figurine` (regular e bold), **montada pela tabela da própria fonte**
#: (`fonts/SkakNew.pdf`, p. 2, que imprime cada tecla ao lado do glifo; ME-00e do motor
#: de estrutura, M-54). Caiu na `figurine` genérica, e lá saía errada: o `P` dela é `‖`,
#: e não o peão (que é o `p`); o `X` é a captura (`♗Xc3`); e os símbolos — `f` é `⩲`, `c`
#: é `±` — saíam como letra. O ponto de código de chegada é o da barra rápida
#: (`core/nags.py`): `⨀` (o `D`, que a fonte desenha `⊙`), `⨁` (o `T`, que ela desenha
#: `⊕`), `⇄` (o `V`), `⯹` (o `n`, a compensação). O `+–`/`–+` fica com o travessão, como
#: na `SemFig`. Os glifos sem código NAG (`a d o q r s t u y P S G H I L M l m v`) viram o
#: símbolo que a fonte desenha, e não a letra. **A letra de coluna seguida de dígito é
#: casa** (`f3` não vira `⩲3`): `_caractere` olha o glifo seguinte.
FIGURINAS_SKAKNEW = {
    "K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "p": "♙", "X": "x",
    "A": "→", "C": "↑", "D": "⨀", "E": "△", "F": "□", "G": "⇗", "H": "⇔", "I": "⊞",
    "J": "✕", "L": "⊥", "M": "⟪", "O": "⟫", "P": "‖", "S": ">", "T": "⨁", "U": "○",
    "V": "⇄", "a": "⧉", "b": "⌓", "c": "±", "d": "⦂", "e": "∓", "f": "⩲", "g": "⩱",
    "h": "+–", "i": "–+", "j": "=", "k": "∞", "l": "—", "m": "#", "n": "⯹", "o": "◪",
    "q": "○-○", "r": "♁", "s": "▚", "t": "↻", "u": "○○", "v": "∟", "x": "✕", "y": "◯",
}


#: `(trecho do nome da fonte, mapa)` — o primeiro que casa ganha.
#:
#: **Não são os perfis de `config/profiles`, e é de propósito.** Aqueles servem
#: para reescrever o PDF, depois de `chess_pdf_processor.is_chess_font` já ter
#: decidido que o span é de xadrez; os padrões deles são largos (`alpha`,
#: `diagram`), e aplicados ao texto corrido de um livro qualquer trocariam o
#: `b` de uma fonte chamada `AlphaSans` por bispo preto. Aqui a lista é curta e
#: cada linha foi vista num PDF.
#:
#: As `FigurineCB …SP` entram antes da `figurine` genérica, e **sem** as letras
#: de peça: nas páginas que o ChessBase imprime, o texto corrido inteiro está
#: nessa fonte — o `B` de `Black` é letra, e virava `♗lack`.
FONTES_DE_FIGURINA: Tuple[Tuple[str, Dict[str, str]], ...] = (
    ("semfig", FIGURINAS_CHESSBASE),
    ("sptimefig", FIGURINAS_CHESSBASE_SP),
    ("spariesfig", FIGURINAS_CHESSBASE_SP),
    ("figurinecbtimesp", FIGURINAS_CHESSBASE_SP),
    ("figurinecbariessp", FIGURINAS_CHESSBASE_SP),
    ("skaknewfigurine", FIGURINAS_SKAKNEW),
    ("figurine", FIGURINAS_SIMPLES),
)


#: Os caracteres de texto que querem dizer outra coisa num livro de xadrez.
#:
#: O Dvoretsky compõe o zugzwang com o `ʘ` (U+0298, o clique bilabial do
#: alfabeto fonético) — a chave de símbolos dele diz "ʘ zugzwang" —, e o
#: símbolo da barra rápida é o `⨀`. Nenhum livro de xadrez usa o clique como
#: letra.
EQUIVALENTES = {"ʘ": "⨀"}


#: A figurina de cada peça, pela letra do FEN — a figurina do texto corrido é
#: uma só para os dois lados (F1.1).
_FIGURINA_DA_LETRA = {"K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "P": "♙"}


def mapa_de_figurina(nome_da_fonte: str) -> Optional[Dict[str, str]]:
    """O mapa de uma fonte de figurina do texto corrido, ou `None`."""
    chave = _chave(nome_da_fonte)
    for trecho, mapa in FONTES_DE_FIGURINA:
        if trecho in chave:
            return mapa
    return None


def _sem_simbolo(caractere: str) -> str:
    """
    O caractere de uma fonte de símbolos, sem o deslocamento da área privada.

    A `MERIFONT.TTF` original só tem `cmap` Symbol (3,0), com os glifos em
    U+F020–U+F0FF (`fontes_de_diagrama.json`); um PDF composto com ela pode
    trazer a casa `+` como U+F02B. Tirar o `0xF000` devolve o teclado do mapa.
    """
    codigo = ord(caractere)
    if 0xF020 <= codigo <= 0xF0FF:
        return chr(codigo - 0xF000)
    return caractere


# ----------------------------------------------------------------------
# A fonte de diagrama
# ----------------------------------------------------------------------

@dataclass(frozen=True)
class MapaDeDiagrama:
    """
    O que cada glifo de uma fonte de diagrama quer dizer, para **ler**.

    Sai do mesmo `fontes_de_diagrama.json` que o `render_diagrama` usa para
    desenhar, e acrescenta o que só a leitura precisa: a outra forma da casa
    vazia, as marcas e o rótulo que a moldura traz desenhado.
    """

    nome: str
    #: caractere → (letra do FEN ou None, "clara" | "escura")
    casas: Dict[str, Tuple[Optional[str], str]]
    #: caractere → cor da casa **marcada** (vazia, com um sinal por cima)
    marcas: Dict[str, str] = field(default_factory=dict)
    #: os caracteres que são pedaço de moldura
    moldura: frozenset = frozenset()
    #: caractere de moldura que traz o rótulo da fila → a fila (1..8)
    filas: Dict[str, int] = field(default_factory=dict)
    #: caractere de moldura que traz o rótulo da coluna → a coluna (0 = a)
    colunas: Dict[str, int] = field(default_factory=dict)
    #: Os fundos de casa escura que a fonte **sobrepõe** à peça: no teclado
    #: ChessBase TT a dama preta em casa escura é o `w` e o `q` no mesmo lugar.
    #: `_grade` junta os dois num glifo só (`wq`) antes de montar a grade.
    fundos: frozenset = frozenset()
    #: O glifo solto da fonte é texto, e não pedaço de tabuleiro: a
    #: DiagramTTFritz também escreve o `+-` da avaliação no meio da frase.
    solto_e_texto: bool = False

    def de_casa(self, caractere: str) -> bool:
        return caractere in self.casas or caractere in self.marcas

    def cor(self, caractere: str) -> str:
        if caractere in self.casas:
            return self.casas[caractere][1]
        return self.marcas[caractere]


#: `(trecho do nome da fonte no PDF, mapa em fontes_de_diagrama.json)`.
#:
#: A Chess-Merida do Dvoretsky é a de Armando Marroquin, com o teclado do
#: `fonts/LEEME__D.TXT`: a casa clara vazia é "[espacio] ó `*`" e a escura é
#: `+`. O livro usa o `*`; o mapa de desenho só tem o espaço, porque desenha
#: com ele — e é por isso que a leitura acrescenta o `*` (`_CASAS_A_MAIS`).
FONTES_DE_DIAGRAMA: Tuple[Tuple[str, str], ...] = (
    ("merida", "ChessMerida-Diagram"),
    ("merifont", "ChessMerida-Diagram"),
    ("skaknewdiagram", "SkakNew-Diagram"),
)


#: A casa vazia que o mapa de desenho não tem, porque escolheu a outra forma.
_CASAS_A_MAIS = {"ChessMerida-Diagram": {"*": (None, "clara")}}


#: As marcas do teclado da Chess Merida (`LEEME__D.TXT`: "(x), (X), (.) y (:)
#: contienen símbolos auxiliares"). Minúscula — ou o ponto — na casa clara,
#: maiúscula — ou os dois-pontos — na escura, como as peças. O Dvoretsky usa o
#: `x` e o `X` nas casas-chave da p. 18.
_MARCAS = {"ChessMerida-Diagram": {"x": "clara", "X": "escura",
                                   ".": "clara", ":": "escura"}}


_mapas: Dict[str, Optional[MapaDeDiagrama]] = {}


def _mapa_chessbase_tt() -> MapaDeDiagrama:
    """
    O teclado das fontes de diagrama "TT" do ChessBase (`DiagramTTFritz`,
    `DiagramTTHabsburg`), **lido nas páginas que o ChessBase imprime em PDF**
    (p. 94 em diante do Odds & Ends): a peça é a mesma letra nas duas cores de
    casa — `p n l r q k` as pretas, maiúsculas as brancas, com `l` o bispo — e
    a casa escura leva por baixo um fundo próprio de cada peça (`z s v t w m`),
    desenhado no mesmo lugar. `-` é a casa clara vazia, `+` a escura; `X I Y`,
    `0` e `x y` são a moldura, com os números e as letras das coordenadas.
    Conferido contra a partida da p. 100: `pzpnzppsn-+` é `ppnppn2`, a fila 6
    da Ouriço depois de `12...♘c6`.

    Não está no `fontes_de_diagrama.json` porque não desenhamos com ela; a
    leitura só precisa saber o que cada glifo é, e a paridade das casas
    (`_grade`) continua sendo a prova.
    """
    pecas = {"p": "p", "n": "n", "l": "b", "r": "r", "q": "q", "k": "k"}
    fundos = {"z": "p", "s": "n", "v": "l", "t": "r", "w": "q", "m": "k"}
    casas: Dict[str, Tuple[Optional[str], str]] = {"-": (None, "clara"), "+": (None, "escura")}
    for letra, fen in pecas.items():
        casas[letra] = (fen, "clara")
        casas[letra.upper()] = (fen.upper(), "clara")
    for fundo, letra in fundos.items():
        casas[fundo + letra] = (pecas[letra], "escura")
        casas[fundo + letra.upper()] = (pecas[letra].upper(), "escura")
    filas = {str(i): i for i in range(1, 9)}
    colunas = {c: i for i, c in enumerate("abcdefgh")}
    return MapaDeDiagrama("ChessBase-DiagramTT", casas, {},
                          frozenset("XIY0xy") | frozenset(filas) | frozenset(colunas),
                          filas, colunas, fundos=frozenset(fundos), solto_e_texto=True)


#: `(trecho do nome da fonte no PDF, construtor do mapa)` das fontes que só
#: lemos — ver `_mapa_chessbase_tt`.
FONTES_SO_DE_LEITURA = (("diagramtt", _mapa_chessbase_tt),)


def _mapa_de_leitura(nome: str) -> MapaDeDiagrama:
    base = render_diagrama.mapa_da_fonte(nome)
    casas = dict(base.casas)
    casas.update(_CASAS_A_MAIS.get(nome, {}))
    moldura: set = set()
    filas: Dict[str, int] = {}
    colunas: Dict[str, int] = {}
    for pecas in base.molduras.values():
        for chave, valor in pecas.items():
            if chave == "filas":
                filas.update({c: i + 1 for i, c in enumerate(valor)})
            elif chave == "colunas":
                colunas.update({c: i for i, c in enumerate(valor)})
            if isinstance(valor, dict):
                moldura.update(valor.values())
            else:
                moldura.update(valor)
    return MapaDeDiagrama(nome, casas, dict(_MARCAS.get(nome, {})),
                          frozenset(moldura), filas, colunas)


def mapa_de_diagrama(nome_da_fonte: str) -> Optional[MapaDeDiagrama]:
    """O mapa de leitura de uma fonte de diagrama do PDF, ou `None`."""
    chave = _chave(nome_da_fonte)
    if chave in _mapas:
        return _mapas[chave]
    mapa = None
    for trecho, nome in FONTES_DE_DIAGRAMA:
        if trecho in chave:
            try:
                mapa = _mapa_de_leitura(nome)
            except (render_diagrama.FonteDesconhecida, KeyError, OSError, ValueError):
                mapa = None
            break
    else:
        for trecho, construtor in FONTES_SO_DE_LEITURA:
            if trecho in chave:
                mapa = construtor()
                break
    _mapas[chave] = mapa
    return mapa


def _de_xadrez(nome_da_fonte: str) -> bool:
    return (mapa_de_figurina(nome_da_fonte) is not None
            or mapa_de_diagrama(nome_da_fonte) is not None)


#: Trechos de nome que denunciam fonte de xadrez — a lista de
#: `chess_pdf_processor.CHESS_FONT_KEYWORDS` sem o `alpha` e o `leipzig`
#: soltos, que casariam com uma `AlphaSans` de texto corrido. Aqui o nome só
#: serve para **recusar** (`GLIFOS_DE_FONTE_SEM_MAPA`), e recusar por engano
#: custa o OCR de sempre, e não o livro.
PALAVRAS_DE_FONTE_DE_XADREZ = ("chess", "merida", "diagram", "figurin", "skak",
                               "cburnett", "chessalpha", "fritz")


#: Glifos numa fonte de xadrez sem mapa a partir dos quais a página vai ao OCR.
#:
#: Um tabuleiro são 64: com a fonte desconhecida, as casas virariam texto —
#: `l+*+` no meio da frase —, e o OCR lê o tabuleiro pela imagem. Abaixo disto
#: são figurinas soltas, que passam como a letra que o PDF diz.
GLIFOS_DE_FONTE_SEM_MAPA = 16


def _fonte_de_xadrez_sem_mapa(nome_da_fonte: str) -> bool:
    chave = _chave(nome_da_fonte)
    return (any(p in chave for p in PALAVRAS_DE_FONTE_DE_XADREZ)
            and not _de_xadrez(nome_da_fonte))


# ----------------------------------------------------------------------
# O glifo sem Unicode, lido pelo nome
# ----------------------------------------------------------------------

#: As ligaduras de apresentação (`ﬀ` a `ﬆ`) desfeitas, como `FLAGS_DO_TEXTO`
#: as desfaz quando a fonte diz o Unicode delas.
_LIGADURAS = {chr(c): unicodedata.normalize("NFKC", chr(c)) for c in range(0xFB00, 0xFB07)}


def texto_do_nome_de_glifo(nome: str) -> Optional[str]:
    """
    O texto que o nome do glifo diz, pela convenção de nomes da Adobe (AGL).

    **Existe por causa do PDF do calibre.** O Khenkin de 2012 (`1000 Checkmate
    Combinations`) compõe a prosa em CharisSIL com as ligaduras da fonte, e o
    ToUnicode que o calibre escreveu não as mapeia: o MuPDF devolve U+FFFD e a
    palavra sai `battle�eld`, `c-�le`. O nome está na tabela `post` da fonte
    embutida — o glifo 633 é `f_i` —, e o nome diz a letra: `f_i` e
    `f_i.SlantItalic` → `fi`, `f_f_l` → `ffl`, `uni0066` → `f`, `fi` → `fi`
    (a ligadura de apresentação desfeita).

    `None` quando algum pedaço do nome não diz nada (`glyph00633`, `.notdef`,
    `f_foo`): meia palavra decodificada é pior que a página ir ao OCR. Também
    `None` sem o fontTools, que é quem conhece a lista da Adobe.
    """
    try:
        from fontTools.agl import toUnicode
    except ImportError:
        return None
    base = str(nome or "").split(".")[0]
    if not base:
        return None
    saida = []
    for pedaco in base.split("_"):
        texto = toUnicode(pedaco) if pedaco else ""
        if not texto or any(c == "\ufffd" or 0xE000 <= ord(c) <= 0xF8FF for c in texto):
            return None
        saida.append("".join(_LIGADURAS.get(c, c) for c in texto))
    return "".join(saida)


def _mtime(caminho: str) -> int:
    """O `mtime` em nanossegundos, ou 0 no PDF que não está no disco."""
    try:
        return os.stat(caminho).st_mtime_ns
    except (OSError, ValueError):
        return 0


# ----------------------------------------------------------------------
# A figurina que é imagem
# ----------------------------------------------------------------------

#: Altura, em corpos da letra da página, de uma imagem que é figurina na linha.
#:
#: O calibre compõe a figurina do Khenkin como **imagem** no meio da frase —
#: 15x18 ou 19x19 px, 13,5 a 14,25 pt de altura na linha de corpo 12 (1,1 a 1,2
#: corpos). A camada de texto não tem nada ali: `1 … ♘xd4!` sai `1 … xd4!`.
FIGURINA_EM_IMAGEM = (0.5, 2.0)


#: Largura máxima dessa imagem, em corpos — a figurina é mais ou menos quadrada.
LARGURA_DA_FIGURINA = 2.5


#: Imagens na linha a partir das quais a página vai ao OCR. Uma basta: é um
#: lance sem peça. Medido: 367 das 458 páginas do Khenkin têm alguma; nenhuma
#: das 816 do Dvoretsky, que compõe a figurina em fonte.
IMAGENS_NA_LINHA = 1


def _imagens_na_linha(page: fitz.Page, letras: Sequence[Tuple[Tuple[float, ...], float]]
                      ) -> int:
    """Quantas imagens do tamanho da letra estão na linha de texto, encostadas
    numa letra (a menos de um corpo, na mesma faixa de altura)."""
    if not letras:
        return 0
    corpo = statistics.median(tamanho for _caixa, tamanho in letras)
    if corpo <= 0:
        return 0
    baixa, alta = FIGURINA_EM_IMAGEM
    candidatas = []
    for info in page.get_image_info():
        caixa = fitz.Rect(info.get("bbox") or (0, 0, 0, 0))
        if (baixa * corpo <= caixa.height <= alta * corpo
                and caixa.width <= LARGURA_DA_FIGURINA * corpo):
            candidatas.append(caixa)
    achadas = 0
    for caixa in candidatas:
        for (x0, y0, x1, y1), _tamanho in letras:
            sobre = min(caixa.y1, y1) - max(caixa.y0, y0)
            if sobre < 0.5 * min(caixa.height, y1 - y0):
                continue
            if max(x0 - caixa.x1, caixa.x0 - x1) <= corpo:
                achadas += 1
                break
    return achadas
