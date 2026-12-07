"""
A ponte com o documento editorial (ED-11; SPEC_EDITOR §10.6.5, §10.7, DEC-10, AC-008).

## Ida: o documento vira livro

`de_documento(documento)` monta um `Livro` do `EditorialDocument` com o mapa da §10.6.5
na letra: `paragraph` → `Paragrafo` (`bold_spans` → negrito), `heading` → `Titulo`,
`caption` → `Paragrafo(estilo="legenda")`, `chess_sequence` → `notacao`, `diagram` →
`Diagrama` com `lado=""` (DEC-06) — salvo o lado que o IR diz ter lido (`side_to_move_source`
≠ `assumed`), que entra com o indicador — e o recorte impresso como recurso — sem `fen`, ou
`origin == "faixa"`, vira `Figura` com aviso —, `table` → `Tabela`, toda página nova →
`MarcaDePagina(page_index + 1)` (o índice do PDF, não o fólio), `page_break` no meio da
página → `QuebraDePagina` (a marca da página já está no começo dela),
`header`/`footer` ignorados com aviso, `unknown` → `Paragrafo` com aviso. **Todo bloco
leva a `Origem`** (`page_id`, `bloco_id`, página, caixa), que o XHTML escreve como
`data-origem-*`; o bloco que o pipeline pôs na fila leva `extras["data-suspeito"]`
com os códigos dos motivos. Um capítulo por título de nível 1 (`dividir="titulo"`) ou
um por página (`dividir="pagina"`). `de_paginas` passa as `PaginaExtraida` do leitor
pelo adapter e cai aqui; `ler` abre o JSON gravado.

## A estrutura do motor (ME-08a do motor de estrutura, M-40)

O parágrafo que o motor marcou (`metadata["estrutura"]`, da versão de regras de agora; a de outra
versão se ignora) ganha o estilo e a classe da função pela `ESTILO_DA_FUNCAO`: a notação vira
`notacao` sem "Marcar lances", a solução `notacao` com classe `solucao`, o enunciado e a regra `corpo`
com classe, o cabeçalho `cabecalho-diagrama`, o comentário de partida `comentario` e o sem partida
`corpo`; o título fica título. A `Origem` leva a `leitura` da página (`camada` ou `ocr`), que diz ao
PGN do livro se o nome lido vale como tag.

## Volta: o que mudou vira evento

`eventos_de(livro, documento)` compara o **valor** de cada bloco com origem com a decisão
atual do documento e devolve `Mudanca(bloco_id, after, motivo)`: texto para parágrafo,
o dicionário inteiro da decisão com `fen`/`orientation` trocados para diagrama (senão
`png_base64` e `font` se perderiam), `rows` para tabela; `after=None` é o bloco apagado
(rejeitar); os blocos **fundidos** (`origem.fundidas`) dão `edit` no primeiro e `reject`
nos demais; o bloco novo não dá evento — vai ao relatório. `gravar_eventos` abre a
`ReviewSession.from_journal` no diário que o pipeline convencionou
(`metadata["review_journal_path"]`, `<arquivo>.review.jsonl`) e grava `edit`/`reject`
com `reason_codes=("editor",)`, `user="editor"`. **O negrito e o itálico viajam** no
`metadata["style"]` do evento (`bold_spans`/`italic_spans` do texto novo, calculados dos
trechos — pedido registrado da ED-pré, feito em 2026-11-07), e o parágrafo cujo formato
mudou gera evento mesmo com o texto igual; o que o IR não guarda — sublinhado, tachado,
versalete, posição — fica no livro, e o relatório da ponte o diz (§10.7).

Só `core.editorial_model` é importado no topo (é leve); `core.editorial_review` puxa a
cadeia do OCR e entra só em `gravar_eventos` (DEC-07).
"""

from __future__ import annotations

import base64
import copy
import os
import posixpath
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable, NamedTuple

from core.editor import epub, modelo, sumario, xhtml
from core.editor.conversao import Cronometro, RelatorioDeConversao
from core.editor.modelo import (Bloco, Capitulo, Celula, Diagrama, Figura, Livro, MarcaDePagina, Metadados, Origem,
                                Paragrafo, Recurso, Tabela, Titulo, Trecho)
from core.editorial_model import EditorialBlock, EditorialDocument, EditorialPage
from core.log import logger

log = logger(__name__)

