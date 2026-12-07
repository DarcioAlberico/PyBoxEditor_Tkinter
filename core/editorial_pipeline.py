"""A fachada da Fase 2 do OCR editorial.

O módulo concentra a complexidade de ingestão, evidência, layout, roteamento,
cancelamento e adaptação para o IR editorial. Os callers conhecem somente
``DocumentSource``, ``ProcessOptions`` e ``EditorialPipeline``; engines e
formatos de origem ficam atrás desse seam.

Quem lê depende de como ela é montada. **Em produção** — a janela,
`scripts/processar_editorial.py` e `scripts/fila_de_suspeitas.py` — ela nasce
de `core.editorial_legacy.pipeline_de_producao`, com o leitor medido de
`core/livro.py` como ``legacy_extractor``. **Sem leitor**, ela atravessa a
biblioteca de inspeção das Fases 3 e 4 (`core/biblioteca/ocr_phase3.py`,
`ocr_phase4.py` e `ocr_layout.py`): lê a camada de texto de um PDF
sem modelo nenhum e, numa página digitalizada, não lê texto — salvo com
``engine="tesseract"``, que é o Tesseract sozinho, sem a cadeia de glifos. É o
caminho do ``inspect``, dos testes das fases e da comparação de motores por
script (`docs/REVISAO_MODOS_OCR.md` §3.1 e §4.11).
"""

from __future__ import annotations

import hashlib
import json
import time
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Iterator, Mapping, Sequence

import fitz
import cv2
import numpy as np

from core.editorial_adapters import (
    gravar_estrutura,
    pagina_extraida_para_pagina,
    page_result_para_pagina,
)
# Uma só `ExportOptions` (RG-17, R-36): a daqui tinha `paginas` cruas, e a outra, revisadas.
from core.editorial_export import (
    EXPORT_FORMATS,
    EditorialExporter,
    ExportOptions,
    ExportReport,
)
from core.editorial_model import EditorialDocument, EditorialPage, ReviewEvent
from core.log import logger
from core.ocr_result import (
    LineResult,
    PageResult,
    RegionResult,
    WordResult,
)
from core.ocr_routing import OCRRouter
from core.ocr_runtime import (
    BatchProcessor,
    CancellationToken,
    Profiler,
    RuntimeConfig,
)
from core.preprocess import PreprocessConfig, preparar_adaptativo


log = logger(__name__)

# Fases 3 e 4 mudam a semântica da página: notação passa pelo fusionador e
# diagramas passam a ser regiões de xadrez com FEN e estado de revisão. O salto
# de versão invalida caches das fases anteriores.
PIPELINE_VERSION = "editorial-pipeline/v4"
SUPPORTED_SOURCE_KINDS = frozenset({"auto", "pdf", "image", "memory"})
SUPPORTED_EXPORTS = EXPORT_FORMATS


def _page_id(page_index: int) -> str:
    """O id da página da origem, um por página."""
    return f"page-{page_index:04d}"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _array_bytes(value: Any) -> bytes:
    if isinstance(value, bytes):
        return value
    if isinstance(value, np.ndarray):
        array = np.ascontiguousarray(value)
        return (str(array.dtype).encode() + repr(array.shape).encode()
                + array.tobytes())
    return repr(value).encode("utf-8")


def _raster(value: Any) -> np.ndarray | None:
    if value is None:
        return None
    if isinstance(value, np.ndarray):
        if value.size == 0:
            return None
        return value
    if isinstance(value, bytes):
        try:
            from PIL import Image
            from io import BytesIO
            return np.asarray(Image.open(BytesIO(value)).convert("RGB"))
        except (ImportError, OSError, ValueError) as error:
            raise ValueError("raster em bytes não é uma imagem válida") from error
    raise TypeError("raster deve ser ndarray, bytes ou None")


@dataclass(frozen=True)
class SourcePage:
    """Página fornecida por um adapter de memória ou teste."""

    page_index: int
    raster: Any = field(default=None, repr=False, compare=False)
    text_layer: str = ""
    text_blocks: tuple[Mapping[str, Any], ...] = ()
    dpi: int = 300
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if int(self.page_index) < 0:
            raise ValueError("page_index não pode ser negativo")
        if int(self.dpi) <= 0:
            raise ValueError("dpi deve ser positivo")
        object.__setattr__(self, "page_index", int(self.page_index))
        object.__setattr__(self, "text_layer", str(self.text_layer or ""))
        object.__setattr__(self, "text_blocks", tuple(dict(item) for item in self.text_blocks))
        object.__setattr__(self, "metadata", dict(self.metadata or {}))
        _raster(self.raster)


