"""
Xadrez sobre o modelo: os lances da notação, a partida que eles formam, a posição
em qualquer ponto, a validação, figurinas ↔ letras, os NAGs, jogadores e aberturas,
legendas e fontes (ED-05; SPEC_EDITOR §11.3–§11.7, DEC-06) — e as marcas e setas, a
legenda sugerida e a chave de símbolos (ED-05b; §11.1, §11.7, §11.10).

## Só a notação participa

Um parágrafo `corpo` com "after Nf3 the bishop…" não é linha de jogo; só os
parágrafos `notacao` e `comentario` e os trechos `papel="lance"` entram na leitura
(§11.3). É o que impede a prosa de derrubar o tabuleiro — e o que faz "Marcar lances"
ser útil: o que ele marca passa a contar.

## Tokens, segmentos, árvore de variantes

`tokens()` separa o **número do lance** (`23.`, `23…`, `23...`) do lance (`Nf3`,
`♘f3`, `O-O`, `e8=Q+`), porque `notacao.parece_lance("1.e4")` é falso e porque o `…`
diz de que lado é o lance seguinte. Uma **partida** (`segmentos()`) começa num
`Titulo`, num número `1.` de brancas ou num `Diagrama` cujo FEN difere da posição
corrente — nesse caso a linha **re-sincroniza** no diagrama e avisa "diagrama n não
bate com a linha" (é o erro de OCR mais comum). `posicao_apos()` percorre o segmento
que contém o cursor com uma pilha de variantes (`(`/`)` e `[`/`]` — cada variante parte
da posição **anterior** ao lance que a abre) e devolve a posição da linha em que o
cursor está, o lado proposto e o primeiro lance ilegal, que interrompe.

## A legenda sugerida propõe o lado; não o grava

`legenda_sugerida()` escreve "Diagrama 12: após 23…♖xe4 — Pretas jogam" com o lado
que o **número do lance seguinte** diz (`24.` → brancas, `24…` → pretas) ou, sem ele, o
que a posição diz; devolve o lado à parte e não toca em `Diagrama.lado` — quem grava é
"Lado a jogar ▸" (DEC-06: o livro só afirma o que sabe).

## A sugestão de lance ilegal não passa por `core.notacao`

`validar()` sugere o lance legal mais parecido (`custo_da_troca`, uma distância de edição em
que inserir custa 0,45 e trocar custa a confiança do caractere). A conta morava aqui em cópia,
porque `core.notacao` traz `box_service` e o `cv2` (DEC-07); desde a ME-03 do motor de estrutura
ela mora no núcleo puro (`core/estrutura/replay.py`), que o editor e o `notacao` chamam — com o
desempate pelo prefixo aqui e sem ele lá, porque as duas cópias já eram funções diferentes. Os
tokens e a `Linha` vieram junto (`core/estrutura/tokens.py`); os nomes de hoje ficam reexportados.
"""

from __future__ import annotations

import functools
import json
import re
import threading
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Iterable, Sequence

from core import nags
from core.editor import dialeto, modelo
from core.editor.modelo import Bloco, Capitulo, Diagrama, Livro, Paragrafo, Titulo, Trecho
from core.estilo_do_livro import PISO_DO_SIMBOLO
# As primitivas de texto da notação moram no núcleo do motor de estrutura desde a ME-03 (M-46);
# os nomes de hoje ficam aqui, os mesmos objetos (`xadrez.tokens is tokens.tokens`).
from core.estrutura.tokens import (  # noqa: F401
    _NUMERO, _PECAS, _RE_TOKEN, _SUFIXO, FIGURINA_DA_LETRA, FIGURINAS, NAGS_AMBIGUOS, Token,
    _codigo_do_simbolo, _lance, codigo_nag, inventario, lance_em_san, tokens)
from core.estrutura.cabecalho import RE_CABECALHO as _RE_CABECALHO  # noqa: F401
from core.estrutura.replay import (  # noqa: F401
    CUSTO_INSERIR, CUSTO_REMOVER, _jogar, _novo_board, _posicao_do_fen, ancorados, custo_da_troca)
from core.estrutura.replay import LinhaDeJogo as Linha
from core.estrutura.replay import numero_depois_do_diagrama, posicao_de_partida
from core.estrutura.replay import melhor_lance_legal as _melhor_lance_legal
#: As letras das peças por idioma (a inicial de `KQRBN` em cada língua).
LETRAS = {"en": "KQRBN", "pt": "RDTBC", "es": "RDTAC", "fr": "RDTFC", "de": "KDTLS", "it": "RDTAC"}
#: Estilos de parágrafo em que a notação mora.
ESTILOS_DE_NOTACAO = ("notacao", "comentario")
_RE_LANCE_INTEIRO = re.compile(r"^" + _lance("lance") + r"$")
_RE_LETRA_DE_PECA = re.compile(r"^([" + _PECAS + r"])")
_RE_PROMOCAO = re.compile(r"=([" + _PECAS + r"])")
#: A tabela de grafias dos jogadores (ME-06 do motor de estrutura, M-16): a chave de índice
#: "Sobrenome, Prenome", o sobrenome, a inicial e as grafias impressas (as transliterações).
CAMINHO_DAS_GRAFIAS = Path(__file__).resolve().parents[1] / "dados" / "grafias_de_jogadores.json"


@functools.lru_cache(maxsize=1)
def grafias_de_jogadores() -> tuple[dict, ...]:
    """Os jogadores da tabela de grafias, como vieram do JSON."""
    dados = json.loads(CAMINHO_DAS_GRAFIAS.read_text(encoding="utf-8"))
    return tuple(dados["jogadores"])


def _jogadores_conhecidos() -> dict[str, str]:
    """Sobrenome → prenome, só dos sobrenomes de um jogador só na tabela (o nome público de antes)."""
    por_sobrenome: dict[str, list[str]] = {}
    for jogador in grafias_de_jogadores():
        por_sobrenome.setdefault(jogador["sobrenome"], []).append(jogador["chave"].partition(",")[2].strip())
    return {s: nomes[0] for s, nomes in por_sobrenome.items() if len(nomes) == 1}


#: Sobrenome → nome completo, para "Kasparov – Karpov" virar a chave de índice "Kasparov, Garry";
#: tirado da tabela de grafias, só com os sobrenomes que apontam um jogador só.
JOGADORES_CONHECIDOS = _jogadores_conhecidos()
# ----------------------------------------------------------------------
# Tokens
# ----------------------------------------------------------------------

# ----------------------------------------------------------------------
# Segmentos e a posição
# ----------------------------------------------------------------------

