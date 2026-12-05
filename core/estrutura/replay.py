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
from typing import Any, Mapping, Sequence

from core.estrutura.tokens import MAPA_EN, MAPAS, lance_em_san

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
    novo = board.copy()
    novo.push(movimento)
    return novo, True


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