@dataclass(frozen=True)
class DocumentSource:
    """Origem somente leitura: PDF, imagem ou páginas já materializadas."""

    source_id: str
    path: Path | None = None
    kind: str = "auto"
    pages: tuple[SourcePage, ...] = ()
    title: str = ""
    language: str = "und"
    page_indices: tuple[int, ...] | None = None

    def __post_init__(self) -> None:
        source_id = str(self.source_id).strip()
        if not source_id:
            raise ValueError("source_id não pode ser vazio")
        kind = str(self.kind).casefold()
        if kind not in SUPPORTED_SOURCE_KINDS:
            raise ValueError(f"tipo de origem inválido: {self.kind!r}")
        caminho = Path(self.path) if self.path is not None else None
        paginas = tuple(self.pages)
        page_ids = [int(page.page_index) for page in paginas]
        if len(page_ids) != len(set(page_ids)):
            raise ValueError("DocumentSource não pode repetir page_index")
        indices = None if self.page_indices is None else tuple(int(i) for i in self.page_indices)
        if any(i < 0 for i in indices or ()):
            raise ValueError("page_indices não pode conter valores negativos")
        if caminho is None and not paginas:
            raise ValueError("DocumentSource exige path ou pages")
        if caminho is not None and paginas:
            raise ValueError("DocumentSource não mistura path e pages")
        object.__setattr__(self, "source_id", source_id)
        object.__setattr__(self, "path", caminho)
        object.__setattr__(self, "kind", kind)
        object.__setattr__(self, "pages", paginas)
        object.__setattr__(self, "title", str(self.title or ""))
        object.__setattr__(self, "language", str(self.language or "und"))
        object.__setattr__(self, "page_indices", indices)

    @classmethod
    def from_path(cls, path: str | Path, *, source_id: str | None = None,
                  kind: str = "auto", title: str = "", language: str = "und",
                  page_indices: Sequence[int] | None = None) -> "DocumentSource":
        caminho = Path(path)
        return cls(source_id or caminho.stem or "document", caminho, kind, (),
                   title, language,
                   None if page_indices is None else tuple(page_indices))

    @classmethod
    def from_pages(cls, pages: Sequence[SourcePage], *, source_id: str,
                   title: str = "", language: str = "und") -> "DocumentSource":
        return cls(source_id, None, "memory", tuple(pages), title, language)

    @property
    def sha256(self) -> str:
        """A identidade da origem — calculada **uma vez** por objeto.

        Era uma propriedade que relia e re-hasheava o arquivo inteiro a cada
        acesso, e `_evidences_pdf` a lê uma vez por página, para pôr no
        `metadata`. Medido em 2026-09-22 num PDF de 7,5 MB: oito páginas
        custavam **18 leituras integrais, 135 MB**; num livro de 300 páginas e
        100 MB seriam 600 leituras. O objeto é congelado e a origem não muda
        debaixo dele enquanto ele existe, então a conta é uma só.
        """
        guardado = getattr(self, "_sha256", None)
        if guardado is None:
            guardado = self._calcular_sha256()
            object.__setattr__(self, "_sha256", guardado)
        return guardado

    def _calcular_sha256(self) -> str:
        if self.path is not None:
            digest = hashlib.sha256()
            with self.path.open("rb") as arquivo:
                # Em pedaços, e não `read_bytes()`: o livro de 100 MB não
                # precisa caber na memória para ser identificado.
                for pedaco in iter(lambda: arquivo.read(1024 * 1024), b""):
                    digest.update(pedaco)
            return digest.hexdigest()
        digest = hashlib.sha256()
        for page in self.pages:
            digest.update(str(page.page_index).encode())
            digest.update(_array_bytes(page.raster))
            digest.update(page.text_layer.encode("utf-8"))
            digest.update(json.dumps(list(page.text_blocks), sort_keys=True,
                                     ensure_ascii=False, default=str).encode("utf-8"))
        return digest.hexdigest()

    def _indices(self, total: int) -> list[int]:
        indices = list(range(total)) if self.page_indices is None else list(self.page_indices)
        if any(index >= total for index in indices):
            raise IndexError("page_indices contém página fora da origem")
        return indices

    def evidences(self, options: "ProcessOptions") -> Iterator["PageEvidence"]:
        """As páginas da origem, **uma de cada vez**.

        Gerador desde 2026-09-22 (item 7 da revisão de 2026-09-18): a lista
        segurava o raster de **todas** as páginas ao mesmo tempo — 8 MB por
        página a 300 dpi, 2,4 GB num livro de 300 —, e quem consome processa uma
        e esquece. Com um trabalhador só, que é o padrão, agora só há um raster
        vivo por vez.

        **A validação continua adiantada**: origem sem arquivo, arquivo que não
        existe, tipo que não se lê e página que falta na origem levantam aqui, e
        não na primeira iteração — quem chama espera o erro onde chamou.
        """
        if self.pages:
            paginas = {page.page_index: page for page in self.pages}
            indices = (sorted(paginas) if self.page_indices is None
                       else list(self.page_indices))
            ausentes = [index for index in indices if index not in paginas]
            if ausentes:
                raise IndexError(f"páginas ausentes na origem: {ausentes}")
            return (self._evidence_from_memory(paginas[index], options)
                    for index in indices)
        if self.path is None:
            raise ValueError("origem sem arquivo ou páginas")
        if not self.path.exists():
            raise FileNotFoundError(str(self.path))
        kind = self.kind
        if kind == "auto":
            kind = "pdf" if self.path.suffix.casefold() == ".pdf" else "image"
        if kind == "pdf":
            return self._evidences_pdf(options)
        if kind == "image":
            return self._evidences_image(options)
        raise ValueError(f"tipo de origem não pode ser lido: {kind!r}")

    def _evidence_from_memory(self, page: SourcePage,
                              options: "ProcessOptions") -> "PageEvidence":
        raster = _raster(page.raster)
        raster_hash = (_sha256_bytes(_array_bytes(raster)) if raster is not None
                       else _sha256_bytes(page.text_layer.encode("utf-8")))
        return PageEvidence(
            document_id=self.source_id, page_index=page.page_index,
            source_kind="memory", raster=raster, raster_hash=raster_hash,
            raster_dpi=int(page.dpi or options.dpi), text_layer=page.text_layer,
            text_blocks=page.text_blocks,
            metadata={**dict(page.metadata), "source_sha256": self.sha256},
        )

    def _evidences_pdf(self, options: "ProcessOptions") -> Iterator["PageEvidence"]:
        # O documento fica aberto enquanto o gerador anda, e fecha com ele: é o
        # que permite a página n+1 sair sem reabrir o arquivo.
        origem_sha = self.sha256
        with fitz.open(self.path) as documento:
            indices = self._indices(len(documento))
            for index in indices:
                page = documento[index]
                texto = page.get_text("text") or ""
                bruto = page.get_text("dict") or {}
                pixmap = page.get_pixmap(dpi=options.dpi, alpha=False)
                canais = pixmap.n
                raster = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
                    pixmap.height, pixmap.width, canais)
                if canais == 4:
                    raster = raster[:, :, :3]
                blocos = tuple(_scale_pdf_block(block, options.dpi)
                               for block in bruto.get("blocks", [])
                               if isinstance(block, Mapping))
                raster_hash = _sha256_bytes(_array_bytes(raster))
                yield PageEvidence(
                    document_id=self.source_id, page_index=index,
                    source_kind="pdf_text" if texto.strip() else "pdf_raster",
                    raster=raster, raster_hash=raster_hash,
                    raster_dpi=options.dpi, text_layer=texto,
                    text_blocks=blocos,
                    metadata={"pdf_page_rect": list(page.rect),
                              "pdf_rotation": page.rotation,
                              "drawings": len(page.get_drawings()),
                              "source_sha256": origem_sha},
                )

    def _evidences_image(self, options: "ProcessOptions") -> Iterator["PageEvidence"]:
        from PIL import Image
        raster = np.asarray(Image.open(self.path).convert("RGB"))
        yield PageEvidence(
            document_id=self.source_id, page_index=0, source_kind="image",
            raster=raster, raster_hash=_sha256_bytes(_array_bytes(raster)),
            raster_dpi=options.dpi,
            metadata={"path": str(self.path), "source_sha256": self.sha256},
        )