#: Os códigos de procedência que o adapter põe em toda decisão — não são motivo de suspeita
#: (a mesma lista de `core.editorial_suspeitas.PROCEDENCIA`, copiada para não importar o OCR).
PROCEDENCIA = frozenset({"legacy_adapter", "page_result_region", "page_result_text"})
TIPOS_DE_TEXTO = ("paragraph", "heading", "caption", "chess_sequence", "unknown")
ESTILO_DO_TIPO = {"paragraph": "corpo", "caption": "legenda", "chess_sequence": "notacao", "unknown": "corpo"}
#: A função de estrutura do parágrafo (a marca do motor no IR, `metadata["estrutura"]`) vira o estilo e
#: a classe do editor (ME-08a do motor de estrutura, M-40) — só estilos que já existem: a notação fica
#: no "Validar", no PGN e na figurina ao digitar; o comentário sem partida (a introdução, o índice) é
#: corpo, porque o estilo `comentario` também é de notação. O título fica título (o sumário e o
#: capítulo saem dele), mesmo com campos de cabeçalho.
ESTILO_DA_FUNCAO: dict[str, tuple[str, str]] = {
    "principal": ("notacao", ""), "variante": ("notacao", ""), "misto": ("notacao", ""),
    "solucao": ("notacao", "solucao"), "enunciado": ("corpo", "enunciado"), "regra": ("corpo", "regra"),
    "cabecalho_partida": ("cabecalho-diagrama", ""), "": ("corpo", ""),
}
#: O que não vira bloco do livro — e por isso não dá evento quando "falta".
TIPOS_FORA_DO_LIVRO = ("header", "footer", "page_break")
SUFIXO_DO_DIARIO = ".review.jsonl"


# ----------------------------------------------------------------------
# Ida: documento → livro
# ----------------------------------------------------------------------

def _posicao(fen: str) -> str:
    return (fen or "").split()[0] if fen else ""


def _fen_completo(fen: str) -> str:
    """O FEN do IR pode vir só com a colocação; o `Diagrama` quer o FEN inteiro (lado por convenção)."""
    partes = (fen or "").split()
    if len(partes) >= 2:
        return " ".join(partes)
    return f"{partes[0]} w - - 0 1" if partes else ""


def _casa_valida(casa: str) -> bool:
    """`c6` sim, `z9` não — a marca que não é casa não entra no diagrama do editor."""
    return len(casa) == 2 and casa[0] in "abcdefgh" and casa[1] in "12345678"


def _lado_lido(valor: dict, block: EditorialBlock) -> str:
    """
    O lado a jogar que o IR diz ter **lido** (a legenda) ou que o revisor disse, ou `""`: o que
    o adapter declarou convenção (`side_to_move_source == "assumed"`) continua desconhecido
    (DEC-06) — a mesma regra da volta, `editorial_adapters._figura_do_valor`.
    """
    from core.editorial_export import lado_revisado

    do_revisor = lado_revisado(block)
    if do_revisor:
        return do_revisor
    lado = str(valor.get("side_to_move") or "")
    lido = str(valor.get("side_to_move_source") or "assumed") != "assumed"
    return lado if lado in ("w", "b") and lido else ""


def _codigos_de_suspeita(block: EditorialBlock) -> str:
    """Os códigos que fazem do bloco um suspeito (§10.6.5), ou "" quando não é."""
    codigos = [c for c in block.decision.reason_codes if c not in PROCEDENCIA]
    if not codigos and (block.metadata.get("review_required") or block.decision.status == "unresolved"):
        codigos = ["review_required" if block.metadata.get("review_required") else block.decision.status]
    return " ".join(dict.fromkeys(codigos))


def _nome_de_arquivo(texto: str) -> str:
    """
    `texto` num nome de arquivo que todo leitor abre: a letra perde o acento (`ª` → `a`,
    `ç` → `c`) e cada trecho fora de `A-Za-z0-9._-` vira um `_`. O `page_id` traz o nome do
    PDF, e o espaço no nome do recurso é o PKG-010 do epubcheck. O que já era seguro não muda.
    """
    plano = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return re.sub(r"[^A-Za-z0-9._-]+", "_", plano)


def _marca_de(block: EditorialBlock) -> dict | None:
    """A marca de estrutura do bloco, se é da versão das regras de agora (a de outra versão se
    ignora: as regras mudaram, e ela se recalcula)."""
    from core.estrutura.modelo import VERSAO_DA_ESTRUTURA

    marca = block.metadata.get("estrutura") if isinstance(block.metadata, dict) else None
    if not isinstance(marca, dict) or marca.get("versao") != VERSAO_DA_ESTRUTURA:
        return None
    return marca


def estilo_da_marca(marca: dict, estilo: str) -> tuple[str, str]:
    """O estilo e a classe que a marca dá ao parágrafo de `estilo` (M-40); o comentário depende de ter
    partida."""
    funcao = str(marca.get("funcao") or "")
    if funcao == "comentario":
        return ("comentario", "") if marca.get("partida") else ("corpo", "")
    return ESTILO_DA_FUNCAO.get(funcao, (estilo, ""))


