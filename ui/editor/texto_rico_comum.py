"""
As constantes e as funções auxiliares do `TextoRico` que mais de um módulo dele usa
(`ui/editor/texto_rico.py` e os mixins `texto_*.py`): os prefixos das tags de formato, os tipos
de objeto e de nota, e o achatar e montar de volta das listas.

Saíram do `texto_rico.py` na PD-35, quando ele, com 3.595 linhas, foi repartido por assunto;
o `texto_rico.py` as reexporta, e quem as importava de lá continua importando.
"""

from __future__ import annotations

import re
from typing import Any, Sequence

from core.editor.modelo import (Diagrama, Figura, IlhaBruta, ItemDeLista, Lista, MarcaDePagina, Paragrafo,
                                QuebraDePagina, Separador, Tabela)
from ui.editor.dump import FaixaDeNotas

MARCA_DE_INSERCAO = "fim_ins"


PASSO_DA_FONTE_PT = 2.0


SOBRESCRITOS = "⁰¹²³⁴⁵⁶⁷⁸⁹"


SIMBOLO_DA_PAGINA = "⁞"


TIPOS_DE_OBJETO = (Diagrama, Figura, Tabela, IlhaBruta, MarcaDePagina, QuebraDePagina, Separador, FaixaDeNotas)


#: O alinhamento com que cada objeto de bloco é desenhado na linha.
ALINHAMENTO_DO_OBJETO = {"esq": "esquerda", "centro": "centro", "dir": "direita"}


TIPOS_DE_NOTA = ("rodape", "fim")


#: Quanto uma edição numa célula espera antes de a tabela ser relida (a digitação contínua junta-se).
ATRASO_DA_CELULA_MS = 250


ATRIBUTOS_ALTERNAVEIS = {"negrito": "b", "italico": "i", "sublinhado": "u", "tachado": "s", "versalete": "vers",
                         "sobrescrito": "sobre", "subscrito": "sub"}


PREFIXOS_DE_APLICAR = {"familia": "fam:", "corpo_pt": "corpo:", "cor": "cor:", "fundo": "fundo:", "classe": "cls:",
                       "lang": "lang:", "titulo": "tit:", "link": "link:", "ref": "ref:", "papel": "papel:",
                       "nag": "nag:", "chave": "chave:"}


PREFIXOS_DE_PARAGRAFO = {"alinhamento": "al:", "recuo_primeira_em": "rec1:", "recuo_esquerda_em": "recE:",
                         "recuo_direita_em": "recD:", "antes_em": "antes:", "depois_em": "depois:",
                         "entrelinha": "entre:"}


SIMPLES_DE_PARAGRAFO = {"manter_com_proximo": "manter", "manter_linhas": "manterl"}


_RE_PALAVRA_ANTES = re.compile(r"(\w+|\W+)$")


_RE_PALAVRA_DEPOIS = re.compile(r"\w+|\W+")


def _sobrescrito(n: int) -> str:
    return "".join(SOBRESCRITOS[int(d)] for d in str(n))


def _contagem(resultado: Any) -> int:
    """O inteiro de `Text.count`: o tkinter devolve `None` para zero, uma tupla ou um inteiro conforme a versão."""
    if resultado is None:
        return 0
    if isinstance(resultado, (tuple, list)):
        return int(resultado[0]) if resultado else 0
    return int(resultado)


def _numero_ou_nenhum(valor: Any, nome: str) -> float | None:
    """Um campo numérico do painel: vazio é `None`; texto que não é número é erro de entrada."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    try:
        return float(str(valor).strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"{nome}: {valor!r} não é um número") from None


def _valor_de_tag(valor: Any) -> str:
    return f"{valor:g}" if isinstance(valor, float) else str(valor)


# ----------------------------------------------------------------------
# Listas: achatar e montar de volta
# ----------------------------------------------------------------------

def _achatar(lista: Lista, nivel: int):
    """`(nível, item, lista dona)` de cada item, com os filhos logo depois do pai."""
    for item in lista.itens:
        yield nivel, item, lista
        if item.filhos is not None:
            yield from _achatar(item.filhos, nivel + 1)


def _montar_lista(base: Lista, itens: Sequence[tuple[int, ItemDeLista, Lista]]) -> Lista:
    """A lista de volta dos itens achatados; os filhos saem do nível, com os atributos da lista dona."""
    def montar(indice: int, nivel: int) -> tuple[list[ItemDeLista], int]:
        saida: list[ItemDeLista] = []
        while indice < len(itens):
            n, item, dona = itens[indice]
            if n < nivel:
                break
            if n > nivel:
                filhos, indice = montar(indice, n)
                sublista = Lista(ordenada=dona.ordenada, itens=filhos, inicio=dona.inicio, marcador=dona.marcador)
                if saida:
                    saida[-1].filhos = sublista
                else:
                    saida.append(ItemDeLista(paragrafos=[Paragrafo(trechos=[])], filhos=sublista))
                continue
            saida.append(ItemDeLista(paragrafos=list(item.paragrafos)))
            indice += 1
        return saida, indice

    raiz, _ = montar(0, 1)
    return Lista(ordenada=base.ordenada, itens=raiz, inicio=base.inicio, marcador=base.marcador, id=base.id,
                 id_persistente=base.id_persistente, classe=base.classe, extras=dict(base.extras),
                 origem=base.origem)
