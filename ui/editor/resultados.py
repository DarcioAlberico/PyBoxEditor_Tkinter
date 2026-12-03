"""
O painel Resultados (e o Validação, que é o mesmo widget): uma lista clicável e
genérica — arquivo, onde (bloco ou linha), mensagem — com um callback por item
(ED-02; SPEC_EDITOR §7.1, §13.2).

É o painel que a busca (ED-06), a validação (ED-07/08), os relatórios (ED-08) e a
conversão (ED-10) preenchem: cada um entrega `Resultado`s e diz o que fazer quando
um é ativado (`Enter`, duplo clique). O widget não sabe o que é um resultado —
só o mostra e devolve o objeto inteiro ao callback, com o `dados` que quem
preencheu quiser levar (o id do bloco, a linha e a coluna, o `Trecho`).
Foco visível (`highlightthickness=2` no `Treeview` não existe: o anel vai no
`Frame` de fora, ver `AnelDeFoco` em `ui/editor/barra.py`).

**ED-24 (a tabela de validação do Sigil, S-13):** com `gravidade=True` (o painel Validação)
ganha a coluna Gravidade (erro/aviso, pela `dados["gravidade"]` do epubcheck ou pelo `✖`/`⚠`
da mensagem) com a cor de `ui/tema.py`; em qualquer painel, o clique no cabeçalho ordena (a
coluna Onde pela linha, como número; de novo, inverte), o menu de contexto exporta em CSV, e
`vazio` é a frase que a lista mostra quando não há item ("Nenhum problema encontrado.").
"""

from __future__ import annotations

import csv
import re
import tkinter as tk
from dataclasses import dataclass, field
from tkinter import ttk
from typing import Any, Callable, Sequence

from ui import tema

#: A gravidade do epubcheck → o que a tabela mostra.
GRAVIDADES = {"FATAL": "erro", "ERROR": "erro", "WARNING": "aviso", "USAGE": "uso", "INFO": "info"}
#: O iid da linha que diz "nada encontrado" (não é um item, não se ativa).
IID_VAZIO = "vazio"
_RE_NUMERO = re.compile(r"\d+")


def gravidade_de(item: "Resultado") -> str:
    """`erro`, `aviso` ou `""`: pela gravidade do epubcheck, senão pelo `✖`/`⚠` da mensagem."""
    bruta = str(item.dados.get("gravidade", "") or "")
    if bruta:
        return GRAVIDADES.get(bruta.upper(), bruta.lower())
    if item.mensagem.startswith("✖"):
        return "erro"
    if item.mensagem.startswith("⚠"):
        return "aviso"
    return ""


@dataclass
class Resultado:
    arquivo: str
    onde: str                       # "bloco 12", "linha 40, col 3", "" — o que fizer sentido
    mensagem: str
    dados: dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:
        onde = f" ({self.onde})" if self.onde else ""
        return f"{self.arquivo}{onde}: {self.mensagem}"


