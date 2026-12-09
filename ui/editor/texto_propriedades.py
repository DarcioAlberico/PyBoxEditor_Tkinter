"""
O que o painel Propriedades lê e grava no `TextoRico` (§8.3, §8.6–§8.9) e a célula de
tabela com o foco, que é o editor ativo.

Saiu do `ui/editor/texto_rico.py` na PD-35, como mixin que `TextoRico` herda: o comportamento
e os nomes são os de antes.
"""

from __future__ import annotations

import copy
import re
import tkinter as tk
from typing import TYPE_CHECKING, Any

from core.editor import modelo
from core.editor.modelo import (Diagrama, Figura, IlhaBruta, MarcaDePagina, Paragrafo, QuebraDePagina, Separador,
                                Tabela, Titulo, Trecho)
from ui.editor import tags as T
from ui.editor.texto_rico_comum import PREFIXOS_DE_PARAGRAFO, SIMPLES_DE_PARAGRAFO, _contagem, _numero_ou_nenhum

if TYPE_CHECKING:
    from ui.editor.texto_rico import TextoRico


class _PropriedadesMixin:
    """Os métodos de `TextoRico` deste módulo (a classe os herda)."""

    # ------------------------------------------------------------------
    # Propriedades (o painel; §8.3, §8.6–§8.9)
    # ------------------------------------------------------------------

    def alvo_das_propriedades(self) -> dict[str, Any]:
        """
        O que o painel Propriedades mostra para a posição do cursor: `tipo` (`figura`,
        `tabela`, `ilha`, `ilha_inline`, `marca`, `quebra`, `separador`, `diagrama`,
        `nota`, `link`, `paragrafo` ou `""`), `id`, `objeto` e os `campos` editáveis.
        """
        objeto = self.objeto_no_cursor()
        if objeto is not None:
            tipo = {Figura: "figura", Tabela: "tabela", IlhaBruta: "ilha", MarcaDePagina: "marca",
                    QuebraDePagina: "quebra", Separador: "separador", Diagrama: "diagrama"}.get(type(objeto), "")
            campos: dict[str, Any] = {"id": objeto.id if objeto.id_persistente else "", "classe": objeto.classe}
            if isinstance(objeto, Figura):
                campos.update({"recurso": objeto.recurso, "alt": objeto.alt, "largura_pt": objeto.largura_pt,
                               "alinhamento": objeto.alinhamento, "legenda": "".join(t.texto for t in objeto.legenda),
                               "numero": objeto.numero})
            elif isinstance(objeto, Tabela):
                campos.update({"legenda": "".join(t.texto for t in objeto.legenda), "numero": objeto.numero,
                               "largura_pct": objeto.largura_pct,
                               "primeira_fila_cabecalho": objeto.primeira_fila_cabecalho,
                               "filas": len(objeto.filas), "colunas": objeto.colunas})
            elif isinstance(objeto, IlhaBruta):
                campos.update({"elemento": objeto.elemento, "xhtml": objeto.xhtml})
            elif isinstance(objeto, MarcaDePagina):
                campos.update({"pagina": objeto.pagina})
            elif isinstance(objeto, Diagrama):
                campos.update({"fen": objeto.fen, "lado": objeto.lado, "orientacao": objeto.orientacao})
            return {"tipo": tipo, "id": objeto.id, "objeto": objeto, "campos": campos}
        nome = self.ilha_inline_no_cursor()
        if nome is not None:
            trecho = self.registro.objeto_registrado(nome)
            return {"tipo": "ilha_inline", "id": nome, "objeto": trecho, "campos": {"xhtml": trecho.ilha}}
        nota_id = self.nota_no_cursor()
        if nota_id:
            nota = self._raiz()._nota_cache(nota_id)
            return {"tipo": "nota", "id": nota_id, "objeto": nota,
                    "campos": {"tipo": nota.tipo if nota else "?", "numero": self._numero_da_nota(nota_id),
                               "texto": modelo.texto_de(nota)[:200] if nota else "(nota inexistente)"}}
        achado = self._tag_no_cursor("link:")
        if achado is not None:
            titulo = self._tag_no_cursor("tit:")
            faixa = self._faixa_da_tag(achado[0], achado[1])
            return {"tipo": "link", "id": achado[0], "objeto": None,
                    "campos": {"href": T.valor(achado[0]), "titulo": T.valor(titulo[0]) if titulo else "",
                               "texto": self.texto.get(*faixa) if faixa else ""}}
        bloco_id = self.bloco_atual()
        bloco = self._modelo.get(bloco_id) if bloco_id else None
        if isinstance(bloco, Paragrafo):
            campos = {"estilo": bloco.estilo if not isinstance(bloco, Titulo) else f"titulo{bloco.nivel}",
                      "id": bloco.id if bloco.id_persistente else "", "classe": bloco.classe}
            for chave in PREFIXOS_DE_PARAGRAFO:
                campos[chave] = getattr(bloco, chave)
            for chave in SIMPLES_DE_PARAGRAFO:
                campos[chave] = getattr(bloco, chave)
            return {"tipo": "paragrafo", "id": bloco_id, "objeto": bloco, "campos": campos}
        if bloco is not None:
            return {"tipo": type(bloco).__name__.lower(), "id": bloco_id, "objeto": bloco,
                    "campos": {"id": bloco.id if bloco.id_persistente else "", "classe": bloco.classe}}
        return {"tipo": "", "id": "", "objeto": None, "campos": {}}

    def aplicar_propriedades(self, alvo: dict[str, Any], valores: dict[str, Any]) -> bool:
        """
        Grava no modelo o que o painel devolveu em "Aplicar" — só o que veio em `valores`.
        Devolve se algo mudou. `ValueError` para valor inválido.
        """
        tipo, id_ = alvo.get("tipo", ""), alvo.get("id", "")
        valores = dict(valores)
        if tipo in ("figura", "tabela", "ilha", "marca", "quebra", "separador", "diagrama"):
            atual = self._modelo.get(id_)
            if atual is None:
                raise ValueError("o objeto já não está no capítulo")
            novo = copy.deepcopy(atual)
            id_novo = valores.pop("id", None)
            classe = valores.pop("classe", None)
            if classe is not None:
                novo.classe = " ".join(str(classe).split())
            if isinstance(novo, Figura):
                if "alt" in valores:
                    novo.alt = str(valores["alt"]).strip()
                if "largura_pt" in valores:
                    novo.largura_pt = _numero_ou_nenhum(valores["largura_pt"], "largura")
                if "alinhamento" in valores and valores["alinhamento"]:
                    novo.alinhamento = str(valores["alinhamento"])
                if "legenda" in valores:
                    novo.legenda = [Trecho(texto=str(valores["legenda"]))] if str(valores["legenda"]).strip() else []
                if "numero" in valores:
                    n = _numero_ou_nenhum(valores["numero"], "número")
                    novo.numero = int(n) if n is not None else None
            elif isinstance(novo, Tabela):
                if "legenda" in valores:
                    novo.legenda = [Trecho(texto=str(valores["legenda"]))] if str(valores["legenda"]).strip() else []
                if "numero" in valores:
                    n = _numero_ou_nenhum(valores["numero"], "número")
                    novo.numero = int(n) if n is not None else None
                if "largura_pct" in valores:
                    n = _numero_ou_nenhum(valores["largura_pct"], "largura")
                    novo.largura_pct = int(n) if n is not None else None
                if "primeira_fila_cabecalho" in valores:
                    ligar = bool(valores["primeira_fila_cabecalho"])
                    novo.primeira_fila_cabecalho = ligar
                    for celula in (novo.filas[0] if novo.filas else []):
                        celula.cabecalho = ligar
            elif isinstance(novo, IlhaBruta) and "xhtml" in valores:
                self.substituir_ilha(id_, str(valores["xhtml"]))
                return True
            elif isinstance(novo, MarcaDePagina) and "pagina" in valores:
                pagina = _numero_ou_nenhum(valores["pagina"], "página")
                if pagina is None or int(pagina) < 1:
                    raise ValueError("a página precisa ser um inteiro positivo")
                novo = MarcaDePagina(pagina=int(pagina), classe=novo.classe, extras=dict(novo.extras),
                                     origem=novo.origem)
            if id_novo is not None and str(id_novo).strip() and str(id_novo).strip() != novo.id:
                novo.id = str(id_novo).strip()
                if not re.fullmatch(r"[^\W\d][\w.:-]*", novo.id):
                    raise ValueError(f"id inválido: {novo.id!r}")
                novo.id_persistente = True
            elif id_novo is not None and str(id_novo).strip() == novo.id:
                novo.id_persistente = True
            if modelo.igual(novo, atual) and novo.id == atual.id and novo.id_persistente == atual.id_persistente:
                return False
            self.substituir_objeto(id_, novo)
            return True
        if tipo == "ilha_inline":
            if "xhtml" in valores:
                return self.substituir_ilha_inline(id_, str(valores["xhtml"]))
            return False
        if tipo == "nota":
            if "tipo" in valores:
                return self.mudar_tipo_da_nota(id_, str(valores["tipo"]))
            return False
        if tipo == "link":
            faixa = self._faixa_da_tag(id_, self._tag_no_cursor("link:")[1]) if self._tag_no_cursor("link:") else None
            if faixa is None:
                raise ValueError("o cursor já não está sobre o link")
            indice = self.texto.index("insert")
            self.selecionar_indices(*faixa)
            atributos: dict[str, Any] = {}
            if "href" in valores:
                href = str(valores["href"]).strip()
                if not href:
                    raise ValueError("o link precisa de um destino (href); para tirá-lo, use Limpar formatação")
                atributos["link"] = href
            if "titulo" in valores:
                atributos["titulo"] = str(valores["titulo"]).strip()
            self.aplicar(**atributos)
            self.texto.tag_remove("sel", "1.0", "end")
            self.texto.mark_set("insert", indice)
            return bool(atributos)
        if tipo == "paragrafo":
            bloco = self._modelo.get(id_)
            if not isinstance(bloco, Paragrafo):
                raise ValueError("o cursor já não está num parágrafo")
            mudou = False
            self._abrir_composto("propriedades")
            try:
                estilo = valores.pop("estilo", None)
                if estilo and estilo != (f"titulo{bloco.nivel}" if isinstance(bloco, Titulo) else bloco.estilo):
                    self.ir_para(id_, 0)
                    self.estilo(str(estilo))
                    mudou = True
                props = {k: v for k, v in valores.items() if k in PREFIXOS_DE_PARAGRAFO or k in SIMPLES_DE_PARAGRAFO}
                for chave in list(props):
                    if chave in PREFIXOS_DE_PARAGRAFO and chave != "alinhamento":
                        props[chave] = _numero_ou_nenhum(props[chave], chave)
                    elif chave in SIMPLES_DE_PARAGRAFO:
                        props[chave] = bool(props[chave])
                    elif chave == "alinhamento":
                        props[chave] = str(props[chave] or "")
                if props:
                    self.ir_para(id_, 0)
                    self.paragrafo(**props)
                    mudou = True
                classe = valores.get("classe")
                if classe is not None and " ".join(str(classe).split()) != bloco.classe:
                    self.definir_classe(id_, str(classe))
                    mudou = True
                id_novo = valores.get("id")
                if id_novo is not None and str(id_novo).strip() and (str(id_novo).strip() != bloco.id
                                                                    or not bloco.id_persistente):
                    self.definir_id(id_, str(id_novo))
                    mudou = True
            finally:
                self._fechar_composto()
            return mudou
        raise ValueError("não há o que aplicar aqui")

    # ------------------------------------------------------------------
    # Células e o editor ativo
    # ------------------------------------------------------------------

    def ativo(self) -> "TextoRico":
        """A célula de tabela com o foco, quando há; senão este widget."""
        from ui.editor.texto_rico import TextoRico   # aqui: o texto_rico importa este módulo

        try:
            foco = self.focus_get()
        except (tk.TclError, KeyError):
            return self
        while foco is not None and foco is not self:
            if isinstance(foco, TextoRico) and foco.celula:
                return foco
            foco = getattr(foco, "master", None)
        return self

    def ajustar_altura(self) -> int:
        """Numa célula, a altura em linhas exibidas (`count -displaylines`), no mínimo uma."""
        if not self.celula:
            return 0
        # Sem tela (widget ainda não mapeado) o Tk conta uma linha exibida por caractere: vale `-lines`.
        unidade = "displaylines" if self.texto.winfo_ismapped() else "lines"
        try:
            linhas = _contagem(self.texto.count("1.0", "end-1c", unidade))
        except tk.TclError:
            linhas = 1
        linhas = max(1, min(40, linhas))
        try:
            if int(self.texto.cget("height")) != linhas:
                self.texto.configure(height=linhas)
        except tk.TclError:
            pass
        return linhas
