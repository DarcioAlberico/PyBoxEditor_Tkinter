"""
O que a janela do editor insere e opera no texto: links, âncoras, imagens, tabelas, ilhas e
notas, dividir e juntar capítulos, a ação principal de um objeto, os links e destinos, e a
conferência do XHTML (bem formado, consertar, reformatar).

Saiu do `ui/editor/janela.py` na PD-35, como mixin que `JanelaDoEditor` herda: o
comportamento e os nomes são os de antes.
"""

from __future__ import annotations

import os
import posixpath
import re
from typing import Any

from core.editor import area_de_transferencia as area_mod
from core.editor import epub, livro_ops, modelo, xhtml
from core.editor.modelo import Capitulo, Celula, Diagrama, Figura, IlhaBruta, Paragrafo, Recurso, Tabela, Trecho
from ui.editor.abas import Aba
from ui.editor.codigo import EditorDeCodigo
from ui.editor.janela_comum import _RE_ID
from ui.editor.resultados import Resultado
from ui.editor.tabela import GradeDeTabela
from ui.editor.texto_rico import TextoRico


class _InserirMixin:
    """Os métodos de `JanelaDoEditor` deste módulo (a classe os herda)."""

    # -- modo código ------------------------------------------------------

    def inserir_link(self, href: str | None = None, rotulo: str | None = None) -> None:
        """Link… (`Ctrl+K`): no texto, na seleção ou como texto novo (§8.9); no código, `<a href>`."""
        if self.modo_atual() == "texto":
            editor: Any = self._texto_ativo()
            selecao = editor.selecao()
            inicial = editor.texto.get(*selecao) if selecao else ""
            atual = editor.link_no_cursor() or ""
        else:
            editor = self._codigo()
            selecao = editor.selecao()
            inicial = editor.texto.get(*selecao) if selecao else ""
            atual = ""
        if href is None:
            resposta = self.caixas.formulario("Inserir link", [("href", "Destino (href):", atual),
                                                               ("rotulo", "Texto do link:", inicial)])
            if resposta is None:
                return None
            href, rotulo = resposta["href"].strip(), resposta["rotulo"]
            if not href:
                raise ValueError("o link precisa de um destino (href)")
            rotulo = rotulo or None
        if isinstance(editor, TextoRico):
            editor.inserir_link(href, rotulo if not selecao else None)
        else:
            editor.inserir_link(href, rotulo)

    def inserir_ancora(self, id_: str | None = None) -> str | None:
        """Âncora (id)…: no texto, o `id` persistente do bloco do cursor (§8.9); no código, um `id="…"`."""
        if id_ is None:
            atual = ""
            if self.modo_atual() == "texto":
                bloco = self._texto_ativo().modelo_de(self._texto_ativo().bloco_atual() or "")
                atual = bloco.id if bloco is not None and bloco.id_persistente else ""
            id_ = self.caixas.pedir_texto("Inserir âncora", "id:", atual)
            if id_ is None:
                return None
        id_ = id_.strip()
        if not re.fullmatch(r"[^\W\d][\w.:-]*", id_):
            raise ValueError(f"id inválido: {id_!r} — comece por letra, sem espaços")
        if self.modo_atual() == "texto":
            texto = self._texto_ativo()
            bloco_id = texto.bloco_atual()
            if bloco_id is None:
                raise ValueError("o cursor precisa estar num bloco")
            texto.definir_id(bloco_id, id_)
            self.painel_de_propriedades.atualizar(forcar=True)
            return id_
        self._codigo().inserir_id(id_)
        return id_

    def inserir_imagem(self, caminho: str | None = None, alt: str | None = None) -> str | None:
        """
        Imagem…: no texto, um arquivo de imagem vira recurso do livro (em `Images/`) e uma
        `Figura` no cursor (§8.7); um recurso que já está no livro entra direto. No código,
        um `<img>` de um recurso do livro. Devolve o href do recurso.
        """
        projeto = self._exigir_projeto()
        aba = self.aba_ativa()
        assert aba is not None
        imagens = [c for c, r in projeto.livro.recursos.items() if r.tipo_mime.startswith("image/")]
        if self.modo_atual() == "codigo":
            editor = self._codigo()
            if caminho is None:
                if not imagens:
                    raise ValueError("o livro não tem imagens (Livro → Adicionar arquivo… chega na ED-08)")
                indice = self.caixas.escolher("Inserir imagem", "Imagem do livro:", imagens, "Inserir")
                if indice is None:
                    return None
                caminho = imagens[indice]
                alt = self.caixas.pedir_texto("Inserir imagem", "Texto alternativo (alt):", "") or ""
            relativo = posixpath.relpath(caminho, posixpath.dirname(aba.arquivo) or ".")
            editor.inserir_imagem(relativo, alt or "")
            return caminho
        texto = self._texto()
        if caminho is None:
            caminho = self.caixas.abrir_imagem(self._preferencia("diretorios", {}).get("imagens", ""))
            if not caminho:
                return None
            alt = self.caixas.pedir_texto("Inserir imagem", "Texto alternativo (alt):", "")
            if alt is None:
                return None
        if caminho in imagens:
            href = caminho
        else:
            caminho = os.path.abspath(os.fspath(caminho))
            if not os.path.isfile(caminho):
                raise ValueError(f"o arquivo não existe: {caminho}")
            tipo = epub.tipo_mime_de(caminho)
            if not tipo.startswith("image/"):
                raise ValueError(f"{os.path.basename(caminho)} não é uma imagem (PNG, JPEG, GIF ou SVG)")
            with open(caminho, "rb") as f:
                dados = f.read()
            pasta = epub.pasta_de_imagens(projeto.livro)
            href = livro_ops.nome_livre(projeto.livro, f"{pasta}/{os.path.basename(caminho)}")
            projeto.livro.recursos[href] = Recurso(caminho=href, tipo_mime=tipo, dados=dados)
            projeto.marcar_sujo()
            self.atualizar_navegador()
            self._gravar_preferencia("diretorios", {**self._preferencia("diretorios", {}),
                                                   "imagens": os.path.dirname(caminho)})
            self.log.info("Imagem adicionada ao livro: %s (%d bytes).", href, len(dados))
        texto.inserir_objeto(Figura(recurso=href, alt=(alt or "").strip()))
        if not (alt or "").strip():
            self._avisar_alt_vazio(href)
        self.painel_de_propriedades.atualizar(forcar=True)
        return href

    def _avisar_alt_vazio(self, href: str) -> None:
        self.log.warning("%s: figura sem texto alternativo (alt) — preencha em Propriedades.", href)
        self.status(f"{posixpath.basename(href)}: sem alt — preencha o texto alternativo em Propriedades.")

    def dividir_capitulo(self) -> str | None:
        """
        Dividir capítulo aqui. No texto (`Ctrl+Shift+Enter`), por `livro_ops.dividir` antes
        do bloco do cursor (um parágrafo é partido nele); no código (`Ctrl+Enter`), o texto
        depois do cursor vira o capítulo novo (§9.5). As abas e o sumário são recarregados.
        """
        projeto = self._exigir_projeto()
        aba = self.aba_ativa()
        assert aba is not None
        if aba.modo == "texto":
            return self._dividir_no_texto(aba)
        editor = self._codigo()
        partes = editor.dividir_no_cursor()
        if partes is None:
            raise ValueError("não dá para dividir aqui: o cursor precisa estar no corpo, entre blocos")
        antes, depois = partes
        cap = self._capitulo_da_aba(aba)
        cap.texto_cru = antes
        novo_nome = livro_ops.nome_livre(projeto.livro, cap.arquivo)
        novo = Capitulo(arquivo=novo_nome, texto_cru=depois, folhas=list(cap.folhas), idioma=cap.idioma,
                        namespaces=dict(cap.namespaces), linear=cap.linear)
        projeto.livro.capitulos.insert(projeto.livro.capitulos.index(cap) + 1, novo)
        editor.carregar(antes)
        projeto.marcar_sujo()
        self.atualizar_navegador()
        self.log.info("Dividido: %s → %s.", cap.arquivo, novo_nome)
        self.abrir_capitulo(novo_nome, modo="codigo")
        return novo_nome

    def _dividir_no_texto(self, aba: Aba) -> str:
        projeto = self._exigir_projeto()
        texto = self._texto()
        if texto.em_nota():
            raise ValueError("o cursor está na faixa de notas: dividir se faz no corpo do capítulo (Esc)")
        bloco_id, desloc = texto.posicao()
        if bloco_id is None:
            raise ValueError("o cursor precisa estar num bloco")
        bloco = texto.modelo_de(bloco_id)
        if isinstance(bloco, Paragrafo) and 0 < desloc < len(modelo.texto_de(bloco)):
            texto.enter()
            bloco_id = texto.bloco_atual()
        ordem = texto.ordem_do_capitulo
        i = ordem.index(bloco_id) if bloco_id in ordem else 0
        if i == 0:
            raise ValueError("o cursor está no primeiro bloco: não há o que deixar no capítulo de cima")
        self._sincronizar_aba(aba)
        novo_nome = livro_ops.dividir(projeto.livro, aba.arquivo, i)
        projeto.marcar_sujo()
        self._recarregar_aba(aba)
        self.atualizar_navegador()
        self.atualizar_sumario()
        self.log.info("Dividido: %s → %s (antes do bloco %d).", aba.arquivo, novo_nome, i + 1)
        self.abrir_capitulo(novo_nome)
        return novo_nome

    def juntar_com_anterior(self) -> str:
        """Livro → Juntar com o anterior (`livro_ops.juntar`): a aba do que entrou fecha; a do alvo recarrega."""
        projeto = self._exigir_projeto()
        aba = self.aba_ativa()
        if aba is None or aba.tipo != "capitulo":
            raise ValueError("abra o capítulo que vai se juntar ao anterior")
        self._sincronizar_tudo()
        alvo = livro_ops.juntar(projeto.livro, aba.arquivo)
        projeto.marcar_sujo()
        self.abas.fechar(aba)
        aba_do_alvo = self.abas.por_arquivo(alvo)
        if aba_do_alvo is not None:
            self._recarregar_aba(aba_do_alvo)
        self.atualizar_navegador()
        self.atualizar_sumario()
        self.log.info("Juntado: %s → %s.", aba.arquivo, alvo)
        self.abrir_capitulo(alvo)
        return alvo

    def _recarregar_aba(self, aba: Aba) -> None:
        """O widget da aba redesenhado do modelo (depois de `livro_ops` mexer no capítulo)."""
        if self.projeto is None or aba.widget is None:
            return
        cap = self.projeto.livro.capitulo(aba.arquivo)
        if cap is None:
            return
        if isinstance(aba.widget, TextoRico):
            if cap.texto_cru is not None:
                cap.blocos, cap.notas = list(xhtml.ler(cap.texto_cru, cap.arquivo).blocos), []
            aba.widget.carregar(cap)
            aba.widget._sujo = True
        elif isinstance(aba.widget, EditorDeCodigo):
            texto = cap.texto_cru if cap.texto_cru is not None else \
                xhtml.escrever(cap, pasta_de_imagens=epub.pasta_de_imagens(self.projeto.livro))
            aba.widget.carregar(texto)
        self.abas.rotular(aba)

    # -- objetos, notas, propriedades, links (ED-04) -----------------------------

    def inserir_tabela(self, filas: int | None = None, colunas: int | None = None,
                       cabecalho: bool = False) -> str | None:
        """Inserir → Tabela…: uma tabela vazia no cursor, e o foco na primeira célula (§8.6)."""
        texto = self._texto()
        if filas is None or colunas is None:
            resposta = self.caixas.tabela()
            if resposta is None:
                return None
            filas, colunas, cabecalho = resposta
        filas, colunas = int(filas), int(colunas)
        if filas < 1 or colunas < 1:
            raise ValueError("a tabela precisa de pelo menos uma fila e uma coluna")
        tabela = Tabela(filas=[[Celula(blocos=[], cabecalho=bool(cabecalho and f == 0)) for _ in range(colunas)]
                               for f in range(filas)], primeira_fila_cabecalho=bool(cabecalho))
        texto.inserir_bloco_no_cursor(tabela)
        grade = texto.widget_do_objeto(tabela.id)
        if isinstance(grade, GradeDeTabela):
            grade.entrar(0, 0)
        self.painel_de_propriedades.atualizar(forcar=True)
        return tabela.id

    def tabela_excluir(self) -> bool:
        texto = self._texto()
        grade = self._grade()
        texto.selecionar_objeto(grade.tabela.id)
        texto.foco()
        return texto.apagar_selecao()

    def inserir_ilha(self, xhtml_texto: str | None = None) -> list[str]:
        """Inserir → Ilha de XHTML…: o fragmento do mini-editor entra como ilha (ou como dialeto, se couber)."""
        editor = self._texto_ativo()
        if xhtml_texto is None:
            xhtml_texto = self.caixas.ilha("", "Inserir ilha de XHTML")
            if xhtml_texto is None:
                return []
        blocos, avisos = area_mod.blocos_do_xhtml(xhtml_texto, self.aba_ativa().arquivo if self.aba_ativa() else "")
        for aviso in avisos:
            self.log.info("ilha: %s", aviso)
        if not blocos:
            raise ValueError("o fragmento não tem nenhum bloco")
        if len(blocos) == 1 and isinstance(blocos[0], Paragrafo) and not isinstance(blocos[0], modelo.Titulo) \
                and editor.objeto_no_cursor() is None:
            editor.inserir_trechos(blocos[0].trechos)
            return [editor.bloco_atual() or ""]
        return editor.inserir_blocos(blocos)

    def editar_ilha(self, xhtml_texto: str | None = None) -> bool:
        """A ação principal da ilha (bloco ou inline): o mini-editor; o resultado volta ao texto."""
        editor = self._texto_ativo()
        alvo = editor.alvo_das_propriedades()
        if alvo["tipo"] not in ("ilha", "ilha_inline"):
            raise ValueError("o cursor precisa estar sobre uma ilha de XHTML")
        if xhtml_texto is None:
            xhtml_texto = self.caixas.ilha(alvo["campos"]["xhtml"], "Editar ilha de XHTML")
            if xhtml_texto is None:
                return False
        editor.aplicar_propriedades(alvo, {"xhtml": xhtml_texto})
        self.painel_de_propriedades.atualizar(forcar=True)
        return True

    def apagar_nota(self, nota_id: str | None = None) -> bool:
        texto = self._texto_ativo()
        nota_id = nota_id or texto.nota_no_cursor() or texto.em_nota()
        if not nota_id:
            raise ValueError("o cursor precisa estar numa referência de nota ou na nota")
        return texto.apagar_nota(nota_id)

    def propriedades_do_objeto(self) -> dict[str, Any]:
        """`Alt+Enter`: o painel Propriedades (visível) com o objeto ou parágrafo do cursor, e o foco nele."""
        self._texto()
        if not self.paineis["propriedades"].visivel:
            self.mostrar_painel("propriedades", True)
        self.original.mostrar_propriedades()          # a aba das Propriedades à frente (ED-27)
        alvo = self.painel_de_propriedades.atualizar(forcar=True)
        self.painel_de_propriedades.foco()
        return alvo

    def acao_principal(self, objeto: Any) -> str:
        """
        `Enter` sobre um objeto (§7.4): tabela → primeira célula; ilha → mini-editor;
        diagrama → editor de posição (ED-05); os demais → propriedades.
        """
        texto = self._texto()
        if isinstance(objeto, Tabela):
            grade = texto.widget_do_objeto(objeto.id)
            if isinstance(grade, GradeDeTabela):
                grade.entrar(0, 0)
                return "tabela"
        if isinstance(objeto, (IlhaBruta, Trecho)):
            self.editar_ilha()
            return "ilha"
        if isinstance(objeto, Diagrama):
            texto.selecionar_objeto(objeto.id)
            self.executar("editar_posicao")
            return "diagrama"
        self.propriedades_do_objeto()
        return "propriedades"

    def _acao_das_propriedades(self, nome: str, alvo: dict[str, Any]) -> Any:
        """Os botões de ação do painel Propriedades."""
        if nome == "seguir_link":
            return self.executar("seguir_link")
        if nome == "ir_para_nota":
            texto = self._texto()
            texto.ir_para_nota(alvo["id"])
            return alvo["id"]
        if nome == "entrar_na_tabela":
            grade = self._texto().widget_do_objeto(alvo["id"])
            if isinstance(grade, GradeDeTabela):
                grade.entrar(0, 0)
            return alvo["id"]
        if nome == "editar_ilha":
            return self.executar("editar_ilha")
        if nome == "editar_posicao":
            self._texto().selecionar_objeto(alvo["id"])
            return self.executar("editar_posicao")
        if nome == "limpar_suspeita":
            feito = self._texto().limpar_suspeita(alvo["id"])
            self.painel_de_propriedades.atualizar(forcar=True)
            self.status("Bloco marcado como revisto" if feito else "O bloco não estava marcado como suspeito")
            return feito
        return None

    def descrever_suspeita(self, bloco: Any) -> tuple[list[str], list[str]]:
        """
        `(motivos, leituras)` de um bloco suspeito (ED-11, §10.6.5): as frases e as linhas com as
        duas leituras vêm do documento editorial do projeto; sem ele, os códigos do `data-suspeito`.
        """
        codigos = str(getattr(bloco, "extras", {}).get("data-suspeito", "")).split()
        motivos, leituras = list(codigos), []
        documento = self.projeto.documento_editorial if self.projeto is not None else None
        origem = getattr(bloco, "origem", None)
        if documento is None or origem is None:
            return motivos, leituras
        for page in documento.pages:
            if page.page_id != origem.page_id:
                continue
            block = next((b for b in page.blocks if b.id == origem.bloco_id), None)
            if block is None:
                break
            frases = [str(f) for f in block.metadata.get("motivos") or []]
            motivos = frases or motivos
            evidencias = {e.id: e for e in page.evidence}
            for linha in block.metadata.get("linhas") or []:
                leituras.append(str(linha.get("texto", "")))
                evidencia = evidencias.get(str(linha.get("evidence_id", "")))
                for alternativa in (evidencia.alternatives if evidencia is not None else []):
                    papel = alternativa.metadata.get("papel") or alternativa.source
                    leituras.append(f"  {papel}: {alternativa.text}")
                if evidencia is not None and evidencia.diagnostics:
                    leituras.append("  motivos: " + "; ".join(evidencia.diagnostics))
            break
        return motivos, leituras

    def _resolver_destino(self, href: str, de_arquivo: str) -> tuple[str, str]:
        """`(arquivo, âncora)` de um href interno relativo ao OPF, ou `#id` do próprio capítulo."""
        arquivo, _, ancora = href.partition("#")
        if not arquivo:
            arquivo = de_arquivo
        return posixpath.normpath(arquivo), ancora

    def destino_existe(self, href: str, de_arquivo: str | None = None) -> bool:
        """Um link interno aponta para um capítulo (e um `id`) que existe? (INV-02; AC-ED04-4)"""
        if self.projeto is None or not href:
            return True
        if "://" in href or href.startswith(("mailto:", "data:")):
            return True
        aba = self.aba_ativa()
        arquivo, ancora = self._resolver_destino(href, de_arquivo or (aba.arquivo if aba else ""))
        livro = self.projeto.livro
        cap = livro.capitulo(arquivo)
        if cap is None:
            return livro.recurso(arquivo) is not None and not ancora
        if not ancora:
            return True
        aba_do_cap = self.abas.por_arquivo(arquivo)
        if aba_do_cap is not None and isinstance(aba_do_cap.widget, TextoRico):
            widget = aba_do_cap.widget
            if widget.modelo_de(ancora) is not None or ancora in widget.ids_das_notas():
                return True
            return any(b.id == ancora for b in modelo.blocos_do_capitulo(widget.sincronizar()))
        if cap.texto_cru is not None:
            return ancora in _RE_ID.findall(cap.texto_cru)
        return any(b.id == ancora for b in modelo.blocos_do_capitulo(cap)) or cap.nota(ancora) is not None

    def seguir_link(self) -> str | None:
        """
        Editar → Seguir link: um link externo abre no navegador; `arquivo#id` troca de aba e
        vai ao bloco (§8.9). Destino inexistente: em vermelho no painel, em Resultados, e erro.
        """
        aba = self.aba_ativa()
        if aba is None:
            raise ValueError("Nenhuma aba aberta.")
        if aba.modo == "codigo":
            self._codigo().ir_ao_alvo()
            return None
        texto = self._texto_ativo()
        href = texto.link_no_cursor()
        if not href:
            raise ValueError("o cursor não está sobre um link")
        if "://" in href or href.startswith("mailto:"):
            self.abrir_url(href)
            self.log.info("Link externo: %s", href)
            return href
        if href.startswith("data:"):
            raise ValueError("um link data: não se segue")
        arquivo, ancora = self._resolver_destino(href, aba.arquivo)
        if not self.destino_existe(href, aba.arquivo):
            self.painel_de_propriedades.atualizar(forcar=True)
            bloco_id, desloc = texto.posicao()
            self.resultados.definir([Resultado(aba.arquivo, "link", f"destino inexistente: {href}",
                                               {"bloco": bloco_id or "", "deslocamento": desloc})],
                                    "Links quebrados")
            self.log.warning("%s: link para destino inexistente: %s", aba.arquivo, href)
            raise ValueError(f"o destino {href!r} não existe no livro")
        self.ir_para_destino(f"{arquivo}#{ancora}" if ancora else arquivo)
        return href

    def bem_formado(self) -> Any:
        editor = self._codigo()
        aba = self.aba_ativa()
        assert aba is not None
        if editor.linguagem != "xhtml":
            raise ValueError("bem-formado é para XHTML; para CSS use Reformatar CSS")
        erro = editor.verificar_bem_formado()
        if erro is None:
            self.validacao.definir([], "Bem-formado")
            self.status(f"{aba.nome}: bem-formado.")
            self.log.info("%s: bem-formado.", aba.nome)
        else:
            self._relatar_erro_de_xhtml(aba, erro)
            editor.ir_para(erro.linha, erro.coluna)
        return erro

    def consertar(self) -> list[str]:
        editor = self._codigo()
        aba = self.aba_ativa()
        assert aba is not None
        avisos = editor.consertar()
        for aviso in avisos:
            self.log.info("%s: consertar: %s", aba.nome, aviso)
        self.status(f"{aba.nome}: {len(avisos)} conserto(s).")
        return avisos

    def reformatar(self) -> Any:
        editor = self._codigo()
        aba = self.aba_ativa()
        assert aba is not None
        erro = editor.reformatar()
        if erro is not None:
            self._relatar_erro_de_xhtml(aba, erro)
            editor.ir_para(erro.linha, erro.coluna)
        else:
            self.status(f"{aba.nome}: reformatado.")
        return erro
