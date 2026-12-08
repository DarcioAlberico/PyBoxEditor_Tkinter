"""O motor de estrutura, a porta única: `estruturar(itens, ...)` (ME-04c, M-39, M-65; §4.2 da spec).

**Por que existe.** A árvore de cada partida (`arvore.py`) é o trabalho; quem a consome — a fachada
editorial, o documento reaberto, depois a exportação e o editor — precisa de uma chamada só, com o
modo, o cancelamento e o progresso, que devolva a `EstruturaDoLivro` inteira: as partidas, as
suspeitas, as contagens e a **marca de estrutura** de cada parágrafo (a função de xadrez dele, da
árvore: §4.6c (b) e (c)). A marca nunca muda o texto (invariante 22), e a estrutura toda é derivada:
recalcula-se do livro (invariante 24).

**Os modos** (§4.4): `desligado` é o padrão e não chama nada; `marcar` grava as marcas. `propor` e
`aplicar` são de fases que ainda não mediram as regras delas, e não existem aqui.

**O cancelamento** se chama antes de cada item e de cada partida, sempre fora de qualquer guarda do
núcleo: o `Cancelled` de quem chama atravessa o motor sem virar `erro_interno` (M-65). O erro dentro
de um item deixa a partida dele `parcial`/`erro_interno` (a guarda está na árvore); o erro aqui fora
sobe, e quem chama degrada para o `desligado`.
"""

from __future__ import annotations

import contextlib
import dataclasses
import gc
import re
from typing import Callable, Iterator, Optional, Sequence

from core.estrutura import cabecalho
from core.estrutura.arvore import arvore_do_livro
from core.estrutura.funcoes import funcao_do_item
from core.estrutura.itens import Ancora, ItemDeTexto, ItemDeTitulo, contexto_local
from core.estrutura.ligacao import ligar
from core.estrutura.modelo import CampoDoCabecalho, EstruturaDoLivro, MarcaDeEstrutura
from core.estrutura.replay import ancorados
from core.estrutura.tokens import tokens

#: Os modos que existem; outro valor nas preferências vira `desligado` (M-39). O `propor` (ME-08b) é
#: o `marcar` mais as suspeitas na fila: o motor faz o mesmo trabalho, e quem monta a fila as lê.
MODOS = ("desligado", "marcar", "propor")
#: De onde a marca veio (o `sinal` da §4.5): a árvore do replay.
SINAL_DA_ARVORE = "arvore"
_RE_PALAVRA = re.compile(r"[^\W\d_]+")


def estruturar(itens: Sequence, *, idioma: str, modo: str, cancelar: Optional[Callable[[], None]] = None,
               progresso: Optional[Callable[[int, int], None]] = None) -> EstruturaDoLivro:
    """A estrutura dos itens (a lista inteira de um livro ou de um trecho). `idioma` é o da prosa;
    o da notação sai do inventário de letras do livro (M-12). `cancelar` se chama a cada item e a
    cada partida; `progresso(feitos, total)`, a cada item."""
    if modo not in MODOS:
        raise ValueError(f"modo do motor de estrutura desconhecido: {modo!r}")
    if modo == "desligado":
        return EstruturaDoLivro()
    with sem_coletor_de_ciclos():
        return _estruturar(itens, idioma=idioma, modo=modo, cancelar=cancelar, progresso=progresso)


@contextlib.contextmanager
def sem_coletor_de_ciclos() -> Iterator[None]:
    """O coletor de ciclos desligado enquanto o motor roda (L-16). A árvore guarda dezenas de milhares
    de nós, tabuleiros e lances vivos até o fim, e cada coleta completa percorre todos eles e os itens
    do livro: no Dvoretsky eram 4 coletas e 0,55 s dos 5,9 s, sem nada para recolher (o pico do
    `tracemalloc` é o mesmo, 139 MB). O que se solta por contagem de referências continua se soltando;
    o coletor volta ao estado de antes na saída, também no cancelamento e no erro."""
    ligado = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        if ligado:
            gc.enable()


def _estruturar(itens: Sequence, *, idioma: str, modo: str, cancelar: Optional[Callable[[], None]],
                progresso: Optional[Callable[[int, int], None]]) -> EstruturaDoLivro:
    total = len(itens)
    feitos = [0]

    def a_cada_item() -> None:
        if cancelar is not None:
            cancelar()
        if progresso is not None:
            progresso(feitos[0], total)
        feitos[0] += 1

    replay = arvore_do_livro(itens, idioma=idioma, modo=modo, cancelar=a_cada_item)
    for _partida in replay.partidas:
        if cancelar is not None:
            cancelar()
    # A marca da árvore, e por cima dela o que a árvore não vê (ME-06): a legenda sem marca, o
    # cabeçalho de partida pela gramática e, na camada, pela tipografia (M-15, M-16).
    marcas = {k: marca for k, item in enumerate(itens)
              if (marca := funcao_do_item(item, marca_do_item(item, replay.criados.get(k), replay.proporcoes.get(k)),
                                          idioma)) is not None}
    partidas, marcas = cabecalhos_das_partidas(itens, replay.partidas, marcas)
    # A ligação de cada figura (ME-05b): só sugere, nunca escreve na figura.
    ligacoes, da_ligacao = ligar(itens, replay)
    suspeitas = tuple(sorted(replay.suspeitas + da_ligacao,
                             key=lambda s: (s.ancora.pagina, s.ancora.item, s.ancora.inicio, s.codigo)))
    contagens = dict(replay.contagens)
    for suspeita in da_ligacao:
        contagens[suspeita.codigo] = contagens.get(suspeita.codigo, 0) + 1
    if progresso is not None:
        progresso(total, total)
    return EstruturaDoLivro(partidas=partidas, ligacoes=ligacoes, exercicios=replay.exercicios,
                            suspeitas=suspeitas, marcas=marcas, contagens=contagens)


