from __future__ import annotations

import json
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE
from fastapi.testclient import TestClient

from backend.ai_engine import LLMProviderError, OllamaTailoringEngine
from backend.generator import (
    build_tailored_result,
    generate_docx_bytes,
    generate_tailored_profile,
    render_one_column_html,
    render_plain_text,
)
from backend.main import create_app
from backend.matcher import (
    CHUNK_OVERLAP_WORDS,
    MAX_CHUNK_WORDS,
    MAX_CHUNK_TOKENS,
    SemanticMatcher,
    chunk_job_description,
)
from backend.schemas import (
    Certification,
    Experience,
    JobDescription,
    MasterProfile,
    MatchResult,
    PIIProfile,
    Project,
    ProjectLink,
    job_description_from_json,
    master_profile_from_json,
)


class FakeEmbedder:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def embed(self, documents: list[str]) -> list[list[float]]:
        self.calls.append(documents)
        vectors = []
        for document in documents:
            lowered = document.lower()
            vectors.append(
                [
                    1.0 if "python" in lowered else 0.0,
                    1.0 if "liderazgo" in lowered else 0.0,
                ]
            )
        return vectors

    def count_tokens(self, text: str) -> int:
        token_count = sum(2 if len(word) > 12 else 1 for word in text.split()) + 2
        return token_count


class SchemasTests(unittest.TestCase):
    def test_master_profile_rejects_extra_fields(self) -> None:
        with self.assertRaises(ValueError):
            MasterProfile.model_validate({"skills": [], "invented_field": "no"})

    def test_job_description_requires_non_whitespace_text(self) -> None:
        with self.assertRaises(ValueError):
            JobDescription(job_title="Backend", raw_description="   ")

    def test_json_helpers_accept_raw_json_and_decoded_values(self) -> None:
        raw_profile = '{"skills":["Python"],"experiences":[]}'
        decoded_job = {
            "job_title": "Backend",
            "raw_description": "Buscamos Python.",
        }

        profile = master_profile_from_json(raw_profile)
        job = job_description_from_json(decoded_job)

        self.assertEqual(profile.skills, ["Python"])
        self.assertEqual(job.job_title, "Backend")

    def test_json_helpers_reject_invalid_json_and_invalid_models(self) -> None:
        with self.assertRaises(ValueError):
            master_profile_from_json('{"skills":')
        with self.assertRaises(ValueError):
            job_description_from_json({"raw_description": "Vacante sin título"})

    def test_project_links_only_accept_http_urls(self) -> None:
        link = ProjectLink(label="GitHub", url="https://github.com/example/project")
        self.assertEqual(str(link.url), "https://github.com/example/project")
        with self.assertRaises(ValueError):
            ProjectLink(label="Invalid", url="javascript:alert(1)")


