"""A régua de estrutura sem gabarito: estratos, baldes, legalidade, controles e ligação.

    python scripts/medidas/medir_estrutura.py "PDF/Dvoretsky…/….pdf" --caminho camada
    python scripts/medidas/medir_estrutura.py livro.pdf --caminho ocr --paginas 30-40 --json m.json

**Por que existe** (ME-00c do motor de estrutura, M-08 e M-53 da spec). O motor de estrutura
vai jogar os lances dos livros e ligar cada diagrama ao lance; para saber se ele melhora
alguma coisa, a série precisa da **base** — o que se consegue hoje — medida pelo mesmo
instrumento que vai medir o motor, na mesma entrada. O instrumento não usa o motor: os
lances saem do tokenizador da régua (`tokens_da_regua.py`, congelado por SHA), e a base é
um **replay estrito** dos tokens, sem correção nenhuma (spec §5):

- a raiz é o último diagrama lido, com os dois lados tentados, ou a posição inicial, só
  depois de um delimitador (um título) e só num `1.` das brancas;
- um número de lance filtra as posições pelo lado e numera a raiz que ainda não tem número;
- um lance que não entra em nenhuma posição candidata é tentado e não jogado, e o replay
  **para** até o próximo número que casa com uma posição (a atual ou uma já vista, que é
  como a variante volta), em vez de seguir no mesmo tabuleiro pelo lado errado.

Cada lance achado (A: os estratos `ancorado` e `figurina` da régua) cai num **balde** —
`nao_ancorado` (só o motor o usa: na base é zero), `sem_posicao`, `tentado` (e dentro dele
`jogado`) e `abandonado` —, e daí saem o **rendimento**, a **cobertura** e a
**legalidade** da §5. Os **controles**: (A) a perturbação de OCR, k% dos lances jogados
com uma troca da tabela de confusões (a legalidade deixa passar perto de um em cada
cinco); (B) a raiz errada, o trecho de um diagrama jogado a partir de outro diagrama com o
mesmo lado. A **ligação**: cada figura de tabuleiro, contra a posição do replay no ponto
em que ela aparece — `confere`, `difere` (com o número de casas) ou `sem_lance`. O
`notacao.analisar` de hoje roda ao lado, só descritivo (ele não guarda estado entre
páginas e "corrige" lances). E, na camada do PDF, os **glifos sem tradução** (M-53): os
caracteres de fonte de figurina ou de xadrez que não estão no mapa dela.

O delimitador é o título; o `xadrez.segmentos` do editor, que a spec admitia para
delimitar, não entra (ele reabre o `1.` na posição inicial, o defeito que a §5 conta).
O falso jogado pede a árvore de referência (o gabarito da ME-01) e sai `null` aqui.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import random
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import chess  # noqa: E402

from scripts.medidas import tokens_da_regua as regua  # noqa: E402

#: As trocas de OCR do controle (A), as da tabela de confusões da M-21.
TABELA_DE_CONFUSOES = (("h", "b"), ("3", "8"), ("1", "l"), ("1", "I"), ("5", "6"),
                       ("e", "c"), ("B", "8"), ("0", "O"), ("♗", "♘"), ("♔", "♕"))

#: A letra de cada peça, por idioma, para a SAN em inglês do `python-chess`.
LETRAS_POR_IDIOMA = {
    "en": {"K": "K", "Q": "Q", "R": "R", "B": "B", "N": "N"},
    "pt": {"R": "K", "D": "Q", "T": "R", "B": "B", "C": "N"},
    "es": {"R": "K", "D": "Q", "T": "R", "A": "B", "C": "N"},
    "it": {"R": "K", "D": "Q", "T": "R", "A": "B", "C": "N"},
    "fr": {"R": "K", "D": "Q", "T": "R", "F": "B", "C": "N"},
    "de": {"K": "K", "D": "Q", "T": "R", "L": "B", "S": "N"},
    "nl": {"K": "K", "D": "Q", "T": "R", "L": "B", "P": "N"},
}
FIGURINA_PARA_LETRA = {"♔": "K", "♚": "K", "♕": "Q", "♛": "Q", "♖": "R", "♜": "R",
                       "♗": "B", "♝": "B", "♘": "N", "♞": "N", "♙": "", "♟": ""}

#: Quantos parágrafos antes de uma figura se olham para "tem lance numerado perto".
PARAGRAFOS_ANTES_DA_FIGURA = 3
#: Quantos meios-lances do trecho de um diagrama o controle (B) joga da raiz errada.
LANCES_DO_CONTROLE_B = 4


@dataclass
class Bloco:
    """O que o replay lê, na ordem do livro: texto, figura de tabuleiro ou título."""

    pagina: int
    tipo: str
    texto: str = ""
    fen: Optional[str] = None


# ----------------------------------------------------------------------
# Do token da régua ao lance do python-chess
# ----------------------------------------------------------------------

_RE_LONGA = re.compile(r"^([KQRBN]?)([a-h][1-8])[-–—x:×]([a-h][1-8])(?:=?([QRBN]))?$")


def san_em_ingles(lance: str, idioma: str = "en") -> str:
    """O lance da régua na SAN que o `python-chess` lê: figurina e letra do idioma viram a
    letra inglesa, `:`/`×` viram `x`, a promoção `(X)`/`/X` vira `=X`, o roque `0-0` vira
    `O-O`. Nada mais: o replay é estrito."""
    letras = LETRAS_POR_IDIOMA.get(idioma, LETRAS_POR_IDIOMA["en"])
    texto = "".join(FIGURINA_PARA_LETRA.get(c, c) for c in lance)
    if re.fullmatch(r"[O0o]-[O0o](?:-[O0o])?", texto):
        return "O-O-O" if texto.count("-") == 2 else "O-O"
    texto = texto.replace(":", "x").replace("×", "x")
    texto = re.sub(r"\(([A-Z])\)$", r"=\1", texto)
    texto = re.sub(r"/([A-Z])$", r"=\1", texto)
    if texto[:1] in letras and texto[:1].isupper():
        texto = letras[texto[0]] + texto[1:]
    promocao = re.search(r"=([A-Z])$", texto)
    if promocao and promocao.group(1) in letras:
        texto = texto[:promocao.start(1)] + letras[promocao.group(1)]
    return texto


def jogar(board: chess.Board, lance: str, idioma: str = "en") -> Optional[chess.Move]:
    """O lance, se ele é legal nesta posição tal como está escrito; senão `None`."""
    san = san_em_ingles(lance, idioma)
    longa = _RE_LONGA.match(san)
    if longa:
        peca, origem, destino, promocao = longa.groups()
        movimento = chess.Move(chess.parse_square(origem), chess.parse_square(destino),
                               promotion=chess.Piece.from_symbol(promocao).piece_type
                               if promocao else None)
        alvo = board.piece_at(movimento.from_square)
        if (movimento in board.legal_moves and alvo is not None
                and (not peca or alvo.symbol().upper() == peca)):
            return movimento
        return None
    try:
        return board.parse_san(san)
    except ValueError:
        return None


def _boards_do_fen(fen: Optional[str]) -> list[chess.Board]:
    """As duas raízes de um diagrama: a posição com as brancas e com as negras a jogar."""
    if not fen:
        return []
    colocacao = str(fen).split()[0]
    saida = []
    for lado in ("w", "b"):
        try:
            # O diagrama não imprime o direito de roque: ele se infere do rei e das torres
            # nas casas de origem (completar a posição, e não corrigir o texto).
            board = chess.Board(f"{colocacao} {lado} KQkq - 0 1")
        except ValueError:
            continue
        board.castling_rights = board.clean_castling_rights()
        # Os dois reis, e o lado que não joga fora de xeque: senão esse lado não pode ser
        # o que tem a vez (o diagrama ilustrativo sem rei não é raiz).
        if (board.king(chess.WHITE) is not None and board.king(chess.BLACK) is not None
                and not board.was_into_check()):
            saida.append(board)
    return saida


def _casas_diferentes(a: chess.Board, b: chess.Board) -> int:
    return sum(1 for casa in chess.SQUARES if a.piece_at(casa) != b.piece_at(casa))


# ----------------------------------------------------------------------
# O replay estrito
# ----------------------------------------------------------------------

@dataclass
class Resultado:
    """O que um replay contou."""

    estratos: collections.Counter = field(default_factory=collections.Counter)
    baldes: collections.Counter = field(default_factory=collections.Counter)
    jogados: collections.Counter = field(default_factory=collections.Counter)
    #: Por lance achado (A), na ordem: o balde e o texto (o controle (A) compara as duas).
    eventos: list = field(default_factory=list)
    ligacao: list = field(default_factory=list)
    #: O trecho de cada diagrama: `(índice da figura, lado, [lances jogados])`.
    trechos: list = field(default_factory=list)


def _guardar(historico: dict, board: chess.Board) -> None:
    """Guarda a posição antes do lance pelo (número, lado), uma vez só: a variante que
    volta ao mesmo lance não pode multiplicar as posições candidatas (nem os empates)."""
    vistas = historico.setdefault((board.fullmove_number, board.turn), [])
    if all(v.board_fen() != board.board_fen() for v in vistas):
        vistas.append(board.copy())


def replay_estrito(blocos: Iterable[Bloco], idioma: str = "en",
                   perturbados: Optional[dict] = None, tokenizador=None, ao_jogar=None) -> Resultado:
    """O replay da base (spec §5) sobre os blocos, com os lances de `perturbados`
    (`{índice em A: texto}`) trocados — é o controle (A).

    `tokenizador(texto)` devolve os tokens no formato da régua; o padrão é o da régua. A
    régua dos tokens da ME-03b (`medir_tokens.py`, M-80) passa o tokenizador do núcleo,
    traduzido, para medir o que ele muda no replay. `ao_jogar(board)` recebe cada posição
    depois de um lance jogado (os diagramas por construção da ME-02b tiram dela as posições
    das partidas)."""
    tokenizador = tokenizador or regua.tokens
    perturbados = perturbados or {}
    resultado = Resultado()
    boards: list[chess.Board] = []
    numerada = True
    historico: dict = {}
    abandonado = False
    depois_de_delimitador = True
    indice = 0
    trecho = None
    # A divisão de cada figura (a L-05): o número de lance antes dela e o primeiro depois.
    ultimo_numero = None
    figura_aberta = None
    recentes: collections.deque = collections.deque(maxlen=PARAGRAFOS_ANTES_DA_FIGURA)

    def fechar_trecho():
        if trecho is not None and trecho[2]:
            resultado.trechos.append(trecho)

    for bloco in blocos:
        if bloco.tipo == "titulo":
            fechar_trecho()
            trecho = None
            ultimo_numero = figura_aberta = None
            boards, historico, abandonado = [], {}, False
            depois_de_delimitador = True
            recentes.clear()
            continue
        if bloco.tipo == "figura":
            fechar_trecho()
            atual = [b for b in boards] if not abandonado else []
            fen = bloco.fen
            novas = _boards_do_fen(fen)
            if not novas:
                veredito, casas = "sem_fen", None
            elif not atual:
                veredito, casas = "sem_lance", None
            else:
                casas = min(_casas_diferentes(a, n) for a in atual for n in novas[:1])
                veredito = "confere" if casas == 0 else "difere"
            numerado_perto = any(t.tipo == "numero" for texto in recentes
                                 for t in tokenizador(texto))
            resultado.ligacao.append({"pagina": bloco.pagina, "veredito": veredito,
                                      "casas": casas, "com_fen": bool(novas),
                                      "lance_numerado_antes": numerado_perto,
                                      "divisao": "sem_numero"})
            figura_aberta = (resultado.ligacao[-1], ultimo_numero)
            boards, numerada, historico, abandonado = novas, False, {}, False
            depois_de_delimitador = False
            lado = None
            if fen and len(str(fen).split()) > 1 and str(fen).split()[1] in ("w", "b"):
                lado = str(fen).split()[1]
            trecho = (len(resultado.ligacao) - 1, lado, []) if novas else None
            continue
        recentes.append(bloco.texto)
        for token in tokenizador(bloco.texto):
            if token.tipo == "numero":
                if figura_aberta is not None:
                    entrada, antes = figura_aberta
                    if token.numero == 1 and not token.negras:
                        entrada["divisao"] = "recomeca"
                    elif antes is not None and token.numero in (antes, antes + 1):
                        entrada["divisao"] = "continua"
                    else:
                        entrada["divisao"] = "comeca_acima"
                    figura_aberta = None
                ultimo_numero = token.numero
                brancas = not token.negras
                casam = [b for b in boards if b.turn == brancas
                         and (not numerada or b.fullmove_number == token.numero)]
                if casam:
                    if not numerada:
                        for b in casam:
                            b.fullmove_number = token.numero
                        numerada = True
                    boards, abandonado = casam, False
                elif (token.numero, brancas) in historico:
                    boards = [b.copy() for b in historico[(token.numero, brancas)]]
                    abandonado = False
                elif not boards and depois_de_delimitador and token.numero == 1 and brancas:
                    boards, numerada, historico, abandonado = [chess.Board()], True, {}, False
                elif boards and not abandonado and numerada:
                    abandonado = True
                continue
            if token.tipo == "descritiva":
                resultado.estratos["descritiva"] += 1
            if token.tipo != "lance":
                continue
            resultado.estratos[token.estrato] += 1
            if token.estrato not in ("ancorado", "figurina"):
                continue
            texto = perturbados.get(indice, token.lance)
            if abandonado:
                balde = "abandonado"
            elif not boards:
                balde = "sem_posicao"
            else:
                jogaveis = [(b, m) for b in boards
                            for m in [jogar(b, texto, idioma)] if m is not None]
                if jogaveis:
                    balde = "jogado"
                    resultado.jogados["candidata_unica" if len(boards) == 1
                                      else "escolhidos"] += 1
                    if len(jogaveis) > 1:
                        resultado.jogados["empates"] += 1
                    novos = []
                    for b, m in jogaveis:
                        _guardar(historico, b)
                        b = b.copy()
                        b.push(m)
                        if ao_jogar is not None:
                            ao_jogar(b)
                        if all(b.board_fen() != n.board_fen() or b.turn != n.turn
                               for n in novos):
                            novos.append(b)
                    if trecho is not None and len(trecho[2]) < 2 * LANCES_DO_CONTROLE_B:
                        trecho[2].append(texto)
                    boards = novos
                else:
                    balde = "falhou"
                    abandonado = True
            resultado.baldes["tentado" if balde in ("jogado", "falhou") else balde] += 1
            if balde == "jogado":
                resultado.baldes["jogado"] += 1
            resultado.eventos.append((balde, texto))
            indice += 1
    fechar_trecho()
    return resultado


# ----------------------------------------------------------------------
# Os controles
# ----------------------------------------------------------------------

def _trocar(texto: str, sorteio: random.Random) -> Optional[str]:
    """O lance com uma troca da tabela de confusões, ou `None` se nenhuma se aplica."""
    opcoes = []
    for a, b in TABELA_DE_CONFUSOES:
        for de, para in ((a, b), (b, a)):
            for i, c in enumerate(texto):
                if c == de:
                    opcoes.append(texto[:i] + para + texto[i + 1:])
    return sorteio.choice(opcoes) if opcoes else None


def controle_a(blocos: list[Bloco], limpo: Resultado, idioma: str, *,
               fracao: float = 0.05, semente: int = 11) -> dict:
    """(A) perturbação de OCR: k% dos lances jogados com uma troca de um caractere.

    A detecção imediata é o lance trocado deixar de ser jogado; em até 2 lances, ele ou um
    dos dois seguintes que eram jogados. O que **continua legal** é o que a legalidade
    deixa passar."""
    sorteio = random.Random(semente)
    jogados = [i for i, (balde, _t) in enumerate(limpo.eventos) if balde == "jogado"]
    escolhidos = sorted(sorteio.sample(jogados, max(1, int(len(jogados) * fracao)))
                        if jogados else [])
    perturbados = {}
    for i in escolhidos:
        trocado = _trocar(limpo.eventos[i][1], sorteio)
        if trocado is not None:
            perturbados[i] = trocado
    sujo = replay_estrito(blocos, idioma, perturbados)
    imediata = ate_dois = continua_legal = 0
    for i in perturbados:
        if sujo.eventos[i][0] == "jogado":
            continua_legal += 1
        else:
            imediata += 1
        seguintes = [j for j in jogados if j >= i][:3]
        if any(sujo.eventos[j][0] != "jogado" for j in seguintes):
            ate_dois += 1
    n = len(perturbados)
    return {"semente": semente, "fracao": fracao, "perturbados": n,
            "deteccao_imediata": imediata, "deteccao_ate_2": ate_dois,
            "continua_legal": continua_legal,
            "taxa_continua_legal": continua_legal / n if n else None}


def controle_b(blocos: list[Bloco], limpo: Resultado, idioma: str, *,
               semente: int = 11) -> dict:
    """(B) raiz errada: o trecho de um diagrama jogado a partir de outro diagrama com o
    mesmo lado; aceito se os primeiros `LANCES_DO_CONTROLE_B` meios-lances entram."""
    sorteio = random.Random(semente)
    figuras = [b for b in blocos if b.tipo == "figura"]
    fen_da_ligacao = {}
    k = 0
    for bloco in figuras:
        fen_da_ligacao[k] = bloco.fen
        k += 1
    trechos = [t for t in limpo.trechos if len(t[2]) >= 1]
    testados = aceitos = 0
    for indice, lado, lances in trechos:
        outros = [i for i, _l, _x in trechos if i != indice
                  and (lado is None or _lado_do(fen_da_ligacao.get(i)) == lado)]
        if not outros:
            continue
        raiz = fen_da_ligacao.get(sorteio.choice(outros))
        candidatas = [b for b in _boards_do_fen(raiz)
                      if lado is None or (b.turn == (lado == "w"))]
        if not candidatas:
            continue
        testados += 1
        alvo = lances[:LANCES_DO_CONTROLE_B]
        for board in candidatas:
            board = board.copy()
            for lance in alvo:
                movimento = jogar(board, lance, idioma)
                if movimento is None:
                    break
                board.push(movimento)
            else:
                aceitos += 1
                break
    return {"semente": semente, "lances": LANCES_DO_CONTROLE_B, "testados": testados,
            "raiz_errada_aceita": aceitos,
            "taxa": aceitos / testados if testados else None}


def _lado_do(fen: Optional[str]) -> Optional[str]:
    partes = str(fen or "").split()
    return partes[1] if len(partes) > 1 and partes[1] in ("w", "b") else None


# ----------------------------------------------------------------------
# O leitor de hoje, só descritivo, e os glifos sem tradução (M-53)
# ----------------------------------------------------------------------

def caixas_do_texto(texto: str, linha: int = 0) -> list:
    """O adaptador texto → `BoxEntry` do instrumento: um box por caractere numa linha, com
    o espaço como vão — o que o `notacao.analisar` de hoje pede para ler a camada."""
    from core.box_model import BoxEntry

    saida = []
    for i, caractere in enumerate(texto):
        if caractere.isspace():
            continue
        x = i * 12
        saida.append(BoxEntry(caractere, x, linha * 40, x + 10, linha * 40 + 20))
    return saida


def analisar_de_hoje(blocos: list[Bloco]) -> dict:
    """O `notacao.analisar` de hoje sobre cada parágrafo: quantos lances ele lê, e como."""
    from core import notacao

    conta: collections.Counter = collections.Counter()
    for bloco in blocos:
        if bloco.tipo != "texto" or not bloco.texto.strip():
            continue
        analise = notacao.analisar(caixas_do_texto(bloco.texto))
        conta["lances"] += len(analise.lances)
        for lance in analise.lances:
            conta[lance.situacao] += 1
    return dict(conta)


#: O que numa fonte de figurina já é o caractere certo e não precisa de mapa: dígitos,
#: os traços de `+–`, os sinais de lance e de avaliação da tabela da régua, as figurinas.
#: Contá-los como "sem tradução" foi o primeiro resultado no Dvoretsky: 1.337 `–` e os
#: `=`, `±`, `∞` que a `SemFigNormal` escreve em Unicode.
_JA_TRADUZIDOS = (set("+-–−—0123456789=()/.,:;!?#†‡") | set("".join(regua.NAG_POR_GRAFIA))
                  | set(regua.FIGURINAS))


def contar_sem_traducao(trechos: Iterable[tuple]) -> dict:
    """Os caracteres de fonte de figurina ou de xadrez que passam sem tradução (M-53).

    `trechos` são `(nome da fonte, texto)`. Conta todo caractere dessas fontes que não
    está no mapa delas nem é já o sinal certo (`_JA_TRADUZIDOS`: dígitos, `+ -`, os NAG, as
    figurinas): na fonte de figurina com mapa, o que o mapa não tem (a minúscula e a
    maiúscula de uma fonte "figurine"); na de diagrama com mapa, o que não é casa, marca
    nem moldura; na fonte de xadrez sem mapa, tudo. Só registro: a leitura não muda."""
    from core import pdf_nativo

    por_fonte: collections.Counter = collections.Counter()
    exemplos: dict = {}
    for fonte, texto in trechos:
        figurina = pdf_nativo.mapa_de_figurina(fonte)
        diagrama = None if figurina is not None else pdf_nativo.mapa_de_diagrama(fonte)
        if figurina is not None:
            conhecidos = set(figurina)
        elif diagrama is not None:
            conhecidos = (set(diagrama.casas) | set(diagrama.marcas) | set(diagrama.moldura)
                          | set(getattr(diagrama, "filas", "") or "")
                          | set(getattr(diagrama, "colunas", "") or ""))
        elif pdf_nativo._fonte_de_xadrez_sem_mapa(fonte):
            conhecidos = set()
        else:
            continue
        for caractere in texto:
            caractere = pdf_nativo._sem_simbolo(caractere)
            if caractere.isspace() or caractere in _JA_TRADUZIDOS or caractere in conhecidos:
                continue
            por_fonte[fonte] += 1
            exemplos.setdefault(fonte, collections.Counter())[caractere] += 1
    return {"total": sum(por_fonte.values()), "por_fonte": dict(por_fonte),
            "exemplos": {f: "".join(c for c, _n in contas.most_common(12))
                         for f, contas in exemplos.items()}}


def glifos_sem_traducao(pdf: Path, paginas: Optional[list[int]] = None) -> dict:
    """A contagem da M-53 por página, lendo os trechos de fonte da camada do PDF."""
    import fitz

    por_pagina = {}
    total: collections.Counter = collections.Counter()
    with fitz.open(str(pdf)) as doc:
        numeros = range(len(doc)) if paginas is None else paginas
        for numero in numeros:
            trechos = []
            for bloco in doc[numero].get_text("dict").get("blocks", []):
                for linha in bloco.get("lines", []):
                    for span in linha.get("spans", []):
                        trechos.append((span.get("font", ""), span.get("text", "")))
            conta = contar_sem_traducao(trechos)
            if conta["total"]:
                por_pagina[numero + 1] = conta["total"]
                total.update(conta["por_fonte"])
    return {"total": sum(total.values()), "por_fonte": dict(total), "por_pagina": por_pagina}


# ----------------------------------------------------------------------
# O livro
# ----------------------------------------------------------------------

def blocos_das_paginas(paginas: Iterable) -> list[Bloco]:
    """Os blocos do replay, das `PaginaExtraida` do leitor de hoje (camada ou OCR)."""
    from core.pagina import Figura, Paragrafo

    saida = []
    for pagina in paginas:
        for bloco in pagina.blocos:
            if isinstance(bloco, Figura):
                if bloco.fen or bloco.caixa is not None:
                    saida.append(Bloco(pagina.numero + 1, "figura", fen=bloco.fen))
            elif isinstance(bloco, Paragrafo):
                tipo = "titulo" if bloco.titulo else "texto"
                saida.append(Bloco(pagina.numero + 1, tipo, texto=bloco.texto))
    return saida


def lados_pela_legenda(paginas: Iterable, idioma: str = "en") -> dict:
    """O conjunto de conferência do lado a jogar (M-24): cada figura cujo lado veio da
    legenda (a letra W/B do Dvoretsky, o triângulo do Yusupov), contra o lado do primeiro
    lance numerado que vem depois dela (até o próximo diagrama ou título, em até
    `PARAGRAFOS_ANTES_DA_FIGURA` parágrafos), e se esse lance joga da posição com aquele
    lado. É o que a F110 contou em "315 de 315" e a rodada 6 da revisão não reproduziu."""
    from core.pagina import Figura, Paragrafo

    figuras = []
    aberta = None
    for pagina in paginas:
        na_pagina = 0
        for bloco in pagina.blocos:
            if isinstance(bloco, Figura):
                na_pagina += 1
                aberta = None
                lado = getattr(bloco, "lado_a_jogar", None)
                if bloco.fen and getattr(bloco, "lado_origem", "") == "legenda" and lado in ("w", "b"):
                    aberta = {"pagina": pagina.numero + 1, "figura": na_pagina, "legenda": lado,
                              "primeiro_lance": None, "lance": None, "joga": None,
                              "fen": bloco.fen, "paragrafos": 0}
                    figuras.append(aberta)
                continue
            if not isinstance(bloco, Paragrafo) or aberta is None:
                continue
            if bloco.titulo:
                aberta = None
                continue
            aberta["paragrafos"] += 1
            toks = regua.tokens(bloco.texto)
            for i, token in enumerate(toks):
                if token.tipo != "numero":
                    continue
                lance = next((t for t in toks[i + 1:i + 2] if t.tipo == "lance"), None)
                aberta["primeiro_lance"] = "b" if token.negras else "w"
                aberta["lance"] = token.texto + (lance.lance if lance else "")
                if lance is not None:
                    raiz = [b for b in _boards_do_fen(aberta["fen"])
                            if b.turn == (not token.negras)]
                    aberta["joga"] = bool(raiz) and jogar(raiz[0], lance.lance, idioma) is not None
                aberta = None
                break
            if aberta is not None and aberta["paragrafos"] >= PARAGRAFOS_ANTES_DA_FIGURA:
                aberta = None
    com_lance = [f for f in figuras if f["primeiro_lance"]]
    concordam = [f for f in com_lance if f["primeiro_lance"] == f["legenda"]]
    for f in figuras:
        f.pop("paragrafos", None)
    return {"regua": regua.sha256_da_regua(),
            "contagem": {"legendas": len(figuras), "com_lance_numerado": len(com_lance),
                         "concordam": len(concordam),
                         "discordam": len(com_lance) - len(concordam),
                         "lance_joga_com_a_legenda": sum(1 for f in com_lance
                                                         if f["joga"] and f in concordam)},
            "figuras": figuras}


def medir_blocos(blocos: list[Bloco], idioma: str = "en", *, fracao: float = 0.05,
                 semente: int = 11, com_analisar: bool = True) -> dict:
    """A medida inteira sobre blocos já lidos: o que o teste sintético exercita."""
    limpo = replay_estrito(blocos, idioma)
    estratos = dict(limpo.estratos)
    achados = limpo.estratos["ancorado"] + limpo.estratos["figurina"]
    baldes = {b: limpo.baldes[b] for b in ("sem_posicao", "tentado", "jogado", "abandonado")}
    baldes["nao_ancorado"] = 0
    baldes["jogado_lido"] = baldes["jogado"]
    baldes["jogado_por_proposta"] = 0
    base = achados - baldes["nao_ancorado"]
    vereditos = collections.Counter(item["veredito"] for item in limpo.ligacao)
    figuras = len(limpo.ligacao)
    return {
        "regua": regua.sha256_da_regua(),
        "estratos": estratos,
        "achados": achados,
        "baldes": baldes,
        "rendimento": baldes["jogado_lido"] / base if base else None,
        "cobertura": baldes["tentado"] / base if base else None,
        "legalidade": baldes["jogado_lido"] / baldes["tentado"] if baldes["tentado"] else None,
        "jogados": dict(limpo.jogados),
        "falso_jogado": None,
        "ligacao": {
            "figuras": figuras, "vereditos": dict(vereditos),
            "ligacao": vereditos["confere"] / figuras if figuras else None,
            "com_fen": sum(1 for item in limpo.ligacao if item["com_fen"]),
            "lance_numerado_antes": sum(1 for item in limpo.ligacao
                                        if item["lance_numerado_antes"]),
            "difere_por_casas": dict(collections.Counter(
                item["casas"] for item in limpo.ligacao if item["veredito"] == "difere")),
            # A divisão das figuras (L-05): o número depois do diagrama recomeça em 1,
            # continua o de antes dele ou começa acima; e os vereditos de cada parte.
            "divisao": dict(collections.Counter(item["divisao"] for item in limpo.ligacao)),
            "vereditos_por_divisao": {
                d: dict(collections.Counter(item["veredito"] for item in limpo.ligacao
                                            if item["divisao"] == d))
                for d in sorted({item["divisao"] for item in limpo.ligacao})},
        },
        "controle_a": controle_a(blocos, limpo, idioma, fracao=fracao, semente=semente),
        "controle_b": controle_b(blocos, limpo, idioma, semente=semente),
        "analisar_de_hoje": analisar_de_hoje(blocos) if com_analisar else None,
    }


# ----------------------------------------------------------------------
# O motor, pela mesma régua (ME-04a, L-04)
# ----------------------------------------------------------------------

def _itens_dos_blocos(blocos: list[Bloco]) -> tuple[list, dict]:
    """Os itens neutros do motor, dos blocos da régua, e o item de cada bloco de texto."""
    from core.estrutura.itens import ItemDeDiagrama, ItemDeTexto, ItemDeTitulo, Sinais

    sinais = Sinais(None, None, None, None, "", "camada", "")
    itens, do_bloco = [], {}
    for b, bloco in enumerate(blocos):
        if bloco.tipo == "figura":
            if bloco.fen:
                itens.append(ItemDeDiagrama(bloco.fen, None, "", "", "", "", (), None))
        elif bloco.tipo == "titulo":
            itens.append(ItemDeTitulo(bloco.texto, 1, None))
        else:
            do_bloco[b] = len(itens)
            itens.append(ItemDeTexto(bloco.texto, (bloco.pagina - 1, b), sinais))
    return itens, do_bloco


def _eventos_do_motor(blocos: list[Bloco], idioma: str):
    """Roda a árvore do motor e dá, por lance achado da régua (A, na ordem), o balde em que o motor
    o pôs — casado pelo trecho do texto; o lance que a régua acha e o motor nem tokeniza fica
    `sem_posicao` —, os estratos da régua e o item de cada bloco de texto."""
    from core.estrutura import arvore

    itens, do_bloco = _itens_dos_blocos(blocos)
    saida = arvore.arvore_do_livro(itens, idioma=idioma)
    por_item: dict[int, list] = collections.defaultdict(list)
    for item, inicio, fim, balde in saida.baldes:
        por_item[item].append((inicio, fim, balde))
    estratos: collections.Counter = collections.Counter()
    eventos = []
    for b, bloco in enumerate(blocos):
        if b not in do_bloco:
            continue
        candidatos = por_item.get(do_bloco[b], [])
        for t in regua.tokens(bloco.texto):
            if t.tipo != "lance":
                continue
            estratos[t.estrato] += 1
            if t.estrato not in ("ancorado", "figurina"):
                continue
            balde = next((bd for inicio, fim, bd in candidatos if inicio < t.fim and fim > t.inicio),
                         "sem_posicao")
            eventos.append((balde, t.texto, b, t.inicio, t.fim))
    return saida, estratos, eventos, do_bloco


def medir_motor(blocos: list[Bloco], idioma: str = "en", *, fracao: float = 0.05,
                semente: int = 11) -> dict:
    """A medida do motor (L-04), com as mesmas definições da base: os baldes por lance achado,
    o rendimento (jogados ÷ (A − `nao_ancorado`)), a cobertura, a legalidade, a fração
    `nao_ancorado` ÷ A, os empates e os controles (A) e (B) rodados no motor."""
    saida, estratos, eventos, do_bloco = _eventos_do_motor(blocos, idioma)
    baldes = collections.Counter(balde for balde, *_r in eventos)
    achados = len(eventos)
    base = achados - baldes["nao_ancorado"]
    tentados = baldes["tentado"] + baldes["jogado"]
    # A parte da partida da L-12: os lances achados que caem numa partida `descritiva`.
    descritivos = {a.item for p in saida.partidas if p.estado == "descritiva" for a in p.ancoras}
    em_descritiva = sum(1 for _bd, _t, b, *_r in eventos if do_bloco.get(b) in descritivos)
    return {
        "regua": regua.sha256_da_regua(),
        "estratos": dict(estratos),
        "achados": achados,
        "baldes": {b: baldes[b] for b in ("nao_ancorado", "sem_posicao", "tentado", "jogado", "abandonado")}
        | {"jogado_lido": baldes["jogado"], "jogado_por_proposta": 0},
        "rendimento": baldes["jogado"] / base if base else None,
        "cobertura": tentados / base if base else None,
        "legalidade": baldes["jogado"] / tentados if tentados else None,
        "fracao_nao_ancorado": baldes["nao_ancorado"] / achados if achados else None,
        "abandonado_de_A": baldes["abandonado"] / achados if achados else None,
        "empates": saida.contagens.get("empates", 0),
        "fracao_em_descritiva": em_descritiva / achados if achados else None,
        "partidas": len(saida.partidas),
        "falso_jogado": None,
        "controle_a": controle_a_do_motor(blocos, eventos, idioma, fracao=fracao, semente=semente),
        "controle_b": controle_b_do_motor(blocos, saida, idioma, semente=semente),
        # Os controles **pareados**, que decidem a L-04: as mesmas trocas e as mesmas raízes erradas
        # que a base sorteou, rodadas no motor (a amostra própria sai dos jogados de cada um, e o
        # motor joga outros lances: as duas não se comparam).
        **_controles_pareados(blocos, eventos, idioma, fracao=fracao, semente=semente),
    }


def _controles_pareados(blocos: list[Bloco], eventos: list, idioma: str, *, fracao: float,
                        semente: int) -> dict:
    limpo = replay_estrito(blocos, idioma)
    # (A): a mesma escolha do `controle_a` da base, lance a lance (a régua dá o mesmo A, na mesma
    # ordem, às duas); só contam os lances que a base **e** o motor jogavam.
    sorteio = random.Random(semente)
    jogados = [i for i, (balde, _t) in enumerate(limpo.eventos) if balde == "jogado"]
    escolhidos = sorted(sorteio.sample(jogados, max(1, int(len(jogados) * fracao))) if jogados else [])
    perturbados = {}
    for i in escolhidos:
        trocado = _trocar(limpo.eventos[i][1], sorteio)
        if trocado is not None:
            perturbados[i] = trocado
    # A base guarda o lance sem o sufixo (`b4`), e a régua o token com ele (`b4!`): a troca leva o
    # sufixo junto, para cair no mesmo trecho do texto; só valem as que entram dos dois lados.
    comuns = {}
    for i, trocado in perturbados.items():
        if i < len(eventos) and eventos[i][0] == "jogado" and eventos[i][1].startswith(limpo.eventos[i][1]):
            comuns[i] = trocado + eventos[i][1][len(limpo.eventos[i][1]):]
    motor_a = controle_a_do_motor(blocos, eventos, idioma, perturbados=comuns)
    aplicados = {i: perturbados[i] for i in motor_a["aplicados"]}
    base_sujo = replay_estrito(blocos, idioma, aplicados)
    jogados_da_base = [j for j in jogados]
    base_imediata = sum(1 for i in aplicados if base_sujo.eventos[i][0] != "jogado")
    base_ate_2 = sum(1 for i in aplicados
                     if any(base_sujo.eventos[j][0] != "jogado" for j in [j for j in jogados_da_base if j >= i][:3]))
    pareado_a = {"perturbados": len(aplicados), "deteccao_imediata_base": base_imediata,
                 "deteccao_ate_2_base": base_ate_2, "deteccao_imediata_motor": motor_a["deteccao_imediata"],
                 "deteccao_ate_2_motor": motor_a["deteccao_ate_2"]}
    # (B): os mesmos pares de raiz errada do `controle_b` da base.
    sorteio = random.Random(semente)
    indices_das_figuras = [b for b, bloco in enumerate(blocos) if bloco.tipo == "figura"]
    fen_da_figura = {k: blocos[b].fen for k, b in enumerate(indices_das_figuras)}
    trechos = [t for t in limpo.trechos if len(t[2]) >= 1]
    pares = {}
    for indice, lado, _lances in trechos:
        outros = [i for i, _l, _x in trechos if i != indice
                  and (lado is None or _lado_do(fen_da_figura.get(i)) == lado)]
        if not outros:
            continue
        outro = sorteio.choice(outros)
        if fen_da_figura.get(outro) and fen_da_figura.get(indice) \
                and fen_da_figura[outro].split()[0] != fen_da_figura[indice].split()[0]:
            pares[indices_das_figuras[indice]] = fen_da_figura[outro]
    base_b = controle_b(blocos, limpo, idioma, semente=semente)
    sujos = [Bloco(bloco.pagina, bloco.tipo, texto=bloco.texto, fen=pares.get(b, bloco.fen))
             for b, bloco in enumerate(blocos)]
    from core.estrutura import arvore

    itens, _do_bloco = _itens_dos_blocos(sujos)
    errada = arvore.arvore_do_livro(itens, idioma=idioma)
    erradas = {fen.split()[0] for fen in pares.values()}
    aceitos = min(len(pares), sum(1 for p in errada.partidas if p.fen_inicial.split()[0] in erradas
                                  and len(p.principal.lances) >= LANCES_DO_CONTROLE_B))
    return {"controle_a_pareado": pareado_a,
            "controle_b_pareado": {"testados": len(pares), "raiz_errada_aceita_base": base_b["raiz_errada_aceita"],
                                   "testados_base": base_b["testados"], "raiz_errada_aceita_motor": aceitos}}


def controle_a_do_motor(blocos: list[Bloco], eventos: list, idioma: str, *, fracao: float = 0.05,
                        semente: int = 11, perturbados: Optional[dict] = None) -> dict:
    """(A) no motor: k% dos lances jogados com uma troca da tabela de confusões, no texto; a detecção
    imediata é o lance trocado deixar de ser jogado, e em até 2 lances, ele ou um dos dois seguintes."""
    sorteio = random.Random(semente)
    jogados = [i for i, (balde, *_r) in enumerate(eventos) if balde == "jogado"]
    if perturbados is None:
        escolhidos = sorted(sorteio.sample(jogados, max(1, int(len(jogados) * fracao))) if jogados else [])
        perturbados = {i: _trocar(eventos[i][1], sorteio) for i in escolhidos}
    textos = {b: bloco.texto for b, bloco in enumerate(blocos)}
    aplicados = {}
    for i, trocado in sorted(perturbados.items()):
        _balde, texto, b, inicio, fim = eventos[i]
        if trocado is not None and len(trocado) == len(texto):
            atual = textos[b]
            textos[b] = atual[:inicio] + trocado + atual[fim:]
            aplicados[i] = trocado
    perturbados = aplicados
    sujos = [Bloco(bloco.pagina, bloco.tipo, texto=textos[b], fen=bloco.fen) for b, bloco in enumerate(blocos)]
    _saida, _e, depois, _d = _eventos_do_motor(sujos, idioma)
    por_trecho = {(b, inicio): balde for balde, _t, b, inicio, _f in depois}
    imediata = ate_dois = continua_legal = 0
    for i in perturbados:
        _balde, _t, b, inicio, _f = eventos[i]
        if por_trecho.get((b, inicio)) == "jogado":
            continua_legal += 1
        else:
            imediata += 1
        seguintes = [j for j in jogados if j >= i][:3]
        if any(por_trecho.get((eventos[j][2], eventos[j][3])) != "jogado" for j in seguintes):
            ate_dois += 1
    n = len(perturbados)
    return {"semente": semente, "fracao": fracao, "perturbados": n, "deteccao_imediata": imediata,
            "deteccao_ate_2": ate_dois, "continua_legal": continua_legal,
            "taxa_continua_legal": continua_legal / n if n else None, "aplicados": sorted(perturbados)}


def controle_b_do_motor(blocos: list[Bloco], limpo, idioma: str, *, semente: int = 11) -> dict:
    """(B) no motor: cada diagrama que abriu partida troca de FEN com outro diagrama do mesmo lado;
    aceita é a partida que o motor abre na raiz errada com ao menos `LANCES_DO_CONTROLE_B` lances."""
    sorteio = random.Random(semente)
    figuras = [b for b, bloco in enumerate(blocos) if bloco.tipo == "figura" and bloco.fen]
    raizes = {p.fen_inicial.split()[0] for p in limpo.partidas}
    abriram = [b for b in figuras if blocos[b].fen.split()[0] in raizes]
    por_lado: dict[str, list] = collections.defaultdict(list)
    for b in abriram:
        por_lado[_lado_do(blocos[b].fen) or "w"].append(b)
    trocados = {}
    for _lado, grupo in por_lado.items():
        if len(grupo) < 2:
            continue
        embaralhado = grupo[1:] + grupo[:1]
        sorteio.shuffle(embaralhado)
        for b, outro in zip(grupo, embaralhado):
            if blocos[b].fen.split()[0] != blocos[outro].fen.split()[0]:
                trocados[b] = blocos[outro].fen
    sujos = [Bloco(bloco.pagina, bloco.tipo, texto=bloco.texto, fen=trocados.get(b, bloco.fen))
             for b, bloco in enumerate(blocos)]
    from core.estrutura import arvore

    itens, _do_bloco = _itens_dos_blocos(sujos)
    errada = arvore.arvore_do_livro(itens, idioma=idioma)
    erradas = {fen.split()[0] for fen in trocados.values()}
    aceitos = sum(1 for p in errada.partidas if p.fen_inicial.split()[0] in erradas
                  and len(p.principal.lances) >= LANCES_DO_CONTROLE_B)
    testados = len(trocados)
    return {"semente": semente, "lances": LANCES_DO_CONTROLE_B, "testados": testados,
            "raiz_errada_aceita": aceitos, "taxa": aceitos / testados if testados else None}


def ler_livro(pdf: Path, caminho: str, paginas: Optional[list[int]], idioma: str) -> list:
    """As páginas pelo leitor de hoje: a camada do PDF ou o OCR de produção (com o FEN)."""
    if caminho == "camada":
        from core import pdf_nativo
        return pdf_nativo.extrair(str(pdf), paginas, idioma=idioma, diagramas="recorte").paginas
    from core import livro, rodada
    from core.services.learning_service import LearningService
    from core.services.ocr_service import OCRService

    service = LearningService()
    if not service.load_predictor():
        raise RuntimeError(service.motivo_do_modelo())
    opcoes = rodada._opcoes_da_regua(idioma, service, diagramas="render")
    classificar, ler_pagina, ler_faixa = rodada._leitores_da_regua(service, OCRService(),
                                                                  opcoes)
    return list(livro.extrair(str(pdf), classificar, paginas=paginas, ler_pagina=ler_pagina,
                              ler_faixa=ler_faixa, **opcoes.kwargs()))


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--caminho", choices=("camada", "ocr"), default="camada")
    parser.add_argument("--paginas", default=None, help="A-B, páginas visíveis a partir de 1")
    parser.add_argument("--idioma", default="en")
    parser.add_argument("--perturbacao", type=float, default=0.05,
                        help="a fração dos lances jogados que o controle (A) troca")
    parser.add_argument("--semente", type=int, default=11)
    parser.add_argument("--sem-analisar", action="store_true",
                        help="pula o notacao.analisar de hoje (é o passo lento)")
    parser.add_argument("--json", type=Path, default=None)
    parser.add_argument("--motor", action="store_true",
                        help="mede também o motor de estrutura (ME-04a, L-04), na mesma entrada")
    parser.add_argument("--lados", type=Path, default=None,
                        help="grava o conjunto de conferência do lado (M-24) neste JSON")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        reconfigurar = getattr(fluxo, "reconfigure", None)
        if callable(reconfigurar):
            reconfigurar(encoding="utf-8", errors="replace")
    args = construir_parser().parse_args(argv)
    paginas = None
    if args.paginas:
        inicio, _sep, fim = args.paginas.partition("-")
        paginas = list(range(int(inicio) - 1, int(fim or inicio)))
    lidas = ler_livro(args.pdf, args.caminho, paginas, args.idioma)
    if args.lados:
        lados = {"livro": {"arquivo": args.pdf.name,
                           "sha256": hashlib.sha256(args.pdf.read_bytes()).hexdigest()},
                 "caminho": args.caminho, "paginas": args.paginas or "todas",
                 **lados_pela_legenda(lidas, args.idioma)}
        args.lados.parent.mkdir(parents=True, exist_ok=True)
        with open(args.lados, "w", encoding="utf-8", newline="\n") as arquivo:
            arquivo.write(json.dumps(lados, ensure_ascii=False, indent=1) + "\n")
        print("lados:", json.dumps(lados["contagem"], ensure_ascii=False))
    blocos = blocos_das_paginas(lidas)
    medida = medir_blocos(blocos, args.idioma, fracao=args.perturbacao, semente=args.semente,
                          com_analisar=not args.sem_analisar)
    medida = {"livro": {"arquivo": args.pdf.name,
                        "sha256": hashlib.sha256(args.pdf.read_bytes()).hexdigest()},
              "caminho": args.caminho, "idioma": args.idioma,
              "paginas": args.paginas or "todas", "paginas_lidas": len(lidas), **medida}
    if args.caminho == "camada":
        medida["glifos_sem_traducao"] = glifos_sem_traducao(args.pdf, paginas)
    if args.motor:
        medida["motor"] = medir_motor(blocos, args.idioma, fracao=args.perturbacao, semente=args.semente)
        print("motor:", json.dumps({k: v for k, v in medida["motor"].items() if k != "estratos"},
                                   ensure_ascii=False))
    print(json.dumps({k: v for k, v in medida.items() if k not in ("ligacao",)},
                     ensure_ascii=False, indent=1)[:4000])
    print("ligação:", json.dumps(medida["ligacao"], ensure_ascii=False))
    if args.json:
        args.json.write_text(json.dumps(medida, ensure_ascii=False, indent=1) + "\n",
                             encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
