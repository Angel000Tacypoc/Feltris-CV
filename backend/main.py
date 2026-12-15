from __future__ import annotations

import logging
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .ai_engine import (
    LLMProviderError,
    OllamaTailoringEngine,
    StructuredCVEngine,
)
from .document_extractor import (
    DocumentExtractionError,
    ScannedPdfError,
    extract_document,
    render_pdf_pages_to_png,
)
from .generator import generate_docx_bytes, generate_pdf_bytes
from .importer import extract_job_preview
from .schemas import (
    AdaptationReport,
    CVImportResponse,
    ExportRequest,
    ExtractionSummary,
    JobImportPreview,
    MasterCV,
    TailorRequest,
    TailorResponse,
)
from .validators import (
    adaptation_violations,
    apply_adaptation_guardrails,
    build_adaptation_report,
    normalize_master_cv_ids,
)

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

if not logging.getLogger().handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024


async def _read_upload(request: Request, empty_detail: str) -> bytes:
    content_length = request.headers.get("content-length")
    if (
        content_length
        and content_length.isdigit()
        and int(content_length) > MAX_UPLOAD_BYTES
    ):
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="El archivo supera el límite de 10 MB.",
        )
    data = await request.body()
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=empty_detail)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="El archivo supera el límite de 10 MB.",
        )
    return data


def _upload_filename(request: Request) -> str | None:
    query_name = request.query_params.get("filename")
    if query_name:
        return query_name
    return request.headers.get("x-filename")


def _supports_vision(engine: StructuredCVEngine) -> bool:
    return bool(getattr(engine, "vision_model_name", None)) and callable(
        getattr(engine, "extract_master_cv_from_images", None)
    )


def _log_stage(stage: str, started: float) -> None:
    logger.info("%s: %.1f s", stage, time.perf_counter() - started)


def _consolidate_adaptation(
    master: MasterCV,
    job,
    adapted: MasterCV,
    report: AdaptationReport,
) -> tuple[MasterCV, AdaptationReport]:
    """Aplica el guardarraíl también si el motor inyectado no lo hizo."""
    violations = adaptation_violations(master, adapted)
    if violations:
        repaired, warnings = apply_adaptation_guardrails(master, adapted)
        combined_warnings = [*report.advertencias, *warnings]
        report = build_adaptation_report(
            job,
            repaired,
            combined_warnings,
            retries=report.reintentos,
        )
        return repaired, report
    return normalize_master_cv_ids(adapted), report


