"""
As operações de livro na janela (ED-08; SPEC_EDITOR §9 tabela, §9.5–§9.8, §10.1): o menu
Livro inteiro (capa, sumário, semântica, marcos, folhas, arquivos, renomear, excluir,
mover, ordenar, abrir com…), os relatórios, a validação com o `epubcheck`, as duas
limpezas, a prévia (`F12`), "Sumário como página", "Folhas de estilo do livro…" e os
metadados completos.

Cada comando descobre o **alvo** pelo navegador (o arquivo focado) ou, sem ele, pela aba
ativa; muda o modelo por `core/editor/livro_ops.py`; e recarrega o que está na tela —
navegador, sumário, as abas do que mudou. O que precisa perguntar passa por
`janela.caixas`, que o teste troca. "Abrir com…" exporta o arquivo para uma pasta
temporária, lança o programa (`lancador`, injetável) e vigia o arquivo: quando ele muda
no disco, volta para o livro.
"""

from __future__ import annotations

import os
import posixpath
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from typing import Any, Callable, Sequence

from core.editor import epub, livro_ops, relatorios, sumario as core_sumario, validacao, xhtml
from core.editor.modelo import Recurso
from ui.editor import metadados as metadados_ui
from ui.editor.resultados import Resultado

RELATORIOS = relatorios.RELATORIOS
INTERVALO_DA_VIGIA_MS = 1500


def _lancar_padrao(caminho: str, programa: str = "") -> None:
    """Abre `caminho` no programa dado, ou no associado pelo sistema."""
    if programa:
        subprocess.Popen([programa, caminho])
    elif sys.platform.startswith("win"):
        os.startfile(caminho)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", caminho])
    else:
        subprocess.Popen(["xdg-open", caminho])


#: Um capítulo aberto em texto com ao menos esta fração do texto dentro de ilhas ganha o aviso da limpeza
#: (e ao menos `MINIMO_DE_ILHA` caracteres: uma âncora solta não conta).
LIMIAR_DE_ILHAS = 0.3
MINIMO_DE_ILHA = 40


