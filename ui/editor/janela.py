"""
`JanelaDoEditor`: a janela de edição de livros — painéis, abas, menus, atalhos,
barras, barra de status, Mensagens, Resultados, Validação, a guarda ao fechar, o
rascunho automático e as três portas de entrada (ED-02; SPEC_EDITOR §7, §13, DEC-09).

## O que a janela é, e o que não é

A janela segura um `Projeto` (ED-01) e desenha cada arquivo aberto numa aba com o
`TextoRico` (ED-03) ou o `EditorDeCodigo` (ED-07). Ela não sabe formatar, realçar
nem gravar: **despacha**. Todo caminho — item de menu, botão de barra, acorde de
teclado, menu de contexto — chega a `executar(nome)`, que procura `comandos[nome]`
na hora e trata o erro em duas camadas (§13.3): `ValueError` é erro de entrada e
vira uma caixa simples com o que fazer; qualquer outra exceção é defeito do
programa e vira a caixa de falha com o traceback dobrado e "Copiar" — e a janela
continua viva (AC-ED02-8). É por isso que o teste troca `comandos[nome]` por um
espião e prova os três caminhos de uma vez (§14).

## Quem é o dono do capítulo

O modo é da aba (§7.1). Em texto, o `TextoRico` é o dono e `sincronizar()` devolve
o capítulo; em código, o texto do widget é o `Capitulo.texto_cru` (DEC-01, INV-09).
`alternar_modo` faz a passagem pelas funções puras `xhtml.escrever` e `xhtml.ler`:
texto → código sempre; código → texto **só** com o XHTML bem-formado e todo
prefixo declarado — senão fica em código, com linha e coluna na barra, em
Mensagens e em Validação, e o cursor na linha (AC-ED02-5). Salvar sincroniza toda
aba aberta de volta ao modelo antes de `Projeto.salvar`; o rascunho de 60 s faz o
mesmo, por `after` de um segundo, com o relógio injetável do `Rascunho`.

## As fases seguintes

Cada fase liga o que entrega por `registrar_comandos({nome: função}, modos=…)` — o
item de menu já existe (§7.3, `ui/editor/menus.py`) e acorda sozinho; até lá, ele
diz a fase na barra de status ao ser percorrido. `modos_do_comando` restringe um
comando registrado a um modo.

## A ED-04 na janela

Os objetos do modo texto (§8.6–§8.11) chegam por `_registrar_comandos_da_ed04`: a
área de transferência (`core/editor/area_de_transferencia.py`, com o acesso ao sistema
injetado daqui — `clipboard_get`/`clipboard_append` e o `ImageGrab` do PIL, lazy), o
painel Propriedades (`ui/editor/propriedades.py`, que só grava em "Aplicar"), a ação
principal de um objeto (`acao_principal`: tabela → primeira célula; nota → a nota; ilha
→ o mini-editor; diagrama → a ED-05; o resto → o painel), "Seguir link" (que troca de
aba e leva ao bloco; destino inexistente fica vermelho no painel e vai a Resultados),
imagem de arquivo → recurso do livro, tabela, ilha, notas, quebras, e "Dividir capítulo
aqui"/"Juntar com o anterior" por `livro_ops`, com as abas e o sumário recarregados.

## A ED-06 na janela

`_registrar_comandos_da_ed06` liga o painel Busca (`ui/editor/busca.py`: o `Buscador`
traduz a ocorrência do modelo em seleção na aba, e procura no widget quando a aba está
aberta e no modelo quando não está), a ortografia (`ui/editor/ortografia.py: Corretor`,
com os léxicos por idioma em `lexicos()` e o dicionário do livro ao lado do EPUB), "Ir
para…" nos dois modos, a caixa de símbolos, o `Ctrl+Shift+X` e as estatísticas.

## A ED-08 na janela

O navegador e o sumário viraram painéis próprios (`ui/editor/navegador.py`,
`ui/editor/sumario.py`) que chamam a janela por comando; o menu Livro inteiro, os
relatórios, a validação, as limpezas, a prévia (`F12`) e os metadados completos moram
em `ui/editor/operacoes.py: OperacoesDoLivro`, registrado por
`_registrar_comandos_da_ed08`. O OPF abre só para leitura (`epub.texto_do_opf`), e os
clipes passam a valer no modo texto (o fragmento vira modelo).

## A ED-13 na janela

"Preferências…" e "Ajuda…" moram em `ui/editor/preferencias.py`; o colar passou a ler o
`CF_HTML` do sistema (`area_de_transferencia.html_do_windows`, injetável): o HTML do
navegador ou do Word entra como blocos do dialeto, com as imagens `data:` viradas
recursos do livro.

## A ED-11 na janela

A ponte com o documento editorial mora em `Projeto` (`documento_editorial`, `diario`,
`ponte`) e em `core/editor/importar_ir.py`; aqui ficam "Importar ▸ JSON editorial…" e
`abrir_documento_editorial` (`ui/editor/conversoes.py`), "Abrir…" com `.json`, o
`descrever_suspeita` que o painel Propriedades usa para mostrar motivos e leituras do
bloco suspeito, a ação "Marcar como revisto" e as linhas da ponte no log ao salvar.

## A ED-05 na janela

`ui/editor/xadrez.py: Xadrez` é dono do menu Xadrez (`_registrar_comandos_da_ed05`): o
diagrama entra e se edita pela `DialogoDeDiagrama` (`ui/editor/diagrama.py`), o painel
Xadrez e a barra de xadrez são a paleta (`ui/editor/paleta.py`), a validação vai a
Resultados com a tag `notacao-ilegal` e o `✗` na calha, e o gancho `ao_fechar_token` do
`TextoRico` faz as figurinas ao digitar. `Enter` sobre um diagrama abre o editor de posição.

## A ED-10 na janela

`ui/editor/conversoes.py: Conversoes` é dona de "Exportar…" (EPUB, HTML único, HTML em
pasta, TXT), de "Importar ▸" (HTML/XHTML e TXT viram capítulos do livro aberto, ou o
livro, sem livro aberto; EPUB é anexado) e de "Juntar/Dividir em capítulos por título" e
"Dividir nos marcadores"; `abrir` aceita `.html`/`.xhtml`/`.txt` e os abre como livro.

## Os módulos da janela (PD-35)

Com 3.584 linhas, a janela foi repartida por assunto em mixins que `JanelaDoEditor` herda,
com os mesmos nomes e o mesmo comportamento: `janela_projeto` (o livro: abrir, salvar,
pontos de restauração, exportar), `janela_abas` (abas, capítulos, modo), `janela_edicao`
(área de transferência, formatação, estilos), `janela_inserir` (links, imagens, tabelas,
ilhas, notas, dividir e juntar, XHTML), `janela_ferramentas` (clipes, metadados, contagem…)
e `janela_paineis` (painéis, colunas, foco). As constantes e auxiliares que eles dividem
estão em `janela_comum`, reexportadas daqui. Aqui ficam a construção, os comandos, a barra
de status, as preferências, o layout gravado e o fechamento.
"""

from __future__ import annotations

import re
import time
import unicodedata
import tkinter as tk
import traceback
import webbrowser
from dataclasses import dataclass
from tkinter import ttk
from typing import Any, Callable

from core.editor import area_de_transferencia as area_mod
from core.editor import estatisticas
from core.editor.clipes import Clipes
from core.editor.modelo import Tabela
from core.editor.projeto import Projeto, Rascunho, Recentes
from ui.editor import atalhos as atalhos_mod
from ui.editor import barra as barra_mod
from ui.editor import menus as menus_mod
from ui.editor.abas import Aba, Abas
from ui.editor.busca import Buscador, PainelDeBusca
from ui.editor.buscas_salvas import BuscasSalvas
from ui.editor.codigo import EditorDeCodigo
from ui.editor.conversoes import FORMATOS, Conversoes
from ui.editor.dialogos import Caixas
from ui.editor.estilos import PainelDeEstilos
from ui.editor.mensagens import PainelDeMensagens, logger
from ui.editor.navegador import Navegador
from ui.editor.operacoes import OperacoesDoLivro
from ui.editor.ortografia import Corretor
from ui.editor.preferencias import Preferencias
from ui.editor.propriedades import PainelDePropriedades
from ui.editor.resultados import PainelDeResultados
from ui.editor.sumario import PainelDeSumario
from ui.editor.tabela import GradeDeTabela
from ui.editor.tipografia import Tipografo
from ui.editor.texto_rico import TextoRico
from ui.editor.xadrez import Xadrez
from ui.editor.janela_comum import (  # noqa: F401 (reexportados)
    CHAVE_DAS_PREFERENCIAS, IDIOMAS, INTERVALO_DO_RASCUNHO_S, ORDEM_DOS_PAINEIS, TITULO, VERSAO_DO_LAYOUT, _RE_ID,
    _RE_TAG, _copiar_capitulo, _e_texto, _mais_novo, _nome_seguro, _palavras_do_capitulo, _por_em)
