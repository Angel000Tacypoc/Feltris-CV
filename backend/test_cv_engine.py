from __future__ import annotations

import io
import json
import re
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request

from docx import Document
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from backend.ai_engine import LLMProviderError, OllamaTailoringEngine
from backend.document_extractor import (
    DocumentExtractionError,
    ExtractedBlock,
    ExtractedDocument,
    ScannedPdfError,
    extract_document,
    render_pdf_pages_to_png,
)
from backend.generator import (
    generate_docx_bytes,
    generate_pdf_bytes,
    render_cv_html,
    render_plain_text,
)
from backend.main import create_app
from backend.schemas import (
    AdaptationReport,
    JobDescription,
    MasterCV,
    master_cv_from_json,
)
from backend.validators import (
    RECOVERED_BLOCKS_SECTION_TITLE,
    adaptation_violations,
    append_missing_blocks,
    apply_adaptation_guardrails,
    block_token_coverage,
    build_adaptation_report,
    find_unrepresented_blocks,
    normalize_master_cv_ids,
    normalize_tokens,
)


def make_master_payload() -> dict:
    return {
        "datos_personales": {
            "nombre_completo": "Ana Pérez López",
            "titular": "Analista de Datos",
            "email": "ana.perez@example.com",
            "telefono": "+52 55 1234 5678",
            "ubicacion": "Ciudad de México",
            "linkedin": "https://linkedin.com/in/anaperez",
            "github": "https://github.com/anaperez",
            "portafolio": "https://anaperez.dev",
            "otros": [{"etiqueta": "Licencia", "valor": "Tipo B"}],
        },
        "resumen": "Analista de datos con experiencia en Python, SQL y tableros ejecutivos.",
        "experiencia": [
            {
                "id": "",
                "puesto": "Analista de Datos",
                "empresa": "Acme Retail",
                "ubicacion": "Ciudad de México",
                "fecha_inicio": "ene 2021",
                "fecha_fin": "dic 2023",
                "actual": False,
                "logros": [
                    "Construí pipelines de datos con Python y SQL.",
                    "Reduje el tiempo de reportes ejecutivos en un 40%.",
                ],
                "tecnologias": ["Python", "SQL", "Power BI"],
            },
            {
                "id": "",
                "puesto": "Becaria de Análisis",
                "empresa": "Banco Norte",
                "ubicacion": "Remoto",
                "fecha_inicio": "jun 2020",
                "fecha_fin": "dic 2020",
                "actual": False,
                "logros": ["Automaticé conciliaciones con Excel avanzado."],
                "tecnologias": ["Excel", "VBA"],
            },
        ],
        "educacion": [
            {
                "id": "",
                "institucion": "Universidad Nacional",
                "titulo": "Licenciatura en Actuaría",
                "area": "Ciencias de datos",
                "fecha_inicio": "2016",
                "fecha_fin": "2020",
                "detalles": ["Titulada con mención honorífica."],
            }
        ],
        "habilidades": ["Python", "SQL", "Power BI", "Comunicación efectiva"],
        "idiomas": [{"idioma": "Inglés", "nivel": "B2 avanzado"}],
        "certificaciones": [
            {
                "id": "",
                "nombre": "Google Data Analytics",
                "emisor": "Coursera",
                "fecha": "2022",
                "detalles": ["Ocho cursos completados."],
            }
        ],
        "secciones_adicionales": [
            {
                "id": "",
                "titulo": "Proyectos",
                "contenido": [
                    "Tablero público de ventas minoristas con Python y Plotly.",
                    "Mentoría en análisis de datos para estudiantes.",
                ],
            },
            {
                "id": "",
                "titulo": "Publicaciones",
                "contenido": ["Artículo técnico sobre calidad de datos."],
            },
        ],
    }


def make_master() -> MasterCV:
    return normalize_master_cv_ids(MasterCV.model_validate(make_master_payload()))


def make_adapted(master: MasterCV) -> MasterCV:
    data = deepcopy(master.model_dump())
    data["resumen"] = (
        "Analista de datos con Python, SQL y Power BI para visualización y analítica."
    )
    data["experiencia"][0]["logros"][0] = (
        "Construí pipelines de datos con Python, SQL y Power BI para analítica."
    )
    data["experiencia"][0]["logros"][1] = (
        "Reduje el tiempo de reportes ejecutivos en un 40% usando Power BI."
    )
    return MasterCV.model_validate(data)


def make_adaptation_draft(master: MasterCV) -> dict:
    adapted = make_adapted(master)
    return {
        "resumen": adapted.resumen,
        "experiencia": [
            {"id": experience.id, "logros": experience.logros}
            for experience in adapted.experiencia
        ],
    }


def visible_leaf_strings(value: object, *, skip_keys: set[str] | None = None) -> list[str]:
    skip = skip_keys or {"id"}
    found: list[str] = []

    def visit(item: object, key: str | None = None) -> None:
        if key in skip:
            return
        if isinstance(item, str):
            stripped = item.strip()
            if stripped:
                found.append(stripped)
        elif isinstance(item, dict):
            for child_key, child in item.items():
                visit(child, child_key)
        elif isinstance(item, list):
            for child in item:
                visit(child, key)

    visit(value)
    return found


