"""Adapters dos resultados existentes para o documento editorial.

O adapter da `PaginaExtraida` (o leitor medido, `core.livro`) é o que enche
a fila de revisão: cada linha impressa vira uma `Evidence` com as **duas
leituras** — a âncora da cadeia própria e a linha do motor de prosa —, a
caixa dela na página e os motivos de suspeita que `core.editorial_suspeitas`
tirou do registro de roteamento. O bloco que tem linha suspeita entra na
fila com esses motivos; o que não tem, não entra. Antes disto todo bloco
saía `automatic` a 1,0 e a fila de um livro inteiro era vazia.
"""

from __future__ import annotations

import base64
import re
import struct
from typing import Any, Iterable, Mapping, Sequence

from core import lado_a_jogar as lado_jogar
from core.log import logger
from core.editorial_model import (
    Decision,
    EditorialBlock,
    EditorialDocument,
    EditorialPage,
    Evidence,
    Hypothesis,
    SourceRef,
)
from core.editorial_suspeitas import (
    Motivo,
    confianca_da_linha,
    descrever,
    motivos_da_linha,
    nome_do_motor,
)

_RE_CELULA = re.compile(r"^t(\d+)c(\d+)l(\d+)$")


log = logger(__name__)


#: De onde a `Figura` diz que o lado veio → como o IR diz. O que não está aqui é convenção
#: (`assumed`). A volta é `_ORIGEM_DO_LADO`.
_ORIGEM_NO_IR = {"legenda": "legend", "legalidade": "legalidade", "lance": "lance",
                 "usuario": "manual"}


#: Os tipos de bloco de texto que são papel, e não prosa (`Paragrafo.papel`).
PAPEIS_DO_PARAGRAFO = frozenset({"header", "footer", "caption"})


def _kind(region_type: str) -> str:
    return {
        "body": "paragraph", "quote": "paragraph", "heading": "heading",
        "caption": "caption", "notation": "chess_sequence",
        "chess_sequence": "chess_sequence", "paragraph": "paragraph",
        "prose": "paragraph", "diagram": "diagram",
        "table": "table", "header": "header", "footer": "footer",
    }.get(str(region_type), "unknown")


def _kind_da_figura(origem: str) -> str:
    """
    O tipo de bloco de uma `livro.Figura`, pela origem dela.

    Três das quatro origens **não** são um tabuleiro: a `faixa` é o cabeçalho
    impresso acima do diagrama (legenda), a `pagina` é a página inteira que
    virou imagem, e só `render` e `recorte` são o diagrama. Mandar as quatro
    como ``diagram`` punha `data-fen` num cabeçalho e fazia o editor procurar
    posição onde não há (item 4 da revisão de 2026-09-18).
    """
    return {"faixa": "caption", "pagina": "figure"}.get(str(origem), "diagram")


def _source_ref(document_id: str, page_index: int, *, bbox=None,
                metadata: Mapping[str, Any] | None = None,
                source_kind: str = "derived") -> SourceRef:
    metadata = metadata or {}
    source = metadata.get("source_ref")
    if isinstance(source, Mapping):
        base = SourceRef.from_dict({
            "document_id": source.get("document_id", document_id),
            "page_index": source.get("page_index", page_index),
            "bbox": source.get("bbox", bbox),
            "image_hash": source.get("image_hash", metadata.get("image_hash", "")),
            "source_kind": source.get("source_kind", source_kind),
        })
        return base
    return SourceRef(
        document_id=document_id,
        page_index=page_index,
        bbox=bbox,
        image_hash=str(metadata.get("image_hash", "")),
        source_kind=str(metadata.get("source_kind", source_kind)),
    )