from ui.editor.janela_projeto import _ProjetoMixin
from ui.editor.janela_abas import _AbasMixin
from ui.editor.janela_edicao import _EdicaoMixin
from ui.editor.janela_inserir import _InserirMixin
from ui.editor.janela_ferramentas import _FerramentasMixin
from ui.editor.janela_paineis import _PaineisMixin

#: Quanto tempo a mensagem passageira fica na barra de status (ED-24; o Sigil usa 10 s).
PRAZO_DO_STATUS_MS = 10000
#: (formato, rótulo, fase) — a tabela inteira mora em `ui/editor/conversoes.py` desde a ED-10.
FORMATOS_DE_EXPORTACAO = tuple((f, r, fase) for f, r, fase, _e, _t in FORMATOS)


@dataclass
class Painel:
    nome: str
    grupo: str                      # "esquerda" | "centro" | "direita" | "inferior"
    widget: tk.Misc                 # o contêiner que se mostra e esconde
    foco: Callable[[], Any]         # o que recebe o foco
    visivel: bool = True


class _Despacho:
    """O que `atalhos.ligar` consulta: só o comando que existe **e** vale no modo atual."""

    def __init__(self, janela: "JanelaDoEditor"):
        self.janela = janela

    def get(self, nome: str) -> Callable[[], Any] | None:
        if not self.janela.disponivel(nome):
            return None
        return lambda n=nome: self.janela.executar(n)

    def __contains__(self, nome: str) -> bool:
        return self.janela.disponivel(nome)


