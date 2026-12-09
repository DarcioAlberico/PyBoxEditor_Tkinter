"""
A formatação no `TextoRico`: de caractere (negrito, fonte, cor, classe…) e de parágrafo
(alinhamento, recuos, estilos, listas e nível).

Saiu do `ui/editor/texto_rico.py` na PD-35, como mixin que `TextoRico` herda: o comportamento
e os nomes são os de antes.
"""

from __future__ import annotations

import copy
import tkinter as tk
from typing import Any, Sequence

from core.editor import dialeto, modelo
from core.editor.modelo import Bloco, ItemDeLista, Lista, Paragrafo
from ui.editor import tags as T
from ui.editor.texto_rico_comum import (ATRIBUTOS_ALTERNAVEIS, PASSO_DA_FONTE_PT, PREFIXOS_DE_APLICAR,
                                        PREFIXOS_DE_PARAGRAFO, SIMPLES_DE_PARAGRAFO, TIPOS_DE_OBJETO, _achatar,
                                        _montar_lista, _valor_de_tag)


class _FormatacaoMixin:
    """Os métodos de `TextoRico` deste módulo (a classe os herda)."""

    # ------------------------------------------------------------------
    # Formatação de caractere
    # ------------------------------------------------------------------

    def _todos_tem(self, tag: str, ini: str, fim: str) -> bool:
        texto = self.texto
        i, algum = texto.index(ini), False
        while texto.compare(i, "<", fim):
            tags = texto.tag_names(i)
            if "protegido" not in tags and texto.get(i) != "\n":
                algum = True
                if tag not in tags:
                    return False
            i = texto.index(f"{i}+1c")
        return algum

    def _trocar_tag(self, ini: str, fim: str, tirar: Sequence[str] = (), por: str | None = None,
                    prefixo: str | None = None) -> None:
        texto = self.texto
        if prefixo:
            for tag in texto.tag_names():
                if tag.startswith(prefixo):
                    texto.tag_remove(tag, ini, fim)
        for tag in tirar:
            texto.tag_remove(tag, ini, fim)
        if por:
            self._garantir_tag(por)
            i = texto.index(ini)
            while texto.compare(i, "<", fim):
                tags = texto.tag_names(i)
                if "protegido" not in tags and texto.get(i) != "\n":
                    texto.tag_add(por, i, f"{i}+1c")
                i = texto.index(f"{i}+1c")

    def _tags_no_cursor(self) -> tuple[str, ...]:
        indice = self.texto.index("insert")
        bloco_id = self._bloco_em(indice)
        if bloco_id and self.texto.compare(indice, ">", self._inicio_de(bloco_id)):
            return tuple(t for t in self.texto.tag_names(f"{indice}-1c") if T.e_de_caractere(t))
        return tuple(t for t in self.texto.tag_names(indice) if T.e_de_caractere(t))

    def estado_de_formato(self, atributos: tuple[str, ...] = ("negrito", "italico", "sublinhado", "tachado")) \
            -> dict[str, bool]:
        """
        O que os botões de alternância mostram (ED-16b): com seleção, ligado se **todo** o
        intervalo tem o marcador (a mesma regra de `alternar`); sem seleção, o do caractere antes
        do cursor, ou o pendente, que é o que a próxima letra vai ter.
        """
        selecao = self.selecao()
        tags = () if selecao else self._tags_no_cursor()
        estado: dict[str, bool] = {}
        for atributo in atributos:
            tag = ATRIBUTOS_ALTERNAVEIS[atributo]
            if selecao:
                estado[atributo] = self._todos_tem(tag, *selecao)
            else:
                estado[atributo] = bool(self._pendente.get(atributo, tag in tags))
        return estado

    def alternar(self, atributo: str) -> bool:
        """
        Negrito, itálico, sublinhado, tachado, versalete, sobrescrito, subscrito: com
        seleção, tira se **todo** o intervalo tem o marcador, senão põe — sobre o marcador
        próprio, sem XOR com o estilo do parágrafo; sem seleção, fica pendente para o que
        se digitar a seguir. Devolve o estado novo.
        """
        if atributo not in ATRIBUTOS_ALTERNAVEIS:
            raise ValueError(f"atributo desconhecido: {atributo!r}")
        tag = ATRIBUTOS_ALTERNAVEIS[atributo]
        selecao = self.selecao()
        if not selecao:
            atual = self._pendente.get(atributo, tag in self._tags_no_cursor())
            self._pendente[atributo] = not atual
            self._pendente_em = self.texto.index("insert")
            self._avisar_formato()
            return not atual
        ini, fim = selecao
        ligado = not self._todos_tem(tag, ini, fim)
        if ligado:
            self._trocar_tag(ini, fim, tirar=("sobre", "sub") if tag in ("sobre", "sub") else (), por=tag)
        else:
            self._trocar_tag(ini, fim, tirar=(tag,))
        self._reconciliar(self._blocos_entre(ini, fim), coalescer=False, rotulo=atributo)
        self.texto.tag_add("sel", ini, fim)
        self._avisar_formato()
        return ligado

    def _avisar_formato(self) -> None:
        """`<<FormatoMudou>>`: os botões N/I/S/T da janela se remarcam (ED-16b) — o Ctrl+B não move o cursor."""
        try:
            self.texto.event_generate("<<FormatoMudou>>")
        except tk.TclError:
            pass

    def aplicar(self, **atributos: Any) -> None:
        """
        `negrito`…`subscrito` (booleanos), `codigo`, `familia`, `corpo_pt`, `cor`, `fundo`,
        `classe`, `lang`, `titulo`, `link`, `ref`, `papel`, `nag`, `chave` na seleção;
        sem seleção, pendente. `None`/`""` tira.
        """
        for chave in atributos:
            if chave not in ATRIBUTOS_ALTERNAVEIS and chave != "codigo" and chave not in PREFIXOS_DE_APLICAR:
                raise ValueError(f"atributo desconhecido: {chave!r}")
        selecao = self.selecao()
        if not selecao:
            self._pendente.update(atributos)
            self._pendente_em = self.texto.index("insert")
            return
        ini, fim = selecao
        for chave, valor in atributos.items():
            if chave in ATRIBUTOS_ALTERNAVEIS:
                tag = ATRIBUTOS_ALTERNAVEIS[chave]
                if valor:
                    self._trocar_tag(ini, fim, tirar=("sobre", "sub") if tag in ("sobre", "sub") else (), por=tag)
                else:
                    self._trocar_tag(ini, fim, tirar=(tag,))
            elif chave == "codigo":
                self._trocar_tag(ini, fim, tirar=() if valor else ("code",), por="code" if valor else None)
            else:
                pref = PREFIXOS_DE_APLICAR[chave]
                por = None if valor in (None, "") else T.nome(pref, _valor_de_tag(valor))
                self._trocar_tag(ini, fim, prefixo=pref, por=por)
        self._reconciliar(self._blocos_entre(ini, fim), coalescer=False, rotulo="formato")
        self.texto.tag_add("sel", ini, fim)

    def limpar_caractere(self) -> None:
        """Zera a formatação de caractere da seleção — menos `link`, `nota` e `ref` (§8.2)."""
        selecao = self.selecao()
        if not selecao:
            self._pendente = {}
            return
        ini, fim = selecao
        for tag in self.texto.tag_names():
            if T.e_de_caractere(tag) and not tag.startswith(("link:", "nota:", "ref:")):
                self.texto.tag_remove(tag, ini, fim)
        self._reconciliar(self._blocos_entre(ini, fim), coalescer=False, rotulo="limpar")
        self.texto.tag_add("sel", ini, fim)

    def estilo_de_caractere(self, nome: str) -> None:
        """Os estilos de caractere da §6.3 (`Lance`, `NAG`, `Figurina`, `Simbolo`, `Versalete`, `Jogador`…)."""
        if nome not in dialeto.ESTILOS_DE_CARACTERE:
            raise ValueError(f"estilo de caractere desconhecido: {nome!r}")
        classe, _docx = dialeto.ESTILOS_DE_CARACTERE[nome]
        if classe == "versalete":
            self.aplicar(versalete=True)
        elif classe == "sim":
            self.aplicar(familia="simbolos")
        else:
            self.aplicar(papel=dialeto.PAPEL_DA_CLASSE.get(classe, ""))

    def _corpo_no_cursor(self) -> float:
        bloco_id = self.bloco_atual()
        estilo = next((T.valor(t) for t in self._ptags.get(bloco_id or "", ()) if t.startswith("p:")), "corpo")
        for tag in self._tags_no_cursor():
            if tag.startswith("corpo:"):
                try:
                    return float(T.valor(tag))
                except ValueError:
                    pass
        return float(self.estilos.de_paragrafo(estilo).get("corpo_pt", self.tela.corpo_pt))

    def aumentar_fonte(self) -> float:
        novo = self._corpo_no_cursor() + PASSO_DA_FONTE_PT
        self.aplicar(corpo_pt=novo)
        return novo

    def diminuir_fonte(self) -> float:
        novo = max(4.0, self._corpo_no_cursor() - PASSO_DA_FONTE_PT)
        self.aplicar(corpo_pt=novo)
        return novo

    def pincel_copiar(self) -> tuple[str, ...]:
        self._pincel = tuple(t for t in self._tags_no_cursor() if not t.startswith(("link:", "nota:", "ref:")))
        return self._pincel

    def pincel_aplicar(self) -> bool:
        selecao = self.selecao()
        if self._pincel is None or not selecao:
            return False
        ini, fim = selecao
        for tag in self.texto.tag_names():
            if T.e_de_caractere(tag) and not tag.startswith(("link:", "nota:", "ref:")):
                self.texto.tag_remove(tag, ini, fim)
        for tag in self._pincel:
            self._trocar_tag(ini, fim, por=tag)
        self._reconciliar(self._blocos_entre(ini, fim), coalescer=False, rotulo="pincel")
        self.texto.tag_add("sel", ini, fim)
        return True

    def mudar_caixa(self, modo: str) -> bool:
        """`maiusculas`, `minusculas`, `capitalizar`, `alternar` na seleção (ou na palavra sob o cursor)."""
        selecao = self.selecao()
        bloco_id = self.bloco_atual()
        paragrafo = self._modelo.get(bloco_id) if bloco_id else None
        if not isinstance(paragrafo, Paragrafo) or isinstance(paragrafo, TIPOS_DE_OBJETO):
            return False
        if selecao:
            ini_i, fim_i = self._deslocamento(selecao[0], bloco_id), self._deslocamento(selecao[1], bloco_id)
        else:
            texto = modelo.texto_de(paragrafo)
            pos = self._deslocamento("insert", bloco_id)
            ini_i = fim_i = pos
            while ini_i > 0 and texto[ini_i - 1].isalnum():
                ini_i -= 1
            while fim_i < len(texto) and texto[fim_i].isalnum():
                fim_i += 1
        novo = modelo.mudar_caixa(copy.deepcopy(paragrafo), ini_i, fim_i, modo)   # muda no lugar: o antigo fica
        self._reescrever_bloco(bloco_id, novo)
        a, b = self.indice_de(bloco_id, ini_i), self.indice_de(bloco_id, fim_i)
        if selecao and a and b:
            self.selecionar_indices(a, b)
        elif b:
            self.texto.mark_set("insert", b)
        return True

    def estilo_no_cursor(self) -> dict[str, Any]:
        """O estilo do parágrafo e os atributos de caractere no cursor — para a barra."""
        bloco_id = self.bloco_atual()
        ptags = self._ptags.get(bloco_id or "", ("p:corpo",))
        tags = self._tags_no_cursor()
        saida: dict[str, Any] = {"estilo": next((T.valor(t) for t in ptags if t.startswith("p:")), "corpo"),
                                 "bloco": bloco_id,
                                 "tipo": type(self._modelo.get(bloco_id)).__name__ if bloco_id else ""}
        for atributo, tag in ATRIBUTOS_ALTERNAVEIS.items():
            saida[atributo] = bool(self._pendente.get(atributo, tag in tags))
        saida["codigo"] = "code" in tags
        for tag in tags:
            if ":" in tag:
                saida[T.prefixo(tag)[:-1]] = T.valor(tag)
        saida["corpo_pt"] = self._corpo_no_cursor()
        return saida

    # ------------------------------------------------------------------
    # Formatação de parágrafo, estilos, listas
    # ------------------------------------------------------------------

    def _blocos_da_selecao(self) -> list[str]:
        selecao = self.selecao()
        if selecao:
            blocos = self._blocos_entre(*selecao)
            if len(blocos) > 1 and self.texto.compare(self._inicio_de(blocos[-1]), ">=", selecao[1]):
                blocos = blocos[:-1]
            return blocos
        atual = self.bloco_atual()
        return [atual] if atual else []

    def _e_paragrafo_editavel(self, bloco_id: str) -> bool:
        bloco = self._modelo.get(bloco_id)
        return isinstance(bloco, Paragrafo) and not isinstance(bloco, TIPOS_DE_OBJETO)

    def paragrafo(self, **props: Any) -> list[str]:
        """
        `alinhamento`, `recuo_primeira_em`, `recuo_esquerda_em`, `recuo_direita_em`,
        `antes_em`, `depois_em`, `entrelinha`, `manter_com_proximo`, `manter_linhas` nos
        blocos da seleção (ou no atual). `None`/`""` tira. Devolve os ids tocados.
        """
        for chave in props:
            if chave not in PREFIXOS_DE_PARAGRAFO and chave not in SIMPLES_DE_PARAGRAFO:
                raise ValueError(f"propriedade de parágrafo desconhecida: {chave!r}")
        ids = [i for i in self._blocos_da_selecao() if self._e_paragrafo_editavel(i)]
        for bloco_id in ids:
            ptags = list(self._ptags.get(bloco_id, ("p:corpo",)))
            for chave, valor in props.items():
                if chave in PREFIXOS_DE_PARAGRAFO:
                    pref = PREFIXOS_DE_PARAGRAFO[chave]
                    ptags = [t for t in ptags if not t.startswith(pref)]
                    if valor not in (None, ""):
                        ptags.append(T.nome(pref, _valor_de_tag(valor)))
                else:
                    tag = SIMPLES_DE_PARAGRAFO[chave]
                    ptags = [t for t in ptags if t != tag] + ([tag] if valor else [])
            self._ptags[bloco_id] = tuple(ptags)
        self._reconciliar(ids, coalescer=False, rotulo="paragrafo")
        return ids

    def estilo(self, nome: str) -> list[str]:
        """O estilo nomeado (§6.3) nos blocos da seleção; `tituloN` vira `Titulo` no modelo."""
        if nome not in dialeto.ESTILOS_DE_PARAGRAFO:
            raise ValueError(f"estilo desconhecido: {nome!r}")
        ids = [i for i in self._blocos_da_selecao() if self._e_paragrafo_editavel(i)]
        for bloco_id in ids:
            self._ptags[bloco_id] = tuple(t for t in self._ptags.get(bloco_id, ()) if not t.startswith("p:")) \
                + (T.nome("p:", nome),)
        self._reconciliar(ids, coalescer=False, rotulo="estilo")
        return ids

    def limpar_paragrafo(self) -> list[str]:
        ids = [i for i in self._blocos_da_selecao() if self._e_paragrafo_editavel(i)]
        for bloco_id in ids:
            self._ptags[bloco_id] = tuple(t for t in self._ptags.get(bloco_id, ()) if t.startswith("p:"))
        self._reconciliar(ids, coalescer=False, rotulo="limpar parágrafo")
        return ids

    def _reescrever_bloco(self, bloco_id: str, novo: Bloco, reconciliar: bool = True) -> None:
        """
        Troca o desenho de um bloco pelo de `novo` (mesmo id); o ponto sai na reconciliação,
        com o modelo antigo como "antes" (`_antes_forcado`) e `novo` como base do que o
        `dump` não lê das tags (classe, id persistente, extras). O cursor fica onde estava.
        """
        novo.id = bloco_id
        ini, fim = self._inicio_de(bloco_id), self._fim_de(bloco_id)
        seguinte = self._seguinte(bloco_id)
        antigo = self._modelo.get(bloco_id)
        no_bloco = self._bloco_em("insert") == bloco_id
        desloc = self._deslocamento("insert", bloco_id) if no_bloco else None
        ptags_de_nota = tuple(t for t in self._ptags.get(bloco_id, ()) if t.startswith("dn:"))
        self._remover_bloco(bloco_id)
        self._em_carga = True
        try:
            self.texto.delete(ini, fim)
            self._desenhar_bloco(novo, ini, seguinte, extras=ptags_de_nota)
        finally:
            self._em_carga = False
        if antigo is not None:
            self._antes_forcado[bloco_id] = antigo      # o "antes" do ponto; o "depois" vem do dump
        self._tocados.add(bloco_id)
        self._simples = False
        if reconciliar:
            self._reconciliar({bloco_id}, coalescer=False)
        if desloc is not None and bloco_id in self._ordem:
            self.ir_para(bloco_id, min(desloc, len(modelo.texto_de(self._modelo.get(bloco_id, novo)))))

    def lista(self, ordenada: bool = False) -> list[str]:
        """Os parágrafos da seleção viram uma lista (um item cada); uma lista do mesmo tipo volta a parágrafos."""
        ids = self._blocos_da_selecao()
        if not ids:
            return []
        primeiro = self._modelo.get(ids[0])
        if isinstance(primeiro, Lista) and len(ids) == 1:
            if primeiro.ordenada == ordenada:
                return self._desfazer_lista(ids[0])
            nova = _montar_lista(Lista(ordenada=ordenada, itens=[], id=primeiro.id), list(_achatar(primeiro, 1)))
            self._reescrever_bloco(ids[0], nova)
            return [ids[0]]
        paragrafos = [self._modelo[i] for i in ids if self._e_paragrafo_editavel(i)]
        if not paragrafos:
            return []
        itens = [ItemDeLista(paragrafos=[Paragrafo(trechos=list(p.trechos))]) for p in paragrafos]
        nova = Lista(ordenada=ordenada, itens=itens)
        alvo = paragrafos[0].id
        for outro in [p.id for p in paragrafos[1:]]:
            self._apagar_bloco_sem_ponto(outro)
            self._tocados.add(outro)
        self._reescrever_bloco(alvo, nova)
        self.ir_para(alvo, 0)
        return [alvo]

    def _desfazer_lista(self, bloco_id: str) -> list[str]:
        lista = self._modelo[bloco_id]
        assert isinstance(lista, Lista)
        novos = [Paragrafo(trechos=list(p.trechos)) for _n, item, _o in _achatar(lista, 1) for p in item.paragrafos]
        seguinte = self._seguinte(bloco_id)
        self._reescrever_bloco(bloco_id, novos[0], reconciliar=False)
        anterior = bloco_id
        for novo in novos[1:]:
            self._desenhar_bloco(novo, self._fim_de(anterior), seguinte)
            anterior = novo.id
        self._reconciliar({bloco_id} | {n.id for n in novos[1:]}, coalescer=False)
        self.ir_para(bloco_id, 0)
        return [bloco_id] + [n.id for n in novos[1:]]

    def _posicao_na_lista(self, bloco_id: str, indice: str) -> tuple[int, int, int]:
        """`(item, parágrafo do item, deslocamento no parágrafo)` do índice dentro da lista."""
        lista = self._modelo[bloco_id]
        assert isinstance(lista, Lista)
        desloc = self._deslocamento(indice, bloco_id)
        andados = 0
        itens = list(_achatar(lista, 1))
        for k, (_nivel, item, _o) in enumerate(itens):
            for j, p in enumerate(item.paragrafos):
                comprimento = len(modelo.texto_de(p))
                if desloc <= andados + comprimento:
                    return k, j, desloc - andados
                andados += comprimento + 1
        return len(itens) - 1, len(itens[-1][1].paragrafos) - 1, 0

    @staticmethod
    def _deslocamento_do_item(lista: Lista, item_i: int) -> int:
        andados = 0
        for k, (_n, item, _o) in enumerate(_achatar(lista, 1)):
            if k == item_i:
                return andados
            andados += sum(len(modelo.texto_de(p)) + 1 for p in item.paragrafos)
        return andados

    def nivel(self, delta: int) -> bool:
        """Sobe (+1) ou desce (−1) o nível do item sob o cursor (`Tab`/`Shift+Tab` no item)."""
        bloco_id = self.bloco_atual()
        lista = self._modelo.get(bloco_id) if bloco_id else None
        if not isinstance(lista, Lista):
            return False
        item_i, _p, desloc = self._posicao_na_lista(bloco_id, "insert")
        itens = list(_achatar(lista, 1))
        nivel, item, dona = itens[item_i]
        novo_nivel = nivel + delta
        if novo_nivel < 1 or (delta > 0 and (item_i == 0 or novo_nivel > itens[item_i - 1][0] + 1)):
            return False
        dona_nova = itens[item_i - 1][2] if delta > 0 and itens[item_i - 1][0] == novo_nivel else dona
        itens[item_i] = (novo_nivel, item, dona_nova)
        nova = _montar_lista(lista, itens)
        self._reescrever_bloco(bloco_id, nova)
        self.ir_para(bloco_id, self._deslocamento_do_item(nova, item_i) + desloc)
        return True