def page_result_para_pagina(page, *, document_id: str | None = None,
                            page_index: int | None = None) -> EditorialPage:
    """Converte um ``PageResult`` sem importar engines ou a UI."""
    metadata = dict(getattr(page, "metadata", {}) or {})
    documento = str(document_id or metadata.get("document_id", "document"))
    indice = int(page_index if page_index is not None else metadata.get("page_index", 0))
    pagina_ref = _source_ref(documento, indice, metadata=metadata)
    evidence: list[Evidence] = []
    blocks: list[EditorialBlock] = []
    for order, region in enumerate(getattr(page, "regions", []) or []):
        region_ref = _source_ref(documento, indice, bbox=region.bbox, metadata=metadata)
        evidence_id = f"evidence-{page.page_id}-{region.id}"
        texto = str(region.text or "")
        region_metadata = dict(getattr(region, "metadata", {}) or {})
        diagram = region_metadata.get("diagram")
        if region.type == "diagram" and isinstance(diagram, Mapping):
            value = diagram
        elif region.type == "table":
            value = {"rows": [list(row) for row in
                              region_metadata.get("rows", ()) or ()]}
        else:
            value = texto
        review_status = str(region_metadata.get("review_status", "automatic"))
        region_warnings = list(getattr(region, "warnings", []) or [])
        requires_review = (review_status in {"review_required", "unresolved"}
                           or bool(region_metadata.get("review_required")))
        decision_status = ("unresolved" if requires_review
                           else "reviewed" if review_status == "reviewed" else "automatic")
        evidencia = Evidence(
            id=evidence_id, ref=region_ref, observed_text=texto,
            engine=str(metadata.get("engine", "")),
            model_version=str(metadata.get("model_version", "")),
            confidence=float(region.confidence),
            preprocessing=str(metadata.get("preprocessing", "original")),
            metadata={"region_type": region.type, "region_id": region.id,
                      **region_metadata},
        )
        evidence.append(evidencia)
        blocks.append(EditorialBlock(
            id=f"block-{page.page_id}-{region.id}", kind=_kind(region.type), order=order,
            source_refs=[region_ref],
            decision=Decision(
                value=value, evidence_ids=[evidence_id],
                status=decision_status if texto or diagram else "unresolved",
                reason_codes=(list(diagram.get("reason_codes", []))
                              if isinstance(diagram, Mapping) else ["page_result_region"]),
                original_value=(diagram.get("original_fen")
                                if isinstance(diagram, Mapping) else None),
            ),
            children=list(region.line_ids),
            warnings=region_warnings,
            metadata={"region_type": region.type, "region_order": region.order,
                      **region_metadata,
                      **({"review_required": True} if requires_review else {})},
        ))
    if not blocks:
        texto = str(getattr(page, "text", "") or "")
        if not texto:
            texto = "\n".join(str(line.text) for line in getattr(page, "lines", [])
                                 if getattr(line, "text", ""))
        if texto:
            evidence_id = f"evidence-{page.page_id}-text"
            evidence.append(Evidence(
                evidence_id, pagina_ref, observed_text=texto,
                engine=str(metadata.get("engine", "")), confidence=float(getattr(page, "confidence", 0.0)),
            ))
            blocks.append(EditorialBlock(
                id=f"block-{page.page_id}-text", kind="paragraph", order=0,
                source_refs=[pagina_ref],
                decision=Decision(texto, [evidence_id], "automatic", ["page_result_text"]),
            ))
    return EditorialPage(
        page_id=str(page.page_id), page_index=indice, source_refs=[pagina_ref],
        blocks=blocks, evidence=evidence,
        observations={
            "page_result": page.to_dict(),
            # These are pipeline decisions, not presentation metadata. Keep
            # them at page level so inspection and review can reach the same
            # routing/layout record after the PageResult adapter runs.
            **{chave: metadata[chave] for chave in
               ("layout", "routing", "source_kind", "dpi", "text_layer")
               if chave in metadata},
        },
        warnings=list(getattr(page, "warnings", []) or []), metadata=metadata,
    )


def page_result_para_documento(page, *, document_id: str | None = None,
                               title: str = "", language: str = "und",
                               pipeline_version: str = "") -> EditorialDocument:
    metadata = dict(getattr(page, "metadata", {}) or {})
    documento_id = str(document_id or metadata.get("document_id", "document"))
    documento = EditorialDocument(
        document_id=documento_id, title=title or str(metadata.get("title", "")),
        language=language if language != "und" else str(metadata.get("language", "und")),
        pages=[page_result_para_pagina(page, document_id=documento_id)],
        pipeline_version=pipeline_version or str(metadata.get("pipeline_version", "")),
        source_sha256=str(metadata.get("source_sha256", "")),
        model_manifest=str(metadata.get("model_manifest", "")),
    )
    documento.validate()
    return documento


def _caixa(valor) -> tuple[int, int, int, int] | None:
    """Uma caixa `(x1, y1, x2, y2)` válida, ou `None`."""
    if not valor or len(valor) != 4:
        return None
    x1, y1, x2, y2 = (int(round(float(v))) for v in valor)
    if x2 <= x1 or y2 <= y1:
        return None
    return x1, y1, x2, y2


def _evidencia_da_linha(registro: Mapping[str, Any], *, evidence_id: str,
                        document_id: str, indice: int,
                        fallback: SourceRef) -> tuple[Evidence, list[Motivo]]:
    """Uma linha lida vira `Evidence`: o texto final como observação, a
    âncora e a linha do motor como hipóteses, a caixa da linha como origem,
    e os motivos de suspeita nos diagnósticos — em frase — e no metadata —
    em código."""
    motivos = motivos_da_linha(registro)
    caixa = _caixa(registro.get("caixa"))
    ref = (_source_ref(document_id, indice, source_kind="legacy", bbox=caixa)
           if caixa else fallback)
    ancora = str(registro.get("ancora") or "")
    linha_ocr = str(registro.get("linha_ocr") or "")
    descartados = int(registro.get("descartados") or 0)
    hipoteses = []
    if ancora.strip():
        hipoteses.append(Hypothesis(
            id=f"{evidence_id}-ancora", text=ancora, source="glyph_chain",
            confidence=max(0.1, min(1.0, 1.0 - 0.1 * descartados)), bbox=caixa,
            metadata={"papel": "âncora da cadeia própria"}))
    if linha_ocr.strip():
        hipoteses.append(Hypothesis(
            id=f"{evidence_id}-motor", text=linha_ocr, source="line_engine",
            confidence=max(0.0, min(1.0, float(registro.get("confianca_ocr") or 0.0))),
            bbox=caixa, metadata={"papel": "linha do motor de prosa"}))
    # O que cada motor do consenso leu (PD-38), para o revisor escolher: o que diz o mesmo que a
    # linha ou que outra hipótese não acrescenta nada.
    ditas = {str(registro.get("texto") or "").strip(), *(h.text.strip() for h in hipoteses)}
    for lida in (registro.get("ensemble") or {}).get("hypotheses") or ():
        texto_do_motor = str(lida.get("text") or "").strip()
        if not texto_do_motor or texto_do_motor in ditas:
            continue
        ditas.add(texto_do_motor)
        motor = str(lida.get("source") or "motor")
        hipoteses.append(Hypothesis(
            id=f"{evidence_id}-{motor}", text=texto_do_motor, source=motor,
            confidence=max(0.0, min(1.0, float(lida.get("confidence") or 0.0))),
            bbox=caixa, metadata={"papel": f"leitura do {nome_do_motor(motor)}"}))
    metadata = {chave: registro.get(chave) for chave in
                ("linha", "celula", "dominio", "primario", "motivo", "fonte",
                 "semelhanca", "confianca_ocr", "descartados", "fragmento",
                 "ensemble")
                if chave in registro}
    metadata["caixa"] = list(caixa) if caixa else None
    metadata["motivos"] = [m.codigo for m in motivos]
    return Evidence(
        id=evidence_id, ref=ref, observed_text=str(registro.get("texto") or ""),
        alternatives=hipoteses, engine="livro.extrair",
        confidence=confianca_da_linha(registro, motivos),
        diagnostics=[m.frase for m in motivos], metadata=metadata,
    ), motivos