class JanelaDoEditor(_ProjetoMixin, _AbasMixin, _EdicaoMixin, _InserirMixin, _FerramentasMixin, _PaineisMixin,
                     tk.Toplevel):
    def __init__(self, parent: tk.Misc, projeto: Projeto | None = None, task_controller: Any = None,
                 documento_editorial: Any = None, *, settings: Any = None,
                 relogio: Callable[[], float] = time.monotonic, ao_fechar: Callable[[], Any] | None = None,
                 tema_codigo: str | None = None):
        super().__init__(parent)
        self.parent = parent
        self.title(TITULO)
        self.relogio = relogio
        self.ao_fechar = ao_fechar
        self.documento_editorial = documento_editorial
        self.settings = settings if settings is not None else _settings_padrao()
        self.caixas = Caixas(self)
        self.log = logger()
        self.projeto: Projeto | None = None
        self.rascunho: Rascunho | None = None
        # as larguras das colunas laterais (ED-20): lembradas ao sair da tela, gravadas no layout
        self._larguras_das_colunas: dict[str, int] = {}
        self._colunas_pendentes: set[str] = set()
        self._colunas_aplicadas = False
        # os atalhos de fábrica com os do usuário por cima (ED-25, S-15); valem ao abrir a janela
        self.tabela_de_atalhos = atalhos_mod.aplicar_sobreposicao(atalhos_mod.TABELA,
                                                                  self._preferencia("atalhos", {}) or {})
        self.recentes = Recentes(self.settings)
        self.clipes = Clipes.carregar(self.settings)
        self.comandos: dict[str, Callable[..., Any]] = {}
        self.modos_do_comando: dict[str, tuple[str, ...]] = {}
        self.variaveis: dict[str, tk.BooleanVar] = {}
        self.itens_dinamicos: dict[str, Callable[[], list[tuple[str, Callable[[], Any] | None]]]] = {
            "recentes": self._itens_recentes, "clipes": self._itens_de_clipes,
            "semantica": lambda: self.operacoes.itens_de_semantica()}
        self.paineis: dict[str, Painel] = {}
        self.ultimo_erro: tuple[str, str] | None = None
        self._tique_id: str | None = None
        self._contagem_id: str | None = None
        self._pincel_carregado = False
        self._salvo_em = ""
        self._tela_cheia = False
        self._protocolo_anterior: str | None = None
        self._despacho = _Despacho(self)
        self._tema_codigo = tema_codigo or self._preferencia("tema_codigo", "claro")
        #: A área de transferência (§8.11): o acesso ao sistema é injetado daqui (o teste troca).
        self.area = area_mod.AreaDeTransferencia(self._ler_clipboard, self._gravar_clipboard, _imagem_do_clipboard,
                                                 area_mod.html_do_windows)
        self.abrir_url: Callable[[str], Any] = webbrowser.open
        #: Os arquivos marcados no navegador para o escopo "arquivos marcados" da busca (ED-06).
        self.arquivos_marcados: set[str] = set()
        self._lexicos_cache: tuple[str | None, Any] | None = None

        self.task = task_controller if task_controller is not None else _task_controller(self)
        #: Muda a cada projeto aberto ou fechado: a volta de uma tarefa sobre o livro (M-67) confere que
        #: o projeto ainda é o dela antes de mostrar o resultado.
        self.geracao_do_projeto = 0
        self._construir()
        self._registrar_comandos_da_ed02()
        self._registrar_comandos_da_ed04()
        self._registrar_comandos_da_ed06()
        self._registrar_comandos_da_ed06b()
        self._registrar_comandos_da_ed08()
        self._registrar_comandos_da_ed10()
        self._registrar_comandos_da_ed05()
        self._registrar_comandos_da_ed13()
        self.menus = menus_mod.Menus(self)
        self.configure(menu=self.menus.barra)
        atalhos_mod.ligar(self, self.tabela_de_atalhos, self._despacho, self.modo_atual, escopos=("janela", "fundo"),
                          frente=False)
        self.mensagens.instalar(self.log)
        self.protocol("WM_DELETE_WINDOW", self.fechar)
        self._instalar_guarda_no_parent()
        self._restaurar_layout()
        self.aplicar_tema(str(self._preferencia("tema_janela", "claro") or "claro"))
        self.paned.bind("<Map>", self._aplicar_colunas_no_mapa, add="+")
        self.paned.bind("<Configure>", self._aplicar_colunas_no_mapa, add="+")
        for grupo, coluna in (("esquerda", self.esquerda), ("direita", self.coluna_direita)):
            coluna.bind("<Configure>", lambda e, g=grupo: self._largura_pendente(g), add="+")
        self.bind("<Configure>", lambda e: self._reavaliar_fileira() if e.widget is self else None, add="+")
        if projeto is not None:
            self._instalar_projeto(projeto)
        self.atualizar()
        self._agendar_tique()

    # ==================================================================
    # Construção
    # ==================================================================

    def _construir(self) -> None:
        self.rowconfigure(1, weight=1)
        self.columnconfigure(0, weight=1)
        self.barras = ttk.Frame(self)
        self.barras.grid(row=0, column=0, sticky="ew")
        #: A fileira de cima (ED-16): a barra de arquivo e a do modo lado a lado, quando cabem.
        self.fileira = ttk.Frame(self.barras)
        self._lado_a_lado: bool | None = None
        self.barra_de_arquivo = barra_mod.Barra(self.barras, self, barra_mod.BOTOES_DE_ARQUIVO, "arquivo")
        self.barra_de_arquivo.pack(side="top", fill="x")
        self.barra_de_formatacao = barra_mod.Barra(self.barras, self, barra_mod.BOTOES_DE_FORMATACAO, "formatacao")
        self.barra_de_codigo = barra_mod.Barra(self.barras, self, barra_mod.BOTOES_DE_CODIGO, "codigo")
        self.barra_de_formatacao.pack(side="top", fill="x")
        self.barra_de_xadrez = barra_mod.BarraDeXadrez(self.barras, self)
        self.barra_de_xadrez.pack(side="top", fill="x")
        self.barra_de_clipes: Any = None

        self.paned = ttk.PanedWindow(self, orient="horizontal")
        self.paned.grid(row=1, column=0, sticky="nsew")
        # A coluna esquerda em abas (ED-16b): cada lista com a altura toda, em vez de três terços.
        self.esquerda = ColunaEmAbas(self.paned)
        self.centro = ttk.PanedWindow(self.paned, orient="vertical")
        # A coluna direita em abas (ED-27): a página do PDF de origem e as Propriedades (com o
        # Xadrez embaixo, na divisória de antes). A aba da página só aparece com PDF.
        self.coluna_direita = ttk.Notebook(self.paned)
        self.quadro_pagina = ttk.Frame(self.coluna_direita)
        self.direita = ttk.PanedWindow(self.coluna_direita, orient="vertical")
        self.coluna_direita.add(self.quadro_pagina, text="Página do PDF")
        self.coluna_direita.add(self.direita, text="Propriedades")
        self.coluna_direita.hide(self.quadro_pagina)
        self.coluna_direita.select(self.direita)
        self.paned.add(self.esquerda, weight=1)
        self.paned.add(self.centro, weight=4)
        self.paned.add(self.coluna_direita, weight=1)

        # Esquerda: Navegador, Sumário, Estilos
        self.quadro_navegador = ttk.Frame(self.esquerda, padding=2)
        self.painel_navegador = Navegador(self.quadro_navegador, self)
        self.painel_navegador.pack(fill="both", expand=True)
        self.navegador = self.painel_navegador.arvore
        self.quadro_sumario = ttk.Frame(self.esquerda, padding=2)
        self.painel_sumario = PainelDeSumario(self.quadro_sumario, self)
        self.painel_sumario.pack(fill="both", expand=True)
        self.arvore_do_sumario = self.painel_sumario.arvore
        self.quadro_estilos = ttk.Frame(self.esquerda, padding=2)
        self._texto_de_reserva = TextoRico(self.quadro_estilos)          # o alvo do painel sem aba aberta
        self.painel_de_estilos = PainelDeEstilos(self.quadro_estilos, self._texto_de_reserva, "",
                                                 ao_gravar=self._gravar_folha_padrao)
        self.painel_de_estilos.pack(fill="both", expand=True)
        self.esquerda.rotulos = {str(self.quadro_navegador): "Navegador", str(self.quadro_sumario): "Sumário",
                                 str(self.quadro_estilos): "Estilos"}
        for quadro in (self.quadro_navegador, self.quadro_sumario, self.quadro_estilos):
            self.esquerda.add(quadro, weight=1)

        # Centro: abas e o caderno de baixo
        self.abas = Abas(self.centro, ao_trocar=self._trocou_de_aba)
        self.abas.acoes = {"fechar": lambda aba: self.executar("fechar_aba", aba),
                           "fechar_outras": lambda aba: self.executar("fechar_outras", aba),
                           "mostrar": self._mostrar_no_navegador}
        self.inferior = ttk.Notebook(self.centro)
        self.busca = PainelDeBusca(self.inferior, ao_executar=self.executar,
                                   historico=self._preferencia("buscas", []) or [],
                                   ao_gravar_historico=lambda itens: self._gravar_preferencia("buscas", itens))
        self.resultados = PainelDeResultados(self.inferior, ao_ativar=self._ativar_resultado)
        self.mensagens = PainelDeMensagens(self.inferior)
        self.validacao = PainelDeResultados(self.inferior, ao_ativar=self._ativar_resultado, gravidade=True,
                                            vazio="Nenhum problema encontrado.")
        self.inferior.add(self.busca, text="Busca")
        self.inferior.add(self.resultados, text="Resultados")
        self.inferior.add(self.mensagens, text="Mensagens")
        self.inferior.add(self.validacao, text="Validação")
        self.inferior.enable_traversal()
        self.centro.add(self.abas, weight=4)
        self.centro.add(self.inferior, weight=1)

        # Direita: Propriedades, Xadrez
        self.quadro_propriedades = ttk.LabelFrame(self.direita, text="Propriedades")
        self.painel_de_propriedades = PainelDePropriedades(self.quadro_propriedades, None,
                                                           ao_acao=self._acao_das_propriedades,
                                                           verificar_destino=self.destino_existe,
                                                           descrever_suspeita=self.descrever_suspeita,
                                                           ao_mudar_vazio=self._propriedades_vazias)
        self.painel_de_propriedades.pack(fill="both", expand=True)
        self.propriedades = self.painel_de_propriedades
        self.quadro_xadrez = ttk.LabelFrame(self.direita, text="Xadrez")
        self.xadrez = tk.Label(self.quadro_xadrez, text="Paleta de xadrez (ED-05)", anchor="nw",
                               takefocus=1, highlightthickness=2, padx=6, pady=4, wraplength=200, justify="left")
        self.xadrez.pack(fill="both", expand=True)
        self.direita.add(self.quadro_propriedades, weight=1)
        self.direita.add(self.quadro_xadrez, weight=1)

        # Status
        self.status_bar = ttk.Frame(self, relief="sunken")
        self.status_bar.grid(row=2, column=0, sticky="ew")
        self.campos: dict[str, ttk.Label] = {}
        for nome in ("capitulo", "posicao", "caractere", "palavras", "idioma", "modo", "estado"):
            rotulo = ttk.Label(self.status_bar, text="", padding=(6, 2))
            rotulo.pack(side="left")
            ttk.Separator(self.status_bar, orient="vertical").pack(side="left", fill="y", pady=2)
            self.campos[nome] = rotulo
        # o zoom na barra, como o do Sigil (ED-24): −, a porcentagem e +
        self.botoes_de_zoom: dict[str, ttk.Button] = {}
        for chave, texto, comando in (("mais", "+", "zoom_mais"), ("menos", "−", "zoom_menos")):
            botao = ttk.Button(self.status_bar, text=texto, width=2, style=barra_mod.estilo_do_icone(self), takefocus=0,
                               command=lambda c=comando: self.executar(c))
            self.botoes_de_zoom[chave] = botao
        self.campos["zoom"] = ttk.Label(self.status_bar, text="100%", padding=(2, 2), width=5, anchor="center")
        self.botoes_de_zoom["mais"].pack(side="right")
        self.campos["zoom"].pack(side="right")
        self.botoes_de_zoom["menos"].pack(side="right")
        self._status_agendado: str | None = None
        self.campos["aviso"] = ttk.Label(self.status_bar, text="", padding=(6, 2), anchor="w")
        self.campos["aviso"].pack(side="left", fill="x", expand=True)

        self.paineis = {
            "navegador": Painel("navegador", "esquerda", self.quadro_navegador,
                                self.esquerda.focar(self.quadro_navegador, self._focar_navegador)),
            "sumario": Painel("sumario", "esquerda", self.quadro_sumario,
                              self.esquerda.focar(self.quadro_sumario, self._focar_sumario)),
            "estilos": Painel("estilos", "esquerda", self.quadro_estilos,
                              self.esquerda.focar(self.quadro_estilos, self.painel_de_estilos.lista.focus_set)),
            "editor": Painel("editor", "centro", self.abas, self.foco_no_editor),
            "propriedades": Painel("propriedades", "direita", self.quadro_propriedades,
                                   self._na_aba_das_propriedades(self.painel_de_propriedades.foco)),
            "xadrez": Painel("xadrez", "direita", self.quadro_xadrez,
                             self._na_aba_das_propriedades(lambda: self.xadrez.focus_set())),
            "busca": Painel("busca", "inferior", self.busca, lambda: self._focar_inferior(self.busca, self.busca.foco)),
            "resultados": Painel("resultados", "inferior", self.resultados,
                                 lambda: self._focar_inferior(self.resultados, self.resultados.foco)),
            "mensagens": Painel("mensagens", "inferior", self.mensagens,
                                lambda: self._focar_inferior(self.mensagens, self.mensagens.foco)),
            "validacao": Painel("validacao", "inferior", self.validacao,
                                lambda: self._focar_inferior(self.validacao, self.validacao.foco)),
        }
        self._abrir_ao_definir(self.resultados)
        self._abrir_ao_definir(self.validacao)
        for nome in ("navegador", "sumario", "estilos", "propriedades", "xadrez", "busca", "barra_de_formatacao",
                     "barra_de_xadrez", "invisiveis", "quebra_automatica", "tela_cheia", "numeros_de_linha",
                     "realce_da_linha", "figurinas_ao_digitar"):
            self.variaveis[nome] = tk.BooleanVar(master=self, value=nome not in ("invisiveis", "tela_cheia"))

    def _na_aba_das_propriedades(self, foco: Callable[[], Any]) -> Callable[[], Any]:
        """O foco de um painel da aba Propriedades (ED-27): a aba à frente, e então o widget."""
        def focar() -> Any:
            if hasattr(self, "original"):
                self.original.mostrar_propriedades()
            return foco()
        return focar

    def _focar_inferior(self, painel: tk.Misc, foco: Callable[[], Any] | None = None) -> None:
        self._mostrar_inferior(painel)
        (foco or painel.focus_set)()

    def _mostrar_inferior(self, painel: tk.Misc) -> None:
        """O painel de baixo aberto (ele nasce recolhido, ED-16) e na aba `painel`, sem tirar o foco."""
        if not self.paineis["busca"].visivel:
            self.mostrar_painel("busca", True)
        try:
            self.inferior.select(painel)
        except tk.TclError:
            pass

    def _abrir_ao_definir(self, painel: Any) -> None:
        """Resultados e Validação abrem o painel de baixo quando recebem o que mostrar."""
        definir = painel.definir

        def definir_e_mostrar(*args: Any, **kw: Any) -> Any:
            resultado = definir(*args, **kw)
            if args and args[0]:
                self._mostrar_inferior(painel)
            return resultado

        painel.definir = definir_e_mostrar

    def _focar_navegador(self) -> None:
        self.navegador.focus_set()
        if not self.navegador.focus() and self.navegador.get_children():
            primeiro = self.navegador.get_children()[0]
            self.navegador.focus(primeiro)
            self.navegador.selection_set(primeiro)

    def _focar_sumario(self) -> None:
        self.arvore_do_sumario.focus_set()
        filhos = self.arvore_do_sumario.get_children()
        if not self.arvore_do_sumario.focus() and filhos:
            self.arvore_do_sumario.focus(filhos[0])
            self.arvore_do_sumario.selection_set(filhos[0])

    # ==================================================================
    # Comandos: registro e despacho
    # ==================================================================

    def registrar_comandos(self, fonte: Any, modos: tuple[str, ...] | None = None) -> None:
        """`fonte` é um dict `nome → função` ou um objeto/módulo com `.comandos`; `modos` restringe todos."""
        comandos = fonte if isinstance(fonte, dict) else getattr(fonte, "comandos")
        for nome, funcao in comandos.items():
            self.comandos[nome] = funcao
            if modos is not None:
                self.modos_do_comando[nome] = tuple(modos)
            else:
                self.modos_do_comando.pop(nome, None)

    #: Os comandos que só fazem sentido com mais de uma aba aberta (ED-22).
    PEDEM_DUAS_ABAS = frozenset({"fechar_outras", "aba_seguinte", "aba_anterior"})

    def disponivel(self, nome: str, modo: str | None = None) -> bool:
        if nome not in self.comandos:
            return False
        if nome in self.PEDEM_DUAS_ABAS and len(getattr(self, "abas", ())) < 2:
            return False
        modos = self.modos_do_comando.get(nome)
        return modos is None or (modo or self.modo_atual()) in modos

    def executar(self, nome: str, *args: Any, **kw: Any) -> Any:
        """O único caminho de menu, barra, atalho e contexto até um comando (§13.3)."""
        comando = self.comandos.get(nome)
        if comando is None:
            item = menus_mod.item_de(nome)
            self.status(f"{item.rotulo if item else nome}: chega na {item.fase if item else 'fase seguinte'}")
            return None
        try:
            return comando(*args, **kw)
        except ValueError as erro:
            self.ultimo_erro = ("entrada", str(erro))
            self.log.warning("%s: %s", nome, erro)
            self.status(str(erro))
            self.caixas.entrada(str(erro))
            return None
        except Exception as erro:      # noqa: BLE001 — a segunda camada: defeito do programa, janela viva
            detalhe = traceback.format_exc()
            self.ultimo_erro = ("falha", detalhe)
            self.log.error("%s: %s: %s", nome, type(erro).__name__, erro)
            self.status(f"Defeito do programa em {nome}: {type(erro).__name__}: {erro}")
            self.caixas.falha(f"{nome}: {type(erro).__name__}: {erro}", detalhe)
            return None

    def _registrar_comandos_da_ed02(self) -> None:
        j = self
        arquivo = {
            "novo": j.novo, "novo_de_modelo": j.novo_de_modelo, "abrir": j.abrir, "salvar": j.salvar,
            "salvar_como": j.salvar_como, "reverter": j.reverter, "checkpoint_criar": j.checkpoint_criar,
            "checkpoint_comparar": j.checkpoint_comparar, "checkpoint_restaurar": j.checkpoint_restaurar,
            "fechar_aba": j.fechar_aba, "fechar_livro": j.fechar_livro, "exportar": j.exportar, "sair": j.fechar,
            # ED-22: as abas e o navegador como no Sigil
            "fechar_outras": j.fechar_outras, "editar_atalhos": j.editar_atalhos,
            "aba_seguinte": lambda: j.aba_vizinha(1),
            "aba_anterior": lambda: j.aba_vizinha(-1), "arquivo_seguinte": lambda: j.arquivo_vizinho(1),
            "arquivo_anterior": lambda: j.arquivo_vizinho(-1),
        }
        editar = {
            "desfazer": lambda: j._no_editor("desfazer"), "refazer": lambda: j._no_editor("refazer"),
            "apagar_palavra_anterior": lambda: j._no_editor("apagar_palavra_anterior"),
            "apagar_palavra_seguinte": lambda: j._no_editor("apagar_palavra_seguinte"),
            "recortar": j.recortar, "copiar": j.copiar, "colar": j.colar, "colar_sem_formatacao": j.colar,
            "selecionar_tudo": lambda: j._no_editor("selecionar_tudo"),
            "selecionar_paragrafo": lambda: j._no_texto("selecionar_paragrafo"),
            "selecionar_bloco": lambda: j._no_texto("selecionar_bloco"),
            "maiusculas": lambda: j._texto().mudar_caixa("maiusculas"),
            "minusculas": lambda: j._texto().mudar_caixa("minusculas"),
            "capitalizar": lambda: j._texto().mudar_caixa("capitalizar"),
            "pincel": j.pincel, "escape": j.escape, "menu_de_contexto": j.menu_de_contexto,
        }
        exibir = {
            "modo_texto": lambda: j.alternar_modo(para="texto"), "modo_codigo": lambda: j.alternar_modo(para="codigo"),
            "alternar_modo": j.alternar_modo, "capitulo_seguinte": lambda: j.capitulo_vizinho(1),
            "capitulo_anterior": lambda: j.capitulo_vizinho(-1), "painel_seguinte": lambda: j.painel_vizinho(1),
            "painel_anterior": lambda: j.painel_vizinho(-1), "foco_no_editor": j.foco_no_editor,
            "painel_navegador": lambda: j._painel_pela_variavel("navegador"),
            "painel_sumario": lambda: j._painel_pela_variavel("sumario"),
            "painel_estilos": lambda: j._painel_pela_variavel("estilos"),
            "painel_propriedades": lambda: j._painel_pela_variavel("propriedades"),
            "painel_xadrez": lambda: j._painel_pela_variavel("xadrez"),
            "painel_busca": lambda: j._painel_pela_variavel("busca"),
            "barra_de_formatacao": lambda: j.mostrar_barra("formatacao", j.variaveis["barra_de_formatacao"].get()),
            "barra_de_xadrez": lambda: j.mostrar_barra("xadrez", j.variaveis["barra_de_xadrez"].get()),
            "invisiveis": lambda: j._texto().invisiveis(j.variaveis["invisiveis"].get()),
            "quebra_automatica": lambda: j.quebra_automatica(j.variaveis["quebra_automatica"].get()),
            "largura_toda": lambda: j._texto().largura_de_leitura(0),
            "largura_60": lambda: j._texto().largura_de_leitura(60),
            "largura_80": lambda: j._texto().largura_de_leitura(80),
            "largura_100": lambda: j._texto().largura_de_leitura(100),
            "zoom_mais": lambda: j.zoom(1), "zoom_menos": lambda: j.zoom(-1), "zoom_zero": lambda: j.zoom(0),
            "tela_cheia": lambda: j.tela_cheia(j.variaveis["tela_cheia"].get()),
            "numeros_de_linha": lambda: j._codigo().numeros_de_linha(j.variaveis["numeros_de_linha"].get()),
            "realce_da_linha": lambda: j._codigo().realce_da_linha(j.variaveis["realce_da_linha"].get()),
        }
        inserir = {
            "inserir_link": j.inserir_link, "inserir_ancora": j.inserir_ancora, "inserir_imagem": j.inserir_imagem,
            "espaco_inseparavel": lambda: j.inserir_texto(" "),
            "hifen_inseparavel": lambda: j.inserir_texto("‑"),
            "hifen_opcional": lambda: j.inserir_texto("­"),
            "dividir_capitulo": j.dividir_capitulo, "aplicar_clipe": j.aplicar_clipe,
        }
        formatar = {
            "fonte": j.fonte, "negrito": lambda: j._no_editor("negrito"), "italico": lambda: j._no_editor("italico"),
            "sublinhado": lambda: j._no_editor("sublinhado"), "tachado": lambda: j._no_texto("tachado"),
            "versalete": lambda: j._no_texto("versalete"), "sobrescrito": lambda: j._no_texto("sobrescrito"),
            "subscrito": lambda: j._no_texto("subscrito"), "aumentar_fonte": lambda: j._no_texto("aumentar_fonte"),
            "diminuir_fonte": lambda: j._no_texto("diminuir_fonte"), "cor": j.cor,
            "realce_nenhum": lambda: j._texto().aplicar(fundo=""), "paragrafo": j.paragrafo,
            "alinhar_esquerda": lambda: j._no_texto("alinhar_esquerda"),
            "alinhar_centro": lambda: j._no_texto("alinhar_centro"),
            "alinhar_direita": lambda: j._no_texto("alinhar_direita"), "justificar": lambda: j._no_texto("justificar"),
            "recuar": lambda: j.recuar(1), "diminuir_recuo": lambda: j.recuar(-1),
            "entrelinha_1": lambda: j._texto().paragrafo(entrelinha=1.0),
            "entrelinha_15": lambda: j._texto().paragrafo(entrelinha=1.5),
            "entrelinha_2": lambda: j._texto().paragrafo(entrelinha=2.0),
            "marcadores": lambda: j._texto().lista(False), "numeracao": lambda: j._texto().lista(True),
            "novo_estilo": j.novo_estilo, "modificar_estilo": j.modificar_estilo,
            "selecionar_com_estilo": lambda: j.painel_de_estilos.selecionar_tudo_com(),
            "limpar_caractere": lambda: j._no_texto("limpar_caractere"),
            "limpar_paragrafo": lambda: j._no_texto("limpar_paragrafo"),
        }
        for rotulo, cor in menus_mod.REALCES:
            formatar[f"realce_{rotulo.lower()}"] = (lambda c=cor: j._texto().aplicar(fundo=c))
        for nome in menus_mod.ESTILOS:
            formatar[f"estilo_{nome}"] = (lambda n=nome: j._texto().estilo(n))
        for nome in menus_mod.ESTILOS_DE_CARACTERE:
            formatar[f"caractere_{nome.lower()}"] = (lambda n=nome: j._texto().estilo_de_caractere(n))
        ferramentas = {
            "contagem": j.contagem, "bem_formado": j.bem_formado, "consertar": j.consertar, "reformatar": j.reformatar,
            "reformatar_css": j.reformatar, "clipes": j.clipes_comando, "autocompletar": lambda: j._codigo().sugerir(),
            "comentar": lambda: j._codigo().comentar(), "ir_para": j.ir_para,
            "ir_ao_alvo": lambda: j._codigo().ir_ao_alvo(), "voltar": lambda: j._codigo().voltar(),
        }
        livro = {"metadados": j.metadados}
        ajuda = {"atalhos": j.atalhos, "dialeto": j.dialeto, "sobre": j.sobre}
        for grupo in (arquivo, editar, exibir, inserir, formatar, ferramentas, livro, ajuda):
            self.registrar_comandos(grupo)
        so_no_codigo = ("bem_formado", "consertar", "reformatar", "reformatar_css", "autocompletar", "comentar",
                        "ir_ao_alvo", "voltar", "numeros_de_linha", "realce_da_linha")
        for nome in so_no_codigo:
            self.modos_do_comando[nome] = ("codigo",)

    def _registrar_comandos_da_ed04(self) -> None:
        """Os objetos do modo texto (§8.6–§8.11): cada comando acorda o item que a tabela de menus já tem."""
        j = self
        texto = {
            "colar_como_xhtml": j.colar_como_xhtml, "seguir_link": j.seguir_link,
            "inserir_tabela": j.inserir_tabela, "nota_de_rodape": lambda: j._texto_ativo().inserir_nota("rodape"),
            "nota_de_fim": lambda: j._texto_ativo().inserir_nota("fim"),
            "quebra_de_linha": lambda: j._texto_ativo().inserir_quebra_suave(),
            "quebra_de_pagina": lambda: j._texto().inserir_quebra_de_pagina(),
            "inserir_separador": lambda: j._texto().inserir_separador(), "inserir_ilha": j.inserir_ilha,
            "propriedades_do_objeto": j.propriedades_do_objeto, "editar_ilha": j.editar_ilha,
            "apagar_nota": j.apagar_nota,
            "tabela_fila_acima": lambda: j._grade().inserir_fila(depois=False),
            "tabela_fila_abaixo": lambda: j._grade().inserir_fila(depois=True),
            "tabela_coluna_esquerda": lambda: j._grade().inserir_coluna(depois=False),
            "tabela_coluna_direita": lambda: j._grade().inserir_coluna(depois=True),
            "tabela_excluir_fila": lambda: j._grade().excluir_fila(),
            "tabela_excluir_coluna": lambda: j._grade().excluir_coluna(),
            "tabela_cabecalho": lambda: j._grade().alternar_cabecalho(), "tabela_excluir": j.tabela_excluir,
        }
        self.registrar_comandos(texto, modos=("texto",))
        ambos = {"inserir_link": j.inserir_link, "inserir_ancora": j.inserir_ancora, "inserir_imagem": j.inserir_imagem,
                 "dividir_capitulo": j.dividir_capitulo, "juntar_com_anterior": j.juntar_com_anterior,
                 "colar": j.colar, "colar_sem_formatacao": j.colar_sem_formatacao, "copiar": j.copiar,
                 "recortar": j.recortar}
        self.registrar_comandos(ambos)

    def _registrar_comandos_da_ed06(self) -> None:
        """Busca, ortografia, ir para, símbolos, código Unicode e estatísticas (§8.12–§8.15)."""
        j = self
        self.buscador = Buscador(self, self.busca)
        self.corretor = Corretor(self)
        self.registrar_comandos(self.buscador.comandos)
        self.registrar_comandos(self.corretor.comandos)
        self.registrar_comandos({"ir_para": j.ir_para, "inserir_simbolo": j.inserir_simbolo,
                                 "estatisticas": j.estatisticas})
        self.registrar_comandos({"codigo_unicode": j.codigo_unicode}, modos=("texto",))

    def _registrar_comandos_da_ed08(self) -> None:
        """O livro no modo código (§9): o menu Livro, relatórios, validação, prévia, metadados completos."""
        self.operacoes = OperacoesDoLivro(self)
        self.registrar_comandos(self.operacoes.comandos)
        from ui.editor.pdf import LeituraDePdf

        self.leitura_de_pdf = LeituraDePdf(self)          # ED-17: Arquivo → Abrir PDF…
        self.registrar_comandos(self.leitura_de_pdf.comandos)
        from ui.editor.original import Original

        self.original = Original(self)                    # ED-18: a página do PDF ao lado, F4 nas suspeitas
        self.registrar_comandos(self.original.comandos)
        self.registrar_comandos({"ir_para_destino": self.ir_para_destino, "clipes": self.clipes_comando,
                                 "aplicar_clipe": self.aplicar_clipe})

    def _registrar_comandos_da_ed05(self) -> None:
        """Xadrez no editor (ED-05, §11): o menu Xadrez, Inserir → Referência/Figurina/NAG, a paleta e a barra."""
        self.xadrez_controlador = Xadrez(self)
        self.registrar_comandos(self.xadrez_controlador.comandos)
        for nome in self.xadrez_controlador.so_no_texto:
            self.modos_do_comando[nome] = ("texto",)
        self.registrar_comandos({"validar_notacao_selecao": lambda: self.xadrez_controlador.validar_notacao("selecao"),
                                 "validar_notacao_livro": lambda: self.xadrez_controlador.validar_notacao("livro")})
        self.modos_do_comando["validar_notacao_selecao"] = ("texto",)

    def _registrar_comandos_da_ed10(self) -> None:
        """Exportar (EPUB/HTML/TXT), importar (HTML/TXT/EPUB), juntar e dividir por título (ED-10)."""
        self.conversoes = Conversoes(self)
        self.registrar_comandos(self.conversoes.comandos)

    def _registrar_comandos_da_ed13(self) -> None:
        """Preferências e Ajuda (ED-13, §7.6, §7.3 "Ajuda")."""
        self.preferencias_controlador = Preferencias(self)
        self.registrar_comandos(self.preferencias_controlador.comandos)

    def _registrar_comandos_da_ed06b(self) -> None:
        """Tipografia, juntar hifenizadas e buscas salvas (ED-06b, §8.12 e §8.14)."""
        self.tipografo = Tipografo(self)
        self.buscas_salvas = BuscasSalvas(self, self.busca)
        self.registrar_comandos(self.tipografo.comandos)
        self.registrar_comandos(self.buscas_salvas.comandos)

    # ==================================================================
    # Estado: modo, aba, editores
    # ==================================================================

    def aba_ativa(self) -> Aba | None:
        return self.abas.ativa()

    def modo_atual(self) -> str:
        aba = self.aba_ativa()
        return aba.modo if aba is not None else "texto"

    def editor_ativo(self) -> Any:
        aba = self.aba_ativa()
        return aba.widget if aba is not None else None

    def _texto(self) -> TextoRico:
        aba = self.aba_ativa()
        if aba is None or aba.modo != "texto" or not isinstance(aba.widget, TextoRico):
            raise ValueError("Este comando é do modo texto: abra um capítulo e pressione F11 para o modo texto.")
        return aba.widget

    def _codigo(self) -> EditorDeCodigo:
        aba = self.aba_ativa()
        if aba is None or aba.modo != "codigo" or not isinstance(aba.widget, EditorDeCodigo):
            raise ValueError("Este comando é do modo código: pressione F11 para o modo código.")
        if aba.somente_leitura:
            raise ValueError(f"{aba.nome} é regenerado ao salvar e abre só para leitura (DEC-01).")
        return aba.widget

    def _no_editor(self, nome: str) -> Any:
        editor = self.editor_ativo()
        if editor is None:
            raise ValueError("Nenhuma aba aberta: abra um livro (Ctrl+O) ou crie um novo (Ctrl+N).")
        aba = self.aba_ativa()
        if aba is not None and aba.somente_leitura and nome not in ("selecionar_tudo",):
            raise ValueError(f"{aba.nome} é regenerado ao salvar e abre só para leitura (DEC-01).")
        comando = editor.comandos.get(nome)
        if comando is None:
            raise ValueError(f"{nome} não existe no modo {self.modo_atual()}.")
        resultado = comando()
        if nome in ("desfazer", "refazer") and resultado is False and aba is not None and aba.modo == "codigo":
            return self._desfazer_xhtml_pelo_historico(aba, nome)
        return resultado

    def _desfazer_xhtml_pelo_historico(self, aba: Aba, nome: str) -> bool:
        """
        A aba em modo código desfaz pela pilha do widget; o "Substituir tudo" do livro, que
        trocou o XHTML do capítulo sem a aba, deixa o ponto no histórico do projeto, com o
        XHTML de antes e de depois (RG-11, R-29). Esgotada a pilha do widget, é esse ponto.
        """
        from core.editor import historico as historico_mod

        projeto = self.projeto
        if projeto is None:
            return False
        pilha = projeto.historico.desfazer if nome == "desfazer" else projeto.historico.refazer
        ponto = pilha(aba.arquivo)
        if ponto is None:
            return False
        if ponto.ids != (historico_mod.XHTML_DO_CAPITULO,):
            # Não é deste modo: volta à pilha de onde saiu.
            (projeto.historico.refazer if nome == "desfazer" else projeto.historico.desfazer)(aba.arquivo)
            return False
        cap = projeto.livro.capitulo(aba.arquivo)
        if cap is None:
            return False
        historico_mod.aplicar(cap, ponto, "antes" if nome == "desfazer" else "depois")
        aba.widget.carregar(cap.texto_cru or "")
        projeto.marcar_sujo()
        return True

    def _texto_ativo(self) -> TextoRico:
        """O `TextoRico` que recebe formatação e texto: a célula de tabela com o foco, ou o capítulo."""
        return self._texto().ativo()

    def _no_texto(self, nome: str) -> Any:
        return self._texto_ativo().comandos[nome]()

    def _grade(self) -> GradeDeTabela:
        """A grade da tabela sob o cursor (ou com uma célula focada) — o alvo de Formatar → Tabela ▸."""
        texto = self._texto()
        celula = texto.ativo()
        if celula is not texto:
            grade = celula.master
            while grade is not None and not isinstance(grade, GradeDeTabela):
                grade = getattr(grade, "master", None)
            if isinstance(grade, GradeDeTabela):
                return grade
        objeto = texto.objeto_no_cursor()
        if isinstance(objeto, Tabela):
            grade = texto.widget_do_objeto(objeto.id)
            if isinstance(grade, GradeDeTabela):
                return grade
            raise ValueError("esta tabela passa de 400 células e se edita no modo código (F11)")
        raise ValueError("o cursor precisa estar numa tabela (ou numa célula dela)")

    # ==================================================================
    # Navegador e sumário
    # ==================================================================

    def atualizar_navegador(self) -> None:
        self.painel_navegador.atualizar(self.projeto.livro if self.projeto is not None else None,
                                        self.arquivos_marcados)

    def _abrir_do_navegador(self) -> Aba | None:
        href = self.painel_navegador.selecionado()
        if href is None or self.projeto is None:
            return None
        return self.operacoes.abrir_do_navegador(href)

    def abrir_arquivo(self, caminho: str) -> Aba | None:
        """Qualquer entrada do navegador: capítulo, folha, nav/NCX; imagem e OPF avisam."""
        projeto = self._exigir_projeto()
        livro = projeto.livro
        if livro.capitulo(caminho) is not None:
            return self.abrir_capitulo(caminho)
        if caminho in (livro.nav, livro.ncx):
            return self.abrir_leitura(caminho)
        if caminho == livro.opf:
            return self.abrir_leitura(caminho)
        recurso = livro.recurso(caminho)
        if recurso is None:
            raise ValueError(f"{caminho} não está no livro")
        if recurso.tipo_mime.startswith("image/"):
            raise ValueError(f"{caminho}: uma imagem se insere por Inserir → Imagem… (ou vira capa por Livro → Capa…)")
        return self.abrir_recurso(caminho)

    def atualizar_sumario(self) -> None:
        self.painel_sumario.atualizar(self.projeto.livro.sumario if self.projeto is not None else [])

    @property
    def _destinos(self) -> dict[str, str]:
        return self.painel_sumario.destinos

    def _ir_pelo_sumario(self) -> Aba | None:
        destino = self.painel_sumario.destino_selecionado()
        if not destino:
            return None
        return self.ir_para_destino(destino)

    def ir_para_destino(self, destino: str) -> Aba | None:
        """`arquivo#id` → a aba do arquivo, no bloco (texto) ou na linha do `id` (código)."""
        arquivo, _, ancora = destino.partition("#")
        projeto = self._exigir_projeto()
        if projeto.livro.capitulo(arquivo) is None:
            raise ValueError(f"o destino {destino!r} aponta para um capítulo que não existe")
        aba = self.abrir_capitulo(arquivo)
        if ancora and aba.widget is not None:
            if isinstance(aba.widget, TextoRico):
                if aba.widget.modelo_de(ancora) is not None:
                    aba.widget.ir_para(ancora)
                elif ancora in aba.widget.ids_das_notas():
                    aba.widget.ir_para_nota(ancora)
            else:
                indice = aba.widget.texto.search(f'id="{ancora}"', "1.0")
                if indice:
                    aba.widget.ir_para(int(indice.split(".")[0]))
        aba.widget.foco()
        return aba

    # ==================================================================
    # Status, título, atualização
    # ==================================================================

    def status(self, texto: str) -> None:
        """A mensagem passageira da barra; some depois de `PRAZO_DO_STATUS_MS` se ninguém a trocou (ED-24)."""
        self.campos["aviso"].configure(text=texto)
        if self._status_agendado is not None:
            try:
                self.after_cancel(self._status_agendado)
            except tk.TclError:
                pass
            self._status_agendado = None
        if texto:
            try:
                self._status_agendado = self.after(PRAZO_DO_STATUS_MS, lambda t=texto: self._apagar_status(t))
            except tk.TclError:
                self._status_agendado = None

    def _apagar_status(self, texto: str) -> None:
        self._status_agendado = None
        try:
            if self.campos["aviso"].cget("text") == texto:
                self.campos["aviso"].configure(text="")
        except tk.TclError:
            pass

    def _atualizar_titulo(self) -> None:
        if self.projeto is None:
            self.title(TITULO)
            return
        self.title(f"{'• ' if self._sujo() else ''}{self.projeto.nome} — {TITULO}")

    def _atualizar_estado(self) -> None:
        if self.projeto is None:
            self.campos["estado"].configure(text="")
            return
        if self._sujo():
            estado = "• alterado"
        elif self._salvo_em:
            estado = "salvo " + self._salvo_em
        else:
            estado = "sem alterações"
        self.campos["estado"].configure(text=estado)

    def _atualizar_posicao(self, aba: Aba | None) -> None:
        self._atualizar_caractere(aba)
        self._atualizar_zoom(aba)
        if aba is None or aba.widget is None:
            self.campos["posicao"].configure(text="")
            return
        if isinstance(aba.widget, TextoRico):
            bloco_id, deslocamento = aba.widget.posicao()
            ordem = aba.widget.ordem
            n = ordem.index(bloco_id) + 1 if bloco_id in ordem else 0
            self.campos["posicao"].configure(text=f"bloco {n}/{len(ordem)}, car {deslocamento + 1}")
        else:
            linha, coluna = aba.widget.posicao
            self.campos["posicao"].configure(text=f"linha {linha}, col {coluna}")

    def _atualizar_caractere(self, aba: Aba | None) -> None:
        """O caractere depois do cursor, com o nome Unicode e o código (ED-24, como o Sigil)."""
        texto = ""
        widget = getattr(aba, "widget", None) if aba is not None else None
        alvo = getattr(widget, "texto", None)
        if isinstance(widget, TextoRico):
            alvo = widget.ativo().texto
        if alvo is not None:
            try:
                c = alvo.get("insert")
            except tk.TclError:
                c = ""
            if c and c != "\n":
                texto = f"{c} {unicodedata.name(c, 'sem nome')} U+{ord(c):04X}"
        self.campos["caractere"].configure(text=texto)

    def _atualizar_zoom(self, aba: Aba | None) -> None:
        widget = getattr(aba, "widget", None) if aba is not None else None
        if isinstance(widget, TextoRico):
            fator = float(widget.tela.zoom or 1.0)
        elif isinstance(widget, EditorDeCodigo):
            fator = widget.corpo / max(1, widget._corpo_base)
        else:
            fator = 1.0
        self.campos["zoom"].configure(text=f"{round(fator * 100)}%")

    def _agendar_contagem(self) -> None:
        if self._contagem_id is not None:
            try:
                self.after_cancel(self._contagem_id)
            except tk.TclError:
                pass
        try:
            self._contagem_id = self.after(500, self._atualizar_contagem)
        except tk.TclError:
            self._contagem_id = None

    def _atualizar_contagem(self) -> None:
        self._contagem_id = None
        aba = self.aba_ativa()
        if aba is None:
            self.campos["palavras"].configure(text="")
            return
        self.campos["palavras"].configure(text=f"{self._palavras_da_aba(aba):,} palavras".replace(",", "."))

    def _palavras_da_aba(self, aba: Aba) -> int:
        if aba.widget is None:
            return 0
        if isinstance(aba.widget, TextoRico):
            return estatisticas.contar_capitulo(aba.widget.sincronizar()).palavras
        return estatisticas.palavras_de(_RE_TAG.sub(" ", aba.widget.texto_todo()))

    def atualizar(self) -> None:
        """Depois de qualquer mudança de projeto, aba ou modo: menus, barras, status, título, rótulos."""
        if not self.winfo_exists():
            return
        modo = self.modo_atual()
        aba = self.aba_ativa()
        if hasattr(self, "menus"):
            self.menus.atualizar(modo)
        for barra in (self.barra_de_arquivo, self.barra_de_formatacao, self.barra_de_codigo):
            barra.atualizar(self.comandos, modo, self.modos_do_comando)
        self._empilhar_barras()
        self._ajustar_laterais()                    # a coluna da direita é da vista Texto (ED-20)
        self._atualizar_titulo()
        self.abas.rotular()
        if self.projeto is not None:
            capitulos = [c.arquivo for c in self.projeto.livro.capitulos]
            n = capitulos.index(aba.arquivo) + 1 if aba is not None and aba.arquivo in capitulos else 0
            self.campos["capitulo"].configure(text=f"cap {n}/{len(capitulos)}" if n else f"{len(capitulos)} capítulos")
            self.campos["idioma"].configure(text=self.projeto.livro.metadados.idioma)
            self._atualizar_estado()
        else:
            for nome in ("capitulo", "idioma", "estado"):
                self.campos[nome].configure(text="")
        self.campos["modo"].configure(text="MODO CÓDIGO" if modo == "codigo" else "MODO TEXTO")
        self._atualizar_posicao(aba)
        self._atualizar_formato()
        self._atualizar_contagem()
        if aba is not None and isinstance(aba.widget, EditorDeCodigo):
            self.variaveis["numeros_de_linha"].set(aba.widget._numeros_de_linha)
            self.variaveis["realce_da_linha"].set(aba.widget._realce_da_linha)
        if aba is not None and aba.widget is not None:
            self.variaveis["quebra_automatica"].set(str(aba.widget.texto.cget("wrap")) != "none")
        if aba is not None and isinstance(aba.widget, TextoRico):
            self.variaveis["invisiveis"].set(aba.widget._invisiveis)
            self.painel_de_propriedades.texto_rico = aba.widget
        else:
            self.painel_de_propriedades.texto_rico = None
        if not self._foco_no_painel_de_propriedades():
            self.painel_de_propriedades.atualizar()

    # ==================================================================
    # Preferências e layout
    # ==================================================================

    def _preferencias(self) -> dict:
        editor = self.settings.get(CHAVE_DAS_PREFERENCIAS, {})
        return dict(editor) if isinstance(editor, dict) else {}

    def _preferencia(self, chave: str, padrao: Any = None) -> Any:
        return self._preferencias().get(chave, padrao)

    def _gravar_preferencia(self, chave: str, valor: Any) -> None:
        editor = self._preferencias()
        editor[chave] = valor
        self.settings.set(CHAVE_DAS_PREFERENCIAS, editor)
        try:
            self.settings.save()
        except OSError as erro:
            self.log.warning("preferências não gravadas: %s", erro)

    def layout(self) -> dict[str, Any]:
        return {"versao": VERSAO_DO_LAYOUT, "geometria": self.geometry() if self.winfo_exists() else "",
                "paineis": {n: p.visivel for n, p in self.paineis.items() if n != "editor"},
                "barras": {"formatacao": self.variaveis["barra_de_formatacao"].get(),
                           "xadrez": self.variaveis["barra_de_xadrez"].get()},
                "colunas": self._colunas_para_gravar(),
                "pagina_do_pdf": bool(getattr(getattr(self, "original", None), "ligado", False)),
                "zoom_do_pdf": getattr(getattr(self, "original", None), "zoom", "largura"),
                "pagina_no_codigo": bool(getattr(getattr(self, "original", None), "no_codigo", True))}

    def _colunas_para_gravar(self) -> dict[str, int]:
        """A largura de cada coluna lateral: a da tela, ou a lembrada quando ela está fora (ED-20)."""
        colunas = dict(self._larguras_das_colunas)
        if self._colunas_aplicadas or not colunas:
            for grupo in ("esquerda", "direita"):
                largura = self._medir_coluna(grupo)
                if largura is not None and largura > 1:
                    colunas[grupo] = largura
        return colunas

    def _gravar_layout(self) -> None:
        if not self.winfo_exists():
            return
        self._gravar_preferencia("layout", self.layout())

    def _restaurar_layout(self) -> None:
        layout = self._preferencia("layout", {})
        if not isinstance(layout, dict):
            return
        geometria = layout.get("geometria")
        if geometria and re.fullmatch(r"\d+x\d+[+-]\d+[+-]\d+", str(geometria)):
            try:
                self.geometry(str(geometria))
            except tk.TclError:
                pass
        paineis = layout.get("paineis", {})
        if isinstance(paineis, dict):
            for nome, visivel in paineis.items():
                if nome in self.paineis and nome != "editor" and not visivel:
                    self.mostrar_painel(nome, False)
        barras = layout.get("barras", {})
        if isinstance(barras, dict):
            for nome, visivel in barras.items():
                if nome in ("formatacao", "xadrez") and not visivel:
                    self.mostrar_barra(nome, False)
        colunas = layout.get("colunas", {})
        if isinstance(colunas, dict):
            for grupo in ("esquerda", "direita"):
                valor = colunas.get(grupo)
                if isinstance(valor, int) and not isinstance(valor, bool):
                    self._larguras_das_colunas[grupo] = valor
        if hasattr(self, "original"):
            # a aba da coluna direita que o usuário deixou à frente (ED-27)
            self.original.ligado = layout.get("pagina_do_pdf") is True
            # e o zoom da página (ED-28)
            from core.editor.original import ajuste_do_zoom

            self.original.zoom = ajuste_do_zoom(layout.get("zoom_do_pdf", "largura"))
            # e a página na vista Código, que aparece sozinha até o F9 a tirar (ED-29)
            self.original.no_codigo = layout.get("pagina_no_codigo", True) is not False
        if int(layout.get("versao", 0) or 0) < VERSAO_DO_LAYOUT:
            # ED-16: o painel de baixo nasce recolhido — também para quem já tinha um layout
            # gravado, uma vez; depois vale o que o usuário escolher (Ctrl+F e os relatórios o abrem).
            self.mostrar_painel("busca", False)

    # ==================================================================
    # Rascunho, guarda e fechamento
    # ==================================================================

    def _agendar_tique(self) -> None:
        try:
            self._tique_id = self.after(1000, self._tique_agendado)
        except tk.TclError:
            self._tique_id = None

    def _tique_agendado(self) -> None:
        self._tique_id = None
        if not self.winfo_exists():
            return
        try:
            self._tique()
        finally:
            self._agendar_tique()

    def _tique(self) -> bool:
        """Um segundo do rascunho: sincroniza o que está sujo e deixa o `Rascunho` decidir se grava."""
        if self.projeto is None or self.rascunho is None:
            return False
        if self._sujo():
            if any(a.sujo for a in self.abas.abas) and not self.projeto.sujo:
                self.projeto.marcar_sujo()
            self._sincronizar_tudo()
        gravou = self.rascunho.tique()
        if gravou:
            self.log.info("Rascunho gravado: %s", self.rascunho.ultimo_caminho)
            self.status("Rascunho gravado " + time.strftime("%H:%M"))
        return gravou

    def _instalar_guarda_no_parent(self) -> None:
        """Fechar a janela principal passa pela guarda do editor (AC-ED02-6)."""
        try:
            self._protocolo_anterior = str(self.parent.protocol("WM_DELETE_WINDOW") or "")
            self.parent.protocol("WM_DELETE_WINDOW", self._fechar_pelo_parent)
        except tk.TclError:
            self._protocolo_anterior = None

    def _desinstalar_guarda_no_parent(self) -> None:
        if self._protocolo_anterior is None:
            return
        try:
            self.parent.protocol("WM_DELETE_WINDOW", self._protocolo_anterior)
        except tk.TclError:
            pass
        self._protocolo_anterior = None

    def _fechar_pelo_parent(self) -> None:
        anterior = self._protocolo_anterior
        if self.winfo_exists():
            if self._sujo() and self.rascunho is not None:
                self._sincronizar_tudo()
                try:
                    self.rascunho.gravar()
                except OSError as erro:
                    # O disco cheio não pode prender a janela (RG-05, R-04): a guarda
                    # logo abaixo ainda pergunta se salva.
                    self.log.warning("o rascunho não foi gravado ao fechar: %s", erro)
            if not self.fechar():
                return
        if anterior:
            self.parent.tk.eval(anterior)
        else:
            self.parent.destroy()

    def _cancelar_afters(self) -> int:
        """
        Cancela todo `after` agendado pela janela ou por um widget dela (RG-13, R-18) — o
        painel de mensagens que se reagenda a cada 200 ms, o `_ajustar_propriedades`, a
        reconciliação do texto. Sem isto, o editor embutido fechado deixava `after` cujo
        comando o `destroy` apaga, e cada um disparava um `bgerror` ("invalid command
        name …esvaziar"). Devolve quantos cancelou.
        """
        comandos: set[str] = set()
        pilha: list[tk.Misc] = [self]
        while pilha:
            widget = pilha.pop()
            comandos.update(getattr(widget, "_tclCommands", None) or ())
            pilha.extend(widget.winfo_children())
        cancelados = 0
        for ident in self.tk.splitlist(self.tk.call("after", "info")):
            try:
                script = self.tk.splitlist(self.tk.call("after", "info", ident))[0]
            except tk.TclError:
                continue                               # já disparou
            partes = self.tk.splitlist(script) if script else ()
            if partes and partes[0] in comandos:
                self.tk.call("after", "cancel", ident)
                cancelados += 1
        return cancelados

    def fechar(self) -> bool:
        """A guarda (resposta injetável em `caixas.pergunta`); `True` quando fechou."""
        if not self.winfo_exists():
            return True
        if not self._confirmar_descarte():
            return False
        self._gravar_layout()
        if self._tique_id is not None:
            try:
                self.after_cancel(self._tique_id)
            except tk.TclError:
                pass
            self._tique_id = None
        if self._contagem_id is not None:
            try:
                self.after_cancel(self._contagem_id)
            except tk.TclError:
                pass
        if self.projeto is not None:
            self.projeto.fechar()
        self._desinstalar_guarda_no_parent()
        if hasattr(self, "operacoes"):
            self.operacoes.fechar()
        if hasattr(self, "leitura_de_pdf"):
            self.leitura_de_pdf.fechar()
        self.mensagens.desinstalar(self.log)
        try:
            self.task.shutdown()
        except (RuntimeError, tk.TclError) as erro:      # um controlador emprestado pode já estar fechado
            self.log.info("as tarefas do editor já estavam encerradas: %s", erro)
        self._cancelar_afters()
        self.destroy()
        if self.ao_fechar is not None:
            self.ao_fechar()
        return True


