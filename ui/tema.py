"""
A paleta e os estilos da janela principal e dos diálogos dela, num lugar só.

É o item 9 da `docs/REVISAO_MODOS_OCR.md`. As cores estavam soltas em nove
arquivos, e o mesmo papel tinha tons diferentes: o texto de erro era `#B71C1C`
na caixa de exportação, `#b00020` na revisão editorial e `#9b2226` na
rotulagem; o verde de "pronto", três tons em três diálogos. Aqui cada cor tem
um nome que diz **para que serve**, e quem desenha pede pelo nome.

As cores do reconhecimento — a escala de confiança, o léxico, a seleção — são
contrato: a tela, a lista e os testes as usam pelos nomes de `ui.confidence`,
que apontam para cá com os mesmos valores. O editor de livros (`ui/editor/`)
tem a folha dele e fica de fora.

Os estilos ttk com nome (`Erro.TLabel`, `Alerta.TLabel`, `Ok.TLabel`,
`Andamento.TLabel`, `Secundario.TLabel`) são configurados por `aplicar`, que
é idempotente: o `appy.main` chama ao abrir, e cada diálogo que os usa chama ao
nascer — um diálogo aberto num teste, sem o `appy`, sai com as mesmas cores.
"""

from tkinter import ttk

# ----------------------------------------------------------------------
# O reconhecimento (ui.confidence, ui.canvas_view)
# ----------------------------------------------------------------------

CONFIANCA_ALTA = "#2E9B4F"       # verde
CONFIANCA_MEDIA = "#FB8C00"      # laranja
CONFIANCA_BAIXA = "#E53935"      # vermelho
SEM_CARACTERE = "#9E9E9E"        # cinza — o box vazio
SEM_AVALIACAO = "#3F7FBF"        # azul — lido de um .box, sem confiança
SELECAO = "#FFD400"              # amarelo — a seleção e o modo digitação
FORA_DO_DICIONARIO = "#8E24AA"   # roxo — o sublinhado do léxico (F9)
TOPO_DO_GIRADO = "#8E24AA"       # roxo — o lado que é o topo do glifo girado (F8.1)

# ----------------------------------------------------------------------
# Texto que diz um estado
# ----------------------------------------------------------------------

TEXTO_ERRO = "#B71C1C"           # o que falhou ou barra a ação
TEXTO_ALERTA = "#8A5A00"         # o que pede atenção, sem barrar
TEXTO_OK = "#2E7D32"             # o que está pronto
TEXTO_ANDAMENTO = "#1769AA"      # o que está acontecendo agora
TEXTO_SECUNDARIO = "#4D4D4D"     # a explicação ao lado do controle

# ----------------------------------------------------------------------
# Fundos e bordas
# ----------------------------------------------------------------------

FUNDO_DO_RECORTE = "#202124"     # a pré-visualização da linha recortada
FUNDO_DA_ETIQUETA = "#FFFFE0"    # a etiqueta do caractere sob o box selecionado
FUNDO_DA_ETIQUETA_MAIUSCULA = "#C8F0C8"  # a mesma etiqueta quando o caractere é maiúsculo
FUNDO_DA_ETIQUETA_NUMERO = "#CCE5FF"     # a mesma etiqueta quando o caractere é algarismo
FUNDO_MARCADO = "#E8F5E9"        # a miniatura que entra no lote
BORDA_DESMARCADA = "#BDBDBD"     # a miniatura que ficou de fora

# ----------------------------------------------------------------------
# O tabuleiro do diálogo 8×8 (ui.dialogo_diagrama)
# ----------------------------------------------------------------------

CASA_ARBITRADA = CONFIANCA_BAIXA   # a legalidade mexeu nesta casa
CASA_EM_DUVIDA = CONFIANCA_MEDIA
CASA_CORRIGIDA = TEXTO_OK          # a mão do usuário mexeu nesta casa (F8.2)
CASA_SELECIONADA = "#1E88E5"

#: Os estilos ttk que `aplicar` define, e a cor de cada um.
ESTILOS_DE_TEXTO = {
    "Erro.TLabel": TEXTO_ERRO,
    "Alerta.TLabel": TEXTO_ALERTA,
    "Ok.TLabel": TEXTO_OK,
    "Andamento.TLabel": TEXTO_ANDAMENTO,
    "Secundario.TLabel": TEXTO_SECUNDARIO,
}


def aplicar(widget) -> ttk.Style:
    """Os estilos ttk com nome, no interpretador de `widget` (idempotente)."""
    estilo = ttk.Style(widget)
    for nome, cor in ESTILOS_DE_TEXTO.items():
        estilo.configure(nome, foreground=cor)
    return estilo


# ----------------------------------------------------------------------
# O tema da janela do editor de livros: claro e escuro (ED-25, S-14; decisão D-2)
# ----------------------------------------------------------------------

