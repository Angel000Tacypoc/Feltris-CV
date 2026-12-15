from __future__ import annotations

import re
import unicodedata
from copy import deepcopy
from typing import Any

from .document_extractor import ExtractedDocument
from .schemas import AdaptationDraft, AdaptationReport, JobDescription, MasterCV

_SECTION_LABEL_TOKENS = {
    "about",
    "academic",
    "academica",
    "apellido",
    "apellidos",
    "certificaciones",
    "certificates",
    "certifications",
    "celular",
    "competencias",
    "completo",
    "contacto",
    "contact",
    "correo",
    "curriculum",
    "cv",
    "datos",
    "direccion",
    "educacion",
    "education",
    "electronico",
    "email",
    "experience",
    "experiencia",
    "formacion",
    "github",
    "habilidades",
    "hoja",
    "idiomas",
    "informacion",
    "intereses",
    "languages",
    "linkedin",
    "mail",
    "nombre",
    "perfil",
    "personales",
    "portfolio",
    "portafolio",
    "projects",
    "proyectos",
    "profesional",
    "references",
    "referencias",
    "resumen",
    "skills",
    "sobre",
    "summary",
    "telefono",
    "ubicacion",
    "vida",
    "vitae",
    "web",
    "website",
}
_STOP_WORDS = {
    # Español
    "al",
    "como",
    "con",
    "cuando",
    "de",
    "del",
    "desde",
    "donde",
    "el",
    "en",
    "entre",
    "es",
    "esta",
    "estas",
    "este",
    "estos",
    "esto",
    "hasta",
    "la",
    "las",
    "le",
    "lo",
    "los",
    "mas",
    "muy",
    "no",
    "o",
    "para",
    "pero",
    "por",
    "que",
    "se",
    "sin",
    "sobre",
    "su",
    "sus",
    "tambien",
    "una",
    "unas",
    "uno",
    "unos",
    "y",
    "ya",
    # Inglés
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "been",
    "being",
    "but",
    "by",
    "can",
    "could",
    "do",
    "does",
    "did",
    "for",
    "from",
    "had",
    "has",
    "have",
    "he",
    "her",
    "his",
    "if",
    "in",
    "into",
    "is",
    "it",
    "its",
    "may",
    "might",
    "must",
    "my",
    "of",
    "on",
    "or",
    "our",
    "shall",
    "she",
    "should",
    "so",
    "than",
    "that",
    "the",
    "their",
    "then",
    "these",
    "they",
    "this",
    "those",
    "to",
    "was",
    "were",
    "we",
    "will",
    "with",
    "would",
    "you",
    "your",
}


def normalize_master_cv_ids(cv: MasterCV) -> MasterCV:
    """Asigna identificadores deterministas por orden de aparición."""
    data = cv.model_dump()
    for index, item in enumerate(data["experiencia"], start=1):
        item["id"] = f"exp_{index}"
    for index, item in enumerate(data["educacion"], start=1):
        item["id"] = f"edu_{index}"
    for index, item in enumerate(data["certificaciones"], start=1):
        item["id"] = f"cert_{index}"
    for index, item in enumerate(data["secciones_adicionales"], start=1):
        item["id"] = f"extra_{index}"
    return MasterCV.model_validate(data)


def _normalize_word(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(character for character in decomposed if not unicodedata.combining(character))


def normalize_tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9+#]+", _normalize_word(text))
        if len(token) >= 2
    }


def leaf_strings(value: Any) -> list[str]:
    """Devuelve todas las cadenas con contenido de un modelo o estructura JSON."""
    result: list[str] = []

    def visit(item: Any) -> None:
        if isinstance(item, str):
            stripped = item.strip()
            if stripped:
                result.append(stripped)
        elif isinstance(item, dict):
            for child in item.values():
                visit(child)
        elif isinstance(item, list | tuple):
            for child in item:
                visit(child)

    visit(value)
    return result


def cv_text(cv: MasterCV) -> str:
    return "\n".join(leaf_strings(cv.model_dump()))


