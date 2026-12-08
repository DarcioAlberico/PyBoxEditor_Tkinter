"""A linha de jogo, o custo da troca e o melhor lance legal (ME-03 do motor de estrutura, M-46).

**Por que existe.** O editor (`core/editor/xadrez.py`) e o OCR (`core/notacao.py`) tinham cada
um a sua cópia da conta que sugere o lance legal mais parecido com o lido, e o editor tinha a
`Linha`, que anda pela partida com a pilha de variantes. A ME-03 as junta aqui; os dois
reexportam os nomes de hoje (`xadrez.Linha is LinhaDeJogo` — o nome muda porque há `Linha` em
`core/livro.py`, `core/geometria_da_linha.py` e `core/editor/relatorios.py`).

**As duas cópias já não eram a mesma função**: a do editor desempata pelo prefixo e devolve um
empatado só (`Bb6` → `Bb5` e não `Ba6`), a do `notacao` não desempata e o `analisar` decide por
"um empatado só". Por isso `melhor_lance_legal` pede `desempate_por_prefixo` **sem valor padrão**:
o `notacao` passa `False` e o editor `True` — senão o OCR passaria a corrigir lances que hoje ficam
ambíguos. O `custo_da_troca` era igual nos dois; vale a do `notacao`, que é a de produção.

**O comportamento é o de antes**, defeitos incluídos (a tabela de paridade o fixa): a
`LinhaDeJogo` não confere o número do lance e, depois de uma falha, joga o lance seguinte pelo
lado errado; todo FEN de diagrama vira "brancas a jogar, sem roque". A ME-04a os corrige.

O `python-chess` se importa tarde, dentro das funções, como no editor: abrir o editor não o paga.
"""

from __future__ import annotations

import re
from typing import Any, Mapping, Optional, Sequence

from core.estrutura.tokens import MAPA_EN, MAPAS, Token, lance_em_san

#: Inserir um caractere no lido custa menos que trocar: no OCR o erro dominante é o caractere
#: **perdido** (`Bxe5` lido `Be5`, `Qxf4` lido `Qx4`).
CUSTO_INSERIR = 0.45
CUSTO_REMOVER = 0.8


def _novo_board(fen: str):
    import chess

    if not fen:
        return chess.Board()
    try:
        return chess.Board(fen if len(fen.split()) >= 2 else fen + " w - - 0 1")
    except ValueError:
        return chess.Board()


def _posicao_do_fen(fen: str) -> str:
    return fen.split()[0] if fen else ""


_RE_LONGA = re.compile(r"^([KQRBN]?)([a-h][1-8])\s?[-–—x]\s?([a-h][1-8])=?([QRBN]?)[+#]?$")


def _movimento_longo(board: Any, san: str):
    """O lance da algébrica longa (`e2-e4`, `Ng1-f3`, `e5xd6`), se ele é legal como está escrito:
    a casa de origem confere a peça, e sem letra de peça só vale peão (`a1-h8` de uma diagonal não
    é lance, M-12)."""
    import chess

    m = _RE_LONGA.match(san)
    if not m:
        return None
    peca, origem, destino, promocao = m.groups()
    movimento = chess.Move(chess.parse_square(origem), chess.parse_square(destino),
                           promotion=chess.Piece.from_symbol(promocao).piece_type if promocao else None)
    alvo = board.piece_at(movimento.from_square)
    if alvo is None or movimento not in board.legal_moves:
        return None
    if (peca or "P") != alvo.symbol().upper():
        return None
    return movimento


def _jogar(board: Any, lance: str, mapa: Mapping[str, str] = MAPA_EN) -> tuple[Any, bool]:
    """Tenta o lance na cópia; `(board novo, deu)` — o board original não muda. A letra de peça
    passa pelo `mapa` do idioma da notação (M-12); a algébrica longa joga pela casa de origem."""
    san = lance_em_san(lance, mapa).rstrip("!?")
    movimento = _movimento_longo(board, san)
    if movimento is None:
        try:
            movimento = board.parse_san(san)
        except ValueError:
            return board, False
    # A cópia sem a pilha (M-66): com ela, cada lance custava a linha inteira (83 µs por cópia em
    # 35 plies), e o replay ficava quadrático. A pilha de cada posição guarda só o lance dela.
    novo = board.copy(stack=False)
    novo.push(movimento)
    return novo, True


