"""
Os painéis da janela do editor: mostrar e esconder, a largura das colunas, as barras, o painel
de propriedades e o de xadrez, o foco entre painéis, Esc, o menu de contexto e a tela cheia.

Saiu do `ui/editor/janela.py` na PD-35, como mixin que `JanelaDoEditor` herda: o
comportamento e os nomes são os de antes.
"""

from __future__ import annotations

import tkinter as tk
from typing import Any

from ui.editor.codigo import EditorDeCodigo
from ui.editor.janela_comum import ORDEM_DOS_PAINEIS, _por_em
from ui.editor.texto_rico import TextoRico


class _PaineisMixin:
    """Os métodos de `JanelaDoEditor` deste módulo (a classe os herda)."""

    # ==================================================================
    # Painéis, barras, foco, tela
    # ==================================================================

    def mostrar_painel(self, nome: str, visivel: bool) -> bool:
        painel = self.paineis[nome]
        if painel.visivel == bool(visivel):
            return painel.visivel
        tinha_foco = self._painel_com_foco() == nome
        grupo = {"esquerda": self.esquerda, "centro": self.centro, "direita": self.direita}.get(painel.grupo)
        if painel.grupo == "inferior":
            if visivel:
                self.centro.add(self.inferior, weight=1)
            else:
                self.centro.forget(self.inferior)
            for outro in self.paineis.values():
                if outro.grupo == "inferior":
                    outro.visivel = bool(visivel)
        else:
            assert grupo is not None
            if visivel:
                antes = [p for p in self.paineis.values() if p.grupo == painel.grupo and p.visivel
                         and ORDEM_DOS_PAINEIS.index(p.nome) < ORDEM_DOS_PAINEIS.index(nome)]
                _por_em(grupo, len(antes), painel.widget)
            else:
                grupo.forget(painel.widget)
            painel.visivel = bool(visivel)
            if visivel and painel.grupo == "direita" and hasattr(self, "original"):
                self.original.ligado = False          # quem pede o painel quer vê-lo: a aba dele à frente
            self._ajustar_laterais()
            if nome == "xadrez":
                self._empilhar_barras()           # a barra de xadrez volta quando o painel sai (ED-16b)
        if nome in self.variaveis:
            self.variaveis[nome].set(bool(visivel))
        if not visivel and tinha_foco:
            self.foco_no_editor()
        self._gravar_layout()
        return painel.visivel

    def _ajustar_laterais(self) -> None:
        """
        Uma lateral sem painel visível some da janela; volta quando um deles reaparece. A da
        direita (Propriedades e Xadrez, ferramentas do modo texto) também some nas vistas Código
        e Dividido (ED-20, S-03), sem mudar a escolha do usuário; quando volta, volta com a
        largura que tinha. Com a página do PDF à frente (ED-27), a coluna fica em toda vista;
        na vista Código, a página aparece sozinha quando o livro tem PDF (ED-29).
        """
        for grupo, paned, posicao in (("esquerda", self.esquerda, 0), ("direita", self.coluna_direita, 2)):
            algum = any(self._painel_a_vista(p) for p in self.paineis.values() if p.grupo == grupo)
            if grupo == "direita" and hasattr(self, "original"):
                self.original.ajustar_coluna(propriedades_na_vista=algum)
                algum = algum or self.original.a_vista()
            presente = str(paned) in self.paned.panes()
            outro = "direita" if grupo == "esquerda" else "esquerda"
            if algum and not presente:
                self._lembrar_largura(outro)        # a outra coluna não cede nem ganha largura (ED-20)
                _por_em(self.paned, posicao, paned)
                self._repor_largura(grupo)
                self._repor_largura(outro)
            elif not algum and presente:
                self._lembrar_largura(grupo)
                self._lembrar_largura(outro)
                self.paned.forget(paned)
                self._repor_largura(outro)

    def _coluna_direita_na_vista(self) -> bool:
        """A coluna da direita é da vista Texto (e da janela sem aba)."""
        abas = getattr(self, "abas", None)
        aba = self.aba_ativa() if abas is not None else None
        # a prévia aberta no modo texto fica com o espaço da coluna (ED-21)
        return aba is None or (aba.modo != "codigo" and aba.dados.get("previa") is None)

    def _painel_a_vista(self, painel: Any) -> bool:
        """O painel está na tela: o usuário o quer e a vista o comporta."""
        return painel.visivel and (painel.grupo != "direita" or self._coluna_direita_na_vista())

    # -- as larguras das colunas laterais (ED-20, S-04) ------------------------------------

    #: A faixa aceita para uma coluna lateral: fora dela (a janela encolheu, o arquivo foi
    #: editado à mão), vale a largura padrão.
    COLUNA_MINIMA, COLUNA_MAXIMA = 120, 0.45

    def _medir_coluna(self, grupo: str) -> int | None:
        """A largura da coluna na tela: a esquerda pela 1ª divisória; a direita, da última à borda."""
        widget = self.esquerda if grupo == "esquerda" else self.coluna_direita
        panes = list(self.paned.panes())
        total = self.paned.winfo_width()
        if str(widget) not in panes or total <= 1 or len(panes) < 2:
            return None
        try:
            if grupo == "esquerda":
                return int(self.paned.sashpos(0))
            return int(total - self.paned.sashpos(len(panes) - 2))
        except tk.TclError:
            return None

    def _lembrar_largura(self, grupo: str) -> None:
        largura = self._medir_coluna(grupo)
        if largura is not None and largura > 1:
            self._larguras_das_colunas[grupo] = largura
        if grupo == "direita" and len(self.direita.panes()) >= 2:
            # a divisória Propriedades | Xadrez também: o `PanedWindow` redistribui as alturas quando a
            # coluna volta (medido: 352 → 362 px numa ida e volta pelo código)
            try:
                self._sash_interno_da_direita = int(self.direita.sashpos(0))
            except tk.TclError:
                self._sash_interno_da_direita = None

    def _repor_largura(self, grupo: str) -> None:
        """
        A coluna que volta à tela volta com a largura lembrada — no próximo `<Configure>` dela:
        logo depois do `insert` o `PanedWindow` ainda não redistribuiu a largura, e a divisória
        posta ali era deslocada (medido: 430 px viravam 408).
        """
        if grupo in self._larguras_das_colunas:
            self._colunas_pendentes.add(grupo)

    def _largura_pendente(self, grupo: str) -> None:
        if grupo in self._colunas_pendentes and self._colunas_aplicadas:
            self._colunas_pendentes.discard(grupo)
            self._por_largura(grupo)
            interno = getattr(self, "_sash_interno_da_direita", None)
            if grupo == "direita" and interno is not None and len(self.direita.panes()) >= 2:
                self._sash_interno_da_direita = None
                try:
                    self.direita.sashpos(0, interno)
                except tk.TclError:
                    pass

    def _por_largura(self, grupo: str) -> bool:
        """A coluna na largura lembrada, se a janela já tem geometria e a largura está na faixa."""
        largura = self._larguras_das_colunas.get(grupo)
        widget = self.esquerda if grupo == "esquerda" else self.coluna_direita
        panes = list(self.paned.panes())
        total = self.paned.winfo_width()
        if largura is None or total <= 1 or str(widget) not in panes or len(panes) < 2:
            return False
        if not self.COLUNA_MINIMA <= largura <= self.COLUNA_MAXIMA * total:
            self._larguras_das_colunas.pop(grupo, None)          # fora da faixa: vale o padrão
            return False
        try:
            if grupo == "esquerda":
                self.paned.sashpos(0, largura)
            else:
                self.paned.sashpos(len(panes) - 2, total - largura)
        except tk.TclError:
            return False
        return True

    def _aplicar_colunas_no_mapa(self, _evento: Any = None) -> None:
        """
        As larguras gravadas só se aplicam com a janela desenhada (a lição do `restoreState`
        adiado do Sigil: antes do mapa os painéis não têm geometria e a divisória cai em
        qualquer lugar).
        """
        if self._colunas_aplicadas or self.paned.winfo_width() <= 1:
            return
        self._colunas_aplicadas = True
        for grupo in ("esquerda", "direita"):
            self._por_largura(grupo)

    def _painel_pela_variavel(self, nome: str) -> bool:
        return self.mostrar_painel(nome, self.variaveis[nome].get())

    def mostrar_barra(self, nome: str, visivel: bool) -> bool:
        barra = {"formatacao": self.barra_de_formatacao, "codigo": self.barra_de_codigo,
                 "xadrez": self.barra_de_xadrez}[nome]
        chave = "barra_de_formatacao" if nome in ("formatacao", "codigo") else "barra_de_xadrez"
        self.variaveis[chave].set(bool(visivel))
        if visivel:
            self._empilhar_barras()
        else:
            barra.pack_forget()
        self._gravar_layout()
        return bool(visivel)

    def _empilhar_barras(self, largura: int | None = None) -> None:
        """
        A ordem das barras: arquivo, a do modo (formatação ou código), xadrez, clipes. As duas
        primeiras dividem uma fileira quando a janela as comporta (ED-16: numa tela de 768 px
        cada fileira de botões é texto que não se vê); numa janela estreita, empilham.
        """
        for barra in (self.fileira, self.barra_de_arquivo, self.barra_de_formatacao, self.barra_de_codigo,
                      self.barra_de_xadrez):
            barra.pack_forget()
        self.fileira.pack(side="top", fill="x")
        self.barra_de_arquivo.pack(in_=self.fileira, side="left")
        do_modo = None
        if self.variaveis["barra_de_formatacao"].get():
            do_modo = self.barra_de_codigo if self.modo_atual() == "codigo" else self.barra_de_formatacao
        self._lado_a_lado = do_modo is not None and self._cabem_lado_a_lado(do_modo, largura)
        if do_modo is not None:
            if self._lado_a_lado:
                do_modo.pack(in_=self.fileira, side="left", padx=(8, 0))
            else:
                do_modo.pack(side="top", fill="x")
        if self.variaveis["barra_de_xadrez"].get() and not self._painel_de_xadrez_visivel():
            # Com o painel Xadrez à vista, a barra seria a mesma paleta repetida (ED-16b).
            self.barra_de_xadrez.pack(side="top", fill="x")
        if self.barra_de_clipes is not None and self.barra_de_clipes.winfo_ismapped():
            self.barra_de_clipes.pack_forget()
            self.barra_de_clipes.pack(side="top", fill="x")

    #: A altura do painel Propriedades vazio: a moldura e "Nada sob o cursor." (ED-16b).
    ALTURA_DAS_PROPRIEDADES_VAZIAS = 64

    def _propriedades_vazias(self, vazio: bool) -> None:
        """Vazio, o painel Propriedades encolhe e o Xadrez ganha a coluna; com algo, volta à altura de antes."""
        self._propriedades_vazio = vazio
        try:
            self.after_idle(self._ajustar_propriedades)
        except tk.TclError:
            pass

    def _ajustar_propriedades(self) -> None:
        if not self.winfo_exists() or not (self.paineis["propriedades"].visivel and self.paineis["xadrez"].visivel):
            return
        if str(self.coluna_direita) not in self.paned.panes():
            return              # a coluna está fora da tela (vista Código, ED-20): a altura dela fica como estava
        altura = self.direita.winfo_height()
        if altura <= 1:
            return
        try:
            atual = self.direita.sashpos(0)
        except tk.TclError:
            return
        if getattr(self, "_propriedades_vazio", False):
            if atual > self.ALTURA_DAS_PROPRIEDADES_VAZIAS + 8:
                self._sash_das_propriedades = atual          # a altura que o usuário tinha, para voltar a ela
            self.direita.sashpos(0, self.ALTURA_DAS_PROPRIEDADES_VAZIAS)
        else:
            pedida = self.quadro_propriedades.winfo_reqheight()
            alvo = getattr(self, "_sash_das_propriedades", None) or min(pedida, int(altura * 0.6))
            if atual < alvo:
                self.direita.sashpos(0, alvo)

    def _painel_de_xadrez_visivel(self) -> bool:
        paineis = getattr(self, "paineis", None)
        return bool(paineis) and "xadrez" in paineis and paineis["xadrez"].visivel

    def _cabem_lado_a_lado(self, do_modo: tk.Misc, largura: int | None = None) -> bool:
        """As duas barras cabem na `largura` (a da janela, sem ela)?"""
        if self.barra_de_arquivo.winfo_reqwidth() <= 1 or do_modo.winfo_reqwidth() <= 1:
            # O Tk só calcula a largura pedida no ocioso; a guarda evita o `<Configure>` reentrar aqui.
            self._medindo_barras = True
            try:
                self.update_idletasks()
            finally:
                self._medindo_barras = False
        if largura is None:
            largura = self.winfo_width()
            if largura <= 1:                      # ainda não desenhada: a pedida
                try:
                    largura = int(self.geometry().split("x")[0])
                except (ValueError, tk.TclError):
                    largura = self.winfo_reqwidth()
        return self.barra_de_arquivo.winfo_reqwidth() + do_modo.winfo_reqwidth() + 16 <= largura

    def _reavaliar_fileira(self, _evento: Any = None) -> None:
        """Ao mudar a largura da janela: a fileira junta ou separa as duas barras, se a resposta mudou."""
        if getattr(self, "_medindo_barras", False) or not self.variaveis["barra_de_formatacao"].get():
            return
        do_modo = self.barra_de_codigo if self.modo_atual() == "codigo" else self.barra_de_formatacao
        if self._cabem_lado_a_lado(do_modo) != self._lado_a_lado:
            self._empilhar_barras()

    def _painel_com_foco(self) -> str | None:
        try:
            foco = self.focus_get()
        except (tk.TclError, KeyError):
            return None
        while foco is not None:
            for painel in self.paineis.values():
                if foco is painel.widget:
                    if painel.grupo == "inferior":
                        return painel.nome
                    return painel.nome
            try:
                foco = foco.master
            except AttributeError:
                return None
        return None

    def painel_vizinho(self, passo: int) -> str:
        """F6 / Shift+F6: o próximo painel visível na ordem lógica da §7.1."""
        visiveis = [n for n in ORDEM_DOS_PAINEIS if self._painel_a_vista(self.paineis[n])]
        if not visiveis:
            return ""
        atual = self._painel_com_foco()
        if atual in visiveis:
            alvo = visiveis[(visiveis.index(atual) + passo) % len(visiveis)]
        else:
            alvo = visiveis[0] if passo > 0 else visiveis[-1]
        self.paineis[alvo].foco()
        return alvo

    def foco_no_editor(self) -> None:
        editor = self.editor_ativo()
        if editor is not None:
            editor.foco()
        else:
            self.abas.focus_set()

    def escape(self) -> None:
        """
        `Esc`: com o foco na busca, recolhe o caderno de baixo e o foco volta ao editor (ED-19, como
        a faixa do Sigil); fecha as sugestões do código; sai da célula de tabela; volta da nota;
        senão, foco no editor.
        """
        if self._painel_com_foco() == "busca" and self.paineis["busca"].visivel:
            self.mostrar_painel("busca", False)
            self.foco_no_editor()
            return
        editor = self.editor_ativo()
        if isinstance(editor, EditorDeCodigo) and getattr(editor, "_popup", None) is not None:
            editor.fechar_sugestoes()
            return
        if isinstance(editor, TextoRico):
            celula = editor.ativo()
            if celula is not editor and celula.ao_escape is not None:
                celula.ao_escape()
                return
            if editor.em_nota() and editor.voltar_da_nota():
                return
        self.foco_no_editor()

    def menu_de_contexto(self, x: int | None = None, y: int | None = None) -> tk.Menu:
        """`Shift+F10` e a tecla de menu: o menu do editor ativo, no cursor."""
        menu = self.menus.contexto(self.modo_atual())
        editor = self.editor_ativo()
        if not self.winfo_viewable():
            return menu                    # janela escondida (teste): o menu existe, mas não se posta
        if x is None or y is None:
            x, y = self.winfo_rootx() + 40, self.winfo_rooty() + 80
            if editor is not None:
                try:
                    caixa = editor.texto.bbox("insert")
                    if caixa:
                        x = editor.texto.winfo_rootx() + caixa[0]
                        y = editor.texto.winfo_rooty() + caixa[1] + caixa[3]
                except tk.TclError:
                    pass
        try:
            menu.tk_popup(int(x), int(y))
        finally:
            try:
                menu.grab_release()
            except tk.TclError:
                pass
        return menu

    def tela_cheia(self, ligar: bool) -> bool:
        self._tela_cheia = bool(ligar)
        try:
            self.attributes("-fullscreen", self._tela_cheia)
        except tk.TclError:
            pass
        self.variaveis["tela_cheia"].set(self._tela_cheia)
        return self._tela_cheia
