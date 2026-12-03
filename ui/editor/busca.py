"""
O painel Busca do caderno de baixo: a caixa de localizar e substituir da §8.12, para
os dois modos (ED-06).

O painel não procura nada: recolhe as opções (`opcoes()`), guarda o histórico das
20 buscas e chama a janela por nome de comando (`ao_executar("localizar_proximo")`)
— o mesmo caminho do menu, da barra e do `F3`, por `janela.executar`, que é onde as
duas camadas de erro moram (§13.3). É a janela que sabe qual aba está aberta, em que
modo, e que traduz a ocorrência para uma seleção (`ui/editor/janela.py`,
`_registrar_comandos_da_ed06`). Os campos são `tk.StringVar`/`BooleanVar` públicos
para o teste preencher sem teclado (§14). `Esc` no painel recolhe o caderno de baixo e
devolve o foco ao editor (o acorde de fundo da janela); `Enter` no campo é "localizar
próximo", `Shift+Enter` "anterior".

**A disposição acompanha a largura (ED-19, S-01).** Antes, os campos e uma grade fixa de
oito botões dividiam a mesma fileira, e quando o caderno tinha a largura do centro (~590 px
na janela de 1280) o `grid` tirava a largura da coluna elástica: os campos sumiam e quem
apertava `Ctrl+F` não tinha onde digitar. Agora os campos têm largura mínima, os botões vão
ao lado deles só quando sobra espaço (senão descem para uma fileira própria), as opções
refluem como texto (`Fluxo`) e os comandos de pouco uso ficam em "Mais".

**O resultado fica na faixa (S-02)**, como no Sigil: o `Buscador` diz cada resultado também
em `dizer`, num rótulo que se apaga sozinho depois de `PRAZO_DO_RESULTADO_MS`. **O regex é
conferido enquanto se digita (S-05)**: 300 ms depois da última tecla, o campo fica vermelho
e o rótulo diz a mensagem do `re` com a posição.
"""

from __future__ import annotations

import re
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Sequence

from core.editor import busca as busca_mod
from core.editor.busca import Opcoes
from ui import tema
from ui.editor.barra import AnelDeFoco

CAMPOS_BOOLEANOS = (("maiusculas", "Maiúsculas"), ("palavra_inteira", "Palavra inteira"), ("regex", "Regex"),
                    ("dotall", "Dotall"), ("minimo", "Mínimo"), ("espaco_casa_nbsp", "Espaço casa inseparável"),
                    ("circular", "Circular"))
#: Os botões à vista; os de pouco uso ficam no menu "Mais" (`MAIS`).
BOTOES = (("localizar_proximo", "Próximo", "F3"), ("localizar_anterior", "Anterior", "Shift+F3"),
          ("substituir_atual", "Substituir", ""), ("substituir_todos", "Substituir todos", ""))
MAIS = (("substituir_e_localizar", "Substituir e localizar"), ("contar_ocorrencias", "Contar"),
        ("listar_ocorrencias", "Listar"))
#: A largura mínima dos campos Localizar e Substituir (S-01).
CAMPO_MINIMO = 200
#: Quanto tempo o resultado fica na faixa (o Sigil usa 20 s).
PRAZO_DO_RESULTADO_MS = 20000
#: A altura que o editor guarda quando a busca pede mais espaço ao caderno de baixo.
EDITOR_MINIMO = 160
#: O atraso da conferência do regex depois da última tecla.
ATRASO_DO_REGEX_MS = 300


class Fluxo(ttk.Frame):
    """
    Widgets em fileiras que refluem pela largura, como palavras num parágrafo: cabe o que
    couber em cada fileira, o resto desce. Os itens são filhos do `master` do `Fluxo` (ou
    dele mesmo) e vão empacotados em fileiras internas (`pack(in_=…)`).
    """

    def __init__(self, master: tk.Misc, folga: int = 6, largura_inicial: int = 600, **kw: Any):
        super().__init__(master, **kw)
        self.folga = folga
        self.itens: list[tk.Misc] = []
        self.fileiras: list[ttk.Frame] = []
        self._chave: tuple[int, ...] | None = None
        self._largura_inicial = largura_inicial
        self.bind("<Configure>", lambda e: self.refluir(e.width), add="+")

    def adicionar(self, widget: tk.Misc) -> tk.Misc:
        self.itens.append(widget)
        self._chave = None
        self.refluir()
        return widget

    def distribuir(self, largura: int) -> list[list[tk.Misc]]:
        """As fileiras para a largura dada (puro, para o teste)."""
        fileiras: list[list[tk.Misc]] = []
        usada = 0
        for w in self.itens:
            larg = w.winfo_reqwidth() + self.folga
            if fileiras and fileiras[-1] and usada + larg <= largura:
                fileiras[-1].append(w)
                usada += larg
            else:
                fileiras.append([w])
                usada = larg
        return fileiras

    def refluir(self, largura: int | None = None) -> None:
        if largura is None or largura <= 1:
            largura = self.winfo_width() if self.winfo_width() > 1 else self._largura_inicial
        fileiras = self.distribuir(largura)
        chave = tuple(len(f) for f in fileiras)
        if chave == self._chave:
            return
        self._chave = chave
        for w in self.itens:
            w.pack_forget()
        for f in self.fileiras:
            f.destroy()
        self.fileiras = []
        for itens in fileiras:
            fileira = ttk.Frame(self)
            fileira.pack(side="top", fill="x", anchor="w")
            self.fileiras.append(fileira)
            for w in itens:
                w.pack(in_=fileira, side="left", padx=(0, self.folga))
                w.lift(fileira)


