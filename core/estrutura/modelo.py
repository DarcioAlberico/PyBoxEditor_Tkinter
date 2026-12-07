"""O modelo do motor de estrutura: a árvore de cada partida e o que se diz sobre ela (ME-04a, §4.5b).

**Por que existe.** O motor lê o texto de um livro (pelos itens neutros de `itens.py`) e monta,
para cada partida, a árvore de lances que o livro escreveu — a linha principal, as variantes e o
ponto de cada uma —, com as âncoras no texto e as suspeitas que o replay levantou. O leitor, o
editor e a fila editorial consomem esta árvore; nenhum deles a grava de volta (invariante 24): ela
se recalcula do texto.

Tudo `frozen`, só tipos que o `json` serializa sem ajuda. Cada nome nasce na fase da §4.7 da
spec: os da ME-04a (a partida, a árvore, as suspeitas e os códigos) e os da ME-04c (a
`EstruturaDoLivro`, a marca e a versão) e a ligação de diagrama da ME-05b; o exercício e o par dele com a solução,
da ME-06 (M-17).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final, Literal, Optional

from core.estrutura.itens import Ancora

#: A versão das regras do motor: vai em `metadata["estrutura"]["versao"]` no IR e na chave da memória
#: da `estrutura_do_documento`; toda fase que muda uma regra a incrementa (§4.5).
VERSAO_DA_ESTRUTURA: Final[int] = 1

Funcao = Literal["principal", "variante", "comentario", "misto", "cabecalho_partida", "enunciado",
                 "solucao", "titulo", "regra", ""]
EstadoDaPartida = Literal["integra", "parcial", "descritiva", "sem_posicao"]
Veredito = Literal["confere", "sem_lance", "posicao_nova", "difere_por_marca", "difere", "indeciso"]
MotivoParcial = Literal["dessincronia", "fora_do_intervalo", "ruido", "parentese_sem_par",
                        "profundidade", "erro_interno", "lacuna"]
ClasseDoCodigo = Literal["aponta_erro", "pede_decisao", "informa"]

#: Os 19 códigos de suspeita, em três classes (§4.5): `aponta_erro` vai à fila e entra na precisão
#: do L-18; `pede_decisao` vai à fila; `informa` fica no relatório. A `partida_parcial` tem a classe
#: pelo motivo (`CLASSE_DO_MOTIVO`): só o `parentese_sem_par` aponta erro.
CODIGOS: Final[dict[str, ClasseDoCodigo]] = {
    "lance_ilegal": "aponta_erro",
    "numero_fora_de_ordem": "aponta_erro",
    "xeque_nao_confere": "aponta_erro",
    "resultado_contradiz_posicao": "aponta_erro",
    "diagrama_difere": "aponta_erro",
    "glifo_de_figurina_sem_mapa": "aponta_erro",
    "letra_em_livro_de_figurina": "aponta_erro",
    "orientacao_sugerida": "aponta_erro",
    "lado_sugerido": "aponta_erro",
    "lance_ambiguo": "aponta_erro",
    "partida_parcial": "informa",
    "cabecalho_sugerido": "pede_decisao",
    "solucao_sem_exercicio": "pede_decisao",
    "idioma_local": "pede_decisao",
    "diagrama_confirmado": "pede_decisao",
    "estipulacao_nao_confere": "pede_decisao",
    "diagrama_sem_par": "pede_decisao",
    "ancora_desatualizada": "informa",
    "idioma_indeciso": "informa",
}
CLASSE_DO_MOTIVO: Final[dict[str, ClasseDoCodigo]] = {
    "dessincronia": "informa", "fora_do_intervalo": "informa", "ruido": "informa",
    "parentese_sem_par": "aponta_erro", "profundidade": "informa", "erro_interno": "informa",
    "lacuna": "informa",
}


def classe_do_codigo(codigo: str, motivo: str = "") -> ClasseDoCodigo:
    """A classe de uma suspeita: a do código, e a do motivo na `partida_parcial`."""
    if codigo == "partida_parcial":
        return CLASSE_DO_MOTIVO.get(motivo, "informa")
    return CODIGOS[codigo]


@dataclass(frozen=True)
class Lance:
    """Um lance como o livro o escreveu. `lido` é o texto; `san`, o lance jogado no replay (vazio
    se não jogou); `numero` e `lado` são os **lidos** — o lance não jogado não perde a numeração.
    `origem` é `lido` ou `proposto` (invariante 21: a proposta do motor nunca passa por leitura)."""

    lido: str
    san: str
    numero: Optional[int]
    lado: str
    ancora: Ancora
    nags: tuple[int, ...] = ()
    comentario: str = ""
    origem: Literal["lido", "proposto"] = "lido"


@dataclass(frozen=True)
class Variante:
    """Uma linha: os lances e, para cada um, as alternativas a ele (`filhas[i]` partem da posição
    **antes** de `lances[i]` e são irmãs dele no `GameNode`). `len(filhas) == len(lances)`."""

    lances: tuple[Lance, ...]
    filhas: tuple[tuple["Variante", ...], ...]
    comentario_inicial: str = ""
    nags_iniciais: tuple[int, ...] = ()
    rotulo: str = ""
    coordenada: bool = False


@dataclass(frozen=True)
class CampoDoCabecalho:
    valor: str
    ancora: Ancora
    confirmado: bool = False


@dataclass(frozen=True)
class PartidaDoLivro:
    """Uma partida (ou fragmento) do livro: a raiz (`fen_inicial`, por `posicao_de_partida`), a árvore,
    o estado (`integra`, `parcial` com o `motivo`, `descritiva`, `sem_posicao`) e as âncoras. O `id`
    é o sha12 de `pagina|item|contexto` da primeira âncora."""

    id: str
    fen_inicial: str
    principal: Variante
    cabecalho: dict[str, CampoDoCabecalho] = field(default_factory=dict)
    estado: EstadoDaPartida = "integra"
    motivo: Optional[MotivoParcial] = None
    ancoras: tuple[Ancora, ...] = ()
    idioma_da_notacao: str = "en"
    resultado: Optional[CampoDoCabecalho] = None
    ultimo_lance_jogado: tuple[str, ...] = ()
    comentario_inicial: str = ""
    #: Onde a partida `parcial` parou (ME-09, M-41): o trecho do texto; o `ultimo_lance_jogado` é a
    #: linha principal até ali. `None` na `integra` e na que só atravessa a borda do pedido.
    parada: Optional[Ancora] = None
    #: O comentário do último lance da parcial até a parada (a prosa depois dela é do texto que segue).
    comentario_da_parada: Optional[str] = None


@dataclass(frozen=True)
class SuspeitaDeEstrutura:
    """Uma suspeita do motor. O `id` é o sha12 de `codigo|pagina|contexto|lido|alternativa`:
    estável entre recálculos e entre edições longe do trecho."""

    id: str
    codigo: str
    motivo: str
    ancora: Ancora
    mensagem: str
    alternativas: tuple[str, ...] = ()
    #: A evidência de xadrez que a fila desenha (ME-08b, M-42): `fen_antes` (a posição antes do lance),
    #: `lado`, `numero`, `lido`, `alternativas`, `caminho` (os SAN da raiz até ali) e `onde` ("linha
    #: principal" ou "variante de 14...Bd6"); no `diagrama_difere`, `fen_do_diagrama`, `fen_do_replay` e
    #: `casas`. Não entra no `id`: a mesma suspeita tem o mesmo id com e sem evidência.
    evidencia: dict = field(default_factory=dict)


@dataclass(frozen=True)
class MarcaDeEstrutura:
    """A função de xadrez de um parágrafo (§4.5): a `funcao`, a profundidade da variante, a partida
    (o `id` dela), o sinal de onde veio e a confiança. Vai ao IR em `metadata["estrutura"]`, com a
    versão, e a `style["chess_role"]` é a projeção dela; nunca muda o texto (invariante 22)."""

    funcao: Funcao
    profundidade: int
    partida: str
    sinal: str
    confianca: float


@dataclass(frozen=True)
class LigacaoDeDiagrama:
    """A ligação de uma figura de tabuleiro com a árvore (M-22, §4.5): a figura (o índice do item), a
    partida e o caminho em SAN até o nó cuja posição **depois** do lance é a do diagrama, o meio-lance
    da janela que casou, o veredito, as casas que diferem, e a orientação e o lado que o replay
    escolheu (M-23, M-24) — só sugestão: a figura nunca muda por aqui."""

    figura: int
    partida: Optional[str]
    caminho: tuple[str, ...]
    meio_lance: Optional[int]
    veredito: Veredito
    casas: tuple[str, ...] = ()
    orientacao: str = ""
    lado: str = ""


@dataclass(frozen=True)
class Exercicio:
    """Um exercício do livro e o par dele (M-17): o rótulo impresso, a âncora do enunciado (o rótulo
    do exercício), a da solução (o rótulo dela) e o diagrama (o índice do item); a `chave` (capítulo
    ou teste, número); o lado que o exercício diz (o rótulo, o enunciado; senão, o primeiro lance da
    solução), a estipulação lida ("#2", "h#3") e o `estado`: `pareado`, `sem_solucao`, `indeciso`
    (colisão ou falta de espaço de nomes) ou `solucao_ilegal` (a linha não joga no diagrama)."""

    rotulo: str
    enunciado: Ancora
    solucao: Optional[Ancora]
    diagrama: Optional[int]
    chave: tuple = ()
    lado: str = ""
    estipulacao: str = ""
    estado: str = ""


@dataclass(frozen=True)
class EstruturaDoLivro:
    """A estrutura de um livro (ou de um trecho): as partidas, as ligações de diagrama (ME-05b), os
    exercícios (ME-06), as suspeitas, a marca de cada item (pelo índice na lista de itens) e as
    contagens dos baldes. Derivada: recalcula-se do texto, nunca se grava como verdade
    (invariante 24)."""

    partidas: tuple[PartidaDoLivro, ...] = ()
    ligacoes: tuple[LigacaoDeDiagrama, ...] = ()
    exercicios: tuple[Exercicio, ...] = ()
    suspeitas: tuple[SuspeitaDeEstrutura, ...] = ()
    marcas: dict[int, MarcaDeEstrutura] = field(default_factory=dict)
    contagens: dict[str, int] = field(default_factory=dict)
