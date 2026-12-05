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

import re
from typing import Callable, Optional, Sequence

from core.estrutura.arvore import arvore_do_livro
from core.estrutura.itens import ItemDeTexto, ItemDeTitulo
from core.estrutura.ligacao import ligar
from core.estrutura.modelo import EstruturaDoLivro, MarcaDeEstrutura
from core.estrutura.replay import ancorados
from core.estrutura.tokens import tokens

#: Os modos que existem nesta fase; outro valor nas preferências vira `desligado` (M-39).
MODOS = ("desligado", "marcar")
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
    marcas = {k: marca for k, item in enumerate(itens)
              if (marca := marca_do_item(item, replay.criados.get(k), replay.proporcoes.get(k))) is not None}
    # A ligação de cada figura (ME-05b): só sugere, nunca escreve na figura.
    ligacoes, da_ligacao = ligar(itens, replay)
    suspeitas = tuple(sorted(replay.suspeitas + da_ligacao,
                             key=lambda s: (s.ancora.pagina, s.ancora.item, s.ancora.inicio, s.codigo)))
    contagens = dict(replay.contagens)
    for suspeita in da_ligacao:
        contagens[suspeita.codigo] = contagens.get(suspeita.codigo, 0) + 1
    if progresso is not None:
        progresso(total, total)
    return EstruturaDoLivro(partidas=replay.partidas, ligacoes=ligacoes, suspeitas=suspeitas, marcas=marcas,
                            contagens=contagens)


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
