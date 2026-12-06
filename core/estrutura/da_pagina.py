"""O adaptador do leitor para o motor de estrutura: `PaginaExtraida` → itens (ME-04c, §4.2 da spec).

**Por que existe.** O núcleo do motor não conhece a `PaginaExtraida` (M-29): ele lê itens neutros
(`itens.py`). Este módulo é o único do núcleo que importa `core.pagina`, e só para traduzir: o
parágrafo vira `ItemDeTexto` com a chave `(número da página, ordem do bloco)` — a que
`editorial_adapters.id_do_bloco` converte no id do bloco do IR — e a junção entre páginas (M-19); o
título vira `ItemDeTitulo`; a figura com posição vira `ItemDeDiagrama`. O parágrafo com `papel`
(cabeçalho, rodapé, legenda) fica de fora: o papel do IR tem precedência, e ele não recebe função
(M-45).

Os sinais tipográficos (ME-06, M-14 e M-15) só vão na camada: o corpo, o recuo e a fonte da
primeira linha, e o negrito quando o parágrafo **abre** em negrito (o cabeçalho "K.Behting 1906", a
linha principal do Dvoretsky). No OCR vão `None`: lá a função por tipografia é proibida até nova
medida (o negrito do OCR foi refutado, PD-19).
"""

from __future__ import annotations

from typing import Iterable, Iterator

from core.estrutura.itens import Casa2, ItemDeDiagrama, ItemDeTexto, ItemDeTitulo, Sinais
from core.pagina import Figura, Paragrafo


def itens_das_paginas(paginas: Iterable) -> list:
    """Os itens das páginas, na ordem do livro."""
    return itens_e_chaves(paginas)[0]


def itens_e_chaves(paginas: Iterable) -> tuple[list, list]:
    """Os itens das páginas e, paralela, a `(número da página, ordem do bloco)` de cada um — o
    título e o diagrama também, que não guardam chave no item."""
    itens: list = []
    chaves: list = []
    for pagina in paginas:
        for item, chave in itens_dos_blocos(int(pagina.numero), enumerate(pagina.blocos),
                                            getattr(pagina, "leitura", "imagem") or "imagem"):
            itens.append(item)
            chaves.append(chave)
    return itens, chaves


def itens_dos_blocos(numero: int, blocos: Iterable[tuple[int, object]], leitura: str) -> Iterator[tuple]:
    """`(item, (numero, ordem))` dos blocos `(ordem, bloco)` de uma página. A ordem é a do bloco na
    página do leitor — a do id do IR —, e não a posição na lista, que perde o bloco rejeitado."""
    camada = leitura == "camada"
    sem_tipografia = Sinais(None, None, None, None, "", "camada" if camada else "imagem", "")
    for ordem, bloco in blocos:
        chave = (numero, int(ordem))
        if isinstance(bloco, Paragrafo):
            if getattr(bloco, "papel", ""):
                continue
            if bloco.titulo:
                yield ItemDeTitulo(bloco.texto, int(bloco.nivel or 2), None), chave
            else:
                yield ItemDeTexto(bloco.texto, chave, _sinais(bloco) if camada else sem_tipografia,
                                  tuple(tuple(j) for j in getattr(bloco, "juncoes", ()) or ())), chave
        elif isinstance(bloco, Figura) and bloco.fen:
            candidata = getattr(bloco, "leitura_candidata", None)
            yield ItemDeDiagrama(bloco.fen, candidata.fen if candidata is not None else None, "",
                                 getattr(bloco, "lado_a_jogar", None) or "",
                                 getattr(bloco, "lado_origem", "") or "", getattr(bloco, "orientacao", "") or "",
                                 _casas2(candidata), None), chave


def _sinais(bloco: Paragrafo) -> Sinais:
    """Os sinais da camada: o parágrafo abre em negrito? (o primeiro trecho em negrito começa no
    primeiro caractere impresso); o itálico, do mesmo jeito; o corpo, o recuo e a fonte (M-14)."""
    primeiro = len(bloco.texto) - len(bloco.texto.lstrip())
    negrito = bool(bloco.negrito) and min(a for a, _z in bloco.negrito) <= primeiro
    italico = bool(bloco.italico) and min(a for a, _z in bloco.italico) <= primeiro
    return Sinais(negrito, italico, getattr(bloco, "corpo", None), getattr(bloco, "recuo", None),
                  getattr(bloco, "fonte", "") or "", "camada", "")


def _casas2(candidata) -> tuple:
    """As duas leituras de cada casa da candidata (ME-05a), no formato do item (`Casa2`); vazio sem
    a candidata."""
    if candidata is None:
        return ()
    saida = []
    for indice, (c1, p1, c2, p2) in enumerate(candidata.alternativas):
        casa = f"{'abcdefgh'[indice % 8]}{8 - indice // 8}"
        (s1, _q1), (s2, _q2) = candidata.top2(casa)
        saida.append(Casa2(casa, (s1, s2), (p1 / 255, p2 / 255)))
    return tuple(saida)
