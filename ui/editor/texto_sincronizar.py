"""
O `TextoRico` de volta ao modelo: o `dump` do Tk lido em blocos e trechos, a reconciliação
com o modelo de antes e o `sincronizar`, que devolve o capítulo editado.

Saiu do `ui/editor/texto_rico.py` na PD-35, como mixin que `TextoRico` herda: o comportamento
e os nomes são os de antes.
"""

from __future__ import annotations

import copy
import tkinter as tk
from typing import Any, Iterable, Sequence

from core.editor import modelo
from core.editor.modelo import Bloco, Capitulo, Citacao, Lista
from ui.editor import dump as dump_mod
from ui.editor import tags as T
from ui.editor.dump import ID_DA_FAIXA


class _SincronizarMixin:
    """Os métodos de `TextoRico` deste módulo (a classe os herda)."""

    # ------------------------------------------------------------------
    # Sincronizar (dump) e reconciliar
    # ------------------------------------------------------------------

    def _dump(self, ini: str = "1.0", fim: str = "end-1c") -> list[tuple]:
        """
        O `dump` do intervalo **com as tags já ativas em `ini`** na frente: o Tk só relata
        `tagon` onde a tag começa, e uma tag que vem do bloco anterior (dois títulos
        seguidos, o mesmo `p:titulo4`) não começa dentro do intervalo.
        """
        ini = self.texto.index(ini)
        ativas = [("tagon", tag, ini) for tag in self.texto.tag_names(ini)]
        return ativas + self.texto.dump(ini, fim, all=True)

    def sincronizar(self, reler: bool = False) -> Capitulo | list[Bloco]:
        """
        O capítulo (ou só os blocos, se `carregar_blocos` foi usado) que o widget contém
        agora. Só os blocos tocados desde a última reconciliação são relidos: os outros já
        estão em `_modelo`, que toda edição pela API (ou pelo proxy) mantém. Com `reler`,
        todos passam pelo `dump` — é o que o teste de ida e volta e a medição usam.
        """
        self._reconciliar()
        if reler:
            self._reconciliar(set(self._ordem), reaplicar=False, registrar=False)
        blocos = [self._modelo[i] for i in self._ids_do_capitulo() if i in self._modelo]
        if self._capitulo is None:
            return blocos
        c = self._capitulo
        return Capitulo(arquivo=c.arquivo, titulo=c.titulo, blocos=blocos, notas=self.notas_atuais(),
                        folhas=list(c.folhas), idioma=c.idioma, semantica=c.semantica, cabeca_extra=c.cabeca_extra,
                        avisos=list(c.avisos), namespaces=dict(c.namespaces), linear=c.linear)

    def _blocos_do_dump(self, ids: Iterable[str]) -> dict[str, Bloco]:
        """Relê pelo `dump` só os blocos `ids`, com os anteriores por base (um `dump` só quando são muitos)."""
        saida: dict[str, Bloco] = {}
        registro = self.registro
        ids = list(ids)
        if len(ids) > 8 and len(ids) * 2 > len(self._ordem):
            pedidos = set(ids)
            itens = self._dump("1.0", "end-1c")
            blocos, notas = dump_mod.dump_para_blocos(itens, registro, self._modelo)
            saida = {b.id: b for b in blocos if b.id in pedidos}
            for nota in notas:
                for paragrafo in nota.blocos:
                    if paragrafo.id in pedidos:
                        saida[paragrafo.id] = paragrafo
            return saida
        for bloco_id in ids:
            if bloco_id not in self._ordem:
                continue
            ini, fim = self._inicio_de(bloco_id), self._fim_de(bloco_id)
            marca = self._marca(bloco_id)
            itens = [("mark", marca, ini)] + [it for it in self._dump(ini, fim) if it[0] != "mark"]
            blocos, notas = dump_mod.dump_para_blocos(itens, registro, self._modelo)
            if blocos:
                saida[bloco_id] = blocos[0]
            elif notas and notas[0].blocos:
                saida[bloco_id] = notas[0].blocos[0]
        return saida

    def _reconciliar(self, ids: Iterable[str] | None = None, coalescer: bool | None = None,
                     rotulo: str = "", reaplicar: bool = True, registrar: bool = True) -> None:
        """
        Reaplica tags e fontes nos blocos tocados, relê o modelo deles e registra o ponto
        de desfazer. Um parágrafo da faixa de notas entra no ponto como a **nota** inteira.
        Dentro de um ponto composto (`_abrir_composto`), só acumula os ids.
        """
        if self._reconciliando:
            return
        if self._reconciliacao_agendada is not None:
            try:
                self.after_cancel(self._reconciliacao_agendada)
            except tk.TclError:
                pass
            self._reconciliacao_agendada = None
        tocados = set(self._tocados)
        ids = (set(ids) if ids is not None else set()) | tocados
        self._tocados.clear()
        if not ids:
            return
        self._reconciliando = True
        try:
            for bloco_id in [i for i in ids if i in self._ordem and self._vazio(i)]:
                self._remover_bloco(bloco_id)
            vivos = [i for i in self._ordem if i in ids]
            for bloco_id in vivos:
                if reaplicar or bloco_id in tocados:
                    self._reaplicar_tags(bloco_id)
            novos = self._blocos_do_dump(vivos)
        finally:
            self._reconciliando = False
        sumidos = [i for i in ids if i not in vivos]
        de_nota = {i: self._nota_do_paragrafo(i) for i in ids}
        ids_do_capitulo = [i for i in ids if not de_nota[i] and i != ID_DA_FAIXA]
        notas_tocadas = list(dict.fromkeys(n for i in sorted(ids, key=self._posicao_para_ordenar)
                                           if (n := de_nota[i])))
        antes = [self._antes_forcado.pop(i, None) or self._modelo[i]
                 for i in sorted(ids_do_capitulo, key=self._posicao_para_ordenar) if i in self._modelo]
        for i in ids:
            self._antes_forcado.pop(i, None)
        antes += [copy.deepcopy(n) for n in (self._nota_cache(nid) for nid in notas_tocadas) if n is not None]
        indices = {i: self._posicoes_antigas.get(i, self._ordem.index(i) if i in self._ordem else 0)
                   for i in ids_do_capitulo}
        indices.update({nid: k for k, n in enumerate(self._notas) for nid in notas_tocadas if n.id == nid})
        for bloco_id, bloco in novos.items():
            self._modelo[bloco_id] = bloco
        for bloco_id in sumidos:
            self._modelo.pop(bloco_id, None)
            self._ptags.pop(bloco_id, None)
        depois = [novos[i] for i in vivos if i in novos and not de_nota[i]]
        for nid in notas_tocadas:
            montada = self._montar_nota(nid)
            cache = self._nota_cache(nid)
            if montada is not None:
                depois.append(montada)
                if cache is None:
                    self._notas.append(montada)
                else:
                    self._notas[self._notas.index(cache)] = montada
            elif cache is not None:
                self._notas.remove(cache)
        ids_do_ponto = sorted(ids_do_capitulo, key=self._posicao_para_ordenar) + notas_tocadas
        if self._composto:
            self._ids_compostos.update(ids_do_ponto)
        elif registrar and not self._em_carga and not self._em_desfazer:
            coalescer = self._simples if coalescer is None else coalescer
            self._registrar_ponto(ids_do_ponto, antes, depois, indices, coalescer, rotulo)
        self._simples = False
        self.calha.redesenhar()
        if self.celula:
            self.ajustar_altura()

    def _registrar_ponto(self, ids: Sequence[str], antes: list[Any], depois: list[Any], indices: dict[str, int],
                         coalescer: bool = False, rotulo: str = "") -> bool:
        """Um ponto no histórico, se algo mudou; avisa `<<Mudou>>`. Devolve se registrou."""
        if antes == depois or modelo.igual(antes, depois):      # `==` é o atalho barato para o "nada mudou"
            return False
        self.historico.ponto(self.arquivo, list(ids), antes, depois, coalescer=coalescer, rotulo=rotulo,
                             indices=indices)
        self._sujo = True
        try:
            self.texto.event_generate("<<Mudou>>")
        except tk.TclError:
            pass
        return True

    # -- pontos compostos: várias edições, um desfazer --------------------------

    def _abrir_composto(self, rotulo: str = "") -> None:
        """Até `_fechar_composto`, as reconciliações só acumulam ids; o ponto sai no fim, inteiro."""
        if self._composto == 0:
            self._reconciliar()
            self._ids_compostos = set()
            self._modelo_antes = dict(self._modelo)
            self._notas_antes = [copy.deepcopy(n) for n in self._notas]
            self._posicoes_do_composto = {i: k for k, i in enumerate(self._ordem)}
            self._rotulo_composto = rotulo
        self._composto += 1

    def _fechar_composto(self) -> None:
        self._composto -= 1
        if self._composto > 0:
            return
        self._reconciliar()
        ids = set(self._ids_compostos)
        self._ids_compostos = set()
        if not ids or self._em_carga or self._em_desfazer:
            return
        notas_antes = {n.id: n for n in self._notas_antes}
        notas_depois = {n.id: n for n in self._notas}
        ids_de_nota = [i for i in ids if i in notas_antes or i in notas_depois]
        ids_de_bloco = sorted((i for i in ids if i not in ids_de_nota),
                              key=lambda i: self._posicoes_do_composto.get(i, self._posicao_para_ordenar(i)))
        antes = [self._modelo_antes[i] for i in ids_de_bloco if i in self._modelo_antes]
        antes += [notas_antes[i] for i in ids_de_nota if i in notas_antes]
        depois = [self._modelo[i] for i in ids_de_bloco if i in self._modelo and i in self._ordem]
        depois += [notas_depois[i] for i in ids_de_nota if i in notas_depois]
        indices = {i: self._posicoes_do_composto.get(i, self._posicao_para_ordenar(i)) for i in ids_de_bloco}
        indices.update({i: k for k, n in enumerate(self._notas_antes) for i in ids_de_nota if n.id == i})
        self._registrar_ponto(ids_de_bloco + ids_de_nota, antes, depois, indices, False, self._rotulo_composto)
        self._modelo_antes = {}
        self._notas_antes = []

    def _posicao_para_ordenar(self, bloco_id: str) -> int:
        if bloco_id in self._ordem:
            return self._ordem.index(bloco_id)
        return self._posicoes_antigas.get(bloco_id, len(self._ordem))

    def _vazio(self, bloco_id: str) -> bool:
        return self.texto.compare(self._inicio_de(bloco_id), ">=", self._fim_de(bloco_id))

    def _remover_bloco(self, bloco_id: str) -> None:
        """Tira o bloco da ordem e do registro (o texto dele é apagado por quem chama)."""
        if bloco_id in self._ordem:
            self._posicoes_antigas[bloco_id] = len(self._ids_do_capitulo()) if self._nota_do_paragrafo(bloco_id) \
                else self._ordem.index(bloco_id)
            self._ordem.remove(bloco_id)
        try:
            self.texto.mark_unset(self._marca(bloco_id))
        except tk.TclError:
            pass
        nome = self.registro.nome_de(bloco_id)
        if nome:
            self.registro.esquecer(nome)
            try:
                self.texto.nametowidget(nome).destroy()
            except (tk.TclError, KeyError):
                pass

    def _reaplicar_tags(self, bloco_id: str) -> None:
        """
        As tags de parágrafo cobrem o bloco inteiro; a fonte derivada segue os marcadores.
        Um `dump` só por bloco: dele saem as tags presentes (as únicas que vale a pena
        tirar — `tag_names()` do widget inteiro tem centenas) e as corridas de texto.
        """
        ini, fim = self._inicio_de(bloco_id), self._fim_de(bloco_id)
        ptags = self._ptags.get(bloco_id, ("p:corpo",))
        texto = self.texto
        composto = isinstance(self._modelo.get(bloco_id), (Lista, Citacao))
        itens = self._dump(ini, fim)
        presentes = {valor for chave, valor, _i in itens if chave in ("tagon", "tagoff")}
        for tag in presentes:
            if tag.startswith("fonte:"):
                texto.tag_remove(tag, ini, fim)
            elif tag in ptags or tag.startswith(("li:", "sub:", "pid:", "pcls:", "pex:")):
                continue
            elif tag.startswith(("p:", "lista:", "marc:", "ini:")) or tag == "cit":
                texto.tag_remove(tag, ini, fim)
            elif T.e_de_paragrafo(tag) and not composto:
                texto.tag_remove(tag, ini, fim)
        for tag in ptags:
            self._garantir_tag(tag)
            texto.tag_add(tag, ini, fim)
        estilo = next((T.valor(t) for t in ptags if t.startswith("p:")), "corpo")
        for inicio, tags, final in self._runs(ini, fim, itens):
            ctags = tuple(t for t in tags if T.e_de_caractere(t))
            texto.tag_add(self._tag_de_fonte(estilo, ctags), inicio, final)

    def _runs(self, ini: str, fim: str, itens: list[tuple] | None = None) -> list[tuple[str, frozenset, str]]:
        """`(inicio, tags, fim)` das corridas de texto com o mesmo conjunto de tags em `[ini, fim)`."""
        ativas: set[str] = set()
        runs: list[tuple[str, frozenset, str]] = []
        for chave, valor, indice in (itens if itens is not None else self._dump(ini, fim)):
            if chave == "tagon":
                ativas.add(valor)
            elif chave == "tagoff":
                ativas.discard(valor)
            elif chave == "text":
                final = self.texto.index(f"{indice}+{len(valor)}c")
                chaves = frozenset(t for t in ativas if T.e_de_caractere(t))
                if runs and runs[-1][1] == chaves and runs[-1][2] == indice:
                    runs[-1] = (runs[-1][0], chaves, final)
                else:
                    runs.append((indice, chaves, final))
        return runs