@dataclass
class Segmento:
    """Uma partida: os índices dos blocos que ela ocupa e o FEN de onde começa."""

    inicio: int
    fim: int                       # exclusivo
    fen_inicial: str = ""          # "" = posição inicial
    diagrama_id: str = ""
    aviso: str = ""                # "diagrama n não bate com a linha" quando ele re-sincronizou uma linha
    #: O diagrama do começo não é uma posição (FEN ilegível, dois reis, rei faltando, peão na
    #: primeira fila): os lances do segmento não andam, e nada vira posição inicial (M-49).
    sem_posicao: bool = False


#: O tabuleiro vazio, onde nenhum lance joga: a linha de um diagrama que não é posição.
_SEM_POSICAO = "8/8/8/8/8/8/8/8 w - - 0 1"
#: Quantos blocos depois do diagrama se leem para o lado, o número e o lance seguinte.
_BLOCOS_DEPOIS_DO_DIAGRAMA = 3


def fen_do_diagrama(blocos: Sequence[Bloco], i: int, replay: Any = None) -> str | None:
    """O FEN completo do diagrama `i` pelo `posicao_de_partida` do núcleo (M-49): o lado e o número
    do primeiro número de lance depois dele (pulando o hipotético e o que está entre parênteses), o
    roque inferido do rei e da torre nas casas de origem (anulado pelo texto vizinho), o en passant
    que o lance seguinte pede. Antes, todo diagrama virava "brancas a jogar, sem roque, lance 1".
    `None` quando o diagrama não é uma posição."""
    d = blocos[i]
    depois = []
    for k in range(i + 1, min(len(blocos), i + 1 + _BLOCOS_DEPOIS_DO_DIAGRAMA)):
        bloco = blocos[k]
        if isinstance(bloco, (Diagrama, Titulo)):
            break
        if isinstance(bloco, Paragrafo):
            depois.append(_texto_de_notacao(bloco) if e_notacao(bloco) else modelo.texto_de(bloco))
    texto = " ".join(depois)
    numero, lado = numero_depois_do_diagrama(texto)
    seguinte = next((t.texto for t in tokens(texto) if t.tipo == "lance"), "")
    antes = modelo.texto_de(blocos[i - 1]) if i > 0 and isinstance(blocos[i - 1], Paragrafo) else ""
    board = posicao_de_partida(d.fen, numero, lado, replay=replay, texto_vizinho=antes + " " + texto,
                               lance_seguinte=seguinte)
    return board.fen() if board is not None else None


def inventario_dos_blocos(blocos: Sequence[Bloco]):
    """O inventário da notação dos blocos (M-12): o idioma — num livro em português, `Cf3` é
    cavalo e `R` é rei; indeciso, o mapa inglês — e se o número sem ponto é a forma dominante."""
    return inventario([_texto_de_notacao(b) for b in blocos if e_notacao(b)])


def mapa_dos_blocos(blocos: Sequence[Bloco]) -> dict[str, str]:
    """O mapa do idioma da notação dos blocos (`inventario_dos_blocos`)."""
    return dict(inventario_dos_blocos(blocos).mapa)


def e_notacao(bloco: Bloco) -> bool:
    """O bloco é uma linha de jogo: parágrafo de notação, ou com trechos `lance` marcados."""
    if not isinstance(bloco, Paragrafo) or isinstance(bloco, Titulo):
        return False
    return bloco.estilo in ESTILOS_DE_NOTACAO or any(t.papel == "lance" for t in bloco.trechos)


def _texto_de_notacao(bloco: Paragrafo) -> str:
    """O texto do parágrafo, com o que não é lance apagado em branco quando só os trechos `lance` contam."""
    if bloco.estilo in ESTILOS_DE_NOTACAO:
        return modelo.texto_de(bloco)
    partes: list[str] = []
    for t in bloco.trechos:
        texto = t.texto if t.papel == "lance" else " " * len(t.texto)
        partes.append(("\n" if t.quebra_antes else "") + texto)
    return "".join(partes)


def _tokens_ancorados(bloco: Paragrafo, inv) -> list:
    """Os tokens do parágrafo de notação sem o lance que não é ancorado (M-50): a casa em prosa,
    o `/X`, o lance solto numa frase — ele fica no texto, e não anda na linha."""
    texto = _texto_de_notacao(bloco)
    toks = tokens(texto, mapa=inv.mapa, numero_sem_ponto=inv.numero_sem_ponto)
    return [t for t, sim in zip(toks, ancorados(texto, toks)) if sim or t.tipo != "lance"]


#: A memória dos segmentos por capítulo (M-82): a posição do cursor, o diagrama dos lances e a
#: legenda pedem os segmentos a cada chamada, e o maior capítulo do Dvoretsky custava 1 s.
_MEMORIA_DOS_SEGMENTOS: dict = {}


def _assinatura(blocos: Sequence[Bloco]) -> tuple:
    """O que os segmentos e a árvore leem de cada bloco: muda quando o texto muda."""
    return tuple((type(b).__name__, b.id, getattr(b, "fen", None) or modelo.texto_de(b),
                  getattr(b, "estilo", "")) for b in blocos)


def segmentos(blocos: Sequence[Bloco]) -> list[Segmento]:
    """
    As partidas de um capítulo (§11.3): uma começa num `Titulo`, num `1.` das brancas
    depois de já haver lances, ou num `Diagrama` cujo FEN não bate com a linha (aí a
    linha re-sincroniza a partir dele).
    """
    chave = _assinatura(blocos)
    guardados = _MEMORIA_DOS_SEGMENTOS.get(chave)
    if guardados is None:
        guardados = _segmentos(blocos)
        if len(_MEMORIA_DOS_SEGMENTOS) >= _TETO_DA_MEMORIA:
            _MEMORIA_DOS_SEGMENTOS.pop(next(iter(_MEMORIA_DOS_SEGMENTOS)))
        _MEMORIA_DOS_SEGMENTOS[chave] = guardados
    return [replace(s) for s in guardados]                    # cópias: quem chama pode mexer


