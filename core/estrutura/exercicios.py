"""Os exercícios do livro: o rótulo impresso, o enunciado, a estipulação e o par com a solução
(ME-06 do motor de estrutura, M-17).

**Por que existe.** Livro de xadrez é, muitas vezes, livro de exercícios: um diagrama com um número
("16-46 W?", "Exercise 1.2", "Test 3, position 5", "★★"), um enunciado ("White to play and win",
"Black to play and mate in 2") e, longe dali — no fim do capítulo ou do livro —, a solução com o
mesmo número. O leitor só sabia o número do diagrama do Dvoretsky e a letra do lado em inglês
(`pdf_nativo._NUMERO_DO_DIAGRAMA`, `MARCAS_DO_LADO`); os outros formatos não casavam, e `3.12`
virava número de diagrama sem capítulo. Aqui mora uma gramática só,
`prefixo? número_composto sufixo_de_lado? dificuldade?`, para todos os caminhos: o leitor reexporta
os dois padrões de antes (a leitura não muda), e cada adaptador lê o parágrafo vizinho com
`rotulo_impresso`.

**O par exercício ↔ solução** tem espaço de nomes: a chave é (capítulo ou teste, número) — `3.12`,
`3-12`, `3/12` trazem as duas partes; um `12` sozinho pega o capítulo do título mais próximo
("Chapter 3 – Solutions") —; colisão ou falta de espaço de nomes é `indeciso`, nunca o número nu no
livro inteiro. Com a chave única, o par exige só que a linha inteira da solução seja legal no
diagrama do exercício (≥ 1 meio-lance; no `#n`, 2n − 1 com mate). O **enunciado** dá o lado como
sugestão, com as marcas de `pt`, `es` e `de` (a tabela do leitor fica em `en`: estendê-la mudaria
a leitura). A **estipulação** se lê, e só o `#n` direto se confere.

Núcleo puro (M-29): só a biblioteca padrão e o `python-chess`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final, Optional

#: O número do diagrama do leitor: `1-7`, `12-42`, `(9-220)`, `1-99*`, `Diagram 23`, `(23)`. Movido
#: de `pdf_nativo` (que o reexporta) sem mudar: é a régua da legenda estrita da camada.
_NUMERO_DO_DIAGRAMA = re.compile(
    r"^(?:\(?(?:diagrama?\s+|diag\.\s*)\d{1,3}[a-z]?\)?"
    r"|\(?\d{1,3}[-–.]\d{1,4}[a-z]?\)?"
    r"|\(\d{1,3}[a-z]?\))\*?$", re.I)

#: O número do exercício que o Dvoretsky põe entre o do diagrama e a letra do lado: `1/4` é o
#: quarto exercício do capítulo 1. Movido de `pdf_nativo`, como o de cima.
_NUMERO_DO_EXERCICIO = re.compile(r"^\d{1,2}/\d{1,3}$")

#: As letras do lado no rótulo, por idioma (só sugerem: a tabela do leitor, `MARCAS_DO_LADO`, fica
#: em `en`). Em português o `B` é das brancas: a letra de um idioma lida no outro inverteria o lado.
MARCAS_DE_LADO: Final[dict[str, dict[str, str]]] = {
    "en": {"W": "w", "B": "b"},
    "pt": {"B": "w", "P": "b", "N": "b"},
    "es": {"B": "w", "N": "b"},
    "de": {"W": "w", "S": "b"},
}

#: As frases do enunciado que dão o lado, por idioma (sugestão, nunca decisão).
_FRASES_DO_LADO: Final[dict[str, tuple[tuple[str, str], ...]]] = {
    "en": ((r"\bwhite\s+(?:to\s+(?:play|move)|plays|moves|wins|draws)\b", "w"),
           (r"\bblack\s+(?:to\s+(?:play|move)|plays|moves|wins|draws)\b", "b")),
    "pt": ((r"\b(?:as\s+)?brancas\s+(?:jogam|ganham|empatam)\b|\bjogam\s+as\s+brancas\b", "w"),
           (r"\b(?:as\s+)?pretas\s+(?:jogam|ganham|empatam)\b|\bjogam\s+as\s+pretas\b|\bnegras\s+jogam\b", "b")),
    "es": ((r"\b(?:juegan|ganan)\s+(?:las\s+)?blancas\b|\blas\s+blancas\s+(?:juegan|ganan)\b", "w"),
           (r"\b(?:juegan|ganan)\s+(?:las\s+)?negras\b|\blas\s+negras\s+(?:juegan|ganan)\b", "b")),
    "de": ((r"\bwei(?:ß|ss)\s+(?:am\s+zug|zieht|gewinnt)\b", "w"),
           (r"\bschwarz\s+(?:am\s+zug|zieht|gewinnt)\b", "b")),
}

_PREFIXOS: Final[tuple[tuple[str, str], ...]] = (
    ("solucao", r"(?:solutions?|solução|soluções|solución|soluciones|lösung(?:en)?)(?:\s+(?:to|para|de|zu))?"),
    ("exercicio", r"(?:exercises?|exercícios?|ejercicios?|aufgaben?|ex\.)"),
    ("teste", r"(?:test|teste)\s+(?P<n_teste>\d{1,3})\s*,\s*(?:position|posição|posición|stellung)"),
    ("diagrama", r"(?:diagram|diagrama|diag\.|d)"),
    ("posicao", r"(?:position|posição|posición|stellung)"),
)
_RE_PREFIXO = re.compile(r"(?:" + "|".join(f"(?P<{nome}>{rx})" for nome, rx in _PREFIXOS) + r")\s*", re.I)
_RE_NUMERO = re.compile(r"(?P<a>\d{1,3})(?:(?P<sep>[-–—./])(?P<b>\d{1,3}))?(?P<letra>[a-z])?(?![\d])")
_RE_LADO = re.compile(r"\s*(?:\((?P<entre>[A-Z])\??\)|(?P<solta>[A-Z])(?P<pergunta1>\?)?)(?![A-Za-z])")
#: Os enfeites em volta do número (`⮞Ex. 22-4⮜`, `➤ Ex. 22-4 ◀`, no Yusupov) e os triângulos do lado
#: (`△` brancas jogam, `▼` negras jogam: a mesma tabela de `core.lado_a_jogar.SIMBOLOS_DO_LADO`, que o
#: núcleo não importa), que dispensam idioma.
_ABRE_ENFEITE = "⮞➤►▶»"
_FECHA_ENFEITE = "⮜◀◄«"
TRIANGULOS_DO_LADO: Final[dict[str, str]] = {"△": "w", "▼": "b"}
_RE_TRIANGULO = re.compile(r"\s*(?P<triangulo>[△▼])")
_RE_DIFICULDADE = re.compile(r"\s*(?P<estrelas>[★☆*]{1,4})")
#: O que segue o ponto de um número de lance ("1.e4", "1. Nf3", "23...Rf8"): então não é rótulo.
_RE_LANCE_DEPOIS = re.compile(r"\s?(?:\.\.|…)?\s?(?:[a-h][1-8x]|[KQRBN♔-♟][a-h1-8]?x?[a-h][1-8]|O-O)")


@dataclass(frozen=True)
class RotuloImpresso:
    """O rótulo de um diagrama ou exercício como o livro o imprimiu.

    `prefixo` ∈ `diagrama`, `exercicio`, `solucao`, `teste`, `posicao`, `""`; `capitulo` e `numero`
    são a chave (o capítulo, ou o teste, é `None` no número nu); `exercicio` é o segundo número do
    Dvoretsky (`11/6` em "11-27 11/6 B?"); `lado` é `w`/`b` pela letra do idioma; `pergunta`, o `?`
    do exercício; `dificuldade`, as estrelas (nunca parte do número). `fim` é onde o rótulo acaba."""

    prefixo: str
    impresso: str
    capitulo: Optional[int]
    numero: int
    exercicio: Optional[tuple[int, int]] = None
    lado: Optional[str] = None
    pergunta: bool = False
    dificuldade: int = 0
    inicio: int = 0
    fim: int = 0


def rotulo_impresso(texto: str, idioma: str = "en") -> Optional[RotuloImpresso]:
    """O rótulo que começa o `texto`, pela gramática `prefixo? número_composto sufixo_de_lado?
    dificuldade?`; `None` quando o texto não começa por um. Só estrelas ("★★") são um rótulo de
    dificuldade sem número (`numero` 0)."""
    texto = str(texto or "")
    inicio = len(texto) - len(texto.lstrip())
    while inicio < len(texto) and (texto[inicio] in _ABRE_ENFEITE or texto[inicio].isspace()):
        inicio += 1
    estrelas = _RE_DIFICULDADE.match(texto, inicio)
    if estrelas is not None and estrelas.end() == len(texto.rstrip()):
        return RotuloImpresso("", texto[inicio:estrelas.end()].strip(), None, 0,
                              dificuldade=len(estrelas.group("estrelas")), inicio=inicio, fim=estrelas.end())
    pos, prefixo, teste = inicio, "", None
    m = _RE_PREFIXO.match(texto, pos)
    if m is not None:
        prefixo = next(nome for nome, _rx in _PREFIXOS if m.group(nome) is not None)
        teste = int(m.group("n_teste")) if prefixo == "teste" else None
        # O `D` sozinho só é prefixo colado ao número ("D23"), nunca a palavra "D" solta.
        if prefixo == "diagrama" and m.group("diagrama").lower() == "d" and m.end() != pos + 1:
            return None
        pos = m.end()
    aberto = texto.startswith("(", pos)
    numero = _RE_NUMERO.match(texto, pos + aberto)
    if numero is None:
        return None
    fim = numero.end()
    if aberto:
        if not texto.startswith(")", fim):
            return None
        fim += 1
    if texto.startswith("*", fim):
        fim += 1
    fecho = len(texto[fim:]) - len(texto[fim:].lstrip())
    if texto[fim + fecho:fim + fecho + 1] in tuple(_FECHA_ENFEITE):
        fim += fecho + 1
    a, b = int(numero.group("a")), numero.group("b")
    capitulo, n = (teste, a) if b is None else (a, int(b))
    if b is None and teste is None:
        capitulo = None
    impresso = texto[pos:fim]
    exercicio = None
    # O segundo número do Dvoretsky: "11-27 11/6 B?".
    segundo = re.compile(r"\s+(\d{1,2})/(\d{1,3})(?![\d])").match(texto, fim)
    if segundo is not None:
        exercicio = (int(segundo.group(1)), int(segundo.group(2)))
        fim = segundo.end()
    lado, pergunta = None, False
    marca = _RE_LADO.match(texto, fim)
    if marca is not None:
        letra = marca.group("entre") or marca.group("solta")
        if letra in MARCAS_DE_LADO.get(idioma, {}):
            lado = MARCAS_DE_LADO[idioma][letra]
            pergunta = marca.group("pergunta1") is not None or "?" in marca.group(0)
            fim = marca.end()
    dificuldade = 0
    estrelas = _RE_DIFICULDADE.match(texto, fim)
    if estrelas is not None:
        dificuldade = len(estrelas.group("estrelas"))
        fim = estrelas.end()
    triangulo = _RE_TRIANGULO.match(texto, fim)
    if triangulo is not None and lado is None:
        lado = TRIANGULOS_DO_LADO[triangulo.group("triangulo")]
        fim = triangulo.end()
    # O número tem de acabar aí: "12. 1.Rxe5" é número de exercício seguido de lance; "3.12" sem
    # separador depois é o número composto; "1.e4" não é rótulo.
    depois = texto[fim:fim + 1]
    if depois and not (depois.isspace() or depois in ".:)"):
        return None
    if depois == "." and _RE_LANCE_DEPOIS.match(texto, fim + 1):
        return None
    return RotuloImpresso(prefixo, impresso, capitulo, n, exercicio, lado, pergunta, dificuldade, inicio, fim)


def e_so_rotulo(texto: str, idioma: str = "en") -> bool:
    """O texto inteiro é o rótulo de um diagrama ("16-46 W?", "11-27 11/6 B?", "Diagram 5-1"): a
    marca da legenda, que não é texto do parágrafo (§4.6c (f)) e não recebe função."""
    rotulo = rotulo_impresso(texto, idioma)
    if rotulo is None:
        return False
    resto = str(texto)[rotulo.fim:].strip()
    return not resto or resto in (".", ":")


def lado_do_enunciado(texto: str, idioma: str = "en") -> Optional[str]:
    """O lado que o enunciado diz ("White to play", "Pretas jogam e ganham"), como sugestão; `None`
    quando ele não diz, ou diz os dois."""
    achados = {lado for rx, lado in _FRASES_DO_LADO.get(idioma, ()) if re.search(rx, str(texto), re.I)}
    return achados.pop() if len(achados) == 1 else None


_RE_ESTIPULACAO = re.compile(r"(?P<tipo>[hs]?)#\s?(?P<n>\d)|\bmates?\s+(?:in|em|en)\s+(?P<n2>\d)\b"
                             r"|\bmatt\s+in\s+(?P<n3>\d)\s+z(?:ü|ue)gen\b", re.I)


def estipulacao(texto: str) -> Optional[tuple[str, int]]:
    """A estipulação do enunciado: `("#", n)` no mate direto em n ("#2", "mate in 2", "mate em 3",
    "Matt in 2 Zügen"), `("h#", n)` ou `("s#", n)` no de ajuda e no autoafogado (lidos, nunca
    conferidos); `None` sem estipulação."""
    m = _RE_ESTIPULACAO.search(str(texto))
    if m is None:
        return None
    if m.group("n") is not None:
        return (f"{m.group('tipo').lower()}#", int(m.group("n")))
    return ("#", int(m.group("n2") or m.group("n3")))


# ----------------------------------------------------------------------
# O par exercício ↔ solução
# ----------------------------------------------------------------------

#: O título que abre a seção de soluções ("Chapter 3 – Solutions", "Soluções"): nela, o número nu
#: ("12.") é rótulo de solução, com o capítulo do título.
_RE_SECAO_DE_SOLUCOES = re.compile(r"\b(?:solutions?|soluç(?:ão|ões)|solución|soluciones|lösungen)\b", re.I)
_RE_CAPITULO = re.compile(r"\b(?:chapter|capítulo|capitulo|kapitel|cap\.)\s+(\d{1,3})\b|^\s*(\d{1,3})\s+[A-Z]", re.I)
#: Até quantos itens depois do rótulo a solução procura a primeira linha de lances.
ITENS_DA_SOLUCAO = 4


@dataclass(frozen=True)
class Pareamento:
    """O que o pareamento devolve à árvore e ao motor: os exercícios (`modelo.Exercicio`); a raiz de
    cada solução pareada, pelo item onde a linha dela começa (`(fen, lado)`, a M-20 (d) que escolhe
    primeiro o diagrama do exercício de mesmo número); os itens que são rótulo de solução (delimitam
    a partida); e as suspeitas `(codigo, item, inicio, fim, lido, mensagem)`."""

    exercicios: tuple
    raizes: dict
    rotulos_de_solucao: frozenset
    suspeitas: tuple


def parear(itens, linhas: dict, mapa, cache: Optional[dict] = None, idioma: str = "en") -> Pareamento:
    """Os exercícios dos `itens` e o par de cada um com a solução (M-17). `linhas[k]` é a primeira
    linha de lances do item `k` (`(texto, numero, lado)`, fora de parênteses), já tokenizada pela
    árvore com o `mapa` da notação do livro."""
    from core.estrutura.itens import Ancora, ItemDeDiagrama, ItemDeTexto, ItemDeTitulo, contexto_local
    from core.estrutura.modelo import Exercicio

    def ancora(k: int, inicio: int, fim: int) -> Ancora:
        item = itens[k]
        texto = getattr(item, "texto", "") or ""
        chave = getattr(item, "chave", None)
        return Ancora(chave[0] if isinstance(chave, tuple) else -1, k, inicio, fim, contexto_local(texto, inicio, fim))

    exercicios: list[tuple] = []          # (chave, k do rótulo, rótulo, k do diagrama, fen, texto do enunciado)
    solucoes: list[tuple] = []            # (chave, k do rótulo, rótulo)
    capitulo: Optional[int] = None
    secao_de_solucoes = False
    #: Os diagramas que já têm o rótulo de exercício antes deles: o rótulo que vem depois de um
    #: deles não é a legenda do exercício, é a solução (ou outra coisa).
    com_rotulo: set = set()
    for k, item in enumerate(itens):
        texto = getattr(item, "texto", "") or ""
        if isinstance(item, ItemDeTitulo):
            m = _RE_CAPITULO.search(texto)
            if m is not None:
                capitulo = int(m.group(1) or m.group(2))
            secao_de_solucoes = bool(_RE_SECAO_DE_SOLUCOES.search(texto))
        if not isinstance(item, (ItemDeTexto, ItemDeTitulo)):
            continue
        rotulo = rotulo_impresso(texto, idioma)
        if rotulo is None or rotulo.numero <= 0:
            continue
        seguinte = itens[k + 1] if k + 1 < len(itens) else None
        anterior = itens[k - 1] if k else None
        # O rótulo de exercício ("Ex. 1-5", "Test 3, position 5", o "W?" do Dvoretsky), e não o de
        # diagrama ("Diagram 1-5" é outro espaço de nomes no mesmo livro).
        de_exercicio = rotulo.prefixo in ("exercicio", "teste", "posicao") or rotulo.pergunta
        so_rotulo = de_exercicio and e_so_rotulo(texto, idioma)
        # O enunciado ("White to play and mate in 2") pode vir entre o rótulo e o diagrama, ou depois
        # da legenda: um parágrafo curto sem lance.
        enunciado = k + 1 if _e_enunciado(itens, linhas, k + 1) else None
        depois = itens[enunciado + 1] if enunciado is not None and enunciado + 1 < len(itens) else seguinte
        texto_do_enunciado = texto + (" " + itens[enunciado].texto if enunciado is not None else "")
        if so_rotulo and isinstance(depois, ItemDeDiagrama) and depois.fen:
            exercicios.append((_chave(rotulo, capitulo), k, rotulo, (enunciado or k) + 1, depois.fen,
                               texto_do_enunciado))
            com_rotulo.add((enunciado or k) + 1)
        elif so_rotulo and isinstance(anterior, ItemDeDiagrama) and anterior.fen and k - 1 not in com_rotulo:
            exercicios.append((_chave(rotulo, capitulo), k, rotulo, k - 1, anterior.fen, texto_do_enunciado))
        elif isinstance(item, ItemDeTexto) and not isinstance(seguinte, ItemDeDiagrama) and (
                rotulo.prefixo in ("solucao", "exercicio") or (secao_de_solucoes and rotulo.prefixo == "")):
            solucoes.append((_chave(rotulo, capitulo, solucao=True), k, rotulo))

    por_chave_ex: dict = {}
    for ex in exercicios:
        por_chave_ex.setdefault(ex[0], []).append(ex)
    por_chave_sol: dict = {}
    for sol in solucoes:
        por_chave_sol.setdefault(sol[0], []).append(sol)
    saida, raizes, suspeitas = [], {}, []
    for chave, k, rotulo, diagrama, fen, enunciado in exercicios:
        estipulado = estipulacao(enunciado)
        base = dict(rotulo=rotulo.impresso, enunciado=ancora(k, rotulo.inicio, rotulo.fim), diagrama=diagrama,
                    chave=tuple(chave[1:]) if chave else (),
                    estipulacao=f"{estipulado[0]}{estipulado[1]}" if estipulado else "")
        lado = rotulo.lado or lado_do_enunciado(enunciado, idioma) or ""
        candidatas = por_chave_sol.get(chave, []) if chave is not None else []
        if chave is None or len(por_chave_ex[chave]) > 1 or len(candidatas) > 1:
            saida.append(Exercicio(solucao=None, lado=lado, estado="indeciso", **base))
            continue
        if not candidatas:
            saida.append(Exercicio(solucao=None, lado=lado, estado="sem_solucao", **base))
            continue
        _chave_sol, ks, rotulo_sol = candidatas[0]
        onde, linha = _linha_da_solucao(itens, linhas, ks)
        jogada = _joga(fen, lado, linha, mapa, cache) if linha else None
        if jogada is None:
            saida.append(Exercicio(solucao=ancora(ks, rotulo_sol.inicio, rotulo_sol.fim), lado=lado,
                                   estado="solucao_ilegal", **base))
            continue
        lado_da_linha, board, meios = jogada
        saida.append(Exercicio(solucao=ancora(ks, rotulo_sol.inicio, rotulo_sol.fim), lado=lado or lado_da_linha,
                               estado="pareado", **base))
        raizes[onde] = (fen, lado or lado_da_linha)
        if estipulado is not None and estipulado[0] == "#" and not _mate_em(fen, lado or lado_da_linha, linha,
                                                                           estipulado[1], mapa, cache):
            suspeitas.append(("estipulacao_nao_confere", ks, rotulo_sol.inicio, rotulo_sol.fim, rotulo_sol.impresso,
                              f"a solução de {rotulo.impresso} não dá mate em {estipulado[1]}"))
    for chave, ks, rotulo_sol in solucoes:
        if chave is None or chave not in por_chave_ex:
            suspeitas.append(("solucao_sem_exercicio", ks, rotulo_sol.inicio, rotulo_sol.fim, rotulo_sol.impresso,
                              f"a solução {rotulo_sol.impresso} não tem exercício com o mesmo número"))
    rotulos = frozenset(ks for chave, ks, _r in solucoes
                        if chave is not None and len(por_chave_sol.get(chave, ())) == 1)
    return Pareamento(tuple(saida), raizes, rotulos, tuple(suspeitas))


#: O enunciado é curto: mais que isto é texto do livro, e não a pergunta do exercício.
CARACTERES_DO_ENUNCIADO = 160


def _e_enunciado(itens, linhas: dict, j: int) -> bool:
    """O item `j` é um enunciado: um parágrafo curto, sem lance, que diz o lado ou a estipulação."""
    from core.estrutura.itens import ItemDeTexto

    if j >= len(itens) or not isinstance(itens[j], ItemDeTexto) or linhas.get(j):
        return False
    texto = itens[j].texto or ""
    return (len(texto) <= CARACTERES_DO_ENUNCIADO and rotulo_impresso(texto) is None
            and (lado_do_enunciado(texto) is not None or estipulacao(texto) is not None))


def _chave(rotulo: RotuloImpresso, capitulo: Optional[int], solucao: bool = False) -> Optional[tuple]:
    """A chave do rótulo para o pareamento: o espaço de nomes e (capítulo ou teste, número). O
    número composto traz as duas partes; o nu pega o capítulo do título mais próximo; sem nenhum dos
    dois, `None` (o par fica `indeciso`). O número do diagrama ("1-3 W?" no Dvoretsky) e o do
    exercício ("1/3", "Ex. 1-3") são espaços diferentes no mesmo livro; a solução é do exercício."""
    if rotulo.exercicio is not None:
        return ("exercicio", *rotulo.exercicio)
    espaco = "exercicio" if solucao or rotulo.prefixo in ("exercicio", "teste", "posicao", "solucao") else "diagrama"
    if rotulo.capitulo is not None:
        return (espaco, rotulo.capitulo, rotulo.numero)
    return (espaco, capitulo, rotulo.numero) if capitulo is not None else None


def _linha_da_solucao(itens, linhas: dict, ks: int) -> tuple[int, list]:
    """O item onde a linha da solução começa e a linha: a do próprio rótulo, ou a do primeiro dos
    `ITENS_DA_SOLUCAO` itens seguintes que tem lance, antes do próximo rótulo, diagrama ou título."""
    from core.estrutura.itens import ItemDeTexto

    for j in range(ks, min(len(itens), ks + 1 + ITENS_DA_SOLUCAO)):
        item = itens[j]
        if j != ks and (not isinstance(item, ItemDeTexto) or rotulo_impresso(item.texto) is not None
                        and e_so_rotulo(item.texto.split(" ")[0])):
            break
        if linhas.get(j):
            return j, list(linhas[j])
    return ks, []


def _joga(fen: str, lado: str, linha: list, mapa, cache) -> Optional[tuple[str, object, int]]:
    """A linha inteira joga no diagrama do exercício? Devolve `(lado, tabuleiro, meios-lances)` ou
    `None`. O lado vem do exercício (o rótulo, o enunciado); sem ele, do primeiro lance da solução
    (`1.` ou `1...`), nunca de convenção. A linha acaba no número que volta (o resto é variante)."""
    from core.estrutura.replay import _empurrar, posicao_de_partida

    numero, lado_lido = (linha[0][1], linha[0][2] or "w") if linha[0][1] is not None else (1, "")
    lado = lado or lado_lido or "w"
    if lado_lido and lado_lido != lado:
        return None
    board = posicao_de_partida(fen, numero or 1, lado)
    if board is None:
        return None
    meios = 0
    for texto, n, lado_do_lance in linha:
        if n is not None and (board.fullmove_number, "w" if board.turn else "b") != (n, lado_do_lance or "w"):
            break
        if not _empurrar(board, texto, mapa, cache):
            return None
        meios += 1
    return (lado, board, meios) if meios >= 1 else None


def _mate_em(fen: str, lado: str, linha: list, n: int, mapa, cache) -> bool:
    """O mate direto em `n` confere: a linha tem 2n − 1 meios-lances e acaba em mate."""
    from core.estrutura.replay import _empurrar, posicao_de_partida

    board = posicao_de_partida(fen, linha[0][1] or 1, lado)
    if board is None:
        return False
    for texto, _n, _l in linha[:2 * n - 1]:
        if not _empurrar(board, texto, mapa, cache):
            return False
    return len(linha) >= 2 * n - 1 and board.is_checkmate()