@dataclass(frozen=True)
class PageEvidence:
    """Evidência imutável que chega ao processamento de uma página."""

    document_id: str
    page_index: int
    source_kind: str
    raster: Any = field(default=None, repr=False, compare=False)
    raster_hash: str = ""
    raster_dpi: int = 300
    text_layer: str = ""
    text_blocks: tuple[Mapping[str, Any], ...] = ()
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if int(self.page_index) < 0:
            raise ValueError("page_index não pode ser negativo")
        if int(self.raster_dpi) <= 0:
            raise ValueError("raster_dpi deve ser positivo")
        _raster(self.raster)
        object.__setattr__(self, "document_id", str(self.document_id))
        object.__setattr__(self, "page_index", int(self.page_index))
        object.__setattr__(self, "source_kind", str(self.source_kind))
        object.__setattr__(self, "raster_hash", str(self.raster_hash or ""))
        object.__setattr__(self, "raster_dpi", int(self.raster_dpi))
        object.__setattr__(self, "text_layer", str(self.text_layer or ""))
        object.__setattr__(self, "text_blocks", tuple(dict(item) for item in self.text_blocks))
        object.__setattr__(self, "metadata", dict(self.metadata or {}))

    @property
    def width(self) -> int:
        if self.raster is not None:
            return int(self.raster.shape[1])
        return int(self.metadata.get("image_width") or 1)

    @property
    def height(self) -> int:
        if self.raster is not None:
            return int(self.raster.shape[0])
        return int(self.metadata.get("image_height") or 1)

    def sem_raster(self) -> "PageEvidence":
        """A mesma evidência sem os pixels, com as medidas guardadas.

        É o que `process` retém depois de mandar a página para o lote: o raster
        é o que pesa (8 MB a 300 dpi) e já foi consumido; o que ainda faz falta
        — o índice, o hash, o tipo de origem, a camada textual e o tamanho da
        página — cabe em alguns bytes. Só a página que **falhou** volta a
        precisar de mais que isso, e ali `_raster_specs` devolve vazio, como
        devolve para qualquer evidência sem raster.
        """
        if self.raster is None:
            return self
        return replace(self, raster=None,
                       metadata={**dict(self.metadata),
                                 "image_width": self.width,
                                 "image_height": self.height})

    @property
    def page_id(self) -> str:
        return _page_id(self.page_index)

    @property
    def cache_key(self) -> str:
        return f"{self.document_id}:{self.page_index}:{self.raster_hash}:{_sha256_bytes(self.text_layer.encode())}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id, "page_index": self.page_index,
            "source_kind": self.source_kind, "raster_hash": self.raster_hash,
            "raster_dpi": self.raster_dpi, "text_layer": self.text_layer,
            "text_blocks": [dict(item) for item in self.text_blocks],
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class ProcessOptions:
    dpi: int = 300
    language: str = "en"
    engine: str = "auto"
    page_indices: tuple[int, ...] | None = None
    workers: int = 1
    cache_dir: str | Path | None = None
    use_cache: bool = True
    preprocess_method: str = "auto"
    model_manifest: str = ""
    max_memory_mb: int | None = None
    per_worker_memory_mb: int | None = None
    cache_prune_max_age_seconds: float | None = None
    cache_prune_max_bytes: int | None = None
    #: O modo do motor de estrutura (ME-04c, M-39): `desligado` (o padrão) ou `marcar`. Só o caminho
    #: do leitor (`_process_legacy`) o usa; não entra na chave do cache, que é de páginas lidas.
    motor_de_estrutura: str = "desligado"

    def __post_init__(self) -> None:
        if self.dpi <= 0 or self.workers <= 0:
            raise ValueError("dpi e workers devem ser positivos")
        if self.max_memory_mb is not None and self.max_memory_mb < 1:
            raise ValueError("max_memory_mb deve ser positivo")
        if self.per_worker_memory_mb is not None and self.per_worker_memory_mb < 1:
            raise ValueError("per_worker_memory_mb deve ser positivo")
        if (self.cache_prune_max_age_seconds is not None
                and self.cache_prune_max_age_seconds < 0):
            raise ValueError("cache_prune_max_age_seconds não pode ser negativo")
        if self.cache_prune_max_bytes is not None and self.cache_prune_max_bytes < 0:
            raise ValueError("cache_prune_max_bytes não pode ser negativo")
        if self.engine not in {"auto", "native", "tesseract", "none"}:
            raise ValueError("engine deve ser auto, native, tesseract ou none")
        if self.page_indices is not None and any(int(i) < 0 for i in self.page_indices):
            raise ValueError("page_indices não pode conter valores negativos")
        object.__setattr__(self, "page_indices", None if self.page_indices is None
                           else tuple(int(i) for i in self.page_indices))
        if self.preprocess_method not in {"auto", "otsu", "adaptive", "fixed"}:
            raise ValueError("preprocess_method inválido")
        if self.motor_de_estrutura not in {"desligado", "marcar", "propor"}:
            raise ValueError("motor_de_estrutura deve ser desligado, marcar ou propor")

    def cache_key(self, pipeline_version: str) -> dict[str, Any]:
        """A identidade do que produziu um resultado — inclusive os pesos.

        **Os três pesos entram na chave** (item 7 da revisão de 2026-09-18):
        sem eles, treinar o modelo de glifos e reprocessar o mesmo PDF servia o
        resultado do modelo velho, gravado, como se fosse o do novo. É o mesmo
        defeito que guardava a página lida sem o Tesseract e a devolvia depois
        de instalá-lo.

        A assinatura de cada peso custa um sha256 do arquivo, uma vez por
        documento — e por isso só é paga quando há cache para acertar.
        """
        model_identity: Any = self.model_manifest
        if self.model_manifest and Path(self.model_manifest).is_file():
            from core.ocr_runtime import modelo_assinatura
            model_identity = modelo_assinatura(self.model_manifest)
        pesos: list[Any] = []
        if self.use_cache:
            from config.paths import caminhos_dos_pesos
            from core.ocr_runtime import modelo_assinatura
            pesos = [modelo_assinatura(caminho)
                     for caminho in caminhos_dos_pesos().values()]
        return {"pipeline_version": pipeline_version, "dpi": self.dpi,
                "language": self.language, "engine": self.engine,
                "preprocess_method": self.preprocess_method,
                "model_manifest": model_identity, "pesos": pesos,
                "code_version": pipeline_version,
                "schema_version": "pyboxeditor.editorial-document/v1"}

    def pasta_de_cache(self) -> Path | None:
        """Onde os resultados são guardados — `None` só com o cache desligado.

        `cache_dir` vazio queria dizer "sem cache", e não "no lugar de sempre":
        `scripts/processar_editorial.py` pedia cache por padrão e não guardava
        nada, e ninguém via a diferença porque um cache que nunca acerta é
        indistinguível de um cache que não existe.
        """
        if not self.use_cache:
            return None
        if self.cache_dir is not None:
            return Path(self.cache_dir)
        from config.paths import cache_ocr_dir
        return cache_ocr_dir()