# ----------------------------------------------------------------------
# Auxiliares
# ----------------------------------------------------------------------

class ColunaEmAbas(ttk.Notebook):
    """
    A coluna esquerda como abas (ED-16b) — Navegador · Sumário · Estilos —, falando a língua do
    `ttk.PanedWindow` que o resto da janela usa para mostrar e esconder painéis: `panes`, `add`
    e `insert` com `weight` (ignorado), `forget`. `rotulos` dá o texto da aba de cada quadro.
    """

    def __init__(self, master: tk.Misc, **kw: Any):
        super().__init__(master, **kw)
        self.rotulos: dict[str, str] = {}

    def panes(self) -> tuple[str, ...]:
        return tuple(str(t) for t in self.tabs())

    def add(self, child: tk.Misc, weight: int = 1, **kw: Any) -> None:  # noqa: ARG002 — a assinatura do paned
        kw.setdefault("text", self.rotulos.get(str(child), ""))
        super().add(child, **kw)

    def insert(self, pos: Any, child: tk.Misc, weight: int = 1, **kw: Any) -> None:  # noqa: ARG002
        kw.setdefault("text", self.rotulos.get(str(child), ""))
        super().insert(pos, child, **kw)

    def focar(self, quadro: tk.Misc, foco: Callable[[], Any]) -> Callable[[], Any]:
        """O foco de um painel da coluna: a aba dele à frente, e então o widget."""
        def focar() -> Any:
            if str(quadro) in self.panes():
                self.select(quadro)
                self.update_idletasks()
            return foco()
        return focar