def _segmentos(blocos: Sequence[Bloco]) -> list[Segmento]:
    saida: list[Segmento] = []
    atual: Segmento | None = None
    inv = inventario_dos_blocos(blocos)
    linha = Linha(mapa=inv.mapa)
    houve_lance = False

    def abrir(i: int, fen: str = "", diagrama_id: str = "", aviso: str = "",
              sem_posicao: bool = False) -> None:
        nonlocal atual, houve_lance
        if atual is not None:
            atual.fim = i
            if atual.fim > atual.inicio:
                saida.append(atual)
        atual = Segmento(inicio=i, fim=i, fen_inicial=fen, diagrama_id=diagrama_id, aviso=aviso,
                         sem_posicao=sem_posicao)
        linha.reiniciar(_SEM_POSICAO if sem_posicao else fen)
        houve_lance = False

    for i, bloco in enumerate(blocos):
        if isinstance(bloco, Titulo):
            abrir(i)
            continue
        if isinstance(bloco, Diagrama):
            posicao = _posicao_do_fen(bloco.fen)
            if atual is None or posicao != linha.board.board_fen():
                aviso = ""
                if atual is not None and houve_lance:
                    rotulo = f"diagrama {bloco.numero}" if bloco.numero is not None else f"diagrama {bloco.id}"
                    aviso = f"{rotulo} não bate com a linha; a linha continua dele"
                fen = fen_do_diagrama(blocos, i)
                abrir(i, fen or bloco.fen, bloco.id, aviso, sem_posicao=fen is None)
            continue
        if not e_notacao(bloco):
            continue
        if atual is None:
            abrir(i)
        for token in _tokens_ancorados(bloco, inv):
            # O lance da variante não anda no tabuleiro da linha (RG-11, R-30): era ele que
            # fazia o diagrama seguinte "não bater", e a partida se partir ao meio.
            if token.tipo == "numero" and token.numero == 1 and token.lado == "w" and houve_lance \
                    and linha.profundidade == 0:
                abrir(i)
            elif token.tipo == "abre":
                linha.abre()
            elif token.tipo == "fecha":
                linha.fecha()
            elif token.tipo == "lance":
                houve_lance = True
                linha.jogar(token.texto)
    if atual is not None:
        atual.fim = len(blocos)
        if atual.fim > atual.inicio:
            saida.append(atual)
    return saida


@dataclass
class Posicao:
    """O que `posicao_apos` devolve; desempacota em `(board, lado, erro)`."""

    board: Any
    lado: str
    erro: str | None
    avisos: list[str] = field(default_factory=list)
    numero: int = 1

    def __iter__(self):
        yield self.board
        yield self.lado
        yield self.erro

    @property
    def fen(self) -> str:
        return self.board.fen()


def posicao_apos(blocos: Sequence[Bloco], ate: tuple[int, int]) -> Posicao:
    """
    A posição da linha que contém o cursor `ate = (índice do bloco, deslocamento)`
    (§11.3): percorre o segmento do cursor com a pilha de variantes e para no cursor
    (ou no primeiro lance ilegal, que vira `erro`). O `lado` é quem joga na posição.
    """
    i_alvo, desloc_alvo = ate
    segmento = next((s for s in segmentos(blocos) if s.inicio <= i_alvo < s.fim), None)
    if segmento is None:
        return Posicao(_novo_board(""), "w", None, ["o cursor não está numa linha de jogo"])
    if segmento.sem_posicao:
        return Posicao(_novo_board(_SEM_POSICAO), "w", None, ["o diagrama não é uma posição"])
    avisos: list[str] = [segmento.aviso] if segmento.aviso else []
    # A posição é a do último passo da árvore do núcleo antes do cursor, dentro do segmento (M-82):
    # o número que volta, o parêntese, o rótulo e a hipótese já foram decididos por ela.
    saida, indices = _arvore_dos_blocos(blocos)
    board, erro = None, None
    for item, inicio, tabuleiro, falhou in saida.percurso:
        i = indices[item]
        if i < segmento.inicio or i > i_alvo:
            continue
        if i == i_alvo and inicio >= desloc_alvo:
            continue
        board, erro = tabuleiro, (falhou or None)
    if board is None:
        board = Linha(segmento.fen_inicial).board
    board = board.copy()
    return Posicao(board, "w" if board.turn else "b", erro, avisos, board.fullmove_number)


# ----------------------------------------------------------------------
# Validação
# ----------------------------------------------------------------------

@dataclass
class Problema:
    i_bloco: int
    bloco_id: str
    inicio: int
    fim: int
    texto: str
    sugestao: str
    mensagem: str


def melhor_lance_legal(board: Any, lido: str, confiancas: Sequence[float] | None = None) -> tuple:
    """O melhor lance legal do núcleo (`replay.melhor_lance_legal`), **com** o desempate pelo
    prefixo: o texto digitado precisa dele (`Bb6` → `Bb5`, e não `Ba6`), e a leitura do OCR não."""
    return _melhor_lance_legal(board, lido, confiancas, desempate_por_prefixo=True)


#: Os códigos da árvore que o "Validar" mostra (os que apontam erro num lance).
CODIGOS_DO_VALIDAR = ("lance_ilegal", "numero_fora_de_ordem", "lance_ambiguo")


def _itens_dos_blocos(blocos: Sequence[Bloco]) -> tuple[list, list[int]]:
    """Os itens neutros do capítulo, para a árvore do núcleo, e o índice do bloco de cada item.
    Entram os títulos, os diagramas e **todos** os parágrafos, como no motor (ME-08a, M-40): a prosa
    entre os lances diz à árvore onde a partida começa (o cabeçalho, o rótulo do exercício) e o que é
    hipótese — só com os parágrafos de notação, o "Validar" do Dvoretsky importado jogava 72,6% do
    que o motor joga no mesmo livro. O parágrafo de notação entra pelo texto de notação (no `corpo`
    com trechos `lance` marcados, só os lances); o resto, pelo texto inteiro."""
    from core.estrutura.itens import ItemDeDiagrama, ItemDeTexto, ItemDeTitulo, Sinais

    itens, indices = [], []
    for i, bloco in enumerate(blocos):
        if isinstance(bloco, Titulo):
            itens.append(ItemDeTitulo(modelo.texto_de(bloco), bloco.nivel, None))
        elif isinstance(bloco, Diagrama):
            itens.append(ItemDeDiagrama(bloco.fen, None, "", "", "", "", (), None))
        elif isinstance(bloco, Paragrafo):
            sinais = Sinais(None, None, None, None, "", "editor", bloco.estilo)
            texto = _texto_de_notacao(bloco) if e_notacao(bloco) else modelo.texto_de(bloco)
            itens.append(ItemDeTexto(texto, (0, i), sinais))
        else:
            continue
        indices.append(i)
    return itens, indices


#: A memória por capítulo (M-82): a árvore de um capítulo se recalcula só quando o texto muda, e o
#: "Validar", a posição do cursor e a legenda não pagam o livro inteiro a cada chamada.
_MEMORIA_DA_ARVORE: dict = {}
_TETO_DA_MEMORIA = 8
#: A memória é lida e gravada também pela tarefa do livro inteiro (M-67), fora da thread do Tk.
_TRAVA_DA_MEMORIA = threading.Lock()


