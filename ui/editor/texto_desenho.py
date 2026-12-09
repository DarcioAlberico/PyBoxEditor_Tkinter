"""
O desenho do `TextoRico`: carregar os blocos e desenhar cada um (parágrafo, título, lista,
citação, tabela, objeto e nota) com as tags e as marcas que o resto do widget lê.

Saiu do `ui/editor/texto_rico.py` na PD-35, como mixin que `TextoRico` herda: o comportamento
e os nomes são os de antes.
"""

from __future__ import annotations

import copy
import tkinter as tk
from typing import TYPE_CHECKING, Any, Sequence

from core.editor import modelo
from core.editor.historico import Historico
from core.editor.modelo import (Bloco, Capitulo, Citacao, Diagrama, Figura, Lista, MarcaDePagina, Nota, Paragrafo,
                                QuebraDePagina, Separador, Tabela, Trecho)
from ui.editor import dump as dump_mod
from ui.editor import tags as T
from ui.editor.dump import ID_DA_FAIXA, FaixaDeNotas
from ui.editor.objetos import ContextoDeObjetos, criar_objeto
from ui.editor.tabela import LIMITE as LIMITE_DE_CELULAS
from ui.editor.tabela import GradeDeTabela
from ui.editor.texto_rico_comum import (ALINHAMENTO_DO_OBJETO, ATRASO_DA_CELULA_MS, ATRIBUTOS_ALTERNAVEIS,
                                        MARCA_DE_INSERCAO, PREFIXOS_DE_APLICAR, PREFIXOS_DE_PARAGRAFO,
                                        SIMBOLO_DA_PAGINA, SIMPLES_DE_PARAGRAFO, TIPOS_DE_OBJETO, _achatar,
                                        _sobrescrito, _valor_de_tag)

if TYPE_CHECKING:
    from ui.editor.texto_rico import TextoRico