def _leitura_da_pagina(page: EditorialPage) -> str:
    """`camada` ou `ocr`, pelo que o adaptador gravou da página; vazio se o documento não diz."""
    legado = (page.observations or {}).get("legacy_page") if isinstance(page.observations, dict) else None
    leitura = legado.get("leitura") if isinstance(legado, dict) else None
    if not leitura:
        return ""
    return "camada" if leitura == "camada" else "ocr"


def _caixa_de(block: EditorialBlock) -> tuple[int, int, int, int] | None:
    valor = block.decision.value
    if isinstance(valor, dict) and valor.get("bbox") and len(valor["bbox"]) == 4:
        return tuple(int(v) for v in valor["bbox"])
    for ref in block.source_refs:
        if ref.bbox:
            return tuple(ref.bbox)
    return None


class _Construtor:
    def __init__(self, documento: EditorialDocument, relatorio: RelatorioDeConversao, dividir: str):
        self.doc = documento
        self.relatorio = relatorio
        self.dividir = dividir
        self.recursos: dict[str, Recurso] = {}
        self.capitulos: list[list[Bloco]] = [[]]
        self.ignorados = 0
        self.rejeitados = 0

    # -- capítulos ----------------------------------------------------------

    def _novo_capitulo(self) -> None:
        atual = self.capitulos[-1]
        # as marcas de página que acabaram de entrar pertencem ao capítulo que começa
        marcas: list[Bloco] = []
        while atual and isinstance(atual[-1], MarcaDePagina):
            marcas.insert(0, atual.pop())
        if atual:
            self.capitulos.append(marcas)
        else:
            atual.extend(marcas)                                     # o corrente está vazio: continua nele

    def _acrescentar(self, bloco: Bloco) -> None:
        atual = self.capitulos[-1]
        if isinstance(bloco, MarcaDePagina) and atual and isinstance(atual[-1], MarcaDePagina) \
                and atual[-1].pagina == bloco.pagina:
            return                                                   # a mesma página, marcada duas vezes
        atual.append(bloco)

    # -- os blocos ----------------------------------------------------------

    def _origem(self, page: EditorialPage, block: EditorialBlock) -> Origem:
        return Origem(page_id=page.page_id, bloco_id=block.id, pagina=page.page_index, caixa=_caixa_de(block),
                      leitura=_leitura_da_pagina(page))

    def _marcar(self, bloco: Bloco, page: EditorialPage, block: EditorialBlock) -> Bloco:
        bloco.origem = self._origem(page, block)
        suspeita = _codigos_de_suspeita(block)
        if suspeita:
            bloco.extras["data-suspeito"] = suspeita
        return bloco

    def _recurso(self, nome: str, dados: bytes) -> str:
        caminho = f"Images/{nome}"
        # Dois `page_id` que só diferem no que `_nome_de_arquivo` troca dão o mesmo nome:
        # o segundo vira `-1`, `-2`… (como em `livro_ops.nome_livre`), e não sobrescreve o primeiro.
        raiz, ext = posixpath.splitext(caminho)
        n = 1
        while caminho in self.recursos:
            caminho = f"{raiz}-{n}{ext}"
            n += 1
        self.recursos[caminho] = Recurso(caminho=caminho, tipo_mime="image/png", dados=dados)
        return caminho

    def _texto(self, page: EditorialPage, block: EditorialBlock) -> Bloco:
        valor = block.decision.value
        texto = valor if isinstance(valor, str) else ("" if valor is None else str(valor))
        if block.kind == "heading":
            nivel = block.style.get("heading_level")
            try:
                nivel = int(nivel) if nivel is not None else 2
            except (TypeError, ValueError):
                nivel = 2
            bloco: Paragrafo = Titulo(trechos=[Trecho(texto=texto)], nivel=max(1, min(6, nivel)))
        else:
            bloco = Paragrafo(trechos=[Trecho(texto=texto)], estilo=ESTILO_DO_TIPO.get(block.kind, "corpo"))
            marca = _marca_de(block)
            if marca is not None:
                if marca.get("funcao") == "titulo":
                    # O título que o motor reconheceu num parágrafo: título do nível lido, sem dividir
                    # o capítulo (o `montar` só divide no `heading`).
                    nivel = block.style.get("heading_level")
                    nivel = int(nivel) if str(nivel or "").isdigit() else 2
                    bloco = Titulo(trechos=[Trecho(texto=texto)], nivel=max(1, min(6, nivel)))
                else:
                    bloco.estilo, bloco.classe = estilo_da_marca(marca, bloco.estilo)
            if block.kind == "unknown":
                self.relatorio.aviso(f"página {page.page_index + 1}, bloco {block.id}: tipo desconhecido "
                                     f"({block.metadata.get('legacy_type', '?')}) virou parágrafo")
        for par in block.style.get("bold_spans") or []:
            try:
                ini, fim = int(par[0]), int(par[1])
            except (TypeError, ValueError, IndexError):
                continue
            ini, fim = max(0, ini), min(len(texto), fim)
            if ini < fim:
                modelo.aplicar_formato(bloco, ini, fim, negrito=True)
        # O itálico da camada de texto (PD-06), pelo mesmo caminho.
        for par in block.style.get("italic_spans") or []:
            try:
                ini, fim = int(par[0]), int(par[1])
            except (TypeError, ValueError, IndexError):
                continue
            ini, fim = max(0, ini), min(len(texto), fim)
            if ini < fim:
                modelo.aplicar_formato(bloco, ini, fim, italico=True)
        return bloco

    def _diagrama(self, page: EditorialPage, block: EditorialBlock) -> Bloco:
        valor = block.decision.value if isinstance(block.decision.value, dict) else {}
        fen = str(valor.get("fen") or "")
        origin = str(valor.get("origin") or "")
        png = b""
        if valor.get("png_base64"):
            try:
                png = base64.b64decode(valor["png_base64"])
            except (ValueError, TypeError):
                png = b""
        nome = f"{_nome_de_arquivo(page.page_id)}-{block.order:04d}"
        if fen and origin != "faixa" and modelo.fen_valido(_fen_completo(fen)):
            recorte = self._recurso(f"recorte-{nome}.png", png) if png and origin != "render" else ""
            fonte = str(valor.get("font") or "") or modelo.FONTE_PADRAO
            # O lado lido manda sobre o campo do FEN e leva o indicador: é o desenho que o
            # leitor fez (`livro.Figura.lado_a_jogar`) e que o arquivo exportado já mostra —
            # sem isto o editor, que redesenha, o tirava na primeira gravação.
            lado = _lado_lido(valor, block)
            campos = _fen_completo(fen).split()
            if lado:
                campos[1] = lado
            return Diagrama(fen=" ".join(campos), lado=lado, lado_indicador="marca" if lado else "",
                            orientacao="preta" if str(valor.get("orientation") or "") == "preta" else "branca",
                            coordenadas=bool(valor.get("coordinates")), fonte=fonte, modo="png", recorte=recorte,
                            aviso=str(valor.get("warning") or ""),
                            # As casas que o livro marcou (F110, lidas da camada do PDF).
                            marcas=[str(c) for c in valor.get("marks") or [] if _casa_valida(str(c))])
        aviso = str(valor.get("warning") or "") or ("diagrama numa faixa da página" if origin == "faixa"
                                                    else "diagrama sem posição lida")
        self.relatorio.aviso(f"página {page.page_index + 1}, bloco {block.id}: {aviso} — ficou como figura")
        if not png:
            return Paragrafo(trechos=[Trecho(texto=f"[diagrama sem imagem: {aviso}]")], estilo="legenda")
        return Figura(recurso=self._recurso(f"figura-{nome}.png", png), alt=aviso, extras={"title": aviso})

    def _tabela(self, block: EditorialBlock) -> Bloco:
        valor = block.decision.value if isinstance(block.decision.value, dict) else {}
        filas = [[str(c) for c in fila] for fila in valor.get("rows") or []]
        largura = max((len(f) for f in filas), default=0)
        # A linha de dentro da célula (PD-03) vira `quebra_antes`, o `<br/>`
        # do modelo do editor — e não um parágrafo a mais na célula.
        celulas = [[Celula(blocos=[Paragrafo(trechos=[
                        Trecho(texto=linha, quebra_antes=k > 0)
                        for k, linha in enumerate(c.split("\n"))] if c else [])])
                    for c in fila + [""] * (largura - len(fila))] for fila in filas]
        if not celulas:
            celulas = [[Celula(blocos=[Paragrafo(trechos=[])])]]
        return Tabela(filas=celulas)

    def _blocos_de(self, page: EditorialPage, block: EditorialBlock) -> list[Bloco]:
        if block.decision.status == "rejected":
            self.rejeitados += 1
            return []
        if block.kind in ("header", "footer"):
            self.ignorados += 1
            self.relatorio.aviso(f"página {page.page_index + 1}: {block.kind} ignorado ({block.id})")
            return []
        if block.kind == "page_break":
            # A marca da página já entrou quando a página começou (§6.1: a marca impressa não é
            # quebra); uma quebra no meio da página é uma quebra de verdade — sem origem, porque
            # não tem valor que se edite.
            return [modelo.QuebraDePagina()]
        # `figure` e a `caption` com imagem passam pelo mesmo lugar do diagrama
        # (item 4 da revisão de 2026-09-18): as três vêm de uma `livro.Figura`,
        # e é `_diagrama` quem sabe quando ela tem posição e quando é só a
        # imagem — a faixa do exercício e a página inteira nunca têm.
        valor_do_bloco = block.decision.value
        if block.kind in ("diagram", "figure") or (
                block.kind == "caption" and isinstance(valor_do_bloco, dict)
                and valor_do_bloco.get("png_base64")):
            bloco = self._diagrama(page, block)
        elif block.kind == "table":
            bloco = self._tabela(block)
        else:
            bloco = self._texto(page, block)
        return [self._marcar(bloco, page, block)]

    # -- o livro ------------------------------------------------------------

    def montar(self) -> Livro:
        doc = self.doc
        for k, page in enumerate(sorted(doc.pages, key=lambda p: p.page_index)):
            if self.dividir == "pagina" and k:
                self._novo_capitulo()
            self._acrescentar(MarcaDePagina(pagina=page.page_index + 1))
            for block in sorted(page.blocks, key=lambda b: b.order):
                if self.dividir == "titulo" and block.kind == "heading" \
                        and int(block.style.get("heading_level") or 2) == 1 \
                        and block.decision.status != "rejected":
                    self._novo_capitulo()
                for bloco in self._blocos_de(page, block):
                    self._acrescentar(bloco)
        grupos = [g for g in self.capitulos if g] or [[Paragrafo(trechos=[])]]
        titulo = doc.title or next((modelo.texto_de(b) for g in grupos for b in g
                                    if isinstance(b, Titulo) and b.nivel == 1), "") or doc.document_id
        livro = epub.novo_livro(titulo, "", doc.language or "und", ncx=True)
        padrao = livro.folhas[0]
        livro.capitulos = [Capitulo(arquivo=f"Text/cap-{k:04d}.xhtml", blocos=g, folhas=[padrao],
                                    idioma=doc.language or "") for k, g in enumerate(grupos, 1)]
        livro.metadados = Metadados(titulo=titulo, idioma=doc.language or "und",
                                    identificador=livro.metadados.identificador)
        livro.recursos.update(self.recursos)
        livro.sumario = sumario.gerar_dos_titulos(livro)
        livro.marcos = [("bodymatter", livro.capitulos[0].arquivo)]
        livro.origem.pdf = str(doc.metadata.get("source_path") or "")
        livro.origem.diario = str(doc.metadata.get("review_journal_path") or "")
        self.relatorio.metadados.update({"paginas": len(doc.pages), "ignorados": self.ignorados,
                                         "rejeitados": self.rejeitados, "documento": doc.document_id})
        return livro