@dataclass(frozen=True)
class PageInspection:
    page_index: int
    source_kind: str
    text_characters: int
    raster_hash: str
    dpi: int
    layout: Mapping[str, Any]
    routing: tuple[Mapping[str, Any], ...]
    warnings: tuple[str, ...] = ()

    @classmethod
    def da_pagina(cls, page: PageResult) -> "PageInspection":
        """A inspeção **derivada** do que o processamento já apurou.

        `_enrich_page` grava layout, roteamento, tipo de origem, dpi, hash e
        camada textual no `metadata` de toda página processada — inclusive na
        que veio do cache, que os carrega no JSON. Recalcular isso rasterizava o
        documento inteiro uma segunda vez (item 7 da revisão de 2026-09-18);
        aqui a mesma resposta sai de graça.
        """
        metadata = dict(page.metadata or {})
        return cls(
            page_index=int(metadata.get("page_index", 0)),
            source_kind=str(metadata.get("source_kind", "")),
            text_characters=len(str(metadata.get("text_layer", "") or "")),
            raster_hash=str(metadata.get("image_hash", "")),
            dpi=int(metadata.get("dpi", 0) or 0),
            layout=dict(metadata.get("layout") or {}),
            routing=tuple(dict(item) for item in
                          (metadata.get("layout_routing")
                           or metadata.get("routing") or ())),
            warnings=tuple(str(item) for item in
                           (metadata.get("layout") or {}).get("warnings", ())),
        )


@dataclass(frozen=True)
class InspectionReport:
    source_id: str
    source_sha256: str
    pages: tuple[PageInspection, ...]
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id, "source_sha256": self.source_sha256,
            "pages": [{"page_index": page.page_index,
                        "source_kind": page.source_kind,
                        "text_characters": page.text_characters,
                        "raster_hash": page.raster_hash, "dpi": page.dpi,
                        "layout": dict(page.layout),
                        "routing": [dict(item) for item in page.routing],
                        "warnings": list(page.warnings)} for page in self.pages],
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True)
class _PageWork:
    evidence: PageEvidence

    def __repr__(self) -> str:
        return self.evidence.cache_key


def _scale_pdf_block(block: Mapping[str, Any], dpi: int) -> dict[str, Any]:
    escala = dpi / 72.0
    resultado = dict(block)
    bbox = block.get("bbox")
    if bbox and len(bbox) == 4:
        resultado["bbox"] = [round(float(value) * escala, 2) for value in bbox]
    linhas = []
    for line in block.get("lines", []) or []:
        linha = dict(line)
        if line.get("bbox"):
            linha["bbox"] = [round(float(value) * escala, 2)
                              for value in line["bbox"]]
        spans = []
        for span in line.get("spans", []) or []:
            item = dict(span)
            if span.get("bbox"):
                item["bbox"] = [round(float(value) * escala, 2)
                                 for value in span["bbox"]]
            spans.append(item)
        linha["spans"] = spans
        linhas.append(linha)
    resultado["lines"] = linhas
    return resultado


def _bbox(value: Sequence[float] | None, width: int = 1, height: int = 1) -> tuple[int, int, int, int]:
    if value is None or len(value) != 4:
        return (0, 0, max(1, width), max(1, height))
    x1, y1, x2, y2 = (int(round(float(item))) for item in value)
    return (min(x1, x2), min(y1, y2), max(x1 + 1, x2), max(y1 + 1, y2))


def _classification(text: str, *, y1: int, y2: int, height: int,
                   font_size: float = 0.0, median_font: float = 0.0,
                   metadata: Mapping[str, Any] | None = None) -> str:
    metadata = metadata or {}
    if metadata.get("diagram") or metadata.get("image"):
        return "diagram"
    if metadata.get("table") or "\t" in text:
        return "table"
    normalizado = text.strip()
    notation = bool(re.search(r"(?:\d+\s*[.…)…]|[KQRBN][a-h][1-8]|[♔♕♖♗♘♙])", normalizado))
    if notation:
        return "notation"
    if y1 <= height * 0.10 and len(normalizado) <= 90:
        return "header"
    if y2 >= height * 0.90 and len(normalizado) <= 90:
        return "footer"
    if font_size and median_font and font_size >= median_font * 1.30:
        return "heading"
    return "body"


def _table_rows(block: Mapping[str, Any]) -> list[list[str]]:
    raw_rows = block.get("rows", block.get("cells", ())) or ()
    rows: list[list[str]] = []
    for raw_row in raw_rows:
        cells = (raw_row.get("cells", raw_row.get("columns", ()))
                 if isinstance(raw_row, Mapping) else raw_row)
        if not isinstance(cells, (list, tuple)):
            cells = (cells,)
        row = []
        for cell in cells:
            if isinstance(cell, Mapping):
                text = cell.get("text")
                if text is None:
                    text = "".join(str(span.get("text", ""))
                                   for span in cell.get("spans", ()) or ()
                                   if isinstance(span, Mapping))
            else:
                text = cell
            row.append(str(text or "").strip())
        rows.append(row)
    return rows