class PainelDeBusca(ttk.Frame):
    def __init__(self, master: tk.Misc, ao_executar: Callable[[str], Any], historico: Sequence[str] = (),
                 ao_gravar_historico: Callable[[list[str]], Any] | None = None, **kw: Any):
        super().__init__(master, **kw)
        self.ao_executar = ao_executar
        self.ao_gravar_historico = ao_gravar_historico
        self.historico = busca_mod.Historico(list(historico))
        self.var_texto = tk.StringVar(master=self)
        self.var_substituto = tk.StringVar(master=self)
        self.var_escopo = tk.StringVar(master=self, value=busca_mod.ROTULOS_DOS_ESCOPOS["capitulo"])
        self.booleanas: dict[str, tk.BooleanVar] = {}
        for nome, _rotulo in CAMPOS_BOOLEANOS:
            self.booleanas[nome] = tk.BooleanVar(master=self, value=nome in ("espaco_casa_nbsp", "circular"))
        self.var_resultado = tk.StringVar(master=self)
        self.erro_do_regex: str | None = None
        self._conferencia: str | None = None
        self._apagar: str | None = None
        self._disposicao: tuple[str, int] | None = None
        self._construir()
        self.var_texto.trace_add("write", lambda *_a: self._agendar_conferencia())
        self.booleanas["regex"].trace_add("write", lambda *_a: self._agendar_conferencia())

    def _construir(self) -> None:
        self.columnconfigure(1, weight=1, minsize=CAMPO_MINIMO)
        self.rotulo_localizar = ttk.Label(self, text="Localizar:")
        self.rotulo_localizar.grid(row=0, column=0, sticky="w", padx=(6, 4), pady=(4, 2))
        self.campo_texto = ttk.Combobox(self, textvariable=self.var_texto, values=list(self.historico.itens), width=24)
        self.campo_texto.grid(row=0, column=1, sticky="ew", pady=(4, 2))
        self.rotulo_substituir = ttk.Label(self, text="Substituir por:")
        self.rotulo_substituir.grid(row=1, column=0, sticky="w", padx=(6, 4), pady=2)
        self.campo_substituto = ttk.Entry(self, textvariable=self.var_substituto, width=24)
        self.campo_substituto.grid(row=1, column=1, sticky="ew", pady=2)
        # os botões: ao lado dos campos ou numa fileira própria, conforme a largura (`_reorganizar`)
        self.caixa_de_botoes = ttk.Frame(self)
        self.botoes: dict[str, ttk.Button] = {}
        self._aneis: list[tk.Misc] = []
        for comando, rotulo, _atalho in BOTOES:
            anel = AnelDeFoco(self.caixa_de_botoes, lambda pai, r=rotulo, c=comando: ttk.Button(
                pai, text=r, command=lambda: self._executar(c)))       # foco visível (§13.2)
            self.botoes[comando] = anel.widget
            self._aneis.append(anel)
        self.botao_mais = ttk.Menubutton(self.caixa_de_botoes, text="Mais")
        self.menu_mais = tk.Menu(self.botao_mais, tearoff=0)
        for comando, rotulo in MAIS:
            self.menu_mais.add_command(label=rotulo, command=lambda c=comando: self._executar(c))
        self.botao_mais.configure(menu=self.menu_mais)
        self._aneis.append(self.botao_mais)
        # as opções refluem pela largura
        self.opcoes_fluxo = Fluxo(self)
        self.opcoes_fluxo.grid(row=3, column=0, columnspan=3, sticky="ew", padx=(6, 4), pady=(2, 0))
        self.caixas: dict[str, ttk.Checkbutton] = {}
        for nome, rotulo in CAMPOS_BOOLEANOS:
            caixa = ttk.Checkbutton(self.opcoes_fluxo, text=rotulo, variable=self.booleanas[nome])
            self.opcoes_fluxo.adicionar(caixa)
            self.caixas[nome] = caixa
        escopo = ttk.Frame(self.opcoes_fluxo)
        ttk.Label(escopo, text="Escopo:").pack(side="left", padx=(0, 4))
        self.campo_escopo = ttk.Combobox(escopo, textvariable=self.var_escopo, state="readonly", width=18,
                                         values=[busca_mod.ROTULOS_DOS_ESCOPOS[e] for e in busca_mod.ESCOPOS])
        self.campo_escopo.pack(side="left")
        self.opcoes_fluxo.adicionar(escopo)
        self.rotulo_resultado = ttk.Label(self, textvariable=self.var_resultado, foreground=tema.cor("secundario"),
                                          anchor="w")
        self.rotulo_resultado.grid(row=4, column=0, columnspan=3, sticky="ew", padx=(6, 4), pady=(0, 2))
        self.recolorir()
        self._reorganizar(600)
        self.bind("<Configure>", lambda e: self._reorganizar(e.width), add="+")
        self.campo_texto.bind("<Return>", lambda e: self._executar("localizar_proximo"))
        self.campo_texto.bind("<Shift-Return>", lambda e: self._executar("localizar_anterior"))
        self.campo_substituto.bind("<Return>", lambda e: self._executar("substituir_e_localizar"))
        self.campo_substituto.bind("<Shift-Return>", lambda e: self._executar("substituir_atual"))

    # -- disposição, resultado e regex (ED-19) -------------------------------

    def _reorganizar(self, largura: int) -> None:
        """Os botões ao lado dos campos quando cabem duas colunas deles além do campo mínimo; senão, embaixo."""
        if largura <= 1:
            return
        rotulos = max(self.rotulo_localizar.winfo_reqwidth(), self.rotulo_substituir.winfo_reqwidth()) + 10
        botao = max(a.winfo_reqwidth() for a in self._aneis) + 2
        livre = largura - rotulos - CAMPO_MINIMO - 16
        if livre >= 2 * botao:
            modo, colunas = "lado", (3 if livre >= 3 * botao else 2)
        else:
            modo, colunas = "abaixo", max(1, min(len(self._aneis), (largura - 12) // botao))
        if (modo, colunas) == self._disposicao:
            return
        self._disposicao = (modo, colunas)
        for c in range(len(self._aneis)):
            self.caixa_de_botoes.columnconfigure(c, uniform="botao" if c < colunas else "", weight=0)
        for k, anel in enumerate(self._aneis):
            anel.grid(row=k // colunas, column=k % colunas, padx=1, pady=1, sticky="ew")
        if modo == "lado":
            self.caixa_de_botoes.grid(row=0, column=2, rowspan=2, columnspan=1, sticky="ne", padx=(8, 6), pady=(4, 0))
        else:
            self.caixa_de_botoes.grid(row=2, column=0, rowspan=1, columnspan=3, sticky="w", padx=(6, 4), pady=(2, 0))

    def recolorir(self) -> None:
        """As cores do tema da janela em uso (ED-25): ao nascer e depois de trocar o tema."""
        ttk.Style(self).configure("Erro.TCombobox", foreground=tema.cor("erro"))
        self.rotulo_resultado.configure(foreground=tema.cor("erro") if self.erro_do_regex else tema.cor("secundario"))

    def dizer(self, mensagem: str, erro: bool = False) -> None:
        """O resultado na própria faixa (S-02); some depois de `PRAZO_DO_RESULTADO_MS`, salvo o erro do regex."""
        if self._apagar is not None:
            self.after_cancel(self._apagar)
            self._apagar = None
        self.var_resultado.set(mensagem)
        self.rotulo_resultado.configure(foreground=tema.cor("erro") if erro else tema.cor("secundario"))
        if mensagem and not erro:
            self._apagar = self.after(PRAZO_DO_RESULTADO_MS, self._apagar_resultado)

    def _apagar_resultado(self) -> None:
        self._apagar = None
        if self.erro_do_regex is None:
            self.var_resultado.set("")

    def _agendar_conferencia(self) -> None:
        if self._conferencia is not None:
            self.after_cancel(self._conferencia)
        self._conferencia = self.after(ATRASO_DO_REGEX_MS, self.conferir_regex)

    def conferir_regex(self) -> str | None:
        """Com Regex marcado, compila o texto; o erro vai ao campo (vermelho) e à faixa, com a posição (S-05)."""
        self._conferencia = None
        texto = self.var_texto.get()
        erro = None
        if self.booleanas["regex"].get() and texto:
            try:
                re.compile(texto)
            except re.error as e:
                erro = f"Regex inválido: {e.msg}, posição {e.pos}"
        tinha = self.erro_do_regex
        self.erro_do_regex = erro
        if erro is not None:
            self.campo_texto.configure(style="Erro.TCombobox")
            self.dizer(erro, erro=True)
        elif tinha is not None:
            self.campo_texto.configure(style="")
            self.dizer("")
        return erro

    # -- API ---------------------------------------------------------------

    def _executar(self, comando: str) -> str:
        self.registrar_no_historico()
        self.ao_executar(comando)
        return "break"

    def opcoes(self, direcao: int = 1) -> Opcoes:
        """As opções da caixa, no vocabulário de `core/editor/busca.py`."""
        rotulo = self.var_escopo.get()
        escopo = next((e for e, r in busca_mod.ROTULOS_DOS_ESCOPOS.items() if r == rotulo), "capitulo")
        valores = {nome: bool(var.get()) for nome, var in self.booleanas.items()}
        return Opcoes(texto=self.var_texto.get(), substituto=self.var_substituto.get(), escopo=escopo,
                      direcao=direcao, **valores)

    def definir(self, texto: str | None = None, substituto: str | None = None, escopo: str | None = None,
                **booleanas: bool) -> None:
        if texto is not None:
            self.var_texto.set(texto)
        if substituto is not None:
            self.var_substituto.set(substituto)
        if escopo is not None:
            self.var_escopo.set(busca_mod.ROTULOS_DOS_ESCOPOS[escopo])
        for nome, valor in booleanas.items():
            self.booleanas[nome].set(bool(valor))

    def registrar_no_historico(self) -> list[str]:
        texto = self.var_texto.get()
        antes = list(self.historico.itens)
        itens = self.historico.registrar(texto)
        if itens != antes:
            self.campo_texto.configure(values=list(itens))
            if self.ao_gravar_historico is not None:
                self.ao_gravar_historico(list(itens))
        return itens

    def foco(self, campo: str = "texto") -> None:
        alvo = self.campo_substituto if campo == "substituto" else self.campo_texto
        alvo.focus_set()
        try:
            alvo.selection_range(0, "end")
        except tk.TclError:
            pass

    def escopo_possivel(self, escopos: Sequence[str]) -> None:
        """Só os escopos que fazem sentido agora (sem seleção, "Seleção" sai da lista)."""
        self.campo_escopo.configure(values=[busca_mod.ROTULOS_DOS_ESCOPOS[e] for e in escopos])
        atual = self.var_escopo.get()
        if atual not in self.campo_escopo["values"]:
            self.var_escopo.set(busca_mod.ROTULOS_DOS_ESCOPOS["capitulo"])


# ----------------------------------------------------------------------
# O buscador: a ocorrência do modelo vira seleção na aba, e volta
# ----------------------------------------------------------------------

TAG_DA_MARCA = "suspeito"           # a tag de tela (fundo amarelo) que mostra o "texto marcado"


def chave_do_cursor(widget: Any, alvos: Sequence[busca_mod.Alvo], indice: str = "insert") -> tuple:
    """
    A chave `(índice do alvo, deslocamento)` da posição `indice` do `TextoRico` — comparável
    com `Ocorrencia.chave`. Numa célula de tabela, a chave da célula. Fora de todo alvo (um
    objeto), a do primeiro alvo que vem depois.
    """
    ativo = widget.ativo() if hasattr(widget, "ativo") else widget
    if ativo is not widget:
        grade = _grade_de(ativo)
        if grade is not None:
            f, c = grade.celula_atual()
            tabela_id = grade.tabela.id
            bloco_id, desloc = ativo.posicao_de(indice)
            k = ativo.ordem.index(bloco_id) if bloco_id in ativo.ordem else 0
            for alvo in alvos:
                if alvo.bloco_id == tabela_id and alvo.caminho[:3] == ("celula", f, c) and alvo.caminho[3] == k:
                    return (alvo.indice, desloc)
            for alvo in alvos:
                if alvo.bloco_id == tabela_id and alvo.caminho[:3] == ("celula", f, c):
                    return (alvo.indice, 0)
            bloco_id = tabela_id
            desloc = 0
        else:
            bloco_id, desloc = widget.posicao_de(indice)
    else:
        bloco_id, desloc = widget.posicao_de(indice)
    if bloco_id is None:
        return (len(alvos), 0)
    do_bloco = [a for a in alvos if a.bloco_id == bloco_id]
    escolhido = None
    for alvo in do_bloco:
        if alvo.deslocamento is not None and alvo.deslocamento <= desloc <= alvo.deslocamento + len(alvo.texto):
            escolhido = alvo
    if escolhido is not None:
        return (escolhido.indice, desloc - (escolhido.deslocamento or 0))
    if do_bloco:
        return (do_bloco[0].indice, 0)
    ordem = list(widget.ordem_do_capitulo) if hasattr(widget, "ordem_do_capitulo") else []
    ordem += [i for i in widget.ordem if i not in ordem]
    posicao = ordem.index(bloco_id) if bloco_id in ordem else len(ordem)
    for alvo in alvos:
        if alvo.bloco_id in ordem and ordem.index(alvo.bloco_id) > posicao:
            return (alvo.indice, 0)
    return (len(alvos), 0)


def _grade_de(celula: Any) -> Any:
    from ui.editor.tabela import GradeDeTabela

    w = getattr(celula, "master", None)
    while w is not None and not isinstance(w, GradeDeTabela):
        w = getattr(w, "master", None)
    return w


def selecionar_ocorrencia(widget: Any, ocorrencia: busca_mod.Ocorrencia) -> bool:
    """A ocorrência vira a seleção no widget (texto rico ou editor de código); `False` se não deu."""
    if ocorrencia.cru:
        texto = widget.texto
        ini, fim = f"1.0+{ocorrencia.ini}c", f"1.0+{ocorrencia.fim}c"
        texto.tag_remove("sel", "1.0", "end")
        texto.tag_add("sel", ini, fim)
        texto.mark_set("insert", fim)
        texto.see(ini)
        return True
    alvo = ocorrencia.alvo
    assert alvo is not None
    caminho = alvo.caminho
    if alvo.enderecavel:
        base = alvo.deslocamento or 0
        if alvo.bloco_id not in widget.ordem:
            return False
        widget.selecionar(base + ocorrencia.ini, base + ocorrencia.fim, alvo.bloco_id)
        widget.texto.see("insert")
        return True
    if caminho[0] == "celula":
        grade = widget.widget_do_objeto(alvo.bloco_id)
        if grade is None or not hasattr(grade, "celula"):
            widget.selecionar_objeto(alvo.bloco_id)
            return True
        _c, f, c, k = caminho
        celula = grade.entrar(f, c)
        ordem = celula.ordem
        if k < len(ordem):
            celula.selecionar(ocorrencia.ini, ocorrencia.fim, ordem[k])
        return True
    widget.selecionar_objeto(alvo.bloco_id)
    return True


def aplicar_no_widget(widget: Any, cap: Any, ocorrencia: busca_mod.Ocorrencia, novo: str) -> None:
    """A substituição de uma ocorrência feita **no widget** (que registra o ponto de desfazer)."""
    if ocorrencia.cru:
        widget.substituir_intervalo(f"1.0+{ocorrencia.ini}c", f"1.0+{ocorrencia.fim}c", novo)
        return
    alvo = ocorrencia.alvo
    assert alvo is not None
    caminho = alvo.caminho
    if caminho[0] == "nota":
        nota = cap.nota(caminho[1])
        if nota is None:
            raise ValueError(f"a nota {caminho[1]} já não existe")
        paragrafo = nota.blocos[caminho[2]]
        novo_paragrafo = busca_mod.substituir_no_paragrafo(paragrafo, ocorrencia.ini, ocorrencia.fim, novo)
        widget._reescrever_bloco(paragrafo.id, novo_paragrafo)
        widget.ir_para(paragrafo.id, ocorrencia.ini + len(novo))
        return
    if caminho[0] == "celula":
        grade = widget.widget_do_objeto(alvo.bloco_id)
        if grade is not None and hasattr(grade, "celula"):
            _c, f, c, k = caminho
            celula = grade.celula(f, c)
            ordem = celula.ordem
            if k < len(ordem):
                paragrafo = celula.modelo_de(ordem[k])
                novo_paragrafo = busca_mod.substituir_no_paragrafo(paragrafo, ocorrencia.ini, ocorrencia.fim, novo)
                celula._reescrever_bloco(ordem[k], novo_paragrafo)
                celula.ir_para(ordem[k], ocorrencia.ini + len(novo))
                return
    novo_bloco = busca_mod.bloco_substituido(cap, ocorrencia, novo)
    from ui.editor.texto_rico import TIPOS_DE_OBJETO

    if isinstance(novo_bloco, TIPOS_DE_OBJETO):
        widget.substituir_objeto(alvo.bloco_id, novo_bloco)
    else:
        widget._reescrever_bloco(alvo.bloco_id, novo_bloco)
        if alvo.enderecavel:
            widget.ir_para(alvo.bloco_id, (alvo.deslocamento or 0) + ocorrencia.ini + len(novo))


class Buscador:
    """
    Os comandos da §8.12 na janela: sabe qual aba está ativa e em que modo, procura no
    widget (a aba aberta) ou no modelo (o capítulo fechado), e traduz a ocorrência em
    seleção. `atual` é a ocorrência selecionada (a que "Substituir" troca).
    """

    def __init__(self, janela: Any, painel: PainelDeBusca):
        self.j = janela
        self.painel = painel
        self.atual: busca_mod.Ocorrencia | None = None
        self.marcas: dict[str, Any] = {}            # arquivo → o "texto marcado" (§8.12)
        self.comandos = {
            "localizar": self.localizar, "substituir": self.substituir,
            "localizar_proximo": lambda: self.localizar_seguinte(1),
            "localizar_anterior": lambda: self.localizar_seguinte(-1),
            "substituir_atual": self.substituir_atual, "substituir_e_localizar": self.substituir_e_localizar,
            "substituir_todos": self.substituir_todos, "contar_ocorrencias": self.contar,
            "listar_ocorrencias": self.listar, "marcar_texto": self.marcar_texto,
            "marcar_arquivo": self.marcar_arquivo,
        }

    def _dizer(self, mensagem: str) -> None:
        """O resultado na barra de status e na faixa da busca (ED-19, S-02)."""
        self.j.status(mensagem)
        self.painel.dizer(mensagem)

    # -- abrir a caixa ------------------------------------------------------

    def _mostrar(self, campo: str) -> None:
        j = self.j
        if not j.paineis["busca"].visivel:
            j.mostrar_painel("busca", True)
        j._focar_inferior(self.painel)
        editor = j.editor_ativo()
        if editor is not None:
            selecao = editor.selecao()
            if selecao:
                texto = editor.texto.get(*selecao)
                if 0 < len(texto) <= 200 and "\n" not in texto:
                    self.painel.definir(texto=texto)
        escopos = list(busca_mod.ESCOPOS)
        if editor is None or not editor.selecao():
            escopos.remove("selecao")
        self.painel.escopo_possivel(escopos)
        self._dar_altura()
        self.painel.foco(campo)

    def _dar_altura(self) -> None:
        """
        O caderno de baixo com a altura que a busca pede (ED-19): numa janela estreita os
        botões descem para uma fileira própria, e a divisória do centro, que não sabe
        disso, esmagava essa fileira. Só sobe a divisória — nunca a abaixa — e deixa ao
        editor pelo menos `EDITOR_MINIMO` px.
        """
        j = self.j
        centro = getattr(j, "centro", None)
        if centro is None:
            return
        try:
            j.update_idletasks()
            if len(centro.panes()) < 2 or centro.winfo_height() <= 1:
                return
            self.painel._reorganizar(self.painel.winfo_width())
            self.painel.opcoes_fluxo.refluir(self.painel.opcoes_fluxo.winfo_width())
            j.update_idletasks()
            limite = centro.winfo_height() - j.inferior.winfo_reqheight() - 4
            if centro.sashpos(0) > limite:
                centro.sashpos(0, max(EDITOR_MINIMO, limite))
        except tk.TclError:
            pass

    def localizar(self) -> None:
        self._mostrar("texto")

    def substituir(self) -> None:
        self._mostrar("substituto")

    # -- os arquivos e as ocorrências de cada um ----------------------------

    def _opcoes(self, direcao: int = 1) -> busca_mod.Opcoes:
        return self.painel.opcoes(direcao)

    def _arquivos(self, opcoes: busca_mod.Opcoes) -> list[str]:
        """Os capítulos do escopo, na ordem da espinha."""
        j = self.j
        projeto = j._exigir_projeto()
        aba = j.aba_ativa()
        capitulos = [c.arquivo for c in projeto.livro.capitulos]
        if opcoes.escopo in ("capitulo", "selecao", "marcado"):
            if aba is None or aba.tipo not in ("capitulo", "recurso"):
                raise ValueError("abra um capítulo para procurar nele")
            return [aba.arquivo]
        if opcoes.escopo == "livro":
            return capitulos
        if opcoes.escopo == "abas":
            abertas = {a.arquivo for a in j.abas.abas if a.tipo == "capitulo"}
            return [c for c in capitulos if c in abertas]
        marcados = set(getattr(j, "arquivos_marcados", ()))
        if not marcados:
            raise ValueError("nenhum arquivo marcado: use Editar → Marcar arquivo para a busca")
        return [c for c in capitulos if c in marcados]

    def _ocorrencias(self, arquivo: str, padrao: Any, opcoes: busca_mod.Opcoes) -> list[busca_mod.Ocorrencia]:
        j = self.j
        aba = j.abas.por_arquivo(arquivo)
        if aba is not None and aba.widget is not None:
            if aba.modo == "texto":
                cap = aba.widget.sincronizar()
                ocorrencias = busca_mod.procurar_em_alvos(busca_mod.alvos_do_capitulo(cap), padrao)
            else:
                ocorrencias = busca_mod.procurar_no_cru(aba.widget.texto_todo(), padrao, arquivo)
            if aba is j.aba_ativa():
                ocorrencias = self._filtrar(aba, ocorrencias, opcoes)
            return ocorrencias
        cap = j._exigir_projeto().livro.capitulo(arquivo)
        if cap is None:
            return []
        return busca_mod.procurar_no_capitulo(cap, padrao)

    def _filtrar(self, aba: Any, ocorrencias: list[busca_mod.Ocorrencia],
                 opcoes: busca_mod.Opcoes) -> list[busca_mod.Ocorrencia]:
        """Só o que cai na seleção ou no texto marcado, quando o escopo é um deles."""
        if opcoes.escopo == "selecao":
            faixa = self._faixa_da_selecao(aba)
            if faixa is None:
                raise ValueError("não há seleção: escolha outro escopo")
        elif opcoes.escopo == "marcado":
            faixa = self.marcas.get(aba.arquivo)
            if faixa is None:
                raise ValueError("não há texto marcado neste arquivo (Editar → Marcar texto para a busca)")
        else:
            return ocorrencias
        ini, fim = faixa
        return [o for o in ocorrencias if ini <= o.chave and o.chave[:-1] + (o.fim,) <= fim]

    def _faixa_da_selecao(self, aba: Any) -> tuple[tuple, tuple] | None:
        editor = aba.widget
        ativo = editor.ativo() if hasattr(editor, "ativo") else editor
        selecao = ativo.selecao()
        if not selecao:
            return None
        if aba.modo == "codigo":
            return self._chaves_do_cru(editor, selecao[0]), self._chaves_do_cru(editor, selecao[1])
        alvos = busca_mod.alvos_do_capitulo(editor.sincronizar())
        return chave_do_cursor(editor, alvos, selecao[0]), chave_do_cursor(editor, alvos, selecao[1])

    @staticmethod
    def _chaves_do_cru(editor: Any, indice: str) -> tuple:
        n = editor.texto.count("1.0", indice, "chars")
        n = int(n[0]) if isinstance(n, (tuple, list)) else int(n or 0)
        return (n,)

    def _chave_atual(self, aba: Any, direcao: int, alvos: Sequence[busca_mod.Alvo] | None) -> tuple:
        editor = aba.widget
        ativo = editor.ativo() if hasattr(editor, "ativo") else editor
        selecao = ativo.selecao()
        indice = selecao[0] if (selecao and direcao < 0) else (selecao[1] if selecao else "insert")
        if aba.modo == "codigo":
            return self._chaves_do_cru(editor, indice)
        return chave_do_cursor(editor, alvos or [], indice)

    # -- localizar --------------------------------------------------------

    def localizar_seguinte(self, direcao: int = 1) -> busca_mod.Ocorrencia | None:
        j = self.j
        opcoes = self._opcoes(direcao)
        padrao = busca_mod.compilar(opcoes)
        self.painel.registrar_no_historico()
        arquivos = self._arquivos(opcoes)
        aba = j.aba_ativa()
        atual = aba.arquivo if aba is not None and aba.arquivo in arquivos else None
        if atual is None:
            ordem = list(arquivos) if direcao > 0 else list(reversed(arquivos))
        else:
            k = arquivos.index(atual)
            ordem = (arquivos[k:] + arquivos[:k]) if direcao > 0 else (arquivos[k::-1] + arquivos[:k:-1])
        deu_a_volta = False
        for n, arquivo in enumerate(ordem):
            ocorrencias = self._ocorrencias(arquivo, padrao, opcoes)
            if not ocorrencias:
                continue
            if n == 0 and atual is not None:
                alvos = busca_mod.alvos_do_capitulo(aba.widget.sincronizar()) if aba.modo == "texto" else None
                chave = self._chave_atual(aba, direcao, alvos)
                achada, _volta = busca_mod.proxima(ocorrencias, chave, direcao, circular=False)
                if achada is None:
                    if len(ordem) == 1 and opcoes.circular:
                        achada = ocorrencias[0] if direcao > 0 else ocorrencias[-1]
                        deu_a_volta = True
                    else:
                        continue
            else:
                achada = ocorrencias[0] if direcao > 0 else ocorrencias[-1]
            self._ir(arquivo, achada)
            total = len(ocorrencias)
            posicao = ocorrencias.index(achada) + 1
            aviso = " (voltou ao início)" if deu_a_volta else ""
            self._dizer(f"{posicao} de {total} em {arquivo}{aviso}")
            return achada
        if atual is not None and opcoes.circular and len(ordem) > 1:
            ocorrencias = self._ocorrencias(atual, padrao, opcoes)
            if ocorrencias:
                achada = ocorrencias[0] if direcao > 0 else ocorrencias[-1]
                self._ir(atual, achada)
                self._dizer(f"1 de {len(ocorrencias)} em {atual} (voltou ao início)")
                return achada
        self.atual = None
        self._dizer(f"“{opcoes.texto}” não encontrado" + ("" if opcoes.circular else " a partir do cursor"))
        return None

    def _ir(self, arquivo: str, ocorrencia: busca_mod.Ocorrencia) -> None:
        j = self.j
        aba = j.abas.por_arquivo(arquivo)
        if aba is None:
            projeto = j._exigir_projeto()
            if projeto.livro.capitulo(arquivo) is not None:
                aba = j.abrir_capitulo(arquivo, modo="codigo" if ocorrencia.cru else None)
            else:
                aba = j.abrir_recurso(arquivo)
        else:
            j.abas.selecionar(aba)
            j._trocou_de_aba(aba)
        if ocorrencia.cru and aba.modo != "codigo":
            aba = j.abrir_capitulo(arquivo, modo="codigo")
        selecionar_ocorrencia(aba.widget, ocorrencia)
        self.atual = ocorrencia
        try:
            aba.widget.foco()
        except (tk.TclError, AttributeError) as erro:      # uma janela escondida não dá foco
            j.log.debug("o resultado não recebeu o foco: %s", erro)

    # -- substituir ---------------------------------------------------------

    def _ocorrencia_selecionada(self, padrao: Any, opcoes: busca_mod.Opcoes) -> busca_mod.Ocorrencia | None:
        """A ocorrência que a seleção atual é — recalculada, porque o texto pode ter mudado."""
        j = self.j
        aba = j.aba_ativa()
        if aba is None or aba.widget is None:
            return None
        editor = aba.widget
        ativo = editor.ativo() if hasattr(editor, "ativo") else editor
        selecao = ativo.selecao()
        if not selecao:
            return None
        texto_selecionado = ativo.texto.get(*selecao)
        ocorrencias = self._ocorrencias(aba.arquivo, padrao, opcoes)
        if aba.modo == "codigo":
            chave = self._chaves_do_cru(editor, selecao[0])
        else:
            alvos = busca_mod.alvos_do_capitulo(editor.sincronizar())
            chave = chave_do_cursor(editor, alvos, selecao[0])
        for o in ocorrencias:
            if o.chave == chave and o.texto == texto_selecionado:
                return o
        if self.atual is not None:
            for o in ocorrencias:
                if o.chave == self.atual.chave and o.texto == self.atual.texto == texto_selecionado:
                    return o
        return None

    def substituir_atual(self) -> str | None:
        j = self.j
        opcoes = self._opcoes()
        padrao = busca_mod.compilar(opcoes)
        aba = j.aba_ativa()
        if aba is None:
            raise ValueError("Nenhuma aba aberta.")
        if aba.somente_leitura:
            raise ValueError(f"{aba.nome} abre só para leitura.")
        ocorrencia = self._ocorrencia_selecionada(padrao, opcoes)
        if ocorrencia is None:
            raise ValueError("selecione uma ocorrência primeiro (Localizar próximo)")
        novo = busca_mod.expandir(ocorrencia, opcoes.substituto, opcoes)
        cap = aba.widget.sincronizar() if aba.modo == "texto" else None
        aplicar_no_widget(aba.widget, cap, ocorrencia, novo)
        self.atual = None
        self._dizer(f"Substituído: “{ocorrencia.texto}” → “{novo}”")
        return novo

    def substituir_e_localizar(self) -> busca_mod.Ocorrencia | None:
        self.substituir_atual()
        return self.localizar_seguinte(self._opcoes().direcao)

    def substituir_todos(self) -> dict[str, int]:
        j = self.j
        projeto = j._exigir_projeto()
        opcoes = self._opcoes()
        padrao = busca_mod.compilar(opcoes)
        self.painel.registrar_no_historico()
        contagem: dict[str, int] = {}
        for arquivo in self._arquivos(opcoes):
            aba = j.abas.por_arquivo(arquivo)
            if aba is not None and aba.widget is not None:
                if aba.somente_leitura:
                    continue
                ocorrencias = self._ocorrencias(arquivo, padrao, opcoes)
                if not ocorrencias:
                    continue
                if aba.modo == "codigo":
                    if aba is j.aba_ativa() and opcoes.escopo in ("selecao", "marcado"):
                        with aba.widget._grupo():
                            for o in reversed(ocorrencias):
                                aplicar_no_widget(aba.widget, None, o,
                                                  busca_mod.expandir(o, opcoes.substituto, opcoes))
                        n = len(ocorrencias)
                    else:
                        n = aba.widget.substituir_todos(
                            padrao, lambda m: busca_mod.expandir(
                                busca_mod.Ocorrencia(arquivo, m.start(), m.end(), m.group(0), None, m),
                                opcoes.substituto, opcoes))
                else:
                    widget = aba.widget
                    widget._abrir_composto("substituir todos")
                    try:
                        for o in reversed(ocorrencias):
                            cap = widget.sincronizar()
                            aplicar_no_widget(widget, cap, o, busca_mod.expandir(o, opcoes.substituto, opcoes))
                    finally:
                        widget._fechar_composto()
                    n = len(ocorrencias)
            else:
                cap = projeto.livro.capitulo(arquivo)
                if cap is None:
                    continue
                n = busca_mod.substituir_tudo_no_capitulo(cap, padrao, opcoes.substituto, opcoes,
                                                          historico=projeto.historico)
                if n:
                    projeto.marcar_sujo()
            if n:
                contagem[arquivo] = n
        total = sum(contagem.values())
        self.atual = None
        from ui.editor.resultados import Resultado

        j.resultados.definir([Resultado(a, "", f"{n} substituição(ões)") for a, n in contagem.items()],
                             f"Substituir todos: {total} em {len(contagem)} arquivo(s)")
        self._dizer(f"{total} substituição(ões) em {len(contagem)} arquivo(s)")
        j.log.info("Substituir todos: %r → %r: %d em %d arquivo(s).", opcoes.texto, opcoes.substituto, total,
                   len(contagem))
        j.atualizar()
        return contagem

    # -- contar e listar ------------------------------------------------------

    def contar(self) -> dict[str, int]:
        j = self.j
        opcoes = self._opcoes()
        padrao = busca_mod.compilar(opcoes)
        contagem = {}
        for arquivo in self._arquivos(opcoes):
            n = len(self._ocorrencias(arquivo, padrao, opcoes))
            if n:
                contagem[arquivo] = n
        total = sum(contagem.values())
        self._dizer(f"“{opcoes.texto}”: {total} ocorrência(s) em {len(contagem)} arquivo(s)")
        j.caixas.informar("\n".join([f"“{opcoes.texto}”: {total} ocorrência(s)"]
                                    + [f"  {a}: {n}" for a, n in contagem.items()]), "Contar")
        return contagem

    def listar(self) -> list:
        j = self.j
        from ui.editor.resultados import Resultado

        opcoes = self._opcoes()
        padrao = busca_mod.compilar(opcoes)
        self.painel.registrar_no_historico()
        itens = []
        for arquivo in self._arquivos(opcoes):
            for o in self._ocorrencias(arquivo, padrao, opcoes):
                dados: dict[str, Any] = {"comprimento": o.fim - o.ini}
                if o.cru:
                    dados.update(linha=o.linha, coluna=o.coluna)
                elif o.alvo is not None and o.alvo.enderecavel:
                    dados.update(bloco=o.alvo.bloco_id, deslocamento=(o.alvo.deslocamento or 0) + o.ini)
                elif o.alvo is not None:
                    dados.update(bloco=o.alvo.bloco_id)
                itens.append(Resultado(arquivo, o.onde, o.contexto, dados))
        j.resultados.definir(itens, f"“{opcoes.texto}”: {len(itens)} ocorrência(s)")
        j._focar_inferior(j.resultados, j.resultados.foco)
        self._dizer(f"{len(itens)} ocorrência(s) listada(s)")
        return itens

    # -- marcar ---------------------------------------------------------------

    def marcar_texto(self) -> bool:
        """Com seleção, marca-a como o escopo "texto marcado"; sem seleção, desmarca."""
        j = self.j
        aba = j.aba_ativa()
        if aba is None or aba.widget is None:
            raise ValueError("Nenhuma aba aberta.")
        editor = aba.widget
        ativo = editor.ativo() if hasattr(editor, "ativo") else editor
        selecao = ativo.selecao()
        texto = ativo.texto
        texto.tag_remove(TAG_DA_MARCA, "1.0", "end")
        if not selecao:
            self.marcas.pop(aba.arquivo, None)
            self._dizer("Marca de texto retirada.")
            return False
        faixa = self._faixa_da_selecao(aba)
        assert faixa is not None
        self.marcas[aba.arquivo] = faixa
        if aba.modo == "codigo":
            texto.tag_configure(TAG_DA_MARCA, background="#fff3a0")
        texto.tag_add(TAG_DA_MARCA, *selecao)
        self.painel.definir(escopo="marcado")
        self._dizer("Texto marcado para a busca (escopo “Texto marcado”).")
        return True

    def marcar_arquivo(self, arquivo: str | None = None) -> bool:
        """Alterna a marca do arquivo focado no navegador (ou da aba ativa) para o escopo "arquivos marcados"."""
        j = self.j
        if arquivo is None and len(j.painel_navegador.selecionados()) > 1:
            # vários escolhidos no navegador (ED-22): marca todos; se todos já estavam, desmarca
            escolhidos = j.painel_navegador.selecionados()
            marcar = not all(h in j.arquivos_marcados for h in escolhidos)
            for h in escolhidos:
                (j.arquivos_marcados.add if marcar else j.arquivos_marcados.discard)(h)
            j.atualizar_navegador()
            j.navegador.selection_set(escolhidos)
            self._dizer(f"{len(escolhidos)} arquivo(s) {'marcados' if marcar else 'desmarcados'} para a busca "
                        f"({len(j.arquivos_marcados)} marcado(s))")
            return marcar
        if arquivo is None:
            iid = j.navegador.focus()
            if iid and not iid.startswith("grupo:"):
                arquivo = iid
            else:
                aba = j.aba_ativa()
                arquivo = aba.arquivo if aba is not None else None
        if not arquivo:
            raise ValueError("escolha um arquivo no navegador")
        marcados = j.arquivos_marcados
        if arquivo in marcados:
            marcados.discard(arquivo)
            marcado = False
        else:
            marcados.add(arquivo)
            marcado = True
        j.atualizar_navegador()
        try:
            j.navegador.focus(arquivo)
            j.navegador.selection_set(arquivo)
        except tk.TclError as erro:      # a entrada pode não existir mais
            j.log.debug("%s não está mais no navegador: %s", arquivo, erro)
        self._dizer(f"{arquivo}: {'marcado' if marcado else 'desmarcado'} para a busca ({len(marcados)} marcado(s))")
        return marcado


__all__ = ["PainelDeBusca", "CAMPOS_BOOLEANOS", "BOTOES", "Buscador", "chave_do_cursor", "selecionar_ocorrencia",
           "aplicar_no_widget", "TAG_DA_MARCA"]