def _resolver(board: Any, san: str, cache: Optional[dict] = None):
    """O movimento do `san` (já traduzido) na posição — a algébrica longa pela casa de origem, senão
    o `parse_san` (pelo `_parse_san`) —, ou o motivo de não jogar (`"ilegal"`, `"ambiguo"`). Com `cache`, guardado pela
    posição (as peças, o lado, o roque e o en passant; não o número do lance, que não muda a
    legalidade) e pelo texto: a árvore pergunta o mesmo lance na mesma posição muitas vezes — o
    alcance do empate de um lance repete 7 dos 8 meios-lances do alcance do lance anterior, e o lance
    jogado repete o que o alcance já resolveu —, e o `parse_san` que recusa monta a mensagem com o
    FEN inteiro (L-16)."""
    import chess

    chave = None
    if cache is not None:
        chave = (board.pawns, board.knights, board.bishops, board.rooks, board.queens, board.kings,
                 board.occupied_co[chess.WHITE], board.turn, board.castling_rights, board.ep_square, san)
        conhecido = cache.get(chave)
        if conhecido is not None:
            return conhecido
    movimento = _movimento_longo(board, san)
    if movimento is None:
        movimento = _parse_san(board, san)
    if chave is not None:
        cache[chave] = movimento
    return movimento


def san_e_push(board: Any, movimento: Any) -> str:
    """O `board.san_and_push(movimento)` do `python-chess` (o SAN do lance legal, com o lance jogado
    no `board`), refeito como o dele (o da versão de `constraints.txt`) com um filtro antes da
    desambiguação: o dele gera os lances legais de toda outra peça do mesmo tipo até a casa de
    destino, e a peça que não ataca a casa não tem lance até ela — o rei fica de fora do filtro (o
    roque não é ataque). No Dvoretsky, 3,6 µs dos 17,6 de cada lance jogado (L-16). O tabuleiro de
    variante, o 960, o lance nulo e o lance de colocar vão ao `san_and_push`; um teste compara os
    dois em milhares de lances."""
    import chess

    if type(board) is not chess.Board or board.chess960 or not movimento or movimento.drop:
        return board.san_and_push(movimento)
    de, para = movimento.from_square, movimento.to_square
    if board.is_castling(movimento):
        san = "O-O-O" if chess.square_file(para) < chess.square_file(de) else "O-O"
    else:
        tipo = board.piece_type_at(de)
        captura = board.is_capture(movimento)
        if tipo == chess.PAWN:
            san = chess.FILE_NAMES[chess.square_file(de)] if captura else ""
        else:
            san = chess.piece_symbol(tipo).upper()
            iguais = board.pieces_mask(tipo, board.turn) & ~chess.BB_SQUARES[de]
            outras = 0
            if iguais and (tipo == chess.KING or iguais & board.attackers_mask(board.turn, para)):
                for candidato in board.generate_legal_moves(iguais, chess.BB_SQUARES[para]):
                    outras |= chess.BB_SQUARES[candidato.from_square]
            if outras:
                fileira = coluna = False
                if outras & chess.BB_RANKS[chess.square_rank(de)]:
                    coluna = True
                if outras & chess.BB_FILES[chess.square_file(de)]:
                    fileira = True
                else:
                    coluna = True
                if coluna:
                    san += chess.FILE_NAMES[chess.square_file(de)]
                if fileira:
                    san += chess.RANK_NAMES[chess.square_rank(de)]
        if captura:
            san += "x"
        san += chess.SQUARE_NAMES[para]
        if movimento.promotion:
            san += "=" + chess.piece_symbol(movimento.promotion).upper()
    board.push(movimento)
    if board.is_check():
        return san + ("#" if board.is_checkmate() else "+")
    return san