def de_documento(documento: EditorialDocument, *, dividir: str = "titulo", caminho: str = "") \
        -> tuple[Livro, RelatorioDeConversao]:
    """`(Livro, relatório)` do documento editorial (§10.6.5); `caminho` é o JSON de onde ele veio, se veio."""
    if dividir not in ("titulo", "pagina"):
        raise ValueError(f"dividir inválido: {dividir!r} (use 'titulo' ou 'pagina')")
    relatorio = RelatorioDeConversao(formato="editorial", arquivos=[caminho] if caminho else [])
    with Cronometro(relatorio):
        livro = _Construtor(documento, relatorio, dividir).montar()
        if caminho:
            livro.origem.documento_editorial = os.path.abspath(os.fspath(caminho))
    relatorio.contar(livro)
    return livro, relatorio


def de_paginas(paginas: Iterable[Any], *, document_id: str = "document", titulo: str = "", idioma: str = "und",
               dividir: str = "titulo") -> tuple[Livro, RelatorioDeConversao]:
    """As `PaginaExtraida` do leitor (`core.livro`) pelo adapter, e daí `de_documento`."""
    from core.editorial_adapters import paginas_extraidas_para_documento

    documento = paginas_extraidas_para_documento(list(paginas), document_id=document_id, title=titulo,
                                                 language=idioma)
    return de_documento(documento, dividir=dividir)


