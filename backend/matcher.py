from __future__ import annotations

from .schemas import JobDescription, MasterCV
from .validators import (
    build_adaptation_report,
    extract_job_keywords,
    keyword_status,
    normalize_tokens,
)

__all__ = [
    "build_adaptation_report",
    "extract_job_keywords",
    "keyword_status",
    "normalize_tokens",
]


def match_job_keywords(job: JobDescription, cv: MasterCV) -> tuple[list[str], list[str]]:
    """Compatibilidad: devuelve palabras clave coincidentes y faltantes sin alterar el CV."""
    return keyword_status(job, cv)