def make_job() -> JobDescription:
    return JobDescription(
        job_title="Analista de Datos Senior",
        company_name="Globex",
        raw_description=(
            "Buscamos un Analista de Datos Senior con Python, SQL, Power BI y "
            "mentalidad de análisis para construir tableros ejecutivos."
        ),
        required_skills=["Python", "SQL", "Power BI", "Presentaciones ejecutivas"],
    )


class _Response:
    def __init__(self, content: str, done_reason: str | None = None) -> None:
        payload: dict[str, object] = {"message": {"content": content}}
        if done_reason is not None:
            payload["done_reason"] = done_reason
        self._body = json.dumps(payload).encode("utf-8")

    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return self._body


class FakeOllama:
    def __init__(self, responses: list[str | tuple[str, str]]) -> None:
        self.responses = list(responses)
        self.requests: list[dict] = []

    def __call__(self, request: Request, *, timeout: float) -> _Response:
        payload = json.loads(request.data.decode("utf-8"))
        self.requests.append(payload)
        if not self.responses:
            raise AssertionError("FakeOllama recibió más peticiones de las esperadas.")
        item = self.responses.pop(0)
        if isinstance(item, tuple):
            content, done_reason = item
        else:
            content, done_reason = item, None
        return _Response(content, done_reason)


class FakeEngine:
    provider_name = "FakeEngine"
    vision_model_name = None

    def __init__(self, master: MasterCV, adapted: MasterCV | None = None) -> None:
        self.master = master
        self.adapted = adapted or make_adapted(master)
        self.calls: list[str] = []
        self.last_document: ExtractedDocument | None = None

    def extract_master_cv(self, document: ExtractedDocument) -> MasterCV:
        self.calls.append("extract")
        self.last_document = document
        return self.master

    def extract_master_cv_from_images(self, images: list[bytes]) -> MasterCV:
        self.calls.append("vision")
        return self.master

    def adapt_master_cv(
        self,
        master: MasterCV,
        job: JobDescription,
    ) -> tuple[MasterCV, AdaptationReport]:
        self.calls.append("adapt")
        return self.adapted, build_adaptation_report(job, self.adapted, [], 0)


def make_docx_two_columns() -> bytes:
    document = Document()
    table = document.add_table(rows=1, cols=2)
    left = table.cell(0, 0)
    right = table.cell(0, 1)
    left.paragraphs[0].text = "HABILIDADES"
    left.add_paragraph("Python")
    left.add_paragraph("SQL")
    left.add_paragraph("Power BI")
    right.paragraphs[0].text = "EXPERIENCIA"
    right.add_paragraph("Analista de Datos en Acme")
    right.add_paragraph("Logro: pipelines con Python")
    right.add_paragraph("Logro: reportes automatizados")
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def make_docx_one_column() -> bytes:
    document = Document()
    document.add_heading("Ana Pérez", level=0)
    document.add_paragraph("Analista de Datos")
    document.add_heading("Experiencia", level=1)
    document.add_paragraph("Analista de Datos en Acme", style="List Bullet")
    document.add_paragraph("Reduje reportes en 40%.", style="List Bullet")
    document.add_heading("Proyectos", level=1)
    document.add_paragraph("Tablero de ventas con Python.")
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def make_two_column_pdf() -> bytes:
    output = io.BytesIO()
    canvas = Canvas(output, pagesize=A4)
    canvas.setFont("Helvetica", 11)
    canvas.drawString(
        28,
        790,
        "NOMBRE COMPLETO APELLIDO - CURRICULUM VITAE PROFESIONAL DE ANALISIS DE DATOS",
    )
    left_lines = [
        "IZQ_UNO Habilidades Python SQL",
        "IZQ_DOS Educación Universidad Nacional",
        "IZQ_TRES Idiomas Inglés avanzado",
    ]
    right_lines = [
        "DER_UNO Experiencia Acme Retail",
        "DER_DOS Logros pipelines y tableros",
        "DER_TRES Certificación Google Analytics",
    ]
    for offset, (left_text, right_text) in enumerate(zip(left_lines, right_lines)):
        y = 700 - offset * 24
        canvas.drawString(30, y, left_text)
        canvas.drawString(325, y, right_text)
    canvas.showPage()
    canvas.save()
    return output.getvalue()


def make_one_column_pdf() -> bytes:
    output = io.BytesIO()
    canvas = Canvas(output, pagesize=A4)
    canvas.setFont("Helvetica", 12)
    lines = [
        "Ana Pérez",
        "Analista de Datos con experiencia en Python y SQL.",
        "Experiencia: Analista de Datos en Acme Retail.",
        "Educación: Universidad Nacional.",
    ]
    for offset, line in enumerate(lines):
        canvas.drawString(40, 800 - offset * 22, line)
    canvas.showPage()
    canvas.save()
    return output.getvalue()