def ler(caminho: str, *, dividir: str = "titulo") -> tuple[Livro, RelatorioDeConversao]:
    """O JSON do documento editorial → `(Livro, relatório)`; `ValueError` no que não é um documento."""
    caminho = os.fspath(caminho)
    try:
        documento = EditorialDocument.load_json(caminho)
    except (OSError, ValueError, KeyError, TypeError) as erro:
        raise ValueError(f"não é um documento editorial: {caminho} ({erro})") from None
    return de_documento(documento, dividir=dividir, caminho=caminho)


def caminho_do_diario(documento: EditorialDocument, caminho: str = "") -> str:
    """
    Onde a ponte grava: o diário do pipeline (`review_journal_path`), ou o do arquivo ao
    lado do JSON/EPUB (DEC-10) — pela regra do nome com identidade,
    `<saida>.<sha12>.review.jsonl` (RG-07, R-10; `editorial_review.caminhos_do_diario`).
    """
    from core.editorial_review import caminhos_do_diario

    diario = str(documento.metadata.get("review_journal_path") or "")
    if not diario and caminho:
        base, _ext = os.path.splitext(os.fspath(caminho))
        diario = base + SUFIXO_DO_DIARIO
    return caminhos_do_diario(diario, documento.source_sha256).escrita


# ----------------------------------------------------------------------
# Volta: livro → eventos
# ----------------------------------------------------------------------

