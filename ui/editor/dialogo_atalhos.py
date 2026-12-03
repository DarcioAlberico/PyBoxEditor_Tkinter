"""
Editar → Atalhos de teclado…: o editor de atalhos (ED-25, `docs/SPEC_EDITOR_SIGIL.md` S-15),
no molde do da Preferências do Sigil (`KeyboardShortcutsWidget`): a tabela com filtro, o
campo que captura o acorde apertado, o conflito dito pelo nome do outro comando, e Atribuir,
Remover e Restaurar tudo.

O que o usuário muda fica em `sobre` — `{comando: sequência Tk}`, com `""` para "sem atalho"
— e vai às preferências por `ao_gravar` (a chave `atalhos`). A janela monta a tabela com a
sobreposição (`atalhos.aplicar_sobreposicao`) ao nascer: **o atalho novo vale ao reabrir o
editor**. "Atribuir" um acorde que outro comando usa tira o acorde do outro (o "Assign" do
Sigil), e a caixa diz qual.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Callable

from ui.editor import atalhos as atalhos_mod
from ui.editor.menus import item_de


def _rotulo_do_comando(comando: str, atalho: atalhos_mod.Atalho | None) -> str:
    item = item_de(comando)
    if item is not None:
        return item.rotulo.rstrip("…").rstrip(".")
    return atalho.rotulo if atalho is not None else comando


class EditorDeAtalhos(tk.Toplevel):
    def __init__(self, master: tk.Misc, sobre: dict[str, str] | None = None,
                 ao_gravar: Callable[[dict[str, str]], Any] | None = None, **kw: Any):
        super().__init__(master, **kw)
        self.title("Atalhos de teclado")
        self.transient(master.winfo_toplevel())
        self.ao_gravar = ao_gravar
        self.sobre: dict[str, str] = dict(sobre or {})
        self.comando: str | None = None
        self.captura: str | None = None
        self.var_filtro = tk.StringVar(master=self)
        self.var_captura = tk.StringVar(master=self)
        self.var_conflito = tk.StringVar(master=self)
        self._construir()
        self.var_filtro.trace_add("write", lambda *_a: self.preencher())
        self.preencher()

    # -- montagem ---------------------------------------------------------------------

    def _construir(self) -> None:
        topo = ttk.Frame(self, padding=(8, 8, 8, 4))
        topo.pack(fill="x")
        ttk.Label(topo, text="Filtrar:").pack(side="left")
        self.campo_filtro = ttk.Entry(topo, textvariable=self.var_filtro)
        self.campo_filtro.pack(side="left", fill="x", expand=True, padx=(4, 0))
        meio = ttk.Frame(self, padding=(8, 0))
        meio.pack(fill="both", expand=True)
        self.arvore = ttk.Treeview(meio, columns=("acao", "atalho", "modo"), show="headings", height=14,
                                   selectmode="browse")
        for coluna, rotulo, largura in (("acao", "Ação", 280), ("atalho", "Atalho", 140), ("modo", "Modo", 80)):
            self.arvore.heading(coluna, text=rotulo)
            self.arvore.column(coluna, width=largura, stretch=coluna == "acao")
        barra = ttk.Scrollbar(meio, orient="vertical", command=self.arvore.yview)
        self.arvore.configure(yscrollcommand=barra.set)
        self.arvore.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")
        self.arvore.bind("<<TreeviewSelect>>", lambda e: self._escolheu())
        baixo = ttk.Frame(self, padding=8)
        baixo.pack(fill="x")
        ttk.Label(baixo, text="Novo atalho (aperte as teclas):").grid(row=0, column=0, sticky="w")
        self.campo_captura = ttk.Entry(baixo, textvariable=self.var_captura, width=24)
        self.campo_captura.grid(row=0, column=1, sticky="w", padx=4)
        self.campo_captura.bind("<KeyPress>", self._tecla)
        self.rotulo_conflito = ttk.Label(baixo, textvariable=self.var_conflito, style="Erro.TLabel")
        self.rotulo_conflito.grid(row=1, column=0, columnspan=4, sticky="w", pady=(4, 0))
        botoes = ttk.Frame(baixo)
        botoes.grid(row=0, column=2, sticky="e")
        baixo.columnconfigure(2, weight=1)
        self.botoes = {}
        for chave, texto, comando in (("atribuir", "Atribuir", self.atribuir), ("remover", "Remover", self.remover),
                                      ("restaurar", "Restaurar tudo", self.restaurar_tudo),
                                      ("fechar", "Fechar", self.destroy)):
            b = ttk.Button(botoes, text=texto, command=comando)
            b.pack(side="left", padx=2)
            self.botoes[chave] = b
        ttk.Label(self, text="Os atalhos novos valem ao reabrir o editor.", style="Secundario.TLabel",
                  padding=(8, 0, 8, 8)).pack(anchor="w")

    # -- a tabela ---------------------------------------------------------------------

    def tabela(self) -> list[atalhos_mod.Atalho]:
        return atalhos_mod.aplicar_sobreposicao(atalhos_mod.TABELA, self.sobre)

    def linhas(self) -> list[tuple[str, str, str, str]]:
        """`(comando, ação, atalho, modo)` de cada comando com atalho na tabela de fábrica, filtrado."""
        efetiva = atalhos_mod.por_comando(self.tabela())
        filtro = self.var_filtro.get().strip().casefold()
        saida = []
        for comando, lista in atalhos_mod.por_comando(atalhos_mod.TABELA).items():
            primeiro = next((a for a in lista if a.tipo == "comando"), None)
            if primeiro is None:
                continue
            atual = next((a for a in efetiva.get(comando, []) if a.tipo == "comando"), None)
            acao = _rotulo_do_comando(comando, primeiro)
            atalho = atual.atalho if atual is not None else ""
            modo = "ambos" if set(primeiro.modos) == set(atalhos_mod.AMBOS) else primeiro.modos[0]
            if filtro and filtro not in f"{acao} {atalho} {comando}".casefold():
                continue
            saida.append((comando, acao, atalho, modo))
        return sorted(saida, key=lambda linha: linha[1].casefold())

    def preencher(self) -> None:
        self.arvore.delete(*self.arvore.get_children())
        for comando, acao, atalho, modo in self.linhas():
            self.arvore.insert("", "end", iid=comando, values=(acao, atalho, modo))
        if self.comando and self.arvore.exists(self.comando):
            self.arvore.selection_set(self.comando)

    def _escolheu(self) -> None:
        selecao = self.arvore.selection()
        if selecao:
            self.escolher(selecao[0])

    def escolher(self, comando: str) -> None:
        self.comando = comando
        self.definir_captura(None)

    # -- capturar e conferir ------------------------------------------------------------

    def _tecla(self, evento: Any) -> str:
        sequencia = atalhos_mod.sequencia_do_evento(evento)
        if sequencia is not None:
            self.definir_captura(sequencia)
        return "break"

    def definir_captura(self, sequencia: str | None) -> list[str]:
        """O acorde capturado; devolve (e mostra) os comandos com que ele conflita."""
        self.captura = sequencia
        self.var_captura.set(atalhos_mod.rotulo_de_sequencia(sequencia) if sequencia else "")
        conflitos = self.conflitos()
        if conflitos:
            nomes = ", ".join(_rotulo_do_comando(c, None) for c in conflitos)
            self.var_conflito.set(f"Conflita com: {nomes} — Atribuir tira o atalho de lá.")
        else:
            self.var_conflito.set("")
        return conflitos

    def conflitos(self) -> list[str]:
        if not self.comando or not self.captura:
            return []
        base = next((a for a in atalhos_mod.TABELA if a.comando == self.comando), None)
        modos = base.modos if base is not None else atalhos_mod.AMBOS
        return atalhos_mod.conflitos_com(self.tabela(), self.captura, self.comando, modos)

    # -- ações ----------------------------------------------------------------------------

    def atribuir(self) -> bool:
        if not self.comando or not self.captura:
            return False
        for outro in self.conflitos():
            if outro in atalhos_mod.por_comando(atalhos_mod.TABELA):
                self.sobre[outro] = ""
        self.sobre[self.comando] = self.captura
        self._gravar()
        return True

    def remover(self) -> bool:
        if not self.comando:
            return False
        self.sobre[self.comando] = ""
        self._gravar()
        return True

    def restaurar_tudo(self) -> None:
        self.sobre.clear()
        self._gravar()

    def _gravar(self) -> None:
        if self.ao_gravar is not None:
            self.ao_gravar(dict(self.sobre))
        self.definir_captura(None)
        self.preencher()


__all__ = ["EditorDeAtalhos"]
