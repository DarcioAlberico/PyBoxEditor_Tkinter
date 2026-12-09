"""
As abas da janela do editor: abrir capítulo, recurso e leitura, alternar o modo, fechar e
andar entre abas e capítulos, e os avisos que uma aba manda à janela (mudou, o cursor andou,
trocou de aba, um resultado ativado).

Saiu do `ui/editor/janela.py` na PD-35, como mixin que `JanelaDoEditor` herda: o
comportamento e os nomes são os de antes.
"""

from __future__ import annotations

import posixpath
import tkinter as tk
from tkinter import ttk
from typing import Any, Iterable

from core.editor import epub, sumario, xhtml
from core.editor.modelo import Capitulo
from core.editor.xhtml import ErroDeXhtml
from ui.editor import atalhos as atalhos_mod
from ui.editor.abas import Aba
from ui.editor.codigo import EditorDeCodigo
from ui.editor.janela_comum import _copiar_capitulo, _e_texto
from ui.editor.resultados import Resultado
from ui.editor.tags import EstiloDeTela
from ui.editor.texto_rico import TextoRico


class _AbasMixin:
    """Os métodos de `JanelaDoEditor` deste módulo (a classe os herda)."""

    # ==================================================================
    # Abas: abrir capítulo, recurso, leitura; trocar de modo; fechar
    # ==================================================================

    def _folhas_de(self, cap: Capitulo) -> list[tuple[str, str]]:
        assert self.projeto is not None
        livro = self.projeto.livro
        saida = []
        for href in cap.folhas:
            recurso = livro.recurso(href)
            if recurso is None:
                continue
            try:
                texto = recurso.texto_cru if recurso.texto_cru is not None else \
                    epub.dados_de(livro, recurso).decode("utf-8", errors="replace")
            except FileNotFoundError:
                continue
            saida.append((href, texto))
        return saida

    def _criar_texto(self, frame: ttk.Frame, aba: Aba, cap: Capitulo) -> TextoRico:
        assert self.projeto is not None
        widget = TextoRico(frame, estilo_de_tela=self._estilo_de_tela(), folhas=self._folhas_de(cap),
                           historico=self.projeto.historico, relogio=self.relogio, arquivo=cap.arquivo,
                           recursos=self._dados_do_recurso, ao_ativar=self.acao_principal)
        if hasattr(self, "xadrez_controlador"):
            widget.ao_fechar_token = self.xadrez_controlador.ao_fechar_token       # figurinas ao digitar (ED-05)
        widget.carregar(cap)
        self._ligar_editor(widget, aba)
        return widget

    def _dados_do_recurso(self, href: str) -> bytes | None:
        """Os bytes de uma imagem do livro para o desenho da figura; `None` quando não há."""
        if self.projeto is None:
            return None
        recurso = self.projeto.livro.recurso(href)
        if recurso is None:
            return None
        try:
            return epub.dados_de(self.projeto.livro, recurso)
        except FileNotFoundError:
            return None

    def _criar_codigo(self, frame: ttk.Frame, aba: Aba, texto: str, linguagem: str = "xhtml",
                      folhas: Iterable[tuple[str, str]] = ()) -> EditorDeCodigo:
        widget = EditorDeCodigo(frame, linguagem, folhas=list(folhas),
                                abrir_alvo=lambda a, alvo: self._abrir_alvo(aba, a, alvo), tema=self._tema_codigo,
                                tabulacao=int(self._preferencia("tabulacao", 2)), relogio=self.relogio)
        widget.carregar(texto)
        quebra = self._preferencia("quebra_codigo")
        if quebra is not None:
            widget.quebra_automatica(bool(quebra))
        self._ligar_editor(widget, aba)
        t = widget.texto
        t.bind("<<IrParaLinha>>", lambda e: self.executar("ir_para"), add="+")
        t.bind("<<InserirLink>>", lambda e: self.executar("inserir_link"), add="+")
        t.bind("<<DividirNoCursor>>", lambda e: self.executar("dividir_capitulo"), add="+")
        t.bind("<<Clipes>>", lambda e: self.executar("clipes"), add="+")
        if aba.somente_leitura:
            t.configure(state="disabled")
        return widget

    def _ligar_editor(self, widget: Any, aba: Aba) -> None:
        widget.texto.bind("<<Mudou>>", lambda e, a=aba: self._mudou(a), add="+")
        widget.texto.bind("<<CursorMoveu>>", lambda e, a=aba: self._cursor_moveu(a), add="+")
        widget.texto.bind("<<FormatoMudou>>", lambda e: self._atualizar_formato(), add="+")
        widget.texto.bind("<Button-3>", self._botao_direito, add="+")
        atalhos_mod.ligar(widget.texto, self.tabela_de_atalhos, self._despacho, self.modo_atual)

    def _estilo_de_tela(self) -> EstiloDeTela:
        tela = EstiloDeTela()
        prefs = self._preferencia("estilo_de_tela", {})
        if isinstance(prefs, dict):
            for chave, valor in prefs.items():
                if hasattr(tela, chave):
                    setattr(tela, chave, valor)
        tela.zoom = float(self._preferencia("zoom", 1.0) or 1.0)
        tela.largura_de_leitura = int(self._preferencia("largura_de_leitura", 0) or 0)
        return tela

    def abrir_capitulo(self, arquivo: str, modo: str | None = None) -> Aba:
        """A aba do capítulo: em texto (o padrão), ou em código quando `texto_cru` manda (INV-09)."""
        projeto = self._exigir_projeto()
        cap = projeto.livro.capitulo(arquivo)
        if cap is None:
            raise ValueError(f"não há capítulo {arquivo!r} no livro")
        existente = self.abas.por_arquivo(arquivo)
        if existente is not None:
            self.abas.selecionar(existente)
            if modo is not None and existente.modo != modo:
                self.alternar_modo(existente, para=modo)
            else:
                self._trocou_de_aba(existente)      # sem esperar o <<NotebookTabChanged>> do laco de eventos
            return existente
        vista_inicial = None
        if modo is None:
            modo = "codigo" if cap.texto_cru is not None else "texto"
            # a vista em que os capítulos abrem é preferência do usuário (ED-26, S-18)
            vista_inicial = str(self._preferencia("vista_inicial", "texto") or "texto")
            if vista_inicial in ("codigo", "dividido"):
                modo = "codigo"
        if modo == "texto" and cap.texto_cru is not None:
            erro = xhtml.bem_formado(cap.texto_cru)
            if erro is not None:
                modo = "codigo"
                self.log.warning("%s abre em código: %s", cap.arquivo, erro)

        def criar(frame: ttk.Frame, aba: Aba) -> Any:
            if aba.modo == "texto":
                return self._criar_texto(frame, aba, cap)
            texto = cap.texto_cru if cap.texto_cru is not None else \
                xhtml.escrever(cap, pasta_de_imagens=epub.pasta_de_imagens(projeto.livro))
            return self._criar_codigo(frame, aba, texto, "xhtml", self._folhas_de(cap))

        aba = self.abas.abrir(arquivo, "capitulo", modo, criar)
        if aba.modo == "texto" and hasattr(self, "operacoes"):
            self.operacoes.avisar_ilhas(cap)       # ED-15: a saída de um capítulo cheio de ilhas
        if vista_inicial == "dividido" and aba.modo == "codigo" and hasattr(self, "operacoes"):
            self.operacoes.previa(ligar=True)
        self.atualizar()
        return aba

    def abrir_recurso(self, caminho: str) -> Aba:
        """Uma folha de estilo em código; outro recurso de texto também; binário, não."""
        projeto = self._exigir_projeto()
        recurso = projeto.livro.recurso(caminho)
        if recurso is None:
            raise ValueError(f"não há recurso {caminho!r} no livro")
        if recurso.texto_cru is None and not _e_texto(recurso.tipo_mime):
            raise ValueError(f"{caminho} é {recurso.tipo_mime}: não se edita como texto")
        existente = self.abas.por_arquivo(caminho)
        if existente is not None:
            self.abas.selecionar(existente)
            return existente
        texto = recurso.texto_cru if recurso.texto_cru is not None else \
            epub.dados_de(projeto.livro, recurso).decode("utf-8", errors="replace")
        linguagem = "css" if recurso.tipo_mime == epub.MIME_CSS else "xhtml"
        aba = self.abas.abrir(caminho, "recurso", "codigo",
                             lambda frame, aba: self._criar_codigo(frame, aba, texto, linguagem))
        self.atualizar()
        return aba

    def abrir_leitura(self, arquivo: str) -> Aba:
        """O `nav.xhtml`, o NCX ou o OPF regenerados do modelo, só para ler (DEC-01)."""
        projeto = self._exigir_projeto()
        livro = projeto.livro
        if arquivo == livro.nav:
            texto = sumario.escrever_nav(livro)
        elif livro.ncx and arquivo == livro.ncx:
            texto = sumario.escrever_ncx(livro)
        elif arquivo == livro.opf:
            texto = epub.texto_do_opf(livro)
        else:
            raise ValueError(f"{arquivo} não é o nav, o NCX nem o OPF do livro")
        existente = self.abas.por_arquivo(arquivo)
        if existente is not None:
            self.abas.selecionar(existente)
            return existente
        aba = self.abas.abrir(arquivo, "leitura", "codigo",
                             lambda frame, aba: self._criar_codigo(frame, aba, texto, "xhtml"), somente_leitura=True)
        self.atualizar()
        return aba

    def alternar_modo(self, aba: Aba | None = None, para: str | None = None) -> str:
        """
        F11. Texto → código pelo `xhtml.escrever`; código → texto pelo `xhtml.ler`, **só** se
        bem-formado — senão fica em código com o erro na barra, em Mensagens e em Validação,
        e o cursor na linha (AC-ED02-5). Devolve o modo em que a aba ficou.
        """
        aba = aba or self.aba_ativa()
        if aba is None:
            raise ValueError("Nenhuma aba aberta.")
        if aba.tipo != "capitulo":
            raise ValueError(f"{aba.nome} só abre em código.")
        if para is not None and para == aba.modo:
            return aba.modo
        projeto = self._exigir_projeto()
        cap = self._capitulo_da_aba(aba)
        if aba.modo == "texto":
            self._sincronizar_aba(aba)
            texto = xhtml.escrever(cap, pasta_de_imagens=epub.pasta_de_imagens(projeto.livro))
            cap.texto_cru = texto
            self.abas.trocar_widget(aba, "codigo", lambda frame, a: self._criar_codigo(frame, a, texto, "xhtml",
                                                                                         self._folhas_de(cap)))
            self.log.info("Modo código: %s.", aba.nome)
        else:
            texto = aba.widget.texto_todo()
            erro = xhtml.bem_formado(texto)
            if erro is None:
                try:
                    novo = xhtml.ler(texto, cap.arquivo)
                except ErroDeXhtml as e:
                    erro = e
            if erro is not None:
                novo, erro = self._oferecer_conserto(aba, cap, erro)
            if erro is not None:
                self._relatar_erro_de_xhtml(aba, erro)
                aba.widget.ir_para(erro.linha, erro.coluna)
                aba.widget.foco()
                self.atualizar()
                return "codigo"
            _copiar_capitulo(novo, cap)
            cap.texto_cru = None
            self.abas.trocar_widget(aba, "texto", lambda frame, a: self._criar_texto(frame, a, cap))
            self.validacao.limpar()
            self.log.info("Modo texto: %s.", aba.nome)
        if hasattr(self, "original"):
            self.original.reabrir(aba)            # ED-18: a página original atravessa a troca de modo
        aba.widget.foco()
        self.atualizar()
        return aba.modo

    def _oferecer_conserto(self, aba: Aba, cap: Any, erro: ErroDeXhtml) -> tuple[Any, ErroDeXhtml | None]:
        """
        Sair do código com o XHTML mal-formado (ED-24, como o Sigil): a pergunta oferece
        consertar automaticamente (o `consertar` do código, que entra no desfazer) ou ir ao erro.
        Devolve o capítulo lido e `None`, ou o erro que ficou.
        """
        resposta = self.caixas.pergunta(
            f"{aba.nome}: o XHTML está mal-formado (linha {erro.linha}, col {erro.coluna}): {erro.mensagem}.\n\n"
            "Sim — Consertar automaticamente e voltar ao texto.\nNão — Ir ao erro e consertar à mão.",
            cancelar=False)
        if not resposta:
            return None, erro
        aba.widget.consertar()
        texto = aba.widget.texto_todo()
        novo_erro = xhtml.bem_formado(texto)
        if novo_erro is not None:
            return None, novo_erro
        try:
            return xhtml.ler(texto, cap.arquivo), None
        except ErroDeXhtml as e:
            return None, e

    def _relatar_erro_de_xhtml(self, aba: Aba, erro: ErroDeXhtml) -> None:
        onde = f"linha {erro.linha}, col {erro.coluna}"
        self.validacao.definir([Resultado(aba.arquivo, onde, erro.mensagem,
                                          {"linha": erro.linha, "coluna": erro.coluna})], "XHTML mal-formado")
        self._mostrar_inferior(self.validacao)
        self.log.error("%s: %s", aba.nome, erro)
        self.status(f"{aba.nome}: {erro}")

    def fechar_aba(self, aba: Aba | None = None) -> bool:
        aba = aba or self.aba_ativa()
        if aba is None:
            raise ValueError("Nenhuma aba aberta.")
        self._sincronizar_aba(aba)
        if aba.sujo and self.projeto is not None:
            self.projeto.marcar_sujo()
        self.abas.fechar(aba)
        self.atualizar()
        return True

    def fechar_outras(self, aba: Aba | None = None) -> int:
        """Fecha todas as abas menos `aba` (a ativa); devolve quantas fechou (ED-22)."""
        aba = aba or self.aba_ativa()
        if aba is None:
            raise ValueError("Nenhuma aba aberta.")
        outras = [a for a in self.abas.abas if a is not aba]
        if not outras:
            raise ValueError("só há uma aba aberta")
        for outra in outras:
            self.fechar_aba(outra)
        self.abas.selecionar(aba)
        self._trocou_de_aba(aba)
        self.status(f"{len(outras)} aba(s) fechada(s).")
        return len(outras)

    def aba_vizinha(self, passo: int) -> Aba:
        """A aba seguinte (ou anterior), com volta do fim ao começo, como no Sigil (ED-22)."""
        abas = self.abas.abas
        if len(abas) < 2:
            raise ValueError("só há uma aba aberta")
        atual = self.aba_ativa()
        indice = abas.index(atual) if atual in abas else 0
        alvo = abas[(indice + passo) % len(abas)]
        self.abas.selecionar(alvo)
        self._trocou_de_aba(alvo)
        return alvo

    def arquivo_vizinho(self, passo: int) -> Aba | None:
        """`Alt+PgDn`/`Alt+PgUp`: o arquivo seguinte (ou anterior) do navegador, aberto (ED-22)."""
        self._exigir_projeto()
        arvore = self.navegador
        ordem = [iid for grupo in arvore.get_children() for iid in arvore.get_children(grupo)]
        if not ordem:
            raise ValueError("o navegador está vazio")
        atual = self.painel_navegador.selecionado()
        if atual is None:
            aba = self.aba_ativa()
            atual = aba.arquivo if aba is not None else None
        indice = ordem.index(atual) if atual in ordem else (-1 if passo > 0 else len(ordem))
        alvo = indice + passo
        if not 0 <= alvo < len(ordem):
            self.status("Já é o " + ("último" if passo > 0 else "primeiro") + " arquivo.")
            return None
        self.painel_navegador.selecionar(ordem[alvo])
        return self.operacoes.abrir_do_navegador(ordem[alvo])

    def _mostrar_no_navegador(self, aba: Aba) -> None:
        if not self.paineis["navegador"].visivel:
            self.mostrar_painel("navegador", True)
        self.painel_navegador.selecionar(aba.arquivo)

    def capitulo_vizinho(self, passo: int) -> Aba | None:
        projeto = self._exigir_projeto()
        capitulos = [c.arquivo for c in projeto.livro.capitulos]
        if not capitulos:
            raise ValueError("o livro não tem capítulos")
        aba = self.aba_ativa()
        if aba is not None and aba.arquivo in capitulos:
            atual = capitulos.index(aba.arquivo)
        else:
            atual = -1 if passo > 0 else len(capitulos)
        alvo = atual + passo
        if not 0 <= alvo < len(capitulos):
            self.status("Já é o " + ("último" if passo > 0 else "primeiro") + " capítulo.")
            return None
        return self.abrir_capitulo(capitulos[alvo])

    # ==================================================================
    # Eventos dos editores
    # ==================================================================

    def _mudou(self, aba: Aba) -> None:
        if self.projeto is not None:
            self.projeto.marcar_sujo()
        self.abas.rotular(aba)
        self._atualizar_titulo()
        self._atualizar_estado()
        self._agendar_contagem()
        if aba is self.aba_ativa() and isinstance(aba.widget, TextoRico) and not self._foco_no_painel_de_propriedades():
            self.painel_de_propriedades.atualizar(forcar=True)

    def _atualizar_formato(self) -> None:
        """Os botões N/I/S/T acompanham o cursor do modo texto (ED-16b)."""
        aba = self.aba_ativa()
        estado = None
        if aba is not None and isinstance(aba.widget, TextoRico):
            try:
                estado = aba.widget.estado_de_formato()
            except tk.TclError:
                estado = None
        self.barra_de_formatacao.marcar_formato(estado)

    def _cursor_moveu(self, aba: Aba) -> None:
        if aba is self.aba_ativa():
            self._atualizar_formato()
            self._atualizar_posicao(aba)
            if isinstance(aba.widget, TextoRico) and not self._foco_no_painel_de_propriedades():
                self.painel_de_propriedades.atualizar()

    def _foco_no_painel_de_propriedades(self) -> bool:
        try:
            foco = self.focus_get()
        except (tk.TclError, KeyError):
            return False
        while foco is not None:
            if foco is self.painel_de_propriedades:
                return True
            foco = getattr(foco, "master", None)
        return False

    def _trocou_de_aba(self, aba: Aba | None) -> None:
        if aba is not None and isinstance(aba.widget, TextoRico):
            self.painel_de_estilos.texto_rico = aba.widget
            self.painel_de_propriedades.texto_rico = aba.widget
        else:
            self.painel_de_propriedades.texto_rico = None
        self.painel_de_propriedades.atualizar()
        if hasattr(self, "original"):
            self.original.reabrir(aba)            # ED-18: a página original ligada acompanha a aba
        self.atualizar()

    def _botao_direito(self, evento: Any) -> str:
        try:
            evento.widget.focus_set()
        except tk.TclError:
            pass
        self.menu_de_contexto(evento.x_root, evento.y_root)
        return "break"

    def seguir_href(self, href: str, de_aba: Aba) -> None:
        """
        O clique num link da prévia (ED-21): externo, no navegador; interno, o capítulo e a âncora
        — no código, como o "Ir ao alvo"; no texto, como o "Seguir link".
        """
        if "://" in href or href.startswith("mailto:"):
            self.abrir_url(href)
            return
        if de_aba.modo == "codigo":
            arquivo, _sep, alvo = href.partition("#")
            self._abrir_alvo(de_aba, arquivo, alvo)
            return
        arquivo, ancora = self._resolver_destino(href, de_aba.arquivo)
        self.ir_para_destino(f"{arquivo}#{ancora}" if ancora else arquivo)

    def _abrir_alvo(self, de_aba: Aba, arquivo: str, alvo: str) -> None:
        """`ir_ao_alvo` do modo código: abre o arquivo apontado e vai à âncora ou à regra."""
        projeto = self._exigir_projeto()
        base = posixpath.dirname(de_aba.arquivo)
        caminho = posixpath.normpath(posixpath.join(base, arquivo)) if arquivo else de_aba.arquivo
        if projeto.livro.capitulo(caminho) is not None:
            aba = self.abrir_capitulo(caminho, modo="codigo")
        elif projeto.livro.recurso(caminho) is not None:
            aba = self.abrir_recurso(caminho)
        else:
            raise ValueError(f"o alvo {arquivo!r} não está no livro")
        if alvo and isinstance(aba.widget, EditorDeCodigo):
            padrao = f'id="{alvo}"' if not alvo.startswith(".") else alvo
            indice = aba.widget.texto.search(padrao, "1.0")
            if indice:
                linha, coluna = indice.split(".")
                aba.widget.ir_para(int(linha), int(coluna) + 1)

    def _ativar_resultado(self, item: Resultado) -> None:
        """Um resultado ativado: abre o arquivo e vai à linha (código) ou ao bloco (texto)."""
        if self.projeto is None:
            return
        dados = item.dados
        livro = self.projeto.livro
        comprimento = int(dados.get("comprimento", 0) or 0)
        if livro.capitulo(item.arquivo) is not None:
            if "linha" in dados:
                aba = self.abrir_capitulo(item.arquivo, modo="codigo")
                aba.widget.ir_para(int(dados["linha"]), int(dados.get("coluna", 1)))
                if comprimento:
                    t = aba.widget.texto
                    t.tag_remove("sel", "1.0", "end")
                    t.tag_add("sel", "insert", f"insert+{comprimento}c")
            else:
                aba = self.abrir_capitulo(item.arquivo)
                bloco = dados.get("bloco")
                if bloco and isinstance(aba.widget, TextoRico):
                    if "deslocamento" in dados and bloco in aba.widget.ordem:
                        desloc = int(dados.get("deslocamento", 0))
                        if comprimento:
                            aba.widget.selecionar(desloc, desloc + comprimento, bloco)
                            aba.widget.texto.see("insert")
                        else:
                            aba.widget.ir_para(bloco, desloc)
                    elif bloco in aba.widget.ordem:
                        aba.widget.selecionar_objeto(bloco)
            aba.widget.foco()
        elif livro.recurso(item.arquivo) is not None:
            aba = self.abrir_recurso(item.arquivo)
            if "linha" in dados:
                aba.widget.ir_para(int(dados["linha"]), int(dados.get("coluna", 1)))
            elif "inicio" in dados:
                linha = aba.widget.texto_todo()[:int(dados["inicio"])].count("\n") + 1
                aba.widget.ir_para(linha)
            aba.widget.foco()
