"""A ligação diagrama ↔ lance, a orientação e o lado pelo replay (ME-05b do motor de estrutura:
M-22, M-23, M-24; §4.5 da spec).

**Por que existe.** O livro põe o diagrama no ponto da partida que ele mostra; a árvore (`arvore.py`)
sabe que ponto é esse. Ligar os dois diz, para cada figura de tabuleiro, de que partida e de que nó
ela é a posição — e, quando não bate, se o erro é da leitura do diagrama, do texto ou se o diagrama é
outra posição. A ligação também escolhe a orientação e o lado a jogar pelo lance seguinte. **Nada
aqui escreve na `Figura`** (M-24): o que sai são a `LigacaoDeDiagrama` e as suspeitas
`diagrama_difere`, `orientacao_sugerida` e `lado_sugerido`.

**O veredito**, nesta ordem (M-22):

- `confere`: a posição do diagrama é a de algum nó da **janela** — o ponto em que o texto estava e até
  4 meios-lances antes dele, os nós das variantes abertas e os nós marcados com `(D)` desde a figura
  anterior —, ou a do nó que a regra "o diagrama decide o nó" da árvore achou;
- `sem_lance`: não há partida, a figura vem depois de um delimitador, ou nenhum lance numerado nos 3
  parágrafos de antes;
- `posicao_nova`: o lance seguinte abriu partida a partir do diagrama, ou o número não continua;
- `difere_por_marca`: o que sobra no diagrama são peças em casas vazias no replay, e a leitura
  candidata dá a casa vazia como segunda leitura (o `x`, o ponto, a seta);
- `difere`: até 2 casas, o número continua, os 2 meios-lances seguintes jogam nos dois tabuleiros e,
  em cada casa, a peça do replay está entre as duas leituras do leitor — só então `diagrama_difere`,
  com a proposta; nunca se propõe peça que o leitor não viu;
- `indeciso`: o resto (não gera suspeita).

**A orientação e o lado** (M-23, M-24) se escolhem juntos, entre as 4 hipóteses (como está / girado
180° × brancas / pretas), pelos 2 meios-lances seguintes da mesma linha, fora de prosa: girar é
inverter as 64 casas **sem trocar as cores**. Só há `orientacao_sugerida` se a hipótese que sobra é
única e girada. O lado: a legalidade filtra; entre os que sobram, `legenda` > `lance` > `replay` >
`convencao`; o `usuario` fica fora da disputa. Os sinais impressos de outros idiomas ("Weiß am Zug")
só sugerem.
"""

from __future__ import annotations

import hashlib
import re
from typing import Optional, Sequence

import chess

from core.estrutura.arvore import ADVERSATIVOS, CONDICIONAIS
from core.estrutura.itens import Ancora, ItemDeDiagrama, ItemDeTexto, ItemDeTitulo
from core.estrutura.modelo import LigacaoDeDiagrama, SuspeitaDeEstrutura
from core.estrutura.replay import _jogar
from core.estrutura.tokens import MAPAS

#: Quantos parágrafos antes da figura contam como "lance numerado perto" (o `sem_lance`).
PARAGRAFOS_ANTES = 3
#: Quantos meios-lances seguintes escolhem a orientação e o lado (M-23).
MEIOS_LANCES_DA_ORIENTACAO = 2
#: Quantas casas podem diferir para o `difere` (M-22).
CASAS_DO_DIFERE = 2
#: A precedência das fontes do lado (M-24): a primeira legal vence.
PRECEDENCIA_DO_LADO = ("legenda", "lance", "replay", "convencao")
#: Os sinais impressos do lado em outros idiomas (M-24): só sugerem.
SINAIS_DO_LADO = {
    "w": re.compile(r"wei(?:ß|ss)\s+am\s+zug|juegan\s+(?:las\s+)?blancas|ход\s+белых", re.I),
    "b": re.compile(r"schwarz\s+am\s+zug|juegan\s+(?:las\s+)?negras|ход\s+ч[её]рных", re.I),
}
_RE_PALAVRA = re.compile(r"[^\W\d_]{2,}")


