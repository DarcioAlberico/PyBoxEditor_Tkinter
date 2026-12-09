"""
As quebras, o separador e a marca de página (§8.10) e as notas de rodapé e de fim do
`TextoRico` (§8.8): inserir, renumerar, ir e voltar, a faixa de notas e o apagar por palavra.

Saiu do `ui/editor/texto_rico.py` na PD-35, como mixin que `TextoRico` herda: o comportamento
e os nomes são os de antes.
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING

from core.editor import modelo
from core.editor.modelo import (Capitulo, Citacao, ItemDeLista, Lista, MarcaDePagina, Nota, Paragrafo, QuebraDePagina,
                                Separador)
from ui.editor import tags as T
from ui.editor.dump import ID_DA_FAIXA, FaixaDeNotas
from ui.editor.tabela import GradeDeTabela
from ui.editor.texto_rico_comum import (_RE_PALAVRA_ANTES, _RE_PALAVRA_DEPOIS, MARCA_DE_INSERCAO, TIPOS_DE_NOTA,
                                        TIPOS_DE_OBJETO, _achatar, _montar_lista)

if TYPE_CHECKING:
    from ui.editor.texto_rico import TextoRico


class _NotasMixin:
    """Os métodos de `TextoRico` deste módulo (a classe os herda)."""

    # ------------------------------------------------------------------
    # Quebras, separador, marca de página (§8.10)
    # ------------------------------------------------------------------

    def inserir_quebra_suave(self) -> bool:
        """`Shift+Enter`: um `\\n` com `qs` — `quebra_antes` no trecho seguinte."""
        if self.selecao():
            self.apagar_selecao()
        if not self._ids_do_capitulo():
            self.inserir("")
        indice = self.texto.index("insert")
        bloco_id = self._bloco_em(indice)
        bloco = self._modelo.get(bloco_id) if bloco_id else None
        if bloco_id is None or isinstance(bloco, TIPOS_DE_OBJETO) or not self._pode_editar(indice):
            return False
        while "marcador" in self.texto.tag_names(indice):
            indice = self.texto.index(f"{indice}+1c")
        ptags, _c, estilo = self._tags_para_inserir(indice)
        self.texto.mark_set(MARCA_DE_INSERCAO, indice)
        self.texto.mark_gravity(MARCA_DE_INSERCAO, "right")
        self._inserir_segmento("\n", ptags, (), estilo, ("qs", "quebra", "protegido"))
        self.texto.mark_set("insert", MARCA_DE_INSERCAO)
        self.texto.mark_unset(MARCA_DE_INSERCAO)
        self._simples = False
        self._reconciliar({bloco_id})
        return True

    def inserir_quebra_de_pagina(self) -> str:
        """`Ctrl+Enter`: uma `QuebraDePagina` no cursor (parte o parágrafo); desenhada "— quebra de página —"."""
        if self.celula:
            raise ValueError("uma célula de tabela não recebe quebra de página")
        return self.inserir_bloco_no_cursor(QuebraDePagina())

    def inserir_separador(self) -> str:
        return self.inserir_bloco_no_cursor(Separador())

    def inserir_marca_de_pagina(self, pagina: int) -> str:
        return self.inserir_bloco_no_cursor(MarcaDePagina(pagina=int(pagina)))

    # ------------------------------------------------------------------
    # Notas (§8.8)
    # ------------------------------------------------------------------

    def inserir_nota(self, tipo: str = "rodape") -> str:
        """
        Uma nota nova: a referência protegida no cursor, a nota (um parágrafo vazio) na
        faixa, o cursor na nota (`Esc` volta). Devolve o id da nota. Numa célula, a nota
        vai para o capítulo de fora.
        """
        if tipo not in TIPOS_DE_NOTA:
            raise ValueError(f"tipo de nota desconhecido: {tipo!r} (rodape ou fim)")
        if self.selecao():
            self.apagar_selecao()
        if not self._ids_do_capitulo():
            self.inserir("")
        indice = self.texto.index("insert")
        if self.em_nota():
            raise ValueError("uma nota não recebe outra nota: saia da faixa de notas (Esc)")
        bloco_id = self._bloco_em(indice)
        if bloco_id is None or isinstance(self._modelo.get(bloco_id), TIPOS_DE_OBJETO) \
                or not self._pode_editar(indice):
            raise ValueError("o cursor precisa estar num parágrafo para receber a referência da nota")
        while "marcador" in self.texto.tag_names(indice):
            indice = self.texto.index(f"{indice}+1c")
        raiz = self._raiz()
        nota = Nota(tipo=tipo, blocos=[Paragrafo(trechos=[], estilo="nota")])
        raiz._abrir_composto("nota")
        if raiz is not self:
            self._abrir_composto("nota")
        try:
            raiz._criar_nota(nota)
            ptags, _c, estilo = self._tags_para_inserir(indice)
            self.texto.mark_set(MARCA_DE_INSERCAO, indice)
            self.texto.mark_gravity(MARCA_DE_INSERCAO, "right")
            self._inserir_segmento(self._glifo_da_nota(nota.id), ptags, (), estilo,
                                   (T.nome("nota:", nota.id), "protegido"))
            self.texto.mark_set("insert", MARCA_DE_INSERCAO)
            self.texto.mark_unset(MARCA_DE_INSERCAO)
            self._simples = False
            self._reconciliar({bloco_id})
            raiz._renumerar()
        finally:
            if raiz is not self:
                self._fechar_composto()
            raiz._fechar_composto()
        raiz.ir_para_nota(nota.id)
        return nota.id

    def _criar_nota(self, nota: Nota) -> None:
        """Põe a nota na faixa (rodapé depois do último rodapé; fim no fim) e na lista de notas."""
        assert not self.celula and self._composto > 0      # o ponto é o composto de quem chamou
        if nota.tipo == "rodape":
            posicao = max((k for k, n in enumerate(self._notas) if n.tipo == "rodape"), default=-1) + 1
        else:
            posicao = len(self._notas)
        self._desenhar_faixa()
        seguinte = self._notas[posicao].id if posicao < len(self._notas) else None
        antes_de = self._paragrafos_da_nota(seguinte)[0] if seguinte and self._paragrafos_da_nota(seguinte) else None
        self._desenhar_nota(nota, antes_de)
        self._notas.insert(posicao, copy.deepcopy(nota))
        self._tocados.update(self._paragrafos_da_nota(nota.id))
        self._reconciliar()
        self._renumerar_na_tela()

    def _renumerar(self) -> None:
        """
        A ordem das notas pela primeira referência (rodapé antes de fim), como
        `modelo.renumerar_notas`; se a ordem mudou, a faixa é redesenhada; os números
        na tela são refeitos sempre.
        """
        if self.celula:
            self._raiz()._renumerar()
            return
        self._reconciliar()
        if not self._notas:
            return
        cap = Capitulo(arquivo=self.arquivo, blocos=[self._modelo[i] for i in self._ids_do_capitulo()
                                                    if i in self._modelo], notas=list(self._notas))
        modelo.renumerar_notas(cap)
        nova_ordem = [n.id for n in cap.notas]
        if nova_ordem != [n.id for n in self._notas]:
            self._notas = [self._nota_cache(i) for i in nova_ordem if self._nota_cache(i) is not None]
            self._redesenhar_faixa()
        self._renumerar_na_tela()

    def _redesenhar_faixa(self) -> None:
        """A faixa de notas de novo, na ordem de `_notas`, sem ponto (o modelo não muda)."""
        if not self._tem_faixa():
            return
        posicao = self.posicao()
        notas = [self._montar_nota(n.id) or n for n in self._notas]
        self._em_carga = True
        try:
            inicio = self._inicio_de(ID_DA_FAIXA)
            for bloco_id in [i for i in self._ordem if i == ID_DA_FAIXA or self._nota_do_paragrafo(i)]:
                self._remover_bloco(bloco_id)
                self._modelo.pop(bloco_id, None)
                self._ptags.pop(bloco_id, None)
            # Até `end-1c`, não `end`: apagar da cabeça de uma linha até `end` leva junto a quebra
            # de linha da linha anterior (é como o Tk evita uma última linha vazia).
            self.texto.delete(inicio, "end-1c")
            self._desenhar_faixa()
            for nota in notas:
                self._desenhar_nota(nota)
        finally:
            self._em_carga = False
        self._tocados.clear()
        if posicao[0] and posicao[0] in self._ordem:
            self.ir_para(posicao[0], posicao[1])

    def _renumerar_na_tela(self) -> None:
        """Os glifos das referências e os números dos marcadores da faixa, sem tocar o modelo."""
        raiz = self._raiz()
        alvos: list[TextoRico] = [self]
        for nome in self.registro.nomes():
            widget = self.registro.widget_de(nome)
            if isinstance(widget, GradeDeTabela):
                alvos.extend(c for fila in widget.celulas for c in fila)
        for alvo in alvos:
            texto = alvo.texto
            alvo._em_carga = True
            try:
                for tag in texto.tag_names():
                    if tag.startswith("nota:"):
                        glifo = raiz._glifo_da_nota(T.valor(tag))
                        faixas = texto.tag_ranges(tag)
                        for a, b in zip(faixas[::2], faixas[1::2]):
                            if texto.get(a, b) != glifo:
                                tags = texto.tag_names(a)
                                texto.delete(a, b)
                                texto.insert(a, glifo, tags)
                    elif tag.startswith("ncab:"):
                        numero = f"{raiz._glifo_da_nota(T.valor(tag))} "
                        faixas = texto.tag_ranges(tag)
                        for a, b in zip(faixas[::2], faixas[1::2]):
                            if texto.get(a, b) != numero:
                                tags = texto.tag_names(a)
                                texto.delete(a, b)
                                texto.insert(a, numero, tags)
            finally:
                alvo._em_carga = False

    def ir_para_nota(self, nota_id: str) -> bool:
        """O cursor no começo do texto da nota (e a origem guardada para `voltar_da_nota`)."""
        raiz = self._raiz()
        ids = raiz._paragrafos_da_nota(nota_id)
        if not ids:
            return False
        raiz.ir_para(ids[0], 0)
        raiz.foco()
        return True

    def voltar_da_nota(self) -> bool:
        """`Esc` na faixa: o cursor volta para depois da referência da nota em que está."""
        nota_id = self.em_nota()
        if nota_id is None:
            return False
        referencias = self._referencias_de(nota_id)
        if referencias:
            widget, indice = referencias[0]
            widget.texto.tag_remove("sel", "1.0", "end")
            widget.texto.mark_set("insert", f"{indice}+1c")
            widget.texto.see("insert")
            widget.foco()
            return True
        primeiro = self._ids_do_capitulo()
        if primeiro:
            self.ir_para(primeiro[0], 0)
        return bool(primeiro)

    def nota_no_cursor(self) -> str | None:
        """O id da nota cuja referência está sob o cursor (antes ou depois dele)."""
        indice = self.texto.index("insert")
        nota = self._e_referencia_de_nota(indice)
        if not nota and self.texto.compare(indice, ">", "1.0"):
            nota = self._e_referencia_de_nota(f"{indice}-1c")
        return nota or None

    def apagar_nota(self, nota_id: str) -> bool:
        """Apaga a nota e toda referência a ela (um desfazer só); renumera."""
        raiz = self._raiz()
        if raiz is not self:
            return raiz.apagar_nota(nota_id)
        if self._nota_cache(nota_id) is None and not self._referencias_de(nota_id):
            return False
        tag = T.nome("nota:", nota_id)
        self._abrir_composto("apagar nota")
        try:
            faixas = self.texto.tag_ranges(tag)
            for a, b in reversed(list(zip(faixas[::2], faixas[1::2]))):
                self.texto.delete(a, b)
            for nome in self.registro.nomes():
                widget = self.registro.widget_de(nome)
                if isinstance(widget, GradeDeTabela):
                    for fila in widget.celulas:
                        for celula in fila:
                            f = celula.texto.tag_ranges(tag)
                            for a, b in reversed(list(zip(f[::2], f[1::2]))):
                                celula.texto.delete(a, b)
                            celula._reconciliar()
            self._reconciliar()
            self._apagar_paragrafos_da_nota(nota_id)
            self._reconciliar()
            self._renumerar()
        finally:
            self._fechar_composto()
        return True

    def mudar_tipo_da_nota(self, nota_id: str, tipo: str) -> bool:
        """Rodapé ↔ fim: a tag `dn:` dos parágrafos muda, a faixa é reordenada e renumerada."""
        if tipo not in TIPOS_DE_NOTA:
            raise ValueError(f"tipo de nota desconhecido: {tipo!r}")
        raiz = self._raiz()
        if raiz is not self:
            return raiz.mudar_tipo_da_nota(nota_id, tipo)
        ids = self._paragrafos_da_nota(nota_id)
        cache = self._nota_cache(nota_id)
        if not ids or cache is None or cache.tipo == tipo:
            return False
        nova = T.nome("dn:", f"{nota_id}|{tipo}")
        self._abrir_composto("tipo da nota")
        try:
            for pid in ids:
                self._ptags[pid] = tuple(t for t in self._ptags[pid] if not t.startswith("dn:")) + (nova,)
                self._tocados.add(pid)
            self._reconciliar(ids, coalescer=False)
            self._renumerar()
        finally:
            self._fechar_composto()
        return True

    def apagar(self, ini: str, fim: str) -> bool:
        """Apaga `[ini, fim)`; recusa o que toca uma faixa protegida. Entre blocos, junta as pontas."""
        ini, fim = self.texto.index(ini), self.texto.index(fim)
        if self.texto.compare(ini, ">=", fim) or not self._pode_editar(ini, fim):
            return False
        blocos = self._blocos_entre(ini, fim)
        if len(blocos) > 1 or (blocos and self.texto.compare(fim, ">=", self._fim_de(blocos[0]))):
            return self._apagar_entre_blocos(ini, fim, blocos)
        self._simples = self.texto.compare(fim, "==", f"{ini}+1c")
        self.texto.delete(ini, fim)
        self.texto.mark_set("insert", ini)
        self._reconciliar()
        return True

    def apagar_bloco(self, bloco_id: str) -> bool:
        """Apaga um bloco inteiro pela API (respeita `protegido`); é o que "Cabeçalho em legenda" usa (ED-05)."""
        if bloco_id not in self._ordem:
            return False
        return self.apagar(self._inicio_de(bloco_id), self._fim_de(bloco_id))

    def _apagar_entre_blocos(self, ini: str, fim: str, blocos: list[str]) -> bool:
        """
        Uma seleção que cruza blocos: os do meio somem; a cauda junta-se à cabeça (a
        marca da cauda some); o `\\n` terminal do último fica, como terminal da cabeça.
        """
        texto = self.texto
        primeiro, ultimo = blocos[0], blocos[-1]
        inicio_primeiro, fim_ultimo = self._inicio_de(primeiro), self._fim_de(ultimo)
        inteiro = texto.compare(ini, "<=", inicio_primeiro) and texto.compare(fim, ">=", fim_ultimo)
        if not inteiro and texto.compare(fim, ">=", fim_ultimo):
            fim = texto.index(f"{fim_ultimo}-1c")
        tocados = set(blocos)
        for bloco_id in blocos[1:]:
            self._remover_bloco(bloco_id)
        if inteiro:
            self._remover_bloco(primeiro)
        self._simples = False
        texto.delete(ini, fim)
        texto.mark_set("insert", ini)
        self._garantir_um_bloco(tocados)
        self._reconciliar(tocados)
        return True

    def _garantir_um_bloco(self, tocados: set[str]) -> None:
        """Um capítulo nunca fica sem bloco: apagado tudo, sobra um parágrafo vazio (e nada de texto órfão)."""
        if self._ids_do_capitulo():
            return
        self._em_carga = True
        try:
            novo = Paragrafo(trechos=[])
            if self._tem_faixa():
                self.texto.delete("1.0", self._inicio_de(ID_DA_FAIXA))
                self._desenhar_bloco(novo, "1.0", ID_DA_FAIXA)
            else:
                self.texto.delete("1.0", "end")
                self._desenhar_bloco(novo, "end-1c")
        finally:
            self._em_carga = False
        self.texto.mark_set("insert", self._inicio_de(novo.id))
        tocados.add(novo.id)

    def _garantir_notas(self, tocados: set[str]) -> None:
        """Uma nota cujos parágrafos foram todos apagados na faixa fica com um parágrafo vazio."""
        for nota in list(self._notas):
            if self._paragrafos_da_nota(nota.id):
                continue
            seguinte = next((i for i in self._ordem[self._ordem.index(ID_DA_FAIXA) + 1:]
                             if self._numero_da_nota(self._nota_do_paragrafo(i) or "") > self._numero_da_nota(nota.id)),
                            None) if self._tem_faixa() else None
            vazia = Nota(id=nota.id, tipo=nota.tipo, blocos=[Paragrafo(trechos=[], estilo="nota")])
            self._em_carga = True
            try:
                if not self._tem_faixa():
                    self._desenhar_faixa()
                self._desenhar_nota(vazia, seguinte)
            finally:
                self._em_carga = False
            tocados.update(self._paragrafos_da_nota(nota.id))

    def apagar_selecao(self) -> bool:
        """
        Apaga a seleção: um objeto selecionado inteiro sai com desfazer; texto, pela
        guarda; uma referência de nota selecionada sai — e leva a nota, se era a última
        referência dela (§8.8). A faixa de notas nunca sai: a seleção pára antes dela.
        """
        selecao = self.selecao()
        if not selecao:
            return False
        ini, fim = selecao
        self._deselecionar_objetos()
        self.texto.tag_remove("sel", "1.0", "end")
        if self._tem_faixa() and self.texto.compare(ini, "<", self._inicio_de(ID_DA_FAIXA)) \
                and self.texto.compare(fim, ">", self._inicio_de(ID_DA_FAIXA)):
            fim = self._inicio_de(ID_DA_FAIXA)
            if self.texto.compare(ini, ">=", fim):
                return False
        blocos = self._blocos_entre(ini, fim)
        if self.texto.compare(self._inicio_de(blocos[-1]), ">=", fim) and len(blocos) > 1:
            blocos = blocos[:-1]          # a seleção termina exatamente onde o último começa
        if ID_DA_FAIXA in blocos:
            return False
        referencias = self._referencias_entre(ini, fim)
        raiz = self._raiz()
        if raiz is not self:
            raiz._abrir_composto("apagar")
        self._abrir_composto("apagar")
        try:
            apagou = self._apagar_intervalo(ini, fim, blocos)
            if apagou and referencias:
                for nota_id in referencias:
                    if not raiz._referencias_de(nota_id):
                        raiz._apagar_paragrafos_da_nota(nota_id)
                raiz._renumerar()
        finally:
            self._fechar_composto()
            if raiz is not self:
                raiz._fechar_composto()
        return apagou

    def _apagar_intervalo(self, ini: str, fim: str, blocos: list[str]) -> bool:
        inteiros = [b for b in blocos if self.texto.compare(self._inicio_de(b), ">=", ini)
                    and self.texto.compare(self._fim_de(b), "<=", fim)]
        if inteiros and len(inteiros) == len(blocos):
            texto = self.texto
            for bloco_id in blocos:
                self._remover_bloco(bloco_id)
            self._simples = False
            texto.delete(ini, fim)
            texto.mark_set("insert", ini)
            tocados = set(blocos)
            self._garantir_um_bloco(tocados)
            self._garantir_notas(tocados)
            self._reconciliar(tocados)
            return True
        if not self._pode_editar_selecao(ini, fim, inteiros):
            return False
        if len(blocos) > 1:
            return self._apagar_entre_blocos(ini, fim, blocos)
        return self._apagar_com_referencias(ini, fim)

    def _apagar_com_referencias(self, ini: str, fim: str) -> bool:
        """`apagar` dentro de um bloco, aceitando referências de nota no intervalo."""
        ini, fim = self.texto.index(ini), self.texto.index(fim)
        if self.texto.compare(ini, ">=", fim) or not self._pode_editar_selecao(ini, fim, []):
            return False
        self._simples = False
        self.texto.delete(ini, fim)
        self.texto.mark_set("insert", ini)
        self._reconciliar()
        return True

    def _pode_editar_selecao(self, ini: str, fim: str, inteiros: list[str]) -> bool:
        """
        Numa seleção, o protegido só é aceitável dentro de blocos inteiros — ou quando é
        uma referência de nota ou uma ilha inline (um caractere-objeto, que se apaga).
        """
        texto = self.texto
        i, fim = texto.index(ini), texto.index(fim)
        while texto.compare(i, "<", fim):
            tags = texto.tag_names(i)
            if "protegido" in tags and not any(T.e_quebra(t) for t in tags) and "invisivel" not in tags \
                    and not any(t.startswith("nota:") for t in tags) and not self._e_ilha_inline(i):
                if self._bloco_em(i) not in inteiros:
                    return False
            i = texto.index(f"{i}+1c")
        return True

    def _e_ilha_inline(self, indice: str) -> bool:
        if "objeto" not in self.texto.tag_names(indice):
            return False
        bloco_id = self._bloco_em(indice)
        return bloco_id is not None and not isinstance(self._modelo.get(bloco_id), TIPOS_DE_OBJETO)

    def _referencias_entre(self, ini: str, fim: str) -> list[str]:
        """Os ids das notas referenciadas em `[ini, fim)`, na ordem, sem repetir."""
        texto = self.texto
        saida: list[str] = []
        i, fim = texto.index(ini), texto.index(fim)
        while texto.compare(i, "<", fim):
            nota = self._e_referencia_de_nota(i)
            if nota and nota not in saida:
                saida.append(nota)
            i = texto.index(f"{i}+1c")
        return saida

    def _referencias_de(self, nota_id: str) -> list[tuple["TextoRico", str]]:
        """`(widget, índice)` de cada referência à nota, no texto de fora e nas células."""
        tag = T.nome("nota:", nota_id)
        saida = [(self, str(a)) for a in self.texto.tag_ranges(tag)[::2]]
        for nome in self.registro.nomes():
            widget = self.registro.widget_de(nome)
            if isinstance(widget, GradeDeTabela):
                for fila in widget.celulas:
                    for celula in fila:
                        saida.extend((celula, str(a)) for a in celula.texto.tag_ranges(tag)[::2])
        return saida

    def _apagar_paragrafos_da_nota(self, nota_id: str) -> None:
        for pid in self._paragrafos_da_nota(nota_id):
            self._apagar_bloco_sem_ponto(pid)
            self._tocados.add(pid)
        if self._tem_faixa() and not any(self._nota_do_paragrafo(i) for i in self._ordem):
            self._apagar_bloco_sem_ponto(ID_DA_FAIXA)

    def enter(self) -> bool:
        """
        Novo bloco no cursor (fora de lista e citação); item ou parágrafo interno dentro.
        Sobre um objeto, a ação principal (§7.4); sobre uma referência de nota, vai à
        nota; depois de um objeto (no `\\n` dele), abre um parágrafo a seguir.
        """
        if self.selecao():
            objeto = self._objeto_da_selecao()
            if objeto is not None:
                self._ativar_objeto(self._modelo[objeto])
                return True
            self.apagar_selecao()
        if not self._ids_do_capitulo():
            return self.inserir("")
        indice = self.texto.index("insert")
        nota = self._e_referencia_de_nota(indice) or (
            self._e_referencia_de_nota(f"{indice}-1c") if self.texto.compare(indice, ">", "1.0") else "")
        if nota and nota in self.ids_das_notas():
            self.ir_para_nota(nota)
            return True
        bloco_id = self._bloco_em(indice)
        bloco = self._modelo.get(bloco_id)
        if isinstance(bloco, TIPOS_DE_OBJETO):
            if self._sobre_objeto(indice) and not isinstance(bloco, FaixaDeNotas):
                self._ativar_objeto(bloco)
                return True
            seguinte = self._seguinte(bloco_id)
            if isinstance(bloco, FaixaDeNotas) and seguinte is not None:
                self.texto.mark_set("insert", self.indice_de(seguinte, 0) or self._inicio_de(seguinte))
                return True
            novo = Paragrafo(trechos=[])
            self._desenhar_bloco(novo, self._fim_de(bloco_id), seguinte)
            self.texto.mark_set("insert", self._inicio_de(novo.id))
            self._reconciliar({novo.id})
            return True
        while "marcador" in self.texto.tag_names(indice) and self.texto.compare(indice, "<", self._fim_de(bloco_id)):
            indice = self.texto.index(f"{indice}+1c")
        if not self._pode_editar(indice):
            return False
        if isinstance(bloco, Lista):
            return self._enter_na_lista(bloco_id, indice)
        ptags = self._ptags[bloco_id]
        if isinstance(bloco, Citacao):
            self.texto.mark_set(MARCA_DE_INSERCAO, indice)
            self.texto.mark_gravity(MARCA_DE_INSERCAO, "right")
            self._inserir_segmento("\n", ptags, (), "citacao", ("qp", "quebra", "protegido"))
            self.texto.mark_set("insert", MARCA_DE_INSERCAO)
            self.texto.mark_unset(MARCA_DE_INSERCAO)
            self._simples = False
            self._reconciliar({bloco_id})
            return True
        estilo = next((T.valor(t) for t in ptags if t.startswith("p:")), "corpo")
        novo_estilo = "corpo" if estilo.startswith("titulo") else estilo
        novas_ptags = (T.nome("p:", novo_estilo),) if novo_estilo != estilo else ptags
        novo_id = modelo.id_novo()
        self._simples = False
        self.texto.insert(indice, "\n", ptags)
        depois = self.texto.index(f"{indice}+1c")
        self.texto.mark_set(self._marca(novo_id), depois)
        self.texto.mark_gravity(self._marca(novo_id), "left")
        self._ordem.insert(self._ordem.index(bloco_id) + 1, novo_id)
        self._ptags[novo_id] = novas_ptags
        self.texto.mark_set("insert", depois)
        self._reconciliar({bloco_id, novo_id})
        return True

    def _enter_na_lista(self, bloco_id: str, indice: str) -> bool:
        lista = self._modelo[bloco_id]
        assert isinstance(lista, Lista)
        item_i, par_i, desloc = self._posicao_na_lista(bloco_id, indice)
        itens = list(_achatar(lista, 1))
        nivel, item, dona = itens[item_i]
        paragrafo = item.paragrafos[par_i]
        if not modelo.texto_de(paragrafo).strip() and len(item.paragrafos) == 1:
            return self._sair_da_lista(bloco_id, item_i)
        antes, depois = modelo.dividir_paragrafo(paragrafo, desloc)
        novos = list(itens)
        novos[item_i] = (nivel, ItemDeLista(paragrafos=item.paragrafos[:par_i] + [antes]), dona)
        novos.insert(item_i + 1, (nivel, ItemDeLista(paragrafos=[depois] + item.paragrafos[par_i + 1:]), dona))
        nova = _montar_lista(lista, novos)
        self._reescrever_bloco(bloco_id, nova)
        self.ir_para(bloco_id, self._deslocamento_do_item(nova, item_i + 1))
        return True

    def _sair_da_lista(self, bloco_id: str, item_i: int) -> bool:
        """O item vira parágrafo(s) depois da lista (que se parte, se ele estava no meio); vazio vira vazio."""
        lista = self._modelo[bloco_id]
        assert isinstance(lista, Lista)
        itens = list(_achatar(lista, 1))
        antes_itens, depois_itens = itens[:item_i], itens[item_i + 1:]
        item = itens[item_i][1]
        novos = [Paragrafo(trechos=list(p.trechos)) for p in item.paragrafos if p.trechos] or [Paragrafo(trechos=[])]
        seguinte = self._seguinte(bloco_id)
        tocados = {bloco_id} | {n.id for n in novos}

        def desenhar_novos(depois_de: str | None) -> None:
            anterior = depois_de
            for novo in novos:
                if anterior is None:
                    self._desenhar_bloco(novo, self._inicio_de(bloco_id), bloco_id)
                else:
                    self._desenhar_bloco(novo, self._fim_de(anterior), seguinte)
                anterior = novo.id

        if antes_itens:
            self._reescrever_bloco(bloco_id, _montar_lista(lista, antes_itens), reconciliar=False)
            desenhar_novos(bloco_id)
            if depois_itens:
                segunda = _montar_lista(lista, depois_itens)
                segunda.id = modelo.id_novo()
                self._desenhar_bloco(segunda, self._fim_de(novos[-1].id), seguinte)
                tocados.add(segunda.id)
        elif depois_itens:
            desenhar_novos(None)
            self._reescrever_bloco(bloco_id, _montar_lista(lista, depois_itens), reconciliar=False)
        else:
            desenhar_novos(None)
            self._apagar_bloco_sem_ponto(bloco_id)
        self.texto.mark_set("insert", self._inicio_de(novos[0].id))
        self._simples = False
        self._reconciliar(tocados)
        return True

    def _apagar_bloco_sem_ponto(self, bloco_id: str) -> None:
        ini, fim = self._inicio_de(bloco_id), self._fim_de(bloco_id)
        self._remover_bloco(bloco_id)
        self.texto.delete(ini, fim)

    def backspace(self) -> bool:
        """
        Apaga para trás pela guarda; no começo do bloco, junta ao anterior; no item, desce
        de nível. Antes de um objeto ou de uma referência de nota, **seleciona** (o segundo
        `BackSpace` apaga, com desfazer) — é o que o Word faz.
        """
        if self.selecao():
            return self.apagar_selecao()
        indice = self.texto.index("insert")
        bloco_id = self._bloco_em(indice)
        if bloco_id is None:
            return False
        bloco = self._modelo.get(bloco_id)
        inicio = self._inicio_de(bloco_id)
        if isinstance(bloco, Lista):
            item_i, par_i, desloc = self._posicao_na_lista(bloco_id, indice)
            if desloc == 0 and par_i == 0:
                nivel = list(_achatar(bloco, 1))[item_i][0]
                return self.nivel(-1) if nivel > 1 else self._sair_da_lista(bloco_id, item_i)
        if self.texto.compare(indice, "==", inicio):
            return self._juntar_ao_anterior(bloco_id)
        anterior = self.texto.tag_names(f"{indice}-1c")
        if "protegido" in anterior:
            if "qs" in anterior:
                self._simples = False
                self.texto.delete(f"{indice}-1c", indice)
                self._reconciliar()
                return True
            if "objeto" in anterior or any(t.startswith("nota:") for t in anterior):
                self.selecionar_indices(f"{indice}-1c", indice)
                return False
            return False
        return self.apagar(f"{indice}-1c", indice)

    def _juntar_ao_anterior(self, bloco_id: str) -> bool:
        """
        `BackSpace` no começo do bloco. Antes de um objeto, seleciona-o; antes de uma marca
        de página, junta os parágrafos **através** dela (a página vira `Trecho.pagina`,
        INV-10); na faixa, só dentro da mesma nota.
        """
        i = self._ordem.index(bloco_id)
        if i == 0:
            return False
        anterior = self._ordem[i - 1]
        bloco_anterior, bloco = self._modelo.get(anterior), self._modelo.get(bloco_id)
        if self._nota_do_paragrafo(bloco_id) != self._nota_do_paragrafo(anterior):
            return False
        if isinstance(bloco_anterior, MarcaDePagina) and i >= 2 and isinstance(bloco, Paragrafo) \
                and isinstance(self._modelo.get(self._ordem[i - 2]), Paragrafo) \
                and not isinstance(self._modelo.get(self._ordem[i - 2]), TIPOS_DE_OBJETO):
            return self._juntar_atraves_da_marca(self._ordem[i - 2], anterior, bloco_id)
        if isinstance(bloco_anterior, TIPOS_DE_OBJETO):
            if not isinstance(bloco_anterior, FaixaDeNotas):
                self.selecionar_objeto(anterior)
            return False
        if not isinstance(bloco, Paragrafo) or not isinstance(bloco_anterior, Paragrafo) \
                or isinstance(bloco, TIPOS_DE_OBJETO):
            return False
        terminal = self.texto.index(f"{self._fim_de(anterior)}-1c")
        self._remover_bloco(bloco_id)
        self._simples = False
        self.texto.delete(terminal, f"{terminal}+1c")
        self.texto.mark_set("insert", terminal)
        self._reconciliar({anterior, bloco_id})
        return True

    def _juntar_atraves_da_marca(self, a_id: str, marca_id: str, b_id: str) -> bool:
        """`juntar_paragrafos(a, b, marca)`: um parágrafo só, com a página do impresso no trecho (§8.10)."""
        a, b = self._modelo[a_id], self._modelo[b_id]
        marca = self._modelo[marca_id]
        assert isinstance(a, Paragrafo) and isinstance(b, Paragrafo) and isinstance(marca, MarcaDePagina)
        juntado = modelo.juntar_paragrafos(copy.deepcopy(a), b, marca)
        posicao = len(modelo.texto_de(a))
        self._abrir_composto("juntar")
        try:
            self._apagar_bloco_sem_ponto(b_id)
            self._tocados.add(b_id)
            self._apagar_bloco_sem_ponto(marca_id)
            self._tocados.add(marca_id)
            self._reescrever_bloco(a_id, juntado)
        finally:
            self._fechar_composto()
        self.ir_para(a_id, posicao)
        return True

    def apagar_palavra(self, direcao: int) -> bool:
        if self.selecao():
            return self.apagar_selecao()
        indice = self.texto.index("insert")
        bloco_id = self._bloco_em(indice)
        if bloco_id is None:
            return False
        if direcao < 0:
            m = _RE_PALAVRA_ANTES.search(self.texto.get(self._inicio_de(bloco_id), indice))
            if not m:
                return self.backspace()
            return self.apagar(f"{indice}-{len(m.group(0))}c", indice)
        m = _RE_PALAVRA_DEPOIS.match(self.texto.get(indice, f"{self._fim_de(bloco_id)}-1c"))
        if not m:
            return False
        return self.apagar(indice, f"{indice}+{len(m.group(0))}c")
