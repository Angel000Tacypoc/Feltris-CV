from __future__ import annotations

import math
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import Iterator

from docx import Document
from docx.document import Document as DocumentType
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph


class DocumentExtractionError(ValueError):
    """Error legible al extraer un documento."""


class ScannedPdfError(DocumentExtractionError):
    """El PDF no tiene capa de texto seleccionable."""

    def __init__(self, message: str, pdf_bytes: bytes, pages: int) -> None:
        super().__init__(message)
        self.pdf_bytes = pdf_bytes
        self.pages = pages


@dataclass(frozen=True)
class ExtractedBlock:
    text: str
    kind: str = "paragraph"
    page: int | None = None
    column: str | None = None
    bbox: tuple[float, float, float, float] | None = None


@dataclass
class ExtractedDocument:
    formato: str
    paginas: int
    bloques: list[ExtractedBlock] = field(default_factory=list)
    advertencias: list[str] = field(default_factory=list)

    def plain_text(self) -> str:
        return "\n".join(block.text for block in self.bloques if block.text.strip())

    def to_ai_text(self) -> str:
        """Texto lineal para el prompt, con marcadores mínimos de página y columna.

        Sustituye al antiguo payload JSON por bloque: el modelo recibe el mismo
        contenido en orden de lectura con mucho menos envoltorio, lo que reduce
        los tokens del prompt y acelera su evaluación en Ollama.
        """
        lines: list[str] = []
        current_page: int | None = None
        current_column: str | None = None
        for block in self.bloques:
            text = block.text.strip()
            if not text:
                continue
            page = block.page if block.page is not None else 1
            if page != current_page:
                current_page = page
                current_column = None
                lines.append(f"\n[Página {page}]")
            column = block.column or "principal"
            if column != current_column:
                current_column = column
                lines.append(f"[{column}]")
            if block.kind == "heading":
                lines.append(f"## {text}")
            elif block.kind == "bullet":
                lines.append(f"- {text}")
            else:
                lines.append(text)
        return "\n".join(lines).strip()


_BULLET_PREFIX = re.compile(r"^\s*(?:[-*•▪◦–—]\s+|\d+[.)]\s+)")
_HEADING_STYLES = ("heading", "titulo", "título", "title")
_SECTION_HEADING_WORDS = {
    "about",
    "academic",
    "academica",
    "certificaciones",
    "certificates",
    "certifications",
    "competencias",
    "contacto",
    "datos",
    "educacion",
    "education",
    "experience",
    "experiencia",
    "formacion",
    "habilidades",
    "idiomas",
    "informacion",
    "intereses",
    "languages",
    "perfil",
    "personales",
    "projects",
    "proyectos",
    "profesional",
    "references",
    "referencias",
    "resumen",
    "skills",
    "sobre",
    "summary",
}