def ligar(itens: Sequence, replay, *, mapa=None) -> tuple[tuple[LigacaoDeDiagrama, ...],
                                                         tuple[SuspeitaDeEstrutura, ...]]:
    """A ligação de cada figura de tabuleiro dos itens, pela janela que a árvore gravou (`replay` é a
    saída de `arvore_do_livro`), e as suspeitas que ela levanta."""
    mapa = mapa or MAPAS["en"]
    ligacoes: list[LigacaoDeDiagrama] = []
    suspeitas: list[SuspeitaDeEstrutura] = []
    for k, item in enumerate(itens):
        if not isinstance(item, ItemDeDiagrama):
            continue
        ligacao, deste = _ligar_um(itens, k, item, replay.janelas.get(k), replay.textos, mapa)
        ligacoes.append(ligacao)
        suspeitas.extend(deste)
    return tuple(ligacoes), tuple(suspeitas)


# ----------------------------------------------------------------------
# Uma figura
# ----------------------------------------------------------------------

def _ligar_um(itens, k: int, item: ItemDeDiagrama, janela: Optional[dict], textos: dict, mapa):
    board = _tabuleiro(item.fen)
    if board is None:
        return LigacaoDeDiagrama(k, None, (), None, "indeciso", (), item.orientacao or "", ""), []
    seguintes = _seguintes(itens, k, textos)
    numero_perto = _numero_perto(itens, k, textos)
    janela = janela or {"achado": None, "ponto": None, "delimitado": True, "desfecho": None}
    veredito, partida, caminho, meio_lance, casas = "indeciso", None, (), None, ()
    lado_do_replay = ""
    achado = janela.get("achado")
    desfecho = janela.get("desfecho")
    if achado is None and desfecho and desfecho[0] == "no" and desfecho[1] is not None:
        achado = desfecho[1]
    if achado is None:
        # A igualdade das 64 casas com qualquer nó da partida corrente também liga: é prova forte, e o
        # caminho diz qual nó (a janela cobre o texto em ordem; esta, a linha que a árvore pôs em outro
        # ramo).
        achado = janela.get("na_partida")
    suspeitas: list[SuspeitaDeEstrutura] = []
    if achado is not None:
        veredito, partida, caminho, meio_lance = "confere", achado[2], achado[3], achado[4]
        lado_do_replay = achado[1]
    elif janela["delimitado"] or janela["ponto"] is None or not numero_perto:
        veredito = "sem_lance"
    elif (desfecho and desfecho[0] == "posicao_nova") or not _numero_continua(janela["ponto"], seguintes):
        veredito = "posicao_nova"
    else:
        ponto = janela["ponto"]
        replay_board = chess.Board(None)
        replay_board.set_board_fen(ponto[0])
        replay_board.turn = ponto[1] == "w"
        diferentes = _casas_diferentes(board, replay_board)
        alternativas = {c.casa: c.pecas for c in item.alternativas or ()}
        partida, caminho = ponto[2], ponto[3]
        casas = tuple(diferentes)
        if diferentes and all(replay_board.piece_at(chess.parse_square(c)) is None
                              and "." in alternativas.get(c, ()) for c in diferentes):
            veredito = "difere_por_marca"
        elif (0 < len(diferentes) <= CASAS_DO_DIFERE and alternativas
              and _joga_nos_dois(board, replay_board, seguintes, mapa)
              and all(_simbolo(replay_board, c) in alternativas.get(c, ()) for c in diferentes)):
            veredito = "difere"
            proposta = tuple(f"{c}={_simbolo(replay_board, c)}" for c in diferentes)
            suspeitas.append(_suspeita("diagrama_difere", k, item, ",".join(proposta),
                                       f"o diagrama difere do replay em {', '.join(diferentes)}", proposta,
                                       evidencia={"fen_do_diagrama": board.fen(), "fen_do_replay": replay_board.fen(),
                                                  "casas": list(diferentes), "caminho": list(caminho or ())}))
    orientacao, lado, deste = _orientacao_e_lado(itens, k, item, board, seguintes, lado_do_replay, mapa)
    suspeitas.extend(deste)
    return LigacaoDeDiagrama(k, partida, caminho, meio_lance, veredito, casas, orientacao, lado), suspeitas


