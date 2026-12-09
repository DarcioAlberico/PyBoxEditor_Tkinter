"""
Links, âncoras e ids (§8.9), o objeto sob o cursor, as ilhas de XHTML e os fragmentos
copiados e colados com formato (§8.11) no `TextoRico`.

Saiu do `ui/editor/texto_rico.py` na PD-35, como mixin que `TextoRico` herda: o comportamento
e os nomes são os de antes.
"""

from __future__ import annotations

import copy
import re
from typing import Sequence

from core.editor import modelo
from core.editor.area_de_transferencia import Fragmento
from core.editor.modelo import Bloco, IlhaBruta, Nota, Paragrafo, Titulo, Trecho
from ui.editor import dump as dump_mod
from ui.editor import tags as T
from ui.editor.dump import ID_DA_FAIXA, FaixaDeNotas
from ui.editor.texto_rico_comum import MARCA_DE_INSERCAO, SIMBOLO_DA_PAGINA, TIPOS_DE_OBJETO


class _ObjetosMixin:
    """Os métodos de `TextoRico` deste módulo (a classe os herda)."""

    # ------------------------------------------------------------------
    # Links, âncoras, ids (§8.9)
    # ------------------------------------------------------------------

    def _tag_no_cursor(self, prefixo: str) -> tuple[str, str] | None:
        """`(tag, índice)` da tag com este prefixo sob o cursor — no caractere seguinte, senão no anterior."""
        indice = self.texto.index("insert")
        for i in (indice, f"{indice}-1c"):
            if i != indice and not self.texto.compare(indice, ">", "1.0"):
                break
            tag = next((t for t in self.texto.tag_names(i) if t.startswith(prefixo)), None)
            if tag:
                return tag, self.texto.index(i)
        return None

    def _faixa_da_tag(self, tag: str, indice: str) -> tuple[str, str] | None:
        """O intervalo contínuo da tag que contém `indice`."""
        faixas = self.texto.tag_ranges(tag)
        for a, b in zip(faixas[::2], faixas[1::2]):
            if self.texto.compare(a, "<=", indice) and self.texto.compare(indice, "<", b):
                return str(a), str(b)
        return None

    def link_no_cursor(self) -> str | None:
        """O `href` do link sob o cursor, ou `None`."""
        achado = self._tag_no_cursor("link:")
        return T.valor(achado[0]) if achado else None

    def inserir_link(self, href: str, rotulo: str | None = None) -> bool:
        """
        Com seleção, o link vai nela; sem seleção, `rotulo` (ou o href) é inserido já com o
        link. Um link sob o cursor sem seleção é trocado inteiro.
        """
        href = (href or "").strip()
        if not href:
            raise ValueError("o link precisa de um destino (href)")
        if self.selecao():
            self.aplicar(link=href)
            return True
        achado = self._tag_no_cursor("link:")
        if achado is not None and rotulo is None:
            faixa = self._faixa_da_tag(achado[0], achado[1])
            if faixa:
                self.selecionar_indices(*faixa)
                self.aplicar(link=href)
                self.texto.tag_remove("sel", "1.0", "end")
                return True
        texto = rotulo if rotulo else href
        self._pendente = {"link": href}
        self._pendente_em = self.texto.index("insert")
        ok = self.inserir(texto)
        self._pendente = {}
        return ok

    def tirar_link(self) -> bool:
        achado = self._tag_no_cursor("link:")
        if achado is None:
            return False
        faixa = self._faixa_da_tag(achado[0], achado[1])
        if not faixa:
            return False
        self.selecionar_indices(*faixa)
        self.aplicar(link="")
        self.texto.tag_remove("sel", "1.0", "end")
        return True

    def _renomear_bloco(self, bloco_id: str, novo_id: str, novo: Bloco) -> None:
        """Troca o id de um bloco vivo (a marca, a ordem, as tags, o registro) e registra o ponto."""
        if novo_id in self._ordem or novo_id in self.ids_das_notas():
            raise ValueError(f"já há um bloco com o id {novo_id!r} neste capítulo (INV-01)")
        self._reconciliar()
        texto = self.texto
        inicio = self._inicio_de(bloco_id)
        i = self._ordem.index(bloco_id)
        antigo = self._modelo[bloco_id]
        texto.mark_unset(self._marca(bloco_id))
        texto.mark_set(self._marca(novo_id), inicio)
        texto.mark_gravity(self._marca(novo_id), "left")
        self._ordem[i] = novo_id
        self._ptags[novo_id] = self._ptags.pop(bloco_id, ("p:corpo",))
        nome = self.registro.nome_de(bloco_id)
        if nome:
            self.registro.substituir(nome, novo)
            widget = self.registro.widget_de(nome)
            if widget is not None and hasattr(widget, "atualizar"):
                widget.atualizar(novo)
        self._modelo.pop(bloco_id, None)
        self._modelo[novo_id] = novo
        self._reconciliando = True
        try:
            self._reaplicar_tags(novo_id)
            depois = self._blocos_do_dump([novo_id]).get(novo_id, novo)
        finally:
            self._reconciliando = False
        self._modelo[novo_id] = depois
        self._registrar_ponto([bloco_id, novo_id], [antigo], [depois], {bloco_id: i, novo_id: i}, False, "id")
        self.calha.redesenhar()

    def definir_id(self, bloco_id: str, novo_id: str) -> str:
        """A âncora: o bloco passa a ter este `id`, persistente (§8.9). Devolve o id."""
        novo_id = (novo_id or "").strip()
        if not re.fullmatch(r"[^\W\d][\w.:-]*", novo_id):
            raise ValueError(f"id inválido: {novo_id!r} — comece por letra, sem espaços")
        bloco = self._modelo.get(bloco_id)
        if bloco is None or isinstance(bloco, FaixaDeNotas):
            raise ValueError("o cursor precisa estar num bloco do capítulo")
        novo = copy.deepcopy(bloco)
        novo.id = novo_id
        novo.id_persistente = True
        if novo_id == bloco_id:
            if not bloco.id_persistente:
                self._reescrever_bloco(bloco_id, novo)
            return novo_id
        self._renomear_bloco(bloco_id, novo_id, novo)
        self.texto.mark_set("insert", self._inicio_de(novo_id))
        return novo_id

    def definir_classe(self, bloco_id: str, classe: str) -> None:
        bloco = self._modelo.get(bloco_id)
        if bloco is None or isinstance(bloco, FaixaDeNotas):
            raise ValueError("o cursor precisa estar num bloco do capítulo")
        novo = copy.deepcopy(bloco)
        novo.classe = " ".join((classe or "").split())
        if isinstance(bloco, TIPOS_DE_OBJETO):
            self.substituir_objeto(bloco_id, novo)
        else:
            self._reescrever_bloco(bloco_id, novo)

    def suspeitos(self) -> list[str]:
        """Os ids dos blocos com `data-suspeito` (ED-11), na ordem do capítulo."""
        return [i for i in self._ordem if getattr(self._modelo.get(i), "extras", {}).get("data-suspeito")]

    def limpar_suspeita(self, bloco_id: str) -> bool:
        """"Marcar como revisto": tira o `data-suspeito` do bloco (um ponto de desfazer); a tag e o `!` vão junto."""
        bloco = self._modelo.get(bloco_id)
        if bloco is None or not bloco.extras.get("data-suspeito"):
            return False
        novo = copy.deepcopy(bloco)
        novo.extras.pop("data-suspeito", None)
        if isinstance(bloco, TIPOS_DE_OBJETO):
            self.substituir_objeto(bloco_id, novo)
        else:
            self._reescrever_bloco(bloco_id, novo)
        self.calha.marcar(bloco_id, None)
        return True

    # ------------------------------------------------------------------
    # Objetos: substituir, ilhas, o objeto sob o cursor
    # ------------------------------------------------------------------

    def objeto_no_cursor(self) -> Bloco | None:
        """O bloco-objeto sob o cursor (antes ou depois dele) ou selecionado; `None` senão."""
        bloco_id = self._objeto_da_selecao() or self._sobre_objeto("insert")
        if bloco_id is None:
            indice = self.texto.index("insert")
            if self.texto.compare(indice, ">", "1.0") and "objeto" in self.texto.tag_names(f"{indice}-1c"):
                candidato = self._bloco_em(f"{indice}-1c")
                if candidato and isinstance(self._modelo.get(candidato), TIPOS_DE_OBJETO):
                    bloco_id = candidato
        if bloco_id is None:
            return None
        bloco = self._modelo.get(bloco_id)
        return None if isinstance(bloco, FaixaDeNotas) else bloco

    def ilha_inline_no_cursor(self) -> str | None:
        """O nome da janela da ilha inline sob o cursor (antes ou depois dele)."""
        indice = self.texto.index("insert")
        for i in (indice, f"{indice}-1c"):
            if i != indice and not self.texto.compare(indice, ">", "1.0"):
                break
            if "objeto" not in self.texto.tag_names(i):
                continue
            for nome in self.texto.window_names():
                if self.texto.compare(self.texto.index(nome), "==", i) \
                        and isinstance(self.registro.objeto_registrado(nome), Trecho):
                    return nome
        return None

    def substituir_objeto(self, bloco_id: str, novo: Bloco) -> str:
        """
        O objeto com propriedades novas (a figura com outra largura, a tabela com legenda):
        o desenho é refeito, o registro aponta o novo modelo, e o ponto de desfazer é
        registrado. Um id novo (a marca de página que mudou de página) é renomeado.
        """
        atual = self._modelo.get(bloco_id)
        if not isinstance(atual, TIPOS_DE_OBJETO) or isinstance(atual, FaixaDeNotas):
            raise ValueError("não há objeto com esse id")
        if type(novo) is not type(atual):
            self._reescrever_bloco(bloco_id, novo)
            return novo.id
        if novo.id != bloco_id:
            self._renomear_bloco(bloco_id, novo.id, novo)
            return novo.id
        nome = self.registro.nome_de(bloco_id)
        widget = self.registro.widget_de(nome) if nome else None
        if nome:
            self.registro.substituir(nome, novo)
        if widget is not None and hasattr(widget, "atualizar"):
            widget.atualizar(novo)
        else:
            self._reescrever_bloco(bloco_id, novo)
            return bloco_id
        self._tocados.add(bloco_id)
        self._reconciliar({bloco_id}, coalescer=False, rotulo="propriedades")
        return bloco_id

    def substituir_ilha(self, bloco_id: str, xhtml: str) -> list[str]:
        """
        O XHTML editado de uma ilha de bloco: lido como fragmento, vira o(s) bloco(s) que
        for(em) — de volta ao dialeto, se agora couber nele. Devolve os ids novos.
        """
        from core.editor import xhtml as xhtml_mod

        blocos = xhtml_mod.ler_fragmento(xhtml.strip(), self.arquivo)
        if not blocos:
            raise ValueError("o fragmento não tem nenhum bloco")
        atual = self._modelo.get(bloco_id)
        if not isinstance(atual, IlhaBruta):
            raise ValueError("o cursor não está sobre uma ilha")
        ids = []
        self._abrir_composto("ilha")
        try:
            primeiro = blocos[0]
            primeiro.id = bloco_id
            self._reescrever_bloco(bloco_id, primeiro)
            ids.append(bloco_id)
            anterior = bloco_id
            for bloco in blocos[1:]:
                if bloco.id in self._ordem:
                    bloco.id = modelo.id_novo()
                self._desenhar_bloco(bloco, self._fim_de(anterior), self._seguinte(anterior))
                self._modelo.pop(bloco.id, None)
                self._reconciliar({bloco.id})
                ids.append(bloco.id)
                anterior = bloco.id
        finally:
            self._fechar_composto()
        return ids

    def substituir_ilha_inline(self, nome: str, xhtml: str) -> bool:
        """O XHTML editado de uma ilha inline: o fragmento novo no lugar (ou o texto, se virou dialeto)."""
        from core.editor import xhtml as xhtml_mod

        trecho = self.registro.objeto_registrado(nome)
        if not isinstance(trecho, Trecho):
            raise ValueError("não há ilha inline com esse nome")
        # O `<cite>` solto, como o mini-editor o devolve, só se lê como inline por `ler_fragmento_inline`;
        # um parágrafo inteiro (`<p>…</p>`) continua aceito, pelo conteúdo dele.
        trechos = xhtml_mod.ler_fragmento_inline(xhtml.strip(), self.arquivo)
        if trechos is None:
            blocos = xhtml_mod.ler_fragmento(xhtml.strip(), self.arquivo)
            if len(blocos) != 1 or not isinstance(blocos[0], Paragrafo):
                raise ValueError("uma ilha inline recebe só conteúdo inline (um elemento como <cite> ou <abbr>)")
            trechos = blocos[0].trechos
        indice = self.texto.index(nome)
        bloco_id = self._bloco_em(indice)
        self._abrir_composto("ilha")
        try:
            self._em_carga = True
            try:
                self.registro.esquecer(nome)
                self.texto.nametowidget(nome).destroy()
                self.texto.delete(indice, f"{indice}+1c")
            finally:
                self._em_carga = False
            self.texto.mark_set("insert", indice)
            self._tocados.add(bloco_id)
            self.inserir_trechos(trechos)
        finally:
            self._fechar_composto()
        return True

    # ------------------------------------------------------------------
    # Fragmentos: copiar e colar com formato (§8.11)
    # ------------------------------------------------------------------

    def fragmento_da_selecao(self) -> Fragmento:
        """O modelo do que está selecionado: blocos (o primeiro e o último parciais) e as notas referenciadas."""
        selecao = self.selecao()
        if not selecao:
            return Fragmento()
        ini, fim = selecao
        if self._tem_faixa() and self.texto.compare(ini, "<", self._inicio_de(ID_DA_FAIXA)) \
                and self.texto.compare(fim, ">", self._inicio_de(ID_DA_FAIXA)):
            fim = self._inicio_de(ID_DA_FAIXA)
        blocos = self._blocos_entre(ini, fim)
        if len(blocos) > 1 and self.texto.compare(self._inicio_de(blocos[-1]), ">=", fim):
            blocos = blocos[:-1]
        if not blocos or ID_DA_FAIXA in blocos:
            return Fragmento()
        marca = self._marca(blocos[0])
        itens = [("mark", marca, self.texto.index(ini))]
        itens += [it for it in self._dump(ini, fim) if it[0] != "mark" or it[1] != marca]
        modelos, _notas = dump_mod.dump_para_blocos(itens, self.registro, self._modelo)
        modelos = copy.deepcopy(modelos)
        inline = len(blocos) == 1 and isinstance(self._modelo.get(blocos[0]), Paragrafo) \
            and not isinstance(self._modelo.get(blocos[0]), TIPOS_DE_OBJETO) and len(modelos) == 1
        notas: list[Nota] = []
        for bloco in modelos:
            for trecho in modelo._todos_os_trechos(bloco):
                nota = self._raiz()._nota_cache(trecho.nota) if trecho.nota else None
                if nota is not None and nota.id not in {n.id for n in notas}:
                    notas.append(copy.deepcopy(nota))
        texto = modelo.texto_de(modelos[0]) if inline else "\n".join(modelo.texto_de(b) for b in modelos)
        fragmento = Fragmento(blocos=modelos, inline=inline, texto=texto)
        fragmento.notas = notas
        return fragmento

    def inserir_trechos(self, trechos: Sequence[Trecho]) -> bool:
        """Trechos com o formato deles no cursor (ilhas inline, referências de nota e quebras inclusive)."""
        if self.selecao():
            self.apagar_selecao()
        if not self._ids_do_capitulo():
            self.inserir("")
        indice = self._dentro_do_texto(self.texto.index("insert"))
        if not self._pode_editar(indice):
            return False
        while "marcador" in self.texto.tag_names(indice):
            indice = self.texto.index(f"{indice}+1c")
        bloco_id = self._bloco_em(indice)
        if bloco_id is None or isinstance(self._modelo.get(bloco_id), TIPOS_DE_OBJETO):
            return False
        ptags, _c, estilo = self._tags_para_inserir(indice)
        self._pendente = {}
        self.texto.mark_set(MARCA_DE_INSERCAO, indice)
        self.texto.mark_gravity(MARCA_DE_INSERCAO, "right")
        notas = self.ids_das_notas()
        for t in trechos:
            if t.quebra_antes:
                self._inserir_segmento("\n", ptags, (), estilo, ("qs", "quebra", "protegido"))
            if t.pagina is not None:
                self._inserir_segmento(SIMBOLO_DA_PAGINA, ptags, (), estilo,
                                       (T.nome("pagina:", t.pagina), "protegido", "marcador"))
            if t.ilha:
                self._inserir_objeto(copy.deepcopy(t), ptags, inline=True)
            elif t.nota:
                if t.nota in notas:
                    self._inserir_segmento(self._glifo_da_nota(t.nota), ptags, (), estilo,
                                           (T.nome("nota:", t.nota), "protegido"))
            elif t.texto:
                self._inserir_segmento(t.texto, ptags, self._tags_do_trecho(t), estilo)
        self.texto.mark_set("insert", MARCA_DE_INSERCAO)
        self.texto.mark_unset(MARCA_DE_INSERCAO)
        self._simples = False
        self._reconciliar({bloco_id})
        return True

    def inserir_blocos(self, blocos: Sequence[Bloco]) -> list[str]:
        """
        Blocos no cursor: o primeiro e o último parágrafos fundem-se com o parágrafo do
        cursor (partido nele), os do meio entram inteiros; num objeto ou lista, tudo entra
        inteiro depois. Ids que colidem ganham outro. Um desfazer só. Devolve os ids.
        """
        blocos = [copy.deepcopy(b) for b in blocos]
        if not blocos:
            return []
        if self.selecao():
            self.apagar_selecao()
        if not self._ids_do_capitulo():
            self.inserir("")
        usados = set(self._ordem) | set(self.ids_das_notas())
        for bloco in blocos:
            if bloco.id in usados or not bloco.id_persistente:
                bloco.id = modelo.id_novo()
            usados.add(bloco.id)
        atual = self.bloco_atual()
        atual_modelo = self._modelo.get(atual) if atual else None
        e_paragrafo = isinstance(atual_modelo, Paragrafo) and not isinstance(atual_modelo, TIPOS_DE_OBJETO) \
            and not self.em_nota()
        ids: list[str] = []
        self._abrir_composto("colar")
        try:
            if not e_paragrafo:
                anterior = atual if atual != ID_DA_FAIXA else (self._ids_do_capitulo() or [None])[-1]
                for bloco in blocos:
                    self._inserir_bloco_depois(bloco, anterior)
                    ids.append(bloco.id)
                    anterior = bloco.id
            else:
                primeiro, ultimo = blocos[0], blocos[-1]
                funde_primeiro = isinstance(primeiro, Paragrafo) and not isinstance(primeiro, Titulo) \
                    and not isinstance(primeiro, TIPOS_DE_OBJETO)
                funde_ultimo = len(blocos) > 1 and isinstance(ultimo, Paragrafo) and not isinstance(ultimo, Titulo) \
                    and not isinstance(ultimo, TIPOS_DE_OBJETO)
                meio = blocos[1:-1] if funde_ultimo else blocos[1:]
                if funde_primeiro and len(blocos) == 1:
                    self.inserir_trechos(primeiro.trechos)
                    return [atual]
                self.enter()
                cauda = self.bloco_atual()
                self.texto.mark_set("insert", f"{self._fim_de(atual)}-1c")
                if funde_primeiro:
                    self.inserir_trechos(primeiro.trechos)
                    ids.append(atual)
                else:
                    meio = [primeiro] + meio
                anterior = atual
                for bloco in meio:
                    self._inserir_bloco_depois(bloco, anterior)
                    ids.append(bloco.id)
                    anterior = bloco.id
                if funde_ultimo:
                    self.ir_para(cauda, 0)
                    self.inserir_trechos(ultimo.trechos)
                    ids.append(cauda)
                elif cauda and not modelo.texto_de(self._modelo.get(cauda, Paragrafo(trechos=[]))).strip() \
                        and not any(t.ilha or t.nota for t in getattr(self._modelo.get(cauda), "trechos", [])):
                    self._apagar_bloco_sem_ponto(cauda)
                    self._tocados.add(cauda)
                    self.texto.mark_set("insert", f"{self._fim_de(anterior)}-1c")
        finally:
            self._fechar_composto()
        return ids

    def _inserir_bloco_depois(self, bloco: Bloco, anterior: str | None) -> None:
        """Um bloco desenhado depois de `anterior` (ou no começo), como parte de um composto."""
        if anterior is None or anterior == ID_DA_FAIXA:
            self._desenhar_bloco(bloco, "1.0", self._ordem[0] if self._ordem else None)
        else:
            self._desenhar_bloco(bloco, self._fim_de(anterior), self._seguinte(anterior))
        self._modelo.pop(bloco.id, None)
        self._tocados.add(bloco.id)
        self._reconciliar({bloco.id})
        self.texto.mark_set("insert", f"{self._fim_de(bloco.id)}-1c")

    def colar_fragmento(self, fragmento: Fragmento) -> bool:
        """
        Colar interno (§8.11): o fragmento com formato, figura e ilha; as notas
        referenciadas nascem de novo neste capítulo (com id novo), como no Word.
        """
        if fragmento.vazio:
            return False
        raiz = self._raiz()
        trocas: dict[str, str] = {}
        raiz._abrir_composto("colar")
        if raiz is not self:
            self._abrir_composto("colar")
        try:
            for nota in getattr(fragmento, "notas", []) or []:
                nova = copy.deepcopy(nota)
                nova.id = modelo.id_novo()
                for paragrafo in nova.blocos:
                    paragrafo.id = modelo.id_novo()
                trocas[nota.id] = nova.id
                raiz._criar_nota(nova)
            blocos = copy.deepcopy(fragmento.blocos)
            if trocas:
                for bloco in blocos:
                    for trecho in modelo._todos_os_trechos(bloco):
                        if trecho.nota:
                            trecho.nota = trocas.get(trecho.nota, "")
            if fragmento.inline and blocos and isinstance(blocos[0], Paragrafo):
                ok = self.inserir_trechos(blocos[0].trechos)
            else:
                ok = bool(self.inserir_blocos(blocos))
            if trocas:
                raiz._renumerar()
        finally:
            if raiz is not self:
                self._fechar_composto()
            raiz._fechar_composto()
        return ok
