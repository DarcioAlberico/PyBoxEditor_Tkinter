"""
`TextoRico`: o `tk.Text` que desenha o modelo do capítulo e o devolve (ED-03;
SPEC_EDITOR DEC-03, DEC-04, DEC-11, §8.1–§8.5, §8.15).

## O contrato

`carregar(capitulo)` desenha os blocos; `sincronizar()` devolve o `Capitulo` que o
widget contém agora — e é igual (`modelo.igual`) ao carregado enquanto ninguém edita
(AC-ED03-1). Entre um e outro, **toda edição passa pela API** (`inserir`, `apagar`,
`apagar_selecao`, `enter`, `backspace`, `alternar`, `aplicar`, `paragrafo`,
`estilo`, `lista`, `nivel`…): é ela que respeita as faixas protegidas
(`_pode_editar`), mantém as tags de parágrafo cobrindo o bloco inteiro, recalcula a
fonte derivada, registra o ponto de desfazer e avisa `<<Mudou>>`. As teclas chamam a
mesma API; os testes também (§14).

## Como cada coisa mora no widget

Ver `ui/editor/dump.py` (o inverso) e `ui/editor/tags.py` (as tags). O bloco começa
na marca `bloco:<id>` (gravidade `left`, para o que se digita no começo do bloco ficar
dentro dele) e termina no `\\n` antes da marca seguinte. Desenhar um bloco no meio do
texto usa uma marca provisória de gravidade `right` (`fim_ins`): tudo o que se insere
nela fica antes dela, e no fim ela aponta o fim do que entrou — é aí que a marca do
bloco seguinte é reposta, porque com gravidade `left` ela teria ficado presa no
começo do texto novo. O objeto é uma janela embutida registrada no
`RegistroDeObjetos`. A referência de nota é `¹` protegido com `nota:<id>`; a quebra
suave é um `\\n` com `qs`; o marcador de lista é texto com `marcador`+`protegido`.

## A faixa de notas (ED-04, §8.8)

Depois do último bloco do capítulo vem o marco `FaixaDeNotas` (um objeto, "Notas") e,
para cada nota, os parágrafos dela — blocos comuns na `_ordem`, com a tag de
parágrafo `dn:<id>|<tipo>` e, no primeiro, o número como marcador protegido. Editam-se
como qualquer parágrafo; `sincronizar()` os devolve agrupados em `Capitulo.notas`, e o
ponto de desfazer de uma edição numa nota é sobre a **nota inteira** (`Nota`), não sobre
o parágrafo. `inserir_nota` põe a referência no cursor e o cursor na nota; `Esc`
(`voltar_da_nota`) volta à referência; apagar a última referência apaga a nota.

## Objetos vivos, células e o texto de fora

A tabela é uma `GradeDeTabela` (`ui/editor/tabela.py`) de células que são `TextoRico`
em modo célula (`celula=True`: sem calha, sem barra, altura pelas linhas exibidas, com o
`dono` apontando o texto de fora). O registro pergunta à grade o modelo atual quando o
`dump` chega a ela, e uma edição numa célula vira um ponto de desfazer sobre a tabela
inteira no texto de fora. As ligações de teclado moram numa bindtag de **classe**
(`EditorAtalhosTexto`), ligada uma vez por interpretador, cujo handler despacha para o
`TextoRico` dono do widget que recebeu a tecla (`_INSTANCIAS`) — uma bindtag de classe
com closures sobre `self` serviria só o último widget criado.

## O modelo por bloco, e o desfazer

O widget guarda o **último modelo de cada bloco** (`_modelo`). Depois de cada edição,
`_reconciliar` reaplica as tags de parágrafo, refaz a fonte derivada, relê só os
blocos tocados pelo `dump` e registra no `Historico` um ponto `(ids, antes, depois)`
— a digitação contínua coalesce (DEC-04). Desfazer aplica o `antes` ao modelo e
redesenha o capítulo; é por isso que nem `undo=True` nem cópias do documento existem
aqui. Quem diz **quais** blocos uma edição tocou é o proxy do comando Tcl (o mesmo
truque do modo código): cada `insert`/`delete` que passa por ele anota os blocos do
intervalo, e o `mark previous` do Tk acha o bloco de um índice em uma ou duas chamadas. O proxy é um
`proc` Tcl (`ui/editor/proxy.py`), não um comando Python: um erro Tcl dentro de um comando
Python derruba o `mainloop` mesmo quando o Python o captura (ED-04).
"""

from __future__ import annotations

import copy
import time
import logging
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Iterable

from core.editor import css_minima, modelo
from core.editor.historico import Historico, Ponto
from core.editor.modelo import (Bloco, Capitulo, Nota, Paragrafo, Tabela, Trecho)
from ui.editor import dump as dump_mod
from ui.editor import proxy as proxy_mod
from ui.editor import tags as T
from core.log import logger, uma_vez
from ui.editor.calha import Calha
from ui.editor.dump import ID_DA_FAIXA, FaixaDeNotas
from ui.editor.objetos import RegistroDeObjetos
from ui.editor.tabela import LIMITE as LIMITE_DE_CELULAS
from ui.editor.tags import EstiloDeTela, Estilos, Fontes
from ui.editor.texto_rico_comum import (  # noqa: F401 (reexportados)
    ALINHAMENTO_DO_OBJETO, ATRASO_DA_CELULA_MS, ATRIBUTOS_ALTERNAVEIS, MARCA_DE_INSERCAO, PASSO_DA_FONTE_PT,
    PREFIXOS_DE_APLICAR, PREFIXOS_DE_PARAGRAFO, SIMBOLO_DA_PAGINA, SIMPLES_DE_PARAGRAFO, SOBRESCRITOS, TIPOS_DE_NOTA,
    TIPOS_DE_OBJETO, _RE_PALAVRA_ANTES, _RE_PALAVRA_DEPOIS, _achatar, _contagem, _montar_lista, _numero_ou_nenhum,
    _sobrescrito, _valor_de_tag)
from ui.editor.texto_desenho import _DesenhoMixin
from ui.editor.texto_sincronizar import _SincronizarMixin
from ui.editor.texto_notas import _NotasMixin
from ui.editor.texto_objetos import _ObjetosMixin
from ui.editor.texto_propriedades import _PropriedadesMixin
from ui.editor.texto_formatacao import _FormatacaoMixin

log = logger(__name__)