#: Os tokens de cada tema. O claro deixa o tema nativo do `ttk` (o "vista" no Windows) e só
#: dá nome às cores; o escuro troca para o "clam", o único tema do `ttk` que aceita cor de
#: fundo em botão, aba e campo. O papel do livro (o `TextoRico`, a prévia) fica branco nos
#: dois: é a página, não a janela.
TEMAS_DA_JANELA = {
    "claro": {"fundo": "#F3F3F3", "campo": "#FFFFFF", "texto": "#1F1F1F", "secundario": "#4D4D4D",
              "borda": "#BDBDBD", "selecao": "#CCE4F7", "selecao_texto": "#000000", "foco": "#1769AA",
              "botao": "#E6E6E6", "botao_ativo": "#D6D6D6",
              "erro": TEXTO_ERRO, "alerta": TEXTO_ALERTA, "ok": TEXTO_OK, "andamento": TEXTO_ANDAMENTO},
    "escuro": {"fundo": "#202124", "campo": "#2B2D30", "texto": "#E8EAED", "secundario": "#B0B3B8",
               "borda": "#5F6368", "selecao": "#3A5F8A", "selecao_texto": "#FFFFFF", "foco": "#8AB4F8",
               "botao": "#303134", "botao_ativo": "#3C4043",
               "erro": "#F28B82", "alerta": "#FDD663", "ok": "#81C995", "andamento": "#8AB4F8"},
}

_TEMA_NATIVO: dict[str, str] = {}
#: O tema da janela em uso (o que `cor` consulta).
_TEMA_ATUAL = {"nome": "claro"}
#: Os estilos de texto com nome → o token que dá a cor deles em cada tema.
TOKENS_DOS_ESTILOS = {"Erro.TLabel": "erro", "Alerta.TLabel": "alerta", "Ok.TLabel": "ok",
                      "Andamento.TLabel": "andamento", "Secundario.TLabel": "secundario"}


def tema_atual() -> str:
    """O nome do tema da janela em uso ("claro" ou "escuro")."""
    return _TEMA_ATUAL["nome"]


def cor(token: str) -> str:
    """A cor do token no tema da janela em uso (o erro, o alerta… que acompanham o claro/escuro)."""
    return TEMAS_DA_JANELA[_TEMA_ATUAL["nome"]][token]


def _luminancia(cor: str) -> float:
    canais = []
    for k in (1, 3, 5):
        c = int(cor[k:k + 2], 16) / 255
        canais.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = canais
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def razao_de_contraste(frente: str, fundo: str) -> float:
    """A razão de contraste da WCAG 2 entre duas cores `#RRGGBB` (1 a 21)."""
    a, b = sorted((_luminancia(frente), _luminancia(fundo)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def aplicar_tema_da_janela(widget, nome: str) -> str:
    """
    Põe o tema `nome` ("claro" ou "escuro") no interpretador de `widget` e devolve o tema
    `ttk` em uso. O `ttk` é um só por interpretador: a escolha vale para todas as janelas do
    processo. Os estilos com nome configurados antes precisam ser refeitos por quem os criou
    (`ttk.Style.configure` vale por tema).
    """
    if nome not in TEMAS_DA_JANELA:
        raise ValueError(f"tema desconhecido: {nome!r} (há: {', '.join(TEMAS_DA_JANELA)})")
    estilo = ttk.Style(widget)
    _TEMA_NATIVO.setdefault("nome", estilo.theme_use())
    t = TEMAS_DA_JANELA[nome]
    _TEMA_ATUAL["nome"] = nome
    if nome == "claro":
        estilo.theme_use(_TEMA_NATIVO["nome"])
        aplicar(widget)
        return estilo.theme_use()
    estilo.theme_use("clam")
    estilo.configure(".", background=t["fundo"], foreground=t["texto"], fieldbackground=t["campo"],
                     bordercolor=t["borda"], lightcolor=t["fundo"], darkcolor=t["fundo"], troughcolor=t["campo"],
                     selectbackground=t["selecao"], selectforeground=t["selecao_texto"], insertcolor=t["texto"],
                     focuscolor=t["foco"], arrowcolor=t["texto"])
    estilo.configure("TButton", background=t["botao"])
    estilo.map("TButton", background=[("pressed", t["botao_ativo"]), ("active", t["botao_ativo"])])
    estilo.configure("Toolbutton", background=t["fundo"])
    estilo.map("Toolbutton", background=[("selected", t["selecao"]), ("active", t["botao_ativo"])],
               foreground=[("selected", t["selecao_texto"])])
    estilo.configure("TNotebook", background=t["fundo"])
    estilo.configure("TNotebook.Tab", background=t["botao"])
    estilo.map("TNotebook.Tab", background=[("selected", t["fundo"])])
    estilo.configure("Treeview", background=t["campo"], fieldbackground=t["campo"], foreground=t["texto"])
    estilo.map("Treeview", background=[("selected", t["selecao"])], foreground=[("selected", t["selecao_texto"])])
    estilo.map("TCombobox", fieldbackground=[("readonly", t["campo"])], foreground=[("readonly", t["texto"])])
    for estilo_de_texto, token in TOKENS_DOS_ESTILOS.items():
        estilo.configure(estilo_de_texto, foreground=t[token])
    return estilo.theme_use()
