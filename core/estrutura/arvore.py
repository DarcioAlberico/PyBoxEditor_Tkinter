"""A árvore de cada partida de um livro, pelo replay (ME-04a do motor de estrutura: M-13, M-20, M-21).

**Por que existe.** O replay (`replay.py`) joga uma linha; o livro escreve uma árvore: a linha
principal, as variantes entre parênteses, o número que volta a um ponto já passado ("12...Ra6;
12...Ra7"), os ramos rotulados (`a)`, `W3a)`), a hipótese ("If 3.Bc4 Bc5, but 3.Bb5"), a fonte dentro
da variante, a lacuna de lances, o diagrama que abre uma posição nova. Este módulo percorre os itens
neutros de um livro (`itens.py`) e monta, para cada partida, a árvore que o texto descreve, com as
âncoras e as suspeitas (`modelo.py`); o lance que não joga fica `lance_ilegal` com até 3
alternativas, e a linha, abandonada até um número que case — nunca joga o lance seguinte pelo lado
errado, nem segue sobre uma proposta.

**Por que fora do `replay.py`**, onde a §4.2 da spec põe a segmentação: `import core.notacao` só pode
carregar os tokens e o replay (M-29, `tests/test_estrutura_pura.py`), e a árvore precisa dos itens,
do modelo e do cabeçalho. O `estruturar` (ME-04c) é quem a chama; o editor a usa desde a M-82.
"""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Optional, Sequence

from core.estrutura.cabecalho import RE_CABECALHO, RE_PARTIDA_NUMERADA
from core.estrutura.itens import (Ancora, ItemDeDiagrama, ItemDeTexto, ItemDeTitulo, contexto_de,
                                  contexto_local, pagina_do_trecho)
from core.estrutura.modelo import CampoDoCabecalho, Lance, PartidaDoLivro, SuspeitaDeEstrutura, Variante
from core.estrutura.replay import (_empurrar, ancorados, custo_da_troca,
                                   posicao_de_partida, _resolver, san_e_push)
from core.estrutura.tokens import (MAPAS, NAG_DE_LADO, Token, codigo_nag, codigo_nag_de_lado, inventario,
                                   lance_em_san, tokens)
from core.log import logger

log = logger(__name__)


# ----------------------------------------------------------------------
# A árvore de cada partida, pelo replay (M-13, M-20, M-21)
# ----------------------------------------------------------------------

#: A profundidade máxima de variante (a real é ≤ 3); além dela, `parcial`/`profundidade`.
PROFUNDIDADE_MAXIMA = 8
#: Quantos itens sem lance um parêntese aberto atravessa antes de se fechar por regra.
ITENS_DO_PARENTESE = 3
#: Quantos meios-lances da linha seguinte desempatam o número que casa na alternativa e na principal.
LANCES_DO_EMPATE = 8
#: Quantos meios-lances da primeira linha escolhem a raiz de uma partida (M-20 (d)).
MEIOS_LANCES_DA_RAIZ = 4
#: O ruído (M-21): mais de metade dos lances ancorados do item falhando, ou mais de 20 seguidos.
FALHAS_SEGUIDAS_DE_RUIDO = 20

#: Quantas casas o diagrama pode diferir da posição da linha corrente para a linha continuar
#: depois dele (uma peça mal lida no diagrama); mais que isso — a peça que anda muda duas casas —,
#: o diagrama é outra posição.
CASAS_DO_DIAGRAMA = 1

#: Os marcadores da hipótese (M-20 (e)): os condicionais abrem profundidade +1 sempre; os
#: temporais, só quando o lance ramifica. A hipótese fecha no fim da frase, num adversativo ou no
#: número que volta ao ponto onde ela abriu.
CONDICIONAIS = frozenset({"if", "could", "would", "instead", "se", "caso", "si", "wenn", "falls",
                          "statt", "anstatt", "em vez", "invece"})
TEMPORAIS = frozenset({"after", "após", "apos", "depois", "nach", "tras", "après", "dopo"})
ADVERSATIVOS = frozenset({"but", "mas", "aber", "pero", "mais", "ma", "however", "porém", "porem"})
#: A negação do lance corrente ("4.♔d5!, otherwise … after 4...♔f3"): o lance seguinte que o
#: continuaria responde a outro lance, que o texto não diz — fica sem posição até o fim da frase.
NEGATIVOS = frozenset({"otherwise", "senão", "senao", "sonst", "sinon", "altrimenti"})
#: Os NAG de lance ruim (`?`, `??`, `?!`): a alternativa marcada assim cede a principal à retomada.
_NAGS_RUINS = frozenset({2, 4, 6})
#: As palavras da prosa, e os condicionais de uma palavra e de várias ("em vez"), separados para o
#: teste por conjunto (o `_prosa` roda a cada intervalo entre tokens: L-16).
_RE_PALAVRA_DA_PROSA = re.compile(r"[^\W\d_]+")
_CONDICIONAIS_DE_UMA = frozenset(c for c in CONDICIONAIS if " " not in c)
_CONDICIONAIS_DE_VARIAS = tuple(tuple(c.split()) for c in CONDICIONAIS if " " in c)


def _tem_a_sequencia(palavras: list, sequencia: tuple) -> bool:
    n = len(sequencia)
    return any(tuple(palavras[i:i + n]) == sequencia for i in range(len(palavras) - n + 1))


#: O fim de um parágrafo que fecha a frase: pontuação final, ou um lance/NAG/resultado no fim (o
#: parágrafo de notação pura não deixa frase aberta).
_RE_FIM_DO_PARAGRAFO = re.compile(r"(?:[.!?;)]|[a-h][1-8]|[=+#⨀□∓±–]|[0O]-[0O])\W*$")

#: O item que começa em prosa: uma palavra antes do primeiro número ou lance.
_RE_PALAVRA = re.compile(r"[^\W\d_]{2,}")
#: O rótulo de ramo (M-13): `a)`, `A1)`, `W3a)`, com ao menos uma letra ou dígito, e não uma casa
#: (`e4)` é o fim de uma variante); no começo do item ou depois de `;`. O `)` seguido de pontuação
#: ("63). Instead of this…") fecha o parêntese que o item anterior abriu.
_RE_ROTULO = re.compile(r"(?:^|(?<=;))\s*\(?(?P<rotulo>(?![a-h][1-8]\))[A-Z]?\d*[a-z]?\d*)\)(?![.,;:])")
#: A omissão de lances entre dois números (M-20 (j)): reticências soltas, `…` ou `etc.`.
_RE_OMISSAO = re.compile(r"(?:^|\s)(?:\.\.\.|…|etc\.?)(?:\s|$)")
#: O fim de frase que fecha a hipótese. Os dois-pontos não fecham: eles apresentam a linha que
#: continua a hipótese ("instead, 3.♕d6+! draws: 3...♔c4 4.♕e6+").
_RE_FIM_DE_FRASE = re.compile(r"[.!?;](?:\s|$)")


@dataclass
class _No:
    """Um nó da árvore em construção: a posição **depois** do lance (a raiz: a de partida)."""

    board: Any
    lance: Optional[Lance] = None
    pai: Optional["_No"] = None
    filhos: list = field(default_factory=list)
    rotulo: str = ""
    rotulado: bool = False
    #: Criado dentro de hipótese, parêntese ou rótulo: a linha que o texto retoma fora deles, se
    #: vier depois, passa à frente dele e vira a principal (M-13, §4.6c (b)).
    secundario: bool = False
    #: O item em que o nó nasceu: a alternativa aberta num item anterior não se continua no empate.
    item: int = -1
    #: A frase do item em que o nó nasceu (o contador de fins de frase do item).
    frase: int = 0
    #: O lance fecha o item, sem lance nem prosa depois dele ("6.♘f3?!" sozinho no parágrafo): é o
    #: lance da partida, que o parágrafo seguinte comenta, e o NAG ruim não o faz ceder a principal.
    encerra_item: bool = False
    nags: list = field(default_factory=list)
    comentario: list = field(default_factory=list)
    #: O que o texto escreveu entre o `(` e o primeiro lance da variante que este nó abre: a prosa e
    #: os NAG (ME-09, M-41) — o começo da variante, e não o comentário do lance de antes.
    comentario_inicial: list = field(default_factory=list)
    nags_iniciais: list = field(default_factory=list)

    #: O `board_fen` do nó, calculado uma vez (a posição de um nó nunca muda): a busca do nó do
    #: diagrama e as janelas da ligação o pedem muitas vezes (L-16).
    _casas: str = ""

    def chave(self) -> tuple[int, str]:
        return self.board.fullmove_number, "w" if self.board.turn else "b"

    def casas(self) -> str:
        if not self._casas:
            self._casas = self.board.board_fen()
        return self._casas


@dataclass
class _Quadro:
    """Um nível da pilha: o nó corrente, a base de onde ele abriu e se a linha foi abandonada
    (M-20 (c)). `tipo` é `raiz`, `parentese` ou `hipotese`; `pendente` diz que o parêntese abriu
    e ainda não teve lance (o primeiro número decide o ponto do ramo)."""

    no: Optional[_No]
    tipo: str = "raiz"
    base: Optional[_No] = None
    pendente: bool = False
    abandonado: bool = False
    sem_posicao: bool = False
    itens_sem_lance: int = 0
    #: Algum lance jogou neste quadro: a hipótese cujo primeiro lance falhou fala de outra posição
    #: e não fecha pelo número (os lances dela, até o fim da frase, ficam abandonados).
    jogou: bool = False
    #: A prosa e os NAG entre o `(` e o primeiro lance (ME-09): vão ao nó que abre a variante.
    comentario_inicial: list = field(default_factory=list)
    nags_iniciais: list = field(default_factory=list)


@dataclass
class _Partida:
    raiz: _No
    ancoras: list
    estado: str = "integra"
    motivo: Optional[str] = None
    resultado: Optional[CampoDoCabecalho] = None
    idioma: str = "en"
    #: A prosa entre o delimitador (ou a figura que abriu a partida) e o primeiro lance (ME-09).
    comentario_inicial: list = field(default_factory=list)
    #: Onde a partida deixou de ser `integra` (ME-09, M-41): o trecho do texto e a linha principal
    #: até ali. O PGN leva a partida até esse ponto e o texto do livro dali em diante em comentário.
    parada: Optional[Ancora] = None
    caminho_da_parada: tuple = ()
    no_da_parada: Optional[_No] = None
    comentarios_na_parada: int = 0


@dataclass(frozen=True)
class ReplayDoLivro:
    """O que o replay devolve na ME-04a: as partidas, as suspeitas e as contagens dos baldes da
    §5 (a `EstruturaDoLivro`, com as marcas e as ligações, é da ME-04c)."""

    partidas: tuple[PartidaDoLivro, ...]
    suspeitas: tuple[SuspeitaDeEstrutura, ...]
    contagens: dict
    #: A proposta da M-21 por id de suspeita: a alternativa que os lances seguintes confirmam. O
    #: replay **não** segue sobre ela (a linha fica abandonada); quem a mostra é o editor ("talvez").
    propostas: dict = field(default_factory=dict)
    #: O percurso, quando pedido (o editor, para a posição do cursor): `(item, início do token,
    #: tabuleiro, lance que falhou ou "")`, na ordem do texto — a posição depois de cada lance, ao
    #: abrir e fechar um parêntese e ao abrir uma partida.
    percurso: tuple = ()
    #: As decisões que o relatório da M-73 mostra e sorteia: `(tipo, id da partida, âncora, texto)`,
    #: com `tipo` em `ramo` (cada `(` aberto), `hipotese`, `lema`, `empate`, `raiz`, `proposta` e
    #: `roque_inferido` — as **arriscadas** são todas menos `ramo`.
    decisoes: tuple = ()
    #: O balde de cada lance (§5): `(item, início, fim, balde)`, com `balde` em `nao_ancorado`,
    #: `sem_posicao`, `abandonado`, `tentado` (tentado e não jogado) e `jogado` — o que a régua de
    #: estrutura casa com os lances achados dela (L-04).
    baldes: tuple = ()
    #: Os nós que cada item criou: `{item: (profundidade mínima, id da partida)}` — de onde sai a
    #: marca de estrutura do parágrafo (ME-04c, §4.6c (b)).
    criados: dict = field(default_factory=dict)
    #: `{item: (palavras de prosa, lances ancorados)}` de cada item de texto percorrido.
    proporcoes: dict = field(default_factory=dict)
    #: A janela de cada figura (ME-05b, M-22), em dados simples — o que `ligacao.ligar` decide:
    #: `{item: {"achado", "na_partida", "ponto", "delimitado", "desfecho"}}`, as posições como
    #: `(board_fen, lado, partida, caminho, meio_lance)`.
    janelas: dict = field(default_factory=dict)
    #: O texto de cada item de notação, já tokenizado (a ligação não tokeniza de novo, L-16):
    #: `{item: (linha fora de parênteses, tem número, palavras de prosa antes do primeiro lance)}`.
    textos: dict = field(default_factory=dict)
    #: Os exercícios do livro e o par de cada um com a solução (ME-06, M-17).
    exercicios: tuple = ()