def _celula(registro: Mapping[str, Any]) -> tuple[int, int, int] | None:
    achado = _RE_CELULA.match(str(registro.get("celula") or ""))
    return tuple(int(v) for v in achado.groups()) if achado else None


def _bloco_suspeito(reason_codes: list[str], motivos: Sequence[Motivo],
                    metadata: dict[str, Any]) -> None:
    """Põe no bloco o que a fila lê: os códigos na decisão, as frases e a
    marca de revisão no metadata. Sem motivo, nada muda — o bloco continua
    `automatic` e fora da fila."""
    if not motivos:
        return
    for motivo in motivos:
        if motivo.codigo not in reason_codes:
            reason_codes.append(motivo.codigo)
    frases = metadata.setdefault("motivos", [])
    for motivo in motivos:
        if motivo.frase not in frases:
            frases.append(motivo.frase)
    metadata["review_required"] = True


def id_do_bloco(numero: int, ordem: int, *, document_id: str = "document") -> str:
    """O id do bloco do IR que o bloco `ordem` da página `numero` (base 0) vira no adapter.

    O motor de estrutura roda antes do adapter, quando o id ainda não existe: os itens dele levam a
    chave `(numero, ordem)`, e é esta função que a converte (ME-04b, §4.2 da spec do motor)."""
    return f"block-{document_id}-p{int(numero) + 1:04d}-b{int(ordem):04d}"


