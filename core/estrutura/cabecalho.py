"""O cabeçalho de partida: "Kasparov – Karpov", com a procedência (ME-03, M-46).

**Por que existe.** O editor reconhecia o cabeçalho "Nome – Nome" com um padrão próprio
(`core/editor/xadrez.py`, para sugerir `papel="jogador"` e a chave de índice). O motor de
estrutura também precisa dele — o cabeçalho de partida é uma das funções de parágrafo (M-15) e
vira sugestão com procedência, nunca tag gravada sem o usuário. Na ME-03 só o padrão vem para
cá, com o comportamento de hoje; o editor o reexporta (`xadrez._RE_CABECALHO is RE_CABECALHO`).
"""

from __future__ import annotations

import re

#: "Nome – Nome", com o traço curto, o longo ou o hífen entre os dois, cada nome de 2 a 60
#: caracteres sem traço, e o resto da linha começando por parêntese, colchete, vírgula ou nada.
RE_CABECALHO = re.compile(r"^\s*(?P<a>[^–—-]{2,60}?)\s+[–—-]\s+(?P<b>[^–—-]{2,60}?)\s*(?:\(|\[|,|$)")