def rotulo_de_ramo(texto: str) -> str:
    """O rótulo de ramo no começo do item (`a)`, `A1)`, `W3a)`; M-13), ou "". A casa seguida de
    `)` (`e4)`) é o fim de uma variante, e o `)` sozinho é o fecho que caiu na linha seguinte."""
    m = _RE_ROTULO.match(texto)
    return m.group("rotulo") if m and m.group("rotulo") else ""


def _segue_na_serie(anterior: str, rotulo: str) -> bool:
    """`rotulo` é o seguinte de `anterior` na série: mesmo prefixo e o último caractere (letra ou
    número) um adiante (`a`→`b`, `2`→`3`, `A1`→`A2`, `9`→`10`)."""
    ma, mr = re.fullmatch(r"(.*?)(\d+|[A-Za-z])", anterior), re.fullmatch(r"(.*?)(\d+|[A-Za-z])", rotulo)
    if ma is None or mr is None or ma.group(1) != mr.group(1):
        return False
    a, r = ma.group(2), mr.group(2)
    if a.isdigit() and r.isdigit():
        return int(r) == int(a) + 1
    return not a.isdigit() and not r.isdigit() and ord(r) == ord(a) + 1


def _sha12(texto: str) -> str:
    import hashlib
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()[:12]


def _ancestrais(no: Optional[_No]):
    while no is not None:
        yield no
        no = no.pai


def _onde(no: _No) -> str:
    """Onde o nó está na árvore, para a fila: "linha principal" ou "variante de 14...Bd6" (o primeiro
    lance da variante mais funda que o contém)."""
    atual = no
    while atual.pai is not None:
        if atual.pai.filhos and atual.pai.filhos[0] is not atual and atual.lance is not None:
            antes = atual.pai.board
            numero = f"{antes.fullmove_number}{'.' if antes.turn else '...'}"
            return f"variante de {numero}{atual.lance.san}"
        atual = atual.pai
    return "linha principal"


def _evidencia(no: Optional[_No], lido: str, alternativas: Sequence[str] = ()) -> dict:
    """A evidência de xadrez de uma suspeita de lance (M-42): a posição antes dele, o lado, o número,
    o que se leu, as alternativas legais mais próximas e onde ele está na árvore."""
    if no is None:
        return {"lido": lido, "alternativas": list(alternativas)}
    board = no.board
    return {"fen_antes": board.fen(), "lado": "w" if board.turn else "b", "numero": board.fullmove_number,
            "lido": lido, "alternativas": list(alternativas), "caminho": list(_caminho(no)), "onde": _onde(no)}


#: A minúscula colada a um lance de figurina (M-71): o glifo da fonte de figurinas que nenhum mapa
#: traduziu ("♘f3f", "♗b5c") — o tokenizador perde o lance inteiro, e a fila o mostra.
_RE_GLIFO_SEM_MAPA = re.compile(r"(?<![\w])[♔♕♖♗♘♚♛♜♝♞]x?[a-h][1-8](?P<glifo>[a-z])(?![\w])")


def _proximo_numero(toks, k: int) -> Optional[int]:
    """O número do primeiro lance numerado depois do token `k`."""
    for token in toks[k + 1:]:
        if token.tipo in ("numero", "lance") and token.numero:
            return token.numero
        if token.tipo == "lance":
            return None
    return None


def _desvio(no: _No) -> bool:
    """O nó que cede a principal à retomada: aberto em prosa, hipótese, parêntese ou rótulo, ou
    marcado como lance ruim (`?`, `??`, `?!`) — "1...e3? is harmless …" e depois "1...♕f4+ 2.♔g1" —,
    salvo o lance ruim que fecha o item: é o da partida ("6.♘f3?!", e depois "6.f3 should have been
    preferred")."""
    return no.secundario or (not no.encerra_item and any(codigo_nag(x) in _NAGS_RUINS for x in no.nags))


def _casas_diferentes(a: Any, b: Any) -> int:
    """Quantas casas têm peça diferente nos dois tabuleiros."""
    return sum(1 for casa in range(64) if a.piece_at(casa) != b.piece_at(casa))


def _profundidade(no: _No) -> int:
    """Quantas vezes o caminho da raiz até o nó sai da linha principal (filho que não é o primeiro)."""
    n = 0
    while no.pai is not None:
        if no.pai.filhos and no.pai.filhos[0] is not no:
            n += 1
        no = no.pai
    return n