def _settings_padrao() -> Any:
    from config.settings import Settings

    return Settings()


def _imagem_do_clipboard() -> bytes | None:
    """A imagem da área de transferência como PNG, pelo `ImageGrab` do PIL (importado só aqui, DEC-07)."""
    try:
        from PIL import ImageGrab
    except ImportError:
        return None
    try:
        imagem = ImageGrab.grabclipboard()
    except Exception:      # noqa: BLE001 — sem imagem, ou plataforma sem ImageGrab
        return None
    if imagem is None or isinstance(imagem, list):
        return None
    import io

    buffer = io.BytesIO()
    imagem.save(buffer, "PNG")
    return buffer.getvalue()


def _task_controller(widget: tk.Misc) -> Any:
    from core.services.task_controller import TaskController

    return TaskController(widget)


def abrir_editor(parent: tk.Misc, caminho: str | None = None, **kw: Any) -> JanelaDoEditor:
    """A porta de entrada da janela principal e da caixa de conclusão: a janela, com o livro aberto."""
    janela = JanelaDoEditor(parent, **kw)
    if caminho:
        janela.executar("abrir", caminho)
    return janela


__all__ = ["JanelaDoEditor", "abrir_editor", "Painel", "ORDEM_DOS_PAINEIS", "FORMATOS_DE_EXPORTACAO", "TITULO"]