MIN_BLOCK_TOKEN_COVERAGE = 0.85
RECOVERED_BLOCKS_SECTION_TITLE = "Información adicional recuperada"


def significant_tokens(text: str) -> set[str]:
    """Palabras clave útiles de un bloque: minúsculas, sin acentos ni etiquetas."""
    return {
        token
        for token in normalize_tokens(text)
        if token not in _SECTION_LABEL_TOKENS and token not in _STOP_WORDS
    }


def block_token_coverage(text: str, master_tokens: set[str]) -> float:
    """Fracción de palabras significativas del bloque presentes en el JSON."""
    tokens = significant_tokens(text)
    if not tokens:
        return 1.0
    return len(tokens & master_tokens) / len(tokens)


def find_unrepresented_blocks(
    document: ExtractedDocument,
    cv: MasterCV,
    *,
    threshold: float = MIN_BLOCK_TOKEN_COVERAGE,
) -> list[str]:
    """Bloques cuya cobertura léxica en el JSON maestro no alcanza el umbral.

    No se exige el bloque como substring literal: la puntuación, las
    mayúsculas, las tildes y que una lista se haya separado en elementos
    individuales no penalizan. Solo cuenta qué proporción de las palabras
    significativas de cada bloque aparece en cualquier campo del JSON.
    """
    if not 0 <= threshold <= 1:
        raise ValueError("El umbral de cobertura debe estar entre 0 y 1")
    master_tokens = normalize_tokens(cv_text(cv))
    missing: list[str] = []
    for block in document.bloques:
        if block.kind == "heading":
            continue
        text = block.text.strip()
        if not text:
            continue
        ratio = block_token_coverage(text, master_tokens)
        # La tolerancia evita que un 17/20 exacto quede fuera por redondeo binario.
        if ratio + 1e-9 < threshold:
            missing.append(text)
    return missing


def append_missing_blocks(
    cv: MasterCV,
    missing_blocks: list[str],
    *,
    section_title: str = RECOVERED_BLOCKS_SECTION_TITLE,
) -> MasterCV:
    """Recupera bloques omitidos en `secciones_adicionales`, sin llamar a la IA.

    Conserva el texto original de cada bloque, evita duplicados exactos y
    reutiliza la sección de recuperación si el modelo ya la generó.
    """
    cleaned: list[str] = []
    seen: set[str] = set()
    for block in missing_blocks:
        text = block.strip()
        key = text.casefold()
        if text and key not in seen:
            cleaned.append(text)
            seen.add(key)
    if not cleaned:
        return normalize_master_cv_ids(cv)

    data = cv.model_dump()
    sections = data["secciones_adicionales"]
    target = next(
        (
            section
            for section in sections
            if _normalize_word(section["titulo"]) == _normalize_word(section_title)
        ),
        None,
    )
    if target is None:
        target = {"id": "", "titulo": section_title, "contenido": []}
        sections.append(target)

    existing = {item.strip().casefold() for item in target["contenido"]}
    target["contenido"].extend(text for text in cleaned if text.casefold() not in existing)
    return normalize_master_cv_ids(MasterCV.model_validate(data))


def recover_missing_blocks(
    document: ExtractedDocument,
    cv: MasterCV,
    *,
    threshold: float = MIN_BLOCK_TOKEN_COVERAGE,
) -> tuple[MasterCV, list[str]]:
    """Devuelve el CV con los bloques por debajo del umbral ya recuperados."""
    missing = find_unrepresented_blocks(document, cv, threshold=threshold)
    return append_missing_blocks(cv, missing), missing