#: Os roques que o `parse_san` lê antes do padrão do SAN.
_ROQUES_DO_PARSE_SAN = frozenset({"O-O", "O-O+", "O-O#", "0-0", "0-0+", "0-0#",
                                  "O-O-O", "O-O-O+", "O-O-O#", "0-0-0", "0-0-0+", "0-0-0#"})


def _parse_san(board: Any, san: str):
    """O `board.parse_san(san)` do `python-chess`, com o lance ou o motivo (`"ilegal"`, `"ambiguo"`)
    no lugar da exceção. O caminho comum — a peça ou o peão, sem o roque e sem a casa de origem
    inteira — se refaz aqui como o dele (o da versão de `constraints.txt`), porque a recusa dele
    monta a mensagem de erro com o FEN inteiro: no Dvoretsky eram 5.929 recusas e 0,2 s (L-16). O
    resto (o roque, a casa de origem inteira, o que não tem a forma do SAN) vai ao `parse_san`. Um
    teste compara os dois em milhares de posições e lances, e pega a versão que mudar a regra."""
    import chess

    achado = None if san in _ROQUES_DO_PARSE_SAN else chess.SAN_REGEX.match(san)
    if achado is None or (not achado.group(1) and achado.group(2) and achado.group(3)):
        try:
            return board.parse_san(san)
        except chess.AmbiguousMoveError:
            return "ambiguo"
        except ValueError:
            return "ilegal"
    peca, coluna, fileira, destino, promocao = achado.groups()
    casa = chess.SQUARE_NAMES.index(destino)
    para = chess.BB_SQUARES[casa] & ~board.occupied_co[board.turn]
    tipo_da_promocao = chess.PIECE_SYMBOLS.index(promocao[-1].lower()) if promocao else None
    de = chess.BB_ALL
    if coluna:
        de &= chess.BB_FILES[chess.FILE_NAMES.index(coluna)]
    if fileira:
        de &= chess.BB_RANKS[int(fileira) - 1]
    if peca:
        de &= board.pieces_mask(chess.PIECE_SYMBOLS.index(peca.lower()), board.turn)
    else:
        de &= board.pawns
        if not coluna:
            de &= chess.BB_FILES[chess.square_file(casa)]   # a captura de peão diz a coluna
    escolhido = None
    for movimento in board.generate_legal_moves(de, para):
        if movimento.promotion != tipo_da_promocao:
            continue
        if escolhido:
            return "ambiguo"
        escolhido = movimento
    return escolhido if escolhido else "ilegal"


def _empurrar(board: Any, lance: str, mapa: Mapping[str, str] = MAPA_EN, cache: Optional[dict] = None) -> bool:
    """O lance de `_jogar` jogado no próprio `board` (o laço que só anda e não guarda as posições do
    caminho não paga uma cópia por meio-lance, L-16); `False`, e o board intacto, quando não joga."""
    movimento = _resolver(board, lance_em_san(lance, mapa).rstrip("!?"), cache)
    if isinstance(movimento, str):
        return False
    board.push(movimento)
    return True


def sentido_da_cruz(board: Any, lance: str) -> str | None:
    """`"xeque"`, `"mate"` ou `"nota"`: o que a cruz (`†`/`‡`) colada a um lance quer dizer, pelo
    replay (M-10). Os livros usam a cruz para o xeque e para a nota de rodapé; o lance que não
    dá xeque com cruz é nota. `None` se o lance não é legal na posição."""
    novo, deu = _jogar(board, lance)
    if not deu:
        return None
    if novo.is_checkmate():
        return "mate"
    return "xeque" if novo.is_check() else "nota"