def _arvore_dos_blocos(blocos: Sequence[Bloco], notacao=None):
    from core.estrutura import arvore

    itens, indices = _itens_dos_blocos(blocos)
    chave = (tuple((type(item).__name__, getattr(item, "texto", None) or getattr(item, "fen", ""))
                   for item in itens), tuple(indices),
             (notacao.idioma, notacao.numero_sem_ponto) if notacao is not None else None)
    with _TRAVA_DA_MEMORIA:
        saida = _MEMORIA_DA_ARVORE.get(chave)
    if saida is None:
        saida = arvore.arvore_do_livro(itens, notacao=notacao, percurso=True)
        with _TRAVA_DA_MEMORIA:
            if len(_MEMORIA_DA_ARVORE) >= _TETO_DA_MEMORIA:
                _MEMORIA_DA_ARVORE.pop(next(iter(_MEMORIA_DA_ARVORE)))
            _MEMORIA_DA_ARVORE[chave] = saida
    return saida, indices


def validar(blocos: Sequence[Bloco], *, notacao=None,
            intervalo: tuple[int, int] | None = None) -> list[Problema]:
    """
    Os lances que não jogam, pela árvore do núcleo (M-82): o lance ilegal com a proposta da M-21
    ("talvez"), o número fora de ordem e o lance ambíguo. A linha que falha fica abandonada até um
    número que case, e não acusa o lance seguinte por arrasto nem segue sobre a proposta. Não
    corrige nada.

    `notacao` é o inventário do **livro** (o idioma da notação se vota por livro, e o "Validar"
    roda por capítulo); `intervalo = (primeiro, último)` filtra os problemas por bloco — o
    "Validar seleção" valida o capítulo e filtra, porque a seleção no meio de uma partida não tem
    posição.
    """
    saida, indices = _arvore_dos_blocos(blocos, notacao)
    problemas: list[Problema] = []
    for suspeita in saida.suspeitas:
        if suspeita.codigo not in CODIGOS_DO_VALIDAR:
            continue
        i = indices[suspeita.ancora.item]
        if intervalo is not None and not intervalo[0] <= i <= intervalo[1]:
            continue
        bloco = blocos[i]
        if not e_notacao(bloco):
            # A prosa entra na árvore (ME-08a) para dizer onde a partida começa e o que é hipótese, mas
            # o "Validar" acusa só o parágrafo de notação — o que o livro ou o usuário disse ser lance.
            continue
        texto = _texto_de_notacao(bloco)[suspeita.ancora.inicio:suspeita.ancora.fim]
        sugestao = saida.propostas.get(suspeita.id, "")
        mensagem = suspeita.mensagem + (f"; talvez {sugestao}" if sugestao else "")
        problemas.append(Problema(i, bloco.id, suspeita.ancora.inicio, suspeita.ancora.fim, texto,
                                  sugestao, mensagem))
    problemas.sort(key=lambda p: (p.i_bloco, p.inicio))
    return problemas


def problemas_do_livro(foto: Sequence[tuple[str, Sequence[Bloco]]], *,
                       notacao=None) -> list[tuple[str, Problema]]:
    """O "Validar notação do livro" sem Tk (ME-08a do motor de estrutura, M-67): a `foto` são
    `(arquivo, blocos)` de cada capítulo — só os blocos, que a tarefa recebe copiados na thread da
    interface —, e a volta, `(arquivo, problema)` na ordem do livro. O idioma da notação é do livro
    inteiro (M-12)."""
    foto = [(arquivo, list(blocos)) for arquivo, blocos in foto]
    if notacao is None:
        notacao = inventario_dos_blocos([b for _arquivo, blocos in foto for b in blocos])
    return [(arquivo, p) for arquivo, blocos in foto for p in validar(blocos, notacao=notacao)]


# ----------------------------------------------------------------------
# Figurinas e letras
# ----------------------------------------------------------------------

def _trocar_pecas(lance: str, de: dict[str, str]) -> str:
    return "".join(de.get(c, c) for c in lance)


def para_letras(texto: str, de: str = "figurinas", idioma: str = "en") -> str:
    """
    Os lances de `texto` com as peças em letras do `idioma` (`en` KQRBN, `pt` RDTBC…);
    `de` diz o que o texto usa hoje: `"figurinas"` ou um idioma. Só toca nos tokens de
    lance — a prosa fica.
    """
    letras = LETRAS.get(idioma, LETRAS["en"])
    if de == "figurinas":
        mapa = {fig: letras["KQRBN".index(letra)] for fig, letra in FIGURINAS.items()}
    else:
        origem = LETRAS.get(de, LETRAS["en"])
        mapa = {origem[k]: letras[k] for k in range(5)}
    return _sobre_os_lances(texto, lambda lance: _trocar_pecas(lance, mapa), origem_em_letras=de != "figurinas",
                            letras_de_origem=LETRAS.get(de, LETRAS["en"]) if de != "figurinas" else "")


def para_figurinas(texto: str, de: str = "en") -> str:
    """O inverso: as letras do idioma `de` viram figurinas brancas (a leitura aceita as pretas)."""
    origem = LETRAS.get(de, LETRAS["en"])
    mapa = {origem[k]: FIGURINA_DA_LETRA["KQRBN"[k]] for k in range(5)}
    return _sobre_os_lances(texto, lambda lance: _trocar_pecas(lance, mapa), origem_em_letras=True,
                            letras_de_origem=origem)


def _sobre_os_lances(texto: str, funcao, origem_em_letras: bool, letras_de_origem: str) -> str:
    """Aplica `funcao` a cada token de lance; num idioma com peças fora de KQRBN, os tokens são achados com elas."""
    if origem_em_letras and letras_de_origem and letras_de_origem != "KQRBN":
        traduzido = _para_en(texto, letras_de_origem)
        posicoes = [(t.inicio, t.fim) for t in tokens(traduzido) if t.tipo == "lance"]
    else:
        posicoes = [(t.inicio, t.fim) for t in tokens(texto) if t.tipo == "lance"]
    partes: list[str] = []
    pos = 0
    for ini, fim in posicoes:
        partes.append(texto[pos:ini])
        partes.append(funcao(texto[ini:fim]))
        pos = fim
    partes.append(texto[pos:])
    return "".join(partes)


def _para_en(texto: str, letras: str) -> str:
    """As iniciais de peça de outro idioma como se fossem inglesas, para `tokens` as achar (mesmo comprimento)."""
    mapa = {letras[k]: "KQRBN"[k] for k in range(5)}
    saida = []
    for m in re.finditer(r"\S+|\s+", texto):
        palavra = m.group(0)
        if palavra.strip():
            candidato = "".join(mapa.get(c, c) for c in palavra)
            if candidato != palavra and any(t.tipo == "lance" for t in tokens(candidato)):
                palavra = candidato
        saida.append(palavra)
    return "".join(saida)