def pagina_extraida_para_pagina(pagina, *, document_id: str = "document") -> EditorialPage:
    """Converte uma ``PaginaExtraida`` sem alterar o objeto histórico.

    Cada parágrafo traz, além da evidência do bloco inteiro, **uma evidência
    por linha impressa** (`Paragrafo.registros` → `PaginaExtraida.roteamento`),
    com a âncora, a linha do motor, a caixa da linha e os motivos de suspeita;
    a tabela faz o mesmo por célula. O bloco com linha suspeita sai marcado
    (`review_required`, códigos na decisão, frases em `metadata["motivos"]`),
    e é o que `build_review_queue` põe na fila.
    """
    indice = int(pagina.numero)
    page_id = f"{document_id}-p{indice + 1:04d}"
    # A página lida da camada do PDF (F110) não é leitura do modelo: a
    # procedência dela é o texto do arquivo, e é isso que a evidência diz.
    leitura = str(getattr(pagina, "leitura", "imagem") or "imagem")
    procedencia = "pdf_text" if leitura == "camada" else "legacy"
    pagina_ref = _source_ref(document_id, indice, source_kind=procedencia)
    largura = int(getattr(pagina, "largura", 0) or 0)
    altura = int(getattr(pagina, "altura", 0) or 0)
    roteamento = list(getattr(pagina, "roteamento", []) or [])
    motor_indisponivel = str(getattr(pagina, "motor_indisponivel", "") or "")
    # A página cuja leitura levantou (RG-14): o que ela tem — a imagem no lugar do
    # texto — vai inteiro para a fila, com o motivo.
    falha = str(getattr(pagina, "falha", "") or "")
    evidence: list[Evidence] = []
    blocks: list[EditorialBlock] = []
    for order, legado in enumerate(pagina.blocos):
        tipo = type(legado).__name__
        evidence_id = f"evidence-{page_id}-b{order:04d}"
        bloco_ref = pagina_ref
        registros: list[int] = []
        motivos: list[Motivo] = []
        status = "automatic"
        reason_codes = ["legacy_adapter"]
        if tipo == "Paragrafo":
            texto = str(legado.texto)
            papel = str(getattr(legado, "papel", "") or "")
            kind = ("heading" if legado.titulo
                    else papel if papel in PAPEIS_DO_PARAGRAFO else "paragraph")
            value: Any = texto
            style = {
                "heading_level": legado.nivel if legado.titulo else None,
                "bold_spans": [list(item) for item in legado.negrito],
            }
            # O itálico (PD-06) só entra quando há: o IR de quem não o tem
            # continua byte a byte o de antes.
            if getattr(legado, "italico", None):
                style["italic_spans"] = [list(item) for item in legado.italico]
            # A junção entre páginas (M-19) também só quando há.
            if getattr(legado, "juncoes", None):
                style["junctions"] = [list(item) for item in legado.juncoes]
            # A tipografia da camada (ME-06, M-14) também: é o sinal de função da M-15, e sem ela o
            # documento reaberto o perderia.
            tipografia = tipografia_do_paragrafo(legado)
            if tipografia:
                style["typography"] = tipografia
            metadata = {"legacy_type": tipo, "top": legado.topo, "bottom": legado.pe,
                        # As linhas impressas de que este parágrafo saiu: o
                        # começo de cada uma no texto e o registro de
                        # roteamento dela. É o que a volta
                        # (`pagina_editorial_para_extraida`) repõe, e sem isso
                        # o parágrafo que ia e voltava perdia de que linhas
                        # tinha saído — e com elas a fila de revisão.
                        "line_starts": [int(i) for i in getattr(legado, "inicios", []) or []],
                        "routing_rows": [int(i) for i in getattr(legado, "registros", []) or []]}
            # A caixa do parágrafo, em pixels da imagem lida: a faixa vertical
            # que `topo`/`pe` delimitam, na largura da página. É o que deixa o
            # PDF pesquisável pôr a camada invisível na altura certa — sem
            # caixa, todo bloco caía no mesmo canto da página.
            if (legado.topo is not None and legado.pe is not None
                    and largura > 0 and legado.pe > legado.topo):
                bloco_ref = _source_ref(
                    document_id, indice, source_kind=procedencia,
                    bbox=(0, int(legado.topo), largura, int(legado.pe)))
            registros = [i for i in getattr(legado, "registros", []) or []
                         if 0 <= int(i) < len(roteamento)]
            if motor_indisponivel and any(
                    str(roteamento[i].get("dominio")) in ("prose", "mixed")
                    for i in registros):
                motivos.append(Motivo("motor_indisponivel",
                                      descrever("motor_indisponivel")))
        elif tipo == "Figura":
            value = {
                # `""`, e não `None`: quem lê o IR escreve `data-fen` com o que
                # achar aqui, e um `None` virava a string "None" no arquivo
                # exportado. A volta devolve o `None` ao recorte.
                "fen": legado.fen or "",
                "origin": legado.origem,
                "warning": legado.aviso,
                "width": legado.largura,
                "height": legado.altura,
                "orientation": legado.orientacao,
                "lines": legado.linhas,
                "font": legado.fonte,
                "coordinates": legado.coordenadas,
                "framed_lines": legado.linhas_emolduradas,
                # A largura da figura **medida em casas** (F97): é o que faz o
                # corpo em pontos valer para a imagem, e sem ela o diagrama que
                # ia e voltava saía noutro tamanho no mesmo livro.
                "squares_wide": legado.casas_de_largura,
                "png_base64": base64.b64encode(legado.png).decode("ascii"),
                # De quem é a vez, e se isso foi lido ou assumido (item 3 da
                # revisão de 2026-09-18). Sem os dois campos, o `w` do FEN
                # chega na exportação sem nada que o distinga de uma leitura.
                # O lado **lido** manda sobre o campo do FEN: é ele que a volta
                # repõe, e o FEN de um recorte nem sempre existe.
                "side_to_move": (legado.lado_a_jogar
                                 or lado_jogar.do_fen(legado.fen or "") or "w"),
                "side_to_move_source": _ORIGEM_NO_IR.get(legado.lado_origem, "assumed"),
                # As casas que o livro marcou (F110): sem elas, o diagrama que
                # ia e voltava perdia o `x` das casas-chave no redesenho.
                "marks": [str(casa) for casa in getattr(legado, "marcas", None) or []],
            }
            # A leitura candidata (ME-05a, M-57) só entra quando há: o IR do motor desligado
            # continua byte a byte o de antes.
            if getattr(legado, "leitura_candidata", None) is not None:
                value["candidate"] = legado.leitura_candidata.para_dict()
            kind = _kind_da_figura(legado.origem)
            texto = legado.fen or ""
            style = {}
            metadata = {"legacy_type": tipo}
            if legado.lado_origem == "legalidade":
                reason_codes.append("side_to_move_legalidade")
                metadata["review_required"] = True
            caixa = _caixa(getattr(legado, "caixa", None))
            if caixa:
                value["bbox"] = list(caixa)
                bloco_ref = _source_ref(document_id, indice, source_kind=procedencia,
                                        bbox=caixa)
            # O diagrama que o porteiro recusou saiu como recorte, e o aviso
            # diz por quê: não é uma posição lida, e a fila tem de mostrá-lo.
            # O recorte pedido (`diagramas="recorte"`, sem aviso) é escolha do
            # usuário, e não dúvida.
            if legado.origem == "recorte" and legado.aviso:
                status = "unresolved"
                motivos.append(Motivo("diagram_uncertain",
                                      f"{descrever('diagram_uncertain')}: {legado.aviso}"))
        elif tipo == "Tabela":
            value = {"rows": [list(row) for row in legado.linhas]}
            kind = "table"
            # A quebra dentro da célula (PD-03) fica no `value`; a evidência
            # é texto corrido, uma linha por fila, como era.
            texto = "\n".join(" ".join(c.replace("\n", " ") for c in row)
                              for row in legado.linhas)
            style = {}
            metadata = {"legacy_type": tipo, "rows": len(legado.linhas)}
            registros = [i for i, r in enumerate(roteamento) if _celula(r)]
        else:
            value = str(legado)
            texto = value
            kind = "unknown"
            style = {}
            metadata = {"legacy_type": tipo}
        if falha:
            status = "unresolved"
            motivos.append(Motivo("page_failed", f"{descrever('page_failed')}: {falha}"))
        # A evidência do bloco inteiro: 1,0 no que o leitor decidiu, 0 no
        # diagrama que o porteiro recusou — a confiança é o que ordena a
        # fila, e o recorte sem posição tem de vir antes de qualquer linha.
        evidence.append(Evidence(
            evidence_id, bloco_ref, observed_text=texto,
            confidence=0.0 if status == "unresolved" else 1.0,
            engine=procedencia, metadata=dict(metadata),
        ))
        evidence_ids = [evidence_id]
        linhas: list[dict[str, Any]] = []
        for k, i in enumerate(registros):
            registro = roteamento[i]
            item, motivos_da_linha_i = _evidencia_da_linha(
                registro, evidence_id=f"{evidence_id}-l{k:03d}",
                document_id=document_id, indice=indice, fallback=bloco_ref)
            evidence.append(item)
            evidence_ids.append(item.id)
            motivos.extend(motivos_da_linha_i)
            celula = _celula(registro)
            linhas.append({"evidence_id": item.id, "registro": i,
                           "texto": item.observed_text,
                           "celula": list(celula) if celula else None})
        if linhas:
            metadata["linhas"] = linhas
        _bloco_suspeito(reason_codes, motivos, metadata)
        blocks.append(EditorialBlock(
            id=id_do_bloco(indice, order, document_id=document_id), kind=kind, order=order,
            source_refs=[bloco_ref],
            decision=Decision(value, evidence_ids, status, reason_codes),
            style=style, metadata=metadata,
        ))
    observations = {
        "legacy_page": {
            "numero": pagina.numero, "caracteres": pagina.caracteres,
            "descartados_por_confianca": pagina.descartados_por_confianca,
            "respingos_descartados": pagina.respingos_descartados,
            "diagramas": pagina.diagramas, "diagramas_desenhados": pagina.diagramas_desenhados,
            "pagina_de_imagem": pagina.pagina_de_imagem, "colunas": pagina.colunas,
            "reparos": pagina.reparos, "cortes": pagina.cortes, "altura": pagina.altura,
            "largura": largura, "dpi": int(getattr(pagina, "dpi", 0) or 0),
            "cabecalhos": list(pagina.cabecalhos), "roteamento": roteamento,
            "motor_indisponivel": motor_indisponivel,
            "leitura": leitura,
        }
    }
    if falha:                  # só quando há: o IR das outras páginas continua o de antes
        observations["legacy_page"]["falha"] = falha
    # `image_width`/`dpi` no metadata da página é o que o PDF pesquisável lê
    # para converter as caixas (pixels) em pontos; `warnings` é o que a fila
    # de revisão lê — a página em que o motor de prosa faltou é suspeita
    # inteira, e o aviso diz por quê.
    metadata_pagina: dict[str, Any] = {}
    if largura > 0:
        metadata_pagina["image_width"] = largura
    if altura > 0:
        metadata_pagina["image_height"] = altura
    if getattr(pagina, "dpi", 0):
        metadata_pagina["dpi"] = int(pagina.dpi)
    warnings = ([f"motor de prosa indisponível: {motor_indisponivel}"]
                if motor_indisponivel else [])
    if falha:
        warnings.append(f"a página não pôde ser lida: {falha}")
    return EditorialPage(
        page_id=page_id, page_index=indice, source_refs=[pagina_ref], blocks=blocks,
        evidence=evidence, observations=observations, warnings=warnings,
        metadata=metadata_pagina,
    )


