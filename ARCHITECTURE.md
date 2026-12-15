# Arquitectura actual

## Stack tecnológico

- **Backend:** Python 3.11+, FastAPI, Uvicorn y Pydantic v2 para API, validación estricta de esquemas y guardarraíles deterministas.
- **Frontend:** HTML, CSS y JavaScript ES modules sin framework ni proceso de build; usa `fetch`, IndexedDB, `localStorage` y Blob. Cada usuario local tiene su propio `usuario_id` y espacio separado de perfiles e historial.
- **DOCX:** `python-docx` para leer y generar documentos; `lxml` para XML de DOCX.
- **PDF:** `pdfplumber` extrae texto con coordenadas para separar columnas; WeasyPrint convierte el HTML a PDF y existe un fallback portable con ReportLab si faltan las bibliotecas nativas de WeasyPrint en Windows.
- **IA generativa:** Ollama mediante HTTP directo (`urllib.request`) en `backend/ai_engine.py`. El flujo estricto usa dos llamadas con salidas estructuradas (`format` con JSON Schema de Pydantic) y reintentos acotados.
- **Visión opcional:** si se configura `OLLAMA_VISION_MODEL`, los PDFs escaneados sin texto seleccionable se rasterizan con `pypdfium2` y se envían al modelo visual de Ollama. Sin ese modelo se devuelve un error 422 explícito.
- **Configuración y pruebas:** `python-dotenv`; `unittest`, FastAPI `TestClient`, HTTPX y `reportlab` para fixtures PDF.
- **Ejecución:** `start.bat` inicia Uvicorn en Windows; `Containerfile` y `compose.yaml` permiten ejecutar backend y Ollama en contenedores.

## Estructura principal

- `backend/`
  - `main.py`: aplicación FastAPI, rutas, validación de subidas y errores HTTP.
  - `document_extractor.py`: extracción universal de PDF (1 o 2 columnas por geometría), DOCX (párrafos, encabezados y tablas por columnas), TXT/MD y rasterizado opcional de páginas.
  - `importer.py`: adaptador de extracción para vacantes y utilidades de importación.
  - `ai_engine.py`: cliente Ollama, prompts de extracción literal y adaptación, llamadas estructuradas con reintentos y ruta visual opcional.
  - `schemas.py`: `MasterCV` estricto (JSON Maestro Universal), `JobDescription`, respuestas de importación/adaptación y solicitudes de exportación.
  - `validators.py`: IDs deterministas, auditoría de bloques omitidos, reglas de integridad de la adaptación, reparación determinista desde el maestro, palabras clave e informe.
  - `generator.py`: renderizado determinista del JSON completo a HTML/PDF/DOCX, incluidas `secciones_adicionales`.
  - `matcher.py`: fachada mínima de palabras clave; ya no recorta ni altera el CV.
  - `test_cv_engine.py`: pruebas de esquemas, extracción, motores IA simulados, guardarraíles, API, renderizado y aislamiento entre usuarios.
- `frontend/`
  - `index.html`, `app.js`, `styles.css`: carga universal, edición del JSON Maestro, selector de perfiles locales, revisión del adaptado y exportación.
- `requirements.txt` / `requirements-dev.txt`: dependencias de ejecución / desarrollo.
- `.env.example`: configuración local, incluida `OLLAMA_VISION_MODEL` opcional.
- `ARCHITECTURE.md` / `README.md`: documentación técnica y de uso.
- `pruebas de referencia/`: documentos de ejemplo locales excluidos de Git.

## Flujo de 4 pasos estrictos

1. **Extracción universal:** el frontend envía el CV (PDF, DOCX, TXT o MD, máx. 10 MB) a `POST /api/cv/import?filename=...`. `document_extractor.py` detecta el formato y devuelve bloque por bloque con página y columna, sin mezclar columnas. Si el PDF no tiene capa de texto seleccionable se devuelve un 422 claro o se usa el modelo visual configurado.
2. **JSON Maestro Universal (extracción pura):** `ai_engine.py` envía los bloques estructurados a Ollama con el JSON Schema estricto de `MasterCV`: `datos_personales`, `resumen`, `experiencia`, `educacion`, `habilidades`, `idiomas`, `certificaciones` y `secciones_adicionales` (`titulo`, `contenido`). El prompt prohíbe resumir/omitir; el backend valida con Pydantic y audita la cobertura léxica de cada bloque (tokens significativos normalizados, umbral 85 %, sin exigir substring literal). Los fragmentos por debajo del umbral se recuperan deterministamente en `secciones_adicionales` sin repetir la extracción completa. Proyectos y cualquier otra sección van a `secciones_adicionales`.
3. **Adaptación a la vacante (JSON a JSON):** `POST /api/cv/tailor` recibe `master_cv` y `job_description`. La segunda llamada devuelve exactamente `MasterCV`; solo se permiten cambios en `resumen` y en los textos de `logros`. `validators.py` comprueba estructura y campos no vaciados; si la IA omite datos se reintenta y, en último caso, se reparan de forma determinista desde el maestro. La afinidad y palabras clave se devuelven como `informe` separado.
4. **Renderizado determinista:** `POST /api/cv/export` recibe `master_cv`, `cv_adaptado` y `format`. Verifica el guardarraíl contra el maestro y renderiza el JSON adaptado completo a PDF o DOCX sin volver a llamar a la IA. La plantilla HTML/PDF y el DOCX incluyen todas las secciones dinámicas y usan saltos de palabra y paginación sin alturas fijas ni recortes.

## Modelos, APIs y multi-usuario

- **JSON Maestro:** esquema único y estricto (`extra="forbid"`). Los IDs (`exp_1`, `edu_1`, `cert_1`, `extra_1`) los asigna el servidor de forma determinista.
- **Ollama:** `POST {OLLAMA_BASE_URL}/api/chat` con `OLLAMA_MODEL` (por defecto `gemma3:4b`), temperatura 0, `num_predict` ilimitado y `num_ctx` configurable (`OLLAMA_NUM_CTX`, por defecto 16384; en una GTX 1660 de 6 GB con `qwen2.5:7b` se recomienda 8192). Si la respuesta llega cortada (`done_reason=length` o JSON incompleto), se reinicia la petición sin reenviar el texto truncado y se duplica el contexto sin superar `OLLAMA_MAX_NUM_CTX` (por defecto 16384; 8192 en la GTX 1660). `OLLAMA_VISION_MODEL` habilita la ruta de imágenes para PDFs escaneados.
- **API propia:** `GET /health`; `POST /api/cv/import`; `POST /api/job/import`; `POST /api/cv/tailor`; `POST /api/cv/export`.
- **Multi-usuario:** el backend es stateless y no guarda documentos entre peticiones. En el navegador, `usuario_id` separa las claves de IndexedDB (`master:<usuario_id>`) y el historial; existe un selector para crear y cambiar de perfil local. No hay cuentas ni base de datos en servidor en esta fase.
- **Dependencia de IA:** el flujo de 4 pasos requiere `CV_AI_PROVIDER=ollama`; FastEmbed ya no participa en la adaptación ni en la extracción.