def _normalize_heading_word(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    without_accents = "".join(
        character for character in decomposed if not unicodedata.combining(character)
    )
    return re.sub(r"[^a-z0-9]+", " ", without_accents).strip()


def is_probable_heading_text(text: str) -> bool:
    normalized = _normalize_heading_word(text)
    if not normalized:
        return False
    words = normalized.split()
    if len(words) == 1:
        return words[0] in _SECTION_HEADING_WORDS
    if len(words) <= 5 and text.isupper() and not text.endswith("."):
        return True
    return all(word in _SECTION_HEADING_WORDS for word in words)


def _detect_content_type(filename: str | None, content_type: str | None, data: bytes) -> str:
    suffix = Path(filename or "").suffix.casefold()
    mime = (content_type or "").split(";", 1)[0].strip().casefold()
    if suffix in {".pdf"} or mime == "application/pdf":
        return "pdf"
    if suffix in {".docx"} or mime in {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
    }:
        if zipfile.is_zipfile(BytesIO(data)):
            return "docx"
    if suffix in {".txt", ".md", ".markdown"} or mime.startswith("text/"):
        return "text"
    # Detección por firma cuando no hay nombre ni MIME fiables.
    if data.startswith(b"%PDF-"):
        return "pdf"
    if zipfile.is_zipfile(BytesIO(data)):
        with zipfile.ZipFile(BytesIO(data)) as archive:
            if "word/document.xml" in archive.namelist():
                return "docx"
    if suffix == ".doc":
        raise DocumentExtractionError(
            "Los archivos .doc antiguos no son compatibles. Convierte el CV a .docx, .pdf o .txt."
        )
    raise DocumentExtractionError(
        "Formato no compatible. Usa PDF con texto seleccionable, DOCX, TXT o Markdown."
    )


def extract_document(
    data: bytes,
    filename: str | None = None,
    content_type: str | None = None,
) -> ExtractedDocument:
    if not data:
        raise DocumentExtractionError("El archivo está vacío.")
    formato = _detect_content_type(filename, content_type, data)
    if formato == "pdf":
        return _extract_pdf(data)
    if formato == "docx":
        return _extract_docx(data)
    return _extract_text(data)


# --------------------------------------------------------------------------- PDF


@dataclass(frozen=True)
class _PdfWord:
    text: str
    x0: float
    x1: float
    top: float
    bottom: float


@dataclass(frozen=True)
class _PdfLine:
    text: str
    top: float
    x0: float
    x1: float
    side: int  # -1 izquierda, 0 ancho completo/única columna, 1 derecha
    kind: str


def _build_pdf_lines(words: list[_PdfWord], side: int) -> list[_PdfLine]:
    if not words:
        return []
    ordered = sorted(words, key=lambda word: (word.top, word.x0))
    groups: list[list[_PdfWord]] = []
    current = [ordered[0]]
    for word in ordered[1:]:
        reference_top = current[0].top
        reference_bottom = max(item.bottom for item in current)
        tolerance = max(2.0, (reference_bottom - reference_top) * 0.45)
        if abs(word.top - reference_top) <= tolerance:
            current.append(word)
        else:
            groups.append(current)
            current = [word]
    groups.append(current)

    lines: list[_PdfLine] = []
    for group in groups:
        sorted_group = sorted(group, key=lambda word: word.x0)
        text = " ".join(word.text for word in sorted_group).strip()
        if not text:
            continue
        kind = "bullet" if _BULLET_PREFIX.match(text) else "paragraph"
        if kind == "paragraph" and (
            is_probable_heading_text(text)
            or (
                text.isupper()
                and len(text.split()) <= 12
                and len(text) <= 110
                and not text.endswith(".")
            )
        ):
            kind = "heading"
        lines.append(
            _PdfLine(
                text=text,
                top=min(word.top for word in sorted_group),
                x0=min(word.x0 for word in sorted_group),
                x1=max(word.x1 for word in sorted_group),
                side=side,
                kind=kind,
            )
        )
    return sorted(lines, key=lambda line: (line.top, line.x0))


def _detect_pdf_gutter(
    words: list[_PdfWord],
    page_width: float,
    page_height: float,
) -> float | None:
    """Busca una franja vertical vacía que separe dos columnas reales."""
    if len(words) < 12 or page_width <= 0 or page_height <= 0:
        return None
    bands = 40
    bins = 240
    coverage = [0] * bins
    band_flags = [[False] * bins for _ in range(bands)]
    for word in words:
        start_bin = max(0, min(bins - 1, int(word.x0 / page_width * bins)))
        end_bin = max(start_bin + 1, min(bins, int(math.ceil(word.x1 / page_width * bins))))
        start_band = max(0, min(bands - 1, int(word.top / page_height * bands)))
        end_band = max(start_band + 1, min(bands, int(math.ceil(word.bottom / page_height * bands))))
        for band in range(start_band, end_band):
            flags = band_flags[band]
            for index in range(start_bin, end_bin):
                flags[index] = True
    for index in range(bins):
        coverage[index] = sum(1 for band in band_flags if band[index])

    threshold = max(1, round(bands * 0.13))
    central_start = int(bins * 0.20)
    central_end = int(bins * 0.80)
    best: tuple[int, int] | None = None
    index = central_start
    while index < central_end:
        if coverage[index] > threshold:
            index += 1
            continue
        run_start = index
        while index < central_end and coverage[index] <= threshold:
            index += 1
        if best is None or (index - run_start) > (best[1] - best[0]):
            best = (run_start, index)
    if best is None:
        return None
    run_start, run_end = best
    if (run_end - run_start) < math.ceil(bins * 0.025):
        return None
    gutter = ((run_start + run_end) / 2) / bins * page_width

    left_words = [word for word in words if word.x1 <= gutter + 0.5]
    right_words = [word for word in words if word.x0 >= gutter - 0.5]
    crossing_words = [word for word in words if word.x0 < gutter - 0.5 and word.x1 > gutter + 0.5]
    if len(crossing_words) > len(words) * 0.35:
        return None
    minimum_side = max(3, int(len(words) * 0.10))
    if len(left_words) < minimum_side or len(right_words) < minimum_side:
        return None
    left_lines = _build_pdf_lines(left_words, -1)
    right_lines = _build_pdf_lines(right_words, 1)
    if len(left_lines) < 2 or len(right_lines) < 2:
        return None
    return gutter


def _extract_pdf(data: bytes) -> ExtractedDocument:
    try:
        import pdfplumber
    except ImportError as error:  # pragma: no cover - dependencia declarada
        raise DocumentExtractionError(
            "Falta la dependencia pdfplumber para leer archivos PDF."
        ) from error

    blocks: list[ExtractedBlock] = []
    warnings: list[str] = []
    try:
        with pdfplumber.open(BytesIO(data)) as pdf:
            page_count = len(pdf.pages)
            for page_index, page in enumerate(pdf.pages, start=1):
                width = float(page.width)
                height = float(page.height)
                raw_words = page.extract_words(
                    x_tolerance=2,
                    y_tolerance=2,
                    keep_blank_chars=False,
                    use_text_flow=False,
                )
                words = [
                    _PdfWord(
                        text=str(item["text"]),
                        x0=float(item["x0"]),
                        x1=float(item["x1"]),
                        top=float(item["top"]),
                        bottom=float(item["bottom"]),
                    )
                    for item in raw_words
                    if str(item.get("text", "")).strip()
                ]
                if not words:
                    warnings.append(f"La página {page_index} no contiene texto seleccionable.")
                    continue

                gutter = _detect_pdf_gutter(words, width, height)
                if gutter is None:
                    lines = _build_pdf_lines(words, 0)
                    for line in lines:
                        blocks.append(
                            ExtractedBlock(
                                text=line.text,
                                kind=line.kind,
                                page=page_index,
                                column="principal",
                                bbox=(line.x0, line.top, line.x1, line.top),
                            )
                        )
                    continue

                crossing_words = [
                    word
                    for word in words
                    if word.x0 < gutter - 0.5 and word.x1 > gutter + 0.5
                ]
                spanning_words: list[_PdfWord] = []
                for word in words:
                    if any(
                        abs(word.top - crossing.top)
                        <= max(3.0, 0.6 * (crossing.bottom - crossing.top))
                        for crossing in crossing_words
                    ):
                        spanning_words.append(word)
                    elif word not in crossing_words and (
                        word.x0 < gutter - 0.5 and word.x1 > gutter + 0.5
                    ):
                        spanning_words.append(word)
                spanning_ids = {id(word) for word in spanning_words}
                left_words = [
                    word
                    for word in words
                    if id(word) not in spanning_ids and word.x1 <= gutter + 0.5
                ]
                right_words = [
                    word
                    for word in words
                    if id(word) not in spanning_ids and word.x0 >= gutter - 0.5
                ]
                left_lines = _build_pdf_lines(left_words, -1)
                right_lines = _build_pdf_lines(right_words, 1)
                spanning_lines = _build_pdf_lines(spanning_words, 0)
                spanning_lines.sort(key=lambda line: (line.top, line.x0))

                def column_label(side: int) -> str:
                    if side < 0:
                        return "izquierda"
                    if side > 0:
                        return "derecha"
                    return "ancho_completo"

                def emit_region(lower: float, upper: float) -> None:
                    for side, lines in ((-1, left_lines), (1, right_lines)):
                        for line in lines:
                            if lower <= line.top < upper:
                                blocks.append(
                                    ExtractedBlock(
                                        text=line.text,
                                        kind=line.kind,
                                        page=page_index,
                                        column=column_label(side),
                                        bbox=(line.x0, line.top, line.x1, line.top),
                                    )
                                )

                boundaries = [line.top for line in spanning_lines]
                previous = float("-inf")
                for marker_index, marker in enumerate(spanning_lines):
                    emit_region(previous, marker.top - 0.1)
                    blocks.append(
                        ExtractedBlock(
                            text=marker.text,
                            kind=marker.kind,
                            page=page_index,
                            column=column_label(0),
                            bbox=(marker.x0, marker.top, marker.x1, marker.top),
                        )
                    )
                    previous = marker.top
                emit_region(previous, float("inf"))
                del boundaries
    except DocumentExtractionError:
        raise
    except Exception as error:  # pdfminer lanza varios errores distintos
        raise DocumentExtractionError(
            "No se pudo leer el PDF. Verifica que no esté dañado ni protegido con contraseña."
        ) from error

    if not blocks:
        raise ScannedPdfError(
            "El PDF no tiene una capa de texto seleccionable. "
            "Convierte el documento a DOCX/TXT o configura un modelo visual de Ollama.",
            pdf_bytes=data,
            pages=page_count,
        )
    if warnings:
        warnings.append(
            "Algunas páginas no tienen texto seleccionable; el PDF puede contener imágenes."
        )
    return ExtractedDocument(
        formato="pdf",
        paginas=page_count,
        bloques=blocks,
        advertencias=warnings,
    )


def render_pdf_pages_to_png(
    pdf_bytes: bytes,
    *,
    max_pages: int = 10,
    scale: float = 2.0,
) -> list[bytes]:
    """Renderiza páginas de un PDF a PNG en memoria (para el modelo visual opcional)."""
    try:
        import pypdfium2 as pdfium
    except ImportError as error:  # pragma: no cover - viene con pdfplumber
        raise DocumentExtractionError(
            "No está disponible el rasterizador de PDF para el modelo visual."
        ) from error

    images: list[bytes] = []
    try:
        pdf = pdfium.PdfDocument(pdf_bytes)
        try:
            page_total = min(len(pdf), max_pages)
            for index in range(page_total):
                page = pdf[index]
                try:
                    bitmap = page.render(scale=scale)
                    try:
                        pil_image = bitmap.to_pil()
                        output = BytesIO()
                        pil_image.save(output, format="PNG")
                        images.append(output.getvalue())
                    finally:
                        bitmap.close()
                finally:
                    page.close()
        finally:
            pdf.close()
    except Exception as error:
        raise DocumentExtractionError(
            "No se pudieron preparar las páginas del PDF para el modelo visual."
        ) from error
    return images


# -------------------------------------------------------------------------- DOCX


def _iter_docx_body(parent: DocumentType | _Cell) -> Iterator[Paragraph | Table]:
    container = parent.element.body if isinstance(parent, DocumentType) else parent._tc
    for block in container.iterchildren():
        if isinstance(block, CT_P):
            yield Paragraph(block, parent)
        elif isinstance(block, CT_Tbl):
            yield Table(block, parent)


def _docx_paragraph_kind(paragraph: Paragraph, text: str) -> str:
    style_name = paragraph.style.name.casefold() if paragraph.style else ""
    properties = paragraph._p.pPr
    has_numbering = properties is not None and properties.numPr is not None
    if (
        _BULLET_PREFIX.match(text)
        or "list" in style_name
        or has_numbering
    ):
        return "bullet"
    if style_name.startswith(_HEADING_STYLES) or (
        text.isupper() and len(text) > 2 and len(text) <= 80 and not text.endswith(".")
    ):
        return "heading"
    return "paragraph"


def _extract_docx_cell(
    cell: _Cell,
    *,
    page: int,
    column: str,
) -> list[ExtractedBlock]:
    blocks: list[ExtractedBlock] = []
    for item in _iter_docx_body(cell):
        if isinstance(item, Paragraph):
            text = item.text.strip()
            if text:
                blocks.append(
                    ExtractedBlock(
                        text=text,
                        kind=_docx_paragraph_kind(item, text),
                        page=page,
                        column=column,
                    )
                )
        else:
            blocks.extend(_extract_docx_table(item, page=page, parent_column=column))
    return blocks


def _extract_docx_table(
    table: Table,
    *,
    page: int,
    parent_column: str | None = None,
) -> list[ExtractedBlock]:
    grid: list[list[_Cell | None]] = []
    seen_tc: set[int] = set()
    column_count = len(table.columns) if table.columns else 0
    for row in table.rows:
        row_cells: list[_Cell | None] = []
        row_seen: set[int] = set()
        for cell in row.cells:
            identity = id(cell._tc)
            if identity in seen_tc or identity in row_seen:
                row_cells.append(None)
            else:
                row_seen.add(identity)
                row_cells.append(cell)
        seen_tc.update(row_seen)
        grid.append(row_cells)
        column_count = max(column_count, len(row_cells))

    rows = len(grid)
    columns = max([len(row) for row in grid] + [column_count])
    if rows == 0 or columns == 0:
        return []

    cell_blocks: dict[tuple[int, int], list[ExtractedBlock]] = {}
    column_char_counts = [0] * columns
    column_line_counts = [0] * columns
    first_column_lengths: list[int] = []
    for row_index, row in enumerate(grid):
        for col_index in range(len(row)):
            cell = row[col_index]
            if cell is None:
                continue
            blocks = _extract_docx_cell(
                cell,
                page=page,
                column=f"columna_{col_index + 1}",
            )
            if not blocks:
                continue
            cell_blocks[(row_index, col_index)] = blocks
            for block in blocks:
                column_char_counts[col_index] += len(block.text)
                column_line_counts[col_index] += 1
            if col_index == 0:
                first_column_lengths.append(sum(len(block.text) for block in blocks))

    filled_columns = [c for c in range(columns) if column_char_counts[c] > 0]
    is_label_value = (
        len(filled_columns) >= 2
        and first_column_lengths
        and (sum(first_column_lengths) / len(first_column_lengths)) <= 45
        and max(column_line_counts[:1] or [0]) <= 3
    )
    is_layout = (
        len(filled_columns) >= 2
        and not is_label_value
        and sum(
            1
            for c in filled_columns
            if column_line_counts[c] >= 2 or column_char_counts[c] >= 80
        )
        >= 2
    )

    ordered_blocks: list[ExtractedBlock] = []
    if is_layout:
        for col_index in filled_columns:
            for row_index in range(rows):
                for block in cell_blocks.get((row_index, col_index), []):
                    ordered_blocks.append(block)
    else:
        for row_index in range(rows):
            for col_index in range(columns):
                for block in cell_blocks.get((row_index, col_index), []):
                    ordered_blocks.append(block)

    if parent_column and len(filled_columns) > 1:
        for block in ordered_blocks:
            object.__setattr__(
                block,
                "column",
                f"{parent_column}/{block.column}",
            )
    return ordered_blocks


def _extract_docx(data: bytes) -> ExtractedDocument:
    try:
        document = Document(BytesIO(data))
    except Exception as error:
        raise DocumentExtractionError(
            "No se pudo leer el documento DOCX. Verifica que no esté dañado."
        ) from error

    blocks: list[ExtractedBlock] = []
    seen_header_footer: set[str] = set()
    for section in document.sections:
        for container, label in (
            (section.header, "encabezado"),
            (section.footer, "pie de página"),
        ):
            if container is None:
                continue
            for paragraph in container.paragraphs:
                text = paragraph.text.strip()
                if not text:
                    continue
                normalized = _normalize_heading_word(text)
                if normalized in seen_header_footer:
                    continue
                seen_header_footer.add(normalized)
                blocks.append(
                    ExtractedBlock(
                        text=text,
                        kind="paragraph",
                        page=1,
                        column=label,
                    )
                )

    for item in _iter_docx_body(document):
        if isinstance(item, Paragraph):
            text = item.text.strip()
            if text:
                blocks.append(
                    ExtractedBlock(
                        text=text,
                        kind=_docx_paragraph_kind(item, text),
                        page=1,
                        column="principal",
                    )
                )
        else:
            blocks.extend(_extract_docx_table(item, page=1))

    if not blocks:
        raise DocumentExtractionError("El documento DOCX no contiene texto.")
    return ExtractedDocument(formato="docx", paginas=1, bloques=blocks)


# -------------------------------------------------------------------------- TEXT


def _decode_text(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    try:
        return data.decode("cp1252")
    except UnicodeDecodeError as error:
        raise DocumentExtractionError(
            "No se pudo decodificar el archivo de texto."
        ) from error


def _extract_text(data: bytes) -> ExtractedDocument:
    text = _decode_text(data)
    blocks: list[ExtractedBlock] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        kind = "bullet" if _BULLET_PREFIX.match(line) else "paragraph"
        if kind == "paragraph" and is_probable_heading_text(line):
            kind = "heading"
        blocks.append(
            ExtractedBlock(
                text=line,
                kind=kind,
                page=1,
                column="principal",
            )
        )
    if not blocks:
        raise DocumentExtractionError("El archivo de texto está vacío o no contiene texto.")
    pages = text.count("\f") + 1
    return ExtractedDocument(formato="texto", paginas=pages, bloques=blocks)