def _orientacao_e_lado(itens, k: int, item: ItemDeDiagrama, board: chess.Board, seguintes: list,
                       lado_do_replay: str, mapa):
    """As 4 hipóteses (como está / girado × brancas / pretas) pelos 2 meios-lances seguintes (M-23), e
    o lado pela precedência das fontes legais (M-24). Devolve a orientação e o lado escolhidos e as
    sugestões."""
    suspeitas: list[SuspeitaDeEstrutura] = []
    atual_orientacao = item.orientacao or "branca"
    sobram = []
    if len(seguintes) >= MEIOS_LANCES_DA_ORIENTACAO:
        for girado in (False, True):
            candidato = _girado(board) if girado else board
            for lado in ("w", "b"):
                hipotese = candidato.copy(stack=False)
                hipotese.turn = lado == "w"
                if hipotese.is_valid() and _joga(hipotese, seguintes[:MEIOS_LANCES_DA_ORIENTACAO], mapa):
                    sobram.append((girado, lado))
    orientacao = atual_orientacao
    if len(sobram) == 1 and sobram[0][0]:
        orientacao = "preta" if atual_orientacao == "branca" else "branca"
        de_quem = "das pretas" if orientacao == "preta" else "das brancas"
        suspeitas.append(_suspeita("orientacao_sugerida", k, item, orientacao,
                                   f"o diagrama parece impresso do lado {de_quem}: os lances seguintes só "
                                   "jogam com ele girado", (orientacao,)))
    lados_do_lance = {lado for girado, lado in sobram if not girado}
    fontes = {
        "legenda": (item.lado if item.lado_origem == "legenda" and item.lado in ("w", "b") else "")
                   or _sinal_impresso(itens, k),
        "lance": next(iter(lados_do_lance)) if len(lados_do_lance) == 1 else "",
        "replay": lado_do_replay,
        "convencao": "w",
    }
    lado = next((fontes[f] for f in PRECEDENCIA_DO_LADO if fontes[f] and _legal(board, fontes[f])), "")
    atual = item.lado if item.lado in ("w", "b") else (_lado_do_fen(item.fen) or "w")
    if lado and lado != atual and item.lado_origem != "usuario" and orientacao == atual_orientacao:
        suspeitas.append(_suspeita("lado_sugerido", k, item, lado,
                                   f"{'as brancas' if lado == 'w' else 'as pretas'} jogam, pelo "
                                   f"{next(f for f in PRECEDENCIA_DO_LADO if fontes[f] == lado)}", (lado,)))
    return orientacao, lado, suspeitas


# ----------------------------------------------------------------------
# O texto em volta da figura
# ----------------------------------------------------------------------

def _seguintes(itens, k: int, textos: dict) -> list:
    """Os lances da linha depois da figura, fora de parênteses, dos parágrafos que começam no lance
    (o que começa em prosa é comentário ou hipótese); para no título, na figura seguinte e no primeiro
    parágrafo de prosa. Os tokens são os que a árvore já fez (`replay.textos`)."""
    saida: list = []
    for j in range(k + 1, len(itens)):
        if not isinstance(itens[j], ItemDeTexto):
            break
        linha, _tem_numero, prosa = textos.get(j, ((), False, None))
        if prosa is None:
            continue
        if prosa and (prosa & (CONDICIONAIS | ADVERSATIVOS) or len(prosa) > 2):
            break
        saida.extend(linha)
        if len(saida) >= MEIOS_LANCES_DA_ORIENTACAO:
            break
    return saida


def _numero_perto(itens, k: int, textos: dict) -> bool:
    """Algum lance numerado nos `PARAGRAFOS_ANTES` parágrafos antes da figura (até o título ou a
    figura anterior)?"""
    vistos = 0
    for j in range(k - 1, -1, -1):
        item = itens[j]
        if isinstance(item, (ItemDeTitulo, ItemDeDiagrama)):
            return False
        if not isinstance(item, ItemDeTexto):
            continue
        if textos.get(j, ((), False, None))[1]:
            return True
        vistos += 1
        if vistos >= PARAGRAFOS_ANTES:
            return False
    return False