def paginas_extraidas_para_documento(paginas: Iterable[Any], *,
                                     document_id: str = "document",
                                     title: str = "", language: str = "und",
                                     pipeline_version: str = "legacy") -> EditorialDocument:
    documento = EditorialDocument(
        document_id=document_id, title=title, language=language,
        pages=[pagina_extraida_para_pagina(pagina, document_id=document_id)
               for pagina in paginas], pipeline_version=pipeline_version,
    )
    documento.validate()
    return documento


def pagina_extraida_para_documento(pagina, *, document_id: str = "document",
                                   title: str = "", language: str = "und") -> EditorialDocument:
    return paginas_extraidas_para_documento(
        [pagina], document_id=document_id, title=title, language=language)


# ----------------------------------------------------------------------
# A volta: IR → `PaginaExtraida`
# ----------------------------------------------------------------------
#
# A ida existe desde a Fase 1; a volta, não, e a falta dela custava caro: o
# documento revisado só sabia virar arquivo pelos escritores do IR, e os dois
# que embutem fonte de símbolos e redesenham diagrama — `exportar.para_epub` e
# `para_docx` — pedem `PaginaExtraida`. Quem quisesse os dois mundos guardava a
# lista de páginas ao lado do IR (`ExtratorDeLivro.ultimas_paginas`) e rezava
# para as duas não divergirem.
#
# O que a volta promete é o que o item 4 da revisão de 2026-09-18 pede: o
# round-trip `PaginaExtraida → IR → PaginaExtraida` devolve blocos iguais, e o
# EPUB escrito dos dois sai byte a byte igual. O que ela **não** repõe são
# `Paragrafo.pesos` e `Paragrafo.lacunas` — as medidas por caractere que
# `partir_coladas` e `negrito.marcar` consomem **dentro** de `livro.extrair`,
# antes de existir IR. Repô-las seria gravar dois floats por caractere de livro
# num JSON para ninguém os ler; `editorial_legacy._bloco_revisado` já as
# descarta pela mesma razão quando o texto muda.


#: De onde o IR diz que o lado veio → o que a `Figura` chama disso. O que não
#: está aqui é convenção, e volta sem lado (DEC-06).
_ORIGEM_DO_LADO = {"legend": "legenda", "legenda": "legenda", "legalidade": "legalidade",
                   "lance": "lance",
                   "manual": "usuario", "explicit": "usuario", "usuario": "usuario",
                   "explícito": "usuario"}


def _dimensoes_do_png(png: bytes) -> tuple[int, int]:
    """`(largura, altura)` do cabeçalho IHDR — os bytes 16 a 24 de todo PNG."""
    if len(png) < 24 or png[:8] != b"\x89PNG\r\n\x1a\n":
        return 0, 0
    largura, altura = struct.unpack(">II", png[16:24])
    return int(largura), int(altura)