def figurina_ao_digitar(paragrafo: Paragrafo, deslocamento: int, idioma: str = "en") -> bool:
    """
    Ao fechar um token que parece lance em `notacao`/`comentario` (§11.5): a letra da
    peça vira figurina no token que termina em `deslocamento`. `False` em `corpo` ou
    quando não há o que trocar.
    """
    if paragrafo.estilo not in ESTILOS_DE_NOTACAO:
        return False
    texto = modelo.texto_de(paragrafo)
    letras = LETRAS.get(idioma, LETRAS["en"])
    alvo = next((t for t in tokens(_para_en(texto[:deslocamento], letras)) if t.tipo == "lance"
                 and t.fim == deslocamento), None)
    if alvo is None:
        return False
    original = texto[alvo.inicio:alvo.fim]
    novo = para_figurinas(original, idioma)
    if novo == original:
        return False
    _substituir_no_paragrafo(paragrafo, alvo.inicio, alvo.fim, novo)
    return True


def _substituir_no_paragrafo(paragrafo: Paragrafo, ini: int, fim: int, novo: str) -> None:
    """Troca o texto entre `ini` e `fim` (posições do bloco) mantendo o formato do trecho."""
    pos = 0
    for trecho in paragrafo.trechos:
        comprimento = len(trecho.texto) + (1 if trecho.quebra_antes else 0)
        inicio_do_texto = pos + (1 if trecho.quebra_antes else 0)
        if inicio_do_texto <= ini and fim <= inicio_do_texto + len(trecho.texto):
            a, b = ini - inicio_do_texto, fim - inicio_do_texto
            trecho.texto = trecho.texto[:a] + novo + trecho.texto[b:]
            return
        pos += comprimento
    # atravessa trechos: aplica no texto inteiro e reparte pelo primeiro
    modelo.aplicar_formato(paragrafo, ini, fim)
    pos = 0
    for k, trecho in enumerate(paragrafo.trechos):
        inicio_do_texto = pos + (1 if trecho.quebra_antes else 0)
        if inicio_do_texto == ini:
            trecho.texto = novo
            fim_k = k
            while fim_k + 1 < len(paragrafo.trechos) and pos + len(trecho.texto) < fim:
                paragrafo.trechos.pop(fim_k + 1)
                fim_k += 1
            return
        pos += len(trecho.texto) + (1 if trecho.quebra_antes else 0)


# ----------------------------------------------------------------------
# Marcar lances, NAGs, jogador e abertura
# ----------------------------------------------------------------------

def marcar_lances(blocos: Sequence[Bloco]) -> int:
    """`papel="lance"` em todo token de lance dos parágrafos de notação; devolve quantos."""
    n = 0
    for bloco in blocos:
        if not isinstance(bloco, Paragrafo) or isinstance(bloco, Titulo) or bloco.estilo not in ESTILOS_DE_NOTACAO:
            continue
        texto = modelo.texto_de(bloco)
        for token in reversed(tokens(texto)):
            if token.tipo != "lance":
                continue
            modelo.aplicar_formato(bloco, token.inicio, token.fim, papel="lance")
            n += 1
    return n


def marcar_nags(blocos: Sequence[Bloco]) -> tuple[int, list[str]]:
    """
    `papel="nag"` + `nag` no que veio digitado (ou do OCR) quando o símbolo é unívoco;
    devolve `(quantos, os ambíguos encontrados)` — `=` e `∞` ficam para o usuário.
    """
    n = 0
    ambiguos: list[str] = []
    for bloco in blocos:
        if not isinstance(bloco, Paragrafo) or isinstance(bloco, Titulo) or bloco.estilo not in ESTILOS_DE_NOTACAO:
            continue
        texto = modelo.texto_de(bloco)
        for token in reversed(tokens(texto)):
            if token.tipo != "nag":
                continue
            codigo = None if token.ambiguo else codigo_nag(token.texto)
            if token.texto in NAGS_AMBIGUOS or codigo is None:
                if token.texto not in ambiguos:
                    ambiguos.append(token.texto)
                continue
            modelo.aplicar_formato(bloco, token.inicio, token.fim, papel="nag", nag=codigo)
            n += 1
    return n, ambiguos


@dataclass
class Sugestao:
    i_bloco: int
    inicio: int
    fim: int
    texto: str
    papel: str            # "jogador" | "abertura"
    chave: str


def chave_de_jogador(nome: str, conhecidos: dict[str, str] | None = None) -> str:
    """A chave de índice de um nome impresso: "Garry Kasparov", "G.Kasparov", "Kasparov,G" e
    "Kasparov" → "Kasparov, Garry". `conhecidos` (sobrenome → prenome, os nomes que o usuário já
    marcou no capítulo) vence; depois, a tabela de grafias (M-16), que forma a chave só quando o
    sobrenome impresso — com a inicial ou o prenome, se houver — aponta um jogador só: "Polgar" sem
    inicial são três, e não tem chave (devolve ""); "Aljechin" é "Alekhine, Alexander". O nome que a
    tabela não conhece fica como antes: "Prenome Sobrenome" vira "Sobrenome, Prenome", e o resto
    volta como veio."""
    nome = nome.strip()
    sobrenome, inicial, prenome = _partes_do_nome(nome)
    if conhecidos and sobrenome in conhecidos and not inicial:
        return f"{sobrenome}, {conhecidos[sobrenome]}"
    candidatos = [j for j in grafias_de_jogadores() if sobrenome in j["grafias"]]
    if prenome:
        candidatos = [j for j in candidatos if j["chave"].partition(",")[2].strip().split()[:1] == [prenome]]
    elif inicial:
        candidatos = [j for j in candidatos if j["inicial"] == inicial]
    if len(candidatos) == 1:
        return candidatos[0]["chave"]
    if candidatos:
        return ""
    if "," in nome:
        return nome
    partes = nome.split()
    if len(partes) >= 2:
        return f"{partes[-1]}, {' '.join(partes[:-1])}"
    return nome


_RE_INICIAIS_ANTES = re.compile(r"^((?:[A-ZÀ-Þ]\.\s?-?)+)\s*(\S.*)$")


def _partes_do_nome(nome: str) -> tuple[str, str, str]:
    """`(sobrenome, inicial, prenome)` de um nome impresso; a inicial e o prenome vazios quando o
    nome não os traz."""
    if "," in nome:
        sobrenome, _sep, resto = nome.partition(",")
        resto = resto.strip().rstrip(".")
        if resto and len(resto.replace(".", "")) <= 2:
            return sobrenome.strip(), resto[0], ""
        return sobrenome.strip(), (resto[:1] if resto else ""), resto.split()[0] if resto else ""
    m = _RE_INICIAIS_ANTES.match(nome)
    if m is not None:
        return m.group(2).strip(), m.group(1)[0], ""
    partes = nome.split()
    if len(partes) >= 2:
        return partes[-1], partes[0][0], partes[0]
    return nome, "", ""


