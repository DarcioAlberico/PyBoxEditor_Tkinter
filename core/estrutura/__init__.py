"""O motor de estrutura dos livros de xadrez (docs/SPEC_MOTOR_DE_ESTRUTURA.md).

Lê o texto já extraído — da camada do PDF, do OCR ou do editor —, joga os lances com o
`python-chess` e diz o que é partida, variante, exercício e qual diagrama casa com qual
lance. É um núcleo **puro**: só a biblioteca padrão, o `python-chess`, `core.nags` e
`core.log` (M-29); nenhum leitor de imagem.

Este `__init__` fica vazio de propósito: `core.notacao` importa os tokens daqui, e
`import core.notacao` não pode carregar o motor inteiro. Cada módulo se importa pelo nome
(`from core.estrutura import tokens`).

Nasceu na ME-03 (a função única): as primitivas de texto da notação que viviam em duas
cópias, em `core/editor/xadrez.py` e em `core/notacao.py`.
"""
