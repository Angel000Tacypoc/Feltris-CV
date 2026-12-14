from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from io import BytesIO

from docx import Document
from docx.document import Document as DocumentType
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph

from .schemas import CVImportPreview, ExtractedLine, JobImportPreview

SECTION_HEADINGS = {
    "contact": {"contact", "contacto"},
    "summary": {
        "about",
        "about me",
        "objective",
        "profile",
        "professional profile",
        "professional summary",
        "resumen",
        "resumen profesional",
        "perfil",
        "perfil profesional",
        "perfil objetivo",
        "objetivo profesional",
        "professional objective",
    },
    "skills": {
        "skills",
        "technical skills",
        "core skills",
        "competencies",
        "competencias",
        "competencias con experiencia practica que conviene priorizar",
        "habilidades",
        "habilidades tecnicas",
        "inteligencia artificial y tecnologias emergentes",
        "herramientas de ia",
        "soporte tecnico de sistemas pos",
    },
    "experience": {
        "experience",
        "work experience",
        "professional experience",
        "employment history",
        "work history",
        "experiencia",
        "experiencia laboral",
        "experiencia profesional",
    },
    "education": {
        "education",
        "educational background",
        "academic background",
        "formacion",
        "formacion academica",
        "educacion",
        "educacion academica",
    },
    "certifications": {
        "certifications",
        "certificates",
        "certificaciones",
        "certificados",
    },
    "projects": {
        "projects",
        "personal projects",
        "proyectos",
        "proyectos personales",
    },
    "languages": {
        "languages",
        "language skills",
        "idiomas",
    },
}
UNCLASSIFIED_HEADINGS = {
    "references",
    "referencias",
    "perfil deseado",
    "technical evaluation results",
    "resultados de las evaluaciones tecnicas",
}
JOB_TITLE_HEADINGS = {
    "titulo del puesto",
    "job title",
    "puesto",
    "puesto de trabajo",
    "title",
}
JOB_SECTION_HEADINGS = {
    "titulo del puesto": "job_title",
    "job title": "job_title",
    "puesto": "job_title",
    "title": "job_title",
    "objetivo del puesto": "objective",
    "responsabilidades principales": "responsibilities",
    "responsibilities": "responsibilities",
    "requisitos del perfil": "requirements",
    "requirements": "requirements",
    "qualifications": "requirements",
    "conocimientos tecnicos clave": "technical_skills",
    "key technical skills": "technical_skills",
    "habilidades blandas": "soft_skills",
    "soft skills": "soft_skills",
    "certificaciones valoradas": "preferred_certifications",
    "preferred certifications": "preferred_certifications",
    "beneficios": "benefits",
    "benefits": "benefits",
}


def _iter_paragraphs(parent: DocumentType | _Cell) -> Iterator[Paragraph]:
    container = parent.element.body if isinstance(parent, DocumentType) else parent._tc
    for block in container.iterchildren():
        if isinstance(block, CT_P):
            yield Paragraph(block, parent)
        elif isinstance(block, CT_Tbl):
            table = Table(block, parent)
            for row in table.rows:
                visited_cells: set[int] = set()
                for cell in row.cells:
                    cell_identity = id(cell._tc)
                    if cell_identity not in visited_cells:
                        visited_cells.add(cell_identity)
                        yield from _iter_paragraphs(cell)


def _normalize_heading(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text.casefold())
    without_accents = "".join(
        character for character in normalized if not unicodedata.combining(character)
    )
    return re.sub(r"[^a-z0-9]+", " ", without_accents).strip()


def _section_for_heading(text: str) -> str | None:
    heading, separator, value = text.partition(":")
    candidates = [_normalize_heading(text)]
    if separator and value.strip():
        candidates.append(_normalize_heading(heading))
    for candidate in candidates:
        for section, headings in SECTION_HEADINGS.items():
            if candidate in headings:
                return section
        if candidate.startswith("a competencias con experiencia practica"):
            return "skills"
    return None


