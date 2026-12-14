from __future__ import annotations

from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, JsonValue, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExtractedLine(StrictModel):
    text: str
    is_bullet: bool = False


class CVImportPreview(StrictModel):
    preamble: list[ExtractedLine] = Field(default_factory=list)
    contact: list[ExtractedLine] = Field(default_factory=list)
    summary: list[ExtractedLine] = Field(default_factory=list)
    skills: list[ExtractedLine] = Field(default_factory=list)
    experience: list[ExtractedLine] = Field(default_factory=list)
    education: list[ExtractedLine] = Field(default_factory=list)
    certifications: list[ExtractedLine] = Field(default_factory=list)
    projects: list[ExtractedLine] = Field(default_factory=list)
    languages: list[ExtractedLine] = Field(default_factory=list)
    unclassified: list[ExtractedLine] = Field(default_factory=list)
    detected_sections: list[str] = Field(default_factory=list)
    profile_suggestion: MasterProfile | None = None
    profile_import_error: str | None = None


class JobImportPreview(StrictModel):
    job_title: str | None = None
    company_name: str | None = None
    raw_description: str
    required_skills: list[str] = Field(default_factory=list)
    detected_sections: list[str] = Field(default_factory=list)


class PIIProfile(StrictModel):
    """Datos identificables separados del documento maestro."""

    full_name: str = Field(min_length=1)
    email: str = Field(min_length=1)
    phone: str | None = None
    location_text: str | None = None
    linkedin_url: str | None = None
    portfolio_url: str | None = None
    github_url: str | None = None


class Certification(StrictModel):
    name: str = Field(min_length=1)


class Education(StrictModel):
    id: str | None = None
    institution: str = Field(min_length=1)
    degree: str | None = None
    field: str | None = None
    start_year: int | None = None
    end_year: int | None = None


class ProjectLink(StrictModel):
    label: str = Field(min_length=1, max_length=80)
    url: AnyHttpUrl


class Project(StrictModel):
    id: str | None = None
    name: str = Field(min_length=1)
    description: str | None = None
    highlights: list[str] = Field(default_factory=list)
    tech_stack: list[str] = Field(default_factory=list)
    links: list[ProjectLink] = Field(default_factory=list)

    @field_validator("highlights", "tech_stack")
    @classmethod
    def validate_text_lists(cls, value: list[str]) -> list[str]:
        return [item for item in value if item and item.strip()]


class Language(StrictModel):
    language: str = Field(min_length=1)
    proficiency: str | None = None


class Experience(StrictModel):
    id: str | None = None
    role: str = Field(min_length=1)
    company: str = Field(min_length=1)
    industry: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    is_current: bool = False
    bullets: list[str] = Field(default_factory=list)
    skills_used: list[str] = Field(default_factory=list)

    @field_validator("bullets", "skills_used")
    @classmethod
    def validate_text_lists(cls, value: list[str]) -> list[str]:
        return [item for item in value if item and item.strip()]


class MasterProfile(StrictModel):
    """Fuente única de verdad no-PII usada por el emparejador."""

    headline: str | None = None
    summary: str | None = None
    years_of_experience: float = Field(default=0, ge=0)
    primary_industry: str | None = None
    skills: list[str] = Field(default_factory=list)
    experiences: list[Experience] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    certifications: list[Certification] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    languages: list[Language] = Field(default_factory=list)

    @field_validator("skills")
    @classmethod
    def validate_skills(cls, value: list[str]) -> list[str]:
        return [item for item in value if item and item.strip()]


CVImportPreview.model_rebuild()


class JobDescription(StrictModel):
    job_title: str = Field(min_length=1)
    company_name: str | None = None
    raw_description: str = Field(min_length=1)
    extracted_keywords: list[str] = Field(default_factory=list)
    required_skills: list[str] = Field(default_factory=list)
    organization_id: str | None = None

    @field_validator("raw_description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("raw_description no puede estar vacío")
        return value

    @field_validator("extracted_keywords", "required_skills")
    @classmethod
    def validate_keyword_lists(cls, value: list[str]) -> list[str]:
        return [item for item in value if item and item.strip()]


class KeywordMatch(StrictModel):
    matched: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)


class BulletMatch(StrictModel):
    experience_index: int = Field(ge=0)
    bullet_index: int = Field(ge=0)
    text: str = Field(min_length=1)
    score: float = Field(ge=0, le=1)
    tailored_text: str | None = Field(default=None, max_length=2000)


class SourceEvidence(StrictModel):
    source_id: str = Field(min_length=1)
    text: str = Field(min_length=1)


class MatchResult(StrictModel):
    initial_match_score: float = Field(ge=0, le=100)
    keyword_match: KeywordMatch
    matched_bullets: list[BulletMatch] = Field(default_factory=list)
    matched_skills: list[str] = Field(default_factory=list)
    tailored_summary: str | None = None
    summary_evidence: list[SourceEvidence] = Field(default_factory=list)


class TailoredExperience(StrictModel):
    role: str
    company: str
    industry: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    is_current: bool = False
    bullets: list[str] = Field(default_factory=list)


class TailoredProfile(StrictModel):
    headline: str | None = None
    summary: str | None = None
    skills: list[str] = Field(default_factory=list)
    experiences: list[TailoredExperience] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    certifications: list[Certification] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    languages: list[Language] = Field(default_factory=list)


class TailorRequest(StrictModel):
    master_profile: MasterProfile
    job_description: JobDescription


class BulletReference(StrictModel):
    experience_index: int = Field(ge=0)
    bullet_index: int = Field(ge=0)


class TailoredCvResult(StrictModel):
    initial_match_score: float = Field(ge=0, le=100)
    matched_keywords: list[str] = Field(default_factory=list)
    missing_keywords: list[str] = Field(default_factory=list)
    matched_bullets: list[BulletMatch] = Field(default_factory=list)
    content: TailoredProfile
    summary_source: str | None = None
    summary_evidence: list[SourceEvidence] = Field(default_factory=list)


class ExportRequest(TailorRequest):
    pii_profile: PIIProfile
    tailored_result: TailoredCvResult
    format: Literal["pdf", "docx"] = "pdf"
    selected_bullets: list[BulletReference] | None = None


def master_profile_from_json(data: str | JsonValue) -> MasterProfile:
    """Valida un perfil maestro desde texto JSON o un valor JSON decodificado."""
    if isinstance(data, str):
        profile = MasterProfile.model_validate_json(data)
    else:
        profile = MasterProfile.model_validate(data)
    return profile


def job_description_from_json(data: str | JsonValue) -> JobDescription:
    """Valida una vacante desde texto JSON o un valor JSON decodificado."""
    if isinstance(data, str):
        job = JobDescription.model_validate_json(data)
    else:
        job = JobDescription.model_validate(data)
    return job