class LinhaDeJogo:
    """
    A posição ao longo de uma linha de jogo com variantes — o percurso de tokens que
    `segmentos`, `posicao_apos` e `validar` do editor faziam cada um do seu jeito (RG-11, R-30).

    `abre` volta à posição de antes do último lance (a variante é alternativa a ele);
    `fecha` devolve a posição de antes da variante **e** a de antes do lance, para a
    variante seguinte — `1.e4 (1.d4) (1.c4)` — sair do mesmo lugar. A variante aberta
    antes de qualquer lance pende do primeiro lance: sai da posição inicial.
    """

    def __init__(self, fen: str = "", mapa: Mapping[str, str] = MAPA_EN):
        #: O mapa do idioma da notação do livro (M-12): `Cf3` joga em português.
        self.mapa = mapa
        self.reiniciar(fen)

    def reiniciar(self, fen: str = "") -> None:
        self.board = _novo_board(fen)
        self.anterior = self.board
        self.pilha: list[tuple[Any, Any]] = []

    @property
    def profundidade(self) -> int:
        return len(self.pilha)

    def abre(self) -> None:
        self.pilha.append((self.board, self.anterior))
        self.board = self.anterior

    def fecha(self) -> None:
        if self.pilha:
            self.board, self.anterior = self.pilha.pop()

    def jogar(self, lance: str) -> bool:
        novo, deu = _jogar(self.board, lance, self.mapa)
        if deu:
            self.anterior, self.board = self.board, novo
        return deu


def custo_da_troca(lido: str, candidato: str, confiancas: Sequence[float]) -> float:
    """
    Distância de edição ponderada entre o lido e um candidato.

    Trocar um caractere custa a confiança dele (o caractere duvidoso é barato de trocar),
    inserir custa `CUSTO_INSERIR` e remover `CUSTO_REMOVER`: na página real o erro dominante
    é caractere **perdido**. Caractere sem confiança conhecida (veio de `.box`, F3.2) pesa meio.
    """
    n, m = len(lido), len(candidato)
    conf = list(confiancas) + [0.5] * max(0, n - len(confiancas))
    # linha 0: inserir todo o candidato
    anterior = [j * CUSTO_INSERIR for j in range(m + 1)]
    for i in range(1, n + 1):
        peso = conf[i - 1] if conf[i - 1] > 0 else 0.5
        atual = [anterior[0] + CUSTO_REMOVER]
        for j in range(1, m + 1):
            troca = anterior[j - 1] + (0.0 if lido[i - 1] == candidato[j - 1] else peso)
            atual.append(min(troca, anterior[j] + CUSTO_REMOVER, atual[j - 1] + CUSTO_INSERIR))
        anterior = atual
    return anterior[m]


def melhor_lance_legal(board: Any, lido: str, confiancas: Sequence[float] | None, *,
                       desempate_por_prefixo: bool) -> tuple:
    """`(melhor, empatados, custo)` entre os lances legais da posição.

    `confiancas` `None` é confiança 1 em cada caractere. Com `desempate_por_prefixo`, entre
    os empatados fica o que compartilha o prefixo mais longo com o lido — o que o texto
    digitado precisa (`Bb6` → `Bb5`, e não `Ba6`) e a leitura do OCR não: lá o empate fica
    empate, e o `analisar` não corrige.
    """
    confiancas = list(confiancas) if confiancas is not None else [1.0] * len(lido)
    pontuados = []
    for movimento in board.legal_moves:
        san = board.san(movimento)
        limpo = san.rstrip("+#")
        pontuados.append((min(custo_da_troca(lido, san, confiancas),
                              custo_da_troca(lido, limpo, confiancas)), san))
    if not pontuados:
        return None, [], float("inf")
    pontuados.sort()
    melhor_custo, melhor = pontuados[0]
    empatados = [s for c, s in pontuados if c <= melhor_custo + 1e-9]
    if desempate_por_prefixo and len(empatados) > 1:
        def prefixo(candidato: str) -> int:
            n = 0
            for a, b in zip(lido, candidato):
                if a != b:
                    break
                n += 1
            return n

        maior = max(prefixo(c) for c in empatados)
        com_prefixo = [c for c in empatados if prefixo(c) == maior]
        if len(com_prefixo) == 1:
            return com_prefixo[0], com_prefixo, melhor_custo
    return melhor, empatados, melhor_custo


#: Quantas falhas do mapa do livro num item fazem procurar outro idioma (M-12).
FALHAS_PARA_IDIOMA_LOCAL = 3