class Mudanca(NamedTuple):
    bloco_id: str          # o `EditorialBlock.id`
    after: Any             # o valor novo, no formato do IR; `None` = o bloco saiu (rejeitar)
    motivo: str            # "editado" | "apagado" | "fundido" (o primeiro) | "fundido_apagado" (os demais)
    metadata: Any = None   # o `ReviewEvent.metadata`: `{"style": {"bold_spans", "italic_spans"}}` do parágrafo


def _estilo_de(bloco: Paragrafo) -> dict[str, list[list[int]]]:
    """As faixas de negrito e itálico do parágrafo, nos índices de `texto_de`
    (a quebra suave conta um caractere), como o adapter as grava em `style`."""
    negrito: list[list[int]] = []
    italico: list[list[int]] = []
    pos = 0
    for trecho in bloco.trechos:
        if trecho.quebra_antes:
            pos += 1
        fim = pos + len(trecho.texto)
        if fim > pos:
            for ligado, faixas in ((trecho.negrito, negrito), (trecho.italico, italico)):
                if not ligado:
                    continue
                if faixas and faixas[-1][1] == pos:
                    faixas[-1][1] = fim          # trechos contíguos com o mesmo formato são uma faixa
                else:
                    faixas.append([pos, fim])
        pos = fim
    return {"bold_spans": negrito, "italic_spans": italico}


def _estilo_atual(block: EditorialBlock) -> dict[str, list[list[int]]]:
    """As faixas que o bloco do IR tem hoje, no mesmo formato de `_estilo_de`."""
    saida = {}
    for chave in ("bold_spans", "italic_spans"):
        saida[chave] = [[int(a), int(b)] for a, b in (block.style.get(chave) or []) if int(b) > int(a)]
    return saida


def _texto_da_celula(celula: Celula) -> str:
    return "\n".join(modelo.texto_de(p) for p in celula.blocos)


def _valor_de(bloco: Bloco, block: EditorialBlock) -> Any:
    """O valor do bloco do livro no formato do IR do `block`; `None` quando os tipos não casam."""
    valor = block.decision.value
    if block.kind in TIPOS_DE_TEXTO and isinstance(bloco, Paragrafo):
        return modelo.texto_de(bloco)
    if block.kind == "table" and isinstance(bloco, Tabela):
        filas = [[_texto_da_celula(c) for c in fila] for fila in bloco.filas]
        antes = [[str(c) for c in fila] for fila in (valor.get("rows") if isinstance(valor, dict) else []) or []]
        largura = max((len(f) for f in antes), default=0)
        if filas == [fila + [""] * (largura - len(fila)) for fila in antes]:
            return valor                                     # só o preenchimento retangular da ida: nada mudou
        return {"rows": filas}
    if block.kind == "diagram" and isinstance(bloco, Diagrama) and isinstance(valor, dict):
        novo = copy.deepcopy(valor)
        if _posicao(bloco.fen) != _posicao(str(valor.get("fen") or "")):
            novo["fen"] = bloco.fen
        orientacao_antes = str(valor.get("orientation") or "branca")
        if bloco.orientacao != orientacao_antes:
            novo["orientation"] = bloco.orientacao
        return novo
    return None


def _blocos_da_ponte(blocos: Iterable[Bloco], notas: Iterable[Any] = ()) -> Iterable[Bloco]:
    """
    Os blocos que podem ter origem própria: os de cima e os de dentro de lista, citação e
    nota (RG-07, R-12) — o bloco com origem dentro de uma citação virava "apagado". A
    célula de tabela não é bloco: a tabela inteira é o bloco do documento editorial.
    """
    def percorrer(lista):
        for bloco in lista:
            yield bloco
            if isinstance(bloco, modelo.Lista):
                for item in bloco.itens:
                    yield from percorrer(item.paragrafos)
                    if item.filhos is not None:
                        yield from percorrer([item.filhos])
            elif isinstance(bloco, modelo.Citacao):
                yield from percorrer(bloco.blocos)
    yield from percorrer(blocos)
    for nota in notas:
        yield from percorrer(nota.blocos)