class _Arvore:
    """O percurso dos itens de um livro, item a item, com a pilha de quadros."""

    def __init__(self, idioma: str, mapa: Mapping[str, str], numero_sem_ponto: bool, modo: str):
        self.idioma = idioma
        self.mapa = mapa
        self.numero_sem_ponto = numero_sem_ponto
        self.modo = modo
        self.partidas: list[_Partida] = []
        self.partida: Optional[_Partida] = None
        self.pilha: list[_Quadro] = []
        self.delimitado = True
        self.diagrama: Optional[ItemDeDiagrama] = None
        self.diagrama_ancora: Optional[Ancora] = None
        self._linha_seguinte: list[str] = []
        self.propostas: dict[str, str] = {}
        self.percurso: Optional[list] = None
        self.decisoes: list = []
        self.baldes: list = []
        self._depois: list[str] = []
        self.item_atual = -1
        self.suspeitas: list[SuspeitaDeEstrutura] = []
        self.contagens: dict[str, int] = {}
        self.ultimo: Optional[_No] = None
        #: O item corrente começa em prosa ("Both 11...♖e1 …", "After 1...♕d2+"): o lance dele que
        #: abre nó na profundidade 0 é desvio, e a linha que um item de lance retoma passa à frente.
        self._em_prosa = False
        #: Os nós jogados no item corrente: a alternativa em que o item já jogou não perde o lance
        #: seguinte para o empate pela principal.
        self._nos_do_item: list[_No] = []
        self._negacao = False
        self._no_do_diagrama: Optional[_No] = None
        #: `{item: (palavras de prosa, lances ancorados)}`, contadas no percurso: o `misto` da marca
        #: de estrutura sai daqui sem tokenizar o item de novo (L-16).
        self.proporcoes: dict[int, tuple[int, int]] = {}
        self._palavras_no_item = 0
        #: A junção entre páginas do item corrente (M-19) e o pedido cortado no começo (M-44): a
        #: partida que a posição nova abre antes do primeiro delimitador atravessa a borda.
        self._juncoes: tuple = ()
        #: A ligação (ME-05b): a janela de cada figura, o desfecho da posição nova dela e os nós dos
        #: `(D)` desde a figura anterior.
        self.janelas: dict[int, dict] = {}
        self.textos: dict[int, tuple] = {}
        self.desfechos: dict[int, tuple] = {}
        self._nos_do_D: list = []
        self._partida_da_raiz: dict = {}
        self._movimentos_do_lance: dict = {}
        #: O lance resolvido por posição e texto, durante a árvore inteira (`replay._resolver`, L-16).
        self._resolvidos: dict = {}
        #: O par exercício ↔ solução (ME-06, M-17): a raiz de cada solução pareada pelo item onde a
        #: linha dela começa, e os itens que são rótulo de solução (delimitam a partida).
        self.raizes_de_exercicio: dict = {}
        self.rotulos_de_solucao: frozenset = frozenset()
        self.pareamento = None
        self._frase_aberta = False
        self._item_logico = -1
        self._frase = 0
        self._inicios_da_linha: list = []
        self._ultimo_lance: Optional[_No] = None
        self._diagrama_indice = -1
        self._cortado_no_comeco = False
        self._viu_delimitador = False
        self._partidas_no_delimitador = 0
        #: O rótulo do último ramo rotulado e o nó onde ele começou: "(b)" depois de "(a)" começa no
        #: mesmo ponto, quando o número cabe (a série de ramos de uma posição).
        self._serie_do_rotulo: Optional[tuple[str, Any, _No]] = None
        #: A linha em que o texto estava quando citou um lance que já existe ("The conclusion that
        #: 1...♔g7 won … After 4.g4!"): o número que avança depois do lema procura nela.
        self._antes_do_lema: Optional[_No] = None
        #: O lance em curso é o primeiro ancorado do item (a volta a outra partida só se procura nele).
        self._primeiro_do_item = False
        #: O item anterior termina em dois-pontos (anuncia o que vem).
        self._dois_pontos = False
        #: O último nó jogado na partida fora de parênteses — na principal ou numa hipótese (o
        #: `ultimo` volta ao quadro que fica quando a hipótese fecha).
        self._ultimo_jogado: Optional[_No] = None
        #: A prosa depois de um delimitador, até o lance seguinte (ME-09): a introdução da partida
        #: que vem, e não o comentário do último lance da partida de antes. `None` fora disso.
        self._prosa_solta: Optional[list] = None
        #: A âncora do item corrente (a parada da partida parcial, quando o motivo não traz trecho).
        self._ancora_do_item: Optional[Ancora] = None
        #: O último lance da partida que o resultado fechou: a prosa que vem antes do próximo
        #: delimitador o comenta (ME-09).
        self._depois_do_resultado: Optional[_No] = None
        #: Os parênteses abertos antes do primeiro lance da partida (ME-09).
        self._parenteses_soltos = 0
        #: O livro escreve as peças em figurina (o inventário, M-12): a letra colada a um lance é glifo
        #: sem mapa (M-71).
        self.figurina = False

    # ---------------------------------------------------------------- contagens e suspeitas
    def contar(self, balde: str, n: int = 1) -> None:
        self.contagens[balde] = self.contagens.get(balde, 0) + n

    def suspeitar(self, codigo: str, ancora: Ancora, lido: str, mensagem: str,
                  alternativas: tuple[str, ...] = (), motivo: str = "", evidencia: Optional[dict] = None) -> None:
        ident = _sha12("|".join((codigo, str(ancora.pagina), ancora.contexto, lido,
                                 alternativas[0] if alternativas else "")))
        self.suspeitas.append(SuspeitaDeEstrutura(ident, codigo, motivo, ancora, mensagem, alternativas,
                                                  dict(evidencia or {})))
        self.contar(codigo)

    # ---------------------------------------------------------------- partidas
    @property
    def quadro(self) -> Optional[_Quadro]:
        return self.pilha[-1] if self.pilha else None

    def fechar_partida(self) -> None:
        self.partida = None
        self.pilha = []
        self.ultimo = None
        self._ultimo_jogado = None
        self._serie_do_rotulo = None
        self._antes_do_lema = None

    def decidir(self, tipo: str, ancora: Ancora, texto: str) -> None:
        self.decisoes.append((tipo, self.partida, ancora, texto))

    def passo(self, inicio: int, board: Any, erro: str = "") -> None:
        if self.percurso is not None and board is not None:
            self.percurso.append((self.item_atual, inicio, board, erro))

    def abrir_partida(self, board: Any, ancora: Ancora) -> None:
        self.passo(-1, board)
        self.partida = _Partida(_No(board), [ancora], idioma=self.idioma)
        if self._prosa_solta:
            self.partida.comentario_inicial.extend(self._prosa_solta)
        self._prosa_solta = None
        self._depois_do_resultado = None
        self.partidas.append(self.partida)
        self.pilha = [_Quadro(self.partida.raiz)]
        self.ultimo = None
        self._ultimo_jogado = None
        self._ultimo_lance = None
        self._nos_do_D = []
        self._serie_do_rotulo = None
        self._antes_do_lema = None
        self.delimitado = False

    def parcial(self, motivo: str, ancora: Optional[Ancora] = None) -> None:
        if self.partida is not None and self.partida.estado == "integra":
            self.partida.estado, self.partida.motivo = "parcial", motivo
            if motivo != "fora_do_intervalo":
                # A parada (ME-09): o trecho e a linha principal até ali — o PGN para nela.
                self.partida.parada = ancora or self._ancora_do_item
                caminho, no = [], self.partida.raiz
                while no.filhos:
                    no = no.filhos[0]
                    caminho.append(no.lance.san)
                self.partida.caminho_da_parada = tuple(caminho)
                # O comentário do último lance até a parada: a prosa que vem depois é do texto que segue.
                self.partida.no_da_parada, self.partida.comentarios_na_parada = no, len(no.comentario)

    def delimitar(self) -> None:
        """Título, cabeçalho, resultado, número de exercício: a pilha zera e o próximo `1.` abre
        partida (M-20 (d), (g)). O título não fecha a partida: só o `1.` que vier depois."""
        self._frase_aberta = False
        self._serie_do_rotulo = None
        if self.partida is not None and self.pilha:
            self.pilha = self.pilha[:1]
        self.delimitado = True
        self._viu_delimitador = True
        self._partidas_no_delimitador = len(self.partidas)
        self._prosa_solta = []
        self._depois_do_resultado = None
        self._parenteses_soltos = 0

    def _trecho(self, ancora: Ancora, texto: str, inicio: int, fim: int) -> Ancora:
        """A âncora de um trecho do item (o lance, o parêntese, o resultado): a página pela junção
        entre páginas (M-19) e o contexto local, que uma edição longe dele não muda (M-44)."""
        return Ancora(pagina_do_trecho(ancora.pagina, texto, self._juncoes, inicio), ancora.item, inicio, fim,
                      contexto_local(texto, inicio, fim))

    # ---------------------------------------------------------------- itens
    def item_de_diagrama(self, item: ItemDeDiagrama, ancora: Ancora) -> None:
        self.diagrama, self.diagrama_ancora = item, ancora
        # A janela da ligação (ME-05b, M-22): onde o texto estava quando a figura apareceu — o ponto,
        # as variantes abertas e os nós dos `(D)` da partida (todos: a figura sem `(D)` não consome os
        # das seguintes, e eles só ligam por igualdade das 64 casas).
        self._diagrama_indice = self.item_atual
        ponto = self.pilha[-1].no if self.pilha else None
        if ponto is None or (self.pilha and self.pilha[0].abandonado and len(self.pilha) == 1):
            ponto = self._ultimo_jogado or ponto
        self.janelas[self.item_atual] = {
            "partida": self.partida, "ponto": ponto, "ultimo_lance": self._ultimo_lance,
            "casas": str(item.fen or "").split(" ")[0],
            "abertos": [q.no for q in self.pilha[1:] if q.no is not None],
            "D": list(self._nos_do_D), "delimitado": self.delimitado}

    def item_de_titulo(self, item: ItemDeTitulo, ancora: Ancora, indice: int) -> None:
        self.delimitar()
        texto = item.texto or ""
        if any(t.tipo == "lance" for t in tokens(texto, mapa=self.mapa)):
            # O título com lance ancorado ("A) 6...e5"): rótulo mais os lances, buscados por
            # (número, lado) no tronco da partida corrente (M-20 (g)).
            self.item_de_texto(texto, ancora, indice, no_tronco=True)

    def item_de_texto(self, texto: str, ancora: Ancora, indice: int, *, estilo: str = "",
                      no_tronco: bool = False, toks=None, sim=None) -> None:
        if estilo == "tabela":
            return                                  # a tabela de teoria não entra no replay (M-20 (h))
        self.item_atual = indice
        self._ancora_do_item = ancora
        if self.figurina:
            self._glifos_sem_mapa(texto, ancora)
        if indice in self.rotulos_de_solucao:
            self.delimitar()                        # o rótulo da solução pareada delimita (M-17)
        rotulos = list(_RE_ROTULO.finditer(texto))
        fechos_do_rotulo = {m.end() - 1 for m in rotulos if m.group("rotulo")}
        comeco_do_rotulo = {m.end() - 1: m.start("rotulo") for m in rotulos if m.group("rotulo")}
        # O rótulo entre parênteses ("(2) 9...gxh4", "(d) 2.♔g2!") não abre variante.
        aberturas_do_rotulo = {m.start("rotulo") - 1 for m in rotulos
                               if m.group("rotulo") and texto[m.start("rotulo") - 1:m.start("rotulo")] == "("}
        if toks is None:
            toks = tokens(texto, mapa=self.mapa, numero_sem_ponto=self.numero_sem_ponto)
            sim = _sem_planos(texto, toks, ancorados(texto, toks))
        notacao = any(s for s in sim)
        descritivas = sum(1 for t in toks if t.tipo == "descritiva")
        if descritivas >= 2 and descritivas > sum(1 for s in sim if s):
            self._descritiva(ancora, toks, sim)
            return
        if not notacao and self.partida is not None:
            for quadro in self.pilha:
                if quadro.tipo == "parentese":
                    quadro.itens_sem_lance += 1
            self._fechar_parenteses_velhos(ancora)
        # O cabeçalho "Nome – Nome" no começo do item, em profundidade 0, delimita (M-20 (g)); o "Game
        # 12" sozinho no parágrafo também, por padrão próprio (M-16; no OCR o título não se detecta).
        if (RE_CABECALHO.match(texto) or RE_PARTIDA_NUMERADA.match(texto)) and len(self.pilha) <= 1:
            self.delimitar()
            return
        rotulo = rotulo_de_ramo(texto)
        if rotulo.isdigit() and not self._tem_candidata(toks, sim):
            # `2)` cujo lance não tem candidata na partida corrente é número de exercício, e não
            # ramo: delimita, e o `1.` dele abre a partida do exercício (M-13).
            self.delimitar()
            rotulo = ""
        primeiro = next((t.inicio for t, s in zip(toks, sim)
                         if t.tipo == "numero" or (t.tipo == "lance" and s)), len(texto))
        self._em_prosa = bool(_RE_PALAVRA.search(_RE_ROTULO.sub("", texto[:primeiro], count=1)))
        # O parágrafo que continua a frase do anterior (a camada partiu a frase: "… the position is
        # now" / "drawn: 4...♔d5 5.♔d3") é, para as regras do item, o mesmo parágrafo.
        if not self._frase_aberta:
            # O parágrafo anterior fechou a frase: a hipótese dele ("If White had played 4.♔e3, the
            # reply would have been 4...♔h5!") não engole o parágrafo seguinte ("5.♖g1 ♖b4").
            # Só a hipótese que jogou: a que falhou no primeiro lance (outra posição) e a da negação
            # ("otherwise …") seguem barrando a prosa. O que termina em dois-pontos anuncia o que vem
            # ("after 1...♔g7!?:" e os ramos "(a)").
            topo = self.pilha[-1] if self.pilha else None
            if len(self.pilha) > 1 and topo.tipo == "hipotese" and topo.jogou and not self._dois_pontos:
                self._fechar_hipoteses()
            self._item_logico = indice
            self._nos_do_item = []
            self._frase = 0
        self._frase_aberta = bool(texto.strip()) and not _RE_FIM_DO_PARAGRAFO.search(texto)
        self._dois_pontos = texto.rstrip().endswith(":")
        self._negacao = False
        if not self._em_prosa and notacao:
            # O item que começa no lance retoma a linha: a hipótese que falhou no primeiro lance
            # (outra posição) não o engole.
            while len(self.pilha) > 1 and self.pilha[-1].tipo == "hipotese" \
                    and self.pilha[-1].abandonado and not self.pilha[-1].jogou:
                self.pilha.pop()
        falhas = seguidas = jogados_no_item = ancorados_no_item = 0
        self._palavras_no_item = 0
        numero_pendente: Optional[tuple[int, str]] = None
        fim_do_numero = 0
        cursor = 0
        hipotese_pendente = temporal_pendente = False
        suspeitas_antes = len(self.suspeitas)
        # Os índices dos lances ancorados, uma vez por item: os seguintes de cada lance (a proposta
        # do lance ilegal, M-21) saem deles, e não de uma varredura do resto do item a cada lance (L-16).
        lances_ancorados = [k for k, t in enumerate(toks) if t.tipo == "lance" and sim[k]]
        ultimo_lance_k = lances_ancorados[-1] if lances_ancorados else -1
        for k, token in enumerate(toks):
            if token.tipo in ("colocacao", "lance_quebrado", "descritiva") or (token.tipo == "lance" and not sim[k]):
                # O que não anda na partida fica no texto, e o texto vai ao comentário (M-50).
                if token.tipo == "lance":
                    self.contar("nao_ancorado")
                    self.baldes.append((self.item_atual, token.inicio, token.fim, "nao_ancorado"))
                continue
            prosa = texto[cursor:token.inicio]
            # O rótulo do ramo ("a)", "(b)") não é comentário: ele vai ao começo da variante (ME-09).
            guardar = None
            if token.tipo == "fecha" and token.inicio in comeco_do_rotulo:
                guardar = texto[cursor:max(cursor, comeco_do_rotulo[token.inicio])]
            cursor = token.fim
            hipotese_pendente, temporal_pendente = self._prosa(prosa, hipotese_pendente, temporal_pendente,
                                                               guardar=guardar)
            if token.tipo == "abre":
                if token.inicio in aberturas_do_rotulo:
                    continue
                if notacao and (self.partida is None or (self.delimitado and _proximo_numero(toks, k) == 1)):
                    # O parêntese antes do primeiro lance da partida ("(1.d4 d5) 1.e4 e5"): a linha
                    # dentro dele é desvio, e o lance que o texto retoma é a principal (ME-09).
                    self._parenteses_soltos += 1
                    continue
                if notacao:
                    self._abre()
                    if self.partida is not None:
                        self.decidir("ramo", self._trecho(ancora, texto, token.inicio, token.fim),
                                     texto[token.inicio:token.inicio + 60])
                    atual = self.pilha[-1].no if self.pilha else None
                    self.passo(token.inicio, atual.pai.board if atual is not None and atual.pai else
                               (atual.board if atual is not None else None))
                continue
            if token.tipo == "fecha":
                if token.inicio in fechos_do_rotulo:
                    continue                        # o `)` do rótulo de ramo não fecha nada
                if self._parenteses_soltos and not (len(self.pilha) > 1 and self.pilha[-1].tipo == "parentese"):
                    self._parenteses_soltos -= 1
                    continue
                self._fecha()
                # "1...h5 (otherwise g3-g4 …) 2.♔g2": a negação de dentro do parêntese fica nele.
                self._negacao = False
                if self.pilha and self.pilha[-1].no is not None:
                    self.passo(token.inicio, self.pilha[-1].no.board)
                continue
            if token.tipo == "numero":
                numero_pendente = (token.numero, token.lado) if token.numero else None
                fim_do_numero = token.fim
                if _RE_OMISSAO.search(prosa) and self.partida is not None and self.ultimo is not None:
                    # `1.e4 e5 … 9.h3`: lances omitidos (M-20 (j))
                    self._lacuna(self._trecho(ancora, texto, token.inicio, token.fim))
                continue
            if token.tipo == "resultado":
                self._resultado(token, texto, toks, k, ancora, ultimo_lance_k)
                continue
            if token.tipo == "nag":
                self._nag(token.texto)
                continue
            if token.tipo == "diagrama":
                # O `(D)` diz que a figura é a posição deste ponto (M-22, a janela da ligação); no PGN,
                # o `$220` (ME-09).
                if self.partida is not None and self.ultimo is not None:
                    self._nos_do_D.append(self.ultimo)
                    self.ultimo.nags.append(token.texto)
                continue
            if token.tipo != "lance":
                continue
            ancorados_no_item += 1
            self._primeiro_do_item = ancorados_no_item == 1
            seguinte = bisect.bisect_right(lances_ancorados, k)
            self._depois = [toks[j].texto for j in lances_ancorados[seguinte:seguinte + LANCES_DA_PROPOSTA]]
            if token.numero:
                numero = (token.numero, token.lado)
            elif numero_pendente is not None and not texto[fim_do_numero:token.inicio].strip():
                numero = numero_pendente            # o número sem ponto, que sai à parte (`1 ♖e1`)
            else:
                numero = None
            numero_pendente = None
            lance_ancora = self._trecho(ancora, texto, token.inicio, token.fim)
            resultado = self._lance(token, numero, lance_ancora, rotulo, hipotese_pendente,
                                    temporal_pendente, no_tronco)
            self.baldes.append((self.item_atual, token.inicio, token.fim,
                                {"falhou": "tentado"}.get(resultado, resultado)))
            rotulo = ""
            hipotese_pendente = temporal_pendente = False
            if resultado == "jogado" and k == ultimo_lance_k and self.ultimo is not None \
                    and self.ultimo.item == self._item_logico and all(t.tipo == "nag" for t in toks[k + 1:]) \
                    and not _RE_PALAVRA.search(texto[token.fim:]):
                self.ultimo.encerra_item = True
            if resultado == "jogado":
                jogados_no_item += 1
                seguidas = 0
            elif resultado == "falhou":
                falhas += 1
                seguidas += 1
        self._prosa(texto[cursor:], False, False)
        self.proporcoes[indice] = (self._palavras_no_item, ancorados_no_item)
        # O ruído (M-21): uma suspeita só para o item, e nenhuma proposta.
        if ancorados_no_item and (falhas * 2 > ancorados_no_item or seguidas > FALHAS_SEGUIDAS_DE_RUIDO) \
                and falhas >= 3:
            for suspeita in self.suspeitas[suspeitas_antes:]:
                self.contagens[suspeita.codigo] -= 1
            del self.suspeitas[suspeitas_antes:]
            self.parcial("ruido", ancora)
            self.suspeitar("partida_parcial", ancora, texto[:30], "o item é ruído: nenhuma proposta",
                           motivo="ruido")

    def _tem_candidata(self, toks, sim) -> bool:
        """O primeiro lance numerado do item tem onde jogar na partida corrente?"""
        if self.partida is None or not self.pilha or self.pilha[-1].no is None:
            return False
        for t, s in zip(toks, sim):
            if t.tipo == "lance" and s and t.numero:
                alvo = (t.numero, t.lado)
                return any(no.chave() == alvo for no in _ancestrais(self.pilha[-1].no))
        return False

    def _descritiva(self, ancora: Ancora, toks, sim) -> None:
        """O item em notação descritiva (`1.P-K4 P-K4 2.N-KB3`): a partida fica `descritiva`, fora do
        replay e sem nenhum `lance_ilegal` (M-12, L-12); o lance algébrico solto nele não joga."""
        import chess

        if self.partida is None or self.delimitado:
            self.abrir_partida(chess.Board(), ancora)
        elif ancora not in self.partida.ancoras:
            self.partida.ancoras.append(ancora)
        if not self.partida.raiz.filhos:
            self.partida.estado, self.partida.motivo = "descritiva", None
        for t, s in zip(toks, sim):
            if t.tipo == "lance":
                self.contar("nao_ancorado" if not s else "sem_posicao")
                self.baldes.append((self.item_atual, t.inicio, t.fim, "nao_ancorado" if not s else "sem_posicao"))

    # ---------------------------------------------------------------- a prosa entre os tokens
    def _prosa(self, prosa: str, hipotese: bool, temporal: bool,
               guardar: Optional[str] = None) -> tuple[bool, bool]:
        """Os marcadores na prosa entre dois tokens: abre a hipótese pendente, ou a fecha no fim
        da frase e no adversativo (M-20 (e)). A prosa vai ao comentário do último nó."""
        if not prosa.strip():
            return hipotese, temporal
        palavras = _RE_PALAVRA_DA_PROSA.findall(prosa.lower())
        self._palavras_no_item += len(palavras)
        conjunto = set(palavras)
        if _RE_FIM_DE_FRASE.search(prosa) or not ADVERSATIVOS.isdisjoint(conjunto):
            self._fechar_hipoteses()
            hipotese = temporal = self._negacao = False
            if _RE_FIM_DE_FRASE.search(prosa):
                self._frase += 1                    # uma frase nova no item
        if not NEGATIVOS.isdisjoint(conjunto):
            self._negacao = True
        if not _CONDICIONAIS_DE_UMA.isdisjoint(conjunto) or any(
                _tem_a_sequencia(palavras, c) for c in _CONDICIONAIS_DE_VARIAS if c[0] in conjunto):
            hipotese = True
        elif not TEMPORAIS.isdisjoint(conjunto):
            temporal = True
        guardado = (prosa if guardar is None else guardar).strip()
        if guardado and guardado != "(":
            self._guardar_prosa(guardado)
        return hipotese, temporal

    def _glifos_sem_mapa(self, texto: str, ancora: Ancora) -> None:
        """M-71: num livro de figurinas, a minúscula colada a um lance é um glifo que o mapa da fonte
        não traduziu; o lance some do replay, e a suspeita o diz."""
        for m in _RE_GLIFO_SEM_MAPA.finditer(texto):
            trecho = self._trecho(ancora, texto, m.start(), m.end())
            self.suspeitar("glifo_de_figurina_sem_mapa", trecho, m.group(0),
                           f"«{m.group('glifo')}» colado a {m.group(0)[:-1]} parece um glifo da fonte de figurinas "
                           "que o leitor não traduziu: o lance ficou fora da partida",
                           evidencia={"lido": m.group(0)})

    def _guardar_prosa(self, texto: str) -> None:
        """O lugar da prosa (ME-09): depois de um delimitador, a introdução da partida que vem; entre
        o `(` e o primeiro lance, o começo da variante; senão o comentário do último lance, ou o começo
        da partida que ainda não tem lance."""
        topo = self.pilha[-1] if self.pilha else None
        if self._prosa_solta is not None:
            self._prosa_solta.append(texto)
        elif self.partida is None:
            if self._depois_do_resultado is not None:
                self._depois_do_resultado.comentario.append(texto)
            return
        elif topo is not None and topo.tipo == "parentese" and topo.pendente:
            topo.comentario_inicial.append(texto)
        elif self.ultimo is not None:
            self.ultimo.comentario.append(texto)
        elif not self.partida.raiz.filhos:
            self.partida.comentario_inicial.append(texto)

    def _nag(self, simbolo: str) -> None:
        """O NAG vai ao último lance; entre o `(` e o primeiro lance, ao começo da variante; antes do
        primeiro lance da partida, ao comentário inicial dela (ME-09, M-41: o python-chess o grudaria
        no lance anterior)."""
        if self._prosa_solta is not None:
            self._prosa_solta.append(simbolo)       # depois do delimitador: o começo da partida que vem
            return
        if self.partida is None:
            return
        topo = self.pilha[-1] if self.pilha else None
        if topo is not None and topo.tipo == "parentese" and topo.pendente:
            topo.nags_iniciais.append(simbolo)
        elif self.ultimo is not None:
            self.ultimo.nags.append(simbolo)
        elif not self.partida.raiz.filhos:
            self.partida.comentario_inicial.append(simbolo)

    def _devolver_comeco(self, quadro: "_Quadro") -> None:
        """A variante que fecha sem lance devolve o começo guardado ao comentário de onde estava."""
        if not (quadro.comentario_inicial or quadro.nags_iniciais):
            return
        resto = [*quadro.nags_iniciais, *quadro.comentario_inicial]
        quadro.comentario_inicial, quadro.nags_iniciais = [], []
        if self.ultimo is not None:
            self.ultimo.comentario.extend(resto)
        elif self.partida is not None and not self.partida.raiz.filhos:
            self.partida.comentario_inicial.extend(resto)

    def _fechar_hipoteses(self) -> None:
        while self.pilha and self.pilha[-1].tipo == "hipotese":
            self.pilha.pop()
        if self.pilha and self.pilha[-1].no is not None:
            self.ultimo = self.pilha[-1].no

    # ---------------------------------------------------------------- parênteses
    def _abre(self) -> None:
        if self.partida is None or not self.pilha:
            return
        if len(self.pilha) > PROFUNDIDADE_MAXIMA:
            self.parcial("profundidade")
        atual = self.pilha[-1]
        # O parêntese dentro da hipótese que falhou no primeiro lance é da mesma outra posição.
        fora = atual.tipo == "hipotese" and atual.abandonado and not atual.jogou
        self.pilha.append(_Quadro(atual.no, "parentese", base=atual.no, pendente=True,
                                  abandonado=atual.abandonado, sem_posicao=atual.sem_posicao or fora))

    def _fecha(self) -> None:
        self._fechar_hipoteses()
        if len(self.pilha) > 1 and self.pilha[-1].tipo == "parentese":
            fechado = self.pilha.pop()
            if self.pilha[-1].no is not None:
                self.ultimo = self.pilha[-1].no
            self._devolver_comeco(fechado)

    def _fechar_parenteses_velhos(self, ancora: Ancora) -> None:
        """O parêntese aberto há mais de `ITENS_DO_PARENTESE` itens sem lance se fecha por regra:
        um `)` perdido pelo OCR, ou um `(` de prosa (M-20 (g))."""
        while len(self.pilha) > 1 and self.pilha[-1].tipo == "parentese" \
                and self.pilha[-1].itens_sem_lance > ITENS_DO_PARENTESE:
            self._devolver_comeco(self.pilha.pop())
            self.parcial("parentese_sem_par")
            self.suspeitar("partida_parcial", ancora, "(", "parêntese sem par: fechado por regra",
                           motivo="parentese_sem_par")

    # ---------------------------------------------------------------- resultado e lacuna
    def _resultado(self, token: Token, texto: str, toks, k: int, ancora: Ancora, ultimo_lance_k: int) -> None:
        if self.partida is None:
            self.delimitado = True
            return
        if len(self.pilha) > 1:
            if self.ultimo is not None:
                self.ultimo.comentario.append(token.texto)   # a fonte da variante (M-20 (g))
            return
        if k > ultimo_lance_k:
            # O resultado no fim do item, em profundidade 0, fecha a partida.
            self.partida.resultado = CampoDoCabecalho(token.texto, self._trecho(ancora, texto, token.inicio,
                                                                                token.fim))
            self._conferir_resultado(token.texto, ancora)
            fechada = self.ultimo
            self.fechar_partida()
            self.delimitado = True
            self._viu_delimitador = True
            # A prosa depois do resultado ainda comenta o fim da partida, até o próximo delimitador.
            self._depois_do_resultado = fechada

    def _conferir_resultado(self, resultado: str, ancora: Ancora) -> None:
        if self.ultimo is None:
            return
        desfecho = self.ultimo.board.outcome()
        if desfecho is None:
            return
        esperado = desfecho.result()
        lido = resultado.replace("½", "1/2").replace("–", "-").replace("—", "-")
        if lido in ("1-0", "0-1", "1/2-1/2") and lido != esperado:
            self.suspeitar("resultado_contradiz_posicao", ancora, resultado,
                           f"o resultado {resultado} contradiz a posição ({esperado})")

    def _lacuna(self, ancora: Optional[Ancora] = None) -> None:
        """Lances omitidos (M-20 (j)): a partida fica `parcial`/`lacuna`, e os lances seguintes vão a
        `sem_posicao` até a próxima posição nova."""
        self.parcial("lacuna", ancora)
        if self.pilha:
            self.pilha[-1].sem_posicao = True

    # ---------------------------------------------------------------- o lance
    def _lance(self, token: Token, numero, ancora: Ancora, rotulo: str, hipotese: bool,
               temporal: bool, no_tronco: bool) -> str:
        self.contar("lances_achados")
        self._movimentos_do_lance = {}
        n, lado = numero if numero else (None, "")
        # O `1.` só abre partida depois de um delimitador (M-20 (d)); a raiz é escolhida aqui.
        if n == 1 and (self.partida is None or self.delimitado) and not no_tronco:
            if not self._abrir_pela_raiz(token, lado, ancora):
                self.contar("sem_posicao")
                return "sem_posicao"
        elif n is not None and self.diagrama is not None and self._posicao_nova(token, n, lado, ancora):
            pass
        if self.partida is None or not self.pilha:
            self.contar("sem_posicao")
            return "sem_posicao"
        quadro = self.pilha[-1]
        negacao, self._negacao = self._negacao, False
        if negacao and n is not None and quadro.no is not None and not quadro.sem_posicao \
                and quadro.no.chave() == (n, lado or quadro.no.chave()[1]):
            # "4.♔d5!, otherwise … after 4...♔f3": o lance continuaria o que o texto acabou de
            # negar; responde a um lance que o texto não diz — sem posição até o fim da frase.
            self.pilha.append(_Quadro(quadro.no, "hipotese", base=quadro.no, sem_posicao=True))
            self.decidir("hipotese", ancora, token.texto)
            quadro = self.pilha[-1]
        if quadro.sem_posicao:
            self.contar("sem_posicao")
            return "sem_posicao"
        if hipotese and quadro.no is not None:
            # A hipótese abre profundidade +1 a partir do nó corrente (M-20 (e)).
            self.pilha.append(_Quadro(quadro.no, "hipotese", base=quadro.no, pendente=False))
            quadro = self.pilha[-1]
            self.decidir("hipotese", ancora, token.texto)
        no_do_diagrama, self._no_do_diagrama = self._no_do_diagrama, None
        if no_do_diagrama is not None:
            # O diagrama diz onde o texto está: a linha que chega à posição dele, com o número do
            # lance, vence o número que volta e o empate pela principal (M-20 (f)).
            self.pilha = self.pilha[:1]
            quadro = self.pilha[0]
            quadro.no, quadro.abandonado = no_do_diagrama, False
            base = no_do_diagrama
        elif (da_serie := self._base_da_serie(rotulo, n, lado, no_tronco)) is not None:
            # "(b) 2.♔f1?" depois de "(a) 2.f3?": o ramo seguinte da série é irmão do anterior, ainda
            # que a linha principal também tenha o número.
            # A profundidade 0 vai ao ponto da série, como no nó do diagrama: o ramo dura até o
            # próximo rótulo ou número que volte, e não fecha no fim da frase.
            self.pilha = self.pilha[:1]
            quadro = self.pilha[0]
            quadro.no, quadro.abandonado = da_serie, False
            base = da_serie
            self.decidir("serie", ancora, token.texto)
        else:
            base = self._base(quadro, n, lado, no_tronco)
        quadro = self.pilha[-1]                     # o `_base` pode ter fechado uma hipótese
        if no_tronco and (base is None or isinstance(self._movimento(base.board, token), str)):
            # O título com lance que não casa com o tronco é só título: não acusa nada nem
            # abandona a linha de fora (o capítulo "4.f3" de um livro de aberturas).
            self.contar("sem_posicao")
            return "sem_posicao"
        if base is not None and n is not None and len(self.pilha) == 1 and not no_tronco \
                and no_do_diagrama is None and not rotulo:   # o ramo rotulado é do ponto do rótulo
            base = self._empate_pela_principal(base, token, (n, lado or ("w" if base.board.turn else "b")),
                                               ancora)
        if n is not None and len(self.pilha) == 1 and not no_tronco and (
                base is None or (no_do_diagrama is None and self._primeiro_do_item
                                 and len(self.partidas) - self._partidas_no_delimitador > 1
                                 and self._alcance(base, token) < 2)):
            # Sem base, ou com a base onde o lance seguinte não anda ("4...♖a5 5.♘e6!" depois do
            # diagrama de "4.♘h3?", que abriu outra partida): a partida anterior onde a linha anda.
            anterior = self._na_partida_anterior(token, (n, lado or ("w" if quadro.no is None or quadro.no.board.turn
                                                                     else "b")))
            if anterior is not None and anterior[0] is not self.partida:
                # O texto voltou a uma partida aberta depois do último delimitador ("And now, for the
                # solution. 1.♘a1!!", depois do diagrama de uma variante que abriu outra partida).
                partida, base = anterior
                self.partida = partida
                self.pilha = [_Quadro(base)]
                quadro = self.pilha[0]
                self._ultimo_jogado = base
                self.decidir("volta", ancora, token.texto)
        if base is None:
            if not quadro.abandonado:
                self._sem_base(token, n, lado, ancora, quadro)
            self.contar("abandonado")
            return "abandonado"
        comeco = None
        if quadro.tipo == "parentese" and quadro.pendente and (quadro.comentario_inicial or quadro.nags_iniciais):
            comeco = (quadro.comentario_inicial, quadro.nags_iniciais)
            quadro.comentario_inicial, quadro.nags_iniciais = [], []
        quadro.pendente = False
        quadro.abandonado = False
        if temporal and base.filhos and base is not quadro.no:
            self.pilha.append(_Quadro(base, "hipotese", base=base))
            quadro = self.pilha[-1]
            self.decidir("hipotese", ancora, token.texto)
        self.contar("tentado")
        movimento = self._movimento(base.board, token)
        if isinstance(movimento, str):
            self._ilegal(token, base, ancora, movimento)
            if len(self.pilha) == 1 and not no_tronco:
                # O lance da linha principal que não joga: a partida deixa de ser íntegra ali (ME-09,
                # M-41 — o PGN para nele, com o texto do livro dali em diante).
                self.parcial("dessincronia", ancora)
            self.passo(token.inicio, base.board, token.texto)
            quadro.abandonado = True
            quadro.no = base if quadro.no is None else quadro.no
            return "falhou"
        # O SAN sai do lance jogado na cópia (L-16): o `san()` empurrava e desempilhava o lance, e o
        # nó novo o empurrava de novo.
        novo = base.board.copy(stack=False)
        san = san_e_push(novo, movimento)
        existente = next((f for f in base.filhos if f.lance is not None and f.lance.san == san), None)
        secundario = bool(rotulo) or len(self.pilha) > 1 or self._em_prosa or self._parenteses_soltos > 0
        if existente is not None:
            no = existente                          # referência: o lance igual a um nó que já existe
            if base is not quadro.no:
                self.decidir("lema", ancora, san)
                if self._ultimo_jogado is not None and any(existente is a for a in _ancestrais(self._ultimo_jogado)):
                    self._antes_do_lema = self._ultimo_jogado
            if existente.secundario and not secundario:
                # O item de lance retoma o desvio que a prosa abriu: ele passa a ser a linha.
                existente.secundario = False
                antes = base.filhos[:base.filhos.index(existente)]
                if antes and all(_desvio(f) for f in antes):
                    base.filhos.remove(existente)
                    base.filhos.insert(0, existente)
        else:
            self._antes_do_lema = None
            lance = Lance(token.texto, san, n, lado or ("w" if base.board.turn else "b"), ancora)
            no = _No(novo, lance, base, rotulo=rotulo, rotulado=bool(rotulo), secundario=secundario,
                     item=self._item_logico, frase=self._frase)
            if base.filhos and all(_desvio(f) for f in base.filhos) and not secundario:
                base.filhos.insert(0, no)           # a retomada é a principal (M-13, §4.6c (b))
            else:
                base.filhos.append(no)
        quadro.jogou = True
        if self._prosa_solta:
            # O lance continua a partida depois do delimitador: a prosa dele comenta o lance de antes.
            (base.comentario if base.lance is not None else self.partida.comentario_inicial).extend(self._prosa_solta)
        self._prosa_solta = None
        if comeco is not None:
            if base.filhos and base.filhos[0] is no:
                # O primeiro lance do parêntese é o da linha (a referência a um nó que já existe): o
                # começo comenta o lance de antes.
                destino = base.comentario if base.lance is not None else self.partida.comentario_inicial
                destino.extend([*comeco[1], *comeco[0]])
            else:
                no.comentario_inicial.extend(comeco[0])
                no.nags_iniciais.extend(comeco[1])
        if rotulo and not no_tronco:
            self._serie_do_rotulo = (rotulo, self.partida, base)
        self._nos_do_item.append(no)
        self._ultimo_lance = no                     # em ordem de texto, também no parêntese (a janela)
        if all(q.tipo != "parentese" for q in self.pilha):
            self._ultimo_jogado = no                # a variante fechada não recebe a principal
        self._conferir_xeque(token, no, ancora)
        quadro.no = no
        self.ultimo = no
        self.contar("jogado_lido")
        self.passo(token.inicio, no.board)
        return "jogado"

    def _base_da_serie(self, rotulo: str, n: Optional[int], lado: str, no_tronco: bool) -> Optional[_No]:
        """O ponto do ramo anterior da série, quando este rótulo o segue ("(a)" → "(b)", "2" → "3") na
        mesma partida e o número do lance cabe nele; senão nada."""
        if not rotulo or no_tronco or n is None or self._serie_do_rotulo is None:
            return None
        anterior, partida, base = self._serie_do_rotulo
        if partida is not self.partida or not _segue_na_serie(anterior, rotulo):
            return None
        return base if base.chave() == (n, lado or base.chave()[1]) else None

    def _base(self, quadro: _Quadro, n: Optional[int], lado: str, no_tronco: bool) -> Optional[_No]:
        """A posição onde o lance se joga: a corrente, se o número a confirma; a do número que
        retrocede, entre os ancestrais do quadro (M-20 (b), (c)); no parêntese recém-aberto sem
        número, a de antes do último lance."""
        atual = quadro.no
        if atual is None:
            return None
        if no_tronco and n is not None:
            no = self.partida.raiz
            while True:
                if no.chave() == (n, lado or no.chave()[1]):
                    return no
                if not no.filhos:
                    return None
                no = no.filhos[0]
        if n is None:
            if quadro.abandonado:
                return None
            if quadro.pendente:
                return atual.pai if atual.pai is not None else atual
            return atual
        alvo = (n, lado or ("w" if atual.board.turn else "b"))
        if not quadro.pendente and not quadro.abandonado and atual.chave() == alvo:
            return atual
        # A hipótese fecha no número que volta ao ponto onde ela abriu, ou antes dele — salvo a
        # que falhou no primeiro lance: ela fala de outra posição ("If 1.♔f4, then …, while after
        # 1.♔d5 …"), e os lances dela ficam abandonados até o fim da frase.
        # A hipótese recém-aberta não fecha no próprio primeiro número ("if …, 1...♔e7 is met
        # with …" fala de uma alternativa a um lance já passado).
        if quadro.tipo == "hipotese" and quadro.abandonado and not quadro.jogou:
            return None
        while quadro.tipo == "hipotese" and len(self.pilha) > 1 and quadro.jogou:
            if any(no.chave() == alvo for no in _ancestrais(quadro.base)):
                self.pilha.pop()
                quadro = self.pilha[-1]
                atual = quadro.no
                if atual is not None and atual.chave() == alvo and not quadro.abandonado:
                    return atual
            else:
                break
        inicio = quadro.base if quadro.pendente and quadro.base is not None else atual
        if quadro.tipo == "raiz" and self._ultimo_jogado is not None:
            # Na profundidade 0, o número que volta procura primeiro na última linha jogada: a
            # hipótese que fechou no fim da frase ainda é a linha de que o texto fala ("3.♕d6+!
            # draws: 3...♔c4", "However, White has 3.♕h4+!").
            for no in _ancestrais(self._ultimo_jogado):
                if no.chave() == alvo:
                    return no
        for no in _ancestrais(inicio):
            if no.chave() == alvo:
                return no
        if self._antes_do_lema is not None and any(atual is a for a in _ancestrais(self._antes_do_lema)):
            # O número que avança depois do lema: o lance adiante na linha em que o texto estava.
            for no in _ancestrais(self._antes_do_lema):
                if no is atual:
                    break
                if no.chave() == alvo:
                    return no
        return None

    def _empate_pela_principal(self, base: _No, token: Token, alvo: tuple[int, str], ancora: Ancora) -> _No:
        """O número que casa com a posição corrente (numa alternativa) e com a da linha principal:
        joga onde o lance é legal; no empate, **os lances seguintes da mesma linha decidem** (vai onde
        eles jogam mais longe), e só no empate deles valem as regras de antes — a alternativa aberta
        neste item, ou em que o item já jogou, fica com o lance; a de outro item cede à principal
        (M-20 (b)). Sem isso, o parágrafo que segue uma alternativa ("4...♔f7!= was necessary."
        "5.♔e3!") a continuava, e a refutação no meio do parágrafo ("2.d5? ♗g2 3.d6 ♔f7 loses.
        2...♗g2") engolia a volta à principal."""
        desvio = perto = None
        no = base
        while no.pai is not None:
            if no.pai.filhos[0] is not no:
                desvio = no
                perto = perto or no                 # o desvio mais perto da base
            no = no.pai
        if desvio is None:
            return base                             # já na principal
        # A principal do empate é a linha de onde a alternativa sai (do pai do desvio mais perto,
        # pelos primeiros filhos); só quando ela não chega ao número, a principal da partida. Um
        # trecho que é ele mesmo um ramo ("33.♔f7 ♖a4!", "On 33...♖f6+? …", "34.♔f8") volta à
        # principal do ramo.
        principal = None
        for inicio in (perto.pai, self.partida.raiz):
            candidato = inicio
            while candidato.chave() != alvo and candidato.filhos:
                candidato = candidato.filhos[0]
            if candidato is not base and candidato.chave() == alvo:
                principal = candidato
                break
        if principal is None:
            return base
        na_base = not isinstance(self._movimento(base.board, token), str)
        na_principal = not isinstance(self._movimento(principal.board, token), str)
        if not (na_base and na_principal):
            return principal if na_principal and not na_base else base
        self.contar("empates")
        self.decidir("empate", ancora, token.texto)
        quem = self._quem_alcanca_mais(base, principal, token)
        if quem > 0:
            return principal
        if quem < 0:
            return base
        refutada = any(codigo_nag(x) in _NAGS_RUINS for x in desvio.nags) \
            and desvio.item == self._item_logico and desvio.frase < self._frase
        if refutada:
            # A alternativa marcada `?` cuja frase já acabou ("2.d5? ♗g2 3.d6 ♔f7 loses. 2...♗g2"): o
            # texto voltou à principal.
            return principal
        if desvio.item == self._item_logico:
            return base                             # uma alternativa deste item
        if any(desvio is a for no in self._nos_do_item for a in _ancestrais(no)):
            return base                             # o item já jogou nessa alternativa ("3.♕d6+! … 2.♕h8+")
        if self._em_prosa and self._ultimo_jogado is not None \
                and any(base is a for a in _ancestrais(self._ultimo_jogado)):
            # O parágrafo que começa em prosa comenta a linha em que o texto estava ("Now Black makes
            # no progress with 3...♕c6 …" / "But Yusupov found 3...♕b4!"); o que começa no lance
            # ("5.♔e3!") é que volta à principal.
            return base
        return principal

    def _na_partida_anterior(self, token: Token, alvo: tuple[int, str]) -> Optional[tuple]:
        """A partida aberta depois do último delimitador (a mais recente, fora a corrente — que, depois
        de uma volta, pode não ser a última) com um nó do número do lance onde ele e ao menos mais um
        meio-lance da linha seguinte jogam."""
        for partida in reversed(self.partidas[self._partidas_no_delimitador:]):
            if partida is self.partida:
                continue
            pilha = [partida.raiz]
            while pilha:
                no = pilha.pop(0)
                if no.chave() == alvo and self._alcance(no, token) >= 2:
                    return partida, no
                pilha.extend(no.filhos)
        return None

    def _alcance(self, no: _No, token: Token) -> int:
        """Quantos meios-lances da linha seguinte (a deste lance em diante, através dos itens) jogam
        a partir de `no`, com a numeração batendo."""
        linha = self._linha_seguinte
        # Pela posição do lance no item (o mesmo lance pode estar duas vezes no parágrafo: o da
        # refutação e o da volta à principal); o lance de dentro de um parêntese não está na linha.
        if token.inicio not in self._inicios_da_linha:
            return 0
        desde = self._inicios_da_linha.index(token.inicio)
        b = no.board.copy(stack=False)
        alcance = 0
        for texto, numero, lado in linha[desde:desde + LANCES_DO_EMPATE]:
            if not self._anda(b, texto, numero, lado):
                break
            alcance += 1
        return alcance

    def _anda(self, b: Any, texto: str, numero: Optional[int], lado: str) -> bool:
        """Um meio-lance da linha seguinte no tabuleiro `b`: a numeração bate e o lance joga."""
        if numero is not None and (b.fullmove_number, "w" if b.turn else "b") != (numero, lado or "w"):
            return False
        return _empurrar(b, texto, self.mapa, self._resolvidos)

    def _quem_alcanca_mais(self, base: _No, principal: _No, token: Token) -> int:
        """O sinal de `_alcance(principal) − _alcance(base)`, com os dois tabuleiros andando juntos
        pela linha seguinte e parando no primeiro meio-lance em que um anda e o outro não (L-16: o
        empate jogava cada um até o fim)."""
        if token.inicio not in self._inicios_da_linha:
            return 0
        desde = self._inicios_da_linha.index(token.inicio)
        da_base, da_principal = base.board.copy(stack=False), principal.board.copy(stack=False)
        for texto, numero, lado in self._linha_seguinte[desde:desde + LANCES_DO_EMPATE]:
            anda_a_base = self._anda(da_base, texto, numero, lado)
            anda_a_principal = self._anda(da_principal, texto, numero, lado)
            if anda_a_base != anda_a_principal:
                return 1 if anda_a_principal else -1
            if not anda_a_base:
                return 0
        return 0

    def _sem_base(self, token: Token, n, lado, ancora: Ancora, quadro: _Quadro) -> None:
        """O número que não casa com nenhuma posição: a linha fica `abandonada` até um número que
        case (M-20 (c)). O lance legal na posição corrente com o número errado é
        `numero_fora_de_ordem`; o salto para a frente, lacuna."""
        atual = quadro.no
        quadro.abandonado = True
        if atual is not None and n is not None and n > atual.board.fullmove_number + 1:
            self._lacuna(ancora)
            return
        self.parcial("dessincronia", ancora)
        if atual is None or n is None:
            return
        if not isinstance(self._movimento(atual.board, token), str):
            esperado = f"{atual.board.fullmove_number}{'.' if atual.board.turn else '...'}"
            self.suspeitar("numero_fora_de_ordem", ancora, token.texto,
                           f"{n}{'...' if lado == 'b' else '.'}{token.texto} é legal como {esperado}",
                           evidencia=_evidencia(atual, token.texto))

    def _movimento(self, board: Any, token: Token):
        """O movimento do lance na posição, ou o motivo de não jogar (`ilegal`, `ambiguo`). Guardado
        por tabuleiro durante o lance: o empate e o `_lance` perguntam o mesmo duas vezes (L-16)."""
        chave = (id(board), token.inicio, token.texto)
        if chave in self._movimentos_do_lance:
            return self._movimentos_do_lance[chave]
        movimento = self._calcular_movimento(board, token)
        self._movimentos_do_lance[chave] = movimento
        return movimento

    def _calcular_movimento(self, board: Any, token: Token):
        return _resolver(board, lance_em_san(token.texto, self.mapa).rstrip("!?"), self._resolvidos)

    def _ilegal(self, token: Token, base: _No, ancora: Ancora, motivo: str) -> None:
        """M-21: `lance_ilegal` com até 3 alternativas legais; em `marcar`/`propor` o replay não
        segue sobre a proposta, e a linha fica abandonada."""
        if motivo == "ambiguo":
            self.suspeitar("lance_ambiguo", ancora, token.texto, f"{token.texto} é ambíguo nesta posição",
                           evidencia=_evidencia(base, token.texto))
            return
        lido = lance_em_san(token.texto, self.mapa)
        custos = _alternativas_com_custo(base.board, lido)
        alternativas = tuple(san for _custo, san in custos[:3])
        self.suspeitar("lance_ilegal", ancora, token.texto, f"{token.texto} não é legal aqui", alternativas,
                       evidencia=_evidencia(base, token.texto, alternativas))
        proposta = self._proposta(base.board, custos)
        if proposta:
            self.propostas[self.suspeitas[-1].id] = proposta
            self.decidir("proposta", ancora, f"{token.texto} → {proposta}")

    def _proposta(self, board: Any, custos: list) -> str:
        """A regra de proposta da M-21: a mais barata, com custo ≤ `CUSTO_DA_PROPOSTA` e folga ≥
        `FOLGA_DA_PROPOSTA` sobre a segunda, e só se os até 4 meios-lances seguintes da mesma linha
        jogam depois dela **e** falham depois da segunda — ou se um deles usa a casa ou a peça
        proposta (os 2 lances seguintes sozinhos não separam: a alternativa plausível passa neles
        em 59,6% dos casos, rodada 16)."""
        if not custos or custos[0][0] > CUSTO_DA_PROPOSTA:
            return ""
        if len(custos) > 1 and custos[1][0] - custos[0][0] < FOLGA_DA_PROPOSTA:
            return ""
        if not self._depois:
            return ""
        primeira = custos[0][1]
        joga, usa = self._joga_depois(board, primeira)
        segunda_joga = len(custos) > 1 and self._joga_depois(board, custos[1][1])[0]
        return primeira if (joga and not segunda_joga) or usa else ""

    def _joga_depois(self, board: Any, san: str) -> tuple[bool, bool]:
        """Os lances seguintes jogam depois de `san`? E algum usa a casa de chegada dele?"""
        b = board.copy(stack=False)
        movimento = b.parse_san(san)
        b.push(movimento)
        usa = False
        for texto in self._depois:
            if not _empurrar(b, texto, self.mapa, self._resolvidos):
                return False, usa
            ultimo = b.peek()
            usa = usa or movimento.to_square in (ultimo.from_square, ultimo.to_square)
        return True, usa

    def _conferir_xeque(self, token: Token, no: _No, ancora: Ancora) -> None:
        texto = token.texto
        if texto.endswith(("+", "#")) and not no.board.is_check():
            self.suspeitar("xeque_nao_confere", ancora, texto, f"{texto} não dá xeque no replay",
                           evidencia=_evidencia(no.pai, texto) if no.pai is not None else None)

    # ---------------------------------------------------------------- a raiz da partida
    def _do_outro_lado(self, lado: str) -> bool:
        """O diagrama pendente tem o lado dito pela legenda, e o lance é do outro: o lado da legenda
        vence o do lance (M-24) — "Black is planning 1...f4+" sob a legenda "W" é um plano, e a figura
        espera o "1.♖b8!" que vem depois."""
        d = self.diagrama
        return d is not None and d.lado_origem == "legenda" and d.lado in ("w", "b") and d.lado != (lado or "w")

    def _abrir_pela_raiz(self, token: Token, lado: str, ancora: Ancora) -> bool:
        """M-20 (d): a raiz entre os diagramas não ligados e a posição inicial, pela primeira linha
        inteira (até `MEIOS_LANCES_DA_RAIZ` meios-lances do item), e só se a escolha for única."""
        import chess

        candidatas = []
        avisos: list = []
        # O diagrama do exercício de mesmo número vem primeiro (M-17, a partir da ME-06): a solução no
        # fim do capítulo ou do livro joga nele, e não no último diagrama que passou.
        do_exercicio = self.raizes_de_exercicio.get(self.item_atual)
        if do_exercicio is not None:
            board = posicao_de_partida(do_exercicio[0], 1, do_exercicio[1], avisos=avisos)
            if board is not None and self._joga_a_linha(board, self._linha_seguinte):
                self.abrir_partida(board, ancora)
                self.decidir("raiz", ancora, "o diagrama do exercício de mesmo número")
                self.diagrama = None
                return True
            avisos = []
        if self.diagrama is not None and not self._do_outro_lado(lado):
            board = posicao_de_partida(self.diagrama.fen, 1, lado or "w", avisos=avisos)
            if board is not None:
                candidatas.append(board)
        inicial = chess.Board()
        if lado != "b":
            candidatas.append(inicial)
        linha = self._linha_seguinte
        boas = [b for b in candidatas if self._joga_a_linha(b, linha)]
        if len(boas) != 1:
            if candidatas and len(boas) > 1 and all(b.board_fen() == boas[0].board_fen() for b in boas):
                boas = boas[:1]
            else:
                self.fechar_partida()
                self.delimitado = True
                return False
        self.abrir_partida(boas[0], ancora)
        if boas[0] is not inicial and self.diagrama is not None:
            self.desfechos[self._diagrama_indice] = ("posicao_nova", self.partida.raiz)
        self.decidir("raiz", ancora, f"{len(candidatas)} candidatas: "
                     + ("o diagrama" if boas[0] is not inicial else "a posição inicial"))
        if "roque_inferido" in avisos and boas[0] is not inicial:
            self.decidir("roque_inferido", ancora, boas[0].fen())
        self.diagrama = None
        return True

    def _joga_a_linha(self, board: Any, linha: list) -> bool:
        """A linha joga inteira a partir de `board`? Só o trecho de numeração contínua conta: o
        número que volta (o lema, a variante sem parêntese) encerra a primeira linha."""
        b = board.copy(stack=False)
        for texto, numero, lado in linha[:MEIOS_LANCES_DA_RAIZ]:
            if numero is not None and (b.fullmove_number, "w" if b.turn else "b") != (numero, lado or "w"):
                break
            if not _empurrar(b, texto, self.mapa, self._resolvidos):
                return False
        return True

    def _posicao_nova(self, token: Token, n: int, lado: str, ancora: Ancora) -> bool:
        """A `posicao_nova` mínima da ME-04a (M-20 (f)): o diagrama não ligado mais o próximo número
        jogando só nele abre a partida a partir dele."""
        avisos: list = []
        if self._do_outro_lado(lado):
            return False                            # a figura espera o lance do lado da legenda
        board = posicao_de_partida(self.diagrama.fen, n, lado or "w", avisos=avisos)
        self.diagrama = None
        if board is None:
            return False
        no_diagrama = not isinstance(self._movimento(board, token), str)
        if not no_diagrama:
            return False
        if self.partida is not None:
            # O nó da partida corrente com a posição do diagrama e o número do lance: o diagrama é
            # dessa linha, e o lance joga nele (não abre partida nem vai a outra linha).
            alvo, casas = (n, "w" if board.turn else "b"), board.board_fen()
            pilha = [self.partida.raiz]
            ocupadas = board.occupied
            while pilha:
                no = pilha.pop()
                if no.board.occupied == ocupadas and no.chave() == alvo and no.casas() == casas:
                    self._no_do_diagrama = no
                    self.desfechos[self._diagrama_indice] = ("no", no)
                    return False
                pilha.extend(no.filhos)
        # A raiz nova pede a primeira linha inteira, como a do `1.` (M-20 (d)): um lance só joga
        # em muita posição parecida (o controle (B) do Dvoretsky aceitava 9 raízes erradas, contra 4
        # da base).
        linha = self._linha_seguinte
        desde = next((k for k, (texto, numero, _lado) in enumerate(linha)
                      if texto == token.texto and numero == n), None)
        if desde is not None and not self._joga_a_linha(board, linha[desde:]):
            return False
        if self.partida is not None and self.pilha and self.pilha[-1].no is not None:
            atual = self.pilha[-1].no
            if atual.chave() == (n, lado or "w") and not isinstance(self._movimento(atual.board, token), str) \
                    and _casas_diferentes(atual.board, board) <= CASAS_DO_DIAGRAMA:
                self.desfechos[self._diagrama_indice] = ("continua", atual)
                return False                        # joga nos dois, e é a posição dela: a linha continua
        self.abrir_partida(board, ancora)
        self.desfechos[self._diagrama_indice] = ("posicao_nova", self.partida.raiz)
        if self._cortado_no_comeco and not self._viu_delimitador:
            # O pedido começa no meio do livro, e esta partida já vinha de antes dele (M-44).
            self.parcial("fora_do_intervalo")
        if "roque_inferido" in avisos:
            self.decidir("roque_inferido", ancora, board.fen())
        return True

    # ---------------------------------------------------------------- a saída
    def saida(self) -> ReplayDoLivro:
        partidas = tuple(self._congelar(p) for p in self.partidas if p.raiz.filhos or p.estado != "integra")
        for p in partidas:
            self.contar(p.estado)
        return ReplayDoLivro(partidas, tuple(sorted(
            self.suspeitas, key=lambda s: (s.ancora.pagina, s.ancora.item, s.ancora.inicio, s.codigo))),
            dict(self.contagens), dict(self.propostas), tuple(self.percurso or ()),
            tuple((tipo, _id_da_partida(p) if p is not None else "", a, t) for tipo, p, a, t in self.decisoes),
            tuple(self.baldes), self._criados(), dict(self.proporcoes), self._janelas(), dict(self.textos),
            self.pareamento.exercicios if self.pareamento is not None else ())

    def _janelas(self) -> dict:
        """A janela de cada figura em dados simples: o ponto, o nó da janela que tem a posição do
        diagrama (o ponto, o último lance do texto e até 4 meios-lances antes de cada um, as variantes
        abertas, os `(D)`), o nó da partida inteira que a tem, e o desfecho da posição nova. A posição
        e o caminho só se calculam onde a máscara das casas ocupadas já bate (L-16)."""
        saida: dict = {}
        indices: dict = {}

        def dados(no, ident, meio_lance=None):
            return (no.casas(), "w" if no.board.turn else "b", ident, _caminho(no), meio_lance)

        for k, janela in self.janelas.items():
            partida = janela["partida"]
            ident = _id_da_partida(partida) if partida is not None else ""
            casas = janela.get("casas") or ""
            ocupadas = _ocupadas(casas) if casas else None
            candidatos, vistos = [], set()
            ponto = janela["ponto"]
            for inicio in (ponto, janela.get("ultimo_lance")):
                no = inicio                          # o ponto, o último lance do texto, e até 4 antes
                for meio_lance in range(5):
                    if no is None:
                        break
                    if id(no) not in vistos:
                        vistos.add(id(no))
                        candidatos.append((no, meio_lance))
                    no = no.pai
            for no in [*janela["abertos"], *janela["D"]]:
                if no is not None and id(no) not in vistos:
                    vistos.add(id(no))
                    candidatos.append((no, None))
            achado = next((dados(no, ident, meio_lance) for no, meio_lance in candidatos
                           if no.board.occupied == ocupadas and no.casas() == casas), None)
            desfecho = self.desfechos.get(k)
            if desfecho is not None:
                tipo, alvo = desfecho
                desfecho = (tipo, dados(alvo, _id_da_partida(self._partida_do_no(alvo)))
                            if alvo is not None else None)
            # A posição do diagrama em qualquer nó da partida corrente (o índice se monta uma vez).
            na_partida = None
            if partida is not None and casas and achado is None:
                if id(partida) not in indices:
                    indice, pilha = {}, [partida.raiz]
                    while pilha:
                        no = pilha.pop()
                        indice.setdefault(no.board.occupied, []).append(no)
                        pilha.extend(no.filhos)
                    indices[id(partida)] = indice
                alvo = next((no for no in indices[id(partida)].get(ocupadas, ()) if no.casas() == casas), None)
                if alvo is not None:
                    na_partida = dados(alvo, ident)
            saida[k] = {"achado": achado, "na_partida": na_partida,
                        "ponto": dados(ponto, ident, 0) if ponto is not None else None,
                        "delimitado": janela["delimitado"] or partida is None, "desfecho": desfecho}
        return saida

    def _partida_do_no(self, no) -> "_Partida":
        raiz = no
        while raiz.pai is not None:
            raiz = raiz.pai
        if len(self._partida_da_raiz) != len(self.partidas):
            self._partida_da_raiz = {id(p.raiz): p for p in self.partidas}
        return self._partida_da_raiz[id(raiz)]

    def _criados(self) -> dict:
        """`{item: (profundidade mínima, id da partida)}` dos nós que cada item criou."""
        saida: dict = {}
        for partida in self.partidas:
            ident = _id_da_partida(partida)
            pilha = [(f, 0) for f in partida.raiz.filhos[:1]] + [(f, 1) for f in partida.raiz.filhos[1:]]
            while pilha:
                no, profundidade = pilha.pop()
                atual = saida.get(no.item)
                if atual is None or profundidade < atual[0]:
                    saida[no.item] = (profundidade, ident)
                pilha.extend([(f, profundidade) for f in no.filhos[:1]]
                             + [(f, profundidade + 1) for f in no.filhos[1:]])
        return saida

    def _congelar(self, p: _Partida) -> PartidaDoLivro:
        ident = _id_da_partida(p)
        principal = _variante(p.raiz.filhos[0]) if p.raiz.filhos else Variante((), ())
        if len(p.raiz.filhos) > 1:
            principal = Variante(principal.lances, ((*principal.filhas[0], *(_variante(f) for f in p.raiz.filhos[1:])),
                                                    *principal.filhas[1:]),
                                 principal.comentario_inicial, principal.nags_iniciais, principal.rotulo,
                                 principal.coordenada)
        ultimo = []
        no = p.raiz
        while no.filhos:
            no = no.filhos[0]
            ultimo.append(no.lance.san)
        comentario_da_parada = None
        if p.parada is not None:
            ultimo = list(p.caminho_da_parada)
            if p.no_da_parada is not None and p.no_da_parada.lance is not None:
                comentario_da_parada = " ".join(x for x in p.no_da_parada.comentario[:p.comentarios_na_parada] if x)
        return PartidaDoLivro(ident, p.raiz.board.fen(), principal, {}, p.estado, p.motivo,
                              tuple(p.ancoras), p.idioma, p.resultado, tuple(ultimo),
                              " ".join(x for x in p.comentario_inicial if x), parada=p.parada,
                              comentario_da_parada=comentario_da_parada)