def _figura_do_valor(valor: Mapping[str, Any], block: EditorialBlock | None = None) -> Any:
    """Uma `livro.Figura` de volta do IR, com tudo que o escritor lê dela.

    O diagrama que chega **sem desenho** — o da Fase 4, que guarda a posição e
    o hash do recorte, não os pixels — volta desenhado do FEN
    (`editorial_export.imagem_do_diagrama`, PD-21): o escritor de produção
    escreve a figura, e nenhum diagrama sai sem imagem (§4.6). Sai `origem`
    `render`, e `aplicar_revisao` o redesenha depois no tamanho e na fonte do
    livro. Sem posição nem imagem não há figura a devolver: `None`.
    """
    from core import livro
    from core.pagina import LeituraCandidata

    png = b""
    codificado = valor.get("png_base64")
    if codificado:
        try:
            png = base64.b64decode(str(codificado), validate=True)
        except (ValueError, TypeError):
            png = b""
    largura, altura = int(valor.get("width") or 0), int(valor.get("height") or 0)
    origem = str(valor.get("origin") or "recorte")
    casas = (float(valor["squares_wide"])
             if valor.get("squares_wide") is not None else None)
    if not png and block is not None:
        from core.editorial_export import LADO_DO_DIAGRAMA_PX, imagem_do_diagrama
        from core.render_diagrama import lado_efetivo

        codificado, de_onde = imagem_do_diagrama(block)
        if de_onde == "nenhuma":
            log.info("bloco %s sem imagem nem posição: fica fora das páginas de volta",
                     block.id)
            return None
        png = base64.b64decode(codificado)
        largura, altura = _dimensoes_do_png(png)
        origem = "render"
        casas = largura * 8.0 / lado_efetivo(LADO_DO_DIAGRAMA_PX)
    lado = str(valor.get("side_to_move") or "")
    lado_origem = _ORIGEM_DO_LADO.get(str(valor.get("side_to_move_source") or ""), "convencao")
    fen = str(valor.get("fen") or "")
    if block is not None:
        from core.editorial_export import fen_do_bloco, lado_revisado
        do_revisor = lado_revisado(block)
        if do_revisor:
            fen, lado, lado_origem = fen_do_bloco(block), do_revisor, "usuario"
    caixa = _caixa(valor.get("bbox"))
    return livro.Figura(
        png=png, largura=largura, altura=altura,
        fen=fen or None,
        origem=origem,
        aviso=str(valor.get("warning") or "") or None,
        linhas=list(valor.get("lines") or []) or None,
        fonte=str(valor.get("font") or "") or None,
        coordenadas=bool(valor.get("coordinates")),
        orientacao=str(valor.get("orientation") or "branca"),
        casas_de_largura=casas,
        linhas_emolduradas=bool(valor.get("framed_lines")),
        caixa=caixa,
        # O lado só volta como leitura quando foi lido: o que o adapter
        # declarou convenção não pode voltar afirmado (DEC-06).
        lado_a_jogar=(lado if lado in ("w", "b") and lado_origem != "convencao"
                      else None),
        lado_origem=lado_origem,
        marcas=[str(casa) for casa in valor.get("marks") or []],
        # Sem isto o documento reaberto perdia a candidata (M-57).
        leitura_candidata=(LeituraCandidata.de_dict(valor["candidate"])
                           if isinstance(valor.get("candidate"), Mapping) else None),
    )


def _bloco_de_volta(block: EditorialBlock, *, estado_da_revisao: bool = False) -> Any:
    """O bloco legado que este bloco do IR era — ou `None` quando não há o que
    devolver (a figura sem imagem nem posição).

    A figura é reconhecida pelo `legacy_type` da ida ou, num IR que não veio do
    leitor, pelo `kind` (`diagram`, `figure`, `caption`) e pelo `png_base64` do
    valor. Com `estado_da_revisao`, o diagrama volta sabendo se ainda espera
    olho humano (`Figura.revisao_pendente`, PD-21).
    """
    from core import livro

    valor = block.decision.value
    tipo = str(block.metadata.get("legacy_type") or "")
    e_figura = tipo == "Figura" or (
        isinstance(valor, Mapping) and not tipo
        and ("png_base64" in valor or block.kind in ("diagram", "figure", "caption")))
    if e_figura:
        figura = _figura_do_valor(valor if isinstance(valor, Mapping) else {}, block)
        if figura is not None and estado_da_revisao and block.kind == "diagram":
            from core.editorial_export import revisao_pendente
            figura.revisao_pendente = revisao_pendente(block)
        return figura
    if tipo == "Tabela" or (not tipo and block.kind == "table"):
        filas = (valor.get("rows") if isinstance(valor, Mapping) else None) or []
        return livro.Tabela([[str(celula) for celula in fila] for fila in filas])
    texto = valor if isinstance(valor, str) else _texto_do_valor(valor)
    estilo = block.style or {}
    nivel = estilo.get("heading_level")
    return livro.Paragrafo(
        texto=texto,
        titulo=block.kind == "heading",
        nivel=int(nivel) if nivel else 2,
        negrito=[(int(a), int(b)) for a, b in estilo.get("bold_spans") or []],
        italico=[(int(a), int(b)) for a, b in estilo.get("italic_spans") or []],
        topo=_inteiro_ou_nada(block.metadata.get("top")),
        pe=_inteiro_ou_nada(block.metadata.get("bottom")),
        inicios=[int(i) for i in block.metadata.get("line_starts") or []],
        registros=[int(i) for i in block.metadata.get("routing_rows") or []],
        # O cabeçalho voltava parágrafo comum, e entrava no corpo do livro (RG-17, R-36).
        papel=block.kind if block.kind in PAPEIS_DO_PARAGRAFO else "",
        juncoes=[(int(d), int(n), int(c)) for d, n, c in estilo.get("junctions") or []],
        **_tipografia_de_volta(estilo.get("typography")),
    )