def _text_specs(evidence: PageEvidence) -> list[dict[str, Any]]:
    tabelas = []
    blocos = []
    for source_index, block in enumerate(evidence.text_blocks):
        tipo = str(block.get("type", "")).casefold()
        metadata = block.get("metadata") or {}
        if (tipo in {"table", "tabela"}
                or block.get("table") or metadata.get("table")):
            caixa = _bbox(block.get("bbox"), evidence.width, evidence.height)
            rows = _table_rows(block)
            tabelas.append({
                "id": f"region-{evidence.page_index:04d}-{source_index:04d}",
                "order": source_index, "type": "table", "bbox": caixa,
                "text": "\n".join(" ".join(row) for row in rows),
                "lines": [], "metadata": {"spanning": False, "rows": rows,
                                             "source_block": source_index},
            })
        elif block.get("type", 0) == 0:
            blocos.append((source_index, block))
    if not blocos and evidence.text_layer.strip():
        linhas = evidence.text_layer.splitlines()
        altura = max(16, evidence.height // max(1, len(linhas)))
        blocos = [(len(evidence.text_blocks) + i,
                   {"bbox": [0, i * altura, evidence.width, (i + 1) * altura],
                    "lines": [{"bbox": [0, i * altura, evidence.width, (i + 1) * altura],
                               "spans": [{"text": linha, "size": 10.0}]}]})
                  for i, linha in enumerate(linhas) if linha.strip()]
    tamanhos = [float(span.get("size", 0.0))
                for _source_index, block in blocos for line in block.get("lines", [])
                for span in line.get("spans", []) if span.get("size")]
    mediana = float(np.median(tamanhos)) if tamanhos else 0.0
    specs = list(tabelas)
    for source_index, block in blocos:
        linhas = block.get("lines", []) or []
        textos = []
        for line in linhas:
            texto = "".join(str(span.get("text", "")) for span in line.get("spans", [])).strip()
            if texto:
                textos.append((texto, _bbox(line.get("bbox"), evidence.width, evidence.height),
                               max((float(span.get("size", 0.0)) for span in line.get("spans", [])),
                                   default=0.0)))
        if not textos:
            continue
        caixa = _bbox(block.get("bbox"), evidence.width, evidence.height)
        texto = "\n".join(item[0] for item in textos)
        tipo = _classification(texto, y1=caixa[1], y2=caixa[3], height=evidence.height,
                                font_size=max(item[2] for item in textos),
                                median_font=mediana, metadata=block)
        specs.append({"id": f"region-{evidence.page_index:04d}-{source_index:04d}",
                      "order": source_index, "type": tipo, "bbox": caixa, "text": texto,
                      "lines": textos, "metadata": {
                          "spanning": caixa[0] <= evidence.width * .05
                          and caixa[2] >= evidence.width * .95,
                          "source_block": source_index,
                      }})
    return sorted(specs, key=lambda item: item["order"])


def _layout(evidence: PageEvidence, specs: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    colunas: list[tuple[int, int]] = []
    if specs:
        centros = sorted((int((item["bbox"][0] + item["bbox"][2]) / 2) for item in specs))
        if centros and max(centros) - min(centros) > evidence.width * .30:
            corte = int((min(centros) + max(centros)) / 2)
            colunas = [(0, corte), (corte, evidence.width)]
        else:
            colunas = [(0, evidence.width)]
    else:
        colunas = [(0, evidence.width)]
    ordenados = list(specs)
    if (len(colunas) > 1 and ordenados
            and all(item.get("type") not in {"table", "diagram"}
                    and int(item["bbox"][2]) - int(item["bbox"][0])
                    < evidence.width * .80 for item in ordenados)):
        ordenados = sorted(
            ordenados,
            key=lambda item: (
                min(range(len(colunas)), key=lambda coluna: abs(
                    ((int(item["bbox"][0]) + int(item["bbox"][2])) / 2)
                    - sum(colunas[coluna]) / 2)),
                int(item["bbox"][1]), int(item["bbox"][0])),
        )
    ordem = [str(item["id"]) for item in ordenados]
    grafo = {item: ([ordem[i + 1]] if i + 1 < len(ordem) else [])
             for i, item in enumerate(ordem)}
    return {"width": evidence.width, "height": evidence.height,
            "regions": [dict(item) for item in ordenados],
            "columns": [list(item) for item in colunas],
            "reading_order": ordem, "reading_graph": grafo,
            "spanning_regions": [item["id"] for item in ordenados
                                 if item["metadata"].get("spanning")],
            "special_regions": [item["id"] for item in ordenados
                                if item["type"] in {"table", "diagram"}],
            "warnings": []}


def _regioes_dos_specs(specs: Sequence[Mapping[str, Any]]) -> list[RegionResult]:
    """As regiões geométricas que a inspeção roteia — antes de qualquer OCR."""
    return [RegionResult(item["id"], item["type"], item["order"], .75,
                         item["bbox"], text=item["text"],
                         metadata=item["metadata"])
            for item in specs]


def _raster_specs(evidence: PageEvidence, options: ProcessOptions) -> list[dict[str, Any]]:
    """Cria regiões geométricas para scan mesmo antes do OCR.

    A segmentação é uma observação, nunca texto inventado. Isso permite ao
    inspector persistir colunas/regiões e ao reconhecimento posterior trocar o
    engine sem recalcular a evidência original. O `LayoutAnalyzer` é
    biblioteca de inspeção (item 8 da revisão de 2026-09-18), e só entra aqui.
    """
    if evidence.raster is None:
        return []
    from core.biblioteca.ocr_layout import LayoutAnalyzer
    try:
        variant = preparar_adaptativo(
            evidence.raster,
            PreprocessConfig(target_dpi=options.dpi,
                             source_dpi=evidence.raster_dpi,
                             methods=(options.preprocess_method,)),
        )
        layout = LayoutAnalyzer().analyze(variant.binary)
    except (TypeError, ValueError, cv2.error) as error:
        return [{"id": f"region-{evidence.page_index:04d}-0000",
                 "order": 0, "type": "unknown",
                 "bbox": (0, 0, evidence.width, evidence.height), "text": "",
                 "lines": [], "metadata": {"layout_error": str(error)}}]
    return [{"id": region.id, "order": region.order, "type": region.type,
             "bbox": region.bbox, "text": "", "lines": [],
             "metadata": {**region.metadata, "layout_only": True}}
            for region in layout.regions]


def _page_id_da_origem(page: PageResult) -> str:
    """De que página da origem este resultado saiu — o que o leitor lhe deu como `page_id` é
    dele, e o do cache de antes da RG-17 só traz o índice."""
    guardado = page.metadata.get("source_page_id")
    return str(guardado) if guardado else _page_id(int(page.metadata.get("page_index", -1)))


class EditorialPipeline:
    """Fachada única para inspeção, processamento, revisão e exportação base.

    Com ``legacy_extractor`` — o de `core.editorial_legacy.pipeline_de_producao`
    —, é o caminho de produção; sem leitor nenhum, a biblioteca de inspeção
    das Fases 3 e 4 (ver o docstring do módulo).
    """

    def __init__(self, *, page_processor: Callable[[PageEvidence, ProcessOptions,
                                                      CancellationToken], PageResult] | None = None,
                 recognizer: Any | None = None,
                 legacy_extractor: Callable[..., Sequence[Any]] | None = None,
                 pipeline_version: str = PIPELINE_VERSION,
                 profiler: Profiler | None = None):
        if sum(item is not None for item in
               (page_processor, recognizer, legacy_extractor)) > 1:
            raise ValueError("use somente um processor, recognizer ou legacy_extractor")
        self.page_processor = page_processor
        self.recognizer = recognizer
        self.legacy_extractor = legacy_extractor
        self.pipeline_version = str(pipeline_version)
        self.router = OCRRouter()
        self.profiler = profiler or Profiler(enabled=False)
        #: A estrutura do último `process` pelo leitor (ME-08b, M-43), para as frases do relatório.
        self.ultima_estrutura: dict | None = None
        self.motor_falhou = False

    @classmethod
    def from_ocr_service(cls, service: Any | None = None, *,
                         languages: tuple[str, ...] = ("en",),
                         language: str = "en", gpu: bool = False,
                         trained_line: bool | None = None,
                         model_path: str | None = None,
                         meta_path: str | None = None,
                         **kwargs: Any) -> "EditorialPipeline":
        """Monta a fachada com registro, fusão de engines e diagramas.

        A construção fica tardia: criar a fachada não inicializa Tesseract,
        EasyOCR, PaddleOCR ou o CRNN. Cada adapter pode falhar isoladamente e
        seu diagnóstico chega ao IR pela ``Phase3Processor``.
        """
        if service is None:
            from core.services.ocr_service import OCRService
            service = OCRService()
        from core.biblioteca.ocr_phase3 import Phase3Processor
        from core.biblioteca.ocr_phase4 import Phase4Processor

        text_processor = Phase3Processor.from_ocr_service(
            service, languages=languages, language=language, gpu=gpu,
            trained_line=trained_line, model_path=model_path, meta_path=meta_path,
        )
        return cls(recognizer=Phase4Processor(text_processor=text_processor), **kwargs)

    def inspect(self, source: DocumentSource,
                options: ProcessOptions | None = None) -> InspectionReport:
        options = options or ProcessOptions()
        if options.page_indices is not None:
            source = DocumentSource(source.source_id, source.path, source.kind, source.pages,
                                    source.title, source.language, options.page_indices)
        evidencias = source.evidences(options)
        paginas = []
        warnings = []
        for evidence in evidencias:
            specs = _text_specs(evidence)
            if not specs:
                specs = _raster_specs(evidence, options)
            layout = _layout(evidence, specs)
            routing = tuple(self.router.decide(region).to_dict()
                            for region in _regioes_dos_specs(specs))
            paginas.append(PageInspection(
                page_index=evidence.page_index, source_kind=evidence.source_kind,
                text_characters=len(evidence.text_layer), raster_hash=evidence.raster_hash,
                dpi=evidence.raster_dpi, layout=layout, routing=routing,
                warnings=tuple(layout.get("warnings", [])),
            ))
        return InspectionReport(source.source_id, source.sha256, tuple(paginas), tuple(warnings))

    def process(self, source: DocumentSource, options: ProcessOptions | None = None,
                cancellation: CancellationToken | None = None) -> EditorialDocument:
        options = options or ProcessOptions()
        token = cancellation or CancellationToken()
        if options.page_indices is not None:
            source = DocumentSource(source.source_id, source.path, source.kind, source.pages,
                                    source.title, source.language, options.page_indices)
        if self.legacy_extractor is not None:
            return self._process_legacy(source, options, token)
        # As evidências chegam uma a uma, e o que fica na mão é a versão sem
        # pixels de cada uma (item 7 da revisão de 2026-09-18). Com um
        # trabalhador — o padrão — só há um raster vivo por vez; com vários, o
        # `ThreadPoolExecutor` consome o gerador de uma vez, e aí o custo é o
        # de antes, por construção dele.
        leves: list[PageEvidence] = []

        def trabalhos() -> Iterator[_PageWork]:
            for evidence in source.evidences(options):
                leves.append(evidence.sem_raster())
                yield _PageWork(evidence)

        def process_one(work: _PageWork, page_token: CancellationToken) -> PageResult:
            return self._process_page(work.evidence, options, page_token)

        runtime = RuntimeConfig(
            cache_dir=options.pasta_de_cache(), workers=options.workers,
            use_cache=options.use_cache, max_memory_mb=options.max_memory_mb,
            cache_prune_max_age_seconds=options.cache_prune_max_age_seconds,
            cache_prune_max_bytes=options.cache_prune_max_bytes,
            engine=options.engine, per_worker_memory_mb=options.per_worker_memory_mb,
            code_version=self.pipeline_version,
            schema_version="pyboxeditor.editorial-document/v1",
            model_version=options.model_manifest,
        )
        batch = BatchProcessor(process_one, config=runtime, profiler=self.profiler)
        resultado = batch.process(
            trabalhos(), token=token,
            config_key=options.cache_key(self.pipeline_version),
        )
        por_id = {_page_id_da_origem(page): page for page in resultado.results}
        paginas: list[EditorialPage] = []
        inspecoes: list[PageInspection] = []
        for ordem, evidence in enumerate(leves):
            page = por_id.get(evidence.page_id)
            if page is None:
                mensagem = resultado.errors.get(str(ordem), "página não processada")
                page = PageResult(evidence.page_id, warnings=[mensagem])
                self._enrich_page(page, evidence, options, error=mensagem)
            inspecoes.append(PageInspection.da_pagina(page))
            paginas.append(page_result_para_pagina(
                page, document_id=source.source_id, page_index=evidence.page_index))
        documento = EditorialDocument(
            document_id=source.source_id, title=source.title or source.source_id,
            language=source.language if source.language != "und" else options.language,
            pages=paginas, pipeline_version=self.pipeline_version,
            source_sha256=source.sha256, model_manifest=options.model_manifest,
            metadata={"phase": 4, "source_kind": source.kind,
                      "source_path": str(source.path) if source.path else "",
                      "errors": dict(resultado.errors),
                      "cancelled": resultado.cancelled,
                      "processed_pages": resultado.processed,
                      "effective_workers": runtime.effective_workers,
                      "cached_pages": resultado.cached,
                      "cache_prune": batch.cache_prune_report,
                      # Derivada do que já se apurou, e não de uma segunda
                      # passada pelo documento (item 7).
                      "inspection": InspectionReport(
                          source.source_id, source.sha256, tuple(inspecoes)).to_dict()},
        )
        documento.validate()
        return documento

    def apply(self, document: EditorialDocument, event: ReviewEvent) -> EditorialDocument:
        return document.apply_review(event)

    def export(self, document: EditorialDocument, target: str | Path | "ExportTarget",
               options: ExportOptions | None = None) -> ExportReport:
        options = options or ExportOptions(format="json")
        caminho = Path(target.path if isinstance(target, ExportTarget) else target)
        formato = (target.format if isinstance(target, ExportTarget) and target.format
                    else options.format).casefold().lstrip(".")
        if formato not in SUPPORTED_EXPORTS:
            raise ValueError(f"formato editorial não suportado: {formato!r}")
        caminho.parent.mkdir(parents=True, exist_ok=True)
        if formato != "json":
            # Um escritor por formato, e o TXT é o do `EditorialExporter`
            # também: o daqui escrevia o `json.dumps` do valor, e a tabela e a
            # figura saíam como JSON, com o PNG em base64 (item 10). EPUB e DOCX
            # saem dele também, pelo escritor de produção (PD-21): o que a
            # fachada acrescenta são as páginas da leitura, quando as tem, com a
            # revisão do documento aplicada — era o `_export_legacy`, um caminho
            # à parte.
            paginas: list[Any] = []
            if formato in {"epub", "docx"}:
                paginas = self._paginas_da_leitura(document, options)
            return EditorialExporter().export(document, caminho, replace(
                options, format=formato, paginas=paginas,
                source_pdf=options.source_pdf or document.metadata.get("source_path") or None))
        document.save_json(caminho)
        return ExportReport(formato, (str(caminho),), metadata={"schema": document.schema})

    def _paginas_da_leitura(self, document: EditorialDocument,
                            options: ExportOptions) -> list[Any]:
        """As `PaginaExtraida` em que EPUB e DOCX se escrevem, com a revisão do
        documento aplicada: as de `options.paginas`, que já a trazem, ou as da última leitura
        do `legacy_extractor`, em que se aplica aqui; vazio quando não há leitura (o IR de
        outra sessão, a biblioteca), e aí o exportador as traz de volta do IR (PD-21)."""
        if options.paginas:
            return list(options.paginas)
        lidas = list(getattr(self.legacy_extractor, "ultimas_paginas", ()) or ())
        if not lidas:
            return []
        from core.editorial_legacy import aplicar_revisao
        return aplicar_revisao(lidas, document, opcoes=options.figura)

    def _process_page(self, evidence: PageEvidence, options: ProcessOptions,
                      token: CancellationToken) -> PageResult:
        token.raise_if_cancelled()
        if self.recognizer is not None:
            page = self.recognizer.process(evidence, options, token)
            if not isinstance(page, PageResult):
                raise TypeError("recognizer.process deve retornar PageResult")
        elif self.page_processor is not None:
            page = self.page_processor(evidence, options, token)
            if not isinstance(page, PageResult):
                raise TypeError("page_processor deve retornar PageResult")
        elif options.engine != "none" and (evidence.text_layer.strip()
                                            or evidence.raster is not None):
            # Sem leitor, a fachada atravessa a biblioteca das Fases 3 e 4. Com
            # `engine="tesseract"`, o texto é o do Tesseract de página, sozinho,
            # e os diagramas são acrescentados; nos outros, o processador da
            # Fase 3 — que lê a camada de texto e, sem ela, nada.
            from core.biblioteca.ocr_phase4 import Phase4Processor
            text_processor = None
            if (options.engine == "tesseract"
                    or (evidence.raster is not None and not evidence.text_layer.strip())):
                def tesseract_page(page_evidence, page_options, page_token):
                    return self._process_raster(page_evidence, page_options, page_token)
                text_processor = tesseract_page
            page = Phase4Processor(text_processor=text_processor).process(
                evidence, options, token)
        else:
            page = self._process_raster(evidence, options, token)
        return self._enrich_page(page, evidence, options)

    def _process_raster(self, evidence: PageEvidence, options: ProcessOptions,
                        token: CancellationToken) -> PageResult:
        token.raise_if_cancelled()
        if options.engine == "none":
            return PageResult(evidence.page_id,
                              warnings=["engine desabilitado; OCR não executado"])
        if evidence.raster is None:
            return PageResult(evidence.page_id,
                              warnings=["raster ausente; OCR não executado"])
        try:
            from core.services.ocr_service import OCRService
            registros = OCRService().tesseract_pagina_detalhada_conf(
                evidence.raster, options.language)
        except Exception as error:  # noqa: BLE001 — este método existe para degradar com aviso
            return PageResult(evidence.page_id,
                              warnings=[f"engine indisponível: {error}"])
        regions = []
        lines = []
        words = []
        for index, registro in enumerate(registros or []):
            texto, confianca, caixa, detalhes = registro
            line_id = f"page-{evidence.page_index:04d}-line-{index:03d}"
            region_id = f"page-{evidence.page_index:04d}-region-{index:03d}"
            tipo = _classification(texto, y1=caixa[1], y2=caixa[3],
                                   height=evidence.height)
            ids = []
            for word_index, (word, word_conf, word_box) in enumerate(detalhes or ()):
                word_id = f"{line_id}-word-{word_index:03d}"
                words.append(WordResult(word_id, word, word_conf, word_box, line_id,
                                        "tesseract"))
                ids.append(word_id)
            lines.append(LineResult(line_id, texto, confianca, bbox=caixa,
                                    region_id=region_id, word_ids=ids,
                                    metadata={"source": "tesseract"}))
            regions.append(RegionResult(region_id, tipo, index, confianca, caixa,
                                        line_ids=[line_id], text=texto,
                                        metadata={"source": "tesseract"}))
        return PageResult(
            page_id=evidence.page_id,
            text="\n".join(line.text for line in lines),
            confidence=(sum(line.confidence for line in lines) / len(lines)
                        if lines else 0.0), regions=regions, lines=lines, words=words,
            warnings=[] if lines else ["engine não retornou texto"],
            metadata={"engine": "tesseract"},
        )

    def _enrich_page(self, page: PageResult, evidence: PageEvidence,
                     options: ProcessOptions, error: str = "") -> PageResult:
        specs = _text_specs(evidence)
        if not specs:
            specs = _raster_specs(evidence, options)
        layout = _layout(evidence, specs)
        routing = [self.router.decide(region).to_dict() for region in page.regions]
        page.metadata.update({
            # O roteamento **do layout** — as regiões geométricas, antes de
            # qualquer OCR — é o que a inspeção publica, e sai daqui de graça:
            # os `specs` já foram calculados nesta função. Sem ele, derivar a
            # inspeção do resultado processado perderia a decisão de rota da
            # página que não produziu região nenhuma (item 7).
            "layout_routing": [self.router.decide(region).to_dict()
                               for region in _regioes_dos_specs(specs)],
            "document_id": evidence.document_id, "page_index": evidence.page_index,
            "source_page_id": evidence.page_id,
            "source_sha256": evidence.metadata.get("source_sha256", evidence.raster_hash),
            "image_hash": evidence.raster_hash,
            "source_kind": evidence.source_kind, "dpi": evidence.raster_dpi,
            "image_width": evidence.width, "image_height": evidence.height,
            "pipeline_version": self.pipeline_version,
            "source_ref": {"document_id": evidence.document_id,
                           "page_index": evidence.page_index,
                           "bbox": None, "image_hash": evidence.raster_hash,
                           "source_kind": evidence.source_kind},
            "layout": layout, "routing": routing,
            "text_layer": evidence.text_layer,
        })
        if error:
            page.warnings.append(error)
        return page

    def _process_legacy(self, source: DocumentSource, options: ProcessOptions,
                        token: CancellationToken) -> EditorialDocument:
        if source.path is None:
            raise ValueError("legacy_extractor exige source.path")
        token.raise_if_cancelled()
        cache_prune_report = None
        if (options.use_cache
                and (options.cache_prune_max_age_seconds is not None
                     or options.cache_prune_max_bytes is not None)):
            from core.ocr_runtime import OCRCache
            cache_prune_report = OCRCache(options.pasta_de_cache()).prune(
                max_age_seconds=options.cache_prune_max_age_seconds,
                max_bytes=options.cache_prune_max_bytes,
            )
        paginas = self.legacy_extractor(source.path, options, token)
        inicio_do_motor = time.perf_counter()
        estrutura = _estrutura_ou_nada(paginas, options, token)
        # O que o relatório diz ao usuário (ME-08b, M-43): a estrutura, os itens dela e o tempo, sem rodar
        # o motor de novo; `None` no desligado e quando o motor falhou.
        self.ultima_estrutura = None if estrutura is None else {
            "estrutura": estrutura[0], "itens": estrutura[2], "tempo_s": time.perf_counter() - inicio_do_motor,
            "modo": options.motor_de_estrutura}
        self.motor_falhou = options.motor_de_estrutura != "desligado" and estrutura is None
        paginas_editoriais = []
        for pagina in paginas:
            token.raise_if_cancelled()
            paginas_editoriais.append(pagina_extraida_para_pagina(
                pagina, document_id=source.source_id))
        if estrutura is not None:
            gravar_estrutura(paginas_editoriais, estrutura[0], estrutura[1], document_id=source.source_id)
        documento = EditorialDocument(
            document_id=source.source_id, title=source.title or source.source_id,
            # `und` é "não informado", e cai no idioma das opções — como no
            # caminho por página; era aqui que o documento saía sem idioma.
            language=(source.language if source.language != "und"
                      else options.language),
            pages=paginas_editoriais,
            pipeline_version=self.pipeline_version, source_sha256=source.sha256,
            model_manifest=options.model_manifest,
            metadata={"phase": 2, "adapter": "legacy_extractor",
                      "source_kind": source.kind,
                      "source_path": str(source.path),
                      "language": options.language,
                      "engine": "livro.extrair"},
        )
        documento.metadata["cache_prune"] = cache_prune_report
        if estrutura is not None and options.motor_de_estrutura == "propor":
            # As suspeitas do motor vão à fila (ME-08b, M-42): a fila as recalcula do texto (invariante 24).
            documento.metadata["motor_de_estrutura"] = "propor"
        documento.validate()
        return documento


def _estrutura_ou_nada(paginas: Sequence[Any], options: ProcessOptions,
                       token: CancellationToken) -> tuple[Any, list] | None:
    """A estrutura do livro inteiro, quando o modo não é `desligado` (ME-04c, M-39), com as chaves
    dos itens. **O motor nunca derruba a exportação** (M-65): o cancelamento passa; qualquer outra
    exceção vira o `desligado` efetivo, com WARNING, e o documento sai igual ao do `desligado`."""
    if options.motor_de_estrutura == "desligado":
        return None
    from core.estrutura import da_pagina
    from core.estrutura.motor import estruturar
    from core.services.task_service import Cancelled

    try:
        itens, chaves = da_pagina.itens_e_chaves(paginas)
        estrutura = estruturar(itens, idioma=options.language, modo=options.motor_de_estrutura,
                               cancelar=token.raise_if_cancelled)
    except Cancelled:
        raise
    except Exception:
        log.warning("o motor de estrutura falhou; o documento sai sem as marcas (como no desligado)",
                    exc_info=True)
        return None
    return estrutura, chaves, itens


@dataclass(frozen=True)
class ExportTarget:
    path: str | Path
    format: str | None = None
