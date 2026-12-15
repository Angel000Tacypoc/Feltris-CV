# Feltris ATS — Adaptador de CV a vacantes

Aplicación local para convertir el CV de cualquier persona en un **JSON Maestro Universal**, adaptarlo a una vacante y generar un **PDF o DOCX completo** sin pérdida de información.

El backend es FastAPI; el frontend es HTML, CSS y JavaScript sin framework ni proceso de build. Todo el procesamiento ocurre en tu equipo: la única dependencia externa es **Ollama**. No hay cuentas, base de datos de servidor ni envío de documentos a la nube.

## Qué hace actualmente

- **Extracción universal** de PDF (una o dos columnas), DOCX, TXT y Markdown sin mezclar columnas.
- **JSON Maestro estricto** (`MasterCV`) con datos personales, resumen, experiencia, educación, habilidades, idiomas, certificaciones y secciones adicionales.
- **Cobertura de extracción del 85 %** por palabras significativas normalizadas y recuperación automática de bloques omitidos.
- **Adaptación ligera (nivel 2):** la IA solo devuelve el resumen y los logros de cada experiencia. El servidor los mezcla sobre el perfil maestro y conserva intacto todo lo demás.
- **Guardarraíles deterministas:** no se pierden empleos, títulos, fechas, habilidades, certificaciones ni secciones. Los logros vacíos u omitidos se restauran desde el maestro.
- **Exportación robusta:** si el CV adaptado llega con diferencias en campos no editables, se restauran desde el maestro antes de renderizar. Solo se rechaza una pérdida estructural de experiencias o logros.
- **Métricas de rendimiento:** el backend registra segundos por etapa y contadores de Ollama (tokens de entrada/salida, velocidad y motivo de fin).
- **Multi-usuario local:** cada perfil del navegador mantiene su propio JSON Maestro e historial.
- **PDF y DOCX deterministas**, sin recortes ni alturas fijas, con todas las secciones dinámicas.

## Flujo de 4 pasos

1. **Extracción universal:** el navegador envía el CV (PDF, DOCX, TXT o MD, máximo 10 MB). El backend detecta el formato y devuelve los bloques con página y columna.
2. **JSON Maestro (extracción pura):** Ollama recibe el documento como texto lineal con marcadores de página, columna y tipo de bloque. El JSON resultante se valida con Pydantic y se audita contra el documento original.
3. **Adaptación a la vacante:** Ollama recibe solo el resumen, las experiencias editables y la vacante. Devuelve un `AdaptationDraft` con `resumen` y `experiencia: [{id, logros}]`; el servidor lo mezcla sobre el perfil maestro.
4. **Renderizado determinista:** el JSON final se convierte a PDF o DOCX sin volver a llamar a la IA.

La interfaz agrupa el trabajo en tres etapas visibles: **Preparar → Revisar → Exportar**.

## Requisitos

- **Python 3.11 o posterior.**
- **Ollama** instalado y en ejecución.
- Un modelo de texto descargado. Recomendado para 6 GB de VRAM: `qwen2.5:7b`. Alternativa más ligera: `gemma3:4b`.
- Navegador moderno con IndexedDB (Chrome, Edge, Firefox o similar).
- Opcional: `OLLAMA_VISION_MODEL` para PDFs escaneados sin capa de texto.

## Inicio rápido en Windows

