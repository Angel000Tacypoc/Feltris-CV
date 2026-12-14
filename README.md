# ATS CV Tailor Engine

Aplicación local FastAPI para crear un borrador de CV enfocado en una vacante.
La interfaz se sirve desde el mismo origen que la API. Ollama redacta el
borrador a partir del perfil y la vacante; revisa sus propuestas antes de
exportar. El motor valida las citas de la vacante y las referencias a fuentes
del perfil, pero la revisión humana sigue siendo necesaria para confirmar que
cada reformulación conserva el significado.

## Inicio rápido en Windows

Instala [Ollama](https://ollama.com/download) y descarga el modelo una vez:

```powershell
ollama pull gemma3:4b
```

Deja Ollama en ejecución, ejecuta `start.bat` desde la carpeta del proyecto y
abre `http://127.0.0.1:8000`. La primera ejecución de `start.bat` crea un
entorno virtual e instala las dependencias de Python; necesita internet para
esa instalación. La descarga de Ollama y la instalación de las dependencias
son pasos independientes. El modelo queda guardado por Ollama y no se vuelve
a descargar en cada inicio. Si Ollama no está instalado, iniciado o no tiene
el modelo, el análisis muestra un error explicativo; el resto de la interfaz
sigue disponible.

Si prefieres iniciar manualmente:

```powershell
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

La ruta `/` contiene la interfaz web y `/docs` la documentación interactiva de
la API.

## Proveedor de IA

Ollama es el proveedor predeterminado. Para configuración local, copia
`.env.example` como `.env`; el backend carga ese archivo al iniciar y las
variables ya definidas en el proceso tienen prioridad. Compose también usa
`.env` para interpolar las opciones configurables del servicio.

Configuración disponible:

- `OLLAMA_BASE_URL`: endpoint de Ollama (predeterminado
  `http://127.0.0.1:11434`).
- `OLLAMA_MODEL`: nombre del modelo (predeterminado `gemma3:4b`).
- `OLLAMA_TIMEOUT_SECONDS`: tiempo máximo por análisis (predeterminado `180`).
- `CV_AI_PROVIDER=fastembed`: usa el comparador semántico anterior, sin
  generación ni reescritura. En este modo, `FASTEMBED_MODEL` selecciona el
  modelo y `FASTEMBED_CACHE_PATH` cambia su caché.

Ollama recibe el perfil profesional y el texto de la vacante; los datos de
contacto se agregan después, durante la exportación. Para uso en un servidor,
ejecuta Ollama como servicio separado y configura `OLLAMA_BASE_URL` con una
dirección accesible solo desde la red privada de la aplicación. No publiques
el puerto de Ollama directamente en internet ni incluyas los pesos del modelo
en la imagen de la aplicación.

## Datos guardados

El perfil se guarda en IndexedDB del navegador y se mantiene separado de los
datos de contacto. Los archivos exportados solo se conservan en el historial
local si marcas expresamente esa opción antes de exportar; esos archivos pueden
contener datos personales. Puedes descargar de nuevo cada archivo o borrar una
entrada o todo el historial. Borrar los datos del sitio en el navegador también
elimina estos datos locales.

Cada proyecto admite varios enlaces HTTP o HTTPS, como GitHub, una demo o un
perfil profesional. Aparecen como enlaces clicables en las exportaciones.

La importación `.docx` se procesa localmente. Con `CV_AI_PROVIDER=ollama`, Ollama
propone el perfil maestro estructurado a partir del texto profesional extraído;
los datos de contacto se excluyen del prompt. La importación por reglas queda
como respaldo si se usa FastEmbed o Ollama no puede generar la propuesta. Revisa
y corrige el formulario antes de guardar el perfil. Para la vacante, conserva
el texto completo, mantiene las viñetas, detecta el título y la empresa cuando
aparecen con etiquetas reconocibles y propone habilidades desde la sección de
conocimientos técnicos, mostradas una por línea para que puedas revisarlas.
Revisa los campos antes de analizar la vacante. La importación no contacta
servicios externos; al analizar, el
perfil profesional y la vacante se envían al servicio Ollama configurado. Los
datos de contacto no se envían al modelo. El límite es 10 MB; archivos `.doc`
no son compatibles.

## Exportación

DOCX se genera con `python-docx`; la interfaz lo selecciona por defecto para
facilitar la exportación en Windows. PDF usa WeasyPrint y puede requerir
dependencias nativas de renderizado; si no están disponibles, la API informa
el error y puedes exportar en DOCX.
Podman es opcional. Para correr la aplicación y Ollama en contenedores:

```powershell
podman compose up --build -d
podman compose exec ollama ollama pull gemma3:4b
```

La primera descarga del modelo puede tardar; sus pesos se conservan en el
volumen `ollama_models`. La interfaz y la API quedan en
`http://127.0.0.1:8000`. El contenedor de Ollama no publica su puerto al host.
El uso de GPU dentro de Podman depende de la configuración de GPU del host; sin
ella, Ollama puede usar CPU.
La caché de FastEmbed se conserva en el volumen `fastembed_cache`. Puedes
cambiar su ruta dentro del contenedor con `FASTEMBED_CONTAINER_CACHE_PATH`
(debe ser una ruta absoluta válida); esta variable es independiente de
`FASTEMBED_CACHE_PATH` para ejecución local.

## Modelo y fragmentación

FastEmbed, cuando se selecciona como alternativa, usa por defecto
`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`. Sus vacantes se
fragmentan con un máximo de 100 tokens medidos por el tokenizador y un límite
adicional de 70 palabras, con solapamiento para conservar contexto. Ollama
recibe el perfil y la vacante completos para generar propuestas.

## Pruebas

Instala las dependencias de desarrollo y ejecuta desde la raíz del proyecto:

```powershell
python -m pip install -r requirements-dev.txt
python -m unittest backend.test_cv_engine -v
```

## API

- `GET /health`
- `POST /api/cv/import`: recibe bytes DOCX y devuelve una vista previa organizada
- `POST /api/job/import`: recibe bytes DOCX y devuelve título/empresa detectados
  y el texto íntegro de la vacante para revisión.
- `POST /api/cv/tailor`: recibe `master_profile` y `job_description`, y devuelve
  un borrador con referencias a evidencia del perfil.
- `POST /api/cv/export`: recibe esos campos, `tailored_result` (el resultado
  revisado), `pii_profile`, `format` (`pdf` o `docx`) y `selected_bullets`
  (referencias por `experience_index`/`bullet_index`). Exporta el borrador
  revisado sin volver a llamar al modelo.