class OperacoesDoLivro:
    def __init__(self, janela: Any):
        self.j = janela
        self.lancador: Callable[[str, str], Any] = _lancar_padrao
        self.correr_epubcheck: Any = subprocess.run          # injetável: o teste não precisa do Java
        self.vigiados: dict[str, tuple[str, float]] = {}      # caminho temporário → (href, mtime)
        self._vigia_id: str | None = None
        self._pasta_temporaria: str | None = None
        #: O resultado da última validação, quando a tarefa dela concluiu (RG-13, R-18).
        self.ultima_validacao: Any = None
        j = self
        self.comandos: dict[str, Callable[..., Any]] = {
            "abrir_do_navegador": j.abrir_do_navegador, "reordenar_capitulos": j.reordenar_capitulos,
            "capa": j.capa, "sumario_gerar": j.sumario_gerar, "sumario_editar": j.sumario_editar,
            "sumario_gravar": j.sumario_gravar, "sumario_como_pagina": j.sumario_como_pagina,
            "semantica": j.semantica, "marcos": j.marcos, "vincular_folhas": j.vincular_folhas,
            "adicionar_arquivo": j.adicionar_arquivo, "adicionar_copia": j.adicionar_copia,
            "novo_capitulo": j.novo_capitulo, "nova_folha": j.nova_folha, "renomear": j.renomear,
            "renomear_varios": j.renomear_varios, "excluir": j.excluir,
            "juntar_selecionados": j.juntar_selecionados,
            "mover_para_cima": lambda: j.mover(-1), "mover_para_baixo": lambda: j.mover(1),
            "ordenar_por_nome": j.ordenar_por_nome, "abrir_com": j.abrir_com, "metadados": j.metadados,
            "folhas_de_estilo": j.folhas_de_estilo, "validar_epub": j.validar_epub,
            "apagar_recursos": j.apagar_recursos, "apagar_classes": j.apagar_classes, "previa": j.previa,
            # A vista da aba (ED-15): Texto · Código · Dividido (código com a prévia ao lado).
            "modo_texto": lambda: j.vista("texto"), "modo_codigo": lambda: j.vista("codigo"),
            "modo_dividido": lambda: j.vista("dividido"), "limpar_importado": j.limpar_importado,
        }
        self._avisados: set[str] = set()
        for nome in RELATORIOS:
            self.comandos[f"relatorio_{nome}"] = (lambda n=nome: j.relatorio(n))

    # -- o alvo -----------------------------------------------------------------

    def alvo(self, so_capitulo: bool = False) -> str:
        """O href do navegador (focado), senão o da aba ativa; `ValueError` sem nenhum."""
        j = self.j
        projeto = j._exigir_projeto()
        href = j.painel_navegador.selecionado() if hasattr(j, "painel_navegador") else None
        if href is None:
            aba = j.aba_ativa()
            href = aba.arquivo if aba is not None else None
        if not href:
            raise ValueError("escolha um arquivo no navegador (ou abra uma aba)")
        if so_capitulo and projeto.livro.capitulo(href) is None:
            raise ValueError(f"{href} não é um capítulo")
        return href

    def selecionados(self) -> list[str]:
        """Os hrefs escolhidos no navegador (seleção múltipla, ED-22); vazio sem navegador."""
        painel = getattr(self.j, "painel_navegador", None)
        return painel.selecionados() if painel is not None else []

    def juntar_selecionados(self, hrefs: Sequence[str] | None = None) -> str:
        """
        Livro → Juntar os escolhidos no navegador (o "Merge" do Sigil, ED-22): os capítulos
        escolhidos entram no primeiro deles na ordem da espinha. Confirma, porque não se desfaz.
        """
        j = self.j
        projeto = j._exigir_projeto()
        livro = projeto.livro
        hrefs = list(hrefs) if hrefs is not None else [h for h in self.selecionados() if livro.capitulo(h)]
        if len(hrefs) < 2:
            raise ValueError("escolha dois ou mais capítulos no navegador (Ctrl+clique) para juntar")
        if not j.caixas.pergunta(f"Juntar {len(hrefs)} capítulos no primeiro deles?\n"
                                 "(Isto não se desfaz com Ctrl+Z; um ponto de verificação guarda o antes.)",
                                 cancelar=False):
            return ""
        j._sincronizar_tudo()
        self._ponto_antes("antes de juntar capítulos")
        for href in hrefs[1:]:
            aba = j.abas.por_arquivo(href)
            if aba is not None:
                j.abas.fechar(aba)
        alvo = livro_ops.juntar_varios(livro, hrefs)
        self._depois(alvo)
        j.log.info("Juntados %d capítulos em %s.", len(hrefs), alvo)
        j.status(f"{len(hrefs)} capítulos juntados em {alvo}.")
        return alvo

    def _ponto_antes(self, motivo: str) -> None:
        """Um ponto de verificação antes de uma operação de livro que não se desfaz (como a limpeza da ED-15)."""
        try:
            self.j.checkpoint_criar(motivo)
        except Exception as erro:      # noqa: BLE001 — sem ponto (livro nunca salvo), segue avisando (como a ED-15)
            self.j.log.warning("ponto de verificação não criado (%s): %s", motivo, erro)

    def _depois(self, *arquivos: str, sumario: bool = True) -> None:
        """O que toda operação faz no fim: sujo, navegador, sumário, as abas do que mudou, a barra."""
        j = self.j
        projeto = j._exigir_projeto()
        projeto.marcar_sujo()
        j.atualizar_navegador()
        if sumario:
            j.atualizar_sumario()
        for arquivo in arquivos:
            aba = j.abas.por_arquivo(arquivo)
            if aba is not None:
                if projeto.livro.capitulo(arquivo) is None and projeto.livro.recurso(arquivo) is None:
                    j.abas.fechar(aba)
                else:
                    j._recarregar_aba(aba)
        j.atualizar()

    def abrir_do_navegador(self, href: str | None = None) -> Any:
        j = self.j
        href = href or self.alvo()
        livro = j._exigir_projeto().livro
        if href == livro.opf:
            return j.abrir_leitura(href)
        return j.abrir_arquivo(href)

    # -- capa, sumário, semântica, marcos, folhas ----------------------------------

    def capa(self, href_da_imagem: str | None = None) -> str | None:
        """Livro → Capa…: uma imagem do livro (ou do disco) vira a capa, com o invólucro SVG (AC-ED08-4)."""
        j = self.j
        projeto = j._exigir_projeto()
        livro = projeto.livro
        imagens = [c for c, r in livro.recursos.items() if r.tipo_mime.startswith("image/")]
        if href_da_imagem is None:
            escolhido = j.painel_navegador.selecionado()
            if escolhido in imagens:
                href_da_imagem = escolhido
            else:
                opcoes = imagens + ["(uma imagem do disco…)"]
                indice = j.caixas.escolher("Capa", "Imagem da capa:", opcoes, "Definir")
                if indice is None:
                    return None
                if indice == len(imagens):
                    caminho = j.caixas.abrir_imagem(j._preferencia("diretorios", {}).get("imagens", ""))
                    if not caminho:
                        return None
                    href_da_imagem = self._importar_arquivo(caminho)
                else:
                    href_da_imagem = imagens[indice]
        elif href_da_imagem not in livro.recursos and os.path.isfile(href_da_imagem):
            href_da_imagem = self._importar_arquivo(href_da_imagem)
        arquivo = livro_ops.definir_capa(livro, href_da_imagem, titulo="Capa")
        self._depois(arquivo)
        j.log.info("Capa: %s (%s).", href_da_imagem, arquivo)
        j.status(f"Capa: {href_da_imagem}")
        return arquivo

    def sumario_gerar(self, niveis: Sequence[int] | None = None) -> list:
        j = self.j
        projeto = j._exigir_projeto()
        if niveis is None:
            indice = j.caixas.escolher("Gerar sumário", "Dos títulos de nível:", ["1 e 2", "1, 2 e 3", "só 1"], "Gerar")
            if indice is None:
                return projeto.livro.sumario
            niveis = ((1, 2), (1, 2, 3), (1,))[indice]
        j._sincronizar_tudo()
        projeto.livro.sumario = core_sumario.gerar_dos_titulos(projeto.livro, niveis)
        self._depois()
        j.log.info("Sumário gerado dos títulos %s: %d entrada(s).", list(niveis), len(projeto.livro.sumario))
        return projeto.livro.sumario

    def sumario_editar(self) -> list | None:
        """`Ctrl+T`: o editor de sumário; a lista devolvida vira o `Livro.sumario`."""
        j = self.j
        projeto = j._exigir_projeto()
        j._sincronizar_tudo()
        aba = j.aba_ativa()
        destino = ""
        if aba is not None and aba.tipo == "capitulo":
            destino = aba.arquivo
            if aba.modo == "texto" and aba.widget is not None:
                bloco_id = aba.widget.bloco_atual()
                if bloco_id and bloco_id in aba.widget.ordem_do_capitulo:
                    destino = f"{aba.arquivo}#{bloco_id}"
        novo = j.caixas.sumario(projeto.livro.sumario, projeto.livro, destino)
        if novo is None:
            return None
        projeto.livro.sumario = list(novo)
        self._depois()
        j.log.info("Sumário editado: %d entrada(s).", len(projeto.livro.sumario))
        return projeto.livro.sumario

    def sumario_gravar(self) -> str:
        """Livro → Sumário → Gravar: confere os destinos, refaz o `nav.xhtml` (a aba de leitura) e marca sujo."""
        j = self.j
        projeto = j._exigir_projeto()
        j._sincronizar_tudo()
        quebrados = core_sumario.destinos_quebrados(projeto.livro)
        for destino in quebrados:
            j.log.warning("sumário: destino inexistente: %s", destino)
        texto = core_sumario.escrever_nav(projeto.livro)
        aba = j.abas.por_arquivo(projeto.livro.nav)
        if aba is not None and aba.widget is not None:
            aba.widget.texto.configure(state="normal")
            aba.widget.carregar(texto)
            aba.widget.texto.configure(state="disabled")
        self._depois()
        j.status("Sumário gravado no nav.xhtml" + (f" ({len(quebrados)} destino(s) inexistente(s))" if quebrados
                                                  else "") + ".")
        return texto

    def sumario_como_pagina(self, arquivo: str | None = None) -> str:
        """Inserir → Sumário como página do livro: `Text/sumario.xhtml` com `epub:type="toc"` (AC-ED08-2)."""
        j = self.j
        projeto = j._exigir_projeto()
        livro = projeto.livro
        j._sincronizar_tudo()
        if not livro.sumario:
            livro.sumario = core_sumario.gerar_dos_titulos(livro)
        existente = next((c for c in livro.capitulos if c.semantica == "toc"), None)
        if arquivo is None:
            arquivo = existente.arquivo if existente is not None else livro_ops.nome_livre(
                livro, posixpath.join(livro_ops._pasta_de_texto(livro), "sumario.xhtml")
                if livro_ops._pasta_de_texto(livro) else "sumario.xhtml")
        cap = core_sumario.pagina_de_sumario(livro, arquivo)
        if existente is not None and existente.arquivo == arquivo:
            livro.capitulos[livro.capitulos.index(existente)] = cap
        else:
            posicao = 1 if livro.capitulos and livro.capitulos[0].semantica == "cover" else 0
            livro.capitulos.insert(posicao, cap)
        livro_ops.definir_semantica(livro, arquivo, "toc")
        self._depois(arquivo)
        j.abrir_capitulo(arquivo)
        j.log.info("Sumário como página: %s.", arquivo)
        return arquivo

    def semantica(self, tipo: str, href: str | None = None, ligar: bool | None = None) -> str:
        """Livro → Semântica do capítulo ▸: liga (ou desliga, se já era) o `epub:type` e o marco."""
        j = self.j
        projeto = j._exigir_projeto()
        href = href or self.alvo(so_capitulo=True)
        cap = projeto.livro.capitulo(href)
        assert cap is not None
        if ligar is None:
            ligar = cap.semantica != tipo
        j._sincronizar_tudo()
        resultado = livro_ops.definir_semantica(projeto.livro, href, tipo, ligar)
        aba = j.abas.por_arquivo(href)
        if aba is not None and aba.modo == "texto" and aba.widget is not None and aba.widget._capitulo is not None:
            aba.widget._capitulo.semantica = resultado
        self._depois(*([href] if aba is not None and aba.modo == "codigo" else []))
        j.status(f"{href}: semântica {resultado or 'nenhuma'}")
        return resultado

    def itens_de_semantica(self) -> list[tuple[str, Callable[[], Any] | None]]:
        """O submenu Livro → Semântica do capítulo ▸, com ✓ no que o capítulo alvo tem."""
        try:
            href = self.alvo(so_capitulo=True)
        except ValueError:
            return []
        cap = self.j.projeto.livro.capitulo(href)
        atual = cap.semantica if cap is not None else ""
        return [(("✓ " if tipo == atual else "") + rotulo, (lambda t=tipo: self.j.executar("semantica", t)))
                for tipo, rotulo in livro_ops.SEMANTICAS]

    def marcos(self, novos: Sequence[tuple[str, str]] | None = None) -> list[tuple[str, str]]:
        j = self.j
        projeto = j._exigir_projeto()
        livro = projeto.livro
        if novos is None:
            novos = j.caixas.marcos(livro.marcos, livro_ops.SEMANTICAS, [c.arquivo for c in livro.capitulos])
            if novos is None:
                return livro.marcos
        arquivos = {c.arquivo for c in livro.capitulos}
        for tipo, destino in novos:
            if destino.split("#")[0] not in arquivos:
                raise ValueError(f"o marco {tipo} aponta para um capítulo que não existe: {destino}")
        livro.marcos = [(str(t), str(d)) for t, d in novos]
        self._depois(sumario=False)
        j.log.info("Marcos: %s.", ", ".join(t for t, _d in livro.marcos) or "nenhum")
        return livro.marcos

    def vincular_folhas(self, folhas: Sequence[str] | None = None,
                        capitulos: Sequence[str] | str | None = None) -> int:
        """
        Livro → Vincular folhas de estilo…: as folhas marcadas passam a ser as do capítulo alvo
        (`capitulos=None`: o do navegador, ou todos se não há alvo; `"todos"`: todos).
        """
        j = self.j
        projeto = j._exigir_projeto()
        livro = projeto.livro
        css = [c for c, r in livro.recursos.items() if r.tipo_mime == epub.MIME_CSS]
        if not css:
            raise ValueError("o livro não tem folha de estilo (Livro → Nova folha de estilo)")
        if capitulos == "todos":
            capitulos = None
        elif capitulos is None:
            escolhidos = [h for h in self.selecionados() if livro.capitulo(h) is not None]
            if len(escolhidos) > 1:
                capitulos = escolhidos                 # a seleção múltipla do navegador (ED-22)
            else:
                try:
                    capitulos = [self.alvo(so_capitulo=True)]
                except ValueError:
                    capitulos = None
        if folhas is None:
            cap = livro.capitulo(capitulos[0]) if capitulos else None
            marcadas = [k for k, c in enumerate(css) if cap is not None and c in cap.folhas]
            rotulo = (f"Folhas de {capitulos[0]}:" if capitulos else "Folhas de todos os capítulos:")
            indices = j.caixas.marcar_varios("Vincular folhas de estilo", rotulo, css, marcadas, "Vincular")
            if indices is None:
                return 0
            folhas = [css[k] for k in indices]
        j._sincronizar_tudo()
        mudados = livro_ops.vincular_folhas(livro, capitulos, list(folhas))
        self._depois(*(capitulos or [c.arquivo for c in livro.capitulos]), sumario=False)
        j.status(f"Folhas vinculadas em {mudados} capítulo(s).")
        return mudados

    def folhas_de_estilo(self, folhas: Sequence[str] | None = None) -> list[str]:
        """Formatar → Folhas de estilo do livro…: quais (e em que ordem) são as do livro; a primeira é a padrão."""
        j = self.j
        projeto = j._exigir_projeto()
        livro = projeto.livro
        css = [c for c, r in livro.recursos.items() if r.tipo_mime == epub.MIME_CSS]
        if not css:
            raise ValueError("o livro não tem folha de estilo (Livro → Nova folha de estilo)")
        if folhas is None:
            marcadas = [k for k, c in enumerate(css) if c in livro.folhas]
            indices = j.caixas.marcar_varios("Folhas de estilo do livro", "A primeira marcada é a folha padrão "
                                             "(a que o painel Estilos edita):", css, marcadas, "Definir")
            if indices is None:
                return livro.folhas
            folhas = [css[k] for k in indices]
        for folha in folhas:
            if folha not in livro.recursos:
                raise ValueError(f"folha de estilo inexistente: {folha}")
        livro.folhas = list(folhas)
        j._atualizar_painel_de_estilos()
        self._depois(sumario=False)
        return livro.folhas

    # -- arquivos -------------------------------------------------------------------

    def _importar_arquivo(self, caminho: str, pasta: str | None = None) -> str:
        j = self.j
        projeto = j._exigir_projeto()
        caminho = os.path.abspath(os.fspath(caminho))
        if not os.path.isfile(caminho):
            raise ValueError(f"o arquivo não existe: {caminho}")
        with open(caminho, "rb") as f:
            dados = f.read()
        href = livro_ops.adicionar_arquivo(projeto.livro, os.path.basename(caminho), dados, pasta=pasta)
        j._gravar_preferencia("diretorios", {**j._preferencia("diretorios", {}), "imagens": os.path.dirname(caminho)})
        j.log.info("Arquivo adicionado ao livro: %s (%d bytes).", href, len(dados))
        return href

    def adicionar_arquivo(self, caminho: str | None = None) -> str | None:
        """Livro → Adicionar arquivo…: XHTML vira capítulo, CSS vira folha, o resto vira recurso."""
        j = self.j
        j._exigir_projeto()
        if caminho is None:
            caminho = j.caixas.abrir_qualquer("Adicionar arquivo", j._preferencia("diretorios", {}).get("imagens", ""))
            if not caminho:
                return None
        href = self._importar_arquivo(caminho)
        self._depois()
        j.painel_navegador.selecionar(href)
        j.status(f"Adicionado: {href}")
        return href

    def adicionar_copia(self, href: str | None = None) -> str:
        j = self.j
        projeto = j._exigir_projeto()
        href = href or self.alvo()
        j._sincronizar_tudo()
        novo = livro_ops.adicionar_copia(projeto.livro, href)
        self._depois()
        j.painel_navegador.selecionar(novo)
        j.log.info("Cópia: %s → %s.", href, novo)
        return novo

    def novo_capitulo(self, titulo: str | None = None) -> str | None:
        j = self.j
        projeto = j._exigir_projeto()
        if titulo is None:
            titulo = j.caixas.pedir_texto("Novo capítulo", "Título:", "Capítulo novo")
            if titulo is None:
                return None
        depois_de = None
        try:
            depois_de = self.alvo(so_capitulo=True)
        except ValueError:
            pass
        j._sincronizar_tudo()
        arquivo = livro_ops.novo_capitulo(projeto.livro, depois_de, titulo.strip() or "Capítulo novo")
        self._depois()
        j.abrir_capitulo(arquivo)
        j.log.info("Capítulo novo: %s.", arquivo)
        return arquivo

    def nova_folha(self, nome: str | None = None) -> str | None:
        j = self.j
        projeto = j._exigir_projeto()
        if nome is None:
            nome = j.caixas.pedir_texto("Nova folha de estilo", "Nome do arquivo:", "estilo.css")
            if nome is None:
                return None
        nome = nome.strip()
        if not nome.lower().endswith(".css"):
            nome += ".css"
        livro = projeto.livro
        pasta = posixpath.dirname(livro.folhas[0]) if livro.folhas else ("Styles" if posixpath.dirname(livro.opf)
                                                                         else "")
        arquivo = posixpath.join(pasta, nome) if pasta and "/" not in nome else nome
        from core.editor import dialeto

        texto = dialeto.css_padrao() if not livro.folhas else ""
        href = livro_ops.nova_folha(livro, livro_ops.nome_livre(livro, arquivo), texto, padrao=not livro.folhas)
        j._atualizar_painel_de_estilos()
        self._depois(sumario=False)
        j.abrir_recurso(href)
        j.log.info("Folha nova: %s.", href)
        return href

    def renomear(self, novo: str | None = None, href: str | None = None) -> str | None:
        """Livro → Renomear…: o arquivo e tudo que apontava para ele (AC-ED08-1)."""
        j = self.j
        projeto = j._exigir_projeto()
        href = href or self.alvo()
        livro = projeto.livro
        if href in (livro.nav, livro.ncx, livro.opf):
            raise ValueError(f"{href} é regenerado ao salvar e não se renomeia")
        if novo is None:
            novo = j.caixas.pedir_texto("Renomear", "Nome novo (com a pasta):", href)
            if novo is None:
                return None
        novo = novo.strip().replace("\\", "/")
        if not novo:
            raise ValueError("o nome não pode ficar vazio")
        if "/" not in novo and "/" in href:
            novo = posixpath.join(posixpath.dirname(href), novo)
        j._sincronizar_tudo()
        aba = j.abas.por_arquivo(href)
        arquivo_ativo = j.aba_ativa().arquivo if j.aba_ativa() is not None else None
        try:
            n = livro_ops.renomear(livro, href, novo)
        except KeyError as erro:
            raise ValueError(str(erro)) from None
        if aba is not None:
            aba.arquivo = novo
            j.abas.rotular(aba)
        self._depois(*[a.arquivo for a in j.abas.abas if a.arquivo != novo])
        if aba is not None:
            j._recarregar_aba(aba)
        j.painel_navegador.selecionar(novo)
        if arquivo_ativo == href:
            j.abas.selecionar(aba) if aba is not None else None
        j.log.info("Renomeado: %s → %s (%d referência(s) reescrita(s)).", href, novo, n)
        j.status(f"Renomeado: {novo} ({n} referência(s) reescrita(s))")
        return novo

    def renomear_varios(self, padrao: str | None = None, capitulos: Sequence[str] | None = None) -> dict[str, str]:
        j = self.j
        projeto = j._exigir_projeto()
        if padrao is None:
            padrao = j.caixas.pedir_texto("Renomear vários", "Padrão com %d (ex.: cap-%03d):", "cap-%03d")
            if padrao is None:
                return {}
        j._sincronizar_tudo()
        abertas = {a.arquivo: a for a in j.abas.abas}
        mapa = livro_ops.renomear_varios(projeto.livro, padrao.strip(), capitulos)
        for antigo, novo in mapa.items():
            if antigo in abertas:
                abertas[antigo].arquivo = novo
                j.abas.rotular(abertas[antigo])
        self._depois(*[a.arquivo for a in j.abas.abas])
        j.log.info("Renomeados %d capítulo(s) com %r.", len(mapa), padrao)
        return mapa

    def excluir(self, href: str | None = None, confirmar: bool = True) -> list[str]:
        """Livro → Excluir: tira o arquivo e lista em Resultados quem apontava para ele."""
        j = self.j
        projeto = j._exigir_projeto()
        if href is None and len(self.selecionados()) > 1:
            return self._excluir_varios(self.selecionados(), confirmar)
        href = href or self.alvo()
        livro = projeto.livro
        if href in (livro.nav, livro.ncx, livro.opf):
            raise ValueError(f"{href} é regenerado ao salvar e não se exclui")
        if livro.capitulo(href) is not None and len(livro.capitulos) == 1:
            raise ValueError("o livro precisa de pelo menos um capítulo")
        if confirmar and not j.caixas.pergunta(f"Excluir {href} do livro?\n(Nada é gravado até você salvar.)",
                                                 cancelar=False):
            return []
        j._sincronizar_tudo()
        aba = j.abas.por_arquivo(href)
        if aba is not None:
            j.abas.fechar(aba)
        try:
            apontavam = livro_ops.excluir(livro, href)
        except KeyError as erro:
            raise ValueError(str(erro)) from None
        j.arquivos_marcados.discard(href)
        self._depois(*[a.arquivo for a in j.abas.abas])
        if apontavam:
            itens = []
            for quem in apontavam:
                arquivo, _, bloco = quem.partition("#")
                itens.append(Resultado(arquivo, f"bloco {bloco}" if bloco else "", f"apontava para {href}",
                                       {"bloco": bloco} if bloco else {}))
            j.resultados.definir(itens, f"Quem apontava para {href}: {len(apontavam)}")
            j.log.warning("%s excluído; %d referência(s) ficaram apontando para ele.", href, len(apontavam))
        else:
            j.log.info("%s excluído.", href)
        if not j.abas.abas and livro.capitulos:
            j.abrir_capitulo(livro.capitulos[0].arquivo)
        j.status(f"Excluído: {href}")
        return apontavam

    def _excluir_varios(self, hrefs: Sequence[str], confirmar: bool = True) -> list[str]:
        """Excluir com vários escolhidos no navegador (ED-22): uma pergunta, com a contagem."""
        j = self.j
        livro = j._exigir_projeto().livro
        regenerados = [h for h in hrefs if h in (livro.nav, livro.ncx, livro.opf)]
        if regenerados:
            raise ValueError(f"{', '.join(regenerados)}: regenerado(s) ao salvar, não se exclui")
        capitulos = [h for h in hrefs if livro.capitulo(h) is not None]
        if capitulos and len(capitulos) >= len(livro.capitulos):
            raise ValueError("o livro precisa de pelo menos um capítulo")
        lista = "\n".join(f"  {h}" for h in hrefs[:12]) + ("\n  …" if len(hrefs) > 12 else "")
        if confirmar and not j.caixas.pergunta(f"Excluir {len(hrefs)} arquivos do livro?\n{lista}\n"
                                                 "(Nada é gravado até você salvar.)", cancelar=False):
            return []
        apontavam: list[str] = []
        for href in hrefs:
            apontavam += self.excluir(href, confirmar=False)
        j.status(f"{len(hrefs)} arquivos excluídos.")
        return apontavam

    def mover(self, passo: int, href: str | None = None) -> int:
        j = self.j
        projeto = j._exigir_projeto()
        href = href or self.alvo(so_capitulo=True)
        capitulos = [c.arquivo for c in projeto.livro.capitulos]
        i = capitulos.index(href)
        alvo = i + passo
        if not 0 <= alvo < len(capitulos):
            j.status("Já é o " + ("último" if passo > 0 else "primeiro") + " capítulo.")
            return i
        livro_ops.mover(projeto.livro, href, alvo)
        self._depois()
        j.painel_navegador.selecionar(href)
        return alvo

    def reordenar_capitulos(self, ordem: Sequence[str]) -> list[str]:
        """O arrastar do navegador: a espinha na ordem nova."""
        j = self.j
        projeto = j._exigir_projeto()
        livro_ops.ordenar(projeto.livro, list(ordem))
        self._depois()
        return [c.arquivo for c in projeto.livro.capitulos]

    def ordenar_por_nome(self) -> list[str]:
        j = self.j
        projeto = j._exigir_projeto()
        ordem = sorted((c.arquivo for c in projeto.livro.capitulos), key=lambda h: posixpath.basename(h).lower())
        livro_ops.ordenar(projeto.livro, ordem)
        self._depois()
        j.status("Capítulos ordenados por nome.")
        return ordem

    # -- abrir com… ------------------------------------------------------------------

    def pasta_temporaria(self) -> str:
        if self._pasta_temporaria is None or not os.path.isdir(self._pasta_temporaria):
            self._pasta_temporaria = tempfile.mkdtemp(prefix="pbe-editor-")
        return self._pasta_temporaria

    def abrir_com(self, programa: str | None = None, href: str | None = None) -> str:
        """Livro → Abrir com…: exporta o arquivo, lança o programa e vigia o arquivo para trazê-lo de volta."""
        j = self.j
        projeto = j._exigir_projeto()
        href = href or self.alvo()
        livro = projeto.livro
        j._sincronizar_tudo()
        cap = livro.capitulo(href)
        if cap is not None:
            from core.editor import xhtml

            dados = (cap.texto_cru if cap.texto_cru is not None else xhtml.escrever(cap)).encode("utf-8")
        else:
            recurso = livro.recurso(href)
            if recurso is None:
                raise ValueError(f"{href} não está no livro")
            dados = (recurso.texto_cru.encode("utf-8") if recurso.texto_cru is not None
                     else epub.dados_de(livro, recurso))
        if programa is None:
            programa = j.caixas.pedir_texto("Abrir com", "Programa (vazio = o do sistema):",
                                            j._preferencia("abrir_com", "")) or ""
        if programa:
            j._gravar_preferencia("abrir_com", programa)
        pasta = os.path.join(self.pasta_temporaria(), posixpath.dirname(href).replace("/", os.sep))
        os.makedirs(pasta, exist_ok=True)
        caminho = os.path.join(pasta, posixpath.basename(href))
        with open(caminho, "wb") as f:
            f.write(dados)
        self.lancador(caminho, programa)
        self.vigiados[caminho] = (href, os.path.getmtime(caminho))
        self._agendar_vigia()
        j.log.info("Aberto com %s: %s → %s.", programa or "o programa do sistema", href, caminho)
        j.status(f"{href} aberto fora; ao salvar lá, volta para o livro.")
        return caminho

    def _agendar_vigia(self) -> None:
        if self._vigia_id is not None or not self.vigiados:
            return
        try:
            self._vigia_id = self.j.after(INTERVALO_DA_VIGIA_MS, self._vigiar)
        except Exception:      # noqa: BLE001 — janela fechada
            self._vigia_id = None

    def _vigiar(self) -> None:
        self._vigia_id = None
        try:
            self.verificar_vigiados()
        finally:
            # A vigia segue mesmo se uma volta falhar (RG-13, R-18).
            if self.vigiados and self.j.winfo_exists():
                self._agendar_vigia()

    def verificar_vigiados(self) -> list[str]:
        """Os arquivos abertos fora que mudaram no disco voltam para o livro; devolve os hrefs que voltaram."""
        j = self.j
        voltaram: list[str] = []
        if j.projeto is None:
            self.vigiados.clear()
            return voltaram
        for caminho, (href, mtime) in list(self.vigiados.items()):
            try:
                atual = os.path.getmtime(caminho)
            except OSError:
                del self.vigiados[caminho]
                continue
            if atual == mtime:
                continue
            try:
                with open(caminho, "rb") as f:
                    dados = f.read()
            except OSError as erro:
                # O programa de fora ainda segura o arquivo (o `PermissionError` do Windows):
                # a próxima volta tenta de novo, e a vigia não morre (RG-13, R-18).
                j.log.info("%s ainda não se lê (%s); tento na próxima volta", caminho, erro)
                continue
            self.vigiados[caminho] = (href, atual)
            livro = j.projeto.livro
            cap = livro.capitulo(href)
            if cap is not None:
                cap.texto_cru = dados.decode("utf-8", errors="replace")
                cap.blocos, cap.notas = [], []
            else:
                recurso = livro.recurso(href)
                if recurso is None:
                    continue
                if recurso.texto_cru is not None or recurso.tipo_mime.startswith("text/"):
                    recurso.texto_cru = dados.decode("utf-8", errors="replace")
                else:
                    recurso.dados = dados
            voltaram.append(href)
            self._depois(href)
            j.log.info("%s voltou do programa externo (%d bytes).", href, len(dados))
        return voltaram

    # -- metadados ----------------------------------------------------------------------

    def metadados(self, valores: dict[str, str] | str | None = None, autor: str | None = None,
                  idioma: str | None = None) -> Any:
        """
        Livro → Metadados… (`F8`), completa: `refines`, `ids` e extras ficam como estão
        (AC-ED08-3). A forma curta da ED-02 (`título, autor, idioma`) continua valendo.
        """
        j = self.j
        projeto = j._exigir_projeto()
        livro = projeto.livro
        imagens = [c for c, r in livro.recursos.items() if r.tipo_mime.startswith("image/")]
        if isinstance(valores, str):
            atuais = metadados_ui.valores_de(livro.metadados)
            atuais["titulo"] = valores
            if autor is not None:
                atuais["autores"] = autor
            if idioma:
                atuais["idioma"] = idioma
            valores = atuais
        if valores is None:
            valores = j.caixas.metadados_completos(livro.metadados, imagens)
            if valores is None:
                return None
        metadados_ui.aplicar(livro.metadados, valores)
        if livro.metadados.capa and livro.metadados.capa not in livro.recursos:
            raise ValueError(f"a capa aponta para uma imagem que não está no livro: {livro.metadados.capa}")
        projeto.marcar_sujo()
        j._gravar_preferencia("idioma_ortografia", livro.metadados.idioma)
        j.log.info("Metadados: %s — %s (%s).", livro.metadados.titulo,
                   livro.metadados.autores[0].nome if livro.metadados.autores else "sem autor", livro.metadados.idioma)
        j.atualizar_navegador()
        j.atualizar()
        return livro.metadados

    # -- relatórios, validação, limpezas ------------------------------------------------

    def _ler_recurso(self, recurso: Recurso) -> bytes:
        return epub.dados_de(self.j.projeto.livro, recurso)

    def relatorio(self, nome: str) -> list:
        """Ferramentas → Relatórios ▸: as linhas vão a Resultados (ativar leva ao bloco ou ao arquivo)."""
        j = self.j
        projeto = j._exigir_projeto()
        j._sincronizar_tudo()
        linhas = relatorios.relatorio(nome, projeto.livro, self._ler_recurso, self.pasta_temporaria())
        itens = []
        for li in linhas:
            dados = dict(li.dados)
            dados["gravidade"] = li.gravidade
            prefixo = {"erro": "✖ ", "aviso": "⚠ "}.get(li.gravidade, "")
            itens.append(Resultado(li.arquivo, li.onde, prefixo + li.mensagem, dados))
        rotulo = relatorios.ROTULOS_DOS_RELATORIOS.get(nome, nome)
        erros = sum(1 for li in linhas if li.gravidade == "erro")
        avisos = sum(1 for li in linhas if li.gravidade == "aviso")
        j.resultados.definir(itens, f"Relatório — {rotulo}: {len(linhas)} linha(s), {erros} erro(s), {avisos} aviso(s)")
        j._focar_inferior(j.resultados, j.resultados.foco)
        j.status(f"{rotulo}: {len(linhas)} linha(s), {erros} erro(s), {avisos} aviso(s)")
        return linhas

    def validar_epub(self) -> Any:
        """`Alt+F9`: o livro como está agora, gravado numa cópia temporária, passa pelo `epubcheck`."""
        import copy

        j = self.j
        projeto = j._exigir_projeto()
        j._validar_abas_de_codigo()
        j._sincronizar_tudo()
        caminho = os.path.join(self.pasta_temporaria(), "validar.epub")
        # Gravar e rodar o epubcheck levam segundos: vão para uma tarefa, sobre uma foto do
        # livro tirada aqui, na thread da interface (RG-13, R-18). Antes rodavam na thread
        # do Tk, e o cursor ficava "watch" quando `escrever` levantava.
        livro = copy.deepcopy(projeto.livro)
        ncx = j._preferencia("ncx", None)
        comando = self.comando_do_epubcheck() or []
        correr = self.correr_epubcheck

        def trabalho(_h):
            epub.escrever(livro, caminho, ncx=ncx, destino=False)
            return validacao.validar(caminho, livro.opf, comando=comando, correr=correr)

        def voltar(*_a) -> None:
            try:
                j.configure(cursor="")
            except tk.TclError:
                pass

        def concluir(resultado: Any) -> None:
            voltar()
            if j.winfo_exists():
                self._mostrar_validacao(resultado)

        def falhou(erro: BaseException) -> None:
            voltar()
            j.log.error("A validação não rodou: %s", erro)
            j.status(f"A validação não rodou: {erro}")

        j.status("Validando com o epubcheck…")
        j.configure(cursor="watch")
        if not j.task.start(trabalho, on_done=concluir, on_error=falhou, on_cancel=voltar):
            voltar()
            j.status("Aguarde: há outra operação em andamento.")
        return None

    def _mostrar_validacao(self, resultado: Any) -> Any:
        """O resultado da validação nos painéis, na barra de status e no registro."""
        j = self.j
        self.ultima_validacao = resultado
        itens = [Resultado("", "estrutura", f"✖ {p}", {}) for p in resultado.estrutura]
        for m in resultado.mensagens:
            if m.gravidade in ("USAGE", "INFO", "SUPPRESSED"):
                continue
            dados: dict[str, Any] = {"codigo": m.codigo, "gravidade": m.gravidade}
            if m.linha:
                dados.update(linha=m.linha, coluna=m.coluna or 1)
            prefixo = "✖ " if m.gravidade in ("FATAL", "ERROR") else "⚠ "
            itens.append(Resultado(m.arquivo, m.onde, f"{prefixo}{m.codigo}: {m.texto}", dados))
        if resultado.sem_java:
            itens.append(Resultado("", "epubcheck", resultado.saida, {}))
            j.log.warning("%s", resultado.saida)
        j.validacao.definir(itens, resultado.resumo() + (" — válido" if resultado.valido else ""))
        j._focar_inferior(j.validacao, j.validacao.foco)
        j.status(resultado.resumo() + (" — válido" if resultado.valido else ""))
        j.log.info("Validação: %s (%d mensagem(ns)).", resultado.resumo(), len(resultado.mensagens))
        return resultado

    def comando_do_epubcheck(self) -> list[str] | None:
        return validacao.comando_do_epubcheck()

    def apagar_recursos(self, hrefs: Sequence[str] | None = None) -> list[str]:
        """Ferramentas → Apagar recursos não usados…: só o que nada referencia, escolhido na lista (AC-ED08-6)."""
        j = self.j
        projeto = j._exigir_projeto()
        j._sincronizar_tudo()
        nao_usados = relatorios.recursos_nao_usados(projeto.livro, self._ler_recurso)
        if not nao_usados:
            j.status("Nenhum recurso sem uso.")
            j.caixas.informar("Todos os recursos do livro são usados por alguma coisa.", "Apagar recursos não usados")
            return []
        if hrefs is None:
            indices = j.caixas.marcar_varios("Apagar recursos não usados", "Nada aponta para estes arquivos. "
                                             "Apagar os marcados:", nao_usados, range(len(nao_usados)), "Apagar")
            if indices is None:
                return []
            hrefs = [nao_usados[k] for k in indices]
        apagados = []
        for href in hrefs:
            if href not in nao_usados:
                raise ValueError(f"{href} é usado (ou não existe): não se apaga por aqui")
            aba = j.abas.por_arquivo(href)
            if aba is not None:
                j.abas.fechar(aba)
            livro_ops.excluir(projeto.livro, href)
            apagados.append(href)
        self._depois(sumario=False)
        j.log.info("Recursos apagados: %s.", ", ".join(apagados) or "nenhum")
        j.status(f"{len(apagados)} recurso(s) apagado(s).")
        return apagados

    def apagar_classes(self, confirmar: bool = True) -> dict[str, list[str]]:
        """Ferramentas → Apagar classes CSS não usadas…: por folha, só as regras de classes sem uso (AC-ED08-6)."""
        j = self.j
        projeto = j._exigir_projeto()
        livro = projeto.livro
        j._sincronizar_tudo()
        usadas = set(relatorios.classes_usadas(livro))
        propostas: dict[str, tuple[str, list[str]]] = {}
        for href, recurso in livro.recursos.items():
            if recurso.tipo_mime != epub.MIME_CSS:
                continue
            texto = j._texto_do_recurso(recurso)
            novo, apagadas = relatorios.apagar_classes_nao_usadas(texto, usadas)
            if apagadas:
                propostas[href] = (novo, apagadas)
        if not propostas:
            j.status("Nenhuma classe sem uso nas folhas.")
            j.caixas.informar("Toda classe definida nas folhas é usada em algum capítulo.",
                              "Apagar classes CSS não usadas")
            return {}
        if confirmar:
            linhas = [f"{href}: {', '.join(apagadas)}" for href, (_n, apagadas) in propostas.items()]
            if not j.caixas.pergunta("Apagar as regras destas classes, que nenhum capítulo usa?\n\n"
                                     + "\n".join(linhas), cancelar=False):
                return {}
        resultado: dict[str, list[str]] = {}
        for href, (novo, apagadas) in propostas.items():
            recurso = livro.recursos[href]
            recurso.texto_cru = novo
            if livro.folhas and href == livro.folhas[0]:
                j._gravar_folha_padrao(novo)
            resultado[href] = apagadas
        self._depois(*propostas, sumario=False)
        j.log.info("Classes apagadas: %s.", "; ".join(f"{h}: {', '.join(c)}" for h, c in resultado.items()))
        j.status(f"{sum(len(c) for c in resultado.values())} classe(s) apagada(s) em {len(resultado)} folha(s).")
        return resultado

    # -- prévia -------------------------------------------------------------------------

    def previa(self, ligar: bool | None = None) -> Any:
        """
        `F10`/`F12`: a prévia ao lado do editor da aba ativa (liga/desliga). No código é a vista
        Dividido; no texto (ED-21) ela desenha o capítulo escrito pelo `xhtml.escrever` e fica com o
        espaço da coluna da direita enquanto estiver aberta.
        """
        from ui.editor.previa import Previa

        j = self.j
        aba = j.aba_ativa()
        if aba is None:
            raise ValueError("Nenhuma aba aberta.")
        no_codigo = aba.modo == "codigo"
        if not no_codigo and aba.tipo != "capitulo":
            raise ValueError(f"{aba.nome}: a prévia é de capítulo")
        editor = j._codigo() if no_codigo else aba.widget
        atual = aba.dados.get("previa")
        if ligar is None:
            ligar = atual is None
        if not ligar:
            self.tirar_do_lado(aba, "previa")
            j.status("Prévia fechada.")
            j.atualizar()
            return None
        if atual is not None:
            atual.atualizar(self._texto_da_previa(aba), aba.arquivo)
            return atual
        projeto = j._exigir_projeto()
        cap = projeto.livro.capitulo(aba.arquivo)
        folhas = j._folhas_de(cap) if cap is not None else ()
        # Editor | prévia numa divisória arrastável (ED-14). Com dois `pack(side="left")` o
        # `tk.Text` do código pedia a largura toda e a prévia ficava com ~30 px.
        ao_clicar = (lambda linha: (editor.ir_para(int(linha)), editor.foco())) if no_codigo else None
        previa = self.por_ao_lado(aba, "previa", lambda divisao: Previa(
            divisao, atraso_ms=self.atraso_da_previa(),
            ao_clicar=ao_clicar, ao_link=lambda href: j.seguir_href(href, aba),
            estilo_de_tela=j._estilo_de_tela(), folhas=folhas, recursos=j._dados_do_recurso,
            livro=projeto.livro))
        editor.texto.bind("<<Mudou>>", lambda e: self._previa_mudou(aba), add="+")
        if no_codigo:
            editor.texto.bind("<<CursorMoveu>>", lambda e: self._previa_cursor(aba), add="+")
        previa.atualizar(self._texto_da_previa(aba), aba.arquivo)
        j.status("Prévia aberta (F10 fecha).")
        j.atualizar()
        return previa

    #: A faixa aceita para o atraso da prévia, em ms (Preferências, ED-21).
    ATRASO_DA_PREVIA = (100, 2000)

    def atraso_da_previa(self) -> int:
        """
        O atraso do redesenho (`previa_ms` das preferências, 300 por padrão). O formulário aceita
        100–2000; o valor gravado pode ser 0 (desenhar na hora, o que os testes usam).
        """
        bruto = self.j._preferencia("previa_ms", 300)
        try:
            valor = int(float(300 if bruto is None else bruto))
        except (TypeError, ValueError):
            valor = 300
        return min(self.ATRASO_DA_PREVIA[1], max(0, valor))

    def _texto_da_previa(self, aba: Any) -> Any:
        """O XHTML que a prévia desenha: o do código, ou (no texto) uma função que escreve o capítulo."""
        if aba.modo == "codigo":
            return aba.widget.texto_todo()
        livro = self.j._exigir_projeto().livro
        widget = aba.widget

        def escrever() -> str:
            return xhtml.escrever(widget.sincronizar(), pasta_de_imagens=epub.pasta_de_imagens(livro))

        return escrever

    #: A ordem dos painéis à direita do editor, na divisória da aba (a página do PDF saiu na ED-27).
    PAINEIS_AO_LADO = ("previa",)

    def por_ao_lado(self, aba: Any, chave: str, criar: Callable[[Any], Any]) -> Any:
        """
        Um painel (`criar(divisao)`) à direita do editor da aba, na divisória que ela divide com
        os outros (`PAINEIS_AO_LADO`, nesta ordem). A divisória nasce com o primeiro painel.
        """
        editor = aba.widget
        divisao = aba.dados.get("divisao")
        if divisao is None:
            divisao = tk.PanedWindow(aba.frame, orient="horizontal", sashwidth=6, sashrelief="raised",
                                     borderwidth=0, opaqueresize=False)
            editor.pack_forget()
            divisao.pack(fill="both", expand=True)
            divisao.add(editor, stretch="always", minsize=160)
            editor.lift(divisao)             # o editor é filho do quadro da aba, não da divisória
            aba.dados["divisao"] = divisao
        painel = criar(divisao)
        depois = [aba.dados.get(c) for c in self.PAINEIS_AO_LADO[self.PAINEIS_AO_LADO.index(chave) + 1:]]
        seguinte = next((p for p in depois if p is not None), None)
        if seguinte is not None:
            divisao.add(painel, before=seguinte, stretch="always", minsize=160)
        else:
            divisao.add(painel, stretch="always", minsize=160)
        aba.dados[chave] = painel
        self._por_divisao(divisao)
        return painel

    def tirar_do_lado(self, aba: Any, chave: str) -> bool:
        """Tira o painel `chave`; sem nenhum, a divisória some e o editor volta ao `pack`."""
        painel = aba.dados.pop(chave, None)
        if painel is None:
            return False
        divisao = aba.dados.get("divisao")
        if divisao is not None:
            if len(divisao.panes()) == 2:
                self._lembrar_divisao(divisao)
            divisao.forget(painel)
        painel.destroy()
        if divisao is not None and len(divisao.panes()) <= 1:
            aba.dados.pop("divisao", None)
            divisao.forget(aba.widget)
            divisao.destroy()
            aba.widget.pack(fill="both", expand=True)
        elif divisao is not None:
            self._por_divisao(divisao)
        return True

    def _por_divisao(self, divisao: Any) -> None:
        """A divisória na fração lembrada (`previa_fracao`, 0,5 na primeira vez); com três, em terços."""
        try:
            fracao = float(self.j._preferencia("previa_fracao", 0.5) or 0.5)
        except (TypeError, ValueError):
            fracao = 0.5
        fracao = min(0.8, max(0.2, fracao))

        def por(_evento: Any = None) -> None:
            largura = divisao.winfo_width()
            if largura > 1:
                n = len(divisao.panes())
                if n == 2:
                    divisao.sash_place(0, int(largura * fracao), 0)
                else:
                    for k in range(n - 1):
                        divisao.sash_place(k, int(largura * (k + 1) / n), 0)
                divisao.unbind("<Map>")

        divisao.bind("<Map>", por, add="+")
        divisao.update_idletasks()
        por()

    def _lembrar_divisao(self, divisao: Any) -> None:
        try:
            largura = divisao.winfo_width()
            x = divisao.sash_coord(0)[0]
        except (tk.TclError, IndexError):
            return
        if largura > 1:
            self.j._gravar_preferencia("previa_fracao", round(min(0.8, max(0.2, x / largura)), 3))

    # -- a vista da aba (ED-15) -------------------------------------------------------

    def vista_atual(self) -> str:
        """`"texto"`, `"codigo"` ou `"dividido"` (código com a prévia); `""` sem aba."""
        aba = self.j.aba_ativa()
        if aba is None:
            return ""
        if aba.modo != "codigo":
            return "texto"
        return "dividido" if aba.dados.get("previa") is not None else "codigo"

    def vista(self, nome: str) -> str:
        """Põe a aba ativa na vista `nome`; devolve a vista em que ela ficou (o XHTML mal-formado não sai do código)."""
        j = self.j
        aba = j.aba_ativa()
        if aba is None:
            raise ValueError("Nenhuma aba aberta.")
        if nome == "texto":
            j.alternar_modo(para="texto")
        elif nome == "codigo":
            if aba.modo != "codigo":
                j.alternar_modo(para="codigo")
            if aba.dados.get("previa") is not None:
                self.previa(ligar=False)
        elif nome == "dividido":
            if aba.tipo != "capitulo":
                raise ValueError(f"{aba.nome}: a prévia é de capítulo")
            if aba.modo != "codigo":
                j.alternar_modo(para="codigo")
            if aba.modo == "codigo" and aba.dados.get("previa") is None:
                self.previa(ligar=True)
            if aba.modo == "codigo" and j._preferencia("quebra_codigo") is None:
                aba.widget.quebra_automatica(True)        # no Dividido o código é estreito: quebra (ED-24)
        else:
            raise ValueError(f"vista desconhecida: {nome!r}")
        j.atualizar()
        return self.vista_atual()

    def avisar_ilhas(self, cap: Any) -> int:
        """
        Ao abrir em texto um capítulo cheio de ilhas (marcação de fora do dialeto — Calibre,
        tradutor automático), diz uma vez por sessão onde está a saída: a limpeza e a vista
        dividida. Devolve quantas ilhas contou.
        """
        import re

        from core.editor import modelo

        def sem_tags(x: str) -> int:
            return len(re.sub(r"<[^>]+>", "", x).strip())

        ilhas = em_ilha = fora = 0
        for b in modelo.blocos_do_capitulo(cap):
            if isinstance(b, modelo.IlhaBruta):
                ilhas += 1
                em_ilha += sem_tags(b.xhtml)
                continue
            for t in getattr(b, "trechos", None) or ():
                if t.ilha:
                    ilhas += 1
                    em_ilha += sem_tags(t.ilha)
                else:
                    fora += len(t.texto.strip())
        if cap.arquivo in self._avisados or em_ilha < MINIMO_DE_ILHA or em_ilha < LIMIAR_DE_ILHAS * (em_ilha + fora):
            return ilhas
        self._avisados.add(cap.arquivo)
        self.j.log.warning("%s tem %d ilhas (marcação de fora do dialeto). Ferramentas → Limpar marcação "
                           "importada… reescreve no dialeto; Exibir → Modo dividido mostra o código e o resultado.",
                           cap.arquivo, ilhas)
        self.j.status(f"{cap.arquivo}: {ilhas} ilhas — Ferramentas → Limpar marcação importada…")
        return ilhas

    # -- limpar a marcação importada (ED-15) --------------------------------------------

    def limpar_importado(self, escopo: str | None = None, confirmar: bool = True) -> Any:
        """
        Ferramentas → Limpar marcação importada…: o XHTML do capítulo (ou do livro) reescrito no
        dialeto (`core/editor/limpar_importado.py`), com o relatório antes de aplicar e um ponto
        de verificação criado antes. Devolve o `Relatorio` somado, ou `None` se cancelado.
        """
        from core.editor import limpar_importado as li
        from core.editor import xhtml
        from ui.editor.janela import _copiar_capitulo

        j = self.j
        projeto = j._exigir_projeto()
        livro = projeto.livro
        j._validar_abas_de_codigo()
        j._sincronizar_tudo()
        if escopo is None:
            aba = j.aba_ativa()
            opcoes = ["Livro inteiro"]
            if aba is not None and livro.capitulo(aba.arquivo) is not None:
                opcoes.insert(0, f"Capítulo atual ({aba.nome})")
            indice = j.caixas.escolher("Limpar marcação importada", "Onde:", opcoes, "Continuar")
            if indice is None:
                return None
            escopo = "livro" if opcoes[indice] == "Livro inteiro" else "capitulo"
        if escopo == "capitulo":
            aba = j.aba_ativa()
            cap = livro.capitulo(aba.arquivo) if aba is not None else None
            if cap is None:
                raise ValueError("abra um capítulo (ou escolha o livro inteiro)")
            alvos = [cap]
        elif escopo == "livro":
            alvos = list(livro.capitulos)
        else:
            raise ValueError(f"escopo desconhecido: {escopo!r}")
        pasta = epub.pasta_de_imagens(livro)
        textos = {c.arquivo: (c.texto_cru if c.texto_cru is not None else xhtml.escrever(c, pasta_de_imagens=pasta))
                  for c in livro.capitulos}
        outros = [j._texto_do_recurso(r) for h, r in livro.recursos.items()
                  if h not in textos and (r.tipo_mime or "").endswith(("xhtml+xml", "html", "x-dtbncx+xml"))]
        usados = li.ids_usados(list(textos.values()) + outros)
        total = li.Relatorio()
        propostas: dict[str, str] = {}
        for cap in alvos:
            texto = textos[cap.arquivo]
            folhas = [t for _h, t in j._folhas_de(cap)]
            try:
                novo, rel = li.limpar(texto, folhas, usados)
            except xhtml.ErroDeXhtml as erro:
                total.avisos.append(f"{cap.arquivo}: não limpo — {erro}")
                continue
            if novo == texto:
                continue
            rel.ilhas_antes = li.contar_ilhas(texto, cap.arquivo)
            rel.ilhas_depois = li.contar_ilhas(novo, cap.arquivo)
            total.somar(rel)
            propostas[cap.arquivo] = novo
        if not propostas:
            j.status("Nada a limpar: a marcação já é a do dialeto.")
            j.caixas.informar("Nenhum capítulo tem marcação importada para limpar.\n\n" + "\n".join(total.avisos),
                              "Limpar marcação importada")
            return total
        if confirmar:
            resumo = "\n".join(total.linhas()[:14])
            if not j.caixas.pergunta(f"Reescrever {len(propostas)} capítulo(s) no dialeto do editor?\n\n{resumo}\n\n"
                                     "Antes, um ponto de verificação é criado (Arquivo → Ponto de verificação → "
                                     "Restaurar desfaz).", cancelar=False):
                return None
        try:
            j.checkpoint_criar("antes de limpar a marcação importada")
        except Exception as erro:      # noqa: BLE001 — sem ponto (livro nunca salvo), segue avisando
            total.avisos.append(f"sem ponto de verificação: {erro}")
        for arquivo, novo in propostas.items():
            cap = livro.capitulo(arquivo)
            lido = xhtml.ler(novo, arquivo)
            _copiar_capitulo(lido, cap)
            cap.texto_cru = novo if cap.texto_cru is not None else None
        self._avisados.difference_update(propostas)
        self._depois(*propostas, sumario=False)
        for linha in total.linhas():
            j.log.info("Limpeza: %s", linha)
        j.status(f"Marcação limpa em {len(propostas)} capítulo(s): ilhas {total.ilhas_antes} → {total.ilhas_depois}. "
                 "As regras .calibre* da folha podem sair em Ferramentas → Apagar classes CSS não usadas…")
        return total

    def _previa_mudou(self, aba: Any) -> None:
        previa = aba.dados.get("previa")
        if previa is not None and aba.widget is not None:
            previa.atualizar(self._texto_da_previa(aba), aba.arquivo)

    def _previa_cursor(self, aba: Any) -> None:
        previa = aba.dados.get("previa")
        if previa is not None and aba.widget is not None and previa.pronta:
            previa.ir_ao_bloco(aba.widget.posicao[0])

    def fechar(self) -> None:
        if self._vigia_id is not None:
            try:
                self.j.after_cancel(self._vigia_id)
            except (tk.TclError, ValueError) as erro:      # o agendamento já disparou
                self.j.log.debug("o agendamento não se cancelou: %s", erro)
            self._vigia_id = None
        self.vigiados.clear()
        # A pasta do `mkdtemp` (a validação, o "Abrir com…") sai com o editor (RG-13, R-18).
        if self._pasta_temporaria is not None:
            import shutil

            shutil.rmtree(self._pasta_temporaria, ignore_errors=True)
            self._pasta_temporaria = None


def agora() -> float:
    return time.time()


__all__ = ["OperacoesDoLivro", "RELATORIOS", "INTERVALO_DA_VIGIA_MS"]