class PainelDeResultados(ttk.Frame):
    def __init__(self, master: tk.Misc, ao_ativar: Callable[[Resultado], Any] | None = None,
                 titulo: str = "", gravidade: bool = False, vazio: str = "", **kw: Any):
        super().__init__(master, **kw)
        self.ao_ativar = ao_ativar
        self.itens: list[Resultado] = []
        self.com_gravidade = bool(gravidade)
        self.vazio = vazio
        self._ordem: tuple[str, bool] | None = None          # (coluna, decrescente)
        self.rotulo = ttk.Label(self, text=titulo, anchor="w")
        if titulo:
            self.rotulo.grid(row=0, column=0, columnspan=2, sticky="ew", padx=4, pady=(2, 0))
        colunas = ("arquivo", "onde", "mensagem")
        if self.com_gravidade:
            colunas = ("arquivo", "onde", "gravidade", "mensagem")
        self.arvore = ttk.Treeview(self, columns=colunas, show="headings", selectmode="browse", height=6)
        for coluna, rotulo, largura, estica in (("arquivo", "Arquivo", 180, False), ("onde", "Onde", 120, False),
                                                ("gravidade", "Gravidade", 80, False),
                                                ("mensagem", "Mensagem", 400, True)):
            if coluna in colunas:
                self.arvore.heading(coluna, text=rotulo, command=lambda c=coluna: self.ordenar(c))
                self.arvore.column(coluna, width=largura, stretch=estica)
        self.recolorir()
        self._menu = tk.Menu(self, tearoff=0)
        self._menu.add_command(label="Exportar…", command=self._exportar_pedindo)
        self.arvore.bind("<Button-3>", self._botao_direito, add="+")
        barra = ttk.Scrollbar(self, orient="vertical", command=self.arvore.yview)
        self.arvore.configure(yscrollcommand=barra.set)
        self.arvore.grid(row=1, column=0, sticky="nsew")
        barra.grid(row=1, column=1, sticky="ns")
        self.rowconfigure(1, weight=1)
        self.columnconfigure(0, weight=1)
        self.arvore.bind("<Double-Button-1>", lambda e: self.ativar())
        self.arvore.bind("<Return>", lambda e: self.ativar())
        self.arvore.bind("<KP_Enter>", lambda e: self.ativar())

    def recolorir(self) -> None:
        """As cores da gravidade no tema da janela em uso (ED-25)."""
        self.arvore.tag_configure("erro", foreground=tema.cor("erro"))
        self.arvore.tag_configure("aviso", foreground=tema.cor("alerta"))
        self.arvore.tag_configure(IID_VAZIO, foreground=tema.cor("secundario"))

    def definir(self, itens: Sequence[Resultado], titulo: str | None = None) -> None:
        """Troca a lista inteira; `titulo` (opcional) é o rótulo acima dela."""
        self.itens = list(itens)
        self._ordem = None
        self.arvore.delete(*self.arvore.get_children())
        for k, item in enumerate(self.itens):
            self._inserir(k, item)
        if not self.itens and self.vazio:
            valores = ["", "", self.vazio] if not self.com_gravidade else ["", "", "", self.vazio]
            self.arvore.insert("", "end", iid=IID_VAZIO, values=valores, tags=(IID_VAZIO,))
        if titulo is not None:
            self.rotulo.configure(text=titulo)
            if not self.rotulo.winfo_ismapped():
                self.rotulo.grid(row=0, column=0, columnspan=2, sticky="ew", padx=4, pady=(2, 0))

    def _valores(self, item: Resultado) -> tuple[str, ...]:
        if self.com_gravidade:
            return (item.arquivo, item.onde, gravidade_de(item), item.mensagem)
        return (item.arquivo, item.onde, item.mensagem)

    def _inserir(self, k: int, item: Resultado) -> None:
        gravidade = gravidade_de(item)
        tags = (gravidade,) if gravidade in ("erro", "aviso") else ()
        self.arvore.insert("", "end", iid=str(k), values=self._valores(item), tags=tags)

    def acrescentar(self, item: Resultado) -> None:
        if self.arvore.exists(IID_VAZIO):
            self.arvore.delete(IID_VAZIO)
        self.itens.append(item)
        self._inserir(len(self.itens) - 1, item)

    # -- ordenar e exportar (ED-24) -------------------------------------------------

    def _chave(self, coluna: str, item: Resultado) -> tuple:
        if coluna == "onde":
            linha = item.dados.get("linha")
            if linha is None:
                numeros = _RE_NUMERO.findall(item.onde)
                linha = int(numeros[0]) if numeros else 0
            return (int(linha), item.onde)
        if coluna == "gravidade":
            return ({"erro": 0, "aviso": 1}.get(gravidade_de(item), 2),)
        return (str(getattr(item, coluna, "")).casefold(),)

    def ordenar(self, coluna: str) -> None:
        """Ordena pela coluna; a mesma coluna de novo inverte. O iid continua sendo o índice do item."""
        decrescente = self._ordem == (coluna, False)
        self._ordem = (coluna, decrescente)
        iids = [i for i in self.arvore.get_children() if i != IID_VAZIO]
        iids.sort(key=lambda i: self._chave(coluna, self.itens[int(i)]), reverse=decrescente)
        for posicao, iid in enumerate(iids):
            self.arvore.move(iid, "", posicao)

    def exportar_csv(self, caminho: str) -> int:
        """A lista, na ordem da tela, num CSV UTF-8 (com cabeçalho); devolve quantas linhas."""
        cabecalho = [self.arvore.heading(c, "text") for c in self.arvore["columns"]]
        iids = [i for i in self.arvore.get_children() if i != IID_VAZIO]
        with open(caminho, "w", encoding="utf-8", newline="") as f:
            escritor = csv.writer(f)
            escritor.writerow(cabecalho)
            for iid in iids:
                escritor.writerow(self._valores(self.itens[int(iid)]))
        return len(iids)

    def _exportar_pedindo(self) -> int | None:
        from tkinter import filedialog

        caminho = filedialog.asksaveasfilename(parent=self, title="Exportar a lista", defaultextension=".csv",
                                               filetypes=[("CSV", "*.csv"), ("Todos", "*.*")])
        return self.exportar_csv(caminho) if caminho else None

    def _botao_direito(self, evento: Any) -> str:
        self._menu.entryconfigure(0, state="normal" if self.itens else "disabled")
        try:
            self._menu.tk_popup(evento.x_root, evento.y_root)
        finally:
            try:
                self._menu.grab_release()
            except tk.TclError:
                pass
        return "break"

    def limpar(self) -> None:
        """Esvazia a lista sem a frase de "nada encontrado" (ninguém procurou ainda)."""
        self.definir([])
        if self.arvore.exists(IID_VAZIO):
            self.arvore.delete(IID_VAZIO)

    def selecionado(self) -> Resultado | None:
        selecao = self.arvore.selection()
        if not selecao or selecao[0] == IID_VAZIO:
            return None
        return self.itens[int(selecao[0])]

    def selecionar(self, indice: int) -> None:
        self.arvore.selection_set(str(indice))
        self.arvore.focus(str(indice))
        self.arvore.see(str(indice))

    def ativar(self, indice: int | None = None) -> Resultado | None:
        """Ativa o item dado (ou o selecionado): chama `ao_ativar` e devolve o item."""
        item = self.itens[indice] if indice is not None else self.selecionado()
        if item is None:
            return None
        if self.ao_ativar is not None:
            self.ao_ativar(item)
        return item

    def foco(self) -> None:
        self.arvore.focus_set()
        if self.itens and not self.arvore.selection():
            self.selecionar(int(self.arvore.get_children()[0]))

    def __len__(self) -> int:
        return len(self.itens)


__all__ = ["Resultado", "PainelDeResultados"]