1. Instala [Ollama](https://ollama.com/download) y déjalo en ejecución.
2. Descarga el modelo recomendado:

```powershell
ollama pull qwen2.5:7b
```

Si prefieres un modelo más ligero:

```powershell
ollama pull gemma3:4b
```

3. Crea tu archivo de configuración:

```powershell
Copy-Item .env.example .env
```

Para una GTX 1660 de 6 GB, deja `.env` así:

```dotenv
CV_AI_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:7b
OLLAMA_TIMEOUT_SECONDS=420
OLLAMA_NUM_CTX=8192
OLLAMA_MAX_NUM_CTX=8192
OLLAMA_VISION_MODEL=
ATS_CORS_ORIGINS=http://localhost:5500,http://127.0.0.1:5500
```

4. Ejecuta `start.bat` desde la carpeta del proyecto. La primera vez crea `.venv` e instala las dependencias de Python; necesita internet para esa instalación.
5. Abre `http://127.0.0.1:8000`.

La ruta `/` sirve la interfaz web y `/docs` la documentación interactiva de la API.

### Inicio manual

```powershell
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

## Configuración

El backend carga `.env` al iniciar. Las variables ya definidas en el proceso tienen prioridad sobre el archivo.

| Variable | Valor predeterminado | Uso |
|---|---|---|
| `CV_AI_PROVIDER` | `ollama` | Único proveedor del flujo de 4 pasos. |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Endpoint de Ollama. |
| `OLLAMA_MODEL` | `gemma3:4b` en el código | Modelo de texto. En 6 GB se recomienda `qwen2.5:7b`. |
| `OLLAMA_TIMEOUT_SECONDS` | `420` | Tiempo máximo por llamada a Ollama. Súbelo si tu equipo es más lento. |
| `OLLAMA_NUM_CTX` | `16384` en el código | Ventana de contexto. En 6 GB usa `8192`. |
| `OLLAMA_MAX_NUM_CTX` | `16384` en el código | Tope de ampliación si un JSON llega cortado. En 6 GB usa `8192`. |
| `OLLAMA_VISION_MODEL` | vacío | Modelo multimodal para PDFs escaneados. Si está vacío, esos PDFs devuelven un 422 claro. |
| `ATS_CORS_ORIGINS` | `http://localhost:5500,http://127.0.0.1:5500` | Orígenes permitidos si abres el frontend por separado. |

El backend fija `temperature=0`, `num_predict=-1` y `keep_alive=30m`. El contexto configurado es el que limita la salida. Si una respuesta se corta, el reintento empieza de cero sin reenviar el texto truncado y amplía el contexto hasta `OLLAMA_MAX_NUM_CTX`; si ya está en el máximo, se detiene con un error claro en vez de repetir la misma petición.

### GPU de 6 GB (GTX 1660)

Ollama decide cuánto modelo cabe en la GPU. Para reducir el uso de VRAM y evitar que parte del modelo se vaya a la RAM:

```powershell
setx OLLAMA_FLASH_ATTENTION 1
setx OLLAMA_KV_CACHE_TYPE q8_0
```

Si tus modelos están en otra unidad, fija también la ruta antes de iniciar Ollama:

```powershell
setx OLLAMA_MODELS "G:\ollama\models"
```

Cierra y vuelve a abrir Ollama (incluida la aplicación de bandeja) para que lea las variables. Comprueba el estado con:

```powershell
ollama ps
```

Lo ideal es ver `100% GPU`. Si aparece algo como `19%/81% CPU/GPU`, el modelo no cabe completo porque otras aplicaciones están usando la GPU. Cierra navegadores, VS Code, terminales con GPU o reduce `OLLAMA_NUM_CTX`. Con `qwen2.5:7b` y `ctx=8192`, la GTX 1660 puede mantener la mayor parte en GPU, pero no siempre el 100 % si el escritorio y otras apps consumen VRAM.

## Uso de la interfaz

### 1. Preparar el perfil maestro

- **Importar un CV:** pulsa «Rellenar con IA desde un CV» y elige un PDF, DOCX, TXT o Markdown. La IA extrae el JSON Maestro y rellena el formulario.
- **Revisar y corregir:** ajusta titular, resumen, habilidades, experiencia, educación, certificaciones, idiomas y secciones adicionales. El formulario es la fuente de verdad.
- **Guardar perfil:** «Guardar perfil» conserva el perfil en este navegador para el usuario activo.
- **Varios usuarios:** usa el selector «Perfil local» para crear o cambiar de perfil. Cada uno tiene su propio espacio en IndexedDB.
- **JSON opcional:** puedes importar un archivo JSON, cargar el JSON pegado al formulario o descargar una copia del perfil maestro.

### 2. Cargar la vacante

- Importa un PDF, DOCX, TXT o Markdown de la oferta, o pega el texto manualmente.
- Revisa el puesto y la empresa detectados.
- Añade habilidades clave si quieres priorizarlas; si lo dejas vacío, se estiman del texto.
- La aplicación no hace scraping ni accede a portales externos.

### 3. Analizar y adaptar

Pulsa **«Analizar y adaptar»**. La IA reescribe únicamente el resumen y los logros para acercarlos a la vacante. No inventa herramientas, métricas ni experiencia, y no elimina empleos ni logros.

Mientras trabaja, el backend muestra en consola el tiempo de cada etapa y las métricas de Ollama.

### 4. Revisar el resultado

- **Compatibilidad inicial:** estimación de afinidad basada en los requisitos que el modelo pudo relacionar con evidencia del perfil.
- **Requisitos clave:** palabras coincidentes y brechas que no se añaden al CV.
- **Resumen adaptado:** compara el resumen original con la propuesta y edítala si hace falta.
- **Logros adaptados:** cada logro pertenece a su experiencia original. Puedes editar el texto propuesto; no se elimina ningún empleo ni logro.
- **JSON adaptado completo:** disponible en un panel desplegable para revisión.

Si cambias el perfil o la vacante después de analizar, el resultado se invalida y la interfaz te pide volver a analizar antes de exportar.

### 5. Exportar

1. Elige **PDF** o **DOCX**.
2. Completa el nombre y el correo; el teléfono, la ubicación, LinkedIn, portafolio y GitHub son opcionales.
3. Pulsa **«Descargar CV»**.

La exportación no vuelve a llamar a la IA. El frontend envía el mismo perfil maestro con el que se adaptó y reconcilia el CV antes de exportar: conserva del adaptado solo `resumen` y `logros`, y toma el resto del maestro. El backend aplica la misma reparación si detecta diferencias en campos no editables.

Solo se rechaza la descarga cuando la cantidad de experiencias o de logros no coincide con la del maestro (pérdida estructural). En ese caso vuelve a analizar.

Opcionalmente, el CV descargado puede guardarse en el historial local del navegador.

## Qué se conserva y qué se puede editar

| Campo | Durante la adaptación | En la revisión |
|---|---|---|
| `datos_personales` | No cambia | Editable en los campos de contacto antes de exportar |
| `resumen` | Lo reescribe la IA | Editable en el resultado |
| Experiencia: `puesto`, `empresa`, `ubicacion`, fechas, `actual`, `tecnologias` | No cambia | No editable |
| Experiencia: `logros` | Los reescribe la IA | Editable uno por uno |
| `educacion`, `habilidades`, `idiomas`, `certificaciones`, `secciones_adicionales` | No cambia | No editable |

## Privacidad y datos locales

- El backend es stateless: cada petición lleva su propio CV y no guarda documentos entre usuarios.
- En el navegador, el perfil se guarda en IndexedDB (`folio-ats-local`) bajo la clave `master:<usuario_id>` y el usuario activo en `localStorage` (`folio-ats-active-user`).
- El historial de CV exportados se guarda solo en este navegador y puedes borrarlo cuando quieras.
- Los datos de contacto forman parte del JSON Maestro y se usan al analizar y al generar el archivo.
- No publiques el puerto de Ollama (`11434`) directamente en internet.

## Rendimiento y logs

Medición real en una **GTX 1660 de 6 GB** con `qwen2.5:7b`, `ctx=8192` y un CV de 138 bloques:

| Etapa | Tiempo | Tokens de entrada | Tokens de salida |
|---|---:|---:|---:|
| Importación + JSON Maestro | ~174 s | 2 887 | 2 577 |
| Adaptación a la vacante | ~37 s | 1 923 | 477 |
| Exportación PDF/DOCX | < 1 s | — | — |

La importación está dominada por la generación del JSON Maestro (unos 137 s de los 174 s). La adaptación nivel 2 es mucho más rápida porque solo genera el resumen y los logros, no el CV completo.

Ejemplo de log del backend:

```text
Ollama qwen2.5:7b ctx=8192 intento=1/4: 174.4 s (carga 16.4 s), prompt 2887 tok a 136 tok/s, salida 2577 tok a 18.9 tok/s, done_reason=stop
Importación: extracción con IA: 173.9 s
Importación total: 174.4 s
Adaptación: llamada a IA: 37.1 s
Adaptación total: 37.1 s
Exportación docx: 0.1 s
```

Para mejorar el rendimiento:

- Mantén el modelo cargado: `keep_alive` es de 30 minutos.
- Usa `OLLAMA_NUM_CTX=8192` en 6 GB.
- Cierra aplicaciones que consuman VRAM.
- Si la importación tarda demasiado, prueba un modelo más pequeño o mantén el 100 % en GPU.

## API

- `GET /health` — estado del motor y modelos configurados.
- `POST /api/cv/import?filename=archivo.ext` — recibe bytes del CV y devuelve `{ master_cv, extraccion }`. También acepta el encabezado `X-Filename`.
- `POST /api/job/import?filename=archivo.ext` — recibe bytes de la vacante y devuelve `job_title`, `company_name`, `raw_description`, `required_skills` y `detected_sections`.
- `POST /api/cv/tailor` — recibe `{ master_cv, job_description }` y devuelve `{ cv_adaptado, informe }`.
- `POST /api/cv/export` — recibe `{ master_cv, cv_adaptado, format }` (`pdf` o `docx`) y devuelve el archivo. No llama a Ollama.

Ejemplo rápido:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

```powershell
curl.exe -X POST "http://127.0.0.1:8000/api/cv/import?filename=cv.docx" `
  -H "Content-Type: application/vnd.openxmlformats-officedocument.wordprocessingml.document" `
  --data-binary "@cv.docx"
```

El informe de adaptación incluye `puntaje_afinidad`, `palabras_clave_coincidentes`, `palabras_clave_faltantes`, `advertencias` y `reintentos`.

## Estructura del proyecto

```text
backend/
  main.py               API FastAPI, rutas, cargas y errores
  ai_engine.py          Cliente Ollama, prompts, reintentos y métricas
  document_extractor.py Extracción de PDF/DOCX/TXT/MD y texto para la IA
  importer.py           Adaptador de importación de vacantes
  schemas.py            MasterCV, AdaptationDraft, JobDescription y respuestas
  validators.py         IDs, cobertura, guardarraíles, mezcla y afinidad
  generator.py          Renderizado HTML/PDF/DOCX
  test_cv_engine.py     Pruebas del motor y de la API
frontend/
  index.html            Interfaz de tres etapas
  app.js                Estado, formulario, IndexedDB, revisión y exportación
  styles.css            Estilos
.env.example            Configuración de ejemplo
start.bat               Arranque en Windows
compose.yaml            Backend + Ollama en contenedores
Containerfile           Imagen del backend
```

## Pruebas

Instala las dependencias de desarrollo y ejecuta desde la raíz:

```powershell
python -m pip install -r requirements-dev.txt
python -m unittest backend.test_cv_engine -v
```

Las **39 pruebas** cubren esquemas estrictos, extracción PDF/DOCX/TXT, PDF escaneado, ruta visual opcional, motores de IA simulados, adaptación ligera, guardarraíles de no pérdida, reparación de exportación, renderizado HTML/PDF/DOCX de todos los campos, textos largos sin truncar y aislamiento entre usuarios.

## Contenedores

Podman o Docker son opcionales:

```powershell
podman compose up --build -d
podman compose exec ollama ollama pull qwen2.5:7b
```

La interfaz y la API quedan en `http://127.0.0.1:8000`. El contenedor de Ollama no publica su puerto al host. En contenedores, Ollama corre sin GPU salvo que configures el dispositivo; para aprovechar la GTX 1660, usa la instalación nativa de Ollama.

## Solución de problemas

### `GET /v1/models` devuelve 404 en el log

Es una petición de una herramienta local que usa la convención de OpenAI para descubrir modelos. Tu backend solo expone `/health` y `/api/...`, así que responde 404 correctamente. No afecta al CV y puedes ignorarla.

### Error 422 al descargar el CV

Ya no debería ocurrir por diferencias en habilidades, certificaciones, secciones o puesto: esos campos se restauran desde el maestro. Solo aparece si el CV adaptado cambió la cantidad de experiencias o logros. Vuelve a analizar la vacante.

### Ollama no responde o el modelo no existe

Comprueba que Ollama esté iniciado y que el modelo de `OLLAMA_MODEL` esté descargado:

```powershell
ollama list
ollama ps
```

### El JSON llega cortado o la llamada supera el tiempo

Sube `OLLAMA_NUM_CTX` y `OLLAMA_MAX_NUM_CTX`, o aumenta `OLLAMA_TIMEOUT_SECONDS`. En 6 GB no superes `8192` para no desbordar la VRAM.

### El PDF escaneado devuelve 422

Configura `OLLAMA_VISION_MODEL` con un modelo multimodal de Ollama o usa un PDF con texto seleccionable.

### El PDF no se genera en Windows

Si faltan las bibliotecas nativas de WeasyPrint, el backend usa ReportLab como respaldo portable. También puedes descargar el CV en DOCX.

### La interfaz dice que el perfil o la vacante cambiaron

Es intencional: después de editar el perfil o la vacante hay que volver a analizar para que el resultado y la exportación sean consistentes.

## Notas de diseño

- El JSON Maestro es estricto (`extra="forbid"`) y los IDs (`exp_1`, `edu_1`, `cert_1`, `extra_1`) los asigna el servidor de forma determinista.
- La extracción usa texto lineal con marcadores de página y columna para reducir tokens frente al antiguo JSON por bloque.
- La cobertura se mide por tokens significativos normalizados, no por coincidencia literal, para aceptar listas separadas en elementos sin perder contenido.
- La adaptación no reintenta por diferencias semánticas: una respuesta válida se mezcla en el servidor y el guardarraíl repara lo que falte. Solo se reintenta por JSON inválido o truncado.
- La exportación es reproducible y no depende de la IA.