def sugerir_jogadores_e_aberturas(blocos: Sequence[Bloco]) -> list[Sugestao]:
    """
    Os cabeçalhos "Nome – Nome" (título ou `cabecalho-diagrama`) viram sugestões de
    `papel="jogador"` com a chave de índice; um "[B90]" ou "(C42)" no mesmo cabeçalho vira
    `abertura` com o ECO. Nomes já marcados no capítulo ensinam a chave dos iguais.
    """
    conhecidos: dict[str, str] = {}
    for bloco in blocos:
        for t in modelo._todos_os_trechos(bloco):
            if t.papel == "jogador" and t.chave and "," in t.chave:
                sobrenome, _, nome = t.chave.partition(",")
                conhecidos[sobrenome.strip()] = nome.strip()
    saida: list[Sugestao] = []
    for i, bloco in enumerate(blocos):
        if not isinstance(bloco, Paragrafo):
            continue
        if not (isinstance(bloco, Titulo) or bloco.estilo in ("cabecalho-diagrama", "legenda")):
            continue
        texto = modelo.texto_de(bloco)
        m = _RE_CABECALHO.match(texto)
        if m:
            for grupo in ("a", "b"):
                nome = m.group(grupo).strip()
                if not nome or nome[0].islower() or any(c.isdigit() for c in nome):
                    continue
                saida.append(Sugestao(i, m.start(grupo), m.start(grupo) + len(nome), nome, "jogador",
                                      chave_de_jogador(nome, conhecidos)))
        for eco in re.finditer(r"(?<![A-Za-z])([A-E]\d\d)(?![0-9])", texto):
            saida.append(Sugestao(i, eco.start(1), eco.end(1), eco.group(1), "abertura", eco.group(1)))
    return saida


def marcar_jogador_abertura(blocos: Sequence[Bloco], sugestoes: Iterable[Sugestao] | None = None) -> int:
    """Aplica as sugestões (todas, por padrão): `papel` e `chave` nos trechos; devolve quantas."""
    escolhidas = list(sugestoes) if sugestoes is not None else sugerir_jogadores_e_aberturas(blocos)
    n = 0
    for s in sorted(escolhidas, key=lambda x: (x.i_bloco, -x.inicio)):
        bloco = blocos[s.i_bloco]
        if not isinstance(bloco, Paragrafo):
            continue
        modelo.aplicar_formato(bloco, s.inicio, s.fim, papel=s.papel, chave=s.chave)
        n += 1
    return n


# ----------------------------------------------------------------------
# Legendas, referências, fontes
# ----------------------------------------------------------------------

alt_de = dialeto.alt_de

LEGENDA_DE_LADO = {"pt": {"w": "Brancas jogam", "b": "Pretas jogam"},
                   "en": {"w": "White to move", "b": "Black to move"}}


def legenda_de_lado(d: Diagrama, idioma: str = "pt") -> str:
    """"Brancas jogam"/"Pretas jogam" quando o lado é conhecido; vazio quando não (DEC-06)."""
    return LEGENDA_DE_LADO.get(idioma.split("-")[0].lower(), LEGENDA_DE_LADO["pt"]).get(d.lado, "")


def cabecalho_em_legenda(cap: Capitulo, i: int) -> Diagrama | None:
    """
    O `h2` (ou o parágrafo `cabecalho-diagrama`) em `i` vira a legenda do diagrama que
    vem depois dele — o cabeçalho da F67 —, e sai do capítulo. `None` se não há diagrama
    logo depois (só marcas de página e parágrafos vazios entre os dois).
    """
    if not 0 <= i < len(cap.blocos):
        return None
    cabecalho = cap.blocos[i]
    if not isinstance(cabecalho, Paragrafo):
        return None
    if not (isinstance(cabecalho, Titulo) or cabecalho.estilo in ("cabecalho-diagrama", "legenda")):
        return None
    for k in range(i + 1, len(cap.blocos)):
        bloco = cap.blocos[k]
        if isinstance(bloco, Diagrama):
            trechos = [Trecho(**{c: v for c, v in modelo.para_dict(t).items() if c != "tipo"})
                       for t in cabecalho.trechos if not t.nota]
            for t in trechos:
                t.quebra_antes = False
            bloco.legenda = (bloco.legenda + [Trecho(texto=" ")] if bloco.legenda else []) + trechos
            del cap.blocos[i]
            return bloco
        if isinstance(bloco, modelo.MarcaDePagina) or (isinstance(bloco, Paragrafo)
                                                      and not modelo.texto_de(bloco).strip()):
            continue
        return None
    return None


def texto_da_referencia(bloco: Bloco) -> str:
    """"Diagrama 12", "Figura 3", "Tabela 1" ou o texto do título — o que `Trecho.ref` mostra."""
    if isinstance(bloco, Titulo):
        return modelo.texto_de(bloco)
    for tipo, classe in (("diagrama", Diagrama), ("figura", modelo.Figura), ("tabela", modelo.Tabela)):
        if isinstance(bloco, classe):
            numero = getattr(bloco, "numero", None)
            return f"{modelo.ROTULOS_DE_OBJETO[tipo]} {numero if numero is not None else '?'}"
    return ""


def tipo_de_referencia(bloco: Bloco) -> str:
    if isinstance(bloco, Titulo):
        return "titulo"
    if isinstance(bloco, Diagrama):
        return "diagrama"
    if isinstance(bloco, modelo.Figura):
        return "figura"
    if isinstance(bloco, modelo.Tabela):
        return "tabela"
    return ""


def alvos_de_referencia(livro: Livro) -> list[tuple[str, str, str, str]]:
    """`(arquivo, id, tipo, rótulo)` de todo diagrama, figura, tabela e título do livro."""
    saida = []
    for cap in livro.capitulos:
        for bloco in modelo.blocos_do_capitulo(cap):
            tipo = tipo_de_referencia(bloco)
            if tipo:
                saida.append((cap.arquivo, bloco.id, tipo, texto_da_referencia(bloco)))
    return saida


def fonte_do_livro(livro: Livro, fonte: str) -> int:
    """Troca a fonte de diagrama de **todos** os diagramas (e dos trechos naquela família); devolve quantos."""
    n = 0
    for cap in livro.capitulos:
        for bloco in modelo.blocos_do_capitulo(cap):
            if isinstance(bloco, Diagrama) and bloco.fonte != fonte:
                bloco.fonte = fonte
                n += 1
        for t in modelo.trechos_do_capitulo(cap):
            if t.familia and t.familia != "simbolos" and t.familia != fonte and (
                    t.familia.endswith("-Diagram")):
                t.familia = fonte
                n += 1
    return n


