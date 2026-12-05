"""O cabeçalho de partida: "Kasparov – Karpov", com a procedência (ME-03, M-46).

**Por que existe.** O editor reconhecia o cabeçalho "Nome – Nome" com um padrão próprio
(`core/editor/xadrez.py`, para sugerir `papel="jogador"` e a chave de índice). O motor de
estrutura também precisa dele — o cabeçalho de partida é uma das funções de parágrafo (M-15) e
vira sugestão com procedência, nunca tag gravada sem o usuário. Na ME-03 só o padrão vem para
cá, com o comportamento de hoje; o editor o reexporta (`xadrez._RE_CABECALHO is RE_CABECALHO`).
"""

from __future__ import annotations

import re

#: A forma de casa num dos nomes (`Bd3`, `e4`, `♗c2`): então não é cabeçalho, é lance (M-50).
_CASA = r"(?<![A-Za-z0-9])[^\s\d–—-]?x?[a-h][1-8](?![0-9A-Za-z])"
#: "Nome – Nome", com o traço curto, o longo ou o hífen entre os dois, cada nome de 2 a 60
#: caracteres sem traço, e o resto da linha começando por parêntese, colchete, vírgula ou nada.
#: Nenhum dos dois nomes tem forma de casa: `3. Bd3 – Bc2` são lances, e não um cabeçalho (M-50).
RE_CABECALHO = re.compile(r"^\s*(?![^–—-]*" + _CASA + r")(?P<a>[^–—-]{2,60}?)\s+[–—-]\s+"
                          r"(?![^–—(\[,-]*" + _CASA + r")(?P<b>[^–—-]{2,60}?)\s*(?:\(|\[|,|$)")