def _id_da_partida(p: _Partida) -> str:
    """O sha12 de `pagina|item|contexto` da primeira âncora (§4.5)."""
    primeira = p.ancoras[0]
    return _sha12(f"{primeira.pagina}|{primeira.item}|{primeira.contexto}")


def _ocupadas(casas: str) -> int:
    """A máscara das casas ocupadas de um `board_fen` (a do `chess.Board.occupied`), lida do texto:
    montar o tabuleiro custava 120 µs por figura (L-16). O que não tem a forma de 8 fileiras de 8
    casas vai ao `python-chess`, que o recusa como antes."""
    import chess

    mascara, fileira, coluna, fileiras = 0, 7, 0, 1
    for c in casas:
        if c == "/":
            if coluna != 8:
                break
            fileira, coluna, fileiras = fileira - 1, 0, fileiras + 1
        elif c in "12345678":
            coluna += int(c)
        elif c in "pnbrqkPNBRQK" and coluna < 8:
            mascara |= 1 << (fileira * 8 + coluna)
            coluna += 1
        else:
            break
        if coluna > 8:
            break
    else:
        if fileiras == 8 and coluna == 8:
            return mascara
    board = chess.Board(None)
    board.set_board_fen(casas)
    return board.occupied


def _caminho(no: _No) -> tuple:
    """Os SAN da raiz até o nó, atravessando as variantes (a `LigacaoDeDiagrama.caminho`)."""
    return tuple(reversed([a.lance.san for a in _ancestrais(no) if a.lance is not None]))