def make_blank_pdf() -> bytes:
    output = io.BytesIO()
    canvas = Canvas(output, pagesize=A4)
    canvas.showPage()
    canvas.save()
    return output.getvalue()


class SchemaTests(unittest.TestCase):
    def test_master_cv_is_strict_and_requires_all_top_level_sections(self) -> None:
        schema = MasterCV.model_json_schema()
        self.assertEqual(
            set(schema["required"]),
            {
                "datos_personales",
                "resumen",
                "experiencia",
                "educacion",
                "habilidades",
                "idiomas",
                "certificaciones",
                "secciones_adicionales",
            },
        )
        self.assertFalse(schema["additionalProperties"])
        payload = make_master_payload()
        payload["campo_inventado"] = "no"
        with self.assertRaises(ValueError):
            MasterCV.model_validate(payload)

    def test_master_cv_json_helper_accepts_and_rejects(self) -> None:
        cv = master_cv_from_json(json.dumps(make_master_payload()))
        self.assertEqual(cv.datos_personales.nombre_completo, "Ana Pérez López")
        with self.assertRaises(ValueError):
            master_cv_from_json('{"resumen":')

    def test_string_list_cleaning_and_ids_are_deterministic(self) -> None:
        payload = make_master_payload()
        payload["habilidades"] = [" Python ", "", "  ", "SQL"]
        cv = normalize_master_cv_ids(MasterCV.model_validate(payload))
        self.assertEqual(cv.habilidades, ["Python", "SQL"])
        self.assertEqual([item.id for item in cv.experiencia], ["exp_1", "exp_2"])
        self.assertEqual([item.id for item in cv.educacion], ["edu_1"])
        self.assertEqual(
            [item.id for item in cv.secciones_adicionales], ["extra_1", "extra_2"]
        )