class MatcherTests(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = MasterProfile(
            headline="Ingeniero de software",
            summary="Construcción de sistemas.",
            skills=["Python", "FastAPI"],
            experiences=[
                Experience(
                    role="Backend Developer",
                    company="Empresa",
                    bullets=[
                        "Desarrollé APIs con Python y FastAPI.",
                        "Organicé reuniones semanales del equipo.",
                    ],
                )
            ],
        )
        self.job = JobDescription(
            job_title="Desarrollador Backend",
            raw_description="Buscamos Python y FastAPI para construir APIs.",
            required_skills=["Python", "FastAPI"],
        )

    def test_chunks_respect_size_and_sliding_overlap(self) -> None:
        words = [f"palabra{i}" for i in range(500)]
        chunks = chunk_job_description(" ".join(words))
        self.assertTrue(all(len(chunk.text.split()) <= MAX_CHUNK_WORDS for chunk in chunks))
        first = chunks[0].text.split()
        second = chunks[1].text.split()
        self.assertEqual(first[-CHUNK_OVERLAP_WORDS:], second[:CHUNK_OVERLAP_WORDS])

    def test_chunks_respect_token_budget_even_for_subword_heavy_text(self) -> None:
        words = ["internacionalización"] * 160
        embedder = FakeEmbedder()
        chunks = chunk_job_description(
            " ".join(words),
            token_counter=embedder,
        )

        self.assertTrue(
            all(
                embedder.count_tokens(chunk.text) <= MAX_CHUNK_TOKENS
                for chunk in chunks
            )
        )
        self.assertTrue(
            all(len(chunk.text.split()) < MAX_CHUNK_WORDS for chunk in chunks)
        )

    def test_match_selects_existing_profile_bullet(self) -> None:
        result = SemanticMatcher(top_n=1).match(self.profile, self.job)
        self.assertEqual(
            result.matched_bullets[0].text,
            "Desarrollé APIs con Python y FastAPI.",
        )
        self.assertIn("Python", result.matched_skills)
        self.assertEqual(result.initial_match_score, 100.0)

    def test_certifications_count_as_profile_evidence_for_matching(self) -> None:
        profile = MasterProfile(
            skills=["Python"],
            certifications=[Certification(name="CompTIA Security+")],
        )
        job = JobDescription(
            job_title="Analista SOC",
            raw_description="Se requiere certificación CompTIA Security+.",
            required_skills=["CompTIA Security+"],
        )

        result = SemanticMatcher().match(profile, job)

        self.assertEqual(result.keyword_match.matched, ["CompTIA Security+"])
        self.assertEqual(result.keyword_match.missing, [])

    def test_embeddings_are_calculated_once_for_all_chunks_and_bullets(self) -> None:
        embedder = FakeEmbedder()
        SemanticMatcher(embedder=embedder).match(self.profile, self.job)
        self.assertEqual(len(embedder.calls), 1)
        self.assertEqual(len(embedder.calls[0]), 3)

    def test_empty_profile_fails_before_matching(self) -> None:
        with self.assertRaises(ValueError):
            SemanticMatcher().match(MasterProfile(), self.job)


class OllamaEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = MasterProfile(
            summary="Experiencia en desarrollo de servicios web.",
            skills=["Python", "FastAPI"],
            experiences=[
                Experience(
                    role="Desarrolladora backend",
                    company="Empresa Demo",
                    bullets=["Construí APIs con Python y FastAPI."],
                )
            ],
        )
        self.job = JobDescription(
            job_title="Desarrolladora de APIs",
            raw_description=(
                "Responsabilidades: desarrollar APIs con Python. "
                "Requisito: gestión de equipos."
            ),
        )
        self.draft = {
            "tailored_summary": "Desarrolladora backend con experiencia en servicios web y Python.",
            "summary_evidence_source_ids": ["summary", "skill:0"],
            "matched_requirements": [
                {
                    "text": "desarrollar APIs con Python",
                    "evidence_source_ids": ["skill:0", "experience:0:bullet:0"],
                }
            ],
            "missing_requirements": ["gestión de equipos"],
            "matched_skill_source_ids": ["skill:0"],
            "selected_bullets": [
                {
                    "source_id": "experience:0:bullet:0",
                    "tailored_text": "Desarrollé APIs backend con Python y FastAPI.",
                }
            ],
        }

    def _engine(self, draft: dict[str, object], opener=None) -> OllamaTailoringEngine:
        body = json.dumps(
            {"message": {"content": json.dumps(draft, ensure_ascii=False)}},
            ensure_ascii=False,
        ).encode("utf-8")
        return OllamaTailoringEngine(
            opener=opener or (lambda request, timeout: BytesIO(body)),
        )

    def test_ollama_draft_maps_source_references_and_rewrites(self) -> None:
        result = self._engine(self.draft).match(self.profile, self.job)

        self.assertEqual(result.initial_match_score, 50)
        self.assertEqual(
            result.keyword_match.matched,
            ["desarrollar APIs con Python"],
        )
        self.assertEqual(result.keyword_match.missing, ["gestión de equipos"])
        self.assertEqual(result.matched_skills, ["Python"])
        self.assertEqual(
            result.matched_bullets[0].text,
            "Construí APIs con Python y FastAPI.",
        )
        self.assertEqual(
            result.matched_bullets[0].tailored_text,
            "Desarrollé APIs backend con Python y FastAPI.",
        )
        self.assertEqual(
            [item.text for item in result.summary_evidence],
            ["Experiencia en desarrollo de servicios web.", "Python"],
        )

    def test_ollama_extracts_a_structured_master_profile(self) -> None:
        extracted = {
            "headline": "Desarrolladora backend",
            "summary": "Experiencia creando servicios web.",
            "years_of_experience": 0,
            "primary_industry": None,
            "skills": ["Python", "FastAPI"],
            "experiences": [
                {
                    "role": "Desarrolladora backend",
                    "company": "Empresa Demo",
                    "bullets": ["Construí APIs con Python."],
                }
            ],
            "education": [],
            "certifications": [],
            "projects": [],
            "languages": [],
        }
        captured: dict[str, object] = {}
        body = json.dumps(
            {"message": {"content": json.dumps(extracted, ensure_ascii=False)}},
            ensure_ascii=False,
        ).encode("utf-8")

        def capture_request(request, *, timeout):
            captured["payload"] = json.loads(request.data)
            return BytesIO(body)

        engine = self._engine(extracted, opener=capture_request)
        profile = engine.extract_master_profile("Experiencia profesional: Python.")

        self.assertEqual(profile.skills, ["Python", "FastAPI"])
        self.assertEqual(profile.summary, "Experiencia creando servicios web.")
        self.assertEqual(profile.experiences[0].company, "Empresa Demo")
        request_payload = captured["payload"]
        self.assertIn("headline", request_payload["format"]["required"])
        self.assertIn("summary", request_payload["format"]["required"])
        self.assertIn("no inventes", request_payload["messages"][0]["content"].casefold())

    def test_ollama_rejects_requirements_not_quoted_from_the_job(self) -> None:
        invalid_draft = {
            **self.draft,
            "missing_requirements": ["liderazgo ejecutivo"],
        }

        with self.assertRaisesRegex(LLMProviderError, "no aparece en la vacante"):
            self._engine(invalid_draft).match(self.profile, self.job)

    def test_ollama_request_uses_configured_model_and_profile_only(self) -> None:
        body = json.dumps(
            {"message": {"content": json.dumps(self.draft)}},
        ).encode()
        captured: dict[str, object] = {}

        def capture_request(request, *, timeout):
            captured["url"] = request.full_url
            captured["timeout"] = timeout
            captured["payload"] = json.loads(request.data)
            return BytesIO(body)

        engine = OllamaTailoringEngine(
            base_url="http://localhost:11435",
            model_name="test-model",
            timeout_seconds=27,
            opener=capture_request,
        )
        engine.match(self.profile, self.job)

        request_payload = captured["payload"]
        self.assertEqual(captured["url"], "http://localhost:11435/api/chat")
        self.assertEqual(captured["timeout"], 27)
        self.assertEqual(request_payload["model"], "test-model")
        self.assertFalse(request_payload["stream"])
        self.assertIn("format", request_payload)
        prompt = json.loads(request_payload["messages"][1]["content"])
        self.assertIn("master_profile", prompt)
        self.assertNotIn("pii_profile", prompt)

    def test_ollama_explains_when_model_is_not_installed(self) -> None:
        def missing_model(request, *, timeout):
            raise HTTPError(request.full_url, 404, "not found", {}, None)

        with self.assertRaisesRegex(LLMProviderError, "ollama pull gemma3:4b"):
            self._engine(self.draft, opener=missing_model).match(
                self.profile,
                self.job,
            )

    def test_ollama_reports_service_unavailable_explicitly(self) -> None:
        def fail_to_connect(request, timeout):
            raise URLError("connection refused")

        with self.assertRaisesRegex(LLMProviderError, "Inicia Ollama"):
            self._engine(self.draft, opener=fail_to_connect).match(
                self.profile,
                self.job,
            )


class GeneratorTests(unittest.TestCase):
    def setUp(self) -> None:
        profile = MasterProfile(
            headline="Mi titular",
            summary="Mi resumen exacto.",
            skills=["SQL"],
            experiences=[
                Experience(
                    role="Analista",
                    company="Compañía",
                    bullets=["Reduje tiempos en 25 minutos."],
                )
            ],
        )
        match = MatchResult(
            initial_match_score=100,
            keyword_match={"matched": ["SQL"], "missing": []},
            matched_skills=["SQL"],
            matched_bullets=[
                {
                    "experience_index": 0,
                    "bullet_index": 0,
                    "text": "Reduje tiempos en 25 minutos.",
                    "score": 1.0,
                }
            ],
        )
        self.result = build_tailored_result(profile, match)
        self.pii = PIIProfile(
            full_name="Nombre Apellido",
            email="persona@example.com",
            phone="+1 555 0100",
        )

    def test_generated_document_only_uses_source_profile_content(self) -> None:
        plain = render_plain_text(self.result.content, self.pii)
        self.assertIn("Mi resumen exacto.", plain)
        self.assertIn("Reduje tiempos en 25 minutos.", plain)
        self.assertNotIn("aumenté", plain)

    def test_tailored_profile_keeps_source_certifications(self) -> None:
        profile = MasterProfile(
            certifications=[Certification(name="Certificación original")],
        )
        match = MatchResult(
            initial_match_score=0,
            keyword_match={"matched": [], "missing": []},
        )

        tailored = generate_tailored_profile(profile, match)

        self.assertEqual(
            tailored.certifications,
            [Certification(name="Certificación original")],
        )

    def test_generator_ignores_modified_match_text(self) -> None:
        profile = MasterProfile(
            experiences=[
                Experience(
                    role="Analista",
                    company="Compañía",
                    bullets=["Logro original."],
                )
            ]
        )
        match = MatchResult(
            initial_match_score=100,
            keyword_match={"matched": ["Analista"], "missing": []},
            matched_bullets=[
                {
                    "experience_index": 0,
                    "bullet_index": 0,
                    "text": "Hecho inventado.",
                    "score": 1.0,
                }
            ],
        )
        tailored = generate_tailored_profile(profile, match)
        self.assertEqual(tailored.experiences[0].bullets, ["Logro original."])

    def test_generator_orders_bullets_by_match_relevance(self) -> None:
        profile = MasterProfile(
            experiences=[
                Experience(
                    role="Analista",
                    company="Compañía",
                    bullets=["Logro de menor relevancia.", "Logro más relevante."],
                )
            ]
        )
        match = MatchResult(
            initial_match_score=100,
            keyword_match={"matched": ["Analista"], "missing": []},
            matched_bullets=[
                {
                    "experience_index": 0,
                    "bullet_index": 1,
                    "text": "El matcher devuelve el índice; se usa el contenido de origen.",
                    "score": 0.9,
                },
                {
                    "experience_index": 0,
                    "bullet_index": 0,
                    "text": "El matcher devuelve el índice; se usa el contenido de origen.",
                    "score": 0.4,
                },
            ],
        )
        tailored = generate_tailored_profile(profile, match)
        self.assertEqual(
            tailored.experiences[0].bullets,
            ["Logro más relevante.", "Logro de menor relevancia."],
        )

    def test_html_escapes_user_content_and_is_one_column(self) -> None:
        self.result.content.summary = "<script>alert(1)</script>"
        html = render_one_column_html(self.result.content, self.pii)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)
        self.assertNotIn("grid", html)
        self.assertNotIn("absolute", html)

    def test_docx_has_expected_signature_and_text(self) -> None:
        self.result.content.certifications = [
            Certification(name="Fundamentos de Microsoft Azure"),
        ]
        data = generate_docx_bytes(self.result, self.pii)
        document = Document(BytesIO(data))
        paragraphs = "\n".join(paragraph.text for paragraph in document.paragraphs)
        self.assertTrue(data.startswith(b"PK"))
        self.assertIn("Nombre Apellido", paragraphs)
        self.assertIn("Reduje tiempos en 25 minutos.", paragraphs)
        self.assertIn("Fundamentos de Microsoft Azure", paragraphs)

    def test_project_links_are_clickable_in_pdf_html_and_docx(self) -> None:
        url = "https://github.com/example/project"
        self.result.content.projects = [
            Project(
                name="Proyecto",
                links=[ProjectLink(label="GitHub", url=url)],
            )
        ]

        html = render_one_column_html(self.result.content, self.pii)
        plain = render_plain_text(self.result.content, self.pii)
        docx = Document(BytesIO(generate_docx_bytes(self.result, self.pii)))
        hyperlink_targets = [
            relationship.target_ref
            for relationship in docx.part.rels.values()
            if relationship.reltype == RELATIONSHIP_TYPE.HYPERLINK
        ]

        self.assertIn(f'href="{url}"', html)
        self.assertIn(f"GitHub: {url}", plain)
        self.assertIn(url, hyperlink_targets)

    def test_certifications_and_github_are_in_exports(self) -> None:
        self.result.content.certifications = [
            Certification(name="CompTIA Security+"),
        ]
        self.pii.github_url = "https://github.com/example"

        html = render_one_column_html(self.result.content, self.pii)
        plain = render_plain_text(self.result.content, self.pii)
        docx = Document(BytesIO(generate_docx_bytes(self.result, self.pii)))
        paragraphs = "\n".join(paragraph.text for paragraph in docx.paragraphs)

        self.assertIn("<h2>Certificaciones</h2>", html)
        self.assertIn("CompTIA Security+", plain)
        self.assertIn("https://github.com/example", plain)
        self.assertIn("CompTIA Security+", paragraphs)
        self.assertIn("https://github.com/example", paragraphs)


class ApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(create_app(SemanticMatcher()))
        self.payload = {
            "master_profile": {
                "headline": "Desarrollador",
                "skills": ["Python"],
                "experiences": [
                    {
                        "role": "Backend",
                        "company": "Empresa",
                        "bullets": ["Desarrollé servicios con Python."],
                    }
                ],
            },
            "job_description": {
                "job_title": "Backend",
                "raw_description": "Se requiere Python.",
                "required_skills": ["Python"],
            },
        }
        self.tailored_result = self.client.post(
            "/api/cv/tailor",
            json=self.payload,
        ).json()

    def test_health_endpoint(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_default_health_reports_local_provider_and_model(self) -> None:
        with patch.dict(
            "os.environ",
            {
                "CV_AI_PROVIDER": "ollama",
                "OLLAMA_MODEL": "test-model",
            },
        ):
            client = TestClient(create_app())

        response = client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["engine"], "Ollama")
        self.assertEqual(response.json()["model"], "test-model")

    def test_tailor_endpoint_reports_missing_ollama_as_service_unavailable(self) -> None:
        class UnavailableEngine:
            provider_name = "Ollama"

            def match(self, profile, job):
                raise LLMProviderError(
                    "No se pudo conectar con Ollama. Inicia Ollama y vuelve a intentarlo."
                )

        client = TestClient(create_app(UnavailableEngine()))
        response = client.post("/api/cv/tailor", json=self.payload)

        self.assertEqual(response.status_code, 503)
        self.assertIn("Inicia Ollama", response.json()["detail"])

    def test_root_serves_frontend_application(self) -> None:
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertIn("Tu perfil maestro", response.text)

    def test_docx_import_extracts_sections_and_bullets(self) -> None:
        source = Document()
        source.add_paragraph("NOMBRE APELLIDO")
        source.add_heading("Contacto", level=1)
        source.add_paragraph("Correo electrónico: persona@example.com")
        source.add_paragraph("Teléfono: +52 555 0100")
        source.add_paragraph("GitHub: https://github.com/example")
        source.add_heading("Perfil profesional", level=1)
        source.add_paragraph("Desarrolladora con experiencia en servicios web.")
        source.add_heading("Habilidades", level=1)
        source.add_paragraph("Python, FastAPI")
        source.add_heading("Certificaciones", level=1)
        source.add_paragraph("Fundamentos de Microsoft Azure")
        source.add_heading("Experiencia profesional", level=1)
        source.add_paragraph("Desarrolladora | Empresa Demo")
        source.add_paragraph("Construí APIs con Python.", style="List Bullet")
        source.add_heading("Educación", level=1)
        table = source.add_table(rows=1, cols=1)
        table.cell(0, 0).text = "Universidad Demo | Ingeniería"
        source.add_heading("Projects", level=1)
        source.add_paragraph("Demo API")
        source.add_heading("Languages", level=1)
        source.add_paragraph("Español | Nativo")
        source.add_paragraph("Perfil objetivo: Soporte de aplicaciones y conectividad.")
        source.add_paragraph("Experiencia práctica con dispositivos.")
        document_bytes = BytesIO()
        source.save(document_bytes)

        response = self.client.post(
            "/api/cv/import",
            content=document_bytes.getvalue(),
            headers={
                "Content-Type": (
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                )
            },
        )

        self.assertEqual(response.status_code, 200)
        preview = response.json()
        self.assertEqual(preview["summary"][0]["text"], "Desarrolladora con experiencia en servicios web.")
        self.assertEqual(preview["preamble"][0]["text"], "NOMBRE APELLIDO")
        self.assertEqual(preview["contact"][0]["text"], "Correo electrónico: persona@example.com")
        self.assertEqual([line["text"] for line in preview["skills"]], ["Python, FastAPI"])
        self.assertTrue(preview["experience"][1]["is_bullet"])
        self.assertEqual(preview["education"][0]["text"], "Universidad Demo | Ingeniería")
        self.assertEqual(preview["projects"][0]["text"], "Demo API")
        self.assertEqual(preview["languages"][0]["text"], "Español | Nativo")
        self.assertEqual(
            [line["text"] for line in preview["certifications"]],
            ["Fundamentos de Microsoft Azure"],
        )
        self.assertIn(
            "Soporte de aplicaciones y conectividad.",
            [line["text"] for line in preview["summary"]],
        )
        self.assertIn(
            "Experiencia práctica con dispositivos.",
            [line["text"] for line in preview["summary"]],
        )
        self.assertEqual(
            set(preview["detected_sections"]),
            {
                "contact",
                "summary",
                "skills",
                "experience",
                "education",
                "certifications",
                "projects",
                "languages",
            },
        )

    def test_cv_import_uses_ollama_suggestion_without_sending_contact_data(self) -> None:
        source = Document()
        source.add_paragraph("NOMBRE APELLIDO")
        source.add_heading("Contacto", level=1)
        source.add_paragraph("Correo electrónico: persona@example.com")
        source.add_paragraph("Teléfono: +52 555 0100")
        source.add_heading("Perfil profesional", level=1)
        source.add_paragraph("Desarrolladora con experiencia en servicios web.")
        document_bytes = BytesIO()
        source.save(document_bytes)

        extracted = {
            "headline": "Desarrolladora backend",
            "summary": "Experiencia creando servicios web.",
            "years_of_experience": 0,
            "primary_industry": None,
            "skills": ["Python"],
            "experiences": [],
            "education": [],
            "certifications": [],
            "projects": [],
            "languages": [],
        }
        body = json.dumps(
            {"message": {"content": json.dumps(extracted, ensure_ascii=False)}},
            ensure_ascii=False,
        ).encode("utf-8")
        captured: dict[str, object] = {}

        def capture_request(request, *, timeout):
            captured["payload"] = json.loads(request.data)
            return BytesIO(body)

        engine = OllamaTailoringEngine(opener=capture_request)
        client = TestClient(create_app(engine))
        response = client.post(
            "/api/cv/import",
            content=document_bytes.getvalue(),
            headers={
                "Content-Type": (
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                )
            },
        )

        self.assertEqual(response.status_code, 200)
        preview = response.json()
        self.assertEqual(
            preview["profile_suggestion"]["headline"],
            "Desarrolladora backend",
        )
        self.assertEqual(preview["profile_suggestion"]["skills"], ["Python"])
        self.assertEqual(preview["contact"][0]["text"], "Correo electrónico: persona@example.com")
        request_payload = captured["payload"]
        user_content = request_payload["messages"][1]["content"]
        self.assertIn("Desarrolladora con experiencia en servicios web.", user_content)
        self.assertNotIn("NOMBRE APELLIDO", user_content)
        self.assertNotIn("persona@example.com", user_content)
        self.assertNotIn("+52 555 0100", user_content)

    def test_cv_import_reports_ollama_failure_and_keeps_rules_preview(self) -> None:
        source = Document()
        source.add_heading("Perfil profesional", level=1)
        source.add_paragraph("Analista con experiencia en soporte técnico.")
        document_bytes = BytesIO()
        source.save(document_bytes)

        def fail_to_connect(request, *, timeout):
            raise URLError("connection refused")

        engine = OllamaTailoringEngine(opener=fail_to_connect)
        client = TestClient(create_app(engine))
        response = client.post(
            "/api/cv/import",
            content=document_bytes.getvalue(),
            headers={
                "Content-Type": (
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                )
            },
        )

        self.assertEqual(response.status_code, 200)
        preview = response.json()
        self.assertIsNone(preview["profile_suggestion"])
        self.assertIn("Inicia Ollama", preview["profile_import_error"])
        self.assertEqual(
            preview["summary"][0]["text"],
            "Analista con experiencia en soporte técnico.",
        )

    def test_job_docx_import_preserves_text_and_detects_title_and_company(self) -> None:
        source = Document()
        source.add_heading("Título del puesto", level=1)
        source.add_paragraph("Analista SOC Junior")
        source.add_paragraph("Empresa: Seguridad Demo")
        source.add_heading("Responsabilidades principales", level=1)
        source.add_paragraph("Monitorear alertas y documentar incidentes.", style="List Bullet")
        document_bytes = BytesIO()
        source.save(document_bytes)

        response = self.client.post(
            "/api/job/import",
            content=document_bytes.getvalue(),
            headers={
                "Content-Type": (
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                )
            },
        )

        self.assertEqual(response.status_code, 200)
        preview = response.json()
        self.assertEqual(preview["job_title"], "Analista SOC Junior")
        self.assertEqual(preview["company_name"], "Seguridad Demo")
        self.assertEqual(
            preview["raw_description"],
            "Título del puesto\nAnalista SOC Junior\nEmpresa: Seguridad Demo\n"
            "Responsabilidades principales\n- Monitorear alertas y documentar incidentes.",
        )
        self.assertIn("responsibilities", preview["detected_sections"])
        self.assertEqual(preview["required_skills"], [])

    def test_cv_import_classifies_objective_and_technical_profile_sections(self) -> None:
        source = Document()
        source.add_paragraph("REFERENCIAS")
        source.add_paragraph("Contacto de referencia: referencia@example.com")
        source.add_paragraph(
            "Perfil objetivo: Técnico de soporte especializado en redes."
        )
        source.add_paragraph(
            "Experiencia práctica resolviendo problemas de conectividad."
        )
        source.add_paragraph("Soporte técnico de sistemas POS")
        source.add_paragraph(
            "Diagnóstico de problemas de conectividad.",
            style="List Bullet",
        )
        source.add_paragraph(
            "A. Competencias con experiencia práctica que conviene priorizar"
        )
        source.add_paragraph("Configuración de redes.", style="List Bullet")
        source.add_heading("Inteligencia artificial y tecnologías emergentes", level=1)
        source.add_paragraph("Herramientas de IA")
        source.add_paragraph("Uso de asistentes de IA para consultas técnicas.", style="List Bullet")
        document_bytes = BytesIO()
        source.save(document_bytes)

        response = self.client.post(
            "/api/cv/import",
            content=document_bytes.getvalue(),
            headers={
                "Content-Type": (
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                )
            },
        )

        self.assertEqual(response.status_code, 200)
        preview = response.json()
        self.assertEqual(
            [line["text"] for line in preview["summary"]],
            [
                "Técnico de soporte especializado en redes.",
                "Experiencia práctica resolviendo problemas de conectividad.",
            ],
        )
        self.assertIn(
            "Diagnóstico de problemas de conectividad.",
            [line["text"] for line in preview["skills"]],
        )
        self.assertIn(
            "Uso de asistentes de IA para consultas técnicas.",
            [line["text"] for line in preview["skills"]],
        )
        self.assertEqual(preview["unclassified"][0]["text"], "REFERENCIAS")
        self.assertIn("summary", preview["detected_sections"])
        self.assertIn("skills", preview["detected_sections"])

    def test_job_import_extracts_objective_and_technical_skill_bullets(self) -> None:
        source = Document()
        source.add_heading("Objetivo del puesto", level=1)
        source.add_paragraph("Mantener la conectividad de la red.")
        source.add_heading("Conocimientos técnicos clave", level=1)
        source.add_paragraph(
            "Redes: TCP/IP, DNS, firewalls (IDS/IPS, WAF).",
            style="List Bullet",
        )
        document_bytes = BytesIO()
        source.save(document_bytes)

        response = self.client.post(
            "/api/job/import",
            content=document_bytes.getvalue(),
            headers={
                "Content-Type": (
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                )
            },
        )

        self.assertEqual(response.status_code, 200)
        preview = response.json()
        self.assertIn("objective", preview["detected_sections"])
        self.assertIn("technical_skills", preview["detected_sections"])
        self.assertEqual(
            preview["required_skills"],
            ["Redes", "TCP/IP", "DNS", "firewalls (IDS/IPS / WAF)"],
        )
        self.assertIn("- Redes: TCP/IP", preview["raw_description"])

    def test_cv_import_starts_summary_after_unlabeled_contact_data(self) -> None:
        source = Document()
        source.add_heading("Contacto", level=1)
        source.add_paragraph("Correo: persona@example.com")
        source.add_paragraph("Analista con experiencia en operaciones de seguridad.")
        document_bytes = BytesIO()
        source.save(document_bytes)

        response = self.client.post(
            "/api/cv/import",
            content=document_bytes.getvalue(),
            headers={
                "Content-Type": (
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                )
            },
        )

        self.assertEqual(response.status_code, 200)
        preview = response.json()
        self.assertEqual(
            preview["summary"][0]["text"],
            "Analista con experiencia en operaciones de seguridad.",
        )
        self.assertIn("summary", preview["detected_sections"])

    def test_docx_import_rejects_non_docx_content(self) -> None:
        response = self.client.post("/api/cv/import", content=b"not a DOCX")
        self.assertEqual(response.status_code, 400)

    def test_job_docx_import_rejects_non_docx_content(self) -> None:
        response = self.client.post("/api/job/import", content=b"not a DOCX")
        self.assertEqual(response.status_code, 400)

    def test_tailor_endpoint_returns_score_and_existing_content(self) -> None:
        response = self.client.post("/api/cv/tailor", json=self.payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["initial_match_score"], 100)
        self.assertEqual(
            data["content"]["experiences"][0]["bullets"][0],
            "Desarrollé servicios con Python.",
        )
        self.assertEqual(
            data["matched_bullets"][0]["text"],
            "Desarrollé servicios con Python.",
        )
        self.assertNotIn("email", data)
        self.assertNotIn("full_name", data)

    def test_export_endpoint_returns_docx_attachment(self) -> None:
        payload = {
            **self.payload,
            "tailored_result": self.tailored_result,
            "pii_profile": {
                "full_name": "Nombre Apellido",
                "email": "persona@example.com",
            },
            "format": "docx",
        }
        response = self.client.post("/api/cv/export", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment;", response.headers["content-disposition"])
        self.assertTrue(response.content.startswith(b"PK"))

    def test_export_respects_excluded_bullets(self) -> None:
        payload = {
            **self.payload,
            "tailored_result": self.tailored_result,
            "pii_profile": {
                "full_name": "Nombre Apellido",
                "email": "persona@example.com",
            },
            "format": "docx",
            "selected_bullets": [],
        }
        response = self.client.post("/api/cv/export", json=payload)
        document = Document(BytesIO(response.content))
        paragraph_text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Desarrollé servicios con Python.", paragraph_text)

    def test_export_uses_reviewed_adapted_bullet_text(self) -> None:
        result = {
            **self.tailored_result,
            "matched_bullets": [
                {
                    **self.tailored_result["matched_bullets"][0],
                    "tailored_text": "Implementé servicios backend usando Python.",
                }
            ],
        }
        payload = {
            **self.payload,
            "tailored_result": result,
            "pii_profile": {
                "full_name": "Nombre Apellido",
                "email": "persona@example.com",
            },
            "format": "docx",
        }

        response = self.client.post("/api/cv/export", json=payload)
        self.assertEqual(response.status_code, 200, response.text)
        document = Document(BytesIO(response.content))
        paragraph_text = "\n".join(paragraph.text for paragraph in document.paragraphs)

        self.assertIn("Implementé servicios backend usando Python.", paragraph_text)
        self.assertNotIn("Desarrollé servicios con Python.", paragraph_text)

    def test_export_rejects_bullet_references_not_in_match(self) -> None:
        payload = {
            **self.payload,
            "tailored_result": self.tailored_result,
            "pii_profile": {
                "full_name": "Nombre Apellido",
                "email": "persona@example.com",
            },
            "format": "docx",
            "selected_bullets": [
                {"experience_index": 0, "bullet_index": 99},
            ],
        }
        response = self.client.post("/api/cv/export", json=payload)
        self.assertEqual(response.status_code, 422)

    def test_export_endpoint_returns_pdf_attachment(self) -> None:
        class FakeHTML:
            def __init__(self, string: str) -> None:
                self.string = string

            def write_pdf(self) -> bytes:
                return b"%PDF-1.7 test"

        payload = {
            **self.payload,
            "tailored_result": self.tailored_result,
            "pii_profile": {
                "full_name": "Nombre Apellido",
                "email": "persona@example.com",
            },
            "format": "pdf",
        }
        with patch.dict("sys.modules", {"weasyprint": SimpleNamespace(HTML=FakeHTML)}):
            response = self.client.post("/api/cv/export", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF-"))

    def test_pdf_export_reports_missing_rendering_dependencies(self) -> None:
        payload = {
            **self.payload,
            "tailored_result": self.tailored_result,
            "pii_profile": {
                "full_name": "Nombre Apellido",
                "email": "persona@example.com",
            },
            "format": "pdf",
        }
        with patch(
            "backend.main.generate_pdf_bytes",
            side_effect=OSError("native rendering library unavailable"),
        ):
            response = self.client.post("/api/cv/export", json=payload)

        self.assertEqual(response.status_code, 503)
        self.assertIn("formato DOCX", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