def idioma_local(lances: Sequence[str], mapa_do_livro: Mapping[str, str], fen: str = "") -> str | None:
    """O idioma de uma **citação em outra notação** (M-12): num item em que o mapa do livro falha
    `FALHAS_PARA_IDIOMA_LOCAL` vezes ou mais e outro mapa joga todos os lances, o idioma desse
    outro mapa; senão `None`. É o "1.Sf3 Sf6" de uma partida alemã citada num livro inglês."""
    linha = LinhaDeJogo(fen, mapa_do_livro)
    falhas = sum(1 for lance in lances if not linha.jogar(lance))
    if falhas < FALHAS_PARA_IDIOMA_LOCAL:
        return None
    for idioma, mapa in MAPAS.items():
        if dict(mapa) == dict(mapa_do_livro):
            continue
        outra = LinhaDeJogo(fen, mapa)
        if all(outra.jogar(lance) for lance in lances):
            return idioma
    return None


# ----------------------------------------------------------------------
# O lance ancorado (M-50)
# ----------------------------------------------------------------------

#: Quantas palavras de prosa cabem entre dois lances de uma sequência numerada.
PALAVRAS_NA_SEQUENCIA = 3
#: A palavra antes do `...X` que faz dele ameaça, e não a alternativa do lance das negras.
PALAVRAS_DE_AMEACA = frozenset({
    "threat", "threats", "threatening", "threatens", "ameaça", "ameaçando", "ameaçar", "ameaca",
    "droht", "drohend", "drohung", "menace", "menaçant", "amenaza", "amenazando", "minaccia",
    "dreigt", "dreiging"})
#: A palavra antes da casa solta: "the knight on f3", "a casa e4", "na d5" — casa em prosa.
PALAVRAS_DE_CASA = frozenset({"the", "on", "na", "no", "casa", "square", "pawn", "peão", "peao"})
_RE_PALAVRA = re.compile(r"[^\W\d_]+")
#: O fim de frase entre dois lances: o ponto e vírgula, ou o ponto seguido de maiúscula.
_RE_FIM_DA_FRASE = re.compile(r";|[.!?]\s+[A-ZÀ-Ý]")


def _palavras(trecho: str) -> list[str]:
    return [p.lower() for p in _RE_PALAVRA.findall(trecho)]


def _forte(token: Token) -> bool:
    """Letra de peça ou figurina, captura ou roque: o lance que se ancora dentro da sequência
    mesmo com prosa no meio. O lance de peão sem captura só ancora colado ao anterior."""
    texto = token.texto
    return bool(token.peca_bruta) or any(c in texto for c in "x:×") or texto[:1] in "Oo0"