def _origens_em_codigo(cap: Capitulo) -> set[str]:
    """
    Os blocos do documento editorial que o capítulo em modo código contém: os do próprio
    `texto_cru`, lido agora, ou — se ele não se lê — os que o capítulo tinha em blocos.
    """
    try:
        lido = xhtml.ler(cap.texto_cru or "", cap.arquivo)
        blocos = list(_blocos_da_ponte(lido.blocos, lido.notas))
    except (xhtml.ErroDeXhtml, ValueError) as erro:
        log.info("o código de %s não se lê (%s); valem os blocos de antes da troca", cap.arquivo, erro)
        blocos = list(_blocos_da_ponte(cap.blocos, cap.notas))
    origens: set[str] = set()
    for bloco in blocos:
        if bloco.origem is not None:
            origens.add(bloco.origem.bloco_id)
            origens.update(f.bloco_id for f in bloco.origem.fundidas)
    return origens


def _blocos_com_origem(livro: Livro) -> tuple[dict[str, Bloco], dict[str, str], list[Bloco], list[str], set[str]]:
    """`(principal por bloco_id, fundida → id do bloco que a absorveu, blocos novos, avisos,
    origens dos capítulos em modo código)`."""
    principais: dict[str, Bloco] = {}
    fundidas: dict[str, str] = {}
    novos: list[Bloco] = []
    avisos: list[str] = []
    em_codigo: set[str] = set()
    for cap in livro.capitulos:
        if cap.texto_cru is not None:
            # O capítulo em modo código não volta ao documento editorial (RG-07, R-12):
            # sem os blocos dele, cada um virava um `reject`, sem aviso.
            origens = _origens_em_codigo(cap)
            em_codigo |= origens
            if origens:
                avisos.append(f"{cap.arquivo} está em modo código: as mudanças dele não voltam ao documento "
                              f"editorial ({len(origens)} bloco(s) ficam como estavam); volte ao modo texto "
                              f"para levá-las")
            continue
        for bloco in _blocos_da_ponte(cap.blocos, cap.notas):
            if isinstance(bloco, (MarcaDePagina, modelo.QuebraDePagina, modelo.Separador)):
                continue
            if bloco.origem is None:
                if not isinstance(bloco, (modelo.Lista, modelo.Citacao)):    # o contêiner não é bloco novo
                    novos.append(bloco)
                continue
            if bloco.origem.bloco_id in principais:
                avisos.append(f"{cap.arquivo}: o bloco {bloco.id} repete a origem {bloco.origem.bloco_id}; "
                              f"tratado como bloco novo")
                novos.append(bloco)
                continue
            principais[bloco.origem.bloco_id] = bloco
            for outra in bloco.origem.fundidas:
                fundidas.setdefault(outra.bloco_id, bloco.origem.bloco_id)
    return principais, fundidas, novos, avisos, em_codigo


def eventos_de(livro: Livro, documento: EditorialDocument) -> list[Mudanca]:
    """As mudanças do livro em relação à decisão atual de cada bloco do documento (ver o cabeçalho)."""
    principais, fundidas, _novos, _avisos, em_codigo = _blocos_com_origem(livro)
    saida: list[Mudanca] = []
    for page in documento.pages:
        for block in sorted(page.blocks, key=lambda b: b.order):
            if block.kind in TIPOS_FORA_DO_LIVRO or block.decision.status == "rejected":
                continue
            if block.id in em_codigo:
                continue
            bloco = principais.get(block.id)
            if bloco is None:
                if block.id in fundidas:
                    saida.append(Mudanca(block.id, None, "fundido_apagado"))
                else:
                    saida.append(Mudanca(block.id, None, "apagado"))
                continue
            after = _valor_de(bloco, block)
            if after is None:
                continue
            motivo = "fundido" if bloco.origem and bloco.origem.fundidas else "editado"
            # O formato viaja com o texto (pedido registrado da ED-pré): o parágrafo
            # cujo negrito ou itálico mudou gera evento mesmo com o texto igual, e o
            # evento leva as faixas do texto novo em `metadata["style"]`.
            if block.kind in TIPOS_DE_TEXTO and isinstance(bloco, Paragrafo):
                estilo = _estilo_de(bloco)
                if after == block.decision.value and estilo == _estilo_atual(block):
                    continue
                saida.append(Mudanca(block.id, after, motivo, {"style": estilo}))
                continue
            if after == block.decision.value:
                continue
            saida.append(Mudanca(block.id, after, motivo))
    return saida


def _tem_formato(bloco: Bloco) -> bool:
    """Negrito ou itálico: o que a ponte leva no evento (ED-pré)."""
    if not isinstance(bloco, Paragrafo):
        return False
    return any(t.negrito or t.italico for t in bloco.trechos)


def _tem_formato_que_nao_viaja(bloco: Bloco) -> bool:
    """Sublinhado, tachado, versalete e posição: o IR não tem onde guardá-los (§10.7)."""
    if not isinstance(bloco, Paragrafo):
        return False
    return any(t.sublinhado or t.tachado or t.versalete or t.posicao for t in bloco.trechos)


