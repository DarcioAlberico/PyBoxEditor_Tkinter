"""
O livro inteiro na janela do editor: novo, abrir, fechar, salvar, reverter, os pontos de
restauração e a exportação (a parte de `JanelaDoEditor` que mexe no projeto, e não na aba).

Saiu do `ui/editor/janela.py` na PD-35, como mixin que `JanelaDoEditor` herda: o
comportamento e os nomes são os de antes.
"""

from __future__ import annotations

import os
import re
import time
from typing import Any, Callable

from core.editor import epub, livro_ops, xhtml
from core.editor.modelo import Capitulo
from core.editor.projeto import Projeto, Rascunho
from ui.editor.abas import Aba
from ui.editor.conversoes import EXTENSOES_DE_DOCX, EXTENSOES_DE_HTML, EXTENSOES_DE_JSON, EXTENSOES_DE_TXT
from ui.editor.janela_comum import IDIOMAS, INTERVALO_DO_RASCUNHO_S, _mais_novo, _nome_seguro
from ui.editor.resultados import Resultado


class _ProjetoMixin:
    """Os métodos de `JanelaDoEditor` deste módulo (a classe os herda)."""

    def _exigir_projeto(self) -> Projeto:
        if self.projeto is None:
            raise ValueError("Nenhum livro aberto: abra um livro (Ctrl+O) ou crie um novo (Ctrl+N).")
        return self.projeto

    def _capitulo_da_aba(self, aba: Aba) -> Capitulo:
        projeto = self._exigir_projeto()
        cap = projeto.livro.capitulo(aba.arquivo)
        if cap is None:
            raise ValueError(f"o capítulo {aba.arquivo} já não está no livro")
        return cap

    # ==================================================================
    # Projeto: abrir, novo, instalar, fechar
    # ==================================================================

    def novo(self) -> Projeto | None:
        if not self._confirmar_descarte():
            return self.projeto
        projeto = Projeto.novo(relogio=self.relogio)
        self._instalar_projeto(projeto)
        self._gravar_preferencia("idioma_ortografia", projeto.livro.metadados.idioma)
        self.log.info("Livro novo.")
        return projeto

    def novo_de_modelo(self, titulo: str | None = None, autor: str | None = None,
                       idioma: str | None = None) -> Projeto | None:
        """Título, autor e idioma → `Metadados`; sem argumentos, pergunta (AC-ED02-11)."""
        if titulo is None:
            resposta = self.caixas.formulario("Novo livro a partir de modelo", [
                ("titulo", "Título:", "Livro novo"), ("autor", "Autor:", ""),
                ("idioma", "Idioma (código):", self._preferencia("idioma_ortografia", "pt"))], {"idioma": IDIOMAS})
            if resposta is None:
                return self.projeto
            titulo, autor, idioma = resposta["titulo"], resposta["autor"], resposta["idioma"]
        titulo = (titulo or "").strip() or "Livro novo"
        idioma = (idioma or "pt").strip() or "pt"
        if not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]+)*", idioma):
            raise ValueError(f"idioma inválido: {idioma!r} — use um código como pt, en ou pt-BR")
        if not self._confirmar_descarte():
            return self.projeto
        projeto = Projeto.novo(titulo, (autor or "").strip(), idioma, relogio=self.relogio)
        self._instalar_projeto(projeto)
        self._gravar_preferencia("idioma_ortografia", idioma)
        self.log.info("Livro novo a partir de modelo: %s (%s).", titulo, idioma)
        return projeto

    def abrir(self, caminho: str | None = None) -> Projeto | None:
        """Abre um EPUB; sem `caminho`, pergunta. Oferece o rascunho pendente, se houver (§7.6)."""
        if caminho is None:
            caminho = self.caixas.abrir(diretorio=self._preferencia("diretorios", {}).get("abrir", ""))
            if not caminho:
                return None
        caminho = os.path.abspath(os.fspath(caminho))
        if not os.path.isfile(caminho):
            self.recentes.remover(caminho)
            raise ValueError(f"o arquivo não existe: {caminho}")
        if caminho.lower().endswith(EXTENSOES_DE_HTML + EXTENSOES_DE_TXT):
            return self.conversoes.abrir_como_livro(caminho)          # ED-10: §10.6 "Abrir / importar"
        if caminho.lower().endswith(EXTENSOES_DE_JSON):
            return self.conversoes.importar_json(caminho)             # ED-11: o documento editorial
        if caminho.lower().endswith(EXTENSOES_DE_DOCX):
            return self.conversoes.abrir_como_livro(caminho)          # ED-12: DOCX como livro
        if not self._confirmar_descarte():
            return None
        pendentes = Rascunho.pendentes(caminho)
        projeto: Projeto | None = None
        if pendentes:
            dados = Rascunho.ler(pendentes[0])
            aviso = ""
            if _mais_novo(caminho, pendentes[0]):
                # Editado por fora depois do rascunho (RG-05, R-04): restaurar e salvar
                # sobrescreveria a edição de fora.
                aviso = ("\n\nAtenção: o livro no disco é mais novo que este rascunho — foi "
                         "gravado depois dele. Restaurar e salvar desfaz o que mudou no arquivo.")
            resposta = self.caixas.pergunta(
                f"Há um rascunho de {dados.get('quando', '?')} para este livro, gravado sem salvar.\n"
                f"Restaurar o rascunho? (Não abre o arquivo como está no disco.){aviso}", cancelar=False)
            if resposta:
                projeto = Rascunho.restaurar(pendentes[0], relogio=self.relogio)
        if projeto is None:
            self.status(f"Abrindo {os.path.basename(caminho)}…")
            self.configure(cursor="watch")
            try:
                projeto = Projeto.abrir(caminho, relogio=self.relogio)
            finally:
                self.configure(cursor="")
        self._instalar_projeto(projeto)
        pasta = os.path.dirname(caminho)
        self._gravar_preferencia("diretorios", {**self._preferencia("diretorios", {}), "abrir": pasta})
        self.log.info("Aberto: %s (%d capítulos).", caminho, len(projeto.livro.capitulos))
        self.status(f"Aberto: {os.path.basename(caminho)}")
        return projeto

    def _instalar_projeto(self, projeto: Projeto) -> None:
        self._fechar_projeto(descartar=True)
        self.projeto = projeto
        self.geracao_do_projeto += 1
        self.rascunho = Rascunho(projeto, relogio=self.relogio,
                                 intervalo_s=float(self._preferencia("intervalo_rascunho", INTERVALO_DO_RASCUNHO_S)))
        if self._preferencia("idioma_ortografia", "") == "":
            self._gravar_preferencia("idioma_ortografia", projeto.livro.metadados.idioma)
        if projeto.caminho:
            self.recentes.adicionar(projeto.caminho)
        self.validacao.limpar()
        self.resultados.limpar()
        self.atualizar_navegador()
        self.atualizar_sumario()
        self._atualizar_painel_de_estilos()
        if projeto.livro.capitulos:
            # o primeiro capítulo de texto, não a capa (ED-26, S-16)
            self.abrir_capitulo(livro_ops.primeiro_capitulo_de_texto(projeto.livro)
                                or projeto.livro.capitulos[0].arquivo)
        if projeto.relatorio is not None and projeto.relatorio.avisos:
            for aviso in projeto.relatorio.avisos[:50]:
                self.log.warning("%s", aviso)
        self.atualizar()

    def _fechar_projeto(self, descartar: bool = True) -> None:
        if self.projeto is not None and descartar:
            self.projeto.fechar()
        self.abas.fechar_todas()
        self.projeto = None
        self.geracao_do_projeto += 1
        self.rascunho = None
        self.navegador.delete(*self.navegador.get_children())
        self.arvore_do_sumario.delete(*self.arvore_do_sumario.get_children())
        self.painel_de_estilos.texto_rico = self._texto_de_reserva
        self.painel_de_estilos.folha_padrao = ""
        self.arquivos_marcados.clear()
        self._lexicos_cache = None
        if hasattr(self, "operacoes"):
            self.operacoes.vigiados.clear()
        if hasattr(self, "original"):
            self.original.descartar_painel()
        if hasattr(self, "buscador"):
            self.buscador.marcas.clear()
            self.buscador.atual = None

    def fechar_livro(self) -> bool:
        if self.projeto is None:
            return True
        if not self._confirmar_descarte():
            return False
        nome = self.projeto.nome
        self._fechar_projeto(descartar=True)
        self.log.info("Fechado: %s.", nome)
        self.atualizar()
        return True

    def _confirmar_descarte(self) -> bool:
        """A guarda: `True` quando se pode seguir (salvo, ou descartado de propósito)."""
        projeto = self.projeto
        if projeto is None or not self._sujo():
            return True
        resposta = self.caixas.pergunta(f"O livro “{projeto.nome}” tem alterações não salvas.\nSalvar antes?")
        if resposta is None:
            return False
        if resposta:
            return self.salvar() is not None
        return True

    def _sujo(self) -> bool:
        if self.projeto is None:
            return False
        return self.projeto.sujo or any(a.sujo for a in self.abas.abas)

    # ==================================================================
    # Salvar, reverter, pontos de verificação, exportar
    # ==================================================================

    def _sincronizar_aba(self, aba: Aba) -> None:
        """O que está no widget volta ao modelo (texto) ou ao `texto_cru` (código)."""
        if self.projeto is None or aba.widget is None or aba.somente_leitura:
            return
        livro = self.projeto.livro
        if aba.tipo == "capitulo":
            cap = livro.capitulo(aba.arquivo)
            if cap is None:
                return
            if aba.modo == "texto":
                novo = aba.widget.sincronizar()
                cap.blocos, cap.notas = list(novo.blocos), list(novo.notas)
                cap.texto_cru = None
            else:
                cap.texto_cru = aba.widget.texto_todo()
        elif aba.tipo == "recurso":
            recurso = livro.recurso(aba.arquivo)
            if recurso is not None:
                recurso.texto_cru = aba.widget.texto_todo()

    def _sincronizar_tudo(self) -> None:
        for aba in self.abas.abas:
            self._sincronizar_aba(aba)

    def _validar_abas_de_codigo(self) -> None:
        """Um XHTML mal-formado numa aba de código é recusado antes de tocar o disco (AC-004)."""
        self.validacao.limpar()
        for aba in self.abas.abas:
            if aba.tipo != "capitulo" or aba.modo != "codigo" or aba.somente_leitura:
                continue
            erro = xhtml.bem_formado(aba.widget.texto_todo())
            if erro is not None:
                self._relatar_erro_de_xhtml(aba, erro)
                raise ValueError(f"{aba.nome}: {erro} — o livro não foi salvo.")

    def salvar(self, **opcoes: Any) -> Any:
        projeto = self._exigir_projeto()
        if not projeto.caminho:
            return self.salvar_como(**opcoes)
        self._validar_abas_de_codigo()
        self._sincronizar_tudo()
        opcoes.setdefault("ncx", self._preferencia("ncx", None))
        self.status(f"Salvando {projeto.nome}…")
        self.configure(cursor="watch")
        try:
            relatorio = self._gravar_com_recursos(projeto.salvar, opcoes)
        finally:
            self.configure(cursor="")
        if relatorio is None:
            return None
        self._depois_de_salvar(relatorio)
        return relatorio

    def salvar_como(self, caminho: str | None = None, **opcoes: Any) -> Any:
        projeto = self._exigir_projeto()
        if caminho is None:
            sugestao = projeto.caminho or (_nome_seguro(projeto.livro.metadados.titulo) + ".epub")
            caminho = self.caixas.salvar_como(sugestao, diretorio=self._preferencia("diretorios", {}).get("salvar", ""))
            if not caminho:
                return None
        caminho = os.path.abspath(os.fspath(caminho))
        if not caminho.lower().endswith(".epub"):
            caminho += ".epub"
        self._validar_abas_de_codigo()
        self._sincronizar_tudo()
        opcoes.setdefault("ncx", self._preferencia("ncx", None))
        self.configure(cursor="watch")
        try:
            relatorio = self._gravar_com_recursos(lambda **o: projeto.salvar_como(caminho, **o), opcoes)
        finally:
            self.configure(cursor="")
        if relatorio is None:
            return None
        self.recentes.adicionar(caminho)
        self._gravar_preferencia("diretorios", {**self._preferencia("diretorios", {}),
                                               "salvar": os.path.dirname(caminho)})
        self._depois_de_salvar(relatorio)
        return relatorio

    def _gravar_com_recursos(self, gravar: Callable[..., Any], opcoes: dict) -> Any:
        """
        Grava; diante de recursos que não se leem, pergunta se salva sem eles (RG-06, R-03).

        Antes o EPUB saía sem as imagens, por cima do arquivo, com um aviso no log. Agora
        nada se grava sem o usuário escolher: "Não" deixa o arquivo como estava, e devolve
        `None`.
        """
        try:
            return gravar(**opcoes)
        except epub.RecursosIlegiveis as erro:
            lista = "\n".join("  " + r for r in erro.recursos[:12])
            if len(erro.recursos) > 12:
                lista += f"\n  e mais {len(erro.recursos) - 12}"
            if not self.caixas.pergunta(
                    f"{len(erro.recursos)} recurso(s) do livro não se leem mais — o EPUB de onde "
                    f"vinham foi apagado ou movido depois de aberto:\n{lista}\n\n"
                    "Salvar sem eles? (Não: nada é gravado, e o arquivo fica como estava.)",
                    cancelar=False):
                self.status("Nada foi gravado: há recursos que não se leem.")
                return None
            return gravar(**opcoes, sem_ilegiveis=True)

    def _depois_de_salvar(self, relatorio: Any) -> None:
        assert self.projeto is not None
        for aba in self.abas.abas:
            if aba.widget is not None and hasattr(aba.widget, "marcar_limpo"):
                aba.widget.marcar_limpo()
        self._salvo_em = time.strftime("%H:%M")
        for aviso in getattr(relatorio, "avisos", [])[:50]:
            self.log.warning("%s", aviso)
        self.log.info("Salvo: %s (%d capítulos, %.1f s).", self.projeto.caminho, getattr(relatorio, "capitulos", 0),
                      getattr(relatorio, "tempo_s", 0.0))
        ponte = getattr(self.projeto, "ponte", None)
        if ponte is not None:
            self.status(f"Salvo: {self.projeto.nome} — ponte: {ponte.eventos} evento(s) no diário")
        self.atualizar()

    def reverter(self) -> Any:
        projeto = self._exigir_projeto()
        if not projeto.caminho:
            raise ValueError("o livro ainda não foi salvo: não há a que reverter")
        if self._sujo() and not self.caixas.pergunta("Descartar as alterações e voltar ao que está no disco?",
                                                      cancelar=False):
            return None
        relatorio = projeto.reverter()
        self._reabrir_abas()
        self.log.info("Revertido ao salvo: %s.", projeto.caminho)
        self.atualizar()
        return relatorio

    def _reabrir_abas(self) -> None:
        """Depois de reverter ou restaurar: as mesmas abas, recarregadas do modelo novo."""
        assert self.projeto is not None
        abertas = [(a.arquivo, a.tipo) for a in self.abas.abas]
        ativa = self.aba_ativa()
        arquivo_ativo = ativa.arquivo if ativa else None
        self.abas.fechar_todas()
        self.atualizar_navegador()
        self.atualizar_sumario()
        self._atualizar_painel_de_estilos()
        livro = self.projeto.livro
        for arquivo, tipo in abertas:
            if tipo == "capitulo" and livro.capitulo(arquivo) is not None:
                self.abrir_capitulo(arquivo)
            elif tipo == "recurso" and livro.recurso(arquivo) is not None:
                self.abrir_recurso(arquivo)
        if arquivo_ativo:
            aba = self.abas.por_arquivo(arquivo_ativo)
            if aba is not None:
                self.abas.selecionar(aba)
        if not self.abas.abas and livro.capitulos:
            # sem sessão, o primeiro capítulo de texto, não a capa (ED-26, S-16)
            self.abrir_capitulo(livro_ops.primeiro_capitulo_de_texto(livro) or livro.capitulos[0].arquivo)

    def checkpoint_criar(self, rotulo: str | None = None) -> Any:
        projeto = self._exigir_projeto()
        if rotulo is None:
            rotulo = self.caixas.pedir_texto("Ponto de verificação", "Rótulo (opcional):", "")
            if rotulo is None:
                return None
        self._sincronizar_tudo()
        ponto = projeto.checkpoint(rotulo)
        self.log.info("Ponto de verificação: %s.", ponto.caminho)
        self.status(f"Ponto de verificação criado: {ponto.nome}")
        return ponto

    def _escolher_checkpoint(self, titulo: str, ok: str) -> Any:
        projeto = self._exigir_projeto()
        pontos = projeto.checkpoints()
        if not pontos:
            raise ValueError("não há pontos de verificação deste livro (Arquivo → Ponto de verificação → Criar…)")
        rotulos = [f"{p.quando}  {p.rotulo}".rstrip() for p in pontos]
        indice = self.caixas.escolher(titulo, "Ponto de verificação:", rotulos, ok)
        return pontos[indice] if indice is not None else None

    def checkpoint_comparar(self, ponto: Any = None) -> list | None:
        projeto = self._exigir_projeto()
        if ponto is None:
            ponto = self._escolher_checkpoint("Comparar com um ponto de verificação", "Comparar")
            if ponto is None:
                return None
        self._sincronizar_tudo()
        diferencas = projeto.diferenca(ponto)
        self.resultados.definir([Resultado(d.arquivo, d.estado, (d.diff.splitlines() or ["(binário)"])[0][:120],
                                           {"diff": d.diff}) for d in diferencas],
                                f"Diferenças em relação a {ponto.nome}: {len(diferencas)}")
        self._focar_inferior(self.resultados)
        texto = "\n\n".join(f"== {d}\n{d.diff}" if d.diff else f"== {d}" for d in diferencas) or "Nenhuma diferença."
        self.caixas.texto(f"Comparação com {ponto.nome}", texto)
        self.log.info("Comparado com %s: %d diferença(s).", ponto.nome, len(diferencas))
        return diferencas

    def checkpoint_restaurar(self, ponto: Any = None) -> Any:
        projeto = self._exigir_projeto()
        if ponto is None:
            ponto = self._escolher_checkpoint("Restaurar um ponto de verificação", "Restaurar")
            if ponto is None:
                return None
            if not self.caixas.pergunta(f"Substituir o livro atual pelo ponto {ponto.nome}?\n"
                                        "(Nada é gravado até você salvar.)", cancelar=False):
                return None
        relatorio = projeto.restaurar(ponto)
        self._reabrir_abas()
        self.log.info("Restaurado o ponto %s.", ponto.nome)
        self.atualizar()
        return relatorio

    def exportar(self, formato: str | None = None, caminho: str | None = None) -> str | None:
        """A caixa de formato (§7.3) — desde a ED-10 mora em `ui/editor/conversoes.py`."""
        return self.conversoes.exportar(formato, caminho)
