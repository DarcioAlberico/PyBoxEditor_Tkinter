"""O livro do editor como itens do motor de estrutura (ME-03 do motor de estrutura, §4.2).

**Por que existe.** O motor de estrutura não conhece o modelo do editor: ele lê itens neutros
(`core/estrutura/itens.py`). Este é o adaptador do caminho do editor — cada capítulo vira uma
"página" da âncora, cada bloco um item: o `Titulo` vira `ItemDeTitulo`, o `Paragrafo`
`ItemDeTexto` (com a chave do `id` do bloco e os sinais que o editor tem: o estilo, o negrito e o
itálico de todos os trechos), o `Diagrama` `ItemDeDiagrama` (com o lado que o usuário escolheu,
quando há, e nenhuma alternativa por casa: o editor não as tem). O que o editor não sabe — o
corpo e o recuo em pontos, a fonte — sai `None` ou vazio, e o motor não o inventa (§4.6).

Fica em `core/editor/`, e não no núcleo, porque é ele que conhece o `modelo` do editor; o núcleo
não importa o editor.
"""

from __future__ import annotations

from typing import Iterable

from core.editor import modelo
from core.estrutura.itens import (Ancora, Item, ItemDeDiagrama, ItemDeTexto, ItemDeTitulo, Sinais,
                                  contexto_de)


def _tudo(trechos: Iterable[modelo.Trecho], atributo: str) -> bool:
    cheios = [t for t in trechos if t.texto.strip()]
    return bool(cheios) and all(getattr(t, atributo) for t in cheios)


def _sinais(bloco: modelo.Paragrafo) -> Sinais:
    return Sinais(negrito=_tudo(bloco.trechos, "negrito"), italico=_tudo(bloco.trechos, "italico"),
                  corpo=None, recuo=None, fonte="", leitura="editor", estilo=bloco.estilo)


def itens_do_capitulo(capitulo: modelo.Capitulo, indice: int = 0) -> list[Item]:
    """Os itens de um capítulo; `indice` é o número dele no livro (a "página" da âncora)."""
    saida: list[Item] = []
    for i, bloco in enumerate(capitulo.blocos):
        if isinstance(bloco, modelo.Titulo):
            texto = modelo.texto_de(bloco)
            saida.append(ItemDeTitulo(texto=texto, nivel=bloco.nivel,
                                      ancora=Ancora(indice, i, 0, len(texto), contexto_de(texto))))
        elif isinstance(bloco, modelo.Paragrafo):
            saida.append(ItemDeTexto(texto=modelo.texto_de(bloco), chave=bloco.id,
                                     sinais=_sinais(bloco)))
        elif isinstance(bloco, modelo.Diagrama):
            legenda = "".join(t.texto for t in bloco.legenda)
            saida.append(ItemDeDiagrama(
                fen=bloco.fen, fen_candidato=None,
                rotulo=str(bloco.numero) if bloco.numero is not None else "",
                lado=bloco.lado, lado_origem="usuario" if bloco.lado else "convencao",
                orientacao=bloco.orientacao, alternativas=(),
                ancora=(Ancora(indice, i, 0, len(legenda), contexto_de(legenda)) if legenda else None)))
    return saida


def itens_do_livro(livro: modelo.Livro) -> list[Item]:
    """Os itens do livro inteiro, capítulo a capítulo, na ordem."""
    saida: list[Item] = []
    for indice, capitulo in enumerate(livro.capitulos):
        saida.extend(itens_do_capitulo(capitulo, indice))
    return saida