def _is_unclassified_heading(paragraph: Paragraph, text: str) -> bool:
    normalized = _normalize_heading(text)
    heading_prefix = _normalize_heading(text.split(":", maxsplit=1)[0])
    if normalized in UNCLASSIFIED_HEADINGS or heading_prefix in UNCLASSIFIED_HEADINGS:
        return True

    style_name = paragraph.style.name.casefold() if paragraph.style else ""
    is_primary_heading = style_name.startswith(("heading 1", "heading1", "titulo 1", "título 1"))
    is_uppercase_heading = text.isupper() and len(text.split()) > 1
    return is_primary_heading or is_uppercase_heading


def _is_bullet(paragraph: Paragraph, text: str) -> bool:
    style_name = paragraph.style.name.casefold() if paragraph.style else ""
    paragraph_properties = paragraph._p.pPr
    has_numbering = (
        paragraph_properties is not None
        and paragraph_properties.numPr is not None
    )
    has_bullet_prefix = bool(re.match(r"^\s*(?:[-*•▪]\s+|\d+[.)]\s+)", text))
    return "list" in style_name or has_numbering or has_bullet_prefix


def _is_contact_data(text: str) -> bool:
    normalized_prefix = _normalize_heading(text.split(":", maxsplit=1)[0])
    contact_labels = {
        "nombre",
        "nombre completo",
        "ubicacion",
        "location",
        "telefono",
        "phone",
        "correo electronico",
        "correo",
        "email",
        "e mail",
        "github",
        "linkedin",
        "portafolio web",
        "portafolio",
        "portfolio",
        "website",
    }
    return (
        normalized_prefix in contact_labels
        or bool(re.search(r"\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b", text, re.IGNORECASE))
        or bool(re.search(r"https?://\S+", text, re.IGNORECASE))
        or bool(re.fullmatch(r"\+?[\d(][\d\s().-]{6,}", text))
    )


def extract_docx_preview(data: bytes) -> CVImportPreview:
    document = Document(BytesIO(data))
    preview = CVImportPreview()
    current_section = "preamble"
    detected_sections: set[str] = set()

    for paragraph in _iter_paragraphs(document):
        text = paragraph.text.strip()
        if not text:
            continue

        section = _section_for_heading(text)
        if section:
            current_section = section
            detected_sections.add(section)
            heading_value = text.partition(":")[2].strip()
            if heading_value:
                lines: list[ExtractedLine] = getattr(preview, section)
                lines.append(
                    ExtractedLine(
                        text=heading_value,
                        is_bullet=_is_bullet(paragraph, heading_value),
                    )
                )
            continue
        if _is_unclassified_heading(paragraph, text):
            normalized = _normalize_heading(text)
            heading_prefix = _normalize_heading(text.split(":", maxsplit=1)[0])
            if (
                current_section == "preamble"
                and not detected_sections
                and text.isupper()
                and normalized not in UNCLASSIFIED_HEADINGS
                and heading_prefix not in UNCLASSIFIED_HEADINGS
            ):
                preview.preamble.append(ExtractedLine(text=text))
                continue
            current_section = "unclassified"
            preview.unclassified.append(ExtractedLine(text=text))
            continue

        if current_section == "contact" and not _is_contact_data(text):
            current_section = "summary"
            detected_sections.add("summary")

        lines: list[ExtractedLine] = getattr(preview, current_section)
        lines.append(ExtractedLine(text=text, is_bullet=_is_bullet(paragraph, text)))

    preview.detected_sections = sorted(detected_sections)
    return preview


