from __future__ import annotations

import re
import unicodedata

from .document_extractor import ExtractedDocument, extract_document
from .schemas import JobImportPreview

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
    "responsabilities": "responsibilities",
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
_BULLET_PATTERN = re.compile(r"^\s*(?:[-*•▪]\s+|\d+[.)]\s+)")


def _normalize_heading(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text.casefold())
    without_accents = "".join(
        character for character in normalized if not unicodedata.combining(character)
    )
    return re.sub(r"[^a-z0-9]+", " ", without_accents).strip()


class _JobLine:
    __slots__ = ("text", "is_bullet")

    def __init__(self, text: str, is_bullet: bool) -> None:
        self.text = text
        self.is_bullet = is_bullet


def extract_job_preview(
    data: bytes,
    filename: str | None = None,
    content_type: str | None = None,
) -> JobImportPreview:
    document = extract_document(data, filename, content_type)
    lines: list[_JobLine] = []
    for block in document.bloques:
        for raw_line in block.text.splitlines():
            text = raw_line.strip()
            if not text:
                continue
            is_bullet = block.kind == "bullet" or bool(_BULLET_PATTERN.match(text))
            lines.append(_JobLine(text, is_bullet))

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
        if not job_title and normalized_line in JOB_TITLE_HEADINGS:
            for candidate in lines[index + 1 :]:
                if candidate.text.strip():
                    job_title = candidate.text.strip()
                    break
        label, separator, value = line.text.partition(":")
        normalized_label = _normalize_heading(label)
        if separator and normalized_label in JOB_TITLE_HEADINGS and value.strip():
            job_title = value.strip()
            detected_sections.add("job_title")
        elif separator and normalized_label in {
            "empresa",
            "company",
            "organizacion",
            "organization",
        }:
            company_name = value.strip() or None

    raw_description = "\n".join(
        line.text
        if not line.is_bullet or _BULLET_PATTERN.match(line.text)
        else f"- {line.text}"
        for line in lines
    )
    if not raw_description.strip():
        raise ValueError("El documento de la vacante no contiene texto")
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


def format_extraction_for_job(document: ExtractedDocument) -> str:
    """Utilidad de diagnóstico: texto de la vacante ya separado por bloques."""
    return document.plain_text()