def _strip_ids(data: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
    result = deepcopy(data)
    for key in keys:
        for item in result.get(key, []):
            if isinstance(item, dict):
                item.pop("id", None)
    return result


def adaptation_violations(master: MasterCV, candidate: MasterCV) -> list[str]:
    """Reglas de integridad: solo pueden cambiar resumen y textos de logros."""
    violations: list[str] = []
    master_data = master.model_dump()
    candidate_data = candidate.model_dump()

    if master_data["datos_personales"] != candidate_data["datos_personales"]:
        violations.append("Los datos personales no pueden cambiar durante la adaptación.")
    if master_data["habilidades"] != candidate_data["habilidades"]:
        violations.append("La lista de habilidades debe conservarse completa y en el mismo orden.")
    if _strip_ids(master_data, ("educacion",))["educacion"] != _strip_ids(
        candidate_data, ("educacion",)
    )["educacion"]:
        violations.append("La educación no puede modificarse ni eliminarse.")
    if _strip_ids(master_data, ("certificaciones",))["certificaciones"] != _strip_ids(
        candidate_data, ("certificaciones",)
    )["certificaciones"]:
        violations.append("Las certificaciones no pueden modificarse ni eliminarse.")
    if master_data["idiomas"] != candidate_data["idiomas"]:
        violations.append("Los idiomas no pueden modificarse ni eliminarse.")
    if _strip_ids(master_data, ("secciones_adicionales",))["secciones_adicionales"] != _strip_ids(
        candidate_data, ("secciones_adicionales",)
    )["secciones_adicionales"]:
        violations.append("Las secciones adicionales deben conservarse intactas.")

    if master.resumen and not candidate.resumen:
        violations.append("El resumen no puede quedar vacío porque el perfil maestro tenía resumen.")

    master_experiences = master_data["experiencia"]
    candidate_experiences = candidate_data["experiencia"]
    if len(candidate_experiences) != len(master_experiences):
        violations.append("La cantidad de experiencias debe ser idéntica a la del perfil maestro.")
    for index, master_exp in enumerate(master_experiences):
        if index >= len(candidate_experiences):
            violations.append(f"Falta la experiencia {index + 1} en la respuesta adaptada.")
            continue
        candidate_exp = candidate_experiences[index]
        for field in ("puesto", "empresa", "ubicacion", "fecha_inicio", "fecha_fin", "actual", "tecnologias"):
            if master_exp.get(field) != candidate_exp.get(field):
                violations.append(
                    f"La experiencia {index + 1} cambió el campo «{field}», que debe conservarse."
                )
                break
        master_bullets = master_exp.get("logros", [])
        candidate_bullets = candidate_exp.get("logros", [])
        if len(candidate_bullets) != len(master_bullets):
            violations.append(
                f"La experiencia {index + 1} debe conservar sus {len(master_bullets)} logros."
            )
            continue
        for bullet_index, source_bullet in enumerate(master_bullets):
            if source_bullet.strip() and not candidate_bullets[bullet_index].strip():
                violations.append(
                    f"La experiencia {index + 1}, logro {bullet_index + 1}, no puede quedar vacío."
                )
    return violations


def apply_adaptation_guardrails(
    master: MasterCV,
    candidate: MasterCV,
) -> tuple[MasterCV, list[str]]:
    """Reconstruye el CV adaptado desde el maestro permitiendo solo resumen y logros."""
    warnings: list[str] = []
    data = deepcopy(master.model_dump())

    candidate_summary = (candidate.resumen or "").strip()
    master_summary = (master.resumen or "").strip()
    if candidate_summary:
        data["resumen"] = candidate_summary
    elif master_summary:
        data["resumen"] = master_summary
        warnings.append("El modelo vació el resumen; se restauró el resumen del perfil maestro.")
    else:
        data["resumen"] = None

    candidate_experiences = candidate.experiencia
    if len(candidate_experiences) != len(master.experiencia):
        warnings.append(
            "El modelo devolvió una cantidad distinta de experiencias; "
            "se restauró la estructura completa del perfil maestro."
        )
    for exp_index, master_exp in enumerate(master.experiencia):
        adapted_exp = data["experiencia"][exp_index]
        adapted_bullets = list(master_exp.logros)
        if exp_index >= len(candidate_experiences):
            warnings.append(
                f"El modelo omitió la experiencia {exp_index + 1}; se restauró completa."
            )
        else:
            candidate_bullets = candidate_experiences[exp_index].logros
            if len(candidate_bullets) != len(master_exp.logros):
                warnings.append(
                    f"La experiencia {exp_index + 1} tenía {len(master_exp.logros)} logros y el "
                    f"modelo devolvió {len(candidate_bullets)}; se conservaron todos los originales."
                )
            for bullet_index, source_bullet in enumerate(master_exp.logros):
                candidate_text = (
                    candidate_bullets[bullet_index].strip()
                    if bullet_index < len(candidate_bullets)
                    else ""
                )
                if candidate_text:
                    adapted_bullets[bullet_index] = candidate_text
                elif source_bullet.strip():
                    warnings.append(
                        f"Se restauró el logro {bullet_index + 1} de la experiencia "
                        f"{exp_index + 1} porque el modelo lo dejó vacío."
                    )
        adapted_exp["logros"] = adapted_bullets

    repaired = MasterCV.model_validate(data)
    return normalize_master_cv_ids(repaired), warnings


def merge_adaptation_draft(
    master: MasterCV,
    draft: AdaptationDraft,
) -> tuple[MasterCV, list[str]]:
    """Mezcla resumen y logros adaptados sobre el perfil maestro completo.

    El modelo solo devuelve los campos editables; el servidor conserva intactos
    datos personales, educación, habilidades, idiomas, certificaciones y
    secciones adicionales. El guardarraíl sigue actuando como red de seguridad.
    """
    warnings: list[str] = []
    data = deepcopy(master.model_dump())

    if draft.resumen:
        data["resumen"] = draft.resumen.strip()
    else:
        warnings.append(
            "El modelo no devolvió resumen; se conservó el del perfil maestro."
        )

    by_id = {item.id: item for item in draft.experiencia}
    for index, master_exp in enumerate(master.experiencia):
        draft_exp = by_id.get(master_exp.id)
        if draft_exp is None:
            warnings.append(
                f"El modelo omitió la experiencia {index + 1}; "
                "se conservaron sus logros originales."
            )
            continue
        data["experiencia"][index]["logros"] = list(draft_exp.logros)

    candidate = MasterCV.model_validate(data)
    repaired, guardrail_warnings = apply_adaptation_guardrails(master, candidate)
    return repaired, [*warnings, *guardrail_warnings]


def extract_job_keywords(job: JobDescription) -> list[str]:
    explicit = [*job.required_skills, *job.extracted_keywords]
    result: list[str] = []
    seen: set[str] = set()
    for term in explicit:
        normalized = term.casefold().strip()
        if normalized and normalized not in seen:
            result.append(term.strip())
            seen.add(normalized)
    if result:
        return result

    frequencies: dict[str, int] = {}
    display: dict[str, str] = {}
    for word in re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ][A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9+#.-]{2,}", job.raw_description):
        normalized = _normalize_word(word)
        if not normalized or normalized in _STOP_WORDS or normalized in _SECTION_LABEL_TOKENS:
            continue
        frequencies[normalized] = frequencies.get(normalized, 0) + 1
        display.setdefault(normalized, word)
    ranked = sorted(frequencies.items(), key=lambda item: (-item[1], item[0]))
    return [display[key] for key, _ in ranked[:25]]


def keyword_status(job: JobDescription, cv: MasterCV) -> tuple[list[str], list[str]]:
    cv_tokens = normalize_tokens(cv_text(cv))
    matched: list[str] = []
    missing: list[str] = []
    for keyword in extract_job_keywords(job):
        tokens = normalize_tokens(keyword)
        if tokens and tokens.issubset(cv_tokens):
            matched.append(keyword)
        else:
            missing.append(keyword)
    return matched, missing


def build_adaptation_report(
    job: JobDescription,
    cv: MasterCV,
    warnings: list[str],
    retries: int,
) -> AdaptationReport:
    matched, missing = keyword_status(job, cv)
    total = len(matched) + len(missing)
    score = round(len(matched) / total * 100, 2) if total else 0.0
    return AdaptationReport(
        puntaje_afinidad=score,
        palabras_clave_coincidentes=matched,
        palabras_clave_faltantes=missing,
        advertencias=warnings,
        reintentos=retries,
    )