def build_profile_extraction_text(preview: CVImportPreview) -> str:
    sections: list[tuple[str, list[ExtractedLine]]] = [
        ("Titular profesional", preview.preamble[1:]),
        ("Resumen", preview.summary),
        ("Habilidades", preview.skills),
        ("Experiencia", preview.experience),
        ("Educación", preview.education),
        ("Certificaciones", preview.certifications),
        ("Proyectos", preview.projects),
        ("Idiomas", preview.languages),
    ]
    lines: list[str] = []
    for label, section_lines in sections:
        content = [
            _professional_line_text(line)
            for line in section_lines
            if not _contains_private_contact_data(line.text)
        ]
        content = [text for text in content if text]
        if content:
            lines.extend((f"{label}:", *content))

    reference_section_present = any(
        _normalize_heading(line.text) in {"references", "referencias"}
        for line in preview.unclassified
    )
    if not reference_section_present:
        additional_lines = [
            _professional_line_text(line)
            for line in preview.unclassified
            if not _contains_private_contact_data(line.text)
        ]
        additional_lines = [text for text in additional_lines if text]
        if additional_lines:
            lines.extend(("Información adicional:", *additional_lines))

    return "\n".join(lines)


def _professional_line_text(line: ExtractedLine) -> str:
    text = line.text.strip()
    if line.is_bullet and not re.match(r"^\s*(?:[-*•▪]\s+|\d+[.)]\s+)", text):
        text = f"- {text}"
    return text


def _contains_private_contact_data(text: str) -> bool:
    return _is_contact_data(text) or bool(
        re.search(r"\+?\d[\d\s().-]{6,}\d", text)
    )


def extract_job_docx_preview(data: bytes) -> JobImportPreview:
    document = Document(BytesIO(data))
    lines = [
        ExtractedLine(text=paragraph.text.strip(), is_bullet=_is_bullet(paragraph, paragraph.text.strip()))
        for paragraph in _iter_paragraphs(document)
        if paragraph.text.strip()
    ]
    job_title: str | None = None
    company_name: str | None = None
    detected_sections: set[str] = set()
    required_skills: list[str] = []
    seen_required_skills: set[str] = set()
    current_section: str | None = None

    for index, line in enumerate(lines):
        normalized_line = _normalize_heading(line.text)
        section = JOB_SECTION_HEADINGS.get(normalized_line)
        if section:
            current_section = section
            detected_sections.add(section)
        elif line.is_bullet and current_section == "technical_skills":
            for skill in _split_skill_terms(line.text):
                if skill.casefold() not in seen_required_skills:
                    required_skills.append(skill)
                    seen_required_skills.add(skill.casefold())
        if not job_title and _normalize_heading(line.text) in JOB_TITLE_HEADINGS:
            for candidate in lines[index + 1 :]:
                if candidate.text.strip():
                    job_title = candidate.text.strip()
                    break
        label, separator, value = line.text.partition(":")
        normalized_label = _normalize_heading(label)
        if separator and normalized_label in JOB_TITLE_HEADINGS and value.strip():
            job_title = value.strip()
            detected_sections.add("job_title")
        elif separator and normalized_label in {"empresa", "company", "organizacion", "organization"}:
            company_name = value.strip() or None

    raw_description = "\n".join(
        line.text
        if not line.is_bullet
        or re.match(r"^\s*(?:[-*•▪]\s+|\d+[.)]\s+)", line.text)
        else f"- {line.text}"
        for line in lines
    )
    if not raw_description:
        raise ValueError("El documento DOCX no contiene texto")
    return JobImportPreview(
        job_title=job_title,
        company_name=company_name,
        raw_description=raw_description,
        required_skills=required_skills,
        detected_sections=sorted(detected_sections),
    )


def _split_skill_terms(text: str) -> list[str]:
    category, separator, details = text.partition(":")
    candidates = [category] if separator else []
    candidates.extend(re.split(r";|,(?![^()]*\))", details if separator else text))
    result: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        skill = re.sub(
            r"\s+",
            " ",
            candidate.strip(" \t\r\n.;:").replace(",", " / "),
        )
        if skill and skill.casefold() not in seen:
            result.append(skill)
            seen.add(skill.casefold())
    return result