def ancorados(texto: str, toks: Sequence[Token]) -> list[bool]:
    """Quais tokens são lance **ancorado** — os únicos que entram no replay (M-50).

    Ancora o lance com número (`12.Nf3`, `12...Nf3` e, no livro em que o número sem ponto
    domina, `1 ♖e1!` — o tokenizador só o vê com `numero_sem_ponto`); dentro de uma sequência
    numerada (até `PALAVRAS_NA_SEQUENCIA` palavras de prosa entre um lance e outro), o lance com
    letra de peça, captura ou roque, e o de peão colado ao anterior; e a sequência de dois ou mais
    lances colados, mesmo sem número. O `...X` entre o lance `n.` e o `n+1.` é a alternativa
    `n...X` (`(24.Qg4 ...Kf8 25.Qh4)`), e ameaça depois de "threat", "ameaçando", "droht"… ou
    quando o número seguinte não é `n+1`.

    Ficam fora: a casa solta depois de "the/on/na/casa/square/pawn/peão"; o lance sozinho numa
    frase de prosa ("White should play Rd1 here", "the score was 0-0"); o `/X` (`1...♔h6/h8`) e o
    lance colado a um traço (`h7-g6-f7`); a colocação de peças e o número sem lance
    (`Kasparov 1985.`), que o tokenizador já não dá como lance. A tabela de teoria não chega aqui:
    ela é bloco de tabela, e não parágrafo de notação."""
    saida = [False] * len(toks)
    em_sequencia = False
    ultimo_numero: int | None = None
    fim_anterior = 0

    def proximo_numero(k: int) -> int | None:
        return next((t.numero for t in toks[k + 1:] if t.tipo == "numero" and t.numero is not None), None)

    def colado_ao_seguinte(k: int) -> bool:
        fim = toks[k].fim
        for t in toks[k + 1:]:
            if t.tipo in ("nag", "abre", "fecha"):
                fim = t.fim
                continue
            if t.tipo == "numero":
                # O lance colado ao número seguinte é o das negras antes dele (`♕a7 31.b4`).
                return not _palavras(texto[fim:t.inicio])
            return t.tipo == "lance" and not _palavras(texto[fim:t.inicio]) \
                and not _excluido(texto, t, texto[fim:t.inicio])
        return False

    # O item que é só notação, sem uma palavra de prosa (`♘e5`, `♖h2 ½-½`), é a sequência que
    # continua do item anterior.
    if not _palavras(_sem_tokens(texto, toks)):
        em_sequencia = True

    numero_antes: Token | None = None
    for k, token in enumerate(toks):
        if token.tipo != "lance":
            numero_antes = token if token.tipo == "numero" else None
            if token.tipo != "numero":
                fim_anterior = token.fim
            continue
        intervalo = texto[fim_anterior:token.inicio]
        fim_anterior = token.fim
        # O número sem ponto (`1 ♖e1!`) sai como token à parte, logo antes do lance.
        numero = token.numero
        if numero is None and numero_antes is not None and not texto[numero_antes.fim:token.inicio].strip():
            numero = numero_antes.numero
        numero_antes = None
        if numero is not None:
            saida[k] = True
            em_sequencia = True
            ultimo_numero = numero
            continue
        palavras = _palavras(intervalo)
        if _excluido(texto, token, intervalo):
            # A casa solta não ancora, mas a frase nova antes dela encerra a sequência ("… 2...g4!
            # because … check. Now … is on f6, White may play ♔c6"): sem isso, o fim da frase
            # ficava no intervalo da casa, e o lance seguinte herdava a sequência.
            if len(palavras) > PALAVRAS_NA_SEQUENCIA or (palavras and _RE_FIM_DA_FRASE.search(intervalo)):
                em_sequencia = False
            continue
        if intervalo.rstrip().endswith(("...", "…")):
            antes = _palavras(texto[max(0, token.inicio - 40):token.inicio])
            seguinte = proximo_numero(k)
            alternativa = (ultimo_numero is not None and not PALAVRAS_DE_AMEACA.intersection(antes[-3:])
                           and (seguinte is None or seguinte == ultimo_numero + 1))
            saida[k] = alternativa
            em_sequencia = em_sequencia or alternativa
            continue
        if len(palavras) > PALAVRAS_NA_SEQUENCIA or (palavras and _RE_FIM_DA_FRASE.search(intervalo)):
            em_sequencia = False                   # mais de 3 palavras, ou uma frase nova
        if em_sequencia and (not palavras or _forte(token)):
            saida[k] = True
        elif colado_ao_seguinte(k):
            saida[k] = True
            em_sequencia = True
    return saida


def _sem_tokens(texto: str, toks: Sequence[Token]) -> str:
    """O texto do item sem os tokens: a prosa que sobra."""
    partes, cursor = [], 0
    for t in toks:
        partes.append(texto[cursor:t.inicio])
        cursor = t.fim
    partes.append(texto[cursor:])
    return " ".join(partes)


def _excluido(texto: str, token: Token, intervalo: str) -> bool:
    """A forma que nunca é lance: o `/X` e o lance colado a um traço, e a casa solta em prosa."""
    antes = texto[token.inicio - 1:token.inicio] if token.inicio else ""
    if antes in ("/", "-", "–", "—"):
        return True
    if not token.peca_bruta and token.texto[:1] not in "Oo0":
        palavras = _palavras(intervalo)
        if palavras and palavras[-1] in PALAVRAS_DE_CASA:
            return True
    return False


# ----------------------------------------------------------------------
# A posição de partida de um diagrama (M-49)
# ----------------------------------------------------------------------

