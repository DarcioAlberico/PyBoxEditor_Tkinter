"""
A página original do PDF ao lado do texto (ED-18; docs/ANALISE_JANELA_EDITOR.md §4.4) — o
modo de conferência do ABBYY FineReader dentro do editor.

`PainelOriginal` desenha a página do PDF na largura do painel e contorna a caixa do bloco
sob o cursor (laranja) e as dos blocos suspeitos da mesma página (vermelho); um clique na
página leva o editor ao bloco daquele ponto. `Original` é o controlador: `F9` põe a página à
frente na coluna da direita, ou volta às Propriedades (texto **ou** código: a página segue o
cursor nos dois), `F4`/`Shift+F4` andam pelas suspeitas do livro, e "Reler a página do
PDF…" lê de novo a página do bloco, pelo mesmo processo do "Abrir PDF" (ED-17), e troca os
blocos dela no livro.

Desde a ED-27 a página mora numa aba da coluna da direita ("Página do PDF" | "Propriedades"),
e não mais numa divisória ao lado do editor de cada aba: o texto fica com a largura dele e a
página fica onde as Propriedades estavam, uma aba ao lado delas. A ED-28 deu zoom à página:
`−`/`+`, "Largura" e "Página" na barra dela, Ctrl+roda em volta do mouse; o zoom vai no layout.
Na ED-29 a vista Código mostra a página sozinha (as Propriedades não servem lá): o `F9` nela
liga e desliga só essa escolha (`no_codigo`), e a linha antes do primeiro bloco — o cabeçalho, a
marca de página — fica com a página do bloco seguinte. A ED-30 deu o "Reler o trecho": arrastar
o mouse na página marca um retângulo, e só os blocos dele são lidos de novo (o recorte do PDF vai
ao mesmo processo do "Abrir PDF"); o resto da página fica como está.

A conta da caixa (pixels da leitura → pontos → tela) e a navegação moram em
`core/editor/original.py`, sem Tk.
"""

from __future__ import annotations

import os
import tempfile
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable

from core.editor import abrir_pdf as ap
from core.editor import original as co
from core.log import logger

log = logger(__name__)

COR_DO_BLOCO = "#f0a000"
COR_DA_SUSPEITA = "#d01c1c"
COR_DO_TRECHO = "#1f6fd1"
#: O mouse anda isto (px) com o botão apertado antes de o clique virar arrasto (ED-30).
ARRASTO_MINIMO_PX = 5
ATRASO_MS = 120
#: Pixels por unidade da roda e das setas da rolagem.
PASSO_DA_ROLAGEM = 20