def tipografia_do_paragrafo(paragrafo: Any) -> dict:
    """O `style["typography"]` de um parágrafo do leitor (ME-06 do motor de estrutura, M-14): o
    corpo, o recuo e a fonte que a camada leu; vazio quando ela não leu nenhum (o OCR, a legenda, o
    parágrafo montado à mão), e então o IR não leva a chave."""
    saida: dict = {}
    corpo, recuo = getattr(paragrafo, "corpo", None), getattr(paragrafo, "recuo", None)
    if corpo is not None:
        saida["size"] = float(corpo)
    if recuo is not None:
        saida["indent"] = float(recuo)
    if getattr(paragrafo, "fonte", ""):
        saida["font"] = str(paragrafo.fonte)
    return saida


def _tipografia_de_volta(tipografia: Any) -> dict:
    """Os campos do `Paragrafo` a partir do `style["typography"]`; nada quando o IR não o tem."""
    if not isinstance(tipografia, Mapping):
        return {}
    corpo, recuo = tipografia.get("size"), tipografia.get("indent")
    return {"corpo": None if corpo is None else float(corpo), "recuo": None if recuo is None else float(recuo),
            "fonte": str(tipografia.get("font") or "")}


def _inteiro_ou_nada(valor: Any) -> int | None:
    return None if valor is None else int(valor)


def _texto_do_valor(valor: Any) -> str:
    if isinstance(valor, Mapping):
        for chave in ("text", "fen"):
            if valor.get(chave):
                return str(valor[chave])
        return ""
    return "" if valor is None else str(valor)


def blocos_de_volta(page: EditorialPage, *, incluir_rejeitados: bool = False,
                    estado_da_revisao: bool = False) -> list[tuple[EditorialBlock, Any]]:
    """`(bloco do IR, bloco legado)` na ordem da página — o legado é `None` quando
    não há o que devolver (a figura sem imagem nem posição).

    É o que `editorial_legacy.aplicar_revisao` percorre para saber **de que
    bloco** cada figura veio (PD-21): o diagrama cujo FEN a revisão trocou é
    redesenhado, e o que ninguém tocou fica com o desenho que tinha.
    """
    return [(block, _bloco_de_volta(block, estado_da_revisao=estado_da_revisao))
            for block in sorted(page.blocks, key=lambda item: item.order)
            if incluir_rejeitados or block.decision.status != "rejected"]


def montar_pagina_extraida(page: EditorialPage, blocos: Sequence[Any]) -> Any:
    """A `PaginaExtraida` remontada de `observations["legacy_page"]` — o que a
    ida guardou inteiro — com estes blocos dentro."""
    from core import livro

    legado = dict(page.observations.get("legacy_page") or {})
    pagina = livro.PaginaExtraida(
        numero=int(legado.get("numero", page.page_index)), blocos=list(blocos))
    for campo in ("caracteres", "descartados_por_confianca",
                  "respingos_descartados", "diagramas", "diagramas_desenhados",
                  "colunas", "reparos", "cortes", "altura", "largura", "dpi"):
        if legado.get(campo) is not None:
            setattr(pagina, campo, int(legado[campo]))
    pagina.pagina_de_imagem = bool(legado.get("pagina_de_imagem", False))
    pagina.cabecalhos = [str(item) for item in legado.get("cabecalhos") or []]
    pagina.roteamento = [dict(item) for item in legado.get("roteamento") or []]
    pagina.motor_indisponivel = str(legado.get("motor_indisponivel") or "")
    pagina.leitura = str(legado.get("leitura") or "imagem")
    pagina.falha = str(legado.get("falha") or "")
    if not pagina.largura:
        pagina.largura = int(page.metadata.get("image_width") or 0)
    if not pagina.altura:
        pagina.altura = int(page.metadata.get("image_height") or 0)
    if not pagina.dpi:
        pagina.dpi = int(page.metadata.get("dpi") or 0)
    return pagina


def pagina_editorial_para_extraida(page: EditorialPage, *,
                                   incluir_rejeitados: bool = False,
                                   estado_da_revisao: bool = False) -> Any:
    """A `PaginaExtraida` de volta de uma `EditorialPage`.

    A página histórica é remontada de `observations["legacy_page"]` — o que a
    ida guardou inteiro — e os blocos, de `metadata["legacy_type"]`; um IR que
    não veio do leitor medido (a Fase 4, um JSON de fora) também volta, pelo
    `kind` e pelo formato do valor, e aí só se recupera o que ele tinha — o
    diagrama sem desenho volta desenhado do FEN (PD-21).

    O bloco **rejeitado na revisão fica de fora** por padrão: é o que
    `aplicar_revisao` faz, e é o que quem exporta o documento revisado espera.

    `estado_da_revisao` carimba em cada diagrama se ele ainda espera revisão
    (`Figura.revisao_pendente`, do estado do bloco — PD-21): é o que o escritor
    de produção põe no `alt` e na legenda. Desligado por padrão, para a volta
    continuar sendo o inverso exato da ida (o round-trip igual do item 4).
    """
    return montar_pagina_extraida(page, [
        bloco for _block, bloco in blocos_de_volta(
            page, incluir_rejeitados=incluir_rejeitados,
            estado_da_revisao=estado_da_revisao)
        if bloco is not None])