def _variante(inicio: _No) -> Variante:
    """A linha a partir de `inicio`, seguindo o primeiro filho; as alternativas de cada lance são
    os irmãos dele (os outros filhos do pai), cada uma uma `Variante`."""
    lances, filhas = [], []
    no: Optional[_No] = inicio
    primeiro = True
    while no is not None:
        lance = no.lance
        nags, soltos = _codigos_dos_nags(no.nags, brancas_jogaram=not no.board.turn)
        comentario = " ".join(x for x in (*soltos, *no.comentario) if x)
        if not primeiro and (no.comentario_inicial or no.nags_iniciais or no.rotulo):
            # A variante que passou à frente e virou a linha, e o ramo rotulado que continua a linha
            # ("a) 3...a6"): o começo dele comenta o lance de antes.
            anterior = lances[-1]
            rotulo = f"{no.rotulo})" if no.rotulo else ""
            extra = " ".join(x for x in (rotulo, *no.nags_iniciais, *no.comentario_inicial) if x)
            lances[-1] = Lance(anterior.lido, anterior.san, anterior.numero, anterior.lado, anterior.ancora,
                               anterior.nags, " ".join(x for x in (anterior.comentario, extra) if x),
                               anterior.origem)
        if nags == lance.nags and comentario == lance.comentario:
            lances.append(lance)                    # o lance já é este (é imutável): sem cópia (L-16)
        else:
            lances.append(Lance(lance.lido, lance.san, lance.numero, lance.lado, lance.ancora, nags,
                                comentario, lance.origem))
        irmaos = [] if primeiro else [f for f in no.pai.filhos[1:]]
        filhas.append(tuple(_variante(f) for f in irmaos))
        primeiro = False
        no = no.filhos[0] if no.filhos else None
    coordenada = inicio.rotulado and inicio.pai is not None and all(f.rotulado for f in inicio.pai.filhos)
    antes = inicio.pai.board if inicio.pai is not None else inicio.board
    nags_iniciais, soltos = _codigos_dos_nags(inicio.nags_iniciais, brancas_jogaram=not antes.turn)
    comentario_inicial = " ".join(x for x in (*soltos, *inicio.comentario_inicial) if x)
    return Variante(tuple(lances), tuple(filhas), comentario_inicial, nags_iniciais, rotulo=inicio.rotulo,
                    coordenada=coordenada)


