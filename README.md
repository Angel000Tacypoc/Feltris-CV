# ATS CV

Aplicación local FastAPI para convertir el CV de cualquier usuario en un JSON Maestro Universal, adaptarlo a una vacante y generar un PDF o DOCX completo sin pérdida de información.

El flujo tiene 4 pasos estrictos:

1. Extracción universal de PDF (1 o 2 columnas), DOCX, TXT o Markdown sin mezclar columnas.
2. Extracción pura con Ollama a un JSON Maestro estricto (`MasterCV`) que incluye `secciones_adicionales`.
3. Adaptación JSON a JSON: solo cambian el resumen y los textos de logros; empleos, títulos, fechas, habilidades y secciones adicionales se conservan.
4. Renderizado determinista del JSON adaptado a PDF o DOCX, sin volver a llamar a la IA.

## Inicio rápido en Windows

Instala [Ollama](https://ollama.com/download) y descarga el modelo una vez:

```powershell
ollama pull gemma3:4b
```

Deja Ollama en ejecución, ejecuta `start.bat` desde la carpeta del proyecto y abre `http://127.0.0.1:8000`. La primera ejecución de `start.bat` crea un entorno virtual e instala las dependencias de Python; necesita internet para esa instalación.

Si prefieres iniciar manualmente:

```powershell
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

La ruta `/` contiene la interfaz web y `/docs` la documentación interactiva de la API.

## Proveedor de IA

Ollama es el único proveedor del flujo de 4 pasos. Copia `.env.example` como `.env`; el backend carga ese archivo al iniciar y las variables ya definidas en el proceso tienen prioridad.

Configuración disponible:

- `OLLAMA_BASE_URL`: endpoint de Ollama (predeterminado `http://127.0.0.1:11434`).
- `OLLAMA_MODEL`: modelo de texto (predeterminado `gemma3:4b`).
- `OLLAMA_TIMEOUT_SECONDS`: tiempo máximo por llamada (predeterminado `180`).
- `OLLAMA_NUM_CTX`: ventana de contexto del modelo (predeterminado `16384`). En una GPU de 6 GB como la GTX 1660 se recomienda `8192` con `qwen2.5:7b`, suficiente para un CV de 1 a 3 páginas sin desbordar la VRAM.
- `OLLAMA_MAX_NUM_CTX`: tope de la ampliación automática si un JSON llega cortado (predeterminado `16384`). En la GTX 1660 se recomienda también `8192` para impedir que un reintento desborde la VRAM hacia la RAM.
- `OLLAMA_VISION_MODEL`: opcional. Modelo multimodal de Ollama para PDFs escaneados sin capa de texto. Déjalo vacío para mostrar un error claro en esos PDFs.
- `CV_AI_PROVIDER`: debe ser `ollama`.

Ollama recibe el documento del CV para extraer el JSON Maestro y después el JSON Maestro + la vacante para adaptar. Los datos de contacto forman parte del JSON Maestro y se usan al analizar y al generar el archivo. No publiques el puerto de Ollama directamente en internet.

## Formatos y datos

- **CV:** PDF con texto seleccionable, DOCX, TXT o Markdown, máximo 10 MB. Los `.doc` antiguos no son compatibles. Los PDFs escaneados sin texto seleccionable devuelven un error 422 claro salvo que `OLLAMA_VISION_MODEL` esté configurado.
- **PDF de dos columnas:** se extraen bloques con página y columna usando coordenadas; el orden de lectura separa columna izquierda, columna derecha y encabezados de ancho completo.
- **DOCX:** párrafos, estilos, viñetas y tablas; las tablas de dos columnas se leen por columna sin concatenar celdas de la misma fila.
- **JSON Maestro:** claves `datos_personales`, `resumen`, `experiencia`, `educacion`, `habilidades`, `idiomas`, `certificaciones` y `secciones_adicionales` (`titulo`, `contenido`). Proyectos y cualquier otra sección extra se guardan en `secciones_adicionales`.
- **Cobertura de extracción:** cada bloque se valida por palabras significativas normalizadas (minúsculas, sin tildes ni puntuación), no como texto literal. Si al menos el 85 % aparece en el JSON —por ejemplo, cuando una lista se separa en elementos de un arreglo— se acepta. Si un bloque queda por debajo de ese umbral, se añade automáticamente a `secciones_adicionales` bajo «Información adicional recuperada» sin repetir la extracción completa en Ollama.
- **Adaptación:** la segunda llamada devuelve el mismo esquema. El backend comprueba con código que no falten experiencias ni logros y que no se hayan vaciado campos que tenían datos; si la IA incumple, reintenta y repara desde el maestro.
- **Exportación:** el JSON adaptado completo se renderiza en DOCX con `python-docx` o en PDF con WeasyPrint; si faltan las bibliotecas nativas de WeasyPrint en Windows, el PDF se genera con el respaldo portable ReportLab. No hay recortes ni alturas fijas.

## Multi-usuario local

El backend es stateless: cada petición lleva su propio CV y no guarda datos entre usuarios. En el navegador, cada perfil local tiene un `usuario_id` que separa las claves de IndexedDB (`master:<usuario_id>`) y el historial. La interfaz incluye un selector para crear y cambiar de perfil local. No hay cuentas ni base de datos de servidor en esta fase.

## Importación de vacantes

La vacante se procesa localmente en `POST /api/job/import` (PDF, DOCX, TXT o MD). Conserva el texto completo, detecta título y empresa cuando aparecen con etiquetas reconocibles y propone habilidades desde la sección de conocimientos técnicos para que las revises antes de analizar.

## Pruebas

Instala las dependencias de desarrollo y ejecuta desde la raíz del proyecto:

```powershell
python -m pip install -r requirements-dev.txt
python -m unittest backend.test_cv_engine -v
```

Las pruebas cubren esquemas estrictos, extracción PDF/DOCX/TXT, PDF escaneado, ruta visual opcional, dos llamadas de IA simuladas con reintentos, guardarraíles de no pérdida, renderizado HTML/PDF/DOCX de todos los campos, textos largos sin truncar y aislamiento entre usuarios.

## Contenedores

Podman es opcional. Para ejecutar la aplicación y Ollama en contenedores:

```powershell
podman compose up --build -d
podman compose exec ollama ollama pull gemma3:4b
```

La interfaz y la API quedan en `http://127.0.0.1:8000`. El contenedor de Ollama no publica su puerto al host.

## API

- `GET /health`: estado del motor y modelos configurados.
- `POST /api/cv/import?filename=archivo.ext`: recibe bytes del CV (PDF, DOCX, TXT o MD) y devuelve `{ master_cv, extraccion }`.
- `POST /api/job/import?filename=archivo.ext`: recibe bytes de la vacante y devuelve `job_title`, `company_name`, `raw_description`, `required_skills` y `detected_sections`.
- `POST /api/cv/tailor`: recibe `{ master_cv, job_description }` y devuelve `{ cv_adaptado, informe }`. `informe` contiene afinidad, palabras clave y advertencias.
- `POST /api/cv/export`: recibe `{ master_cv, cv_adaptado, format }` (`pdf` o `docx`), valida los guardarraíles y devuelve el archivo sin llamar a Ollama.