def documento_para_paginas_extraidas(documento: EditorialDocument, *,
                                     incluir_rejeitados: bool = False,
                                     estado_da_revisao: bool = False) -> list[Any]:
    """As páginas do documento, na ordem dele: a do `page_index`, que é a mesma em todos os
    formatos (RG-17, R-32).
    """
    return [pagina_editorial_para_extraida(page, incluir_rejeitados=incluir_rejeitados,
                                           estado_da_revisao=estado_da_revisao)
            for page in documento.pages]


# ----------------------------------------------------------------------
# A estrutura do livro no IR (ME-04c do motor de estrutura: M-18, M-39, M-81)
# ----------------------------------------------------------------------

def projecao_da_marca(marca: Any, versao: int) -> tuple[dict[str, Any], str]:
    """O que a marca de estrutura vira no IR: `metadata["estrutura"]` (com a versão das regras) e a
    projeção dela em `style["chess_role"]`, para o HTML e o `importar_ir` — saídas da mesma função,
    para as duas nunca divergirem (§4.5)."""
    estrutura = {"versao": int(versao), "funcao": marca.funcao, "profundidade": int(marca.profundidade),
                 "partida": marca.partida, "sinal": marca.sinal, "confianca": float(marca.confianca)}
    return estrutura, marca.funcao


def gravar_estrutura(paginas: Sequence[EditorialPage], estrutura: Any, chaves: Sequence[tuple[int, int]], *,
                     document_id: str) -> int:
    """Grava a marca de cada item no bloco do IR que ele é (a chave `(número, ordem)` do item, pelo
    `id_do_bloco`): `metadata["estrutura"]` e `style["chess_role"]`. O texto não muda (invariante
    22). Devolve quantos blocos ganharam marca."""
    from core.estrutura.modelo import VERSAO_DA_ESTRUTURA

    por_id = {block.id: block for page in paginas for block in page.blocks}
    gravados = 0
    for indice, marca in sorted(estrutura.marcas.items()):
        numero, ordem = chaves[indice]
        block = por_id.get(id_do_bloco(numero, ordem, document_id=document_id))
        if block is None:
            continue
        metadata, papel = projecao_da_marca(marca, VERSAO_DA_ESTRUTURA)
        block.metadata["estrutura"] = metadata
        block.style["chess_role"] = papel
        gravados += 1
    return gravados


#: A memória da `estrutura_do_documento`: poucas entradas (um documento aberto por vez, e o mesmo
#: pedido ao abrir a fila e ao exportar).
_MEMORIA_DA_ESTRUTURA: dict = {}
_ENTRADAS_DA_MEMORIA = 4


def _sha12_do_valor(valor: Any) -> str:
    import hashlib
    import json

    texto = valor if isinstance(valor, str) else json.dumps(valor, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()[:12]


def estrutura_do_documento(documento: EditorialDocument, *, modo: str = "marcar", idioma: str | None = None,
                           cancelar: Any = None) -> Any:
    """A estrutura de um documento editorial reaberto (M-81, §4.3 item 4): do IR aos itens pelos
    blocos de volta (o valor revisado, sem os rejeitados), e `estruturar` sobre a lista inteira.
    Memoizada por `(VERSAO_DA_ESTRUTURA, modo, idioma, ((block.id, sha12 do valor), ...))`: o valor
    que muda num bloco invalida a memória. Quem chama o roda num `BackgroundTask`."""
    return estrutura_e_alvos(documento, modo=modo, idioma=idioma, cancelar=cancelar)[0]


def estrutura_e_alvos(documento: EditorialDocument, *, modo: str = "marcar", idioma: str | None = None,
                      cancelar: Any = None) -> tuple[Any, list]:
    """A `estrutura_do_documento` e o alvo de cada item: `(página, bloco)` do IR de onde ele veio — o
    que a fila precisa para pôr a suspeita do motor no bloco dela (ME-08b, M-42). A mesma memória."""
    from core.estrutura import da_pagina
    from core.estrutura.modelo import VERSAO_DA_ESTRUTURA
    from core.estrutura.motor import estruturar

    idioma = idioma or documento.language or "en"
    paginas = sorted(documento.pages, key=lambda page: page.page_index)
    pares_por_pagina = [(page, blocos_de_volta(page)) for page in paginas]
    chave = (VERSAO_DA_ESTRUTURA, modo, idioma,
             tuple((block.id, _sha12_do_valor(block.decision.value))
                   for _page, pares in pares_por_pagina for block, _legado in pares))
    if chave in _MEMORIA_DA_ESTRUTURA:
        return _MEMORIA_DA_ESTRUTURA[chave]
    itens: list = []
    alvos: list = []
    for page, pares in pares_por_pagina:
        legado = page.observations.get("legacy_page") or {}
        numero = int(legado.get("numero", page.page_index))
        leitura = str(legado.get("leitura") or "imagem")
        por_ordem = {block.order: block for block, bloco in pares if bloco is not None}
        for item, (_numero, ordem) in da_pagina.itens_dos_blocos(
                numero, ((block.order, bloco) for block, bloco in pares if bloco is not None), leitura):
            itens.append(item)
            alvos.append((page, por_ordem.get(ordem)))
    estrutura = estruturar(itens, idioma=idioma, modo=modo, cancelar=cancelar)
    if len(_MEMORIA_DA_ESTRUTURA) >= _ENTRADAS_DA_MEMORIA:
        _MEMORIA_DA_ESTRUTURA.pop(next(iter(_MEMORIA_DA_ESTRUTURA)))
    _MEMORIA_DA_ESTRUTURA[chave] = (estrutura, alvos)
    return estrutura, alvos
