from __future__ import annotations

import os
import zipfile
from io import BytesIO
from pathlib import Path

from dotenv import load_dotenv
from docx.opc.exceptions import PackageNotFoundError
from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from lxml.etree import XMLSyntaxError
from starlette.concurrency import run_in_threadpool

from .ai_engine import (
    LLMProviderError,
    OllamaTailoringEngine,
    TailoringEngine,
    build_source_catalog,
)
from .generator import build_tailored_result, generate_docx_bytes, generate_pdf_bytes
from .importer import (
    build_profile_extraction_text,
    extract_docx_preview,
    extract_job_docx_preview,
)
from .matcher import FastEmbedEmbedder, SemanticMatcher
from .schemas import (
    BulletReference,
    BulletMatch,
    CVImportPreview,
    ExportRequest,
    JobImportPreview,
    MasterProfile,
    MatchResult,
    TailorRequest,
    TailoredCvResult,
)

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

MAX_DOCX_IMPORT_BYTES = 10 * 1024 * 1024


async def _read_docx_upload(request: Request, empty_detail: str) -> bytes:
    content_length = request.headers.get("content-length")
    if (
        content_length
        and content_length.isdigit()
        and int(content_length) > MAX_DOCX_IMPORT_BYTES
    ):
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="El archivo DOCX supera el límite de 10 MB.",
        )

    data = await request.body()
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=empty_detail,
        )
    if len(data) > MAX_DOCX_IMPORT_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="El archivo DOCX supera el límite de 10 MB.",
        )
    if not zipfile.is_zipfile(BytesIO(data)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo no es un DOCX válido.",
        )
    return data


def _match_from_tailored_result(
    profile: MasterProfile,
    result: TailoredCvResult,
    selected_bullets: list[BulletReference] | None,
) -> MatchResult:
    if result.summary_source != profile.summary:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El resumen de origen ya no coincide con el perfil maestro.",
        )

    source_catalog = build_source_catalog(profile)
    if any(
        source_catalog.get(item.source_id) != item.text
        for item in result.summary_evidence
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="La evidencia del resumen no coincide con el perfil maestro.",
        )
    if (
        result.content.summary
        and result.content.summary != profile.summary
        and not result.summary_evidence
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El resumen adaptado debe incluir evidencia del perfil maestro.",
        )
    if any(skill not in profile.skills for skill in result.content.skills):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El resultado contiene habilidades que no están en el perfil maestro.",
        )

    available_bullets: dict[tuple[int, int], BulletMatch] = {}
    for item in result.matched_bullets:
        reference = (item.experience_index, item.bullet_index)
        if reference in available_bullets:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="El resultado contiene viñetas repetidas.",
            )
        try:
            source_text = profile.experiences[item.experience_index].bullets[item.bullet_index]
        except IndexError as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="El resultado hace referencia a una viñeta inexistente.",
            ) from error
        if item.text != source_text:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Una viñeta no coincide con el texto fuente del perfil.",
            )
        available_bullets[reference] = item

    if selected_bullets is None:
        selected_references = set(available_bullets)
    else:
        selected_references = {
            (item.experience_index, item.bullet_index)
            for item in selected_bullets
        }
        if len(selected_references) != len(selected_bullets):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="La selección contiene viñetas repetidas.",
            )
        if selected_references - available_bullets.keys():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="La selección contiene viñetas que no están en el resultado.",
            )

    requirements = [
        *result.matched_keywords,
        *result.missing_keywords,
    ]
    score = (
        round(len(result.matched_keywords) / len(requirements) * 100, 2)
        if requirements
        else 0.0
    )
    return MatchResult(
        initial_match_score=score,
        keyword_match={
            "matched": result.matched_keywords,
            "missing": result.missing_keywords,
        },
        matched_bullets=[
            item
            for reference, item in available_bullets.items()
            if reference in selected_references
        ],
        matched_skills=result.content.skills,
        tailored_summary=result.content.summary,
        summary_evidence=result.summary_evidence,
    )