class PainelOriginal(ttk.Frame):
    """
    A página `pagina` (0-based) do `pdf`, com as caixas por cima, no `ajuste` de zoom
    (ED-28): "largura", "pagina" ou um número, vezes a largura do painel. A barra de cima
    tem `−`/`+`, o zoom em % do tamanho real, "Largura" e "Página"; Ctrl+roda amplia em
    volta do ponto do mouse, Shift+roda anda de lado e o botão do meio arrasta a página.

    Arrastar com o botão esquerdo marca um trecho (ED-30): o retângulo azul fica na página, e a
    faixa de baixo oferece "Reler o trecho…" (`ao_reler_trecho`); Esc ou o × tiram o trecho.
    """

    def __init__(self, master: tk.Misc, pdf: str, dpis: dict[int, int] | None = None,
                 ao_clicar: Callable[[int, float, float], Any] | None = None, ajuste: Any = "largura",
                 ao_mudar_zoom: Callable[[str | float], Any] | None = None,
                 ao_marcar_trecho: Callable[[int, tuple], str | None] | None = None,
                 ao_reler_trecho: Callable[[], Any] | None = None, **kw: Any):
        super().__init__(master, **kw)
        self.pdf = pdf
        self.dpis = dict(dpis or {})
        self.ao_clicar = ao_clicar
        self.ao_mudar_zoom = ao_mudar_zoom
        self.ao_marcar_trecho = ao_marcar_trecho
        self.ao_reler_trecho = ao_reler_trecho
        #: O trecho marcado com o arrasto, em pontos da página à vista (ED-30).
        self.trecho: tuple[float, float, float, float] | None = None
        self._inicio_do_arrasto: tuple[float, float] | None = None
        self._arrastando = False
        self.ajuste: str | float = co.ajuste_do_zoom(ajuste)
        self.pagina: int | None = None
        self.aviso = "O bloco sob o cursor não veio do PDF."
        self.caixa: tuple | None = None
        self.suspeitas: list[tuple] = []
        self.escala = 1.0
        self._doc: Any = None
        self._imagem: tk.PhotoImage | None = None
        self._desenhada: tuple | None = None       # (página, largura, altura, ajuste) da imagem atual
        self._dx = 0.0                               # a página mais estreita que o painel fica no meio
        #: Depois de um zoom, o ponto do PDF que fica sob (x, y) do canvas até o próximo bloco.
        self._ancora: tuple[float, float, float, float] | None = None
        barra = ttk.Frame(self)
        barra.pack(side="top", fill="x")
        self.botoes: dict[str, ttk.Button] = {}
        for nome, texto, comando in (("pagina", "Página", lambda: self.ajustar("pagina")),
                                     ("largura", "Largura", lambda: self.ajustar("largura")),
                                     ("mais", "+", lambda: self.ampliar(co.PASSO_DO_ZOOM))):
            self.botoes[nome] = ttk.Button(barra, text=texto, command=comando, style="Toolbutton", takefocus=0)
            self.botoes[nome].pack(side="right", padx=(0, 2))
        self.percentual = ttk.Label(barra, text="", width=6, anchor="center")
        self.percentual.pack(side="right")
        self.botoes["menos"] = ttk.Button(barra, text="−", style="Toolbutton", takefocus=0,
                                          command=lambda: self.ampliar(1 / co.PASSO_DO_ZOOM))
        self.botoes["menos"].pack(side="right")
        self.rotulo = ttk.Label(barra, text=f"Original — {os.path.basename(pdf)}", anchor="w", padding=(6, 2))
        self.rotulo.pack(side="left", fill="x", expand=True)
        self.rodape = ttk.Label(self, text="", anchor="w", padding=(6, 2), foreground="#555555")
        self.rodape.pack(side="bottom", fill="x")
        self.barra_do_trecho = ttk.Frame(self)
        self.rotulo_do_trecho = ttk.Label(self.barra_do_trecho, text="", anchor="w", padding=(6, 2))
        self.botoes["tirar_trecho"] = ttk.Button(self.barra_do_trecho, text="×", width=2, style="Toolbutton",
                                                 takefocus=0, command=self.limpar_trecho)
        self.botoes["tirar_trecho"].pack(side="right")
        self.botoes["reler_trecho"] = ttk.Button(self.barra_do_trecho, text="Reler o trecho…", takefocus=0,
                                                 command=self._pedir_releitura)
        self.botoes["reler_trecho"].pack(side="right", padx=2)
        self.rotulo_do_trecho.pack(side="left", fill="x", expand=True)
        corpo = ttk.Frame(self)
        corpo.pack(fill="both", expand=True)
        self.rolagem = ttk.Scrollbar(corpo, orient="vertical", command=lambda *a: self._rolar("y", *a))
        self.rolagem.pack(side="right", fill="y")
        self.rolagem_x = ttk.Scrollbar(corpo, orient="horizontal", command=lambda *a: self._rolar("x", *a))
        self.canvas = tk.Canvas(corpo, background="#808080", highlightthickness=0, takefocus=1,
                                yscrollcommand=self.rolagem.set, xscrollcommand=self.rolagem_x.set,
                                yscrollincrement=1, xscrollincrement=1)
        self.canvas.pack(side="left", fill="both", expand=True)
        # O painel ganha o tamanho final depois do primeiro desenho: a caixa volta para a vista
        # (ou, depois de um zoom, o ponto do mouse fica onde estava).
        self.canvas.bind("<Configure>", lambda e: self._redesenhar(rolar=True), add="+")
        self.canvas.bind("<ButtonPress-1>", self._apertou, add="+")
        self.canvas.bind("<B1-Motion>", self._arrastou, add="+")
        self.canvas.bind("<ButtonRelease-1>", self._soltou, add="+")
        self.canvas.bind("<Escape>", lambda e: self._quebra(self.limpar_trecho()), add="+")
        self.canvas.bind("<MouseWheel>", lambda e: self._roda("y", e), add="+")
        self.canvas.bind("<Shift-MouseWheel>", lambda e: self._roda("x", e), add="+")
        self.canvas.bind("<Control-MouseWheel>", self._roda_com_control, add="+")
        self.canvas.bind("<ButtonPress-2>", lambda e: (self._soltar_ancora(), self.canvas.scan_mark(e.x, e.y)),
                         add="+")
        self.canvas.bind("<B2-Motion>", lambda e: self.canvas.scan_dragto(e.x, e.y, gain=1), add="+")
        mais, menos = (lambda e: self._quebra(self.ampliar(co.PASSO_DO_ZOOM)),
                       lambda e: self._quebra(self.ampliar(1 / co.PASSO_DO_ZOOM)))
        for sequencia in ("<plus>", "<KP_Add>", "<Control-plus>", "<Control-equal>", "<Control-KP_Add>"):
            self.canvas.bind(sequencia, mais, add="+")
        for sequencia in ("<minus>", "<KP_Subtract>", "<Control-minus>", "<Control-KP_Subtract>"):
            self.canvas.bind(sequencia, menos, add="+")
        self.canvas.bind("<Control-Key-0>", lambda e: self._quebra(self.ajustar("largura")), add="+")
        self._mostrar_percentual()

    # -- zoom (ED-28) ---------------------------------------------------------------

    @staticmethod
    def _quebra(_valor: Any = None) -> str:
        return "break"

    def _pontos_por_pixel(self) -> float:
        """Pixels de tela por ponto tipográfico (o "100 %" do tamanho real)."""
        try:
            return float(self.tk.call("tk", "scaling")) or 1.0
        except (tk.TclError, ValueError):
            return 1.0

    def _mostrar_percentual(self) -> None:
        if self._desenhada is None:
            texto = {"largura": "Largura", "pagina": "Página"}.get(self.ajuste, "")   # type: ignore[arg-type]
            texto = texto or f"{float(self.ajuste) * 100:.0f} %"
        else:
            texto = f"{self.escala / self._pontos_por_pixel() * 100:.0f} %"
        self.percentual.configure(text=texto)
        for nome in ("largura", "pagina"):
            self.botoes[nome].state(["pressed"] if self.ajuste == nome else ["!pressed"])

    def _escala_da_largura(self) -> float:
        if self._doc is None or self.pagina is None:
            return 1.0
        return self._largura() / max(1.0, float(self._doc[self.pagina].rect.width))

    def ajustar(self, ajuste: Any, x: float | None = None, y: float | None = None) -> str | float:
        """O ajuste novo ("largura", "pagina" ou vezes a largura), com o ponto (x, y) do canvas parado."""
        novo = co.ajuste_do_zoom(ajuste)
        if x is None or y is None:
            x, y = self.canvas.winfo_width() / 2, self.canvas.winfo_height() / 2
        if self.pagina is not None and self._desenhada is not None:
            self._ancora = (*self.ponto_em_pontos(self.canvas.canvasx(x), self.canvas.canvasy(y)), x, y)
        mudou = novo != self.ajuste
        self.ajuste = novo
        if self.pagina is not None:
            self._redesenhar(rolar=False)
        self._mostrar_percentual()
        if mudou and self.ao_mudar_zoom is not None:
            self.ao_mudar_zoom(novo)
        return novo

    def ampliar(self, fator: float, x: float | None = None, y: float | None = None) -> str | float:
        """O zoom atual vezes `fator` (o `+` é `PASSO_DO_ZOOM`, o `−` o inverso)."""
        if self._desenhada is not None:
            atual = self.escala / self._escala_da_largura()
        else:
            atual = self.ajuste if isinstance(self.ajuste, float) else 1.0
        return self.ajustar(atual * fator, x, y)

    def _roda_com_control(self, evento: Any) -> str:
        fator = co.PASSO_DO_ZOOM if getattr(evento, "delta", 0) > 0 else 1 / co.PASSO_DO_ZOOM
        self.ampliar(fator, evento.x, evento.y)
        return "break"

    def _roda(self, eixo: str, evento: Any) -> str:
        self._rolar(eixo, "scroll", -int(evento.delta / 120) * 3, "units")
        return "break"

    def _rolar(self, eixo: str, *argumentos: Any) -> None:
        self._soltar_ancora()
        if len(argumentos) == 3 and argumentos[0] == "scroll" and argumentos[2] == "units":
            # o incremento do canvas é 1 px (com 20, o Tk arredondava o zoom ancorado a 20 px):
            # a roda e a seta da barra andam 20 px por unidade, como antes
            argumentos = ("scroll", int(argumentos[1]) * PASSO_DA_ROLAGEM, "units")
        (self.canvas.xview if eixo == "x" else self.canvas.yview)(*argumentos)

    def _soltar_ancora(self) -> None:
        self._ancora = None

    def _aplicar_ancora(self) -> None:
        px, py, x, y = self._ancora  # type: ignore[misc]
        largura_total, altura_total = self._tamanho_da_regiao()
        self.canvas.xview_moveto(max(0.0, px * self.escala + self._dx - x) / largura_total)
        self.canvas.yview_moveto(max(0.0, py * self.escala - y) / altura_total)

    def _tamanho_da_regiao(self) -> tuple[float, float]:
        regiao = [float(v) for v in str(self.canvas.cget("scrollregion") or "0 0 0 0").split()] or [0, 0, 0, 0]
        return max(1.0, regiao[2]), max(1.0, regiao[3])

    def _barra_de_lado(self, precisa: bool) -> None:
        """A rolagem horizontal só aparece quando a página passa da largura do painel."""
        if precisa and not self.rolagem_x.winfo_manager():
            self.rolagem_x.pack(side="bottom", fill="x", before=self.canvas)
        elif not precisa and self.rolagem_x.winfo_manager():
            self.rolagem_x.pack_forget()
            self.canvas.xview_moveto(0.0)

    # -- mostrar --------------------------------------------------------------------

    def dpi(self, pagina: int | None = None) -> int:
        return int(self.dpis.get(self.pagina if pagina is None else pagina) or co.DPI_PADRAO)

    def mostrar(self, pagina: int | None, caixa: tuple | None = None, suspeitas: list[tuple] | None = None,
                texto: str = "", aviso: str = "O bloco sob o cursor não veio do PDF.") -> None:
        """A página (ou o `aviso`, sem página), com a caixa do bloco e as suspeitas dela."""
        if pagina != self.pagina:
            self._tirar_trecho()                     # o trecho era da página de antes
        self.pagina, self.caixa, self.suspeitas = pagina, caixa, list(suspeitas or [])
        self.aviso = aviso
        self._ancora = None                          # o bloco mudou: a vista vai à caixa dele
        self.rodape.configure(text=texto)
        self._redesenhar(rolar=True)

    def _largura(self) -> int:
        largura = self.canvas.winfo_width()
        return largura if largura > 1 else int(self.canvas.cget("width") or 360)

    def _altura(self) -> int:
        altura = self.canvas.winfo_height()
        return altura if altura > 1 else int(self.canvas.cget("height") or 480)

    def _redesenhar(self, rolar: bool) -> None:
        if self.pagina is None:
            self.canvas.delete("all")
            self._desenhada = None
            self._dx = 0.0
            self._barra_de_lado(False)
            # a rolagem da página de antes ficava, e o aviso (no topo) caía fora da vista: só o cinza
            self.canvas.configure(scrollregion=(0, 0, 0, 0))
            self.canvas.yview_moveto(0.0)
            self.rotulo.configure(text=f"Original — {os.path.basename(self.pdf)}")
            self.canvas.create_text(12, 12, anchor="nw", width=max(120, self._largura() - 24), fill="#ffffff",
                                    text=self.aviso, tags=("aviso",))
            self._mostrar_percentual()
            return
        largura = self._largura()
        # a altura do painel só muda a imagem no ajuste "página inteira"
        chave = (self.pagina, largura, self._altura() if self.ajuste == "pagina" else 0, self.ajuste)
        nova = self._desenhada is None or self._desenhada[0] != self.pagina
        if self._desenhada != chave:
            if not self._desenhar_pagina(chave):
                return
        if nova and not self.caixa and self._ancora is None:
            self.canvas.xview_moveto(0.0)            # página nova sem caixa (a marca de página): do topo
            self.canvas.yview_moveto(0.0)
        self.canvas.delete("caixa")
        alvo = None
        for caixa in self.suspeitas:
            self._contorno(caixa, COR_DA_SUSPEITA, (4, 3))
        if self.caixa:
            alvo = self._contorno(self.caixa, COR_DO_BLOCO, None, largura_da_linha=3)
        self._desenhar_trecho()
        if self._ancora is not None:
            self._aplicar_ancora()
        elif rolar and alvo is not None:
            self._caixa_na_vista(*alvo)

    def _caixa_na_vista(self, x0: float, y0: float, x1: float, y1: float) -> None:
        """A caixa do bloco fora da vista volta a ela: em cima, a um quarto da altura; de lado, pela margem dela."""
        largura_total, altura_total = self._tamanho_da_regiao()
        visivel_topo = self.canvas.canvasy(0)
        if y0 < visivel_topo or y1 > visivel_topo + self.canvas.winfo_height():
            self.canvas.yview_moveto(max(0.0, y0 - self.canvas.winfo_height() / 4) / altura_total)
        visivel_esquerda = self.canvas.canvasx(0)
        if x0 < visivel_esquerda or x0 > visivel_esquerda + self.canvas.winfo_width() - 40:
            self.canvas.xview_moveto(max(0.0, x0 - 12) / largura_total)

    def _desenhar_pagina(self, chave: tuple) -> bool:
        import fitz

        try:
            if self._doc is None:
                self._doc = fitz.open(self.pdf)
            pag = self._doc[self.pagina]
        except Exception as erro:      # noqa: BLE001 — PDF sumiu, página fora
            self.canvas.delete("all")
            self.canvas.create_text(12, 12, anchor="nw", fill="#ffffff", text=f"Página indisponível: {erro}")
            return False
        largura = chave[1]
        self.escala = co.escala_da_pagina(self.ajuste, largura, self._altura(), pag.rect.width, pag.rect.height)
        pix = pag.get_pixmap(matrix=fitz.Matrix(self.escala, self.escala), alpha=False)
        self._imagem = tk.PhotoImage(master=self.canvas, data=pix.tobytes("ppm"), format="PPM")
        # a página mais estreita que o painel ("Página", zoom abaixo da largura) fica no meio
        self._dx = float(max(0, (largura - pix.width) // 2))
        self.canvas.delete("all")
        self.canvas.create_image(self._dx, 0, image=self._imagem, anchor="nw", tags=("pagina",))
        self.canvas.configure(scrollregion=(0, 0, max(largura, pix.width), pix.height))
        self.rotulo.configure(text=f"Original — {os.path.basename(self.pdf)}, página {self.pagina + 1} "
                                   f"de {len(self._doc)}")
        self._desenhada = chave
        self._mostrar_percentual()
        self._barra_de_lado(pix.width > largura + 1)
        return True

    def _contorno(self, caixa: tuple, cor: str, traco: tuple | None,
                  largura_da_linha: int = 2) -> tuple[float, float, float, float]:
        x0, y0, x1, y1 = (v * self.escala for v in co.caixa_em_pontos(caixa, self.dpi()))
        x0, x1 = x0 + self._dx, x1 + self._dx
        opcoes: dict[str, Any] = {"outline": cor, "width": largura_da_linha, "tags": ("caixa",)}
        if traco:
            opcoes["dash"] = traco
        else:
            # A caixa do leitor costuma ir de margem a margem: o contorno some nas bordas do painel,
            # e é a trama que mostra a faixa do bloco.
            opcoes.update(fill=cor, stipple="gray12")
        self.canvas.create_rectangle(x0 - 2, y0 - 2, x1 + 2, y1 + 2, **opcoes)
        return x0, y0, x1, y1

    def ponto_em_pontos(self, x: float, y: float) -> tuple[float, float]:
        """Um ponto do canvas (coordenadas do canvas) em pontos do PDF."""
        return (x - self._dx) / self.escala, y / self.escala

    # -- o clique e o trecho (ED-30) ----------------------------------------------------

    def _apertou(self, evento: Any) -> None:
        self.canvas.focus_set()
        self._inicio_do_arrasto = (self.canvas.canvasx(evento.x), self.canvas.canvasy(evento.y))
        self._arrastando = False

    def _arrastou(self, evento: Any) -> None:
        inicio = self._inicio_do_arrasto
        if inicio is None or self.pagina is None:
            return
        x, y = self.canvas.canvasx(evento.x), self.canvas.canvasy(evento.y)
        if not self._arrastando and max(abs(x - inicio[0]), abs(y - inicio[1])) < ARRASTO_MINIMO_PX:
            return
        self._arrastando = True
        self.canvas.delete("arrasto")
        self.canvas.create_rectangle(inicio[0], inicio[1], x, y, outline=COR_DO_TRECHO, width=2, dash=(6, 3),
                                     tags=("arrasto",))

    def _soltou(self, evento: Any) -> None:
        """Soltar depois de arrastar marca o trecho; sem arrasto, é o clique (o bloco daquele ponto)."""
        inicio, self._inicio_do_arrasto = self._inicio_do_arrasto, None
        self.canvas.delete("arrasto")
        if inicio is None or self.pagina is None:
            return
        x, y = self.canvas.canvasx(evento.x), self.canvas.canvasy(evento.y)
        if self._arrastando:
            self._arrastando = False
            (x0, y0), (x1, y1) = self.ponto_em_pontos(*inicio), self.ponto_em_pontos(x, y)
            self.marcar_trecho((x0, y0, x1, y1))
            return
        if self.ao_clicar is not None:
            self.ao_clicar(self.pagina, *self.ponto_em_pontos(x, y))

    def marcar_trecho(self, regiao: tuple) -> tuple[float, float, float, float] | None:
        """O trecho (pontos, em qualquer ordem dos cantos) na página à vista; pequeno demais, nenhum."""
        if self.pagina is None:
            return None
        x0, x1 = sorted((float(regiao[0]), float(regiao[2])))
        y0, y1 = sorted((float(regiao[1]), float(regiao[3])))
        if min(x1 - x0, y1 - y0) < co.LADO_MINIMO_DO_TRECHO:
            self.limpar_trecho()
            return None
        self.trecho = (x0, y0, x1, y1)
        self._desenhar_trecho()
        texto = self.ao_marcar_trecho(self.pagina, self.trecho) if self.ao_marcar_trecho is not None else None
        self.rotulo_do_trecho.configure(text=texto or f"Trecho marcado na página {self.pagina + 1}.")
        if not self.barra_do_trecho.winfo_manager():
            self.barra_do_trecho.pack(side="bottom", fill="x", after=self.rodape)
        return self.trecho

    def limpar_trecho(self) -> None:
        self._tirar_trecho()
        self.canvas.delete("trecho")

    def _tirar_trecho(self) -> None:
        self.trecho = None
        if self.barra_do_trecho.winfo_manager():
            self.barra_do_trecho.pack_forget()

    def _desenhar_trecho(self) -> None:
        self.canvas.delete("trecho")
        if self.trecho is None or self._desenhada is None:
            return
        x0, y0, x1, y1 = (v * self.escala for v in self.trecho)
        self.canvas.create_rectangle(x0 + self._dx, y0, x1 + self._dx, y1, outline=COR_DO_TRECHO, width=2,
                                     dash=(6, 3), tags=("trecho",))

    def _pedir_releitura(self) -> None:
        if self.ao_reler_trecho is not None:
            self.ao_reler_trecho()

    def destroy(self) -> None:
        if self._doc is not None:
            try:
                self._doc.close()
            except (ValueError, RuntimeError) as erro:      # o PyMuPDF, no documento já fechado
                log.debug("o PDF não fechou: %s", erro)
            self._doc = None
        super().destroy()


class Original:
    """
    Os comandos da ED-18 na janela, e a aba "Página do PDF" da coluna da direita (ED-27).

    A coluna da direita é um caderno de duas abas: "Página do PDF" (um `PainelOriginal`
    só, que segue o cursor da aba ativa, no texto e no código) e "Propriedades" (os painéis
    Propriedades e Xadrez, como antes). `ligado` é a escolha do usuário — a aba da página à
    frente —, e vale de um livro para o outro (vai no layout); a aba só aparece quando o livro
    veio de um PDF. Fora da vista Texto, a aba Propriedades fica desabilitada e a coluna só
    aparece com a página ligada: a página serve também ao código.

    Na vista Código (sem a prévia), quem manda é `no_codigo` (ED-29), ligado de saída: a página
    aparece sem o `F9`, e o `F9` ali a tira e a põe de volta sem mexer na escolha do texto.
    """

    def __init__(self, janela: Any):
        self.j = janela
        self._agendado: str | None = None
        #: A aba da página à frente na coluna da direita (a escolha do usuário; F9 alterna).
        self.ligado = False
        #: A página na vista Código (ED-29): de saída, sim; o F9 nessa vista alterna. Vai no layout.
        self.no_codigo = True
        self.painel: PainelOriginal | None = None
        #: O zoom da página (ED-28): "largura", "pagina" ou vezes a largura; vai no layout.
        self.zoom: str | float = "largura"
        self._chave_do_painel: tuple[int, str] | None = None
        self._ajustando = False
        self.comandos = {"painel_original": self.alternar, "proxima_suspeita": lambda: self.suspeita(1),
                         "suspeita_anterior": lambda: self.suspeita(-1), "reler_do_pdf": self.reler,
                         "reler_trecho": self.reler_trecho}
        janela.coluna_direita.bind("<<NotebookTabChanged>>", self._aba_da_coluna_mudou, add="+")

    # -- o painel ---------------------------------------------------------------------

    def pdf_do_projeto(self) -> str:
        """O caminho do PDF de onde o livro aberto veio ("" sem livro ou sem PDF)."""
        projeto = self.j.projeto
        if projeto is None:
            return ""
        return co.pdf_do_livro(projeto.livro, getattr(projeto, "documento_editorial", None))

    def _pdf(self) -> str:
        self.j._exigir_projeto()
        pdf = self.pdf_do_projeto()
        if not pdf:
            raise ValueError("este livro não veio de um PDF (Arquivo → Abrir PDF… lê as páginas de um)")
        if not os.path.isfile(pdf):
            raise ValueError(f"o PDF de onde o livro veio não está mais lá: {pdf}")
        return pdf

    def disponivel(self) -> bool:
        """O livro aberto veio de um PDF, e o PDF está lá: a aba da página existe."""
        return co.existe(self.pdf_do_projeto())

    def vista_de_codigo(self) -> bool:
        """A aba ativa é um capítulo na vista Código (sem a prévia): a página vale por `no_codigo`."""
        j = self.j
        if getattr(j, "abas", None) is None:
            return False
        aba = j.aba_ativa()
        return (aba is not None and aba.tipo == "capitulo" and aba.modo == "codigo"
                and aba.dados.get("previa") is None)

    def a_vista(self) -> bool:
        """A página está na tela: o usuário a quer nesta vista e o livro tem PDF."""
        quer = self.no_codigo if self.vista_de_codigo() else self.ligado
        return quer and self.disponivel()

    def garantir_painel(self) -> PainelOriginal:
        """O painel da aba, (re)feito quando o livro ou o PDF mudam."""
        j = self.j
        pdf = self.pdf_do_projeto()
        chave = (id(j.projeto), pdf)
        if self.painel is not None and self._chave_do_painel == chave and self.painel.winfo_exists():
            return self.painel
        self.descartar_painel()
        dpis = co.dpis_do_documento(getattr(j.projeto, "documento_editorial", None))
        self.painel = PainelOriginal(j.quadro_pagina, pdf, dpis, ao_clicar=self._clicou, ajuste=self.zoom,
                                     ao_mudar_zoom=self._zoom_mudou, ao_marcar_trecho=self._marcou_trecho,
                                     ao_reler_trecho=lambda: j.executar("reler_trecho"))
        self.painel.pack(fill="both", expand=True)
        self._chave_do_painel = chave
        return self.painel

    def _zoom_mudou(self, ajuste: str | float) -> None:
        self.zoom = ajuste
        self.j._gravar_layout()

    def descartar_painel(self) -> None:
        """O livro fechou: o painel sai (e o PDF que ele tinha aberto fecha)."""
        if self.painel is not None:
            try:
                self.painel.destroy()
            except tk.TclError:
                pass
        self.painel = None
        self._chave_do_painel = None

    def ajustar_coluna(self, propriedades_na_vista: bool) -> None:
        """
        As duas abas da coluna da direita conforme o livro, a vista e a escolha: a da página
        só com PDF; a das Propriedades desabilitada fora da vista Texto (ou sem os seus
        painéis); à frente, a que o usuário escolheu.
        """
        j = self.j
        caderno, pagina, propriedades = j.coluna_direita, j.quadro_pagina, j.direita
        self._ajustando = True
        try:
            caderno.tab(propriedades, state="normal" if propriedades_na_vista else "disabled")
            if self.disponivel():
                caderno.add(pagina)                       # repõe a aba escondida no lugar dela
            else:
                caderno.hide(pagina)
            if self.a_vista():
                if caderno.select() != str(pagina):
                    caderno.select(pagina)
                self.garantir_painel()
            elif propriedades_na_vista and caderno.select() != str(propriedades):
                caderno.select(propriedades)
        finally:
            self._ajustando = False

    def _aba_da_coluna_mudou(self, _evento: Any = None) -> None:
        """O clique numa aba da coluna: a escolha muda só quando as duas abas eram escolhíveis."""
        j = self.j
        if self._ajustando or not self.disponivel():
            return
        caderno = j.coluna_direita
        if str(caderno.tab(j.direita, "state")) == "disabled":
            return
        ligado = caderno.select() == str(j.quadro_pagina)
        if ligado == self.ligado:
            return
        self.ligado = ligado
        if ligado:
            self.reabrir(j.aba_ativa())
        j._gravar_layout()

    def mostrar_propriedades(self) -> None:
        """As Propriedades à frente (Alt+Enter, Exibir → Propriedades, F6)."""
        if self.ligado:
            self.ligado = False
            self.j.atualizar()
            self.j._gravar_layout()

    def alternar(self, ligar: bool | None = None, aba: Any = None) -> Any:
        """`F9`: a página do PDF à frente na coluna da direita, ou de volta às Propriedades."""
        j = self.j
        codigo = self.vista_de_codigo()
        if ligar is None:
            ligar = not self.a_vista()
        if not ligar:
            if codigo:
                self.no_codigo = False
            else:
                self.ligado = False
            j.status("Página do PDF fechada" + (" na vista Código (F9 a traz de volta)." if codigo else "."))
            j.atualizar()
            j._gravar_layout()
            return None
        self._pdf()
        if codigo:
            self.no_codigo = True
        else:
            self.ligado = True
        j.atualizar()
        painel = self.garantir_painel()
        self.reabrir(aba or j.aba_ativa())
        j.status("Página do PDF na coluna da direita (F9 volta às Propriedades; F4 vai à próxima suspeita).")
        j._gravar_layout()
        return painel

    def _ligar_cursor(self, aba: Any) -> None:
        widget = aba.widget
        if widget is not None and not getattr(widget, "_segue_original", False):
            widget.texto.bind("<<CursorMoveu>>", lambda e: self._agendar(aba), add="+")
            widget._segue_original = True

    def reabrir(self, aba: Any) -> None:
        """Depois da troca de modo, ou ao ficar ativa: a página segue o cursor da aba, se está à vista."""
        if not self.a_vista():
            return
        if aba is not None and aba.widget is not None and aba.tipo == "capitulo":
            self._ligar_cursor(aba)
        self.seguir(aba)

    def _agendar(self, aba: Any) -> None:
        if self._agendado is not None:
            try:
                self.j.after_cancel(self._agendado)
            except tk.TclError:
                pass
        if self.a_vista():
            self._agendado = self.j.after(ATRASO_MS, lambda: self.seguir(aba))
        else:
            self._agendado = None

    def origem_no_cursor(self, aba: Any, vizinha: bool = False) -> tuple[Any, Any]:
        """
        `(origem, bloco)` do cursor da aba: no texto, o bloco do modelo; no código, a tag da linha.
        Com `vizinha` (a página que se mostra, ED-27), o bloco sem origem — a marca de página, o
        texto escrito à mão — fica com a página do vizinho, sem caixa, como no código.
        """
        from ui.editor.codigo import EditorDeCodigo

        widget = aba.widget
        if isinstance(widget, EditorDeCodigo):
            return co.origem_na_linha(widget.texto_todo(), widget.posicao[0], vizinha=vizinha), None
        bloco_id = widget.bloco_atual() if widget is not None else None
        projeto = self.j._exigir_projeto()
        cap = projeto.livro.capitulo(aba.arquivo)
        if cap is None or bloco_id is None:
            return None, None
        from core.editor import modelo

        blocos = modelo.blocos_do_capitulo(cap)
        indice = next((k for k, b in enumerate(blocos) if b.id == bloco_id), None)
        if indice is None:                      # o bloco é novo: o modelo ainda não o tem
            blocos = widget.sincronizar().blocos
            indice = next((k for k, b in enumerate(blocos) if b.id == bloco_id), None)
        if indice is None:
            return None, None
        bloco = blocos[indice]
        origem = getattr(bloco, "origem", None)
        if origem is None and vizinha:
            return co.origem_vizinha(blocos, indice), None
        return origem, bloco

    def seguir(self, aba: Any = None) -> None:
        """A página e a caixa do bloco sob o cursor da aba ativa (a agendada que deixou de ser ativa não conta)."""
        self._agendado = None
        if not self.a_vista():
            return
        ativa = self.j.aba_ativa()
        if aba is not None and aba is not ativa:
            return
        aba = ativa
        painel = self.garantir_painel()
        if aba is None or aba.tipo != "capitulo" or aba.widget is None:
            painel.mostrar(None, aviso="Abra um capítulo: a página segue o cursor dele.")
            return
        origem, bloco = self.origem_no_cursor(aba, vizinha=True)
        if origem is None:
            painel.mostrar(None)
            return
        livro = self.j._exigir_projeto().livro
        suspeitas = [b.origem.caixa for _a, b in co.blocos_da_pagina(livro, origem.pagina)
                     if b.origem.caixa and b.extras.get("data-suspeito")
                     and (origem.caixa is None or b.origem.bloco_id != origem.bloco_id)]
        texto = ""
        if bloco is not None and bloco.extras.get("data-suspeito"):
            motivos, _leituras = self.j.descrever_suspeita(bloco)
            texto = "Suspeito: " + "; ".join(motivos[:2])
        painel.mostrar(origem.pagina, origem.caixa, suspeitas, texto)

    # -- ir ao bloco ------------------------------------------------------------------

    def ir_ao_bloco(self, arquivo: str, bloco: Any) -> None:
        """Abre o capítulo (na vista que a aba já tem) e põe o cursor no bloco."""
        from ui.editor.codigo import EditorDeCodigo

        j = self.j
        aba = j.abrir_capitulo(arquivo)
        self.reabrir(aba)
        widget = aba.widget
        if isinstance(widget, EditorDeCodigo):
            origem = getattr(bloco, "origem", None)
            alvo = f'data-origem-bloco="{origem.bloco_id}"' if origem is not None else f'id="{bloco.id}"'
            indice = widget.texto.search(alvo, "1.0")
            if indice:
                widget.ir_para(int(indice.split(".")[0]))
        else:
            widget.ir_para(bloco.id, 0)
        widget.foco()
        self.seguir(aba)

    def _clicou(self, pagina: int, x: float, y: float) -> None:
        painel = self.painel
        livro = self.j._exigir_projeto().livro
        achado = co.bloco_no_ponto(livro, pagina, x, y, painel.dpi(pagina) if painel is not None else co.DPI_PADRAO)
        if achado is None:
            self.j.status("Nenhum bloco do livro veio deste ponto da página.")
            return
        self.ir_ao_bloco(*achado)

    def suspeita(self, sentido: int = 1) -> tuple[str, str] | None:
        """`F4` / `Shift+F4`: a suspeita seguinte ou a anterior, dando a volta no livro."""
        j = self.j
        projeto = j._exigir_projeto()
        j._sincronizar_tudo()
        aba = j.aba_ativa()
        arquivo = aba.arquivo if aba is not None else ""
        bloco_id = None
        if aba is not None and aba.tipo == "capitulo" and aba.modo == "texto":
            bloco_id = aba.widget.bloco_atual()
        elif aba is not None and aba.tipo == "capitulo":
            origem, _ = self.origem_no_cursor(aba)
            cap = projeto.livro.capitulo(arquivo)
            if origem is not None and cap is not None:
                bloco_id = next((b.id for b in co.blocos_com_origem(cap) if b.origem.bloco_id == origem.bloco_id),
                                None)
        alvo = co.vizinha_suspeita(projeto.livro, arquivo, bloco_id, sentido)
        if alvo is None:
            j.status("Nenhum bloco suspeito no livro.")
            return None
        cap = projeto.livro.capitulo(alvo[0])
        from core.editor import modelo

        bloco = next(b for b in modelo.blocos_do_capitulo(cap) if b.id == alvo[1])
        self.ir_ao_bloco(alvo[0], bloco)
        total = len(co.suspeitos(projeto.livro))
        j.status(f"Suspeita {co.suspeitos(projeto.livro).index(alvo) + 1} de {total} ({alvo[0]}).")
        return alvo

    # -- reler ------------------------------------------------------------------------

    def reler(self, camada: str | None = None, confirmar: bool = True) -> Any:
        """Ferramentas → Reler a página do PDF…: a página do bloco sob o cursor, lida de novo."""
        j = self.j
        aba = j.aba_ativa()
        if aba is None or aba.tipo != "capitulo":
            raise ValueError("ponha o cursor num bloco que veio do PDF")
        origem, _bloco = self.origem_no_cursor(aba)
        if origem is None:
            raise ValueError("o bloco sob o cursor não veio do PDF: não há o que reler")
        pdf = self._pdf()
        if camada is None:
            rotulos = [r for r, _v in ap.LEITURAS]
            indice = j.caixas.escolher(f"Reler a página {origem.pagina + 1} do PDF", "Como ler:", rotulos, "Reler")
            if indice is None:
                return None
            camada = ap.LEITURAS[indice][1]
        prefs = j._preferencia("abrir_pdf", {}) or {}
        pasta = tempfile.mkdtemp(prefix="pbe-reler-")
        pedido = ap.Pedido(pdf=pdf, paginas=[origem.pagina + 1], idioma=str(prefs.get("idioma") or "en"),
                           camada=camada, dividir="pagina", motor_de_estrutura="desligado",
                           saida=os.path.join(pasta, f"pagina-{origem.pagina + 1}.json"))
        pagina = origem.pagina
        return j.leitura_de_pdf.iniciar(pedido, ao_fim=lambda json_: self._trocar(pagina, json_, confirmar))

    # -- reler só o trecho marcado (ED-30) ---------------------------------------------

    def _marcou_trecho(self, pagina: int, trecho: tuple) -> str:
        livro = self.j._exigir_projeto().livro
        dpi = self.painel.dpi(pagina) if self.painel is not None else co.DPI_PADRAO
        dentro = [b for _a, b in co.blocos_no_trecho(livro, pagina, trecho, dpi)]
        if dentro:
            from core.editor import modelo

            inicios = "; ".join(f"«{_inicio(modelo.texto_de(b))}»" for b in dentro[:2])
            texto = f"Trecho da página {pagina + 1}: {len(dentro)} bloco(s) na área — {inicios}"
            texto += "…" if len(dentro) > 2 else ""
        else:
            texto = f"Trecho da página {pagina + 1}, sem bloco dentro: o relido entra na ordem da página."
        self.j.status(texto + " \"Reler o trecho…\" troca o bloco cujo texto volta na releitura; Esc tira a marca.")
        return texto

    def _page_id(self, pagina: int) -> str:
        """O `page_id` da página do PDF: o dos blocos dela, o do documento editorial, ou um no formato dele."""
        livro = self.j._exigir_projeto().livro
        for _arquivo, bloco in co.blocos_da_pagina(livro, pagina):
            return bloco.origem.page_id
        documento = getattr(self.j.projeto, "documento_editorial", None)
        for pagina_do_doc in getattr(documento, "pages", ()) or ():
            if int(getattr(pagina_do_doc, "page_index", -1)) == pagina and getattr(pagina_do_doc, "page_id", ""):
                return str(pagina_do_doc.page_id)
        nome = os.path.splitext(os.path.basename(self.pdf_do_projeto()))[0] or "pdf"
        return f"{nome}-p{pagina + 1:04d}"

    def reler_trecho(self, camada: str | None = None, confirmar: bool = True) -> Any:
        """Ferramentas → Reler o trecho marcado do PDF…: só os blocos do retângulo, lidos de novo."""
        j = self.j
        painel = self.painel
        if painel is None or painel.trecho is None or painel.pagina is None or not self.a_vista():
            raise ValueError("marque o trecho arrastando o mouse sobre a página do PDF (F9 mostra a página)")
        pdf = self._pdf()
        pagina, trecho = painel.pagina, painel.trecho
        if camada is None:
            rotulos = [r for r, _v in ap.LEITURAS]
            indice = j.caixas.escolher(f"Reler o trecho da página {pagina + 1}", "Como ler:", rotulos, "Reler")
            if indice is None:
                return None
            camada = ap.LEITURAS[indice][1]
        prefs = j._preferencia("abrir_pdf", {}) or {}
        pasta = tempfile.mkdtemp(prefix="pbe-trecho-")
        recorte = os.path.join(pasta, f"trecho-da-pagina-{pagina + 1}.pdf")
        usado = co.recortar_pagina(pdf, pagina, trecho, recorte)
        # O motor fica desligado: ele veria só o recorte; o editor recalcula sobre o livro dele (M-64).
        pedido = ap.Pedido(pdf=recorte, paginas=[1], idioma=str(prefs.get("idioma") or "en"), camada=camada,
                           dividir="pagina", motor_de_estrutura="desligado", saida=os.path.join(pasta, "trecho.json"))
        dpi, page_id = painel.dpi(pagina), self._page_id(pagina)
        return j.leitura_de_pdf.iniciar(
            pedido, ao_fim=lambda json_: self._trocar_trecho(pagina, page_id, usado, dpi, json_, confirmar))

    def _trocar_trecho(self, pagina: int, page_id: str, trecho: tuple, dpi: int, arquivo_json: str,
                       confirmar: bool) -> Any:
        from core.editor import importar_ir
        from core.editorial_model import EditorialDocument

        j = self.j
        livro = j._exigir_projeto().livro
        documento = EditorialDocument.load_json(arquivo_json)
        novo, _relatorio = importar_ir.de_documento(documento, dividir="pagina")
        dpi_do_recorte = co.dpis_do_documento(documento).get(0) or co.DPI_PADRAO
        novos = co.trazer_do_recorte([b for cap in novo.capitulos for b in cap.blocos], page_id, pagina, trecho,
                                     dpi_do_recorte, dpi)
        if not novos:
            j.status(f"O trecho da página {pagina + 1} não deu nenhum bloco: nada mudou.")
            return None
        from core.editor import modelo

        saem, ficam = co.separar_pelo_texto([b for _a, b in co.blocos_no_trecho(livro, pagina, trecho, dpi)], novos)
        pergunta = (f"Trocar os {len(saem)} bloco(s) do trecho marcado na página {pagina + 1} "
                    f"pelos {len(novos)} relidos?")
        if ficam:
            pergunta += (f"\n\nFicam {len(ficam)} bloco(s) que a caixa do leitor punha no trecho, mas cujo texto não "
                         "volta na releitura (outra coluna, na mesma altura): "
                         + "; ".join(f"«{_inicio(modelo.texto_de(b))}»" for b in ficam[:3]) + ".")
        pergunta += ("\n\nAntes, um ponto de verificação é criado (Arquivo → Ponto de verificação → Restaurar "
                     "desfaz).")
        if confirmar and not j.caixas.pergunta(pergunta, cancelar=False):
            j.status("Releitura do trecho descartada.")
            return None
        self._antes_de_trocar(f"antes de reler um trecho da página {pagina + 1}", novo)
        troca = co.trocar_regiao(livro, pagina, trecho, novos, dpi, saem=saem)
        troca.ficaram = ficam
        j.operacoes._depois(*troca.capitulos, sumario=False)
        j.log.info("Trecho da página %d relido: %d bloco(s) saíram, %d entraram (%s).", pagina + 1, troca.saidos,
                   troca.entrados, ", ".join(troca.capitulos))
        j.status(f"Trecho da página {pagina + 1} relido: {troca.saidos} → {troca.entrados} bloco(s).")
        if self.painel is not None:
            self.painel.limpar_trecho()
        self.seguir()
        return troca

    def _antes_de_trocar(self, rotulo: str, novo: Any) -> None:
        """O ponto de verificação, o texto das abas no livro e as imagens do que foi relido."""
        j = self.j
        livro = j._exigir_projeto().livro
        try:
            j.checkpoint_criar(rotulo)
        except Exception as erro:      # noqa: BLE001 — livro nunca salvo: segue, avisando
            j.log.warning("Sem ponto de verificação antes de reler: %s", erro)
        j._sincronizar_tudo()
        for href, recurso in novo.recursos.items():       # as imagens das figuras e dos diagramas relidos
            if href not in livro.recursos and not (recurso.tipo_mime or "").startswith(("text/", "application/")):
                livro.recursos[href] = recurso

    def _trocar(self, pagina: int, arquivo_json: str, confirmar: bool) -> Any:
        from core.editor import importar_ir
        from core.editorial_model import EditorialDocument

        j = self.j
        projeto = j._exigir_projeto()
        livro = projeto.livro
        novo, _relatorio = importar_ir.de_documento(EditorialDocument.load_json(arquivo_json), dividir="pagina")
        novos = [b for cap in novo.capitulos for b in cap.blocos]
        antes = len(co.blocos_da_pagina(livro, pagina))
        entram = sum(1 for b in novos if b.__class__.__name__ != "MarcaDePagina")
        if confirmar and not j.caixas.pergunta(
                f"Trocar os {antes} bloco(s) da página {pagina + 1} pelos {entram} relidos?\n\n"
                "Antes, um ponto de verificação é criado (Arquivo → Ponto de verificação → Restaurar desfaz).",
                cancelar=False):
            j.status("Releitura descartada.")
            return None
        self._antes_de_trocar(f"antes de reler a página {pagina + 1}", novo)
        troca = co.trocar_pagina(livro, pagina, novos)
        j.operacoes._depois(*troca.capitulos, sumario=False)
        j.log.info("Página %d relida: %d bloco(s) saíram, %d entraram (%s). A ponte com a revisão não cobre os "
                   "blocos relidos.", pagina + 1, troca.saidos, troca.entrados, ", ".join(troca.capitulos))
        j.status(f"Página {pagina + 1} relida: {troca.saidos} → {troca.entrados} bloco(s).")
        self.seguir()
        return troca


def _inicio(texto: str, tamanho: int = 28) -> str:
    texto = " ".join(str(texto or "").split()) or "(sem texto)"
    return texto if len(texto) <= tamanho else texto[:tamanho - 1].rstrip() + "…"


__all__ = ["PainelOriginal", "Original"]