class _DesenhoMixin:
    """Os métodos de `TextoRico` deste módulo (a classe os herda)."""

    # ------------------------------------------------------------------
    # Desenho
    # ------------------------------------------------------------------

    def carregar(self, capitulo: Capitulo) -> None:
        """Desenha o capítulo (o modelo é o dono; `texto_cru` é convertido antes); zera o histórico."""
        cap = capitulo
        if cap.texto_cru is not None:
            from core.editor import xhtml
            cap = xhtml.ler(cap.texto_cru, cap.arquivo)
        self._capitulo = cap
        self.arquivo = cap.arquivo
        self.carregar_blocos(cap.blocos, cap.notas)
        self.historico.limpar(self.arquivo)
        self._sujo = False

    def carregar_blocos(self, blocos: Sequence[Bloco], notas: Sequence[Nota] | None = None) -> None:
        """Desenha os blocos e, com `notas`, a faixa de notas depois deles (§8.8)."""
        self._em_carga = True
        try:
            self._limpar_widget()
            self._notas = [copy.deepcopy(n) for n in (notas or [])]
            for bloco in blocos:
                self._desenhar_bloco(bloco, "end-1c")
            if self._notas:
                self._desenhar_faixa()
                for nota in self._notas:
                    self._desenhar_nota(nota)
            self.texto.mark_set("insert", "1.0")
        finally:
            self._em_carga = False
        self._tocados.clear()
        self.calha.redesenhar()
        if self.celula:
            self.ajustar_altura()

    # -- a faixa de notas ---------------------------------------------------

    def _raiz(self) -> "TextoRico":
        """O texto de fora de uma célula (o dono das notas); o próprio widget quando não é célula."""
        raiz = self
        while raiz.dono is not None:
            raiz = raiz.dono
        return raiz

    def _tem_faixa(self) -> bool:
        return ID_DA_FAIXA in self._ordem

    def _desenhar_faixa(self) -> None:
        if not self._tem_faixa():
            self._desenhar_bloco(FaixaDeNotas(), "end-1c")

    def _nota_do_paragrafo(self, bloco_id: str) -> str | None:
        nota = dump_mod.nota_da_tag(self._ptags.get(bloco_id, ()))
        return nota[0] if nota else None

    def _paragrafos_da_nota(self, nota_id: str) -> list[str]:
        return [i for i in self._ordem if self._nota_do_paragrafo(i) == nota_id]

    def ids_das_notas(self) -> list[str]:
        return [n.id for n in self._raiz()._notas]

    def _numero_da_nota(self, nota_id: str) -> int:
        return next((i for i, n in enumerate(self._raiz()._notas, start=1) if n.id == nota_id), 0)

    def _glifo_da_nota(self, nota_id: str) -> str:
        numero = self._numero_da_nota(nota_id)
        return _sobrescrito(numero) if numero else "¹"

    def _desenhar_nota(self, nota: Nota, antes_de: str | None = None) -> None:
        """Os parágrafos da nota, com `dn:<id>|<tipo>` e o número como marcador no primeiro."""
        extras = (T.nome("dn:", f"{nota.id}|{nota.tipo}"),)
        paragrafos = list(nota.blocos) or [Paragrafo(trechos=[], estilo="nota")]
        for k, paragrafo in enumerate(paragrafos):
            if not isinstance(paragrafo, Paragrafo):
                continue
            onde = self._inicio_de(antes_de) if antes_de is not None else "end-1c"
            self._desenhar_bloco(paragrafo, onde, antes_de, extras=extras,
                                 marcador=f"{self._glifo_da_nota(nota.id)} " if k == 0 else "",
                                 tag_do_marcador=T.nome("ncab:", nota.id))

    def _montar_nota(self, nota_id: str) -> Nota | None:
        """A nota como está no widget agora (`None` se não tem mais parágrafo)."""
        ids = self._paragrafos_da_nota(nota_id)
        blocos = [self._modelo[i] for i in ids if i in self._modelo and isinstance(self._modelo[i], Paragrafo)]
        if not blocos:
            return None
        tipo = (dump_mod.nota_da_tag(self._ptags.get(ids[0], ())) or (nota_id, "rodape"))[1]
        return Nota(id=nota_id, tipo=tipo, blocos=blocos)

    def _nota_cache(self, nota_id: str) -> Nota | None:
        return next((n for n in self._notas if n.id == nota_id), None)

    def notas_atuais(self) -> list[Nota]:
        """As notas do capítulo como estão na faixa, na ordem da faixa."""
        saida: list[Nota] = []
        vistos: set[str] = set()
        for bloco_id in self._ordem:
            nota_id = self._nota_do_paragrafo(bloco_id)
            if nota_id and nota_id not in vistos:
                vistos.add(nota_id)
                nota = self._montar_nota(nota_id)
                if nota is not None:
                    saida.append(nota)
        return saida

    def _ids_do_capitulo(self) -> list[str]:
        """Os blocos do capítulo propriamente: o que vem antes da faixa de notas."""
        saida = []
        for bloco_id in self._ordem:
            if bloco_id == ID_DA_FAIXA:
                break
            saida.append(bloco_id)
        return saida

    @property
    def ordem_do_capitulo(self) -> list[str]:
        return self._ids_do_capitulo()

    def em_nota(self, indice: str = "insert") -> str | None:
        """O id da nota em que o índice está (`None` fora da faixa)."""
        bloco_id = self._bloco_em(indice)
        return self._nota_do_paragrafo(bloco_id) if bloco_id else None

    def _limpar_widget(self) -> None:
        for bloco_id in list(self._ordem):
            try:
                self.texto.mark_unset(self._marca(bloco_id))
            except tk.TclError:
                pass
        for nome in self.texto.window_names():
            try:
                self.texto.nametowidget(nome).destroy()
            except (tk.TclError, KeyError):
                pass
        self.texto.delete("1.0", "end")
        self.registro.limpar()
        self._modelo.clear()
        self._ordem.clear()
        self._ptags.clear()
        self._posicoes_antigas.clear()

    def _ptags_de(self, bloco: Bloco) -> tuple[str, ...]:
        """As tags de parágrafo de um bloco do modelo."""
        if isinstance(bloco, Figura):
            return ("p:corpo", T.nome("al:", ALINHAMENTO_DO_OBJETO.get(bloco.alinhamento, "centro")))
        if isinstance(bloco, (Diagrama, QuebraDePagina, MarcaDePagina, Separador, FaixaDeNotas)):
            return ("p:corpo", "al:centro")
        if isinstance(bloco, Lista):
            tags = ["p:corpo", "lista:o" if bloco.ordenada else "lista:n"]
            if bloco.marcador:
                tags.append(T.nome("marc:", bloco.marcador))
            if bloco.inicio != 1:
                tags.append(T.nome("ini:", bloco.inicio))
            return tuple(tags)
        if isinstance(bloco, Citacao):
            return ("p:citacao", "cit")
        if isinstance(bloco, Paragrafo):
            tags = [T.nome("p:", bloco.estilo)]
            for campo, pref in PREFIXOS_DE_PARAGRAFO.items():
                valor = getattr(bloco, campo)
                if valor not in (None, ""):
                    tags.append(T.nome(pref, _valor_de_tag(valor)))
            for campo, tag in SIMPLES_DE_PARAGRAFO.items():
                if getattr(bloco, campo):
                    tags.append(tag)
            return tuple(tags)
        return ("p:corpo",)

    @staticmethod
    def _tags_do_trecho(t: Trecho) -> tuple[str, ...]:
        tags: list[str] = []
        for atributo, tag in ATRIBUTOS_ALTERNAVEIS.items():
            if atributo == "sobrescrito":
                if t.posicao == "sobre":
                    tags.append(tag)
            elif atributo == "subscrito":
                if t.posicao == "sub":
                    tags.append(tag)
            elif getattr(t, atributo):
                tags.append(tag)
        if t.codigo:
            tags.append("code")
        for campo, pref in PREFIXOS_DE_APLICAR.items():
            valor = getattr(t, campo)
            if valor not in (None, ""):
                tags.append(T.nome(pref, _valor_de_tag(valor)))
        return tuple(tags)

    def _inserir_segmento(self, texto: str, ptags: tuple[str, ...], ctags: tuple[str, ...], estilo: str,
                          extras: tuple[str, ...] = ()) -> None:
        """Insere na marca provisória, com as tags do bloco, as do trecho, as extras e a fonte derivada."""
        todas = tuple(ptags) + tuple(ctags) + tuple(extras)
        for tag in todas:
            self._garantir_tag(tag)
        fonte = self._tag_de_fonte(estilo, ctags)
        self.texto.insert(MARCA_DE_INSERCAO, texto, todas + (fonte,))

    def _inserir_paragrafo(self, p: Paragrafo, ptags: tuple[str, ...], interno: bool = False) -> None:
        estilo = p.estilo
        if interno:
            # Dentro de lista ou citação, o parágrafo leva a sua formatação direta (recuo,
            # espaçamento), o id persistente e a classe; o `p:` é o do bloco.
            ptags = ptags + tuple(t for t in self._ptags_de(p) if not t.startswith("p:"))
            if p.id_persistente:
                ptags += (T.nome("pid:", p.id),)
            if p.classe:
                ptags += (T.nome("pcls:", p.classe),)
            if p.extras or p.origem is not None:
                ptags += (T.nome("pex:", dump_mod.codificar_extras(p)),)
        for t in p.trechos:
            if t.quebra_antes:
                self._inserir_segmento("\n", ptags, (), estilo, ("qs", "quebra", "protegido"))
            if t.pagina is not None:
                self._inserir_segmento(SIMBOLO_DA_PAGINA, ptags, (), estilo,
                                       (T.nome("pagina:", t.pagina), "protegido", "marcador"))
            if t.ilha:
                self._inserir_objeto(t, ptags, inline=True)
                continue
            if t.nota:
                self._inserir_segmento(self._glifo_da_nota(t.nota), ptags, (), estilo,
                                       (T.nome("nota:", t.nota), "protegido"))
                continue
            if t.texto:
                self._inserir_segmento(t.texto, ptags, self._tags_do_trecho(t), estilo)

    def _contexto_de_objetos(self) -> ContextoDeObjetos:
        try:
            largura = int(self.texto.winfo_width())
        except tk.TclError:
            largura = 0
        if largura < 100:
            largura = 640
        return ContextoDeObjetos(recursos=self._raiz().recursos, largura_maxima_px=max(120, largura - 60),
                                 zoom=self.tela.zoom, criar_tabela=self._criar_grade if not self.celula else None,
                                 limite_de_celulas=LIMITE_DE_CELULAS)

    def _criar_grade(self, master: tk.Misc, tabela: Tabela) -> GradeDeTabela:
        contexto = self._contexto_de_objetos()
        return GradeDeTabela(master, tabela, self._criar_celula,
                             ao_mudar=lambda estrutural=False, t=tabela: self._mudou_objeto(t.id, estrutural),
                             ao_sair=lambda direcao, t=tabela: self._sair_da_tabela(t.id, direcao),
                             ao_ativar=self._ativar_objeto, largura_px=contexto.largura_maxima_px)

    def _criar_celula(self, master: tk.Misc, blocos: Sequence[Paragrafo]) -> "TextoRico":
        from ui.editor.texto_rico import TextoRico   # aqui: o texto_rico importa este módulo

        celula = TextoRico(master, celula=True, dono=self, estilos=self.estilos, fontes=self.fontes,
                           historico=Historico(relogio=self.relogio), relogio=self.relogio, arquivo=self.arquivo,
                           ao_ativar=self.ao_ativar)
        celula.carregar_blocos(blocos)
        return celula

    def _mudou_objeto(self, bloco_id: str, estrutural: bool = False) -> None:
        """
        Uma célula da tabela mudou: o bloco da tabela é relido pelo registro e o ponto é
        sobre ela inteira — a digitação coalesce e é reconciliada com atraso (uma tabela de
        400 células custa dezenas de ms por releitura; o `sincronizar` de quem precisar
        antes disso a inclui, porque o id já está em `_tocados`); uma fila ou coluna a mais
        é ponto próprio, na hora.
        """
        if self._em_carga or bloco_id not in self._ordem:
            return
        self._tocados.add(bloco_id)
        if estrutural or self._composto:
            self._reconciliar(coalescer=False, rotulo="tabela")
            return
        if self._reconciliacao_agendada is None:
            try:
                self._reconciliacao_agendada = self.after(ATRASO_DA_CELULA_MS, self._reconciliar_agendada)
            except tk.TclError:
                self._reconciliar(coalescer=True, rotulo="tabela")

    def _reconciliar_agendada(self) -> None:
        self._reconciliacao_agendada = None
        if self._tocados:
            self._reconciliar(coalescer=True, rotulo="tabela")

    def _sair_da_tabela(self, bloco_id: str, direcao: int) -> None:
        """`Esc` e as setas nas bordas: o cursor sai para o texto de fora (§8.6)."""
        if bloco_id not in self._ordem:
            return
        if direcao < 0:
            i = self._ordem.index(bloco_id)
            if i > 0:
                self.texto.mark_set("insert", f"{self._fim_de(self._ordem[i - 1])}-1c")
            else:
                self.texto.mark_set("insert", self._inicio_de(bloco_id))
        elif direcao > 0:
            seguinte = self._seguinte(bloco_id)
            if seguinte is None or seguinte == ID_DA_FAIXA:
                novo = Paragrafo(trechos=[])
                self._desenhar_bloco(novo, self._fim_de(bloco_id), seguinte)
                self.texto.mark_set("insert", self._inicio_de(novo.id))
                self._reconciliar({novo.id})
            else:
                self.texto.mark_set("insert", self._inicio_de(seguinte))
        else:
            self.texto.mark_set("insert", self._inicio_de(bloco_id))
        self.texto.tag_remove("sel", "1.0", "end")
        self.foco()
        self.texto.see("insert")

    def _inserir_objeto(self, objeto: Any, ptags: tuple[str, ...], inline: bool = False) -> str:
        contexto = self._contexto_de_objetos()
        janela = criar_objeto(self.texto, objeto, inline=inline, ao_ativar=self._ativar_objeto, contexto=contexto)
        e_grade = isinstance(janela, GradeDeTabela)
        self.texto.window_create(MARCA_DE_INSERCAO, window=janela, align="baseline" if inline else "bottom",
                                 padx=2 if inline else 0, pady=0 if inline else 2)
        nome = str(janela)
        self.registro.registrar(nome, objeto, widget=janela, atualizar=janela.modelo if e_grade else None)
        inicio = self.texto.index(nome)
        for tag in ptags + ("objeto", "protegido"):
            self._garantir_tag(tag)
            self.texto.tag_add(tag, inicio, f"{inicio}+1c")
        return nome

    def _ativar_objeto(self, objeto: Any) -> None:
        """
        A ação principal de um objeto (§7.4): quem sabe o que fazer é a janela (`ao_ativar`).
        Antes, o cursor vai ao objeto (`ir_ao_objeto`): a janela age sobre o que está no cursor,
        e o duplo clique no desenho chega aqui com o cursor em outro lugar. Na célula de tabela,
        o foco vai a ela, que é o texto que a janela consulta (`ativo`).
        """
        if self.ir_ao_objeto(objeto) and self.celula:
            self.texto.focus_set()
        raiz = self._raiz()
        if raiz.ao_ativar is not None:
            raiz.ao_ativar(objeto)
        try:
            self.texto.event_generate("<<AtivarObjeto>>")
        except tk.TclError:
            pass

    def widget_do_objeto(self, bloco_id: str) -> Any:
        nome = self.registro.nome_de(bloco_id)
        return self.registro.widget_de(nome) if nome else None

    def _desenhar_bloco(self, bloco: Bloco, indice: str, antes_de: str | None = None, *,
                        extras: tuple[str, ...] = (), marcador: str = "", tag_do_marcador: str = "") -> None:
        """
        Desenha `bloco` em `indice`. Com `antes_de`, o bloco seguinte é esse: a marca dele
        é reposta no fim do que entrou (ver o cabeçalho). `extras` são tags de parágrafo a
        mais (o `dn:` da nota); `marcador` é um prefixo protegido (o número da nota). Não
        registra ponto.
        """
        texto = self.texto
        inicio = texto.index(indice)
        texto.mark_set(MARCA_DE_INSERCAO, inicio)
        texto.mark_gravity(MARCA_DE_INSERCAO, "right")
        ptags = self._ptags_de(bloco) + tuple(extras)
        if marcador:
            estilo_do_marcador = bloco.estilo if isinstance(bloco, Paragrafo) else "corpo"
            self._inserir_segmento(marcador, ptags, (), estilo_do_marcador,
                                   ("marcador", "protegido") + ((tag_do_marcador,) if tag_do_marcador else ()))
        if isinstance(bloco, TIPOS_DE_OBJETO):
            self._inserir_objeto(bloco, ptags)
            self._inserir_segmento("\n", ptags, (), "corpo")
        elif isinstance(bloco, Lista):
            self._desenhar_lista(bloco, ptags)
        elif isinstance(bloco, Citacao):
            for k, p in enumerate(bloco.blocos):
                if k:
                    self._inserir_segmento("\n", ptags, (), "citacao", ("qp", "quebra", "protegido"))
                self._inserir_paragrafo(p, ptags, interno=True)
            self._inserir_segmento("\n", ptags, (), "citacao")
        elif isinstance(bloco, Paragrafo):
            self._inserir_paragrafo(bloco, ptags)
            self._inserir_segmento("\n", ptags, (), bloco.estilo)
        else:
            self._inserir_segmento(modelo.texto_de(bloco) + "\n", ptags, (), "corpo")
        fim = texto.index(MARCA_DE_INSERCAO)
        texto.mark_unset(MARCA_DE_INSERCAO)
        texto.mark_set(self._marca(bloco.id), inicio)
        texto.mark_gravity(self._marca(bloco.id), "left")
        if antes_de is not None and antes_de in self._ordem:
            texto.mark_set(self._marca(antes_de), fim)
            self._ordem.insert(self._ordem.index(antes_de), bloco.id)
        else:
            self._ordem.append(bloco.id)
        self._modelo[bloco.id] = bloco
        self._ptags[bloco.id] = ptags
        # O bloco que o pipeline pôs na fila (ED-11, §10.6.5): a tag `suspeito` e o `!` na calha
        # vêm do `data-suspeito` do modelo, e vão embora com ele (`limpar_suspeita`).
        if bloco.extras.get("data-suspeito"):
            texto.tag_add("suspeito", inicio, fim)
            self.calha.marcar(bloco.id, "suspeito", redesenhar=not self._em_carga)
        elif self.calha.icone_de(bloco.id) == "suspeito":
            self.calha.marcar(bloco.id, None, redesenhar=not self._em_carga)

    def _desenhar_lista(self, lista: Lista, ptags: tuple[str, ...]) -> None:
        contadores: dict[int, int] = {}
        for k, (nivel, item, dona) in enumerate(_achatar(lista, 1)):
            if k:
                self._inserir_segmento("\n", ptags, (), "corpo", (T.nome("qi:", nivel), "quebra", "protegido"))
            for n in [n for n in contadores if n > nivel]:
                del contadores[n]
            contadores[nivel] = contadores.get(nivel, dona.inicio - 1) + 1
            tags_do_item = ptags + (T.nome("li:", nivel),)
            if nivel > 1:
                # A lista aninhada tem tipo, marcador e início próprios: vão na tag do item.
                tags_do_item += (T.nome("sub:", f"{'o' if dona.ordenada else 'n'}|{dona.marcador}|{dona.inicio}"),)
            marcador = f"{contadores[nivel]}. " if dona.ordenada else ("• " if nivel % 2 else "◦ ")
            self._inserir_segmento(marcador, tags_do_item, (), "corpo", ("marcador", "protegido"))
            for j, p in enumerate(item.paragrafos):
                if j:
                    self._inserir_segmento("\n", tags_do_item, (), "corpo", ("qp", "quebra", "protegido"))
                self._inserir_paragrafo(p, tags_do_item, interno=True)
        self._inserir_segmento("\n", ptags, (), "corpo")