#: O NAG do diagrama no PGN (ME-09, M-41): o `(D)` do texto.
NAG_DO_DIAGRAMA = 220


def _codigos_dos_nags(simbolos, *, brancas_jogaram: bool) -> tuple[tuple[int, ...], tuple[str, ...]]:
    """Os códigos dos NAG de um nó — o de lado pelo replay (M-10: das brancas ou das negras), o
    `(D)` como `$220` — e os símbolos sem código no padrão (os ambíguos, `=`, `∞`), que ficam como
    texto do comentário (ME-09)."""
    codigos, soltos = [], []
    for simbolo in simbolos:
        if simbolo == "(D)":
            codigo = NAG_DO_DIAGRAMA
        elif simbolo in NAG_DE_LADO:
            codigo = codigo_nag_de_lado(simbolo, brancas_jogaram=brancas_jogaram)
        else:
            codigo = codigo_nag(simbolo)
        if codigo is None:
            soltos.append(simbolo)
        elif codigo not in codigos:
            codigos.append(codigo)
    return tuple(codigos), tuple(soltos)


#: A regra de proposta (M-21): o custo máximo e a folga sobre a segunda (as de `notacao.py`).
CUSTO_DA_PROPOSTA = 1.6
FOLGA_DA_PROPOSTA = 0.35
#: Quantos meios-lances seguintes conferem a proposta.
LANCES_DA_PROPOSTA = 4