def create_app(engine: StructuredCVEngine | None = None) -> FastAPI:
    application = FastAPI(
        title="ATS CV Tailor Engine",
        version="2.0.0",
        description="Flujo de 4 pasos: extracción universal, JSON Maestro, adaptación y renderizado.",
    )
    if engine is None:
        provider = os.getenv("CV_AI_PROVIDER", "ollama").strip().casefold()
        if provider != "ollama":
            raise ValueError(
                "El flujo de 4 pasos requiere CV_AI_PROVIDER=ollama; "
                "fastembed no genera JSON ni adaptaciones."
            )
        active_engine: StructuredCVEngine = OllamaTailoringEngine(
            base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
            model_name=os.getenv("OLLAMA_MODEL", "gemma3:4b"),
            timeout_seconds=float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "420")),
            vision_model_name=os.getenv("OLLAMA_VISION_MODEL") or None,
            num_ctx=int(os.getenv("OLLAMA_NUM_CTX", "16384")),
            max_num_ctx=int(os.getenv("OLLAMA_MAX_NUM_CTX", "16384")),
        )
    else:
        active_engine = engine
    application.state.engine = active_engine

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
            allow_headers=["Content-Type", "X-Filename"],
        )

    @application.get("/health", status_code=status.HTTP_200_OK)
    def health_check() -> dict[str, str]:
        response: dict[str, str] = {
            "status": "ok",
            "engine": active_engine.provider_name,
        }
        model_name = getattr(active_engine, "model_name", None)
        if model_name:
            response["model"] = model_name
        vision_model = getattr(active_engine, "vision_model_name", None)
        if vision_model:
            response["vision_model"] = vision_model
        return response

    @application.post("/api/cv/import", response_model=CVImportResponse)
    async def import_cv_endpoint(request: Request) -> CVImportResponse:
        request_started = time.perf_counter()
        data = await _read_upload(
            request,
            "Selecciona un archivo PDF, DOCX, TXT o Markdown para importar.",
        )
        filename = _upload_filename(request)
        content_type = request.headers.get("content-type")
        try:
            document = await run_in_threadpool(
                extract_document, data, filename, content_type
            )
        except ScannedPdfError as error:
            if not _supports_vision(active_engine):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=str(error),
                ) from error
            try:
                render_started = time.perf_counter()
                images = await run_in_threadpool(
                    render_pdf_pages_to_png, error.pdf_bytes
                )
                _log_stage("Importación: rasterizado del PDF", render_started)
                ai_started = time.perf_counter()
                suggestion = await run_in_threadpool(
                    active_engine.extract_master_cv_from_images, images
                )
                _log_stage("Importación: extracción visual con IA", ai_started)
            except DocumentExtractionError as inner:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=str(inner),
                ) from inner
            except LLMProviderError as inner:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=str(inner),
                ) from inner
            suggestion = normalize_master_cv_ids(suggestion)
            _log_stage("Importación total (visual)", request_started)
            return CVImportResponse(
                master_cv=suggestion,
                extraccion=ExtractionSummary(
                    formato="pdf_visual",
                    paginas=error.pages,
                    bloques=0,
                    advertencias=[
                        "El PDF se procesó como imágenes mediante el modelo visual de Ollama."
                    ],
                ),
            )
        except DocumentExtractionError as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(error),
            ) from error

        _log_stage("Importación: extracción del documento", request_started)
        try:
            ai_started = time.perf_counter()
            suggestion = await run_in_threadpool(
                active_engine.extract_master_cv, document
            )
            _log_stage("Importación: extracción con IA", ai_started)
        except LLMProviderError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(error),
            ) from error
        master_cv = normalize_master_cv_ids(suggestion)
        _log_stage("Importación total", request_started)
        return CVImportResponse(
            master_cv=master_cv,
            extraccion=ExtractionSummary(
                formato=document.formato,
                paginas=document.paginas,
                bloques=len(document.bloques),
                advertencias=document.advertencias,
            ),
        )

    @application.post("/api/job/import", response_model=JobImportPreview)
    async def import_job_endpoint(request: Request) -> JobImportPreview:
        request_started = time.perf_counter()
        data = await _read_upload(
            request,
            "Selecciona un archivo PDF, DOCX, TXT o Markdown de la vacante.",
        )
        try:
            preview = await run_in_threadpool(
                extract_job_preview,
                data,
                _upload_filename(request),
                request.headers.get("content-type"),
            )
        except DocumentExtractionError as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(error),
            ) from error
        except ValueError as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(error),
            ) from error
        _log_stage("Importación de vacante", request_started)
        return preview

    @application.post("/api/cv/tailor", response_model=TailorResponse)
    async def tailor_cv_endpoint(payload: TailorRequest) -> TailorResponse:
        request_started = time.perf_counter()
        master = normalize_master_cv_ids(payload.master_cv)
        try:
            ai_started = time.perf_counter()
            adapted, report = await run_in_threadpool(
                active_engine.adapt_master_cv,
                master,
                payload.job_description,
            )
            _log_stage("Adaptación: llamada a IA", ai_started)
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
        adapted, report = _consolidate_adaptation(
            master, payload.job_description, adapted, report
        )
        _log_stage("Adaptación total", request_started)
        return TailorResponse(cv_adaptado=adapted, informe=report)

    @application.post("/api/cv/export")
    def export_cv_endpoint(payload: ExportRequest) -> Response:
        request_started = time.perf_counter()
        master = normalize_master_cv_ids(payload.master_cv)
        adapted = normalize_master_cv_ids(payload.cv_adaptado)
        violations = adaptation_violations(master, adapted)
        if violations:
            same_structure = len(adapted.experiencia) == len(master.experiencia) and all(
                len(candidate.logros) == len(source.logros)
                for source, candidate in zip(master.experiencia, adapted.experiencia)
            )
            if not same_structure:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=(
                        "El CV adaptado no conserva toda la información del perfil maestro: "
                        + "; ".join(violations[:5])
                    ),
                )
            # Solo cambiaron campos no editables (habilidades, certificaciones,
            # secciones, puesto, etc.). Se restauran desde el maestro en lugar
            # de impedir la descarga: solo resumen y logros son editables.
            adapted, repair_warnings = apply_adaptation_guardrails(master, adapted)
            logger.warning(
                "Exportación: se restauraron campos no editables desde el perfil maestro: %s",
                "; ".join(repair_warnings) or "sin advertencias",
            )

        if payload.format == "pdf":
            try:
                content = generate_pdf_bytes(adapted)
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
            try:
                content = generate_docx_bytes(adapted)
            except (ImportError, OSError, RuntimeError) as error:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="No se pudo generar el documento DOCX.",
                ) from error
            media_type = (
                "application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document"
            )
            filename = "CV_Adaptado_ATS.docx"

        _log_stage(f"Exportación {payload.format}", request_started)
        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    frontend_directory = Path(__file__).resolve().parent.parent / "frontend"
    application.mount(
        "/",
        StaticFiles(directory=frontend_directory, html=True),
        name="frontend",
    )

    return application


app = create_app()