def _sinal_impresso(itens, k: int) -> str:
    """O lado de um sinal impresso de outro idioma no parágrafo logo antes ou logo depois da figura."""
    for vizinho in (k - 1, k + 1):
        if 0 <= vizinho < len(itens) and isinstance(itens[vizinho], ItemDeTexto):
            for lado, padrao in SINAIS_DO_LADO.items():
                if padrao.search(itens[vizinho].texto or ""):
                    return lado
    return ""


# ----------------------------------------------------------------------
# O tabuleiro
# ----------------------------------------------------------------------

def _tabuleiro(fen: Optional[str]) -> Optional[chess.Board]:
    campos = str(fen or "").split()
    if not campos:
        return None
    board = chess.Board(None)
    try:
        board.set_board_fen(campos[0])
    except ValueError:
        return None
    board.turn = not (len(campos) > 1 and campos[1] == "b")
    return board


def _lado_do_fen(fen: Optional[str]) -> str:
    campos = str(fen or "").split()
    return campos[1] if len(campos) > 1 and campos[1] in ("w", "b") else ""


def _girado(board: chess.Board) -> chess.Board:
    """O tabuleiro girado 180° **sem trocar as cores**: a peça de a1 vai a h8, a mesma peça (M-23)."""
    girado = chess.Board(None)
    for casa, peca in board.piece_map().items():
        girado.set_piece_at(63 - casa, peca)
    girado.turn = board.turn
    return girado


def _legal(board: chess.Board, lado: str) -> bool:
    hipotese = board.copy(stack=False)
    hipotese.turn = lado == "w"
    return hipotese.is_valid()


def _casas_diferentes(a: chess.Board, b: chess.Board) -> list[str]:
    return [chess.square_name(c) for c in chess.SQUARES if a.piece_at(c) != b.piece_at(c)]


def _simbolo(board: chess.Board, casa: str) -> str:
    peca = board.piece_at(chess.parse_square(casa))
    return peca.symbol() if peca is not None else "."


def _joga(board: chess.Board, linha: list, mapa) -> bool:
    """Os lances da linha jogam a partir do tabuleiro, com o número de cada um batendo com a vez?"""
    b = board.copy(stack=False)
    for texto, numero, lado in linha:
        if numero is not None and (lado or "w") != ("w" if b.turn else "b"):
            return False
        novo, deu = _jogar(b, texto, mapa)
        if not deu:
            return False
        b = novo
    return True


def _joga_nos_dois(diagrama: chess.Board, replay: chess.Board, seguintes: list, mapa) -> bool:
    linha = seguintes[:MEIOS_LANCES_DA_ORIENTACAO]
    if len(linha) < MEIOS_LANCES_DA_ORIENTACAO:
        return False
    no_diagrama = diagrama.copy(stack=False)
    no_diagrama.turn = replay.turn
    return _joga(no_diagrama, linha, mapa) and _joga(replay, linha, mapa)


def _numero_continua(ponto: tuple, seguintes: list) -> bool:
    """O primeiro lance numerado depois da figura continua o ponto (a vez e o número do nó)?"""
    numerado = next(((numero, lado) for _texto, numero, lado in seguintes if numero is not None), None)
    if numerado is None:
        return True
    board = chess.Board(None)
    board.set_board_fen(ponto[0])
    return (numerado[1] or "w") == ponto[1]


# ----------------------------------------------------------------------
# As suspeitas
# ----------------------------------------------------------------------

def _suspeita(codigo: str, k: int, item: ItemDeDiagrama, lido: str, mensagem: str,
              alternativas: tuple, evidencia: dict | None = None) -> SuspeitaDeEstrutura:
    contexto = hashlib.sha1(str(item.fen or "").encode("utf-8")).hexdigest()[:12]
    ancora = item.ancora or Ancora(-1, k, 0, 0, contexto)
    ident = hashlib.sha1("|".join((codigo, str(ancora.pagina), ancora.contexto, lido,
                                   alternativas[0] if alternativas else "")).encode("utf-8")).hexdigest()[:12]
    return SuspeitaDeEstrutura(ident, codigo, "", ancora, mensagem, tuple(alternativas), dict(evidencia or {}))