BINDTAG = "EditorAtalhosTexto"
INVISIVEIS = {"paragrafo": "¶", "tab": "→", "quebra": "⏎", "nbsp": "°"}
#: `TextoRico` por caminho do `tk.Text` — o despacho da bindtag de classe (ver o cabeçalho).
_INSTANCIAS: dict[str, "TextoRico"] = {}
#: Tags de caractere que **não** se estendem ao que se digita depois delas: o link e a
#: referência (ED-04), e os átomos de xadrez (ED-05) — o NAG com código, a figurina, a
#: chave de índice e a fonte de símbolos valem para o símbolo, não para o " Nc6" que vem.
NAO_SE_ESTENDEM = ("link:", "ref:", "nag:", "chave:", "papel:nag", "papel:figurina", "papel:jogador",
                   "papel:abertura", "fam:simbolos")
#: O que fecha um token de notação ao digitar (ED-05): espaço e a pontuação que segue um lance.
SEPARADORES_DE_TOKEN = frozenset(" \t,;:.)]!?")


class TextoRico(_DesenhoMixin, _SincronizarMixin, _NotasMixin, _ObjetosMixin, _PropriedadesMixin,
                _FormatacaoMixin, ttk.Frame):
    def __init__(self, master: tk.Misc, estilo_de_tela: EstiloDeTela | None = None, folhas: Any = (),
                 historico: Historico | None = None, relogio: Callable[[], float] = time.monotonic,
                 arquivo: str = "capitulo", *, celula: bool = False, dono: "TextoRico | None" = None,
                 estilos: Estilos | None = None, fontes: Fontes | None = None,
                 recursos: Callable[[str], bytes | None] | None = None,
                 ao_ativar: Callable[[Any], Any] | None = None, **kw: Any):
        super().__init__(master, **kw)
        self.celula = bool(celula)
        self.dono = dono
        self.tela = estilo_de_tela or (dono.tela if dono is not None else EstiloDeTela())
        self.estilos = estilos or Estilos(self.tela, None)
        self.fontes = fontes or Fontes(self)
        self.historico = historico or Historico(relogio=relogio)
        self.relogio = relogio
        self.arquivo = arquivo
        self.recursos = recursos
        self.ao_ativar = ao_ativar
        self.registro = RegistroDeObjetos()
        #: Os ganchos que a grade de tabela põe numa célula (ED-04, §8.6).
        self.ao_tab: Callable[[int], Any] | None = None
        #: O gancho das figurinas ao digitar (ED-05, §11.5): `(id do bloco, deslocamento antes do
        #: separador) -> bool` — chamado depois de um espaço ou pontuação entrar num parágrafo.
        self.ao_fechar_token: Callable[[str, int], bool] | None = None
        self.ao_escape: Callable[[], Any] | None = None
        self.ao_sair_vertical: Callable[[int], Any] | None = None
        self.ao_sair_horizontal: Callable[[int], Any] | None = None

        if self.celula:
            self.texto = tk.Text(self, undo=False, wrap="word", highlightthickness=1, padx=4, pady=2, spacing3=0,
                                 exportselection=False, insertwidth=2, height=1, width=12,
                                 highlightbackground="#c8c8c8", highlightcolor="#0645ad")
            self.calha = _SemCalha()               # uma célula não tem margem de ícones
            self.barra = None
            self.texto.pack(fill="both", expand=True)
        else:
            self.texto = tk.Text(self, undo=False, wrap="word", highlightthickness=2, padx=12, pady=8, spacing3=4,
                                 exportselection=False, insertwidth=2)
            self.calha = Calha(self, self.texto)
            self.barra = ttk.Scrollbar(self, orient="vertical", command=self.texto.yview)
            self.texto.configure(yscrollcommand=self._rolagem)
            self.calha.grid(row=0, column=0, sticky="ns")
            self.texto.grid(row=0, column=1, sticky="nsew")
            self.barra.grid(row=0, column=2, sticky="ns")
            self.rowconfigure(0, weight=1)
            self.columnconfigure(1, weight=1)

        self._modelo: dict[str, Bloco] = {}
        self._ordem: list[str] = []
        self._posicoes_antigas: dict[str, int] = {}
        self._notas: list[Nota] = []
        self._capitulo: Capitulo | None = None
        self._ptags: dict[str, tuple[str, ...]] = {}
        self._tocados: set[str] = set()
        self._em_carga = False
        self._em_desfazer = False
        self._reconciliando = False
        self._sujo = False
        self._pendente: dict[str, Any] = {}
        self._pendente_em = ""
        self._pincel: tuple[str, ...] | None = None
        self._invisiveis = False
        self._simples = False
        self._composto = 0
        self._ids_compostos: set[str] = set()
        self._modelo_antes: dict[str, Bloco] = {}
        self._notas_antes: list[Nota] = []
        self._rotulo_composto = ""
        self._objeto_selecionado: str | None = None
        self._reconciliacao_agendada: str | None = None
        self._antes_forcado: dict[str, Bloco] = {}
        self._configuradas: set[str] = set()
        if estilos is None:
            self.definir_folhas(folhas)
        T.configurar(self.texto, self.estilos, self.fontes, preguicoso=self.celula)
        self._instalar_proxy()
        self._instalar_ligacoes()
        self.comandos: dict[str, Callable[..., Any]] = {
            "desfazer": self.desfazer, "refazer": self.refazer,
            "negrito": lambda: self.alternar("negrito"), "italico": lambda: self.alternar("italico"),
            "sublinhado": lambda: self.alternar("sublinhado"), "tachado": lambda: self.alternar("tachado"),
            "versalete": lambda: self.alternar("versalete"), "sobrescrito": lambda: self.alternar("sobrescrito"),
            "subscrito": lambda: self.alternar("subscrito"), "aumentar_fonte": self.aumentar_fonte,
            "diminuir_fonte": self.diminuir_fonte, "limpar_caractere": self.limpar_caractere,
            "limpar_paragrafo": self.limpar_paragrafo, "estilo": self.estilo,
            "estilo_de_caractere": self.estilo_de_caractere, "lista": self.lista, "nivel": self.nivel,
            "mudar_caixa": self.mudar_caixa, "pincel_copiar": self.pincel_copiar,
            "pincel_aplicar": self.pincel_aplicar,
            "alinhar_esquerda": lambda: self.paragrafo(alinhamento="esquerda"),
            "alinhar_centro": lambda: self.paragrafo(alinhamento="centro"),
            "alinhar_direita": lambda: self.paragrafo(alinhamento="direita"),
            "justificar": lambda: self.paragrafo(alinhamento="justificado"),
            "apagar_palavra_anterior": lambda: self.apagar_palavra(-1),
            "apagar_palavra_seguinte": lambda: self.apagar_palavra(1),
            "selecionar_paragrafo": self.selecionar_paragrafo, "selecionar_bloco": self.selecionar_bloco,
            "selecionar_tudo": self.selecionar_tudo, "invisiveis": self.invisiveis, "zoom": self.zoom,
            "enter": self.enter, "backspace": self.backspace, "apagar_selecao": self.apagar_selecao,
            "quebra_de_linha": self.inserir_quebra_suave, "quebra_de_pagina": self.inserir_quebra_de_pagina,
            "inserir_separador": self.inserir_separador,
            "nota_de_rodape": lambda: self.inserir_nota("rodape"), "nota_de_fim": lambda: self.inserir_nota("fim"),
        }

    # ------------------------------------------------------------------
    # Folhas, estilos, tags sob demanda
    # ------------------------------------------------------------------

    def definir_folhas(self, folhas: Any) -> None:
        """As folhas do capítulo (`{href: texto}` ou pares), em cascata, na ordem dos `<link>`."""
        pares = list(folhas.items()) if isinstance(folhas, dict) else [tuple(p) for p in folhas]
        lidas, nomes = [], []
        for href, texto in pares:
            try:
                lidas.append(css_minima.ler(texto))
                nomes.append(href)
            except Exception:      # noqa: BLE001 — folha ilegível não impede o capítulo de abrir
                continue
        self.estilos = Estilos(self.tela, css_minima.cascata(lidas, nomes) if lidas else None)
        self._configuradas.clear()

    def _garantir_tag(self, tag: str) -> None:
        if tag in self._configuradas:
            return
        if T.e_de_paragrafo(tag):
            T.configurar_paragrafo(self.texto, tag, self.estilos, self.fontes)
        elif T.e_de_caractere(tag) and ":" in tag:
            T.configurar_caractere(self.texto, tag, self.estilos, self.fontes)
        elif tag.startswith(("lista:", "marc:", "ini:", "sub:", "pid:", "pcls:", "pex:", "ncab:")):
            self.texto.tag_configure(tag)
        elif self.celula and T.e_fixa(tag):
            T.configurar_fixa(self.texto, tag, self.estilos, self.fontes)
        self._configuradas.add(tag)

    def _tag_de_fonte(self, estilo: str, tags: Iterable[str]) -> str:
        nome, atributos = T.fonte_derivada(self.estilos, estilo, tags)
        if nome not in self._configuradas:
            T.configurar_fonte(self.texto, nome, atributos, self.fontes, self.estilos)
            self._configuradas.add(nome)
        return nome

    # ------------------------------------------------------------------
    # Proxy do comando Tcl: saber o que a edição tocou
    # ------------------------------------------------------------------

    def _instalar_proxy(self) -> None:
        """O `proc` Tcl de `ui/editor/proxy.py`: `_antes` anota os blocos que um `insert`/`delete` toca."""
        self._original = proxy_mod.instalar(self.texto, self._antes_do_comando, self._depois_do_comando)

    def _antes_do_comando(self, comando: str, args: tuple[str, ...]) -> None:
        if self._em_carga or not args:
            return
        ini = self.texto.index(args[0])
        if comando == "delete":
            fim = self.texto.index(args[1]) if len(args) > 1 else self.texto.index(f"{ini}+1c")
        else:
            fim = ini
        self._tocados.update(self._blocos_entre(ini, fim))

    def _depois_do_comando(self, comando: str, args: tuple[str, ...]) -> None:
        if comando == "mark" and len(args) >= 3 and args[0] == "set" and args[1] == "insert":
            self._cursor_moveu()
        elif comando == "yview" and args:
            self._agendar_calha()

    def _agendar_calha(self) -> None:
        try:
            self.after_idle(self.calha.redesenhar)
        except tk.TclError:
            pass

    def _rolagem(self, *args: Any) -> None:
        self.barra.set(*args)
        self._agendar_calha()

    def _cursor_moveu(self) -> None:
        if self._pendente and self.texto.index("insert") != self._pendente_em:
            self._pendente = {}
        try:
            self.texto.event_generate("<<CursorMoveu>>")
        except tk.TclError:
            pass

    # ------------------------------------------------------------------
    # Marcas e blocos
    # ------------------------------------------------------------------

    def _marca(self, bloco_id: str) -> str:
        return dump_mod.PREFIXO_DA_MARCA + bloco_id

    def _inicio_de(self, bloco_id: str) -> str:
        return self.texto.index(self._marca(bloco_id))

    def _fim_de(self, bloco_id: str) -> str:
        """O índice **depois** do `\\n` terminal do bloco (= o começo do seguinte, ou `end-1c`)."""
        i = self._ordem.index(bloco_id)
        if i + 1 < len(self._ordem):
            return self._inicio_de(self._ordem[i + 1])
        return self.texto.index("end-1c")

    def _bloco_em(self, indice: str) -> str | None:
        """O id do bloco que contém `indice` — pelo `mark previous` (uma ou duas chamadas)."""
        if not self._ordem:
            return None
        # `mark previous` começa **antes** do índice: o `+1c` inclui as marcas que estão nele.
        marca = self.texto.mark_previous(f"{indice}+1c")
        while marca:
            if marca.startswith(dump_mod.PREFIXO_DA_MARCA):
                bloco_id = marca[len(dump_mod.PREFIXO_DA_MARCA):]
                if bloco_id in self._modelo or bloco_id in self._ordem:
                    return bloco_id
            marca = self.texto.mark_previous(marca)
        return self._ordem[0]

    def _blocos_entre(self, ini: str, fim: str) -> list[str]:
        """Os blocos que o intervalo `[ini, fim]` toca, na ordem."""
        if not self._ordem:
            return []
        primeiro = self._bloco_em(ini)
        if primeiro is None:
            return []
        saida = [primeiro]
        fim = self.texto.index(fim)
        i = self._ordem.index(primeiro) + 1
        while i < len(self._ordem) and self.texto.compare(self._inicio_de(self._ordem[i]), "<", fim):
            saida.append(self._ordem[i])
            i += 1
        return saida

    def bloco_atual(self) -> str | None:
        return self._bloco_em("insert")

    def modelo_de(self, bloco_id: str) -> Bloco | None:
        return self._modelo.get(bloco_id)

    @property
    def ordem(self) -> list[str]:
        return list(self._ordem)

    def _seguinte(self, bloco_id: str) -> str | None:
        i = self._ordem.index(bloco_id)
        return self._ordem[i + 1] if i + 1 < len(self._ordem) else None

    # ------------------------------------------------------------------
    # Guarda de edição
    # ------------------------------------------------------------------

    def _pode_editar(self, ini: str, fim: str | None = None) -> bool:
        """`False` se o intervalo (ou o ponto de inserção) toca uma faixa protegida."""
        texto = self.texto
        ini = texto.index(ini)
        bloco = self._modelo.get(self._bloco_em(ini) or "")
        if isinstance(bloco, TIPOS_DE_OBJETO):
            return False           # o bloco de um objeto é a janela e o `\n`: texto não entra nele
        if fim is None:
            depois, antes = texto.tag_names(ini), texto.tag_names(f"{ini}-1c") if texto.compare(ini, ">", "1.0") else ()
            dentro = ("protegido" in depois and "protegido" in antes and not any(T.e_quebra(t) for t in depois)
                      and not any(T.e_quebra(t) for t in antes) and "objeto" not in depois)
            return not dentro
        fim = texto.index(fim)
        i = ini
        while texto.compare(i, "<", fim):
            tags = texto.tag_names(i)
            if "protegido" in tags and not any(T.e_quebra(t) for t in tags) and "invisivel" not in tags:
                return False
            i = texto.index(f"{i}+1c")
        return True

    def _e_referencia_de_nota(self, indice: str) -> str:
        """O id da nota se o caractere em `indice` é uma referência de nota; senão ""."""
        return next((T.valor(t) for t in self.texto.tag_names(indice) if t.startswith("nota:")), "")

    def _sobre_objeto(self, indice: str = "insert") -> str | None:
        """O id do bloco-objeto quando o cursor está **sobre** a janela dele (antes dela), senão `None`."""
        indice = self.texto.index(indice)
        if "objeto" not in self.texto.tag_names(indice):
            return None
        bloco_id = self._bloco_em(indice)
        bloco = self._modelo.get(bloco_id) if bloco_id else None
        return bloco_id if isinstance(bloco, TIPOS_DE_OBJETO) else None

    # ------------------------------------------------------------------
    # Estado, seleção, posição
    # ------------------------------------------------------------------

    @property
    def sujo(self) -> bool:
        return self._sujo

    def marcar_limpo(self) -> None:
        self._sujo = False

    def foco(self) -> None:
        self.texto.focus_set()

    def selecao(self) -> tuple[str, str] | None:
        try:
            return self.texto.index("sel.first"), self.texto.index("sel.last")
        except tk.TclError:
            return None

    def posicao(self) -> tuple[str | None, int]:
        """`(id do bloco, deslocamento no texto do modelo)` do cursor."""
        return self.posicao_de("insert")

    def posicao_de(self, indice: str) -> tuple[str | None, int]:
        """`(id do bloco, deslocamento no texto do modelo)` de qualquer índice do widget (a busca, ED-06)."""
        bloco_id = self._bloco_em(indice)
        if bloco_id is None:
            return None, 0
        return bloco_id, self._deslocamento(indice, bloco_id)

    def _deslocamento(self, indice: str, bloco_id: str) -> int:
        """Quantos caracteres do **modelo** há do começo do bloco até `indice`."""
        n = 0
        indice = self.texto.index(indice)
        for chave, valor, i in self._dump(self._inicio_de(bloco_id), indice):
            pass
        i = self._inicio_de(bloco_id)
        texto = self.texto
        while texto.compare(i, "<", indice):
            tags = texto.tag_names(i)
            if not ("invisivel" in tags or "marcador" in tags
                    or ("protegido" in tags and not any(T.e_quebra(t) for t in tags))):
                n += 1
            i = texto.index(f"{i}+1c")
        return n

    def indice_de(self, bloco_id: str, deslocamento: int) -> str | None:
        ini, fim = self._inicio_de(bloco_id), self._fim_de(bloco_id)
        itens = [("mark", self._marca(bloco_id), ini)] + [it for it in self._dump(ini, fim) if it[0] != "mark"]
        return dump_mod.indice_de(itens, bloco_id, deslocamento)

    def selecionar(self, ini: int, fim: int, bloco_id: str | None = None) -> None:
        """Seleciona `[ini, fim)` do **texto do modelo** do bloco (o atual por omissão)."""
        bloco_id = bloco_id or self.bloco_atual()
        if bloco_id is None:
            return
        a, b = self.indice_de(bloco_id, ini), self.indice_de(bloco_id, fim)
        if a is not None and b is not None:
            self.selecionar_indices(a, b)

    def selecionar_indices(self, ini: str, fim: str) -> None:
        self._deselecionar_objetos()
        self.texto.tag_remove("sel", "1.0", "end")
        self.texto.tag_add("sel", ini, fim)
        self.texto.mark_set("insert", fim)

    def selecionar_paragrafo(self) -> None:
        bloco_id = self.bloco_atual()
        if bloco_id:
            self.selecionar_indices(self._inicio_de(bloco_id), f"{self._fim_de(bloco_id)}-1c")

    def selecionar_bloco(self) -> None:
        bloco_id = self.bloco_atual()
        if bloco_id:
            self.selecionar_indices(self._inicio_de(bloco_id), self._fim_de(bloco_id))

    def selecionar_tudo(self) -> None:
        """Todo o capítulo — sem a faixa de notas, como o Ctrl+A do Word não pega as notas."""
        fim = self._inicio_de(ID_DA_FAIXA) if self._tem_faixa() else "end-1c"
        self.selecionar_indices("1.0", fim)

    def selecionar_objeto(self, bloco_id: str) -> None:
        """Seleciona o bloco-objeto inteiro e o realça no desenho dele (`sel-objeto`)."""
        self.selecionar_indices(self._inicio_de(bloco_id), self._fim_de(bloco_id))
        self.texto.mark_set("insert", self._inicio_de(bloco_id))
        widget = self.widget_do_objeto(bloco_id)
        if widget is not None and hasattr(widget, "selecionar"):
            widget.selecionar(True)
            self._objeto_selecionado = bloco_id

    def ir_ao_objeto(self, objeto: Any) -> bool:
        """
        Leva o cursor ao objeto: o bloco-objeto fica selecionado, e a ilha inline (um `Trecho`)
        fica com o cursor na janela dela. É o que a ação principal faz antes de agir, porque o
        duplo clique no desenho a chama com o cursor onde estava. `False` se não está no texto.
        """
        if isinstance(objeto, Bloco):
            if self.registro.nome_de(objeto.id) is None:
                return False
            self.selecionar_objeto(objeto.id)
            return True
        for nome in self.texto.window_names():
            if self.registro.objeto_registrado(str(nome)) is objeto:
                self._deselecionar_objetos()
                self.texto.tag_remove("sel", "1.0", "end")
                self.texto.mark_set("insert", self.texto.index(nome))
                return True
        return False

    def _deselecionar_objetos(self) -> None:
        if self._objeto_selecionado is not None:
            widget = self.widget_do_objeto(self._objeto_selecionado)
            if widget is not None and hasattr(widget, "selecionar"):
                try:
                    widget.selecionar(False)
                except tk.TclError:
                    pass
            self._objeto_selecionado = None

    def _objeto_da_selecao(self) -> str | None:
        """O id do objeto quando a seleção é exatamente o bloco dele."""
        selecao = self.selecao()
        if not selecao:
            return None
        ini, fim = selecao
        bloco_id = self._bloco_em(ini)
        if bloco_id and isinstance(self._modelo.get(bloco_id), TIPOS_DE_OBJETO) \
                and self.texto.compare(ini, "==", self._inicio_de(bloco_id)) \
                and self.texto.compare(fim, "<=", self._fim_de(bloco_id)) \
                and self.texto.compare(fim, ">", ini):
            return bloco_id
        return None

    def ir_para(self, bloco_id: str, deslocamento: int = 0) -> None:
        """Põe o cursor no `deslocamento`-ésimo caractere do modelo do bloco; desfaz a seleção."""
        indice = self.indice_de(bloco_id, deslocamento)
        if indice is not None:
            self.texto.tag_remove("sel", "1.0", "end")
            self.texto.mark_set("insert", indice)
            self.texto.see("insert")

    # ------------------------------------------------------------------
    # Edição de texto
    # ------------------------------------------------------------------

    def _dentro_do_texto(self, indice: str) -> str:
        """Um índice depois do `\n` terminal do último bloco volta para antes dele (nada fica fora de bloco)."""
        if self._ordem and self.texto.compare(indice, ">=", "end-1c"):
            return self.texto.index("end-2c")
        return indice

    def ir_para_o_fim(self) -> None:
        """O cursor no fim do último bloco (antes do `\n` terminal); num widget vazio, em `1.0`."""
        if self._ordem:
            self.texto.mark_set("insert", f"{self._fim_de(self._ordem[-1])}-1c")
        else:
            self.texto.mark_set("insert", "1.0")

    def _tags_para_inserir(self, indice: str) -> tuple[tuple[str, ...], tuple[str, ...], str]:
        """`(ptags, ctags, estilo)` do que se digita em `indice`: as do bloco e as do caractere anterior."""
        bloco_id = self._bloco_em(indice)
        ptags = self._ptags.get(bloco_id, ("p:corpo",)) if bloco_id else ("p:corpo",)
        estilo = next((T.valor(t) for t in ptags if t.startswith("p:")), "corpo")
        anterior: tuple[str, ...] = ()
        if bloco_id and self.texto.compare(indice, ">", self._inicio_de(bloco_id)):
            anterior = tuple(self.texto.tag_names(f"{indice}-1c"))
        seguinte = tuple(self.texto.tag_names(indice))
        ctags = []
        for tag in anterior:
            if not T.e_de_caractere(tag) or tag.startswith(("nota:", "pagina:")):
                continue
            if tag.startswith(NAO_SE_ESTENDEM) and tag not in seguinte:
                continue           # o link, o NAG, a figurina… não se estendem ao que se digita depois deles
            ctags.append(tag)
        li = next((t for t in anterior if t.startswith("li:")), None) or \
            next((t for t in seguinte if t.startswith("li:")), None)
        if li and li not in ptags:
            ptags = ptags + (li,)
        return ptags, tuple(ctags), estilo

    def _aplicar_pendente(self, ctags: tuple[str, ...]) -> tuple[str, ...]:
        tags = list(ctags)
        for chave, valor in self._pendente.items():
            if chave in ATRIBUTOS_ALTERNAVEIS:
                tag = ATRIBUTOS_ALTERNAVEIS[chave]
                if tag in ("sobre", "sub"):
                    tags = [t for t in tags if t not in ("sobre", "sub")]
                if valor and tag not in tags:
                    tags.append(tag)
                elif not valor and tag in tags:
                    tags.remove(tag)
            elif chave == "codigo":
                tags = [t for t in tags if t != "code"] + (["code"] if valor else [])
            elif chave in PREFIXOS_DE_APLICAR:
                pref = PREFIXOS_DE_APLICAR[chave]
                tags = [t for t in tags if not t.startswith(pref)]
                if valor not in (None, ""):
                    tags.append(T.nome(pref, _valor_de_tag(valor)))
        return tuple(tags)

    def inserir(self, texto: str, indice: str | None = None) -> bool:
        """Insere no cursor (ou em `indice`), com o formato do que vem antes e o pendente; `\\n` é `enter()`."""
        if not self._ordem:
            self._desenhar_bloco(Paragrafo(trechos=[]), "end-1c")
            self._tocados.clear()
        indice = self._dentro_do_texto(self.texto.index(indice or "insert"))
        if not self._pode_editar(indice):
            return False
        while "marcador" in self.texto.tag_names(indice):
            indice = self.texto.index(f"{indice}+1c")
        ptags, ctags, estilo = self._tags_para_inserir(indice)
        if self._pendente and indice == self._pendente_em:
            ctags = self._aplicar_pendente(ctags)
        self._pendente = {}
        self._pendente_em = ""
        self.texto.mark_set("insert", indice)
        for k, parte in enumerate(texto.split("\n")):
            if k:
                self.enter()
                ptags, _c, estilo = self._tags_para_inserir("insert")
            if parte:
                self._simples = len(parte) == 1
                self.texto.mark_set(MARCA_DE_INSERCAO, "insert")
                self.texto.mark_gravity(MARCA_DE_INSERCAO, "right")
                self._inserir_segmento(parte, ptags, ctags, estilo)
                self.texto.mark_set("insert", MARCA_DE_INSERCAO)
                self.texto.mark_unset(MARCA_DE_INSERCAO)
                self._reconciliar()
                if self.ao_fechar_token is not None and len(parte) == 1 and parte in SEPARADORES_DE_TOKEN:
                    self._fechou_token()
        return True

    def _fechou_token(self) -> None:
        """Um separador acabou de entrar: o gancho (figurinas ao digitar) vê o token que ficou antes dele."""
        bloco_id, desloc = self.posicao()
        if bloco_id is None or desloc <= 1 or self.ao_fechar_token is None:
            return
        try:
            self.ao_fechar_token(bloco_id, desloc - 1)
        except Exception as erro:      # noqa: BLE001 — um gancho que falha não pode travar a digitação
            uma_vez(log, "gancho-do-token", logging.WARNING,
                    "o gancho do token falhou (%s: %s): as figurinas ao digitar param", type(erro).__name__, erro)

    def inserir_formatado(self, texto: str, **atributos: Any) -> bool:
        """Insere `texto` já com os atributos de trecho (`papel`, `nag`, `familia`, `ref`, `link`…)."""
        if self.selecao():
            self.apagar_selecao()
        self._pendente = dict(atributos)
        self._pendente_em = self.texto.index("insert")
        try:
            return self.inserir(texto)
        finally:
            self._pendente = {}

    def inserir_objeto(self, objeto: Bloco | Trecho) -> str:
        """
        Um objeto novo: um bloco (diagrama, figura, tabela, ilha, marca…) entra como bloco
        **depois** do bloco do cursor; um `Trecho(ilha=…)` entra inline no cursor. Desenhado
        por `ObjetoGenerico` até a fase que lhe dá desenho próprio. Devolve o id do bloco.
        """
        if isinstance(objeto, Trecho):
            if not objeto.ilha:
                raise ValueError("só um trecho-ilha entra como objeto inline")
            if not self._ordem:
                self.inserir("")
            indice = self.texto.index("insert")
            if not self._pode_editar(indice):
                raise ValueError("o cursor está numa faixa protegida")
            bloco_id = self._bloco_em(indice)
            ptags, _c, _e = self._tags_para_inserir(indice)
            self.texto.mark_set(MARCA_DE_INSERCAO, indice)
            self.texto.mark_gravity(MARCA_DE_INSERCAO, "right")
            self._inserir_objeto(objeto, ptags, inline=True)
            self.texto.mark_set("insert", MARCA_DE_INSERCAO)
            self.texto.mark_unset(MARCA_DE_INSERCAO)
            self._simples = False
            self._reconciliar({bloco_id} if bloco_id else None)
            return bloco_id or ""
        if not isinstance(objeto, TIPOS_DE_OBJETO) or isinstance(objeto, FaixaDeNotas):
            raise ValueError(f"não é um objeto: {type(objeto).__name__}")
        if self.celula:
            raise ValueError("uma célula de tabela não recebe figura, tabela nem ilha de bloco (sem aninhar, §8.6)")
        if isinstance(objeto, Tabela) and len(objeto.filas) * objeto.colunas > LIMITE_DE_CELULAS:
            raise ValueError(f"a tabela teria {len(objeto.filas) * objeto.colunas} células; o máximo é "
                             f"{LIMITE_DE_CELULAS} (§8.6)")
        if objeto.id in self._ordem:
            objeto.id = modelo.id_novo()
        atual = self.bloco_atual()
        if self.em_nota():
            raise ValueError("uma nota não recebe objeto de bloco: o cursor está na faixa de notas (Esc sai)")
        if atual is None or (atual == ID_DA_FAIXA and not self._ids_do_capitulo()):
            self._desenhar_bloco(objeto, "1.0" if self._tem_faixa() else "end-1c",
                                 ID_DA_FAIXA if self._tem_faixa() else None)
        elif atual == ID_DA_FAIXA:
            anterior = self._ids_do_capitulo()[-1]
            self._desenhar_bloco(objeto, self._fim_de(anterior), ID_DA_FAIXA)
        else:
            self._desenhar_bloco(objeto, self._fim_de(atual), self._seguinte(atual))
        self._tocados.discard(objeto.id)
        self._modelo.pop(objeto.id, None)          # "antes" vazio: o ponto de desfazer é a inserção
        self._simples = False
        self._reconciliar({objeto.id})
        self.texto.mark_set("insert", self._inicio_de(objeto.id))
        return objeto.id

    def inserir_bloco_no_cursor(self, bloco: Bloco) -> str:
        """
        Um bloco **no cursor**: no meio de um parágrafo, o parágrafo é partido e o bloco
        entra entre as metades (a quebra de página do `Ctrl+Enter`); no começo, entra
        antes; no fim ou num objeto, depois. Devolve o id do bloco; um desfazer só.
        """
        atual = self.bloco_atual()
        modelo_atual = self._modelo.get(atual) if atual else None
        if atual is None or not isinstance(modelo_atual, Paragrafo) or isinstance(modelo_atual, TIPOS_DE_OBJETO) \
                or self.em_nota():
            return self.inserir_objeto(bloco)
        desloc = self._deslocamento("insert", atual)
        comprimento = len(modelo.texto_de(modelo_atual))
        self._abrir_composto("inserir")
        try:
            if desloc == 0 and comprimento > 0:
                if bloco.id in self._ordem:
                    bloco.id = modelo.id_novo()
                self._desenhar_bloco(bloco, self._inicio_de(atual), atual)
                self._modelo.pop(bloco.id, None)
                self._reconciliar({bloco.id})
            else:
                if 0 < desloc < comprimento:
                    self.enter()
                    self.texto.mark_set("insert", f"{self._fim_de(atual)}-1c")
                self.inserir_objeto(bloco)
        finally:
            self._fechar_composto()
        self.texto.mark_set("insert", self._inicio_de(bloco.id))
        return bloco.id

    # ------------------------------------------------------------------
    # Tela: zoom, invisíveis, largura
    # ------------------------------------------------------------------

    def zoom(self, fator: float) -> float:
        """Só a tela: redesenha com o corpo multiplicado; o modelo não muda."""
        self.tela.zoom = max(0.5, min(4.0, float(fator)))
        self._configuradas.clear()
        T.configurar(self.texto, self.estilos, self.fontes, preguicoso=self.celula)
        self._redesenhar_tudo()
        return self.tela.zoom

    def _redesenhar_tudo(self) -> None:
        self._reconciliar()
        posicao = self.posicao()
        blocos = [self._modelo[i] for i in self._ids_do_capitulo() if i in self._modelo]
        notas, capitulo, sujo = self.notas_atuais(), self._capitulo, self._sujo
        invisiveis = self._invisiveis
        self._invisiveis = False
        self.carregar_blocos(blocos, notas)
        self._capitulo, self._sujo = capitulo, sujo
        if invisiveis:
            self.invisiveis(True)
        if posicao[0] and posicao[0] in self._ordem:
            self.ir_para(posicao[0], posicao[1])

    def invisiveis(self, mostrar: bool) -> bool:
        """`¶` no fim do bloco, `⏎` na quebra suave, `°` no espaço inseparável — protegidos, fora do `dump`."""
        if mostrar == self._invisiveis:
            return mostrar
        self._invisiveis = mostrar
        texto = self.texto
        self._em_carga = True
        try:
            if not mostrar:
                faixas = texto.tag_ranges("invisivel")
                for a, b in reversed(list(zip(faixas[::2], faixas[1::2]))):
                    texto.delete(a, b)
                return False
            for bloco_id in list(self._ordem):
                if isinstance(self._modelo.get(bloco_id), TIPOS_DE_OBJETO):
                    continue
                ptags = self._ptags.get(bloco_id, ("p:corpo",))
                extras = ptags + ("invisivel", "protegido")
                for tag in extras:
                    self._garantir_tag(tag)
                i = self._inicio_de(bloco_id)
                while texto.compare(i, "<", self._fim_de(bloco_id)):
                    ch, tags = texto.get(i), texto.tag_names(i)
                    if "invisivel" in tags:
                        i = texto.index(f"{i}+1c")
                        continue
                    simbolo = None
                    if ch == "\n":
                        simbolo = INVISIVEIS["quebra"] if "qs" in tags else (
                            INVISIVEIS["paragrafo"] if not any(T.e_quebra(t) for t in tags) else None)
                    elif ch == " ":
                        simbolo = INVISIVEIS["nbsp"]
                    elif ch == "\t":
                        simbolo = INVISIVEIS["tab"]
                    if simbolo:
                        texto.insert(i, simbolo, extras)
                        i = texto.index(f"{i}+1c")
                    i = texto.index(f"{i}+1c")
        finally:
            self._em_carga = False
            self._tocados.clear()
        return mostrar

    def largura_de_leitura(self, colunas: int) -> int:
        """~`colunas` caracteres de largura (0 = toda a janela), com margens cinza fora (§8.15)."""
        self.tela.largura_de_leitura = max(0, int(colunas))
        if self.tela.largura_de_leitura:
            fonte = self.fontes.fonte(self.tela.familia, self.tela.corpo_na_tela())
            largura = fonte.measure("n") * self.tela.largura_de_leitura
            disponivel = self.texto.winfo_width()
            margem = max(12, (disponivel - largura) // 2) if disponivel > largura else 12
            self.texto.configure(padx=margem)
        else:
            self.texto.configure(padx=12)
        return self.tela.largura_de_leitura

    # ------------------------------------------------------------------
    # Desfazer
    # ------------------------------------------------------------------

    def ponto(self, ids: Iterable[str] | None = None, rotulo: str = "") -> None:
        """Fecha um ponto de desfazer para os blocos dados (ou os tocados)."""
        self._reconciliar(ids, coalescer=False, rotulo=rotulo)

    def desfazer(self) -> bool:
        """Numa célula, o desfazer é o do texto de fora (o ponto é sobre a tabela inteira)."""
        if self.dono is not None:
            return self._raiz().desfazer()
        self._reconciliar()
        ponto = self.historico.desfazer(self.arquivo)
        if ponto is None:
            return False
        self._aplicar_ponto(ponto, "antes")
        return True

    def refazer(self) -> bool:
        if self.dono is not None:
            return self._raiz().refazer()
        self._reconciliar()
        ponto = self.historico.refazer(self.arquivo)
        if ponto is None:
            return False
        self._aplicar_ponto(ponto, "depois")
        return True

    def _aplicar_ponto(self, ponto: Ponto, sentido: str) -> None:
        from core.editor import historico as historico_mod

        capitulo = Capitulo(arquivo=self.arquivo,
                            blocos=[self._modelo[i] for i in self._ids_do_capitulo() if i in self._modelo],
                            notas=[copy.deepcopy(n) for n in self._notas])
        historico_mod.aplicar(capitulo, ponto, sentido)
        self._em_desfazer = True
        try:
            invisiveis = self._invisiveis
            self._invisiveis = False
            self.carregar_blocos(capitulo.blocos, capitulo.notas)
            if invisiveis:
                self.invisiveis(True)
        finally:
            self._em_desfazer = False
        self._sujo = True
        alvo = next((i for i in ponto.ids if i in self._ordem), None)
        if alvo is None:
            nota = next((i for i in ponto.ids if self._paragrafos_da_nota(i)), None)
            alvo = self._paragrafos_da_nota(nota)[0] if nota else None
        if alvo:
            self.ir_para(alvo, 0)
        try:
            self.texto.event_generate("<<Mudou>>")
        except tk.TclError:
            pass

    @property
    def pode_desfazer(self) -> bool:
        if self.dono is not None:
            return self._raiz().pode_desfazer
        self._reconciliar()
        return self.historico.pode_desfazer(self.arquivo)

    @property
    def pode_refazer(self) -> bool:
        if self.dono is not None:
            return self._raiz().pode_refazer
        return self.historico.pode_refazer(self.arquivo)

    # ------------------------------------------------------------------
    # Ligações de teclado (a API por trás de cada tecla)
    # ------------------------------------------------------------------

    def _instalar_ligacoes(self) -> None:
        """
        As teclas → a API. Os handlers ficam em `self.ligacoes` (o teste os chama com um
        evento); a bindtag de classe é ligada **uma vez** por interpretador e despacha ao
        `TextoRico` dono do widget que recebeu a tecla (ver o cabeçalho).
        """
        texto = self.texto
        tags = list(texto.bindtags())
        tags.insert(1, BINDTAG)
        texto.bindtags(tuple(tags))
        q = self._quebra
        ligacoes = {
            "<Return>": lambda e: q(self.enter()), "<KP_Enter>": lambda e: q(self.enter()),
            "<Shift-Return>": lambda e: q(self.inserir_quebra_suave()),
            "<Control-Return>": self._tecla_quebra_de_pagina,
            "<BackSpace>": lambda e: q(self.backspace()), "<Delete>": lambda e: q(self._delete()),
            "<Key>": self._tecla,
            "<Tab>": lambda e: q(self._tab(1)), "<Shift-Tab>": lambda e: q(self._tab(-1)),
            "<Escape>": self._tecla_escape, "<Up>": lambda e: self._seta_vertical(-1),
            "<Down>": lambda e: self._seta_vertical(1), "<Left>": lambda e: self._seta_horizontal(-1),
            "<Right>": lambda e: self._seta_horizontal(1), "<MouseWheel>": self._roda,
            "<Control-b>": lambda e: q(self.alternar("negrito")), "<Control-i>": lambda e: q(self.alternar("italico")),
            "<Control-u>": lambda e: q(self.alternar("sublinhado")),
            "<Control-Shift-K>": lambda e: q(self.alternar("versalete")),
            "<Control-equal>": lambda e: q(self.alternar("subscrito")),
            "<Control-plus>": lambda e: q(self.alternar("sobrescrito")),
            "<Control-Shift-greater>": lambda e: q(self.aumentar_fonte()),
            "<Control-Shift-less>": lambda e: q(self.diminuir_fonte()),
            "<Control-l>": lambda e: q(self.paragrafo(alinhamento="esquerda")),
            "<Control-e>": lambda e: q(self.paragrafo(alinhamento="centro")),
            "<Control-r>": lambda e: q(self.paragrafo(alinhamento="direita")),
            "<Control-j>": lambda e: q(self.paragrafo(alinhamento="justificado")),
            "<Control-space>": lambda e: q(self.limpar_caractere()),
            "<Control-q>": lambda e: q(self.limpar_paragrafo()),
            "<Control-BackSpace>": lambda e: q(self.apagar_palavra(-1)),
            "<Control-Delete>": lambda e: q(self.apagar_palavra(1)),
            "<Control-Shift-L>": lambda e: q(self.lista(False)), "<Control-Shift-O>": lambda e: q(self.lista(True)),
            "<<Undo>>": lambda e: q(self.desfazer()), "<<Redo>>": lambda e: q(self.refazer()),
            "<<SelectAll>>": lambda e: q(self.selecionar_tudo()),
            "<<Paste>>": self._colar, "<<Cut>>": self._recortar,
            "<Key-Insert>": lambda e: "break", "<<PasteSelection>>": lambda e: "break",
            "<Control-d>": lambda e: "break", "<Control-o>": lambda e: "break", "<Control-t>": lambda e: "break",
            "<Control-h>": lambda e: "break", "<Control-k>": lambda e: "break",
        }
        self.ligacoes = ligacoes
        _INSTANCIAS[str(texto)] = self
        texto.bind("<Destroy>", self._esquecer_instancia, add="+")
        if not texto.bind_class(BINDTAG):
            for sequencia in ligacoes:
                texto.bind_class(BINDTAG, sequencia, _despachar(sequencia))

    def _esquecer_instancia(self, evento: Any) -> None:
        if str(getattr(evento, "widget", "")) == str(self.texto):
            _INSTANCIAS.pop(str(self.texto), None)

    @staticmethod
    def _quebra(_resultado: Any = None) -> str:
        return "break"

    def _tab(self, direcao: int) -> bool:
        """`Tab`/`Shift+Tab`: entre células numa tabela; nível do item numa lista; senão um tabulador."""
        if self.celula and self.ao_tab is not None:
            return bool(self.ao_tab(direcao))
        if direcao > 0:
            return self.nivel(1) or self.inserir("\t")
        return self.nivel(-1)

    def _tecla_escape(self, evento: Any) -> str | None:
        """`Esc` numa célula sai da tabela; numa nota volta à referência; senão segue para a janela."""
        if self.celula and self.ao_escape is not None:
            self.ao_escape()
            return "break"
        if self.em_nota():
            self.voltar_da_nota()
            return "break"
        return None

    def _tecla_quebra_de_pagina(self, evento: Any) -> str:
        if not self.celula:
            self.inserir_quebra_de_pagina()
        return "break"

    def _seta_vertical(self, direcao: int) -> str | None:
        """Numa célula, seta para cima na primeira linha (ou para baixo na última) sai da célula."""
        if not self.celula or self.ao_sair_vertical is None:
            return None
        # `-displaylines` so vale com o widget mapeado (a largura decide onde a linha dobra); sem tela, `-lines`.
        unidade = "displaylines" if self.texto.winfo_ismapped() else "lines"
        fim = f"{self._fim_de(self._ordem[-1])}-1c" if self._ordem else "end-1c"
        try:
            if direcao < 0:
                na_borda = _contagem(self.texto.count("1.0", "insert", unidade)) == 0
            else:
                na_borda = _contagem(self.texto.count("insert", fim, unidade)) == 0
        except tk.TclError:
            na_borda = True
        if not na_borda:
            return None
        self.ao_sair_vertical(direcao)
        return "break"

    def _seta_horizontal(self, direcao: int) -> str | None:
        if not self.celula or self.ao_sair_horizontal is None:
            return None
        fim = f"{self._fim_de(self._ordem[-1])}-1c" if self._ordem else "end-1c"
        if direcao < 0 and self.texto.compare("insert", "==", "1.0"):
            self.ao_sair_horizontal(-1)
            return "break"
        if direcao > 0 and self.texto.compare("insert", ">=", fim):
            self.ao_sair_horizontal(1)
            return "break"
        return None

    def _roda(self, evento: Any) -> str | None:
        """A roda numa célula rola o texto de fora (§8.6)."""
        if not self.celula or self.dono is None:
            return None
        delta = getattr(evento, "delta", 0) or 0
        try:
            self._raiz().texto.yview_scroll(-int(delta / 120) if delta else 0, "units")
        except tk.TclError:
            pass
        return "break"

    def _tecla(self, evento: Any) -> str | None:
        char = getattr(evento, "char", "")
        estado = getattr(evento, "state", 0) or 0
        if not char or ord(char[0]) < 32 or char[0] == "\x7f":
            return None
        if estado & 0x4 and not estado & 0x20000:          # Control sem AltGr: não é texto
            return None
        if self.selecao():
            self.apagar_selecao()
        self.inserir(char)
        return "break"

    def _delete(self) -> bool:
        """`Delete`: sobre um objeto ou uma referência de nota, seleciona; no fim do bloco, junta o seguinte."""
        if self.selecao():
            return self.apagar_selecao()
        indice = self.texto.index("insert")
        bloco_id = self._bloco_em(indice)
        if bloco_id is None:
            return False
        if self._sobre_objeto(indice):
            if not isinstance(self._modelo.get(bloco_id), FaixaDeNotas):
                self.selecionar_objeto(bloco_id)
            return False
        if self._e_referencia_de_nota(indice):
            self.selecionar_indices(indice, f"{indice}+1c")
            return False
        if self.texto.compare(indice, ">=", f"{self._fim_de(bloco_id)}-1c"):
            seguinte = self._seguinte(bloco_id)
            if seguinte is None:
                return False
            self.texto.mark_set("insert", self._inicio_de(seguinte))
            return self._juntar_ao_anterior(seguinte)
        return self.apagar(indice, f"{indice}+1c")

    def _colar(self, evento: Any) -> str:
        try:
            conteudo = self.texto.clipboard_get()
        except tk.TclError:
            return "break"
        if self.selecao():
            self.apagar_selecao()
        self.inserir(conteudo.replace("\r\n", "\n"))
        return "break"

    def _recortar(self, evento: Any) -> str:
        selecao = self.selecao()
        if selecao:
            try:
                self.texto.clipboard_clear()
                self.texto.clipboard_append(self.texto.get(*selecao))
            except tk.TclError:
                pass
            self.apagar_selecao()
        return "break"


class _SemCalha:
    """O que uma célula tem no lugar da calha: nada que desenhe."""

    def redesenhar(self) -> None:
        pass

    def marcar(self, bloco_id: str, tipo: str | None, redesenhar: bool = True) -> None:
        pass

    def icone_de(self, bloco_id: str) -> str | None:
        return None

    def limpar(self) -> None:
        pass


def _despachar(sequencia: str) -> Callable[[Any], Any]:
    """O handler da bindtag de classe: acha o `TextoRico` do widget do evento e chama o dele."""
    def handler(evento: Any) -> Any:
        dono = _INSTANCIAS.get(str(getattr(evento, "widget", "")))
        if dono is None:
            return None
        ligacao = dono.ligacoes.get(sequencia)
        return ligacao(evento) if ligacao is not None else None
    return handler