@dataclass
class RelatorioDaPonte:
    """O que `gravar_eventos` fez: os eventos, o que ficou de fora e os avisos (§10.7)."""

    diario: str = ""
    mudancas: list[Mudanca] = field(default_factory=list)
    editados: int = 0
    apagados: int = 0
    fundidos: int = 0
    #: Blocos editados cujo negrito ou itálico foi no evento (`metadata["style"]`).
    formatados: int = 0
    novos: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    documento: Any = None
    #: O diário aberto, para o salvamento seguinte reler só a cauda (RG-08, R-13).
    journal: Any = None

    @property
    def eventos(self) -> int:
        return len(self.mudancas)

    def linhas(self) -> list[str]:
        """O resumo para o relatório de conversão e o log."""
        saida = [f"Ponte com o documento editorial: {self.eventos} evento(s) no diário "
                 f"({self.editados} editado(s), {self.apagados} apagado(s), {self.fundidos} fundido(s)"
                 + (f"; negrito e itálico de {self.formatados} levados no evento" if self.formatados else "")
                 + ")"]
        if self.novos:
            saida.append(f"Blocos novos, sem origem no documento (não geram evento): {len(self.novos)}")
        saida.extend(self.avisos)
        return saida


def gravar_eventos(livro: Livro, documento: EditorialDocument, diario: str, *, user: str = "editor",
                   journal: Any = None) -> RelatorioDaPonte:
    """
    Grava no diário os eventos das mudanças do livro (DEC-10, AC-008) e devolve o relatório,
    com o documento projetado (`sessao.document`) em `documento`. O diário passa pela regra
    do nome com identidade (RG-07, R-10): o de **outro** documento não se aplica nem se
    escreve, e o conflito de valor pula só o alvo dele — os dois com aviso.
    """
    from core.editorial_review import Pedido, ReviewSession, abrir_diario

    aberto, avisos_do_diario = abrir_diario(diario or "", documento)
    # O diário do salvamento anterior, se é o mesmo arquivo: lê-se só a cauda dele, e o
    # `documento` já traz o resto (RG-08, R-13) — reler e reaplicar o diário inteiro fazia
    # cada Ctrl+S custar a sessão toda.
    # A primeira `read_cauda` de um diário recém-aberto lê tudo, e marca até onde leu.
    if journal is not None and journal.path == aberto.path and journal.path is not None:
        avisos_do_diario = []
    else:
        journal = aberto
    relatorio = RelatorioDaPonte(diario=str(journal.path) if journal.path is not None else "", journal=journal)
    sessao = ReviewSession.from_journal(documento, journal, user=user, cauda=True)
    relatorio.avisos.extend(avisos_do_diario + sessao.avisos)
    principais, _fundidas, novos, avisos, _em_codigo = _blocos_com_origem(livro)
    relatorio.avisos.extend(avisos)
    relatorio.novos = [b.id for b in novos]
    relatorio.mudancas = eventos_de(livro, sessao.document)
    sem_canal = 0
    pedidos: list[Pedido] = []
    for mudanca in relatorio.mudancas:
        if mudanca.after is None:
            atual = sessao._block(mudanca.bloco_id)[1].decision.value
            pedidos.append(Pedido(mudanca.bloco_id, atual, "rejected", ("rejected",)))
            if mudanca.motivo == "fundido_apagado":
                relatorio.fundidos += 1
            else:
                relatorio.apagados += 1
        else:
            pedidos.append(Pedido(mudanca.bloco_id, mudanca.after, "reviewed", ("editor",), mudanca.metadata))
            if mudanca.motivo == "fundido":
                relatorio.fundidos += 1
            else:
                relatorio.editados += 1
            if _tem_formato(principais[mudanca.bloco_id]):
                relatorio.formatados += 1
            if _tem_formato_que_nao_viaja(principais[mudanca.bloco_id]):
                sem_canal += 1
    # Um lote por salvamento (RG-07, R-12): o Ctrl+S do editor é um passo só de desfazer
    # na revisão, e ou entra inteiro no diário, ou nada.
    sessao.aplicar_lote(pedidos)
    if sem_canal:
        relatorio.avisos.append(f"sublinhado, tachado, versalete ou posição de {sem_canal} bloco(s) editado(s) não "
                                f"viajam para o documento editorial: o IR guarda só negrito e itálico (DEC-10, §10.7)")
    relatorio.documento = sessao.document
    return relatorio


__all__ = ["de_documento", "de_paginas", "ler", "caminho_do_diario", "eventos_de", "gravar_eventos", "Mudanca",
           "RelatorioDaPonte", "PROCEDENCIA", "SUFIXO_DO_DIARIO"]