def fonte_dos_simbolos_do_livro(livro: Livro, familia: str = "simbolos") -> int:
    """
    Põe (ou tira, com `familia=""`) a família `simbolos` em todo trecho que tem um
    caractere acima de `PISO_DO_SIMBOLO` — as figurinas e os sinais que a fonte do texto
    não desenha. Devolve quantos trechos mudaram.
    """
    n = 0
    for cap in livro.capitulos:
        for bloco in modelo.blocos_do_capitulo(cap):
            if not isinstance(bloco, Paragrafo):
                continue
            texto = modelo.texto_de(bloco)
            corridas = [(m.start(), m.end()) for m in re.finditer(r"[^\x00-῿]+", texto)]
            for ini, fim in reversed(corridas):
                if not any(ord(c) >= PISO_DO_SIMBOLO for c in texto[ini:fim]):
                    continue
                antes = [t.familia for t in bloco.trechos]
                modelo.aplicar_formato(bloco, ini, fim, familia=familia)
                if [t.familia for t in bloco.trechos] != antes:
                    n += 1
    return n


def diagrama_dos_lances(blocos: Sequence[Bloco], ate: tuple[int, int], **campos: Any) -> tuple[Diagrama, Posicao]:
    """Um `Diagrama` com a posição da linha do cursor e o lado **proposto** (`lado` fica gravado, §11.3)."""
    posicao = posicao_apos(blocos, ate)
    fen = posicao.board.fen()
    return Diagrama(fen=fen, lado=posicao.lado, **campos), posicao


# ----------------------------------------------------------------------
# Marcas e setas (ED-05b; §11.1)
# ----------------------------------------------------------------------

#: O aviso que fica no diagrama em modo `fonte` com marcas ou setas: o `div.diagrama` é
#: texto na fonte de diagrama, e não tem onde desenhar um anel nem uma seta.
AVISO_DE_MARCAS = "marcas e setas não saem em fonte"
_RE_CASA = re.compile(r"^[a-h][1-8]$")
_RE_SETA = re.compile(r"([a-h][1-8])\s*(?:-+>?|–|→|>|x)\s*([a-h][1-8])")


def casa_valida(nome: str) -> bool:
    return bool(_RE_CASA.match(nome or ""))


def analisar_marcas(texto: str) -> list[str]:
    """"e4 d5, F7" → `["e4", "d5", "f7"]` — sem repetir; o que não é casa é ignorado."""
    saida: list[str] = []
    for parte in re.split(r"[\s,;]+", (texto or "").strip().lower()):
        if casa_valida(parte) and parte not in saida:
            saida.append(parte)
    return saida


def analisar_setas(texto: str) -> list[tuple[str, str]]:
    """"g1-f3 e2→e4, c6xd4" → `[("g1", "f3"), ("e2", "e4"), ("c6", "d4")]` — sem repetir nem seta parada."""
    saida: list[tuple[str, str]] = []
    for m in _RE_SETA.finditer((texto or "").lower()):
        par = (m.group(1), m.group(2))
        if par[0] != par[1] and par not in saida:
            saida.append(par)
    return saida


def texto_das_marcas(d: Diagrama) -> str:
    return " ".join(d.marcas)


def texto_das_setas(d: Diagrama) -> str:
    return " ".join(f"{de}-{para}" for de, para in d.setas)


def conferir_marcas(d: Diagrama) -> Diagrama:
    """Põe (ou tira) o `AVISO_DE_MARCAS` conforme o modo e as marcas/setas; devolve o mesmo diagrama."""
    partes = [parte for parte in (d.aviso or "").split("; ") if parte and parte != AVISO_DE_MARCAS]
    if d.modo == "fonte" and (d.marcas or d.setas):
        partes.append(AVISO_DE_MARCAS)
    d.aviso = "; ".join(partes)
    return d


# ----------------------------------------------------------------------
# Legenda sugerida (ED-05b; §11.7)
# ----------------------------------------------------------------------

POSICAO_INICIAL = {"pt": "posição inicial", "en": "starting position"}
APOS = {"pt": "após", "en": "after"}


def _lado_do_numero_seguinte(blocos: Sequence[Bloco], i: int) -> str:
    """O lado que o primeiro número de lance depois do bloco `i` diz (no mesmo segmento), ou ""."""
    segmento = next((s for s in segmentos(blocos) if s.inicio <= i < s.fim), None)
    fim = segmento.fim if segmento is not None else len(blocos)
    for k in range(i + 1, fim):
        bloco = blocos[k]
        if isinstance(bloco, Diagrama):
            return ""
        if not e_notacao(bloco):
            continue
        for token in tokens(_texto_de_notacao(bloco)):
            if token.tipo == "numero":
                return token.lado
            if token.tipo == "lance":
                return ""
    return ""


def legenda_sugerida(blocos: Sequence[Bloco], i: int, idioma: str = "pt") -> tuple[str, str]:
    """
    `("Diagrama 12: após 23…♖xe4 — Pretas jogam", lado proposto)` para o diagrama em `i`.

    O lance é o último da linha antes do diagrama (com a pilha de variantes da
    `posicao_apos`); sem lance, "posição inicial" quando é ela, ou nada. O lado vem do
    número seguinte e, sem ele, da posição — e é **proposto**, não gravado.
    """
    d = blocos[i]
    if not isinstance(d, Diagrama):
        raise ValueError("o bloco não é um diagrama")
    idioma = idioma.split("-")[0].lower()
    idioma = idioma if idioma in LEGENDA_DE_LADO else "pt"
    posicao = posicao_apos(blocos, (i, 0))
    board = posicao.board
    corpo = ""
    if board.move_stack:
        antes = board.copy()
        movimento = antes.pop()
        san = antes.san(movimento)
        pontos = "." if antes.turn else "…"
        corpo = f"{APOS[idioma]} {antes.fullmove_number}{pontos}{para_figurinas(san, 'en')}"
    else:
        import chess

        if board.board_fen() == chess.STARTING_BOARD_FEN and _posicao_do_fen(d.fen) == chess.STARTING_BOARD_FEN:
            corpo = POSICAO_INICIAL[idioma]
    lado = _lado_do_numero_seguinte(blocos, i) or posicao.lado
    prefixo = f"Diagrama {d.numero}: " if d.numero is not None else ""
    if not prefixo and corpo:
        corpo = corpo[0].upper() + corpo[1:]
    texto = prefixo + corpo
    lado_txt = LEGENDA_DE_LADO[idioma].get(lado, "")
    if lado_txt:
        texto = (texto.rstrip(": ") + " — " if texto else "") + lado_txt
    return texto, lado


# ----------------------------------------------------------------------
# Chave de símbolos (ED-05b; §11.10)
# ----------------------------------------------------------------------

@dataclass
class SimboloUsado:
    simbolo: str
    codigo: int | None          # None para os ambíguos digitados (`=`, `∞`…)
    descricao: str
    quantos: int