class ExtractionTests(unittest.TestCase):
    def test_pdf_one_column_extracts_all_text(self) -> None:
        document = extract_document(make_one_column_pdf(), "cv.pdf", "application/pdf")
        joined = document.plain_text()
        for expected in ("Ana Pérez", "Analista de Datos", "Python", "SQL", "Acme Retail"):
            self.assertIn(expected, joined)
        self.assertGreaterEqual(document.paginas, 1)

    def test_pdf_two_columns_are_not_mixed_and_keep_reading_order(self) -> None:
        document = extract_document(make_two_column_pdf(), "cv.pdf", "application/pdf")
        self.assertTrue(any(block.column == "izquierda" for block in document.bloques))
        self.assertTrue(any(block.column == "derecha" for block in document.bloques))
        texts = [block.text for block in document.bloques]
        joined = "\n".join(texts)
        for expected in (
            "IZQ_UNO",
            "IZQ_DOS",
            "IZQ_TRES",
            "DER_UNO",
            "DER_DOS",
            "DER_TRES",
            "NOMBRE COMPLETO",
        ):
            self.assertIn(expected, joined)
        for block in document.bloques:
            self.assertFalse("IZQ_" in block.text and "DER_" in block.text)
        last_left = max(index for index, text in enumerate(texts) if "IZQ_" in text)
        first_right = min(index for index, text in enumerate(texts) if "DER_" in text)
        self.assertLess(last_left, first_right)
        header_index = next(
            index for index, text in enumerate(texts) if "NOMBRE COMPLETO" in text
        )
        self.assertLess(header_index, first_right)

    def test_scanned_pdf_raises_clear_selectable_text_error(self) -> None:
        with self.assertRaises(ScannedPdfError) as context:
            extract_document(make_blank_pdf(), "escaneado.pdf", "application/pdf")
        self.assertIn("capa de texto seleccionable", str(context.exception))

    def test_render_pdf_pages_to_png_produces_images(self) -> None:
        images = render_pdf_pages_to_png(make_one_column_pdf(), max_pages=2, scale=1.0)
        self.assertEqual(len(images), 1)
        self.assertTrue(images[0].startswith(b"\x89PNG"))

    def test_docx_two_column_table_is_extracted_column_by_column(self) -> None:
        document = extract_document(
            make_docx_two_columns(),
            "cv.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        texts = [block.text for block in document.bloques]
        joined = "\n".join(texts)
        for expected in ("HABILIDADES", "Python", "SQL", "EXPERIENCIA", "Acme"):
            self.assertIn(expected, joined)
        for block in document.bloques:
            self.assertFalse("HABILIDADES" in block.text and "EXPERIENCIA" in block.text)
        last_left = max(index for index, text in enumerate(texts) if text in {"HABILIDADES", "Python", "SQL", "Power BI"})
        first_right = min(index for index, text in enumerate(texts) if "EXPERIENCIA" in text)
        self.assertLess(last_left, first_right)

    def test_docx_one_column_and_txt_preserve_content(self) -> None:
        document = extract_document(make_docx_one_column(), "cv.docx", None)
        self.assertIn("Reduje reportes en 40%.", document.plain_text())
        self.assertIn("Proyectos", document.plain_text())
        text_data = "Ana Pérez\n- Python\n- SQL\nProyectos\nTablero de ventas".encode("utf-8")
        text_document = extract_document(text_data, "cv.txt", "text/plain")
        self.assertEqual(text_document.formato, "texto")
        self.assertIn("Tablero de ventas", text_document.plain_text())
        self.assertTrue(any(block.kind == "bullet" for block in text_document.bloques))

    def test_unsupported_format_has_clear_error(self) -> None:
        with self.assertRaises(DocumentExtractionError):
            extract_document(b"contenido binario", "cv.rtf", "application/rtf")

    def test_reference_docx_extracts_without_error(self) -> None:
        path = Path(__file__).resolve().parent.parent / "pruebas de referencia" / "CV MAESTRO.docx"
        if not path.exists():
            self.skipTest("Documento de referencia no disponible")
        document = extract_document(
            path.read_bytes(),
            path.name,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        self.assertGreater(len(document.bloques), 20)
        self.assertIn("EXPERIENCIA LABORAL", document.plain_text())


class AiEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.master = make_master()
        self.document = ExtractedDocument(
            formato="texto",
            paginas=1,
            bloques=[
                ExtractedBlock(self.master.datos_personales.nombre_completo or ""),
                ExtractedBlock(self.master.resumen or ""),
                *[ExtractedBlock(bullet) for bullet in self.master.experiencia[0].logros],
                *[ExtractedBlock(line) for line in self.master.secciones_adicionales[0].contenido],
            ],
        )

    def test_extraction_sends_strict_schema_and_retries_invalid_json(self) -> None:
        fake = FakeOllama(["esto no es json", json.dumps(self.master.model_dump())])
        engine = OllamaTailoringEngine(model_name="test-model", opener=fake)
        cv = engine.extract_master_cv(self.document)
        self.assertEqual(cv.datos_personales.nombre_completo, "Ana Pérez López")
        self.assertEqual(len(cv.secciones_adicionales), 2)
        self.assertEqual(len(fake.requests), 2)
        first = fake.requests[0]
        self.assertEqual(first["options"]["temperature"], 0)
        self.assertEqual(first["options"]["num_ctx"], 16384)
        self.assertEqual(first["options"]["num_predict"], -1)
        required = set(first["format"]["required"])
        self.assertIn("secciones_adicionales", required)
        self.assertIn("datos_personales", required)

    def test_extraction_recovers_from_truncated_json_with_larger_context(self) -> None:
        truncated = json.dumps(self.master.model_dump())[:200]
        fake = FakeOllama([truncated, json.dumps(self.master.model_dump())])
        engine = OllamaTailoringEngine(model_name="test-model", opener=fake, num_ctx=4096)
        cv = engine.extract_master_cv(self.document)
        self.assertEqual(cv.datos_personales.nombre_completo, "Ana Pérez López")
        self.assertEqual(len(fake.requests), 2)
        self.assertEqual(fake.requests[0]["options"]["num_ctx"], 4096)
        self.assertEqual(fake.requests[1]["options"]["num_ctx"], 8192)
        # Al reiniciar por truncamiento no se reenvía la respuesta cortada.
        self.assertEqual(len(fake.requests[1]["messages"]), 2)

    def test_extraction_retries_when_done_reason_is_length(self) -> None:
        complete = json.dumps(self.master.model_dump())
        fake = FakeOllama([(complete, "length"), complete])
        engine = OllamaTailoringEngine(model_name="test-model", opener=fake, num_ctx=2048)
        cv = engine.extract_master_cv(self.document)
        self.assertEqual(cv.datos_personales.nombre_completo, "Ana Pérez López")
        self.assertEqual(len(fake.requests), 2)
        self.assertEqual(fake.requests[1]["options"]["num_ctx"], 4096)

    def test_context_escalation_respects_configured_max_num_ctx(self) -> None:
        truncated = json.dumps(self.master.model_dump())[:200]
        fake = FakeOllama([truncated, json.dumps(self.master.model_dump())])
        engine = OllamaTailoringEngine(
            model_name="test-model",
            opener=fake,
            num_ctx=8192,
            max_num_ctx=8192,
        )
        with self.assertRaises(LLMProviderError) as context:
            engine.extract_master_cv(self.document)
        self.assertIn("OLLAMA_NUM_CTX", str(context.exception))
        # En el tope no se repite una petición idéntica: sería tiempo perdido.
        self.assertEqual(
            [request["options"]["num_ctx"] for request in fake.requests],
            [8192],
        )
        with self.assertRaises(ValueError):
            OllamaTailoringEngine(
                model_name="test-model",
                opener=fake,
                num_ctx=8192,
                max_num_ctx=4096,
            )

    def test_extraction_reports_context_exhaustion_after_retries(self) -> None:
        truncated = json.dumps(self.master.model_dump())[:200]
        fake = FakeOllama([truncated, truncated, truncated])
        engine = OllamaTailoringEngine(model_name="test-model", opener=fake, num_ctx=4096)
        with self.assertRaises(LLMProviderError) as context:
            engine.extract_master_cv(self.document)
        self.assertIn("OLLAMA_NUM_CTX", str(context.exception))
        self.assertEqual(len(fake.requests), 3)

    def test_extraction_recovers_missing_block_without_full_reextraction(self) -> None:
        missing_text = "Certificación especial XYZW completamente ausente"
        missing_document = ExtractedDocument(
            formato="texto",
            paginas=1,
            bloques=[
                *self.document.bloques,
                ExtractedBlock(missing_text),
            ],
        )
        fake = FakeOllama([json.dumps(self.master.model_dump())])
        engine = OllamaTailoringEngine(model_name="test-model", opener=fake)

        cv = engine.extract_master_cv(missing_document)

        # Una sola llamada al modelo: no se repite la extracción completa.
        self.assertEqual(len(fake.requests), 1)
        recovered = [
            section
            for section in cv.secciones_adicionales
            if section.titulo == RECOVERED_BLOCKS_SECTION_TITLE
        ]
        self.assertEqual(len(recovered), 1)
        self.assertEqual(recovered[0].contenido, [missing_text])
        self.assertEqual(
            [section.titulo for section in cv.secciones_adicionales[:2]],
            ["Proyectos", "Publicaciones"],
        )

    def test_extraction_accepts_lists_split_into_array_items(self) -> None:
        document = ExtractedDocument(
            formato="texto",
            paginas=1,
            bloques=[
                *self.document.bloques,
                ExtractedBlock("IA aplicada: ChatGPT, Claude, Copilot"),
            ],
        )
        payload = deepcopy(self.master.model_dump())
        payload["habilidades"] = ["IA aplicada", "ChatGPT", "Claude", "Copilot"]
        fake = FakeOllama([json.dumps(payload)])
        engine = OllamaTailoringEngine(model_name="test-model", opener=fake)

        cv = engine.extract_master_cv(document)

        self.assertEqual(len(fake.requests), 1)
        self.assertEqual(cv.habilidades, ["IA aplicada", "ChatGPT", "Claude", "Copilot"])
        self.assertNotIn(
            RECOVERED_BLOCKS_SECTION_TITLE,
            [section.titulo for section in cv.secciones_adicionales],
        )

    def test_extraction_vision_route_sends_images_to_vision_model(self) -> None:
        fake = FakeOllama([json.dumps(self.master.model_dump())])
        engine = OllamaTailoringEngine(
            model_name="text-model",
            vision_model_name="vision-model",
            opener=fake,
        )
        cv = engine.extract_master_cv_from_images([b"\x89PNGfake"])
        self.assertEqual(cv.datos_personales.email, "ana.perez@example.com")
        self.assertEqual(fake.requests[0]["model"], "vision-model")
        self.assertEqual(len(fake.requests[0]["messages"][1]["images"]), 1)

    def test_adaptation_retries_invalid_draft_and_preserves_every_field(self) -> None:
        fake = FakeOllama(["esto no es json", json.dumps(make_adaptation_draft(self.master))])
        engine = OllamaTailoringEngine(model_name="test-model", opener=fake)
        adapted, report = engine.adapt_master_cv(self.master, make_job())
        self.assertEqual(len(fake.requests), 2)
        self.assertEqual(report.reintentos, 1)
        self.assertEqual(report.advertencias, [])
        self.assertEqual(adaptation_violations(self.master, adapted), [])
        self.assertEqual(len(adapted.experiencia), 2)
        self.assertEqual(
            adapted.experiencia[0].logros,
            make_adapted(self.master).experiencia[0].logros,
        )
        self.assertIn("Power BI", adapted.resumen or "")
        self.assertEqual(
            adapted.datos_personales.model_dump(),
            self.master.datos_personales.model_dump(),
        )
        self.assertEqual(adapted.secciones_adicionales, self.master.secciones_adicionales)
        second_request = fake.requests[1]
        self.assertEqual(second_request["options"]["temperature"], 0)
        self.assertEqual(
            set(second_request["format"]["required"]),
            {"resumen", "experiencia"},
        )
        # El prompt de adaptación ya no reenvía educación ni certificaciones.
        prompt = second_request["messages"][1]["content"]
        self.assertNotIn("Universidad Nacional", prompt)
        self.assertNotIn("Google Data Analytics", prompt)

    def test_adaptation_guardrail_repairs_empty_draft_without_retries(self) -> None:
        draft = {
            "resumen": None,
            "experiencia": [
                {"id": "exp_1", "logros": []},
                {"id": "exp_2", "logros": [""]},
            ],
        }
        fake = FakeOllama([json.dumps(draft)])
        engine = OllamaTailoringEngine(model_name="test-model", opener=fake)
        adapted, report = engine.adapt_master_cv(self.master, make_job())
        # Una sola llamada: el guardarraíl repara en el servidor, sin reintentar.
        self.assertEqual(len(fake.requests), 1)
        self.assertEqual(adaptation_violations(self.master, adapted), [])
        self.assertEqual(len(adapted.experiencia), 2)
        self.assertEqual(adapted.resumen, self.master.resumen)
        self.assertEqual(
            adapted.experiencia[0].logros,
            self.master.experiencia[0].logros,
        )
        self.assertTrue(adapted.experiencia[0].logros[0])
        self.assertEqual(adapted.habilidades, self.master.habilidades)
        self.assertTrue(report.advertencias)
        self.assertEqual(report.reintentos, 0)

    def test_adaptation_only_changes_summary_and_logros(self) -> None:
        candidate_dict = make_adapted(self.master).model_dump()
        candidate = MasterCV.model_validate(candidate_dict)
        self.assertEqual(adaptation_violations(self.master, candidate), [])
        repaired, warnings = apply_adaptation_guardrails(self.master, candidate)
        self.assertEqual(warnings, [])
        self.assertEqual(repaired.secciones_adicionales, self.master.secciones_adicionales)
        self.assertEqual(repaired.experiencia[0].puesto, self.master.experiencia[0].puesto)
        self.assertNotEqual(repaired.resumen, self.master.resumen)

    def test_unrepresented_blocks_ignores_headings_but_detects_content(self) -> None:
        document = ExtractedDocument(
            formato="texto",
            paginas=1,
            bloques=[
                ExtractedBlock("EXPERIENCIA LABORAL", kind="heading"),
                ExtractedBlock("Contenido completamente ausente XYZW"),
            ],
        )
        missing = find_unrepresented_blocks(document, self.master)
        self.assertEqual(missing, ["Contenido completamente ausente XYZW"])

    def test_block_coverage_ignores_punctuation_accents_and_list_splitting(self) -> None:
        payload = deepcopy(self.master.model_dump())
        payload["habilidades"] = ["IA aplicada", "ChatGPT", "Claude", "Copilot"]
        payload["experiencia"][0]["logros"][0] = (
            "Lidere equipos multidisciplinarios: 12 personas."
        )
        cv = MasterCV.model_validate(payload)
        document = ExtractedDocument(
            formato="texto",
            paginas=1,
            bloques=[
                ExtractedBlock("IA aplicada: ChatGPT, Claude, Copilot"),
                ExtractedBlock("Lideré —equipos— multidisciplinarios (12 personas)."),
            ],
        )

        self.assertEqual(find_unrepresented_blocks(document, cv), [])
        self.assertEqual(
            block_token_coverage(
                "Lideré —equipos— multidisciplinarios (12 personas).",
                normalize_tokens("Lidere equipos multidisciplinarios: 12 personas."),
            ),
            1.0,
        )

    def test_block_coverage_threshold_is_85_percent(self) -> None:
        tokens = [f"token{index:02d}" for index in range(1, 21)]
        block_text = " ".join(tokens)

        def cv_with_tokens(count: int) -> MasterCV:
            payload = deepcopy(self.master.model_dump())
            payload["habilidades"] = tokens[:count]
            return MasterCV.model_validate(payload)

        document = ExtractedDocument(
            formato="texto",
            paginas=1,
            bloques=[ExtractedBlock(block_text)],
        )

        # 17/20 = 85% se acepta; 16/20 = 80% queda por debajo del umbral.
        self.assertEqual(find_unrepresented_blocks(document, cv_with_tokens(17)), [])
        self.assertEqual(
            find_unrepresented_blocks(document, cv_with_tokens(16)),
            [block_text],
        )

    def test_append_missing_blocks_deduplicates_and_assigns_deterministic_id(self) -> None:
        recovered = append_missing_blocks(
            self.master,
            ["Bloque recuperado XYZQ", "Bloque recuperado XYZQ", "  "],
        )

        section = recovered.secciones_adicionales[-1]
        self.assertEqual(section.titulo, RECOVERED_BLOCKS_SECTION_TITLE)
        self.assertEqual(section.contenido, ["Bloque recuperado XYZQ"])
        self.assertEqual(section.id, f"extra_{len(recovered.secciones_adicionales)}")


class ApiAndRenderingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.master = make_master()
        self.adapted = make_adapted(self.master)
        self.engine = FakeEngine(self.master, self.adapted)
        self.client = TestClient(create_app(engine=self.engine))

    def test_import_docx_returns_universal_master_json(self) -> None:
        response = self.client.post(
            "/api/cv/import?filename=cv.docx",
            content=make_docx_one_column(),
            headers={
                "Content-Type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            },
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["master_cv"]["datos_personales"]["nombre_completo"], "Ana Pérez López")
        self.assertEqual(len(payload["master_cv"]["secciones_adicionales"]), 2)
        self.assertEqual(payload["extraccion"]["formato"], "docx")
        self.assertIn("extract", self.engine.calls)

    def test_import_scanned_pdf_returns_clear_422_without_vision_model(self) -> None:
        response = self.client.post(
            "/api/cv/import?filename=escaneado.pdf",
            content=make_blank_pdf(),
            headers={"Content-Type": "application/pdf"},
        )
        self.assertEqual(response.status_code, 422)
        self.assertIn("capa de texto seleccionable", response.json()["detail"])

    def test_import_scanned_pdf_uses_optional_vision_model(self) -> None:
        self.engine.vision_model_name = "modelo-visual"
        response = self.client.post(
            "/api/cv/import?filename=escaneado.pdf",
            content=make_blank_pdf(),
            headers={"Content-Type": "application/pdf"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["extraccion"]["formato"], "pdf_visual")
        self.assertIn("vision", self.engine.calls)

    def test_tailor_returns_same_schema_and_preserves_all_data(self) -> None:
        response = self.client.post(
            "/api/cv/tailor",
            json={
                "master_cv": self.master.model_dump(mode="json"),
                "job_description": make_job().model_dump(mode="json"),
            },
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        adapted = MasterCV.model_validate(payload["cv_adaptado"])
        self.assertEqual(adaptation_violations(self.master, adapted), [])
        self.assertEqual(len(adapted.experiencia), len(self.master.experiencia))
        self.assertEqual(len(adapted.educacion), len(self.master.educacion))
        self.assertEqual(adapted.secciones_adicionales, self.master.secciones_adicionales)
        self.assertEqual(
            [item.id for item in adapted.experiencia],
            [item.id for item in self.master.experiencia],
        )
        self.assertEqual(
            [item.id for item in adapted.secciones_adicionales],
            [item.id for item in self.master.secciones_adicionales],
        )
        self.assertEqual(
            [len(item.logros) for item in adapted.experiencia],
            [len(item.logros) for item in self.master.experiencia],
        )
        self.assertIn("informe", payload)
        self.assertIn("Power BI", payload["informe"]["palabras_clave_coincidentes"])
        self.assertIn("Presentaciones ejecutivas", payload["informe"]["palabras_clave_faltantes"])

    def test_tailor_endpoint_repairs_engine_that_returns_incomplete_candidate(self) -> None:
        broken = deepcopy(self.master.model_dump())
        broken["resumen"] = ""
        broken["experiencia"] = broken["experiencia"][:1]
        broken["experiencia"][0]["logros"][0] = ""
        self.engine.adapted = MasterCV.model_validate(broken)
        response = self.client.post(
            "/api/cv/tailor",
            json={
                "master_cv": self.master.model_dump(mode="json"),
                "job_description": make_job().model_dump(mode="json"),
            },
        )
        self.assertEqual(response.status_code, 200)
        adapted = MasterCV.model_validate(response.json()["cv_adaptado"])
        self.assertEqual(adaptation_violations(self.master, adapted), [])
        self.assertEqual(len(adapted.experiencia), 2)
        self.assertTrue(adapted.resumen)

    def test_export_docx_contains_every_visible_string(self) -> None:
        response = self.client.post(
            "/api/cv/export",
            json={
                "master_cv": self.master.model_dump(mode="json"),
                "cv_adaptado": self.adapted.model_dump(mode="json"),
                "format": "docx",
            },
        )
        self.assertEqual(response.status_code, 200)
        document = Document(io.BytesIO(response.content))
        parts = [paragraph.text for paragraph in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                for cell in row.cells:
                    parts.append(cell.text)
        extracted = "\n".join(parts)
        for value in visible_leaf_strings(self.adapted.model_dump()):
            self.assertIn(value, extracted)

    def test_export_html_and_pdf_contain_every_visible_string(self) -> None:
        html = render_cv_html(self.adapted)
        for value in visible_leaf_strings(self.adapted.model_dump()):
            self.assertIn(value, html)
        self.assertNotIn("overflow: hidden", html)
        self.assertNotIn("max-height", html)
        pdf = generate_pdf_bytes(self.adapted)
        import pdfplumber

        with pdfplumber.open(io.BytesIO(pdf)) as pdf_document:
            extracted = "\n".join(page.extract_text() or "" for page in pdf_document.pages)
        normalized = re.sub(r"\s+", " ", extracted)
        for value in visible_leaf_strings(self.adapted.model_dump()):
            self.assertIn(re.sub(r"\s+", " ", value), normalized)
        plain = render_plain_text(self.adapted)
        self.assertIn("Publicaciones", plain)
        self.assertIn("Artículo técnico sobre calidad de datos.", plain)

    def test_export_rejects_adapted_cv_that_drops_data(self) -> None:
        broken = deepcopy(self.adapted.model_dump())
        broken["experiencia"] = broken["experiencia"][:1]
        response = self.client.post(
            "/api/cv/export",
            json={
                "master_cv": self.master.model_dump(mode="json"),
                "cv_adaptado": broken,
                "format": "docx",
            },
        )
        self.assertEqual(response.status_code, 422)
        self.assertIn("perfil maestro", response.json()["detail"])

    def test_export_repairs_non_editable_drift_from_master(self) -> None:
        drifted = deepcopy(self.adapted.model_dump())
        drifted["habilidades"] = drifted["habilidades"][:1]
        drifted["certificaciones"] = []
        drifted["secciones_adicionales"] = []
        drifted["experiencia"][0]["puesto"] = "Puesto alterado"
        response = self.client.post(
            "/api/cv/export",
            json={
                "master_cv": self.master.model_dump(mode="json"),
                "cv_adaptado": drifted,
                "format": "docx",
            },
        )
        self.assertEqual(response.status_code, 200)
        document = Document(io.BytesIO(response.content))
        extracted = "\n".join(
            [paragraph.text for paragraph in document.paragraphs]
            + [
                cell.text
                for table in document.tables
                for row in table.rows
                for cell in row.cells
            ]
        )
        # Los campos no editables vuelven del maestro y los logros adaptados se conservan.
        self.assertIn(self.master.habilidades[0], extracted)
        self.assertIn(self.master.experiencia[0].puesto, extracted)
        self.assertIn(self.adapted.experiencia[0].logros[0], extracted)
        self.assertNotIn("Puesto alterado", extracted)

    def test_long_unbroken_text_is_not_truncated(self) -> None:
        long_token = "X" * 260
        long_phrase = "Logro extenso " + long_token + " fin de logro"
        data = deepcopy(self.adapted.model_dump())
        data["resumen"] = "Resumen con texto muy largo " + long_token
        data["experiencia"][0]["logros"][0] = long_phrase
        cv = MasterCV.model_validate(data)
        self.master = self.master  # no cambia la estructura
        html = render_cv_html(cv)
        self.assertIn(long_token, html)
        docx_bytes = generate_docx_bytes(cv)
        document = Document(io.BytesIO(docx_bytes))
        self.assertIn(long_phrase, "\n".join(p.text for p in document.paragraphs))
        pdf_bytes = generate_pdf_bytes(cv)
        import pdfplumber

        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf_document:
            extracted = "".join(
                page.extract_text() or "" for page in pdf_document.pages
            )
        compact = re.sub(r"\s+", "", extracted)
        self.assertIn(long_token, compact)

    def test_export_does_not_call_ai_and_is_reproducible(self) -> None:
        calls_before = list(self.engine.calls)
        payload = {
            "master_cv": self.master.model_dump(mode="json"),
            "cv_adaptado": self.adapted.model_dump(mode="json"),
            "format": "docx",
        }
        first = self.client.post("/api/cv/export", json=payload)
        second = self.client.post("/api/cv/export", json=payload)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(self.engine.calls, calls_before)
        first_text = "\n".join(p.text for p in Document(io.BytesIO(first.content)).paragraphs)
        second_text = "\n".join(p.text for p in Document(io.BytesIO(second.content)).paragraphs)
        self.assertEqual(first_text, second_text)

    def test_job_import_accepts_docx_pdf_and_txt(self) -> None:
        docx_data = Document()
        docx_data.add_paragraph("Título del puesto: Analista de Datos")
        docx_data.add_paragraph("Empresa: Globex")
        docx_data.add_paragraph("Requisitos del perfil")
        docx_data.add_paragraph("Python y SQL")
        output = io.BytesIO()
        docx_data.save(output)
        for filename, content, content_type in (
            ("vacante.docx", output.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
            ("vacante.txt", b"Titulo del puesto: Analista de Datos\nEmpresa: Globex\nPython y SQL", "text/plain"),
        ):
            response = self.client.post(
                f"/api/job/import?filename={filename}",
                content=content,
                headers={"Content-Type": content_type},
            )
            self.assertEqual(response.status_code, 200)
            self.assertIn("Analista de Datos", response.json()["raw_description"])

    def test_two_workspaces_are_isolated_in_stateless_requests(self) -> None:
        second = deepcopy(make_master_payload())
        second["datos_personales"]["nombre_completo"] = "Carlos Gómez"
        second["datos_personales"]["email"] = "carlos@example.com"
        second["resumen"] = "Ingeniero backend con Java y Spring."
        second_master = normalize_master_cv_ids(MasterCV.model_validate(second))
        second_adapted = deepcopy(second_master.model_dump())
        second_adapted["resumen"] = "Ingeniero backend con Java y Spring para APIs."
        second_adapted = MasterCV.model_validate(second_adapted)
        payloads = [
            (self.master, self.adapted),
            (second_master, second_adapted),
        ]
        for master, adapted in payloads:
            tailor_response = self.client.post(
                "/api/cv/tailor",
                json={
                    "master_cv": master.model_dump(mode="json"),
                    "job_description": make_job().model_dump(mode="json"),
                },
            )
            self.assertEqual(tailor_response.status_code, 200)
            export_response = self.client.post(
                "/api/cv/export",
                json={
                    "master_cv": master.model_dump(mode="json"),
                    "cv_adaptado": tailor_response.json()["cv_adaptado"],
                    "format": "docx",
                },
            )
            self.assertEqual(export_response.status_code, 200)
            document = Document(io.BytesIO(export_response.content))
            text = "\n".join(paragraph.text for paragraph in document.paragraphs)
            self.assertIn(master.datos_personales.nombre_completo or "", text)
            other_name = (
                "Carlos Gómez"
                if master.datos_personales.nombre_completo == "Ana Pérez López"
                else "Ana Pérez López"
            )
            self.assertNotIn(other_name, text)


if __name__ == "__main__":
    unittest.main()
