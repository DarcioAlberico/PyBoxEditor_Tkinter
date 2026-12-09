"""
As ferramentas da janela do editor: clipes, metadados, contagem, atalhos, dialeto, léxicos,
ir para, símbolos, código Unicode e estatísticas.

Saiu do `ui/editor/janela.py` na PD-35, como mixin que `JanelaDoEditor` herda: o
comportamento e os nomes são os de antes.
"""

from __future__ import annotations

from typing import Any, Callable

from core.editor import area_de_transferencia as area_mod
from core.editor import modelo
from core.editor.modelo import Paragrafo, Pessoa
from ui.editor import atalhos as atalhos_mod
from ui.editor.janela_comum import IDIOMAS, _palavras_do_capitulo
from ui.editor.texto_rico import TextoRico


class _FerramentasMixin:
    """Os métodos de `JanelaDoEditor` deste módulo (a classe os herda)."""

    def clipes_comando(self) -> Any:
        """`Ctrl+Shift+J`: mostra a barra de clipes (a ED-07 a desenha) e leva o foco ao primeiro."""
        if self.editor_ativo() is None:
            raise ValueError("Nenhuma aba aberta.")
        if self.barra_de_clipes is None:
            from ui.editor.clipes import BarraDeClipes

            self.barra_de_clipes = BarraDeClipes(self.barras, self.clipes, self.aplicar_clipe)
        if not self.barra_de_clipes.winfo_ismapped():
            self.barra_de_clipes.pack(side="top", fill="x")
        botoes = self.barra_de_clipes.botoes
        if botoes:
            botoes[0].focus_set()
        return self.barra_de_clipes

    def aplicar_clipe(self, clipe: Any) -> str:
        """No código, o texto do clipe; no texto, o fragmento vira modelo (`blocos_do_xhtml`) — AC-ED08-9."""
        if self.modo_atual() == "codigo":
            return self._codigo().aplicar_clipe(clipe)
        editor = self._texto_ativo()
        selecao = editor.selecao()
        conteudo = editor.texto.get(*selecao) if selecao else ""
        texto, _cursor = clipe.aplicar(conteudo)
        blocos, avisos = area_mod.blocos_do_xhtml(texto, self.aba_ativa().arquivo if self.aba_ativa() else "")
        for aviso in avisos:
            self.log.info("clipe: %s", aviso)
        if not blocos:
            raise ValueError("o clipe não produziu nenhum bloco")
        if selecao:
            editor.apagar_selecao()
        if len(blocos) == 1 and isinstance(blocos[0], Paragrafo) and not isinstance(blocos[0], modelo.Titulo) \
                and editor.objeto_no_cursor() is None:
            editor.inserir_trechos(blocos[0].trechos)
        else:
            editor.inserir_blocos(blocos)
        return texto

    def _itens_de_clipes(self) -> list[tuple[str, Callable[[], Any] | None]]:
        return [(f"{c.grupo}: {c.nome}", (lambda c=c: self.executar("aplicar_clipe", c))) for c in self.clipes]

    def _itens_recentes(self) -> list[tuple[str, Callable[[], Any] | None]]:
        return [(c, (lambda c=c: self.executar("abrir", c))) for c in self.recentes.lista()]

    # -- livro, ferramentas, ajuda -------------------------------------------

    def metadados(self, titulo: str | None = None, autor: str | None = None, idioma: str | None = None) -> Any:
        projeto = self._exigir_projeto()
        md = projeto.livro.metadados
        if titulo is None:
            resposta = self.caixas.formulario("Metadados", [
                ("titulo", "Título:", md.titulo), ("autor", "Autor:", md.autores[0].nome if md.autores else ""),
                ("idioma", "Idioma:", md.idioma)], {"idioma": IDIOMAS},
                "Capa, editora, coleção e o resto do OPF chegam na ED-08.")
            if resposta is None:
                return None
            titulo, autor, idioma = resposta["titulo"], resposta["autor"], resposta["idioma"]
        titulo = (titulo or "").strip()
        if not titulo:
            raise ValueError("o livro precisa de um título")
        md.titulo = titulo
        if idioma:
            md.idioma = idioma.strip()
        autor = (autor or "").strip()
        if autor:
            if md.autores:
                md.autores[0].nome = autor
            else:
                md.autores.append(Pessoa(nome=autor))
        elif md.autores:
            md.autores.pop(0)
        projeto.marcar_sujo()
        self.log.info("Metadados: %s — %s (%s).", md.titulo, autor or "sem autor", md.idioma)
        self.atualizar()
        return md

    def contagem(self) -> dict[str, int]:
        projeto = self._exigir_projeto()
        aba = self.aba_ativa()
        capitulo = self._palavras_da_aba(aba) if aba is not None else 0
        self._sincronizar_tudo()
        livro = sum(_palavras_do_capitulo(c) for c in projeto.livro.capitulos)
        saida = {"capitulo": capitulo, "livro": livro, "capitulos": len(projeto.livro.capitulos)}
        self.status(f"{capitulo:,} palavras neste capítulo; {livro:,} no livro.".replace(",", "."))
        self.caixas.informar(f"Capítulo atual: {capitulo:,} palavras\nLivro: {livro:,} palavras em "
                             f"{len(projeto.livro.capitulos)} capítulos".replace(",", "."), "Contagem de palavras")
        return saida

    def atalhos(self) -> str:
        texto = atalhos_mod.texto_de_ajuda()
        self.caixas.texto("Atalhos de teclado", texto)
        return texto

    def dialeto(self) -> str:
        from core.editor import dialeto as dialeto_mod

        linhas = ["O dialeto do livro (SPEC_EDITOR §6)", "",
                  "O modo texto edita só este vocabulário; o resto vira ilha (editável no modo código, F11).", "",
                  "Estilos de parágrafo:"]
        for nome, (elemento, classe, docx) in dialeto_mod.ESTILOS_DE_PARAGRAFO.items():
            seletor = elemento + (f".{classe}" if classe else "")
            linhas.append(f"  {nome:20s} {seletor:24s} (DOCX: {docx})")
        linhas += ["", "Estilos de caractere:"]
        for nome, (classe, docx) in dialeto_mod.ESTILOS_DE_CARACTERE.items():
            linhas.append(f"  {nome:20s} span.{classe:18s} (DOCX: {docx})")
        linhas += ["", "Blocos: parágrafo, título 1–6, lista, tabela, figura, diagrama (div.diagrama com o FEN em",
                   "data-fen), citação, separador, quebra de página, marca de página, nota de rodapé e de fim.",
                   "Trechos: negrito, itálico, sublinhado, tachado, versalete, sobrescrito, subscrito, código,",
                   "link, referência, nota, lance, NAG, figurina, jogador, abertura."]
        texto = "\n".join(linhas)
        self.caixas.texto("O dialeto do livro", texto)
        return texto

    def sobre(self) -> str:
        texto = ("Editor de livro do PyBoxEditor\n\nModo texto (à maneira do WordPad e do Word) e modo código "
                 "(à maneira do Sigil), sobre o mesmo livro; salva EPUB 3.\n\n"
                 "Fases prontas: ED-00, ED-01, ED-02, ED-03, ED-04, ED-05, ED-05b, ED-06, ED-06b, ED-07, ED-08, ED-09, "
                 "ED-09b, ED-10, ED-11, ED-12, ED-13.")
        self.caixas.informar(texto, "Sobre o editor de livro")
        return texto

    # -- ED-06: ir para, símbolos, código Unicode, estatísticas, léxicos ----------------

    def lexicos(self) -> Any:
        """Os léxicos da ortografia deste livro (um por idioma, com o dicionário ao lado do EPUB)."""
        from core.editor.ortografia import Lexicos

        projeto = self._exigir_projeto()
        caminho = projeto.caminho or None
        if self._lexicos_cache is None or self._lexicos_cache[0] != caminho:
            self._lexicos_cache = (caminho, Lexicos(caminho))
        return self._lexicos_cache[1]

    def ir_para(self, tipo: str | None = None, n: int | None = None) -> Any:
        """
        Ir para… (`Ctrl+G`): linha (código), bloco (texto), diagrama, figura, tabela, página
        do impresso ou capítulo (AC-ED06-4). Sem argumentos, pergunta.
        """
        from core.editor import busca as busca_mod

        projeto = self._exigir_projeto()
        aba = self.aba_ativa()
        if aba is None:
            raise ValueError("Nenhuma aba aberta.")
        modo = self.modo_atual()
        tipos = ([("linha", "Linha")] if modo == "codigo" else [("bloco", "Bloco")]) + [
            ("diagrama", "Diagrama"), ("figura", "Figura"), ("tabela", "Tabela"), ("pagina", "Página do impresso"),
            ("capitulo", "Capítulo")]
        if tipo is None:
            resposta = self.caixas.ir_para(tipos, tipos[0][0], 1)
            if resposta is None:
                return None
            tipo, n = resposta
        n = int(n if n is not None else 1)
        if tipo == "linha":
            editor = self._codigo()
            total = int(editor.texto.index("end-1c").split(".")[0])
            if not 1 <= n <= total:
                raise ValueError(f"a linha precisa estar entre 1 e {total}")
            editor.ir_para(n)
            editor.foco()
            return n
        destino = busca_mod.destino(projeto.livro, tipo, n, aba.arquivo if aba.tipo == "capitulo" else "")
        if destino is None:
            rotulo = dict(tipos).get(tipo, tipo)
            raise ValueError(f"não há {rotulo.lower()} {n} no livro")
        alvo = self.abrir_capitulo(destino.arquivo)
        if destino.bloco_id and alvo.widget is not None:
            if isinstance(alvo.widget, TextoRico):
                if destino.bloco_id in alvo.widget.ordem:
                    bloco = alvo.widget.modelo_de(destino.bloco_id)
                    if isinstance(bloco, Paragrafo):
                        alvo.widget.ir_para(destino.bloco_id, destino.deslocamento)
                    else:
                        alvo.widget.selecionar_objeto(destino.bloco_id)
                        alvo.widget.texto.see("insert")
            else:
                indice = alvo.widget.texto.search(f'id="{destino.bloco_id}"', "1.0")
                if indice:
                    alvo.widget.ir_para(int(indice.split(".")[0]))
        alvo.widget.foco()
        self.status(f"Ir para: {destino.endereco}")
        return destino

    def inserir_simbolo(self, caractere: str | None = None) -> str | None:
        """Inserir → Símbolo…: a caixa de símbolos; o escolhido entra no editor ativo."""
        if self.editor_ativo() is None:
            raise ValueError("Nenhuma aba aberta.")
        if caractere is None:
            caractere = self.caixas.simbolo()
            if not caractere:
                return None
        self.inserir_texto(caractere)
        return caractere

    def codigo_unicode(self) -> str | None:
        """`Ctrl+Shift+X`: o hexadecimal antes do cursor vira o caractere, e o caractere vira o código."""
        from core.editor import simbolos as simbolos_mod

        texto = self._texto_ativo()
        bloco_id, desloc = texto.posicao()
        if bloco_id is None:
            raise ValueError("o cursor precisa estar num bloco de texto")
        bloco = texto.modelo_de(bloco_id)
        if not isinstance(bloco, Paragrafo) and bloco_id not in texto.ordem:
            raise ValueError("o cursor precisa estar num parágrafo")
        antes = modelo.texto_de(bloco)[:desloc] if bloco is not None else ""
        if texto.selecao():
            antes = texto.texto.get(*texto.selecao())
            desloc = texto.posicao_de(texto.selecao()[1])[1]
        resultado = simbolos_mod.alternar(antes)
        if resultado is None:
            raise ValueError("não há nada antes do cursor para converter")
        quantos, novo = resultado
        texto.selecionar(desloc - quantos, desloc, bloco_id)
        texto.apagar_selecao()
        texto.inserir(novo)
        self.status(f"{antes[-quantos:]!r} → {novo!r}")
        return novo

    def estatisticas(self) -> Any:
        """Ferramentas → Estatísticas do livro…: a contagem do modelo, por capítulo e no total."""
        from core.editor import estatisticas as estatisticas_mod

        projeto = self._exigir_projeto()
        self._sincronizar_tudo()
        total = estatisticas_mod.contar_livro(projeto.livro)
        linhas = [f"{projeto.nome}", ""] + total.linhas() + ["", "Por capítulo:"]
        for cap in projeto.livro.capitulos:
            c = estatisticas_mod.contar_capitulo(cap)
            linhas.append(f"  {cap.arquivo}: {c.palavras} palavras, {c.caracteres} caracteres, {c.blocos} blocos")
        if total.avisos:
            linhas += ["", "Avisos:"] + [f"  {a}" for a in total.avisos]
        self.caixas.texto("Estatísticas do livro", "\n".join(linhas), monoespaco=False)
        self.status(f"{total.palavras:,} palavras no livro".replace(",", "."))
        return total
