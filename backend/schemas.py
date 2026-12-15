from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, JsonValue, field_validator


def _empty_to_none(value: object) -> object:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


OptionalText = Annotated[str | None, BeforeValidator(_empty_to_none)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("*", mode="after")
    @classmethod
    def _clean_string_lists(cls, value: object) -> object:
        if isinstance(value, list) and all(isinstance(item, str) for item in value):
            return [item for item in (part.strip() for part in value) if item]
        return value


class DatoAdicional(StrictModel):
    etiqueta: str = Field(min_length=1)
    valor: str = Field(min_length=1)


class DatosPersonales(StrictModel):
    nombre_completo: OptionalText
    titular: OptionalText
    email: OptionalText
    telefono: OptionalText
    ubicacion: OptionalText
    linkedin: OptionalText
    github: OptionalText
    portafolio: OptionalText
    otros: list[DatoAdicional]


class Experiencia(StrictModel):
    """Un puesto del CV. Los logros son todas las viñetas o líneas de responsabilidad."""

    id: str = ""
    puesto: OptionalText
    empresa: OptionalText
    ubicacion: OptionalText
    fecha_inicio: OptionalText
    fecha_fin: OptionalText
    actual: bool
    logros: list[str]
    tecnologias: list[str]


class Educacion(StrictModel):
    id: str = ""
    institucion: OptionalText
    titulo: OptionalText
    area: OptionalText
    fecha_inicio: OptionalText
    fecha_fin: OptionalText
    detalles: list[str]


class Idioma(StrictModel):
    idioma: str = Field(min_length=1)
    nivel: OptionalText


class Certificacion(StrictModel):
    id: str = ""
    nombre: str = Field(min_length=1)
    emisor: OptionalText
    fecha: OptionalText
    detalles: list[str]


class SeccionAdicional(StrictModel):
    id: str = ""
    titulo: str = Field(min_length=1)
    contenido: list[str]


class MasterCV(StrictModel):
    """JSON Maestro Universal: misma estructura para extracción y adaptación."""

    datos_personales: DatosPersonales
    resumen: OptionalText
    experiencia: list[Experiencia]
    educacion: list[Educacion]
    habilidades: list[str]
    idiomas: list[Idioma]
    certificaciones: list[Certificacion]
    secciones_adicionales: list[SeccionAdicional]


class AdaptedExperience(StrictModel):
    """Solo los logros editables de una experiencia, identificada por su id."""

    id: str = Field(min_length=1)
    logros: list[str]


class AdaptationDraft(StrictModel):
    """Respuesta ligera de la adaptación: únicamente resumen y logros."""

    resumen: OptionalText
    experiencia: list[AdaptedExperience]


class JobDescription(StrictModel):
    job_title: str = Field(min_length=1)
    company_name: OptionalText = None
    raw_description: str = Field(min_length=1)
    extracted_keywords: list[str] = Field(default_factory=list)
    required_skills: list[str] = Field(default_factory=list)
    organization_id: OptionalText = None

    @field_validator("raw_description", "job_title")
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("La descripción y el puesto de la vacante no pueden estar vacíos")
        return value


class ExtractionSummary(StrictModel):
    formato: str
    paginas: int = Field(ge=0)
    bloques: int = Field(ge=0)
    advertencias: list[str] = Field(default_factory=list)


class CVImportResponse(StrictModel):
    master_cv: MasterCV
    extraccion: ExtractionSummary


class JobImportPreview(StrictModel):
    job_title: OptionalText = None
    company_name: OptionalText = None
    raw_description: str
    required_skills: list[str] = Field(default_factory=list)
    detected_sections: list[str] = Field(default_factory=list)


class AdaptationReport(StrictModel):
    puntaje_afinidad: float = Field(ge=0, le=100)
    palabras_clave_coincidentes: list[str] = Field(default_factory=list)
    palabras_clave_faltantes: list[str] = Field(default_factory=list)
    advertencias: list[str] = Field(default_factory=list)
    reintentos: int = Field(default=0, ge=0)


class TailorRequest(StrictModel):
    master_cv: MasterCV
    job_description: JobDescription


class TailorResponse(StrictModel):
    cv_adaptado: MasterCV
    informe: AdaptationReport


class ExportRequest(StrictModel):
    master_cv: MasterCV
    cv_adaptado: MasterCV
    format: Literal["pdf", "docx"] = "pdf"


def master_cv_from_json(data: str | JsonValue) -> MasterCV:
    """Valida un CV maestro desde texto JSON o un valor JSON decodificado."""
    if isinstance(data, str):
        cv = MasterCV.model_validate_json(data)
    else:
        cv = MasterCV.model_validate(data)
    return cv


def job_description_from_json(data: str | JsonValue) -> JobDescription:
    """Valida una vacante desde texto JSON o un valor JSON decodificado."""
    if isinstance(data, str):
        job = JobDescription.model_validate_json(data)
    else:
        job = JobDescription.model_validate(data)
    return job