#: O texto vizinho que anula o roque inferido do rei e da torre nas casas de origem.
_RE_SEM_ROQUE = re.compile(
    r"cannot castle|can'?t castle|no longer castle|has lost the right to castle|lost (?:his|the) castling"
    r"|perdeu o roque|não pode (?:mais )?rocar|nao pode (?:mais )?rocar|sem direito (?:ao|de) roque"
    r"|kann nicht mehr rochieren|darf nicht mehr rochieren|ya no puede enrocar|no puede enrocar"
    r"|ne peut plus roquer|non può più arroccare", re.IGNORECASE)
#: O FEN que não é posição: a partida sai `sem_posicao`, e nunca da posição inicial.
_STATUS_SEM_POSICAO = ("STATUS_TOO_MANY_KINGS", "STATUS_NO_WHITE_KING", "STATUS_NO_BLACK_KING",
                       "STATUS_PAWNS_ON_BACKRANK")
#: As palavras que fazem do lance seguinte uma hipótese (M-23): o lado sai do número depois dela.
_PALAVRAS_DE_HIPOTESE = frozenset({
    "if", "could", "would", "instead", "se", "caso", "si", "wenn", "falls", "statt", "anstatt"})
_RE_NUMERO_DEPOIS = re.compile(
    r"(?<![\d.,/])(\d{1,3})(?!\d)\s*"
    r"(\.\s*(?:\.\.\.|…)|\.\.\.|…|\.\.(?![.\d])|\.(?![.\d])|\s(?=[KQRBNCDTLSAFPOo0a-h♔♕♖♗♘]))")


def numero_depois_do_diagrama(texto: str) -> tuple[Optional[int], str]:
    """O `(número, lado)` do primeiro lance numerado do texto que segue um diagrama, **pulando**
    o que está entre parênteses e o lance hipotético ("If 1...Kd5 2.Ke3, but 1.Kd3!"): é o lado
    a jogar e o número da posição do diagrama. `(None, "")` quando o texto não tem número."""
    profundidade = 0
    hipotese = False
    k = 0
    while k < len(texto):
        c = texto[k]
        if c in "([":
            profundidade += 1
        elif c in ")]":
            profundidade = max(0, profundidade - 1)
        elif c in ".;:!?" and k + 1 < len(texto) and texto[k + 1] in " \n" and not texto[k - 1:k].isdigit():
            hipotese = False
        elif c.isalpha():
            palavra = re.match(r"[^\W\d_]+", texto[k:]).group(0)
            if palavra.lower() in _PALAVRAS_DE_HIPOTESE:
                hipotese = True
            elif palavra.lower() in ("but", "mas", "aber", "pero", "mais", "ma"):
                hipotese = False
            k += len(palavra)
            continue
        elif c.isdigit() and profundidade == 0:
            m = _RE_NUMERO_DEPOIS.match(texto, k)
            if m and (k == 0 or not texto[k - 1].isdigit()):
                if not hipotese:
                    pontos = m.group(2)
                    negras = "…" in pontos or pontos.count(".") >= 2
                    return int(m.group(1)), "b" if negras else "w"
                k = m.end()
                continue
        k += 1
    return None, ""