def create_app(matcher: TailoringEngine | None = None) -> FastAPI:
    application = FastAPI(
        title="ATS CV Tailor Engine",
        version="1.0.0",
        description="Motor local con asistencia de IA para adaptar CVs a vacantes.",
    )
    profile_extractor: OllamaTailoringEngine | None = None
    if matcher is None:
        provider = os.getenv("CV_AI_PROVIDER", "ollama").strip().casefold()
        if provider == "ollama":
            active_matcher = OllamaTailoringEngine(
                base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
                model_name=os.getenv("OLLAMA_MODEL", "gemma3:4b"),
                timeout_seconds=float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "180")),
            )
            profile_extractor = active_matcher
        elif provider == "fastembed":
            model_name = os.getenv(
                "FASTEMBED_MODEL",
                "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
            )
            cache_dir = os.getenv("FASTEMBED_CACHE_PATH")
            active_matcher = SemanticMatcher(
                embedder=FastEmbedEmbedder(model_name=model_name, cache_dir=cache_dir)
            )
        else:
            raise ValueError(
                "CV_AI_PROVIDER debe ser «ollama» o «fastembed»."
            )
    else:
        active_matcher = matcher
        if isinstance(active_matcher, OllamaTailoringEngine):
            profile_extractor = active_matcher
    application.state.matcher = active_matcher

    origins = [
        origin.strip()
        for origin in os.getenv(
            "ATS_CORS_ORIGINS",
            "http://localhost:5500,http://127.0.0.1:5500",
        ).split(",")
        if origin.strip()
    ]
    if origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
        )

    @application.get("/health", status_code=status.HTTP_200_OK)
    def health_check() -> dict[str, str]:
        response: dict[str, str] = {
            "status": "ok",
            "engine": active_matcher.provider_name,
        }
        model_name = getattr(active_matcher, "model_name", None)
        if model_name:
            response["model"] = model_name
        return response

    @application.post("/api/cv/import", response_model=CVImportPreview)
    async def import_cv_endpoint(request: Request) -> CVImportPreview:
        data = await _read_docx_upload(
            request,
            "Selecciona un archivo DOCX para importar.",
        )

        try:
            preview = extract_docx_preview(data)
        except (
            PackageNotFoundError,
            zipfile.BadZipFile,
            XMLSyntaxError,
            KeyError,
            ValueError,
        ) as error:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No se pudo leer el documento DOCX. Verifica que no esté dañado.",
            ) from error
        profile_text = build_profile_extraction_text(preview)
        if profile_text and profile_extractor is not None:
            try:
                suggestion = await run_in_threadpool(
                    profile_extractor.extract_master_profile,
                    profile_text,
                )
            except LLMProviderError as error:
                preview.profile_import_error = str(error)
            else:
                if any(
                    (
                        suggestion.headline,
                        suggestion.summary,
                        suggestion.years_of_experience,
                        suggestion.primary_industry,
                        suggestion.skills,
                        suggestion.experiences,
                        suggestion.education,
                        suggestion.certifications,
                        suggestion.projects,
                        suggestion.languages,
                    )
                ):
                    preview.profile_suggestion = suggestion
                else:
                    preview.profile_import_error = (
                        "Ollama no encontró contenido profesional para rellenar el perfil."
                    )
        elif profile_text:
            preview.profile_import_error = (
                "La extracción con IA requiere CV_AI_PROVIDER=ollama; "
                "se aplicó la importación por reglas."
            )
        return preview

    @application.post("/api/job/import", response_model=JobImportPreview)
    async def import_job_endpoint(request: Request) -> JobImportPreview:
        data = await _read_docx_upload(
            request,
            "Selecciona un documento DOCX para importar.",
        )

        try:
            preview = extract_job_docx_preview(data)
        except (
            PackageNotFoundError,
            zipfile.BadZipFile,
            XMLSyntaxError,
            KeyError,
            ValueError,
        ) as error:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No se pudo leer el documento DOCX. Verifica que no esté dañado.",
            ) from error
        return preview

    @application.post(
        "/api/cv/tailor",
        response_model=TailoredCvResult,
    )
    def tailor_cv_endpoint(payload: TailorRequest) -> TailoredCvResult:
        try:
            match = active_matcher.match(
                payload.master_profile,
                payload.job_description,
            )
        except LLMProviderError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(error),
            ) from error
        except ValueError as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(error),
            ) from error
        response = build_tailored_result(payload.master_profile, match)
        return response

    @application.post("/api/cv/export")
    def export_cv_endpoint(payload: ExportRequest) -> Response:
        match = _match_from_tailored_result(
            payload.master_profile,
            payload.tailored_result,
            payload.selected_bullets,
        )
        result = build_tailored_result(payload.master_profile, match)

        if payload.format == "pdf":
            try:
                content = generate_pdf_bytes(result, payload.pii_profile)
            except (ImportError, OSError, RuntimeError) as error:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=(
                        "No se pudo generar el PDF. Instala las dependencias nativas "
                        "de WeasyPrint o descarga el CV en formato DOCX."
                    ),
                ) from error
            media_type = "application/pdf"
            filename = "CV_Adaptado_ATS.pdf"
        else:
            content = generate_docx_bytes(result, payload.pii_profile)
            media_type = (
                "application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document"
            )
            filename = "CV_Adaptado_ATS.docx"

        response = Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
        return response

    frontend_directory = Path(__file__).resolve().parent.parent / "frontend"
    application.mount(
        "/",
        StaticFiles(directory=frontend_directory, html=True),
        name="frontend",
    )

    return application


app = create_app()