def _descricao_da_barra(simbolo: str) -> str:
    for _familia, pares in nags.NAGS_POR_FAMILIA:
        for s, descricao in pares:
            if s == simbolo:
                return descricao
    return ""


def nags_usados(livro: Livro) -> list[SimboloUsado]:
    """
    Os NAGs do livro, na ordem do padrão: os **marcados** (`papel="nag"` com código) e os
    **digitados** (tokens `nag` das linhas de jogo que nenhum trecho marcado cobre). Os
    ambíguos digitados (`=`, `∞`) entram sem código, com o enunciado da barra rápida. A
    própria chave (`semantica="glossary"`) não conta.
    """
    por_codigo: dict[int, int] = {}
    simbolo_do_codigo: dict[int, str] = {}
    ambiguos: dict[str, int] = {}
    for cap in livro.capitulos:
        if cap.semantica == "glossary":
            continue
        for bloco in modelo.blocos_do_capitulo(cap):
            if not isinstance(bloco, Paragrafo):
                continue
            for t in bloco.trechos:
                if t.papel == "nag" and t.nag is not None and t.texto:
                    por_codigo[t.nag] = por_codigo.get(t.nag, 0) + 1
                    simbolo_do_codigo.setdefault(t.nag, t.texto)
            if not e_notacao(bloco):
                continue
            # o texto com os trechos marcados apagados em branco: só sobra o digitado
            texto = "".join((" " if t.quebra_antes else "") + (" " * len(t.texto) if t.papel == "nag" else t.texto)
                            for t in bloco.trechos)
            for token in tokens(texto):
                if token.tipo != "nag":
                    continue
                codigo = None if token.ambiguo else codigo_nag(token.texto)
                if codigo is None:
                    ambiguos[token.texto] = ambiguos.get(token.texto, 0) + 1
                else:
                    por_codigo[codigo] = por_codigo.get(codigo, 0) + 1
                    simbolo_do_codigo.setdefault(codigo, token.texto)
    saida: list[SimboloUsado] = []
    for nag in nags.TABELA:
        if nag.codigo in por_codigo:
            saida.append(SimboloUsado(simbolo_do_codigo.get(nag.codigo) or nag.simbolo, nag.codigo, nag.descricao,
                                      por_codigo[nag.codigo]))
    for _familia, pares in nags.NAGS_POR_FAMILIA:
        for simbolo, descricao in pares:
            if simbolo in ambiguos:
                saida.append(SimboloUsado(simbolo, None, descricao, ambiguos.pop(simbolo)))
    for simbolo, quantos in ambiguos.items():
        saida.append(SimboloUsado(simbolo, None, _descricao_da_barra(simbolo), quantos))
    return saida


TITULO_DA_CHAVE = {"pt": "Chave de símbolos", "en": "Key to symbols"}
SEM_SIMBOLOS = {"pt": "(nenhum símbolo de xadrez no livro)", "en": "(no chess symbols in the book)"}


def chave_de_simbolos(livro: Livro, arquivo: str | None = None, idioma: str = "pt") -> Capitulo:
    """
    A página da chave (§11.10): `semantica="glossary"` (`<body epub:type="glossary">`),
    um parágrafo `p.chave` por NAG usado — o símbolo como trecho `papel="nag"` com o
    código (na fonte de símbolos quando a do texto não o desenha) e o enunciado de
    `nags.rotulo`, na ordem do padrão. Uma chave que já existe é **refeita** no lugar;
    senão o capítulo entra no fim do livro. Devolve o capítulo.
    """
    idioma = idioma.split("-")[0].lower()
    idioma = idioma if idioma in TITULO_DA_CHAVE else "pt"
    usados = nags_usados(livro)
    blocos: list[Bloco] = [Titulo(trechos=[Trecho(texto=TITULO_DA_CHAVE[idioma])], nivel=1)]
    if not usados:
        blocos.append(Paragrafo(trechos=[Trecho(texto=SEM_SIMBOLOS[idioma])]))
    for usado in usados:
        familia = "simbolos" if any(ord(c) >= PISO_DO_SIMBOLO for c in usado.simbolo) else ""
        simbolo = Trecho(texto=usado.simbolo, papel="nag", nag=usado.codigo, familia=familia)
        if usado.codigo is not None:
            rotulo = nags.rotulo(nags.POR_CODIGO[usado.codigo])
            enunciado = rotulo.split(maxsplit=2)[2] if len(rotulo.split(maxsplit=2)) == 3 else usado.descricao
            resto = f"\u2003{enunciado} (${usado.codigo})"
        else:
            resto = f"\u2003{usado.descricao}"
        blocos.append(Paragrafo(trechos=[simbolo, Trecho(texto=resto)], classe="chave"))
    existente = next((c for c in livro.capitulos if c.semantica == "glossary"), None)
    if existente is not None:
        existente.blocos = blocos
        existente.titulo = TITULO_DA_CHAVE[idioma]
        return existente
    from core.editor import livro_ops

    vizinho = livro.capitulos[-1] if livro.capitulos else None
    if arquivo is None:
        pasta = vizinho.arquivo.rsplit("/", 1)[0] + "/" if vizinho is not None and "/" in vizinho.arquivo else ""
        arquivo = livro_ops.nome_livre(livro, f"{pasta}chave-de-simbolos.xhtml")
    cap = Capitulo(arquivo=arquivo, titulo=TITULO_DA_CHAVE[idioma], blocos=blocos, semantica="glossary",
                   folhas=list(vizinho.folhas) if vizinho is not None else list(livro.folhas[:1]),
                   idioma=vizinho.idioma if vizinho is not None else "")
    livro.capitulos.append(cap)
    return cap


__all__ = ["Token", "tokens", "lance_em_san", "Segmento", "segmentos", "Posicao", "posicao_apos", "Problema",
           "validar", "melhor_lance_legal", "custo_da_troca", "para_letras", "para_figurinas", "e_notacao",
           "figurina_ao_digitar", "marcar_lances", "marcar_nags", "Sugestao", "sugerir_jogadores_e_aberturas",
           "marcar_jogador_abertura", "chave_de_jogador", "alt_de", "legenda_de_lado", "cabecalho_em_legenda",
           "texto_da_referencia", "tipo_de_referencia", "alvos_de_referencia", "fonte_do_livro",
           "fonte_dos_simbolos_do_livro", "diagrama_dos_lances", "FIGURINAS", "LETRAS", "JOGADORES_CONHECIDOS",
           "NAGS_AMBIGUOS", "ESTILOS_DE_NOTACAO", "AVISO_DE_MARCAS", "casa_valida", "analisar_marcas",
           "analisar_setas", "texto_das_marcas", "texto_das_setas", "conferir_marcas", "legenda_sugerida",
           "SimboloUsado", "nags_usados", "chave_de_simbolos", "TITULO_DA_CHAVE"]