def alternativas_legais(board: Any, lido: str, maximo: int = 3) -> list[str]:
    """As até `maximo` alternativas legais mais baratas para o lido (M-21)."""
    return [san for _custo, san in _alternativas_com_custo(board, lido)[:maximo]]


def _alternativas_com_custo(board: Any, lido: str) -> list[tuple[float, str]]:
    """`(custo, san)` das alternativas, da lista de SAN montada **só** no token que falha e
    filtrada pela casa de destino e pelas casas confundíveis, na ordem do custo."""
    destinos = set(re.findall(r"[a-h][1-8]", lido)[-1:])
    confusoes = {"h": "b", "b": "h", "3": "8", "8": "3", "5": "6", "6": "5", "e": "c", "c": "e",
                 "1": "l", "l": "1"}
    for casa in list(destinos):
        for i, c in enumerate(casa):
            if c in confusoes and confusoes[c] in "abcdefgh12345678":
                destinos.add(casa[:i] + confusoes[c] + casa[i + 1:])
    candidatos = []
    for m in board.legal_moves:
        import chess
        if destinos and chess.square_name(m.to_square) not in destinos:
            continue
        san = board.san(m).rstrip("+#")
        candidatos.append((custo_da_troca(lido.rstrip("+#"), san, ()), san))
    candidatos.sort()
    return candidatos