def posicao_de_partida(fen: Optional[str], numero_seguinte: Optional[int] = None, lado_lido: str = "", *,
                       replay: Any = None, texto_vizinho: str = "", lance_seguinte: str = "",
                       avisos: Optional[list] = None):
    """O tabuleiro de um diagrama — a função única que o replay, a ligação e o `[FEN]` do PGN
    usam (M-49). O lado e o número saem do primeiro número depois do diagrama
    (`numero_depois_do_diagrama`); o roque, o en passant e o número, do **tabuleiro do replay**
    quando o diagrama confere com ele (o replay sabe se o rei já andou); senão, o roque se infere do
    rei e da torre nas casas de origem — um teto, anulado pelo texto vizinho ("cannot castle",
    "perdeu o roque"…), e marcado `roque_inferido` em `avisos` —, e o en passant só quando o lance
    seguinte o exige. Devolve `None`, e nunca a posição inicial, para FEN que não se lê ou que não
    é posição (dois reis, rei faltando, peão na primeira fila)."""
    import chess

    campos = str(fen or "").split()
    if not campos:
        return None
    try:
        board = chess.Board(None)
        board.set_board_fen(campos[0])
    except ValueError:
        return None
    lado = lado_lido or (campos[1] if len(campos) > 1 and campos[1] in ("w", "b") else "w")
    if replay is not None and replay.board_fen() == board.board_fen() and (replay.turn == (lado == "w")):
        return replay.copy(stack=False)
    board.turn = lado == "w"
    board.fullmove_number = numero_seguinte if numero_seguinte and numero_seguinte > 0 else 1
    roques = ""
    for cor, fila, rei, torres in (("w", "1", "K", (("h", "K"), ("a", "Q"))),
                                   ("b", "8", "k", (("h", "k"), ("a", "q")))):
        if board.piece_at(chess.parse_square("e" + fila)) != chess.Piece.from_symbol(rei):
            continue
        for coluna, letra in torres:
            torre = "R" if cor == "w" else "r"
            if board.piece_at(chess.parse_square(coluna + fila)) == chess.Piece.from_symbol(torre):
                roques += letra
    if roques and not _RE_SEM_ROQUE.search(texto_vizinho or ""):
        board.set_castling_fen(roques)
        if avisos is not None:
            avisos.append("roque_inferido")
    _en_passant_pedido(board, lance_seguinte)
    status = board.status()
    if any(status & getattr(chess, nome) for nome in _STATUS_SEM_POSICAO):
        return None
    return board


def _en_passant_pedido(board: Any, lance: str) -> None:
    """A tomada en passant que o lance seguinte exige: a casa de chegada vazia, na sexta fila
    (terceira das negras), com o peão do outro atrás dela (o molde de `lado_a_jogar._lance_legal`)."""
    import chess

    m = re.match(r"^([a-h])[x:×]([a-h])([36])", lance_em_san(lance or ""))
    if not m:
        return
    alvo = chess.parse_square(m.group(2) + m.group(3))
    brancas = board.turn == chess.WHITE
    if chess.square_rank(alvo) != (5 if brancas else 2) or board.piece_at(alvo) is not None:
        return
    atras = alvo + (-8 if brancas else 8)
    if board.piece_at(atras) == chess.Piece(chess.PAWN, not brancas):
        board.ep_square = alvo


# ----------------------------------------------------------------------
# O número que retrocede, em dicionário (M-66)
# ----------------------------------------------------------------------

class HistoricoDePosicoes:
    """As posições **antes** de cada lance jogado, por `(número, brancas)`: o número que já
    passou rebobina para uma delas (a variante). Antes era uma lista varrida do fim ao começo
    (`notacao._posicoes_possiveis`); a ordem das candidatas é a mesma — a mais recente primeiro —,
    e a foto é `copy(stack=False)` (com a pilha, 83 µs por cópia em 35 plies; sem ela, 1,5 µs)."""

    def __init__(self) -> None:
        self._por_chave: dict[tuple[int, bool], list[Any]] = {}

    def limpar(self) -> None:
        self._por_chave.clear()

    def guardar(self, numero: int, brancas: bool, board: Any) -> None:
        self._por_chave.setdefault((numero, brancas), []).append(board.copy(stack=False))

    def candidatas(self, board: Any, alvo: tuple[int, bool]) -> list[Any]:
        """Onde o lance `alvo` pode estar sendo jogado: a posição atual, se é a vez dele, e as
        guardadas com essa chave, da mais recente para a mais antiga; posições iguais (o mesmo
        tabuleiro, o mesmo lado, o mesmo número) contam uma vez só."""
        saida: list[Any] = []
        vistas: set[str] = set()

        def junta(b: Any) -> None:
            chave = b.board_fen() + str(b.turn) + str(b.fullmove_number)
            if chave not in vistas:
                vistas.add(chave)
                saida.append(b)

        if board is not None and (board.fullmove_number, board.turn) == alvo:
            junta(board.copy(stack=False))
        for anterior in reversed(self._por_chave.get(alvo, ())):
            junta(anterior.copy(stack=False))
        return saida