#: Quantos itens depois do cabeçalho a partida dele pode começar (o cabeçalho, a figura, a legenda,
#: o enunciado): mais longe que isso, o cabeçalho não é desta partida.
ITENS_ATE_A_PARTIDA = 6


def cabecalhos_das_partidas(itens: Sequence, partidas, marcas: dict) -> tuple[tuple, dict]:
    """Cada parágrafo `cabecalho_partida` dá os campos dele (`cabecalho.campos`, com a âncora no
    texto: invariante 23) à primeira partida que começa logo depois dele — antes do cabeçalho
    seguinte e a até `ITENS_ATE_A_PARTIDA` itens —, como sugestão (`confirmado=False`); a marca do
    cabeçalho ganha o `id` dessa partida. O cabeçalho em duas linhas ("Spielmann – Duras" /
    "Karlsbad 1907") é um só: a segunda, que a gramática lê como autor e ano, dá o lugar e o ano aos
    jogadores da primeira. O que não acha partida fica só com a marca."""
    cabecalhos = sorted(k for k, m in marcas.items() if m.funcao == "cabecalho_partida")
    if not cabecalhos:
        return tuple(partidas), marcas
    campos = {k: _campos_do_item(itens, k) for k in cabecalhos}
    continuacoes = set()
    for k in cabecalhos:
        segunda = campos.get(k + 1)
        if (segunda is not None and {"brancas", "pretas"} <= set(campos[k]) and "ano" not in campos[k]
                and set(segunda) == {"autor", "ano"}):
            campos[k] = {**campos[k], "lugar": segunda["autor"], "ano": segunda["ano"]}
            continuacoes.add(k + 1)
    comecos = []
    for indice, partida in enumerate(partidas):
        primeiros = [a.item for a in partida.ancoras] or [x.ancora.item for x in partida.principal.lances[:1]]
        if primeiros:
            comecos.append((min(primeiros), indice))
    comecos.sort()
    principais = [k for k in cabecalhos if k not in continuacoes]
    saida, marcas = list(partidas), dict(marcas)
    for n, k in enumerate(principais):
        limite = min(k + ITENS_ATE_A_PARTIDA + (k + 1 in continuacoes),
                     principais[n + 1] if n + 1 < len(principais) else len(itens))
        alvo = next((i for comeco, i in comecos if k < comeco <= limite and not saida[i].cabecalho), None)
        if alvo is None:
            continue
        saida[alvo] = dataclasses.replace(saida[alvo], cabecalho=campos[k])
        for j in (k, k + 1) if k + 1 in continuacoes else (k,):
            marcas[j] = dataclasses.replace(marcas[j], partida=saida[alvo].id)
    return tuple(saida), marcas


def _campos_do_item(itens: Sequence, k: int) -> dict:
    """Os campos do cabeçalho do item `k`, com a âncora (a página do item; a do título, que não tem
    chave, é a do item seguinte que tem)."""
    texto = itens[k].texto
    pagina = next((c[0] for c in (getattr(i, "chave", None) for i in itens[k:k + ITENS_ATE_A_PARTIDA])
                   if isinstance(c, tuple)), -1)
    return {c.nome: CampoDoCabecalho(c.valor, Ancora(pagina, k, c.inicio, c.fim,
                                                     contexto_local(texto, c.inicio, c.fim)))
            for c in cabecalho.campos(texto)}


def marca_do_item(item, criado: Optional[tuple[int, str]],
                  proporcao: Optional[tuple[int, int]] = None) -> Optional[MarcaDeEstrutura]:
    """A marca de um item pela árvore (§4.6c): o título é `titulo`; o parágrafo que cria nó é
    `principal` (na profundidade 0) ou `variante`, e `misto` quando a prosa passa da metade das
    palavras; o que não cria nó é `comentario`. O vazio não tem marca. `proporcao` são as palavras de
    prosa e os lances ancorados que a árvore contou no percurso; sem ela, contam-se aqui."""
    if isinstance(item, ItemDeTitulo):
        return MarcaDeEstrutura("titulo", 0, "", SINAL_DA_ARVORE, 1.0) if (item.texto or "").strip() else None
    if not isinstance(item, ItemDeTexto) or not (item.texto or "").strip():
        return None
    if criado is None:
        return MarcaDeEstrutura("comentario", 0, "", SINAL_DA_ARVORE, 0.5)
    profundidade, partida = criado
    prosa, lances = proporcao if proporcao is not None else _palavras_e_lances(item.texto)
    if prosa > lances:
        funcao = "misto"
    else:
        funcao = "principal" if profundidade == 0 else "variante"
    return MarcaDeEstrutura(funcao, profundidade, partida, SINAL_DA_ARVORE, 1.0)


def _palavras_e_lances(texto: str) -> tuple[int, int]:
    """As palavras de prosa (fora dos tokens) e os lances ancorados do texto."""
    toks = tokens(texto)
    sim = ancorados(texto, toks)
    partes, cursor = [], 0
    for t in toks:
        partes.append(texto[cursor:t.inicio])
        cursor = t.fim
    partes.append(texto[cursor:])
    return len(_RE_PALAVRA.findall(" ".join(partes))), sum(1 for t, s in zip(toks, sim) if t.tipo == "lance" and s)