def arvore_do_livro(itens: Sequence[Any], *, idioma: str = "en", modo: str = "marcar",
                    notacao: Any = None, percurso: bool = False,
                    intervalo_cortado: tuple[bool, bool] = (False, False),
                    cancelar: Optional[Callable[[], None]] = None) -> ReplayDoLivro:
    """As partidas de um livro (ou capítulo), pela árvore do replay: o número que retrocede abre
    o ramo no ancestral que o tem, o parêntese de item de notação abre variante, o rótulo de ramo
    abre irmãos, o lema repetido é retomada, a linha que falha fica abandonada até um número que
    case, e o `1.` só abre partida depois de um delimitador (M-13, M-20, M-21, M-49, M-50).

    `itens` são os da entrada neutra (`itens.py`): `ItemDeTexto`, `ItemDeDiagrama`, `ItemDeTitulo`.
    O idioma da notação sai do inventário de letras do livro (M-12). `intervalo_cortado` diz se o
    pedido começa e se acaba no meio do livro (um intervalo de páginas, M-44): a partida que
    atravessa a borda sai `parcial`/`fora_do_intervalo`, e nenhuma suspeita nasce do corte.
    `cancelar` se chama antes de cada item, fora da guarda do item: o cancelamento atravessa a árvore
    sem virar `erro_interno` (M-65)."""
    textos = [i.texto for i in itens if isinstance(i, ItemDeTexto)]
    tokenizados: dict = {}
    inv = notacao if notacao is not None else inventario(textos, tokenizados=tokenizados)
    if inv.indeciso and inv.letras and set(inv.letras) <= {"R", "B"}:
        # O resíduo {R, B} (inglês e português ao mesmo tempo) se desempata pela legalidade, com
        # margem ≥ 2×; sem margem, fica o mapa inglês e o `idioma_indeciso` (M-20 (i)).
        jogados = {idioma: _percorrer(itens, idioma, MAPAS[idioma], inv.numero_sem_ponto, modo, percurso,
                                      intervalo_cortado, cancelar, tokenizados)
                   for idioma in ("en", "pt")}
        en, pt = (jogados[i].contagens.get("jogado_lido", 0) for i in ("en", "pt"))
        if pt > 0 and pt >= MARGEM_DO_IDIOMA * en:
            return jogados["pt"].saida()
        if en > 0 and en >= MARGEM_DO_IDIOMA * pt:
            return jogados["en"].saida()
        arvore = jogados["en"]
        arvore.contar("idioma_indeciso")
        return arvore.saida()
    arvore = _percorrer(itens, inv.idioma if inv.idioma not in ("", "figurina") else "en", inv.mapa,
                        inv.numero_sem_ponto, modo, percurso, intervalo_cortado, cancelar, tokenizados,
                        figurina=inv.idioma == "figurina")
    if inv.indeciso:
        arvore.contar("idioma_indeciso")
    return arvore.saida()


#: A margem do desempate do idioma pela legalidade (M-20 (i)).
MARGEM_DO_IDIOMA = 2


def _percorrer(itens: Sequence[Any], idioma: str, mapa: Mapping[str, str], numero_sem_ponto: bool,
               modo: str, percurso: bool = False,
               intervalo_cortado: tuple[bool, bool] = (False, False),
               cancelar: Optional[Callable[[], None]] = None,
               tokenizados: Optional[dict] = None, figurina: bool = False) -> "_Arvore":
    from core.estrutura.tokens import Inventario

    inv = Inventario(idioma, mapa, (), 0, 0, False, numero_sem_ponto)
    arvore = _Arvore(idioma, mapa, numero_sem_ponto, modo)
    arvore.figurina = figurina
    arvore._cortado_no_comeco = bool(intervalo_cortado[0])
    if percurso:
        arvore.percurso = []
    # Os tokens e a linha de cada item, antes: a primeira linha que escolhe a raiz atravessa os
    # itens seguintes até um título ou um diagrama (M-20 (d)) — o item com um lance só não basta.
    preparados: dict[int, tuple] = {}
    for k, item in enumerate(itens):
        if isinstance(item, ItemDeTexto):
            texto = item.texto or ""
            toks = _tokens_do_inventario(tokenizados, texto, mapa, numero_sem_ponto)
            if toks is None:
                toks = tokens(texto, mapa=mapa, numero_sem_ponto=numero_sem_ponto)
            sim = _sem_planos(texto, toks, ancorados(texto, toks))
            preparados[k] = (toks, sim, _linha_dos_tokens(toks, sim))
            primeiro = next((t.inicio for t, s in zip(toks, sim) if t.tipo == "numero" or (t.tipo == "lance" and s)),
                            None)
            arvore.textos[k] = (preparados[k][2], any(t.tipo == "numero" for t in toks),
                                frozenset(p.lower() for p in _RE_PALAVRA.findall(texto[:primeiro]))
                                if primeiro is not None else None)

    # O par exercício ↔ solução (M-17), antes do percurso: a raiz da solução é o diagrama do exercício.
    from core.estrutura.exercicios import parear

    pareamento = parear(itens, {k: v[2] for k, v in preparados.items()}, mapa, arvore._resolvidos, idioma)
    arvore.pareamento = pareamento
    arvore.raizes_de_exercicio = dict(pareamento.raizes)
    arvore.rotulos_de_solucao = pareamento.rotulos_de_solucao
    for codigo, k, inicio, fim, lido, mensagem in pareamento.suspeitas:
        chave = getattr(itens[k], "chave", None)
        texto = getattr(itens[k], "texto", "") or ""
        arvore.suspeitar(codigo, Ancora(chave[0] if isinstance(chave, tuple) else -1, k, inicio, fim,
                                        contexto_local(texto, inicio, fim)), lido, mensagem)

    def linha_desde(k: int) -> list:
        saida: list = []
        for j in range(k, len(itens)):
            if j != k and (not isinstance(itens[j], ItemDeTexto) or j in arvore.rotulos_de_solucao):
                break                               # o rótulo da solução seguinte já é outra linha (ME-09)
            saida.extend(preparados[j][2] if j in preparados else [])
            if len(saida) >= MEIOS_LANCES_DA_RAIZ * 3:
                break
        return saida

    for k, item in enumerate(itens):
        if cancelar is not None:
            cancelar()                              # fora da guarda: o cancelamento não vira erro
        arvore.item_atual = k
        try:
            _um_item(arvore, k, item, preparados, linha_desde, inv)
        except Exception:
            # O erro num item deixa a partida dele `parcial`/`erro_interno`, e as outras seguem
            # (M-65): a pilha zera como num delimitador.
            log.warning("o motor de estrutura falhou no item %d; a partida fica parcial", k, exc_info=True)
            arvore.parcial("erro_interno")
            arvore.delimitar()
            arvore._juncoes = ()
    if intervalo_cortado[1] and arvore.partida is not None and not arvore.delimitado:
        arvore.parcial("fora_do_intervalo")         # a partida passa do fim do pedido (M-44)
    return arvore


def _um_item(arvore: "_Arvore", k: int, item: Any, preparados: dict, linha_desde, inv) -> None:
    """Um item da lista, dentro da guarda do `_percorrer`."""
    chave = getattr(item, "chave", None)
    pagina = chave[0] if isinstance(chave, tuple) else -1
    texto = getattr(item, "texto", "") or ""
    ancora = Ancora(pagina, k, 0, len(texto), contexto_de(texto))
    if isinstance(item, ItemDeDiagrama):
        arvore.item_de_diagrama(item, ancora)
    elif isinstance(item, ItemDeTitulo):
        arvore._linha_seguinte = _linha_do_item(item.texto or "", inv)
        arvore.item_de_titulo(item, ancora, k)
    elif isinstance(item, ItemDeTexto):
        toks, sim, _linha = preparados[k]
        arvore._linha_seguinte = linha_desde(k)
        arvore._inicios_da_linha = _inicios_da_linha(toks, sim)
        arvore._juncoes = tuple(getattr(item, "juncoes", ()) or ())
        arvore.item_de_texto(texto, ancora, k, estilo=item.sinais.estilo if item.sinais else "",
                             toks=toks, sim=sim)
        arvore._juncoes = ()


def _tokens_do_inventario(tokenizados: Optional[dict], texto: str, mapa: Mapping[str, str],
                          numero_sem_ponto: bool) -> Optional[list]:
    """Os tokens que o inventário já fez deste texto, quando servem: ele tokeniza com o mapa
    inglês e o número sem ponto; sem o número sem ponto, os tokens são os mesmos menos os números só
    de dígitos (conferido nos 18.789 textos do Dvoretsky, do Yusupov CE1 e da Nunn, e por teste)."""
    if not tokenizados or mapa is not MAPAS["en"]:
        return None
    toks = tokenizados.get(texto)
    if toks is None:
        return None
    if numero_sem_ponto:
        return toks
    return [t for t in toks if not (t.tipo == "numero" and t.texto.isdigit())]


def _linha_do_item(texto: str, inv) -> list[str]:
    """Os lances ancorados do item fora de parênteses, na ordem: a primeira linha que escolhe a
    raiz (M-20 (d))."""
    toks = tokens(texto, mapa=inv.mapa, numero_sem_ponto=inv.numero_sem_ponto)
    return _linha_dos_tokens(toks, ancorados(texto, toks))


def _inicios_da_linha(toks, sim) -> list[int]:
    """O começo, no texto, de cada lance de `_linha_dos_tokens` (na mesma ordem)."""
    profundidade, saida = 0, []
    for t, s in zip(toks, sim):
        if t.tipo == "abre":
            profundidade += 1
        elif t.tipo == "fecha":
            profundidade = max(0, profundidade - 1)
        elif t.tipo == "lance" and s and profundidade == 0:
            saida.append(t.inicio)
    return saida


def _sem_planos(texto: str, toks, sim) -> list:
    """A ancoragem sem os planos: o lance com reticências e sem número ("followed by ...b7-b6") e o
    lance logo depois do Δ ("2.♔g6 Δ ♖h8+") dizem uma intenção, e não um lance da linha; ficam no
    texto, fora da primeira linha que escolhe a raiz e fora do replay."""
    saida = list(sim)
    for k, t in enumerate(toks):
        if t.tipo != "lance" or not saida[k] or t.numero:
            continue
        anterior = toks[k - 1] if k else None
        # O fim do texto antes do lance, sem os espaços: o mesmo que `texto[:t.inicio].rstrip()`, sem
        # copiar o começo do item a cada lance (L-16).
        fim_de_antes = t.inicio
        while fim_de_antes and texto[fim_de_antes - 1].isspace():
            fim_de_antes -= 1
        reticencias = texto.endswith(("...", "…"), 0, fim_de_antes) and not (
            anterior is not None and anterior.tipo == "numero" and anterior.fim >= fim_de_antes)
        delta = anterior is not None and anterior.tipo == "nag" and anterior.texto in ("Δ", "∆") \
            and not texto[anterior.fim:t.inicio].strip()
        if reticencias or delta:
            saida[k] = False
    return saida


def _linha_dos_tokens(toks, sim) -> list:
    profundidade, saida = 0, []
    pendente = None
    for t, s in zip(toks, sim):
        if t.tipo == "abre":
            profundidade += 1
        elif t.tipo == "fecha":
            profundidade = max(0, profundidade - 1)
        elif t.tipo == "numero":
            pendente = (t.numero, t.lado)
        elif t.tipo == "lance" and s and profundidade == 0:
            numero, lado = (t.numero, t.lado) if t.numero else (pendente or (None, ""))
            saida.append((t.texto, numero, lado))
            pendente = None
    return saida
