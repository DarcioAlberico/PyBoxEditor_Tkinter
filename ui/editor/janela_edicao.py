"""
A edição pela janela do editor: área de transferência (copiar, recortar, colar e as variantes),
formatação de caractere e de parágrafo, zoom, tema e os estilos do livro.

Saiu do `ui/editor/janela.py` na PD-35, como mixin que `JanelaDoEditor` herda: o
comportamento e os nomes são os de antes.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any

from core.editor import area_de_transferencia as area_mod
from core.editor import epub, livro_ops, modelo
from core.editor.modelo import Capitulo, Figura, Paragrafo, Recurso
from ui.editor.abas import Aba
from ui.editor.codigo import EditorDeCodigo
from ui.editor.texto_rico import TextoRico


class _EdicaoMixin:
    """Os métodos de `JanelaDoEditor` deste módulo (a classe os herda)."""

    # ==================================================================
    # Comandos de edição que a janela intermedeia
    # ==================================================================

    def _ler_clipboard(self) -> str:
        try:
            return self.clipboard_get()
        except tk.TclError:
            return ""

    def _gravar_clipboard(self, texto: str) -> None:
        try:
            self.clipboard_clear()
            self.clipboard_append(texto)
        except tk.TclError:
            pass

    def _editor_de_edicao(self) -> Any:
        """O editor que recebe copiar/colar: a célula com o foco, o capítulo ou o código."""
        editor = self.editor_ativo()
        aba = self.aba_ativa()
        if editor is None or aba is None:
            raise ValueError("Nenhuma aba aberta.")
        if isinstance(editor, TextoRico):
            return editor.ativo()
        return editor

    def copiar(self) -> str:
        """Copiar (§8.11): o modelo fica no processo; o sistema recebe só o texto plano."""
        editor = self._editor_de_edicao()
        if isinstance(editor, TextoRico):
            fragmento = editor.fragmento_da_selecao()
            return self.area.copiar(fragmento)
        selecao = editor.selecao()
        texto = editor.texto.get(*selecao) if selecao else ""
        if texto:
            self.area.copiar(area_mod.Fragmento(blocos=[], inline=True, texto=texto))
        return texto

    def recortar(self) -> str:
        texto = self.copiar()
        if not texto:
            return ""
        editor = self._editor_de_edicao()
        aba = self.aba_ativa()
        if aba is not None and aba.somente_leitura:
            raise ValueError(f"{aba.nome} abre só para leitura.")
        if isinstance(editor, TextoRico):
            editor.apagar_selecao()
        else:
            selecao = editor.selecao()
            if selecao:
                editor.texto.delete(*selecao)
        return texto

    def colar(self, forcar_texto: bool = False) -> str:
        """
        Colar (§8.11): interno (com formato, figura, ilha e notas) quando o texto do sistema
        é o do último copiar; texto de fora vira parágrafos; imagem vira recurso e figura.
        """
        editor = self._editor_de_edicao()
        aba = self.aba_ativa()
        if aba is not None and aba.somente_leitura:
            raise ValueError(f"{aba.nome} abre só para leitura.")
        colagem = self.area.colar(forcar_texto=forcar_texto)
        if colagem is None:
            self.status("Nada para colar.")
            return ""
        if not isinstance(editor, TextoRico):
            if colagem.tipo == "imagem":
                raise ValueError("uma imagem cola só no modo texto (F11)")
            editor.inserir(colagem.texto)
            return colagem.texto
        if colagem.tipo == "interno" and colagem.fragmento is not None:
            editor.colar_fragmento(colagem.fragmento)
            return colagem.texto
        if colagem.tipo == "imagem" and colagem.imagem:
            self._colar_imagem(colagem.imagem)
            return "(imagem)"
        if colagem.tipo == "html" and colagem.html:
            return self._colar_html(editor, colagem)
        blocos = area_mod.blocos_do_texto(colagem.texto)
        if len(blocos) <= 1:
            texto = blocos[0].trechos[0].texto if blocos else colagem.texto.strip()
            if editor.selecao():
                editor.apagar_selecao()
            editor.inserir(texto)
        else:
            editor.inserir_blocos(blocos)
        return colagem.texto

    def _colar_html(self, editor: TextoRico, colagem: Any) -> str:
        """O `CF_HTML` do sistema (ED-13): blocos do dialeto, com as imagens `data:` como recursos do livro."""
        projeto = self._exigir_projeto()
        aba = self.aba_ativa()
        try:
            blocos, avisos = area_mod.blocos_do_html(colagem.html, projeto.livro,
                                                     aba.arquivo if aba is not None else "")
        except ValueError as erro:
            self.log.warning("colar HTML: %s — colado como texto", erro)
            blocos, avisos = area_mod.blocos_do_texto(colagem.texto), []
        for aviso in avisos:
            self.log.info("colar HTML: %s", aviso)
        if not blocos:
            if not colagem.texto.strip():
                self.status("Nada para colar.")
                return ""
            blocos = area_mod.blocos_do_texto(colagem.texto)
        recursos_novos = any(isinstance(b, Figura) for b in modelo.blocos_do_capitulo(Capitulo(arquivo="x",
                                                                                                blocos=blocos)))
        if editor.selecao():
            editor.apagar_selecao()
        if len(blocos) == 1 and isinstance(blocos[0], Paragrafo) and not isinstance(blocos[0], modelo.Titulo) \
                and editor.objeto_no_cursor() is None:
            editor.inserir_trechos(blocos[0].trechos)
        else:
            editor.inserir_blocos(blocos)
        if recursos_novos:
            projeto.marcar_sujo()
            self.atualizar_navegador()
        self.status(f"Colado HTML: {len(blocos)} bloco(s)")
        return colagem.texto or "(html)"

    def colar_sem_formatacao(self) -> str:
        """`Ctrl+Shift+V`: sempre o texto plano do sistema."""
        return self.colar(forcar_texto=True)

    def colar_como_xhtml(self, texto: str | None = None) -> list[str]:
        """"Colar como XHTML": o texto do sistema é consertado e lido como fragmento do dialeto."""
        editor = self._texto_ativo()
        if texto is None:
            try:
                texto = self.area.ler_sistema() or ""
            except Exception:      # noqa: BLE001 — sem texto no sistema
                texto = ""
        if not texto.strip():
            raise ValueError("não há XHTML na área de transferência")
        blocos, avisos = area_mod.blocos_do_xhtml(texto, self.aba_ativa().arquivo if self.aba_ativa() else "")
        for aviso in avisos:
            self.log.info("colar como XHTML: %s", aviso)
        if not blocos:
            raise ValueError("o XHTML colado não tem nenhum bloco")
        if len(blocos) == 1 and isinstance(blocos[0], Paragrafo) and not isinstance(blocos[0], modelo.Titulo) \
                and editor.objeto_no_cursor() is None:
            editor.inserir_trechos(blocos[0].trechos)
            return [editor.bloco_atual() or ""]
        return editor.inserir_blocos(blocos)

    def _colar_imagem(self, png: bytes, alt: str = "") -> str:
        """A imagem do sistema vira `Images/colada-<n>.png` no livro e uma figura no cursor (§8.7)."""
        projeto = self._exigir_projeto()
        pasta = epub.pasta_de_imagens(projeto.livro)
        n = 1
        while livro_ops.nome_livre(projeto.livro, f"{pasta}/colada-{n}.png") != f"{pasta}/colada-{n}.png":
            n += 1
        href = f"{pasta}/colada-{n}.png"
        projeto.livro.recursos[href] = Recurso(caminho=href, tipo_mime=epub.MIME_PNG, dados=bytes(png))
        projeto.marcar_sujo()
        self.atualizar_navegador()
        self._texto().inserir_objeto(Figura(recurso=href, alt=alt))
        self.log.info("Imagem colada: %s (%d bytes).", href, len(png))
        if not alt:
            self._avisar_alt_vazio(href)
        return href

    def inserir_texto(self, texto: str) -> None:
        editor = self._editor_de_edicao()
        aba = self.aba_ativa()
        if aba is not None and aba.somente_leitura:
            raise ValueError(f"{aba.nome} abre só para leitura.")
        if isinstance(editor, TextoRico):
            if editor.selecao():
                editor.apagar_selecao()
            editor.inserir(texto)
        else:
            editor.inserir(texto)

    def pincel(self) -> bool:
        texto = self._texto_ativo()
        if not self._pincel_carregado:
            texto.pincel_copiar()
            self._pincel_carregado = True
            self.status("Pincel carregado: selecione o texto que recebe a formatação e chame o pincel de novo.")
            return False
        self._pincel_carregado = False
        if not texto.pincel_aplicar():
            self.status("Pincel: nada selecionado.")
            return False
        return True

    def fonte(self) -> dict[str, Any] | None:
        texto = self._texto_ativo()
        e = texto.estilo_no_cursor()
        atual = {"familia": e.get("fam", ""), "corpo_pt": e.get("corpo_pt"), "cor": e.get("cor", ""),
                 "fundo": e.get("fundo", ""),
                 "posicao": "sobre" if e.get("sobrescrito") else ("sub" if e.get("subscrito") else "")}
        for chave in ("negrito", "italico", "sublinhado", "tachado", "versalete"):
            atual[chave] = bool(e.get(chave))
        escolha = self.caixas.fonte(atual)
        if escolha:
            texto.aplicar(**escolha)
        return escolha

    def cor(self) -> str:
        texto = self._texto_ativo()
        atual = texto.estilo_no_cursor().get("cor", "")
        escolhida = self.caixas.cor(atual)
        if escolhida:
            texto.aplicar(cor=escolhida)
        return escolhida

    def paragrafo(self) -> dict[str, Any] | None:
        texto = self._texto_ativo()
        bloco = texto.modelo_de(texto.bloco_atual() or "")
        atual: dict[str, Any] = {}
        if isinstance(bloco, Paragrafo):
            for chave in ("alinhamento", "recuo_primeira_em", "recuo_esquerda_em", "recuo_direita_em", "antes_em",
                          "depois_em", "entrelinha"):
                atual[chave] = getattr(bloco, chave)
        escolha = self.caixas.paragrafo(atual)
        if escolha:
            texto.paragrafo(**escolha)
        return escolha

    def recuar(self, sentido: int) -> Any:
        texto = self._texto_ativo()
        if texto.nivel(sentido):
            return True
        bloco = texto.modelo_de(texto.bloco_atual() or "")
        atual = float(getattr(bloco, "recuo_esquerda_em", None) or 0.0)
        novo = max(0.0, atual + 2.0 * sentido)
        return texto.paragrafo(recuo_esquerda_em=novo or None)

    def zoom(self, sentido: int) -> float:
        editor = self.editor_ativo()
        if editor is None:
            raise ValueError("Nenhuma aba aberta.")
        if isinstance(editor, TextoRico):
            fator = 1.0 if sentido == 0 else editor.tela.zoom * (1.1 if sentido > 0 else 1 / 1.1)
            valor = editor.zoom(round(fator, 3))
            self._gravar_preferencia("zoom", valor)
            self._atualizar_zoom(self.aba_ativa())
            return valor
        valor = float(editor.zoom_zero() if sentido == 0 else editor.zoom(sentido))
        self._atualizar_zoom(self.aba_ativa())
        return valor

    def editar_atalhos(self) -> Any:
        """Editar → Atalhos de teclado…: o editor de atalhos (ED-25); grava em `atalhos` nas preferências."""
        from ui.editor.dialogo_atalhos import EditorDeAtalhos

        def gravar(sobre: dict[str, str]) -> None:
            self._gravar_preferencia("atalhos", sobre)
            self.status("Atalhos gravados — valem ao reabrir o editor.")

        return EditorDeAtalhos(self, self._preferencia("atalhos", {}) or {}, ao_gravar=gravar)

    def aplicar_tema(self, nome: str) -> str:
        """
        O tema claro ou escuro da janela (ED-25, S-14): o `ttk` inteiro, o fundo da janela e as
        cores que os painéis pintam (a gravidade, o resultado da busca). Os estilos com nome
        (N/I/S/T, o campo de regex com erro) são refeitos, porque o `ttk` os guarda por tema.
        """
        from ui import tema as tema_mod
        from ui.editor.barra import ALTERNAVEIS, _estilo_da_letra, estilo_do_icone

        anterior = getattr(self, "_fundo_do_tema", None)
        em_uso = tema_mod.aplicar_tema_da_janela(self, nome)
        fundo = tema_mod.cor("fundo")
        self.configure(background=fundo)
        self._recolorir_classicos(self, {anterior, "SystemButtonFace", "#d9d9d9", "#f0f0f0"} - {None}, fundo)
        self._fundo_do_tema = fundo
        for comando in ALTERNAVEIS:
            _estilo_da_letra(self, comando)
        estilo_do_icone(self)
        for painel in (self.busca, self.resultados, self.validacao, self.barra_de_arquivo, self.barra_de_formatacao,
                       self.barra_de_codigo):
            painel.recolorir()
        return em_uso

    @staticmethod
    def _recolorir_classicos(raiz: tk.Misc, fundos_padrao: set, fundo: str) -> None:
        """
        Os widgets clássicos do Tk (Canvas, Frame, Label) que estão com o fundo padrão (ou o do
        tema anterior) ganham o do tema; o papel do livro, a prévia e a calha têm cor própria e
        ficam (ED-25).
        """
        for filho in raiz.winfo_children():
            if filho.winfo_class() in ("Canvas", "Frame", "Label") and not isinstance(filho, ttk.Widget):
                try:
                    if str(filho.cget("background")) in fundos_padrao:
                        filho.configure(background=fundo)
                except tk.TclError:
                    pass
            _EdicaoMixin._recolorir_classicos(filho, fundos_padrao, fundo)

    def quebra_automatica(self, ligar: bool) -> bool:
        editor = self.editor_ativo()
        if editor is None:
            raise ValueError("Nenhuma aba aberta.")
        if isinstance(editor, TextoRico):
            editor.texto.configure(wrap="word" if ligar else "none")
        else:
            editor.quebra_automatica(ligar)
            self._gravar_preferencia("quebra_codigo", bool(ligar))     # lembrada nas abas de código (ED-24)
        self.variaveis["quebra_automatica"].set(bool(ligar))
        return bool(ligar)

    def novo_estilo(self, nome: str | None = None) -> str | None:
        self._texto()
        if nome is None:
            nome = self.caixas.pedir_texto("Novo estilo a partir da seleção", "Nome do estilo (classe CSS):", "")
            if nome is None:
                return None
        return self.painel_de_estilos.novo_estilo_da_selecao(nome)

    def modificar_estilo(self) -> Aba | None:
        """Abre a folha padrão em código na regra do estilo escolhido no painel (a regra em texto, ED-03)."""
        projeto = self._exigir_projeto()
        nome = self.painel_de_estilos.escolhido()
        if not nome:
            raise ValueError("escolha um estilo no painel Estilos")
        if not projeto.livro.folhas:
            raise ValueError("o livro não tem folha de estilo padrão")
        aba = self.abrir_recurso(projeto.livro.folhas[0])
        regra = self.painel_de_estilos.regra_de(nome).split("{")[0].strip()
        indice = aba.widget.texto.search(regra, "1.0") if regra else ""
        if indice:
            linha, coluna = indice.split(".")
            aba.widget.ir_para(int(linha), int(coluna) + 1)
        aba.widget.foco()
        return aba

    def _gravar_folha_padrao(self, texto: str) -> None:
        projeto = self._exigir_projeto()
        if not projeto.livro.folhas:
            raise ValueError("o livro não tem folha de estilo padrão")
        href = projeto.livro.folhas[0]
        recurso = projeto.livro.recurso(href)
        if recurso is None:
            raise ValueError(f"a folha {href} não está nos recursos")
        recurso.texto_cru = texto
        aba = self.abas.por_arquivo(href)
        if aba is not None and isinstance(aba.widget, EditorDeCodigo):
            aba.widget.carregar(texto)
        projeto.marcar_sujo()
        self.painel_de_estilos.folha_padrao = texto
        self.painel_de_estilos.atualizar()
        self._atualizar_titulo()

    def _texto_do_recurso(self, recurso: Recurso) -> str:
        """O texto de um recurso: o editado (`texto_cru`), senão o que está no zip; "" se sumiu."""
        if recurso.texto_cru is not None:
            return recurso.texto_cru
        if self.projeto is None:
            return ""
        try:
            return epub.dados_de(self.projeto.livro, recurso).decode("utf-8", errors="replace")
        except FileNotFoundError:
            return ""

    def _atualizar_painel_de_estilos(self) -> None:
        texto = ""
        if self.projeto is not None and self.projeto.livro.folhas:
            recurso = self.projeto.livro.recurso(self.projeto.livro.folhas[0])
            if recurso is not None:
                texto = self._texto_do_recurso(recurso)
        self.painel_de_estilos.folha_padrao = texto
        self.painel_de_estilos.atualizar()
