# MoveEasy

Planificador inteligente de mudanzas. TFM del Máster de Desarrollo con IA (Big School).
Estado: plataforma (spec `specs/00-platform.md`), análisis de habitaciones por foto
(`specs/01-room-analysis.md`), cálculo de cajas y materiales (`specs/02-box-calculation.md`) y entornos
dev/pro en local con Docker (`specs/deployment.md`, Fase A) y autenticación y control de acceso
(`specs/03-auth.md`), un frontend (`specs/04-frontend.md`, Next.js; guía de pruebas manuales en
[`docs/pruebas-manuales.md`](docs/pruebas-manuales.md)) y el **inventario por habitación con análisis ampliado y plan de
cajas detallado** (`specs/06-inventario-y-cajas.md`, ver [Inventario por habitación](#inventario-por-habitación-análisis-ampliado-y-plan-de-cajas-spec-06)). API FastAPI con `/health/live`, `/health/ready`, registro/login/sesiones
(`/api/v1/auth/*`, `/api/v1/users/me`), `POST /api/v1/rooms/analyze`, `POST /api/v1/packing/estimate`, el inventario
(`/api/v1/moves`, `/rooms`, `/items`, `/packing-plan`) y `GET /api/v1/catalog` (todos con usuario autenticado). El despliegue a Cloud Run (Fase B) es lo siguiente.

## Stack
Python 3.11, FastAPI, pydantic-settings, Uvicorn, Pillow, google-genai (Gemini vía Google AI Studio),
SQLAlchemy 2 (async) + Alembic + asyncpg, argon2-cffi, PyJWT, limits, pytest, hypothesis, ruff, mypy, import-linter, pip-audit, Docker + Compose, GitHub Actions.
PostgreSQL con pgvector (en producción, Supabase). Frontend: Next.js 16 (App Router), React 19, TypeScript, Tailwind, Vitest,
Testing Library, MSW, Playwright y axe.
Clean Architecture: `domain` ← `application` ← `infrastructure` / `interfaces/api`.

## Arranque rápido con Docker
Necesitas Docker (Compose v2) y `make`. La primera vez Docker descarga las imágenes (Postgres con
pgvector pesa unos 640 MB).

**Plataformas:** probado en Linux (desarrollo y CI). macOS y WSL no se han probado: el Makefile y los scripts
evitan las construcciones solo-GNU (`sed -i`, `stat -c`...) para que deberían funcionar, pero no está verificado.

```bash
git clone <repo> && cd moveeasy
make dev                                  # frontend :3000 y API :8000 con recarga (aplica las migraciones)
make seed-demo                            # usuario de prueba (solo dev): demo@moveeasy.dev
curl http://localhost:8000/health/ready   # 200 cuando la API y Postgres están listos
make test                                 # pytest + cobertura dentro del contenedor
make lint                                 # ruff, formato, contratos de arquitectura y mypy
make down                                 # para los contenedores (NO borra los datos)
```
`make dev` crea `.env.dev` la primera vez (a partir de `.env.example`, con una contraseña de Postgres
aleatoria, un `JWT_SECRET` aleatorio y permisos 600), aplica las migraciones de Alembic (un servicio de un
solo uso antes de la API) y levanta la API y Postgres + pgvector. En `dev` el análisis de fotos usa un
**fake** (respuestas fijas): no hace falta clave de Gemini ni conexión a internet.

### Entornos dev y pro
Una sola imagen base y dos configuraciones. Cada entorno es un proyecto de Docker Compose distinto
(`moveeasy-dev`, `moveeasy-pro`), con redes y volúmenes propios: pueden convivir sin pisarse.

| | `make dev` | `make pro` |
|---|---|---|
| Frontend | http://localhost:3000 (`next dev`, recarga, `/diagnostics`) | http://localhost:3001 (imagen `standalone`, sin diagnóstico, CSP estricta) |
| API | http://localhost:8000, recarga automática | http://localhost:8080, sin recarga |
| Imagen | stage `dev` (con dependencias de desarrollo; el código va montado) | stage `runtime` (mínima, la que se desplegará) |
| Visión | `FakeVisionAnalyzer` (sin red) | Gemini real (`GEMINI_API_KEY`) |
| `/docs` | activado | desactivado (404) |
| Logs | legibles, nivel DEBUG | JSON, nivel INFO |
| CORS | `ALLOWED_ORIGINS` más `localhost` en cualquier puerto | solo `ALLOWED_ORIGINS` |
| Postgres | solo en `127.0.0.1:15432` | sin publicar |
| Ficheros de entorno | `.env.dev` (lo genera `make dev`) | `.env.pro` (lo rellenas tú) |

Todos los puertos se publican solo en `127.0.0.1`. La imagen corre como usuario no-root; en `pro` además el
sistema de ficheros es de solo lectura y sin capacidades de Linux.

### Probar `pro` en local
```bash
cp .env.example .env.pro && chmod 600 .env.pro
# rellena en .env.pro: POSTGRES_PASSWORD, DATABASE_URL, GEMINI_API_KEY, ALLOWED_ORIGINS, JWT_SECRET,
# ANALYSIS_DAILY_QUOTA_PER_USER y ANALYSIS_GLOBAL_DAILY_CAP
make pro                                  # http://localhost:8080
```
`make pro` **nunca** genera `.env.pro` (contiene claves reales) y comprueba que las variables obligatorias
estén rellenas, mostrando solo sus nombres. Para la BD de `pro` local usa
`DATABASE_URL=postgresql://moveeasy:<POSTGRES_PASSWORD>@db-pro:5432/moveeasy`. Para usar **Supabase** en lugar del
Postgres local, mira la sección siguiente. `GEMINI_API_KEY` es la clave de Google AI Studio.

### Probar `pro` contra Supabase (spec 05a)
Antes de la Fase B se puede ejecutar `pro` en local con la base de datos en **Supabase** (sin Postgres local).
Va aparte de `make pro` y no cambia `make dev` ni el CI (no necesitan credenciales de Supabase):

```bash
# 1. .env.pro como siempre (Gemini, JWT, cuotas...) y .env.supabase SOLO con la BD (chmod 600, fuera de git y de las imágenes):
#    DATABASE_URL=postgresql://postgres.<ref>:<contraseña-codificada>@aws-0-<región>.pooler.supabase.com:5432/postgres?sslmode=require
#    MIGRATION_DATABASE_URL=<la misma>
make db-check-supabase                    # solo lectura: TLS, versión, pgvector, revisión, RLS y Exposed schemas
make migrate-supabase CONFIRM=yes         # crea el esquema `moveeasy` y pgvector; sin CONFIRM solo muestra el destino
make pro-supabase                         # http://localhost:3001 y :8080; no arranca si faltan migraciones
make down ENV=supabase
```
- **Cadena de conexión:** el **session pooler** (puerto 5432, `postgres.<ref>@aws-0-<región>.pooler.supabase.com`). La
  conexión directa (`db.<ref>.supabase.co`) es solo IPv6 y suele fallar desde Docker (`UNREACHABLE`). Si la contraseña lleva
  `@ / # ? : %`, codifícala en URL. El *transaction pooler* (6543) vale para la API (las sentencias preparadas están
  desactivadas) pero **no** para migraciones: se rechaza.
- **TLS obligatorio** con cualquier host que no sea el Postgres del compose (`sslmode=require`, `verify-ca` o `verify-full`);
  si no, la app no arranca. **Riesgo asumido en esta fase:** `require` cifra pero **no verifica el certificado** del
  servidor (no protege de un atacante que suplante el servidor); `verify-full` con el CA de Supabase llega en la Fase B.
- **Esquema y RLS:** las tablas viven en el esquema **`moveeasy`**, no en `public` (que es el que Supabase expone por
  defecto a su API REST), y todas llevan RLS activado **sin políticas**: el backend se conecta con el rol `postgres`, que
  las ignora, y `anon`/`authenticated` no tienen privilegios. `moveeasy` **no debe** estar en *Exposed schemas*
  (Settings → API); `make db-check-supabase` lo comprueba y falla si lo está. En el *Table Editor* cambia el selector de
  esquema a `moveeasy`.
- **Tablas futuras:** toda `op.create_table` en `moveeasy` debe ir seguida de `ENABLE ROW LEVEL SECURITY`. Un test de
  integración (`test_every_table_in_moveeasy_has_rls_after_upgrade_head`) falla en el CI si una migración deja una tabla sin
  RLS, y `make db-check-supabase` lo repite en vivo. No hay *event trigger* (necesitaría privilegios).
- **pgvector:** la migración `0004` crea el esquema `extensions` y `CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA
  extensions` (idempotente; si ya la activaste desde el panel no hace nada). No se fija `search_path`: el código futuro
  debe calificar `extensions.vector` y `OPERATOR(extensions.<->)`.
- **Errores:** `migrate` y `db-check` imprimen una sola línea clasificada (`DNS`, `UNREACHABLE`, `TLS`, `AUTH`,
  `CONFIG`) y salen con 1, sin *traceback* ni URL; `MIGRATION_VERBOSE=1` muestra el detalle al depurar.
  `/health/ready` devuelve solo un `503` genérico y el log lleva `readiness_failed reason=… hint=…`.
- **Riesgos aceptados:** el rol `postgres` es privilegiado (los roles `moveeasy_app`/`moveeasy_migrator` son de la
  Fase B), la BD es accesible desde internet con credenciales y TLS, y `require` sin verificar el certificado.
- Paso a paso verificable: [`docs/pruebas-manuales.md`](docs/pruebas-manuales.md), bloque S.

### Comandos
| Comando | Qué hace |
|---|---|
| `make help` | Lista los comandos (objetivo por defecto) |
| `make dev` | Levanta dev. Crea `.env.dev` si falta (con contraseña de Postgres y `JWT_SECRET` aleatorios) y aplica las migraciones |
| `make ingest` | Ingiere la base de conocimiento del asistente (`data/knowledge/*.md`) en la BD local de dev con el embedder **fake** determinista: en dev el RAG **no es semánticamente significativo**. Idempotente (`PRUNE=1` borra los documentos que ya no existen) |
| `make ingest-supabase` | Ingiere el conocimiento en Supabase con **embeddings reales de Gemini**: `make ingest-supabase CONFIRM=yes`. Muestra el destino con el host y el proyecto enmascarados, exige `CONFIRM=yes`, se niega a usar el embedder fake y necesita `.env.pro` (clave de Gemini) y `.env.supabase` (BD) |
| `make eval-assistant` | Evalúa la recuperación del asistente con **embeddings reales de Gemini**, en memoria y **sin tocar ninguna base de datos**: tabla de acierto y rechazos por umbral y valor recomendado de `ASSISTANT_MIN_SIMILARITY`. `make eval-assistant WITH_LLM=1` ejecuta además el agente (comprueba citas y que no se filtre el prompt) y `WITH_TOOLS=1` las 12 preguntas con herramientas sobre un mundo de datos en memoria (cifras respaldadas por los resultados, sin datos de otros usuarios, sin obedecer un objeto «malicioso»). Llama a Gemini (nivel gratuito); necesita `.env.pro` y `.env.supabase` como `ingest-supabase` |
| `make seed-demo` | Crea el usuario de prueba `demo@moveeasy.dev` con una mudanza de ejemplo (dos habitaciones, objetos delicados y uno por revisar) y un segundo usuario `demo2@moveeasy.dev` para probar el acceso cruzado, en la BD de dev. **Solo dev**: en pro el comando se niega y ninguno existe nunca |
| `make set-quota` | Fija o quita el override de cuota diaria de un usuario en la BD de dev: `make set-quota EMAIL=ana@example.com LIMIT=25` (0..1000) o `make set-quota EMAIL=ana@example.com CLEAR=1`. Con `KIND=assistant` actúa sobre la cuota del asistente de chat (independiente de la de análisis; `0` = chat desactivado para ese usuario). Solo dev; en producción, el Job de administración (Fase B) |
| `make create-user` | Crea un usuario en la BD de dev, **también con el registro cerrado** (spec 03c): `make create-user EMAIL=ana@example.com [QUOTA=5]`. La contraseña se pide por prompt oculto (dos veces) o se lee de `MOVEEASY_NEW_USER_PASSWORD`; nunca va como argumento. Solo dev |
| `make create-user-pro` | Lo mismo contra Supabase (pro): `make create-user-pro EMAIL=ana@example.com [QUOTA=5]`. Antes pide escribir `pro` para confirmar. Reutiliza el registro de la spec 03 (misma política de contraseñas y hash) y el override de cuota de 03b |
| `make pro` | Levanta pro en local con tu `.env.pro` (Postgres local) |
| `make pro-supabase` | Levanta pro contra tu Supabase (`.env.pro` + `.env.supabase`), sin Postgres local; exige la BD migrada |
| `make migrate-supabase` | Aplica las migraciones en Supabase: `make migrate-supabase CONFIRM=yes` (sin `CONFIRM` solo muestra el destino) |
| `make db-check-supabase` | Comprueba Supabase en solo lectura: TLS, versión, pgvector, revisión, RLS y Exposed schemas |
| `make web-lint` | Frontend: ESLint y `tsc --noEmit` en el contenedor `web-dev` |
| `make web-test` | Frontend: Vitest con cobertura (≥ 80 % en `src/lib`). `ARGS="src/lib -t proxy --coverage.enabled=false"` para filtrar (una ejecución filtrada incumpliría el umbral) |
| `make e2e` | Playwright contra el stack de dev. Relaja los límites por IP de la API y deja la cuota en 3 (luego `make dev` los restablece). Requiere Node.js y Chrome en el host |
| `make api-types` | Regenera los tipos TypeScript de la API (`frontend/src/lib/api/schema.d.ts`) desde el OpenAPI de dev (requiere `make dev`) |
| `make catalog-types` | Regenera `frontend/src/lib/catalog/catalog.generated.ts` desde `data/volume_catalog.json` |
| `make down` | Para y elimina los contenedores del entorno activo (`ENV=dev`, `ENV=pro` o `ENV=supabase`). **No borra volúmenes** |
| `make logs` | Sigue los logs del entorno activo (`ENV=...` si hay los dos) |
| `make test` | `pytest` con cobertura en el contenedor dev; falla si la cobertura de domain+application baja del umbral (90 %, en `pyproject.toml`). `ARGS="tests/unit -k settings"` para filtrar |
| `make lint` | `ruff check`, `ruff format --check`, `lint-imports` y `mypy` en el contenedor dev |
| `make clean` | Borra el volumen de Postgres **y** `.env.dev` (pide confirmación; `FORCE=1` la omite). Con `ENV=pro` solo borra el volumen de pro y conserva `.env.pro` |
| `make deploy` | **No disponible todavía** (Fase B, tras la spec 03): falla indicándolo. Ver `specs/deployment.md` |

**Ojo con la contraseña de Postgres:** Postgres fija la contraseña al crear el volumen. Si borras o
regeneras `.env.dev` con el volumen ya creado, la API deja de autenticarse. Por eso `make down` no borra
volúmenes y existe `make clean`, que borra el volumen y `.env.dev` juntos. Si el puerto 8000, 8080 o 15432
está ocupado, Docker falla con un error explícito (cambia `DEV_DB_PORT` para el de Postgres).

### Sin Docker (opcional)
```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
APP_ENV=dev PYTHONPATH=src uvicorn moveeasy.main:app --reload   # http://localhost:8000
```
La aplicación solo lee variables de entorno (ningún fichero `.env*`): `APP_ENV` es obligatoria.

## Configuración
Variables en `.env.example` (nunca subas `.env*`; en producción, Secret Manager). La aplicación solo lee
variables de entorno; Docker Compose las inyecta, cada servicio con una lista explícita (la API de `pro` no
ve `POSTGRES_PASSWORD`, la de `dev` no ve `GEMINI_API_KEY`).

| Variable | Por defecto | Notas |
|---|---|---|
| `APP_ENV` | — (obligatoria) | `dev` \| `pro`. La fija Docker Compose por servicio. Si falta o tiene otro valor, la app no arranca |
| `LOG_LEVEL` | `DEBUG` en dev, `INFO` en pro | |
| `ALLOWED_ORIGINS` | vacío (**obligatoria en pro**) | Orígenes `http(s)://host[:puerto]` separados por comas. Se rechaza `*`, las rutas y los valores sin esquema, en cualquier entorno. **En pro solo se admiten orígenes `https://`** (salvo `localhost`, `127.0.0.1` y `[::1]`, para `make pro` en local): si no, la API no arranca (spec 05b RN-13) |
| `APP_VERSION` | `0.1.0` | |
| `GEMINI_API_KEY` | — (**obligatoria en pro**) | Clave de Google AI Studio. En dev no hace falta (se usa un fake) |
| `GEMINI_VISION_MODEL` | `gemini-2.5-flash` | Modelo de visión |
| `GEMINI_THINKING_LEVEL` | vacío (no se envía) | Nivel de razonamiento de Gemini: `minimal`, `low`, `medium` o `high`. Vacío = el del modelo |
| `DATABASE_URL` | — (**obligatoria en pro**) | `postgresql://...`. En dev la construye Compose |
| `POSTGRES_USER`, `POSTGRES_DB` | `moveeasy` | Solo para el contenedor de Postgres |
| `POSTGRES_PASSWORD` | — | Contraseña del contenedor de Postgres. `make dev` la genera aleatoria |
| `DEV_DB_PORT` | `15432` | Puerto de Postgres en `127.0.0.1` en dev |
| `RATE_LIMIT_ANALYZE` | `10/minute` | Peticiones por IP al endpoint de análisis (formato de `limits`: `5/second`, `100/hour`...) |
| `MAX_BODY_BYTES` | `11534336` (11 MB) | Tope del cuerpo HTTP; se corta antes de leer el fichero |
| `RATE_LIMIT_PACKING` | `30/minute` | Peticiones por IP al endpoint de cajas. El contador es independiente del de análisis |
| `MAX_BODY_BYTES_PACKING` | `262144` (256 KB) | Tope del cuerpo JSON del endpoint de cajas |
| `MIGRATION_DATABASE_URL` | — | Conexión **directa** a Postgres solo para migraciones Alembic (con Supabase, nunca el pooler en modo transacción). Si falta se usa `DATABASE_URL` |
| `JWT_SECRET` | — (**obligatoria en pro**, ≥ 32 bytes) | Firma de los access token (HS256). `make dev` la genera en `.env.dev`; si falta en dev se usa una efímera (solo válida para un proceso) |
| `JWT_ISSUER`, `JWT_AUDIENCE` | `moveeasy`, `moveeasy-api` | Se comprueban al validar el token |
| `REFRESH_COOKIE_PATH` | `/api/v1/auth` | `Path` de la cookie de refresh: la ruta que ve el navegador |
| `ACCESS_TOKEN_TTL_MINUTES`, `REFRESH_TOKEN_TTL_DAYS` | `15`, `7` | Vida del access token y del refresh token |
| `ARGON2_TIME_COST`, `ARGON2_MEMORY_COST_KIB`, `ARGON2_PARALLELISM` | `3`, `65536`, `4` | Parámetros de Argon2id (reducibles solo en tests) |
| `RATE_LIMIT_LOGIN`, `RATE_LIMIT_LOGIN_IP` | `5/15 minutes`, `30/15 minutes` | **Fallos** de login permitidos por (email, IP) y agregados por IP. El siguiente intento recibe 429 con `Retry-After`, aunque la contraseña sea correcta |
| `RATE_LIMIT_REGISTER`, `RATE_LIMIT_REFRESH` | `5/hour`, `30/minute` | Peticiones por IP a `/auth/register` y `/auth/refresh` |
| `BUDGET_TARIFF_PATH`, `MUNICIPALITIES_PATH` | `data/budget/tariff.v1.json`, `data/geo/municipalities.v1.json` | Tarifario y catálogo de municipios del presupuesto (spec 11). Se validan al arrancar (inválido = no arranca); sin tarifario el presupuesto queda no disponible (503 `BUDGET_UNAVAILABLE`). Datos marcados `synthetic` (de prueba) se rechazan en pro |
| `TARIFF_MAX_AGE_DAYS` | `180` | Días desde el dato más antiguo del tarifario a partir de los cuales se avisa (`TARIFF_STALE`) |
| `RATE_LIMIT_BUDGET`, `RATE_LIMIT_MUNICIPALITIES` | `20/minute`, `120/minute` | Por usuario: cálculo del presupuesto (lee el plan de cajas) y autocompletado de municipios |
| `REGISTRATION_MODE` | `closed` | `closed` (registro público inexistente, 403 `REGISTRATION_CLOSED`) u `open` (con captcha). Un valor no válido impide arrancar. Spec 03c |
| `CAPTCHA_PROVIDER` | `disabled` | `turnstile` o `disabled`. `disabled` con `open` solo se admite en dev (el endpoint omite el captcha y se avisa en el log) |
| `CAPTCHA_SITE_KEY`, `CAPTCHA_SECRET_KEY` | — | Claves de Cloudflare Turnstile (obligatorias con `turnstile`). La de sitio es pública (se sirve en `/config/public`); la secreta **nunca** va al repo, a los logs ni al frontend |
| `CAPTCHA_ALLOWED_HOSTNAMES` | vacío | Hostnames aceptados en la respuesta de Turnstile (lista separada por comas). Vacío = sin comprobación (aviso al arrancar) |
| `CAPTCHA_TIMEOUT_SECONDS` | `3` | Tiempo máximo de la llamada a `siteverify` |
| `RATE_LIMIT_ANALYZE_USER` | `20/minute` | Análisis por usuario (se aplica tras autenticar, además del límite por IP) |
| `ANALYSIS_DAILY_QUOTA_PER_USER` | `20` en dev (**obligatoria en pro**, sin valor por defecto; sugerido: `3`) | Análisis por usuario y día UTC (sin override). Se reserva de forma atómica antes de llamar a Gemini; solo se devuelve si el proveedor no está disponible (un timeout o una respuesta inválida **consumen** cuota). Al agotarse: 429 `QUOTA_EXCEEDED` con `Retry-After` |
| `ANALYSIS_GLOBAL_DAILY_CAP` | `10000` en dev (**obligatoria en pro**, sin valor por defecto) | Tope global diario de análisis (spec 03b). Lo consumen solo los usuarios **sin** override de cuota; agotado: 429 `ANALYSIS_CAPACITY_REACHED`. `0` = ningún análisis para ellos |
| `ASSISTANT_ENABLED` | `true` | Interruptor del asistente de chat (spec 07a). Apagado: `403 ASSISTANT_NOT_ENABLED` |
| `ASSISTANT_MAX_MESSAGE_CHARS`, `ASSISTANT_MAX_HISTORY_MESSAGES` | `1000`, `20` | Tamaño de un mensaje y turnos de historial que acepta el chat (más → 422, no se trunca en silencio) |
| `ASSISTANT_MAX_OUTPUT_TOKENS`, `ASSISTANT_REQUEST_TIMEOUT_S` | `800`, `30` | Tokens de salida del modelo y tiempo total de una petición de chat. También es el límite de lectura del cliente de Gemini del chat. Con herramientas un mensaje hace 2 o 3 llamadas al modelo: si ves `ASSISTANT_UNAVAILABLE` por *timeout* con un modelo lento, sube a 45-60 |
| `ASSISTANT_RATE_LIMIT_PER_MINUTE` | `10` | Mensajes por minuto y usuario (en memoria por instancia). Superarlo: `429 ASSISTANT_RATE_LIMITED` con `Retry-After` |
| `ASSISTANT_DAILY_MESSAGE_QUOTA` | `30` | Mensajes por usuario y día UTC (sin override). Agotada: `429 QUOTA_EXCEEDED`. El override por usuario (`users.assistant_quota_override`) lo fija `make set-quota`; `0` = `403 ASSISTANT_NOT_ENABLED` |
| `ASSISTANT_GLOBAL_DAILY_CAP` | `200` en dev (**obligatoria en pro**, sin valor por defecto) | Tope global diario de **mensajes** del asistente (spec 07a RN-20); lo consumen solo los usuarios sin override. Agotado: `429 ASSISTANT_CAPACITY_REACHED` con `Retry-After`. Los tokens se registran en el log, no entran en el tope |
| `ASSISTANT_RETRIEVAL_TOP_K`, `ASSISTANT_MIN_SIMILARITY`, `ASSISTANT_SEARCH_TIMEOUT_S` | `5`, `0.55`, `5` | Fragmentos recuperados, similitud coseno mínima (a calibrar con el set de evaluación) y tiempo máximo de la búsqueda vectorial |
| `ASSISTANT_AGENT_MAX_STEPS`, `ASSISTANT_AGENT_MAX_TOOL_CALLS`, `ASSISTANT_TOOL_TIMEOUT_S` | `4`, `6`, `5` | Herramientas de lectura (spec 07b): pasos del bucle del agente y llamadas a herramienta por mensaje, y tiempo máximo de cada herramienta. Acotan el coste de un mensaje |
| `ASSISTANT_TOOL_MAX_ITEMS`, `ASSISTANT_TOOL_MAX_RESULT_CHARS` | `50`, `6000` | Elementos por lista y tamaño serializado máximo de un resultado de herramienta (si se excede, se recorta y se indica «mostrando los primeros N de M»). Súbelos si las listas largas se quedan cortas |
| `ASSISTANT_LLM_MODEL`, `ASSISTANT_EMBEDDING_MODEL`, `ASSISTANT_EMBEDDING_DIM` | `gemini-3.5-flash-lite`, `gemini-embedding-001`, `768` | Modelos de Gemini del asistente. La dimensión debe coincidir con la columna `extensions.vector(768)`; si no, se rechaza buscar e ingerir |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` | `3`, `2` | Pool de conexiones **por proceso** (máx. 5). Con el session pooler de Supabase, `workers × (DB_POOL_SIZE + DB_MAX_OVERFLOW) + 3` debe quedar bastante por debajo de su límite (15 en el plan gratuito) |
| `MAX_BODY_BYTES_AUTH` | `16384` (16 KB) | Tope del cuerpo de los endpoints `/auth/*` |
| `MAX_MOVES_PER_USER`, `MAX_ROOMS_PER_MOVE`, `MAX_ITEMS_PER_ROOM` | `5`, `30`, `300` | Límites del inventario por usuario (spec 06). Al alcanzarlos: 409 `RESOURCE_LIMIT_REACHED`, sin guardado parcial |
| `MAX_OBJECT_VOLUME_M3` | `25` | Tope del volumen total de una línea de inventario (cantidad × volumen unitario). Mínimo 5 |
| `MAX_PLAN_BOXES` | `5000` | Máximo de cajas de un plan de cajas; si se supera, 409 `RESOURCE_LIMIT_REACHED` |
| `UNCATALOGED_VOLUME_MIN_M3`, `UNCATALOGED_VOLUME_MAX_M3` | `0.01`, `3.00` | Cota del volumen de un objeto sin catalogar calculado por dimensiones (RN-2) |
| `RATE_LIMIT_WRITE_USER`, `RATE_LIMIT_WRITE_IP` | `60/minute`, `120/minute` | Escrituras del inventario (crear, editar, borrar, importar) por usuario y por IP |
| `MAX_BOXES_PER_PDF` | `200` | Máximo de etiquetas por PDF (spec 08); si se supera, 422 `TOO_MANY_BOXES` (usa filtros) |
| `LABEL_RENDER_TIMEOUT_S`, `MAX_LABEL_PDF_BYTES` | `15`, `10485760` (10 MB) | Tiempo y tamaño máximos de la generación del PDF; si se superan, 500 `LABEL_RENDER_FAILED` |
| `RATE_LIMIT_BOX_LABELS` | `10/minute` | Descargas de etiquetas por usuario (tras autenticar). Superarlo: 429 `RATE_LIMITED` con `Retry-After` |
| `PLANNER_TIMEZONE` | `Europe/Madrid` | Zona horaria con la que se calcula «hoy» en el planificador (spec 09, D6). Un nombre desconocido impide arrancar |
| `MAX_PLANNER_CUSTOM_ITEMS`, `MAX_PLANNER_ITEMS` | `100`, `300` | Tareas personalizadas y tareas totales por planificador; al superarlas, 409 `LIMIT_REACHED` |
| `RATE_LIMIT_PLANNER_WRITE`, `RATE_LIMIT_PLANNER_REGENERATE` | `60/minute`, `6/minute` | Escrituras del planificador por usuario, y crear/actualizar/regenerar (leen el plan de cajas). Superarlos: 429 `RATE_LIMITED` con `Retry-After` |
| `MAX_BODY_BYTES_INVENTORY` | `262144` (256 KB) | Tope del cuerpo JSON de las escrituras del inventario |
| `TRUSTED_PROXY_HOPS` | `0` | Proxies de confianza delante de la app. `0` ignora `X-Forwarded-For` (IP del socket). En Cloud Run con URL directa, `1` |

Si falta o es inválida una variable obligatoria, la app no arranca y el error **nombra la variable sin
imprimir su valor** (ni el de las demás). Los secretos (`GEMINI_API_KEY`, `DATABASE_URL`, `JWT_SECRET`) nunca salen en
logs ni en mensajes de error.

El catálogo de volúmenes está en `data/volume_catalog.json` y las reglas de embalaje en
`data/packing_rules.json`; si alguno es inválido, o las reglas usan una clave que no está en el
catálogo, la app no arranca (el motivo queda en el log).

### Salud
- `GET /health/live`: el proceso responde (no toca la BD). `GET /health` es un alias.
- `GET /health/ready`: Postgres responde. Devuelve 503 con `{"error": {"code": "NOT_READY", ...}}` si no.
Sin autenticación y sin detalles internos (solo `ready` / `not ready`). Como es público y cada chequeo abre
una conexión a Postgres, el resultado se cachea 5 s (1,5 s si falla) con un único chequeo en vuelo: como
mucho 1 conexión a la BD por TTL y por instancia, sea cual sea el tráfico.

## API

### `POST /api/v1/rooms/analyze`
Recibe una foto de una habitación (JPEG, PNG o WEBP, máx. 10 MB) y devuelve los objetos detectados
y el volumen estimado en m³. La foto se sanea (sin EXIF) y se descarta tras el análisis.

```bash
curl -X POST http://localhost:8000/api/v1/rooms/analyze \
  -F "file=@salon.jpg;type=image/jpeg" \
  -F "room_type=salon"
```
`room_type`: `salon`, `dormitorio`, `cocina`, `bano`, `comedor`, `despacho`, `infantil`, `trastero`,
`terraza`, `otro`. Respuesta 200 (volúmenes como string decimal):

```json
{
  "room_type": "salon",
  "catalog_version": "1.0.0",
  "total_volume_m3": "2.00",
  "items": [
    {"catalog_key": "sofa_3_plazas", "name": "Sofá 3 plazas", "quantity": 1,
     "unit_volume_m3": "2.00", "total_volume_m3": "2.00", "confidence": 0.92,
     "confidence_level": "alta", "is_estimated": false, "fragile": false}
  ],
  "warnings": []
}
```

Errores, siempre como `{"error": {"code": "...", "message": "..."}}` (en toda la API):

| HTTP | `code` | Cuándo |
|---|---|---|
| 400 | `INVALID_IMAGE` | Vacía, firma que no corresponde al tipo, o corrupta |
| 413 | `IMAGE_TOO_LARGE` | Más de 10 MB (o cuerpo por encima de `MAX_BODY_BYTES`) |
| 415 | `UNSUPPORTED_MEDIA_TYPE` | No es JPEG/PNG/WEBP (p. ej. HEIC) |
| 422 | `VALIDATION_ERROR` | `room_type` inválido o falta `file` |
| 429 | `RATE_LIMITED` | Supera `RATE_LIMIT_ANALYZE`; cabecera `Retry-After` |
| 502 / 503 / 504 | `VISION_BAD_RESPONSE` / `VISION_UNAVAILABLE` / `VISION_TIMEOUT` | Fallo del proveedor de visión |

### `POST /api/v1/packing/estimate`
Calcula las cajas (por habitación y a comprar), los materiales de embalaje y el volumen total de la
mudanza a partir del inventario de cada habitación. Es determinista, sin estado y no usa ningún LLM.
Los volúmenes de los muebles salen **siempre del catálogo**: solo el objeto `otro` admite un volumen
enviado por el cliente (`estimated_volume_m3`, entre 0,01 y 3,00 m³).

```bash
curl -X POST http://localhost:8000/api/v1/packing/estimate \
  -H "Content-Type: application/json" \
  -d '{
    "content_level": "normal",
    "rooms": [{
      "label": "Dormitorio principal",
      "room_type": "dormitorio",
      "items": [
        {"catalog_key": "armario_2_puertas", "quantity": 1},
        {"catalog_key": "mesita_noche", "quantity": 2},
        {"catalog_key": "otro", "quantity": 1, "estimated_volume_m3": "0.40"}
      ]
    }]
  }'
```
`content_level`: `minimalista`, `normal` o `abundante` (se aplica a toda la mudanza). Entre 1 y 30
habitaciones, hasta 100 objetos por habitación y cantidades enteras de 1 a 50. Las etiquetas deben ser
únicas sin distinguir mayúsculas ni espacios extremos. Se rechazan los campos desconocidos.
Respuesta 200 (extracto; todos los volúmenes son strings con 2 decimales y `boxes` siempre trae los
tres tamaños):

```json
{
  "content_level": "normal", "rules_version": "1.0.0", "catalog_version": "1.0.0",
  "rooms": [{"label": "Dormitorio principal", "room_type": "dormitorio",
             "boxes": {"pequena": 0, "mediana": 2, "grande": 5}, "fragile_boxes": 0,
             "content_volume_m3": "0.46", "furniture_volume_m3": "3.80"}],
  "boxes_to_buy": {"pequena": 0, "mediana": 3, "grande": 6},
  "fragile_boxes": 0,
  "materials": [{"material": "cinta_adhesiva", "quantity": 1, "unit": "rollo"}],
  "furniture_volume_m3": "3.80", "boxed_volume_m3": "0.60", "total_volume_m3": "4.40",
  "warnings": []
}
```
`boxes` son las cajas de cada habitación (las que se etiquetarán); `boxes_to_buy` suma las
habitaciones y añade un margen de seguridad. Errores, con el mismo formato común:

| HTTP | `code` | Cuándo |
|---|---|---|
| 413 | `PAYLOAD_TOO_LARGE` | Cuerpo por encima de `MAX_BODY_BYTES_PACKING` |
| 422 | `VALIDATION_ERROR` | Schema inválido (campo extra, tipo, enum, límites de listas), etiqueta o cantidad inválida, volumen de `otro` ausente o fuera de rango |
| 422 | `UNKNOWN_CATALOG_KEY` | `catalog_key` que no existe en el catálogo |
| 422 | `DUPLICATE_ROOM_LABEL` | Dos habitaciones con la misma etiqueta |
| 429 | `RATE_LIMITED` | Supera `RATE_LIMIT_PACKING`; cabecera `Retry-After` |

**Fichero de reglas versionado.** Todos los coeficientes del cálculo (tamaños de caja, factor de
llenado, margen de seguridad, multiplicadores por nivel, contenido de cada mueble y de cada tipo de
habitación, y los coeficientes de materiales) viven en `data/packing_rules.json`, con su `version`
(semver). Cada respuesta incluye `rules_version` y `catalog_version`, así que un resultado es
reproducible. Ajustar un coeficiente es un cambio de datos (un PR) sin tocar código; el fichero se
valida estrictamente al arrancar. **Seguridad:** las etiquetas de habitación son texto del usuario y se
devuelven tal cual (p. ej. `<script>` no se altera): quien las pinte (frontend, PDF) debe escaparlas.

Requiere autenticación (`Authorization: Bearer <access_token>`, ver abajo). Limitación conocida: el
contador del rate limit es **en memoria por instancia** (con N instancias en Cloud Run el límite efectivo es
N veces mayor).

## Autenticación (spec 03)
Autenticación propia con email y contraseña (Argon2id). El **access token** es un JWT HS256 de 15 minutos
(se envía como `Authorization: Bearer ...`; el frontend lo guarda en memoria). El **refresh token** es opaco,
rotatorio y se guarda hasheado en la BD; viaja en una cookie `HttpOnly` (`Secure` en pro, `SameSite=Lax`,
`Path=/api/v1/auth`, configurable con `REFRESH_COOKIE_PATH`). Todo `/api/v1/auth/*` y `/api/v1/users/*`
responde con `Cache-Control: no-store`. **Todo endpoint es privado salvo los públicos**: `/api/v1/auth/*` y
`/api/v1/config/public`, `/health*` (y `/docs` en dev); un test recorre las rutas de la app y falla si aparece una privada sin autenticar.

| Método y ruta | Auth | Éxito | Errores |
|---|---|---|---|
| `POST /api/v1/auth/register` `{email, password, captcha_token?}` | No | `201` `{id, email}` | `403 REGISTRATION_CLOSED`, `409 EMAIL_ALREADY_REGISTERED`, `422` (`CAPTCHA_REQUIRED`, `CAPTCHA_FAILED`), `429`, `503 CAPTCHA_UNAVAILABLE` (spec 03c) |
| `GET /api/v1/config/public` | No | `200` `{registration: {open, captcha: {provider, site_key} \| null}}`, `Cache-Control: no-store` | — |
| `POST /api/v1/auth/login` `{email, password}` | No | `200` `{access_token, token_type, expires_in}` + cookie de refresh | `401 INVALID_CREDENTIALS` (mensaje único), `429` |
| `POST /api/v1/auth/refresh` | Cookie | `200` nuevo access + cookie rotada | `401 INVALID_REFRESH_TOKEN` (caducado, revocado o **reutilizado**), `403` (`Origin` no permitido), `429` |
| `POST /api/v1/auth/logout` | Cookie | `204` (idempotente; borra la cookie y revoca la sesión) | `403` (`Origin` no permitido) |
| `GET /api/v1/users/me` | Bearer | `200` `{id, email, created_at, analysis_quota: {limit, used, resets_at}}` | `401` |
| `DELETE /api/v1/users/me` `{password}` | Bearer | `204` (borra la cuenta y sus datos) | `401`, `403` (contraseña incorrecta), `429` |

```bash
curl -s -X POST localhost:8000/api/v1/auth/register -H 'Content-Type: application/json' \
  -d '{"email": "yo@example.com", "password": "una-contraseña-larga"}'
curl -s -c cookies.txt -X POST localhost:8000/api/v1/auth/login -H 'Content-Type: application/json' \
  -d '{"email": "yo@example.com", "password": "una-contraseña-larga"}'     # -> access_token
curl -s -H "Authorization: Bearer $ACCESS" localhost:8000/api/v1/users/me
```
- **Contraseña:** 12-128 caracteres, sin reglas de composición; se rechazan una lista corta de contraseñas
  comunes, las formadas solo por espacios y la que coincide con el email.
- **Reutilización de refresh estricta:** presentar un refresh ya usado (o dos refresh simultáneos con el mismo
  token) revoca toda la familia y obliga a iniciar sesión de nuevo. El frontend debe mantener **una sola
  petición de refresh en vuelo**, compartida entre pestañas.
- **Límites** (en memoria por instancia): 5 fallos de login por (email, IP) y 30 por IP cada 15 min (el
  siguiente intento recibe `429` con `Retry-After`, aunque la contraseña sea correcta), 5 registros/hora y
  30 refresh/min por IP, y 20 análisis/min por usuario. `X-Forwarded-For` solo se usa si `TRUSTED_PROXY_HOPS > 0`.
- **Cuota diaria de análisis:** `ANALYSIS_DAILY_QUOTA_PER_USER` (20 en dev; obligatoria en pro) por usuario y
  día UTC, reservada de forma atómica antes de llamar a Gemini. Solo se devuelve si el proveedor no está disponible (un *timeout* o una
  respuesta inválida **consumen** cuota: pudieron costar). Al agotarse: `429 QUOTA_EXCEEDED` con
  `error.details` `{limit, used, resets_at}` y `Retry-After` hasta la medianoche UTC.
- **Logs de seguridad:** registro, login (correcto, fallido o limitado), reutilización de refresh, logout y
  borrado de cuenta, con `user_id` o el email **hasheado** (HMAC) y la IP. Nunca contraseñas, tokens ni la
  cabecera `Authorization`.

### Control de registro y captcha (spec 03c)

El registro público tiene dos modos, fijados al **arrancar** con `REGISTRATION_MODE` (cambiarlo = cambiar la variable y
reiniciar; no hace falta reconstruir el frontend, que lo pregunta a `GET /api/v1/config/public`):

- **`closed`** (por defecto, también si falta la variable): `POST /auth/register` responde siempre `403 REGISTRATION_CLOSED`,
  sea cual sea el cuerpo, y no revela si un email existe. Las cuentas las crea el operador con `make create-user`.
  El login, el refresh y el resto de la API funcionan igual.
- **`open`**: el registro exige un token de **Cloudflare Turnstile** verificado en servidor. Orden: modo → límite por IP →
  límite por email → validación local → captcha → registro. Un valor de modo no válido, o `open` en pro sin
  `CAPTCHA_PROVIDER=turnstile` y sus dos claves, **impide arrancar**. En dev se admite `open` con `CAPTCHA_PROVIDER=disabled`
  (sin widget; el arranque lo avisa en el log).

Al arrancar, la API registra una línea con el modo activo (`registro: modo=closed captcha=disabled`), sin secretos.

```bash
make create-user EMAIL=ana@example.com QUOTA=5          # dev: contraseña por prompt oculto (o MOVEEASY_NEW_USER_PASSWORD)
make create-user-pro EMAIL=ana@example.com QUOTA=5      # Supabase: pide escribir «pro» para confirmar
```

`create_user` reutiliza el registro de la spec 03 (misma política de contraseñas y hash) y, con `QUOTA`, el override de
cuota de la 03b. La contraseña nunca va por argumentos ni se imprime ni se registra; no hay SQL directo.

**Privacidad:** en modo `open` el navegador carga el script de **Cloudflare Turnstile** (tercero) solo en la pantalla de
registro, desde su URL oficial, y la CSP lo permite solo en esa ruta. El servidor no envía la IP del usuario a Cloudflare.
La pantalla de registro lo indica. **Riesgo residual:** el `409 EMAIL_ALREADY_REGISTERED` sigue revelando que un email
existe, pero solo tras superar el captcha y el límite por IP y por email. Procedimientos de cierre/apertura y checklist:
[`docs/pruebas-manuales.md`](docs/pruebas-manuales.md), bloque Y.

### Controles de coste del análisis (spec 03b)
Con el registro abierto, el gasto en Gemini está acotado por tres mandos, sin tocar código:

| Mando | Qué hace |
|---|---|
| `ANALYSIS_DAILY_QUOTA_PER_USER` | Cuota diaria de cada usuario **sin** override. Obligatoria en pro (sugerido: `3`) |
| `ANALYSIS_GLOBAL_DAILY_CAP` | Tope global diario que consumen solo los usuarios **sin** override. Obligatoria en pro |
| Override por usuario | Cuota propia (0..1000) guardada por `user_id` en `users.analysis_quota_override`; el usuario con override queda fuera del tope global |

**Presupuesto máximo diario** = `(ANALYSIS_GLOBAL_DAILY_CAP + suma de overrides) × coste por análisis`. Ejemplo:
tope 100 y dos cuentas de confianza con 50 y 20 → `(100 + 70) × coste` por análisis. El coste por análisis se
mide con Gemini real en `make pro` (pendiente: spec 03b §13; procedimiento y recalibración en
[`docs/pruebas-manuales.md` §8](docs/pruebas-manuales.md)); hasta entonces los valores iniciales son una
estimación, y el análisis ampliado de la spec 06 puede costar más por análisis.

Cada análisis reserva, en una sola transacción, una unidad del usuario y (si no tiene override) otra global; si
falla cualquiera no queda nada reservado. Solo `VISION_UNAVAILABLE` devuelve las dos. Errores nuevos:
`403 ANALYSIS_NOT_ENABLED` (cuota efectiva 0, sin tocar contadores ni llamar a Gemini) y
`429 ANALYSIS_CAPACITY_REACHED` (tope agotado; con `Retry-After` hasta la medianoche UTC y sin revelar el valor
del tope). `GET /api/v1/users/me` informa de la cuota efectiva, sin el tope ni si hay override.

**Modo de emergencia** (si el gasto se dispara): `ANALYSIS_DAILY_QUOTA_PER_USER=0` y
`ANALYSIS_GLOBAL_DAILY_CAP=0`. Solo analizan los usuarios con override; el resto recibe `403 ANALYSIS_NOT_ENABLED`.
Un override `0` bloquea a un usuario concreto (abuso). Volver a la normalidad es restaurar los dos valores.

**Gestionar overrides** (en local): `make set-quota EMAIL=<email> LIMIT=<0..1000>` o `make set-quota EMAIL=<email>
CLEAR=1`. El comando resuelve el email a `user_id` al ejecutarse, es idempotente, no imprime el email y deja un
evento de seguridad `quota_override_changed` con `user_id`, valor anterior y nuevo. En runtime ninguna decisión
usa el email. **No hay endpoints HTTP de administración.**

**Riesgos aceptados:** quien tenga acceso a la BD o al Job de administración puede cambiar overrides (el acceso
se limita a la cuenta de GCP, Fase B); el usuario demo público (spec 05, DC-2) queda acotado por su propia cuota.

### Usuario de prueba (solo dev)
`make seed-demo` crea (si no existe) el usuario **`demo@moveeasy.dev`** con la contraseña
**`Demo-Mudanza-2026`** en la BD de dev, con una mudanza de ejemplo (dos habitaciones, objetos delicados y un objeto por revisar), y un segundo usuario **`demo2@moveeasy.dev`** (misma contraseña, con su propia mudanza mínima) para probar el acceso cruzado. Es idempotente. Es público a propósito y protege solo una BD local. **Ninguno existe nunca en
pro**: el comando se niega a ejecutarse con `APP_ENV=pro`, y `make seed-demo ENV=pro` falla sin tocar nada.

### Riesgos aceptados (spec 03 §10)
- **Enumeración de emails en `/auth/register`** (`409`): sin verificación por correo no se evita sin romper la
  usabilidad; se mitiga con el límite de registro por IP.
- **Rate limiting en memoria por instancia:** con varias instancias el límite efectivo se multiplica. Se
  mitigará fijando un máximo de instancias bajo en la Fase B, o con contadores en Postgres.
- **El límite por IP depende de `TRUSTED_PROXY_HOPS`:** si con Next.js delante queda mal configurado, todos los
  usuarios compartirán la IP del frontend y el límite por IP los frenará a todos a la vez (a fijar en la Fase B).
- **Access token no revocable** durante sus 15 minutos de vida (tras logout, borrado o desactivación).
  `/users/me` y la cuota sí comprueban en BD que la cuenta sigue activa.
- **Sin verificación de email:** cualquiera puede registrar cuentas con correos ajenos y la cuota es por
  cuenta, no por persona; se mitiga con el límite de registro por IP.
- **Reutilización estricta del refresh:** varias pestañas pueden cerrar la sesión si refrescan a la vez; se
  resuelve en el frontend.
- **IDOR sin recurso real que probar:** hoy no existe ningún recurso persistido por usuario (el análisis no se
  guarda y el cálculo de cajas no tiene estado), así que el control de propiedad (RN-8) se cumple por
  construcción (`/users/me` solo opera sobre el `sub` del token y ninguna ruta recibe un id de usuario). **Toda
  spec futura que persista recursos por usuario debe traer su test IDOR** (usuario B no accede al recurso de A,
  `404`) como criterio de aceptación.
- **Mensaje de `409` y cuota por cuenta** (ver arriba) y **RLS en Supabase**: las tablas viven en el esquema
  `moveeasy` con RLS activado y sin políticas; se verifica a mano en Supabase antes de la Fase B (CA-13).

## Frontend (spec 04)
Frontend **real pero mínimo** (base del final) para validar en local todo lo que hace el backend: registro, login,
sesión por refresh, análisis de habitación, cuota y límites, y la diferencia entre dev y pro. Vive en
`frontend/` (Next.js App Router + TypeScript estricto + Tailwind), organizado por *features* (`auth`, `analysis`,
`moves`, `rooms`, `account`, `diagnostics`…) y con la lógica sin React en `src/lib` (cliente de la API, sesión, proxy, CSP).

```bash
make dev        # http://localhost:3000 (frontend) y :8000 (API); make seed-demo crea demo@moveeasy.dev
make pro        # http://localhost:3001 (frontend de producción) y :8080 (API); exige .env.pro relleno
make web-lint   # ESLint (sin dangerouslySetInnerHTML) y tsc --noEmit, en el contenedor
make web-test   # Vitest + Testing Library + MSW + axe, cobertura >= 80 % en src/lib
make e2e        # Playwright contra dev (relaja los límites de la API y deja la cuota en 3; luego make dev)
npx playwright test --project=pro   # (en frontend/) contra make pro: 404 de /diagnostics, cabeceras y CSP
make api-types  # regenera frontend/src/lib/api/schema.d.ts desde el OpenAPI de dev (versionado)
make catalog-types   # regenera el catálogo del frontend desde data/volume_catalog.json (versionado)
```
Alternativa para iterar más rápido: backend en Docker y `cd frontend && npm ci && API_INTERNAL_URL=http://localhost:8000 npm run dev`.
`make e2e` y `npx playwright` necesitan Node.js 24 y Chrome en el host. Guía de pruebas manuales paso a paso (dev con
proveedor *fake* y pro con Gemini real): [`docs/pruebas-manuales.md`](docs/pruebas-manuales.md).

**Cómo funciona**
- **Un solo origen:** el navegador solo habla con Next, que reenvía `/api/*` a la API sin reescribir la ruta mediante un
  *route handler* que lee `API_INTERNAL_URL` **en runtime** (variable solo de servidor, nunca `NEXT_PUBLIC_*`). Así la
  imagen de pro es la misma que se desplegará, solo cambia la configuración. El proxy conserva `Origin`, `Cookie` y todos
  los `Set-Cookie`, tiene URL base fija (no es un proxy abierto), corta cuerpos de más de 11 MB y espera hasta 120 s
  (más que los 30 s del proveedor de visión). `/health/*` solo se reenvía en dev.
- **Sesión:** el access token vive **solo en memoria** (nada en `localStorage`, `sessionStorage`, URL ni cookies legibles);
  el refresh token va en una cookie `HttpOnly` con `Path=/api/v1/auth`. Al cargar se restaura la sesión con un refresh; ante
  un `401` se hace **un** refresh y **un** reintento. Como la reutilización del refresh es estricta, los refresh se
  serializan: una sola petición en vuelo por pestaña (promesa compartida) y `navigator.locks` entre pestañas (sin esa API
  solo se garantiza dentro de la pestaña). El logout y el borrado de cuenta se propagan a las demás pestañas
  (`BroadcastChannel`).
- **Errores:** se traducen por `error.code` (spec 00 §6) a mensajes en español; nunca se muestra texto crudo del servidor.
  Los `429` leen `Retry-After` (cuenta atrás); la cuota agotada (`QUOTA_EXCEEDED`) muestra la hora de reinicio.
- **Un análisis = una foto** (JPEG, PNG o WebP; el navegador la reduce y le quita los metadatos antes de enviarla, ver «Fotos desde el móvil (spec 10)»; el servidor manda y rechaza lo que no cumpla). Las
  habitaciones analizadas (o introducidas a mano) se guardan **solo en memoria** para estimar cajas y materiales.
- **Seguridad del navegador:** `Content-Security-Policy` con nonce por petición (`script-src 'self' 'nonce-…'`, sin
  `unsafe-inline` ni `unsafe-eval` en pro), `connect-src 'self'`, `frame-ancestors 'none'`, `nosniff`, `Referrer-Policy`,
  `Permissions-Policy`; sin *source maps* públicos; imagen no-root, `read_only` en pro y sin npm en ejecución.
  `/diagnostics` solo existe si se construye con `NEXT_PUBLIC_ENABLE_DIAGNOSTICS=true` (dev); en la imagen de pro es un 404 real.
- **Catálogo (solución temporal):** el alta de habitación con objetos iniciales usa una copia generada y versionada de
  `data/volume_catalog.json` (la imagen web se construye con el contexto `frontend/`). Es solo una ayuda de validación:
  el servidor es la autoridad. La spec 06 ya expone `GET /api/v1/catalog`, que usan las pantallas de inventario (buscador
  del catálogo); la copia generada solo la siguen usando las herramientas de la spec 04 (`make catalog-types`).

**Variables nuevas** (`.env.example`): `ALLOWED_ORIGINS` incluye `http://localhost:3000` y `:3001` (la API comprueba el
`Origin` en refresh y logout); `WEB_TRUSTED_PROXY_HOPS` (proxies de confianza **delante de Next**; `0` en local);
`PHOTO_TARGET_LONG_SIDE_PX` y `PHOTO_JPEG_QUALITY` (solo dev, calibración de las fotos del móvil; vacío = 1600 px y 0,8); `WEB_ALLOWED_DEV_ORIGINS` (solo dev: host del túnel HTTPS, p. ej. ngrok, desde el que abres el frontend con el móvil; sin él Next bloquea sus recursos de desarrollo y la página se queda en «Cargando…»);
`API_INTERNAL_URL` (solo para `npm run dev` fuera de Docker; compose la fija); `NEXT_PUBLIC_ENABLE_DIAGNOSTICS` (solo build);
`NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY` (opcional, solo build; mapa de empresas cercanas del presupuesto, spec 11b);
`PROXY_TIMEOUT_MS` (120000 por defecto).

**`TRUSTED_PROXY_HOPS` con Next delante — entrada para la Fase B.** Con el frontend en medio, la API ve la IP del servidor web, y
los límites por IP frenarían a todos los usuarios a la vez. Next **no añade** la IP del cliente a `X-Forwarded-For` y reenvía
el que mande el navegador (falsificable). Por eso un hook (`frontend/server-hooks/client-ip.cjs`) copia la IP del socket y el
proxy **reconstruye** la cabecera: descarta lo que mande el cliente, conserva solo las últimas `WEB_TRUSTED_PROXY_HOPS`
entradas y añade la IP del socket. Valor comprobado en compose: **`TRUSTED_PROXY_HOPS=1`** en la API (por defecto) y
`WEB_TRUSTED_PROXY_HOPS=0`; con `0` en la API todos los usuarios aparecían como el contenedor web, y con `1` aparece la IP del
navegador aunque envíe un `X-Forwarded-For` falso. En Cloud Run habrá que recalcularlos según la cadena real (el balanceador
de Google añade una entrada más antes de Next, y otra si Next llama a la API por su URL pública).

### Riesgos aceptados del frontend (spec 04 §11)
- La **guardia de rutas del cliente es de conveniencia**, no un control de seguridad: la autoridad es la API (un `401` cierra la sesión).
- **Sin `navigator.locks`** (navegadores antiguos) los refresh solo se serializan dentro de la pestaña: dos pestañas que
  recarguen a la vez podrían cerrar la sesión (reutilización estricta del refresh).
- El **diagnóstico de dev** permite acciones que en pro no existen: se excluye en tiempo de build (404 real en la imagen de pro).
- **La API no debe ser alcanzable directamente en la nube:** con `TRUSTED_PROXY_HOPS=1`, quien llame a la API sin pasar por
  Next puede falsear su IP con `X-Forwarded-For` y esquivar los límites por IP (Fase B: restringir el acceso a la API al frontend).
- La interfaz se pinta en el cliente: sin JavaScript solo se ve «Cargando…».
- `npm audit` marca `braces` (solo herramientas de lint, vía `eslint-config-next`) en todas sus versiones y no hay parche: el CI
  bloquea por dependencias de **producción** (0 vulnerabilidades) y audita las de desarrollo sin bloquear.
- `make e2e` deja la API de dev con los límites relajados hasta el siguiente `make dev`.

## Inventario por habitación, análisis ampliado y plan de cajas (spec 06)

Una **mudanza** tiene **habitaciones** y cada habitación tiene **objetos**. El usuario construye su inventario a mano o
a partir del análisis de una foto, lo revisa y obtiene un **plan de cajas detallado** (qué va en cada caja, cuánto
se llena, cuáles son delicadas). Todo es **privado por usuario**: toda consulta filtra por `owner_id` y un recurso
ajeno responde `404` (nunca `403`), en cada endpoint.

| Ruta del frontend | Qué hace |
|---|---|
| `/` (Inicio) | Sin mudanzas, tutorial de 3 pasos y «Nueva mudanza». Con mudanza activa, resumen (fecha y días restantes, m³, objetos pendientes, cajas estimadas, rango de presupuesto y % del checklist), «Continuar: {paso}», cuota y otras mudanzas (spec 12). Sin última abierta válida se muestra la **modificada más recientemente** (renombrar, fecha, habitaciones u objetos; `moves.updated_at` refleja la actividad). Si falla el listado, error con «Reintentar». El desplegable de la cabecera da acceso directo a los 5 pasos de la mudanza activa, a las otras mudanzas, a «Todas mis mudanzas» y a «Nueva mudanza» |
| `/moves` | Lista de mudanzas: crear, renombrar y borrar (con confirmación) |
| `/moves/[id]` | Redirige al primer paso sin completar (spec 12); una mudanza nueva empieza en «Datos de la mudanza» (spec 13) |
| `/moves/[id]/rooms` | Paso 1 «Habitaciones»: tarjetas (objetos, volumen y **pendientes de revisión**) y «Añadir habitación», con **objetos iniciales** opcionales |
| `/moves/[id]/rooms/[roomId]` | Pestañas **Objetos** (por categoría, con filtros, alta, edición y borrado; en móvil, tarjetas) y **Analizar con IA** (`?tab=analyze`, con panel de propuesta que se puede **recuperar tras recargar**), conmutador de habitaciones y «Continuar en {habitación}» en `/rooms` |
| `/moves/[id]/details` | **Datos de la mudanza** (spec 13): fecha, origen y destino (municipio, planta, ascensor) y cómo te mudas, una sola vez para el presupuesto y el planificador. **Es el primer paso del flujo**, antes de Habitaciones: crear una mudanza aterriza aquí |
| `/moves/[id]/packing` | **Plan de cajas**: resumen, materiales, filtros, detalle de cada caja, «fuera de cajas» y avisos de provisionales |
| `/analyze` (spec 04) | **Solo con `NEXT_PUBLIC_ENABLE_DIAGNOSTICS=true`** (calibración); sin el flag redirige a `/moves`. Sin enlace en ningún menú |
| `/packing` | Retirada (spec 12): redirige a *Cajas y materiales* de la última mudanza válida o a `/moves` |

**API** (todas con autenticación; errores en el sobre de la spec 00 §6; esquemas con `extra="forbid"`, así que no se
puede asignar `owner_id`, `source` ni `status`):

| Método y ruta | Para qué |
|---|---|
| `GET/POST /api/v1/moves`, `GET/PATCH/DELETE /api/v1/moves/{id}` | Mudanzas (el detalle trae las tarjetas de habitación) |
| `POST /api/v1/moves/{id}/rooms`, `GET/PATCH/DELETE /api/v1/rooms/{id}` | Habitaciones (el detalle agrupa los objetos por categoría) |
| `POST /api/v1/rooms/{id}/items`, `PATCH/DELETE /api/v1/items/{id}` | Objetos; `PATCH` con `action` resuelve un objeto sin catalogar (`assign_catalog`, `accept_custom`, `discard`) |
| `POST /api/v1/rooms/{id}/items/import` | Guarda una propuesta de forma **atómica**: `mode` `add` o `replace_ai` (devuelve `item_ids` en el orden de la propuesta) |
| `GET /api/v1/moves/{id}/packing-plan?content_level=` | Plan de cajas, calculado en cada petición a partir del inventario (no se guarda) |
| `GET /api/v1/moves/{id}/box-labels.pdf` | PDF de etiquetas de las cajas (spec 08, sección siguiente) |
| `GET/PATCH /api/v1/moves/{id}/profile` | Datos compartidos de la mudanza (spec 13, sección «Datos de la mudanza»): lectura resuelta y cambio parcial |
| `/api/v1/moves/{id}/planner…` | Planificador de mudanza: checklist por fases (spec 09, más abajo) |
| `GET /api/v1/catalog?q=` | Catálogo con búsqueda; `ETag` = hash del contenido, `304` con `If-None-Match` |

Códigos nuevos: `RESOURCE_LIMIT_REACHED` (409, límite de mudanzas, habitaciones, objetos o cajas del plan, sin guardado
parcial), `CATALOG_KEY_UNKNOWN` (422, clave inexistente; el frontend muestra el mismo mensaje que `UNKNOWN_CATALOG_KEY`)
e `ITEM_NOT_RESOLVABLE` (422). Los límites (`MAX_MOVES_PER_USER`, `MAX_ROOMS_PER_MOVE`, `MAX_ITEMS_PER_ROOM`, volumen por
línea, escrituras por minuto...) están en la tabla de configuración.

### Catálogo ampliado
`data/volume_catalog.json` pasa a la versión **2.0.0** con **71 entradas**: además de muebles y electrodomésticos, libros,
ropa, textil, calzado, cuadros, espejos, menaje, cristalería, electrónica, juguetes, decoración, plantas y oficina.
Cada entrada lleva su volumen unitario (nunca lo decide el modelo), si es **delicada** por defecto, si **va en caja**
(`boxable`) y, en los objetos **a granel** (libros, ropa), las **franjas de llenado** (`fill_levels`: bajo, medio, alto)
con las que el backend traduce «estantería con llenado medio» a una cantidad representativa (p. ej. 90 libros o 20
fardos de ropa). Se valida al arrancar (claves únicas, rangos de volumen) y un fichero `volume_catalog.lock.json` junto
con un test de arquitectura obliga a **subir la versión semántica cuando cambia el contenido**. Los objetos guardados
conservan el volumen y la versión del catálogo con la que se crearon (RN-15).

### Análisis ampliado y revisión
- El análisis devuelve, además de muebles, objetos pequeños y a granel con `label`, `category`, `approximate`,
  `status` y `volume_source`. **El modelo propone claves, cantidades o franjas de llenado y, para lo que no encaja,
  medidas; el volumen siempre lo calcula el backend.** Su salida se trata como dato no confiable: esquema estricto, tope de
  detecciones, cantidades y volúmenes recortados con aviso, campos desconocidos descartados y todo texto mostrado como texto.
- Lo que no está en el catálogo queda **sin catalogar** (`needs_review`) y entra en las estimaciones como **provisional**.
  El usuario lo **asigna** a una entrada del catálogo, lo **acepta como personalizado** o lo **descarta**.
- La **propuesta vive solo en memoria** del navegador hasta «Guardar en la habitación» (se avisa al salir; no se guarda ni
  la foto ni el resultado en el almacenamiento). Modos: **añadir** o **reemplazar** lo detectado por IA que no se haya editado.
- Con `make dev` el proveedor *fake* devuelve un conjunto fijo (libros, ropa, cuadro, copas, dos objetos sin catalogar, uno
  de ellos con un nombre que parece HTML) para probarlo todo sin Gemini.

### Plan de cajas
Se reparte **por habitación**, separando delicados de no delicados, con *first-fit decreasing* y la capacidad útil de la
spec 02; los objetos idénticos se colocan por bloques (no se expanden unidad a unidad) y el resultado es **determinista**.
Lo que no cabe en la caja mayor, o no tiene volumen, aparece en **«Objetos fuera de cajas»**. El plan combina los objetos
inventariados con el **contenido estimado** de la spec 02, que se **descuenta** (nunca por debajo de 0) en lo ya
inventariado, y lo muestra como «contenido estimado» o «restante tras descontar tu inventario». `/packing/estimate` usa
el mismo cálculo (`rules_version` 1.1.0): las cifras no cambian con objetos de la spec 01 y las diferencias con objetos
nuevos están en la tabla de la spec 02 §15.

### Datos de ejemplo
`make seed-demo` (solo dev, idempotente por usuario) crea `demo@moveeasy.dev` con una mudanza de ejemplo (dos
habitaciones, objetos delicados y uno por revisar) y `demo2@moveeasy.dev` con otra mudanza, para probar el acceso cruzado.

### Limitaciones conocidas
- **Las cantidades a granel son estimaciones aproximadas** (franjas de llenado y recuentos redondeados): se muestran con
  «≈», el usuario las corrige y, al editarlas, dejan de ser aproximadas. No se exige exactitud.
- **Sin deduplicación entre fotos:** un mismo objeto visible en dos fotos se propone dos veces; lo revisa el usuario.
  Con «reemplazar», lo editado se conserva y la nueva propuesta puede duplicar ese objeto.
- **Última escritura gana:** dos pestañas que editan el mismo objeto no se avisan entre sí.
- El **plan no se guarda**: se recalcula cada vez que se abre (si cambias el inventario cambia el plan).
- El botón **«Atrás» del navegador no está protegido** contra perder una propuesta sin guardar; recargar, cerrar la
  pestaña, los enlaces internos y cerrar sesión sí avisan o la descartan.
- Los **sin catalogar sin medidas** se guardan sin volumen y no suman hasta que se revisan.
- **Gemini real** no se ha evaluado todavía con fotos propias ni se ha medido su coste: están pendientes las plantillas de
  [`docs/pruebas-manuales.md`](docs/pruebas-manuales.md) (§7 y §8), y la cuota y el tope de la spec 03b son aún estimaciones.
- La etiqueta de las líneas de contenido estimado del detalle de caja sale en crudo («libros», «electronica»).
- No hay peso por caja (decisión de la spec 06: queda fuera).

### Riesgos aceptados (spec 06 §11)
- **El descuento puede quedarse corto** cuando el usuario inventaría un volumen muy parcial de un tipo: el remanente sigue
  siendo una estimación genérica.
- **Última escritura gana** en ediciones concurrentes y **sin deduplicación** entre fotos (arriba).
- Las **estimaciones por llenado** de armarios y libros son aproximadas por naturaleza; por eso hay revisión del usuario.
- El **contenido del inventario puede incluir datos personales** que el usuario escriba en nombres o notas: es privado por
  usuario, se borra con la cuenta y no se escribe en logs (los logs no llevan fotos ni textos del modelo).
- La guardia de salida de la propuesta es **comodidad del cliente, no seguridad** (la autoridad es la API).
- **OWASP:** A01 `owner_id` en todas las consultas y `404`; A03 SQL parametrizado, salida del modelo validada y texto sin
  interpretar; A04 límites, tamaños acotados, escrituras con *rate limiting* y transacciones atómicas; A05 catálogo
  validado al arrancar; A08 `extra="forbid"` y migraciones aditivas; A09 eventos sin contenido de usuario; LLM01 la salida
  del modelo no puede alterar límites, cuotas ni esquema.

## Etiquetas de cajas en PDF (spec 08)

Desde **Mis mudanzas → Plan de cajas** el botón **«Descargar etiquetas (PDF)»** genera una etiqueta imprimible por caja:
número grande `07 / 32` (el total es el de toda la mudanza), habitación, tamaño, hasta 8 líneas de contenido (el resto se
resume como «+ N objetos más (ver app)»), marca **FRÁGIL** con copa rota dibujada y «ESTE LADO ARRIBA» en las cajas
delicadas, un **QR opaco** con su código (`ME-7K3Q-07`) y el nombre y la fecha de la mudanza. Es solo blanco y negro y
legible de lejos.

| Formato (`layout`) | Descripción |
|---|---|
| `sheet_a4` (por defecto) | Hoja A4 vertical, rejilla 2 × 4 (8 por hoja) con marcas de corte |
| `single_a6` | Una etiqueta por página A6 apaisada |

### `GET /api/v1/moves/{move_id}/box-labels.pdf`
Requiere autenticación (`Authorization: Bearer <access_token>`); devuelve el PDF (`application/pdf`) como descarga.
Parámetros de query, todos opcionales: `layout` (`sheet_a4` | `single_a6`), `content_level` (`minimalista` | `normal` |
`abundante`: el mismo que el del plan en pantalla), `room_id` y `box_ids` (repetible: `?box_ids=a&box_ids=b`; ids de caja
del plan, formato `{room_id}-{tamaño}-{n}`). Los filtros se combinan y conservan la numeración global.

| Código | `error.code` | Caso |
|---|---|---|
| 200 | — | PDF generado. Cabeceras: `Content-Disposition: attachment; filename="moveeasy-etiquetas-<hoja-a4\|una-a6>.pdf"`, `Cache-Control: no-store`, `X-Content-Type-Options: nosniff` |
| 401 | `UNAUTHORIZED` | Sin sesión |
| 404 | `NOT_FOUND` | Mudanza, habitación o caja inexistente **o de otro usuario** (mismo 404) |
| 409 | `RESOURCE_LIMIT_REACHED` | El plan de cajas supera `MAX_PLAN_BOXES` |
| 422 | `VALIDATION_ERROR` · `NO_BOXES_MATCH` · `TOO_MANY_BOXES` | Parámetro inválido; no hay cajas que etiquetar (nunca un PDF vacío); más de `MAX_BOXES_PER_PDF` |
| 429 | `RATE_LIMITED` | Supera `RATE_LIMIT_BOX_LABELS` (por usuario); cabecera `Retry-After` |
| 500 | `LABEL_RENDER_FAILED` | Fallo, tiempo o tamaño excedidos al generar (mensaje genérico) |

**Cómo probarlo** (dev: `make dev && make seed-demo`):

```bash
API=http://localhost:8000/api/v1
TOKEN=$(curl -s -X POST $API/auth/login -H 'content-type: application/json' \
  -d '{"email":"demo@moveeasy.dev","password":"Demo-Mudanza-2026"}' | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')
MOVE=$(curl -s $API/moves -H "authorization: Bearer $TOKEN" | python3 -c 'import sys,json; print(json.load(sys.stdin)[0]["id"])')
curl -s -o etiquetas.pdf -D - "$API/moves/$MOVE/box-labels.pdf?layout=sheet_a4" -H "authorization: Bearer $TOKEN"
```

O desde la interfaz (`http://localhost:3000`, y `http://localhost:3001` en `make pro`/`make pro-supabase`): Plan de cajas →
«Etiquetas de las cajas». Los pasos manuales completos (A4, A6, otro usuario, texto malicioso, límites, accesibilidad) están
en el bloque V de [`docs/pruebas-manuales.md`](docs/pruebas-manuales.md).

**Decisiones y límites (v1):**
- **El PDF se genera en memoria y no se guarda**; los logs solo llevan ids, nº de etiquetas, formato y duración (nunca
  nombres ni contenido). El QR **solo** contiene el código opaco: no concede acceso ni lleva datos personales.
- **Las cajas no se guardan**: el plan se recalcula en cada petición, así que las etiquetas siempre salen del inventario
  actual (no hay estado «desactualizadas»). **Si cambias el inventario hay que reimprimir**: el contenido y la numeración
  pueden cambiar (la numeración es determinista: habitaciones en su orden, luego tamaño pequeña/mediana/grande).
- Sin peso por caja, sin notas por caja y sin habitación de destino (el dominio no los tiene); no se inventa ningún dato.
- Texto de usuario (habitación, objetos, mudanza) saneado (NFC, sin controles, truncado) y dibujado sin interpretar
  marcado; los caracteres que la fuente no cubre (emojis, CJK) salen como `?`.
- Motor: **ReportLab** (QR nativo y la fuente Bitstream Vera Sans que incluye, de licencia libre) detrás del puerto
  `LabelRenderer`; `pypdf` solo en tests. Límites: `MAX_BOXES_PER_PDF`, `LABEL_RENDER_TIMEOUT_S`, `MAX_LABEL_PDF_BYTES` y
  `RATE_LIMIT_BOX_LABELS` (ver la tabla de configuración).
- **OWASP:** A01 propiedad comprobada en el caso de uso y 404 uniforme (test con dos usuarios); A03 sin `Paragraph` con
  texto de usuario y nombre de fichero fijo; A04 límites, tiempo máximo, generación fuera del bucle de eventos y rate
  limit; A05 cabeceras de descarga; A06 versión fijada y `pip-audit` en el CI; A09 logs sin contenido.

## Planificador de mudanza (spec 09)

Desde **Mis mudanzas → Planificador** cada mudanza tiene un **checklist personalizado por fases**: 2 meses antes, 1 mes
antes, 1 semana antes, el día de la mudanza y después. Indicas la fecha y unas pocas preguntas de contexto (solo
opciones y casillas: cómo te mudas, si la vivienda es alquilada, ascensores, mascotas, niños, trastero y cambio de
municipio) y se generan unas 35 tareas con **fecha límite calculada**. Puedes marcarlas, omitirlas, reprogramarlas,
anotarlas y añadir tareas propias; el progreso queda guardado.

- **Determinista, sin IA ni coste:** las tareas salen de un catálogo versionado en el repositorio
  (`data/planner/task_catalog.v1.json`, 44 plantillas) con reglas sencillas (`all`/`any`, `eq`, `in`, `is_true`, `gte`).
  Un dato que no sabes («No lo sé») **sobreincluye** tareas: mejor una de más que olvidar una necesaria.
- **Poco margen:** si una fecha ya pasó, la tarea se muestra con fecha de hoy y la etiqueta «Ajustada por poco margen»,
  sin cambiar de fase. Las tareas de gestiones se mueven al día hábil más cercano (sin festivos).
- **Tu trabajo está a salvo:** al cambiar la fecha o el perfil, o con **«Actualizar con mi plan de cajas»** (añade, por
  ejemplo, la protección para frágiles cuando ya has calculado las cajas), solo se recalculan las tareas *pendientes*
  que no hayas reprogramado; lo hecho, omitido, reprogramado y tus tareas propias no se tocan. Antes de aplicar un cambio
  se muestra un resumen («se añadirán 3 tareas, se quitarán 2…»).
- **Una por mudanza**, con su propia fecha (no se sincroniza con la fecha de la mudanza del inventario).

| Endpoint (`/api/v1/moves/{move_id}/planner…`) | Qué hace |
|---|---|
| `PUT ` | Crea o actualiza fecha + perfil y reconcilia. Al actualizar exige `expected_version` (409 `VERSION_CONFLICT` si otra pestaña se adelantó). `?dry_run=true` solo calcula el efecto |
| `GET `, `DELETE ` | Fecha, perfil y versión; borra el planificador y sus tareas |
| `GET /items?phase=&status=&urgency=` | Tareas ordenadas (fecha, prioridad, orden del catálogo) con su urgencia (`overdue`, `due_soon`, `upcoming`) |
| `PATCH /items/{id}` | `status`, `note`, `due_date` o `reset_due_date` |
| `POST /items`, `DELETE /items/{id}` | Tareas propias (máx. 100; 300 en total). Las de plantilla no se borran: se omiten |
| `POST /regenerate` | Reconcilia con el catálogo y el plan de cajas actuales |
| `GET /progress` | Totales, porcentaje, desglose por fase, vencidas y próximas |

Errores con el formato estándar: 401, 404 `NOT_FOUND` (mudanza o tarea de otro usuario, indistinguible de una
inexistente) o `PLANNER_NOT_FOUND`, 409 `VERSION_CONFLICT` / `LIMIT_REACHED`, 422 (`INVALID_MOVE_DATE`,
`INVALID_DUE_DATE`, `TEMPLATE_ITEM_NOT_DELETABLE`, `VALIDATION_ERROR`) y 429 `RATE_LIMITED` con `Retry-After`.

**Cómo probarlo** (dev: `make dev && make seed-demo`, usuario `demo@moveeasy.dev` / `Demo-Mudanza-2026`):

```bash
API=http://localhost:8000/api/v1
TOKEN=$(curl -s -X POST $API/auth/login -H 'content-type: application/json' \
  -d '{"email":"demo@moveeasy.dev","password":"Demo-Mudanza-2026"}' | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')
MOVE=$(curl -s $API/moves -H "authorization: Bearer $TOKEN" | python3 -c 'import sys,json; print(json.load(sys.stdin)[0]["id"])')
FECHA=$(python3 -c 'import datetime; print(datetime.date.today()+datetime.timedelta(days=70))')
curl -s -X PUT "$API/moves/$MOVE/planner" -H "authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d "{\"move_date\": \"$FECHA\", \"profile\": {\"moving_mode\": \"company\", \"has_pets\": true}}"
curl -s "$API/moves/$MOVE/planner/progress" -H "authorization: Bearer $TOKEN"
```

O desde la interfaz (`http://localhost:3000`, y `:3001` en `make pro` / `make pro-supabase`): detalle de la mudanza →
**Planificador**. Los pasos manuales completos (fecha lejana y con poco margen, marcar, reprogramar, tareas propias,
cambiar fecha o perfil, regenerar, dos usuarios, borrar) están en el bloque W de
[`docs/pruebas-manuales.md`](docs/pruebas-manuales.md).

**Decisiones y límites (v1):**
- **Privacidad:** el perfil son solo enums y booleanos (nada de nombres ni edades). Las notas y los títulos de tus
  tareas se guardan como texto plano, se sanean (NFC, sin caracteres de control) y se pintan siempre como texto; **no
  se escriben en logs** (solo ids, contadores y duración). Todo se borra con la mudanza o con la cuenta.
- **Contenido:** los textos del catálogo son orientativos y **no afirman plazos legales**: remiten a comprobarlos con el
  organismo, el ayuntamiento o el contrato. No hay festivos locales, recordatorios, PDF ni exportación a calendario.
- **Catálogo versionado:** se valida al arrancar (la app no arranca con uno inválido) y en el CI
  (`tests/integration/infrastructure/test_task_catalog.py`): ids únicos, desfases dentro de su fase, solo campos y
  operadores permitidos y `guide_topic` existente en el corpus del asistente.
- **Concurrencia:** `version` optimista; dos pestañas no se pisan (la segunda recibe un aviso y se recarga).
- **Hoy:** se calcula con `PLANNER_TIMEZONE` (por defecto `Europe/Madrid`).
- **Asistente:** cada tarea con pregunta tiene «Preguntar al asistente» (abre el chat con la pregunta escrita, sin
  enviarla) y los campos del cuestionario tienen ayuda contextual. Habilita las herramientas de la spec 07c: el puerto
  `ChecklistReader` es de solo lectura y filtra siempre por propietario.
- **OWASP:** A01 el propietario sale del token y se filtra en la consulta, 404 uniforme (test con dos usuarios); A03
  esquemas estrictos, saneado y renderizado como texto, sin `dangerouslySetInnerHTML`; A04 límites de tareas, límites
  de peticiones (`PUT`/regenerar leen el plan de cajas), transacción única y versión optimista; A05 catálogo validado al
  arrancar; A08 condiciones con lista blanca de campos y operadores, sin `eval`; A09 logs sin contenido; privacidad: solo
  booleanos, borrado propio y en cascada; A06 sin dependencias nuevas.

## Fotos desde el móvil (spec 10)

En la pestaña «Analizar con IA» de una habitación (y en `/analyze`, solo con el flag de diagnóstico), la foto se elige con **«Hacer foto»** (cámara del sistema; solo
en dispositivos táctiles) o **«Elegir de la galería»** (en escritorio, «Elegir archivo»). Se analiza **una foto cada
vez** (una foto = un análisis = una unidad de cuota) y se puede **quitar** o **cambiar** antes de analizar.

- **Preprocesado en el navegador:** se aplica la orientación EXIF, se reduce el lado largo (1600 px por defecto, a
  calibrar), se reencoda a JPEG sobre fondo blanco y se descartan los metadatos (EXIF/GPS). No hay alternativa que
  suba el original si el preprocesado falla. El fichero subido se llama siempre `foto.jpg`.
- **El servidor sigue siendo la autoridad:** valida el tipo por contenido, el tamaño y los píxeles, y vuelve a quitar
  los metadatos antes de enviar la imagen a Gemini (`PillowImageSanitizer`). Códigos: `400 INVALID_IMAGE`,
  `413 IMAGE_TOO_LARGE`, `415 UNSUPPORTED_MEDIA_TYPE`. El frontend no copia ningún límite del servidor.
- **Las fotos no se guardan.** Los logs no contienen nombres de fichero ni metadatos (Pillow en DEBUG, que volcaba
  el EXIF, se silencia).
- **Probar con el móvil:** reutiliza el acceso de la spec 03c, un **túnel HTTPS** (p. ej. ngrok) con
  `WEB_ALLOWED_DEV_ORIGINS` en dev; no hay modo LAN. Guía en `docs/pruebas-manuales.md` (bloque Z).
- **Calibración:** `scripts/photo_variants.py`, `PHOTO_TARGET_LONG_SIDE_PX` y `PHOTO_JPEG_QUALITY` (solo dev) y
  `docs/calibracion-fotos.md`. La multi-foto por habitación queda fuera de alcance.

## Datos de la mudanza y escenario elegido (spec 13)

Los datos que antes se pedían dos veces (la fecha, el origen y el destino, los ascensores, el cambio de municipio y
«cómo te mudas») se piden **una sola vez** en la pantalla **Datos de la mudanza** (`/moves/{id}/details`), el **primer paso** del
flujo (antes de Habitaciones; crear una mudanza aterriza ahí). Se puede volver a editar en cualquier momento desde el
stepper, el desplegable de la cabecera o «Editar datos» en el presupuesto y el planificador. El paso se da por
completado con fecha, origen y destino indicados; como todos los pasos, es orientativo y no bloquea nada.

- **Una sola fuente de verdad, sin tabla nueva:** la fecha vive en `moves.move_date` y el resto en **columnas
  opcionales de `moves`** (migración `0009`, solo columnas `NULL` con sus `CHECK`; sin relleno de datos y sin tocar
  las columnas antiguas). `MoveProfile` es un objeto de valor del dominio y el recurso de la API, no una tabla.
- **API:** `GET /api/v1/moves/{id}/profile` devuelve el perfil **resuelto**: primero lo guardado en la mudanza y, si
  falta un campo, las fuentes antiguas (entradas del presupuesto y planificador). `PATCH` es parcial (`null` borra el
  campo), valida con las reglas de siempre (fecha de hoy a 730 días, municipio del catálogo, planta 0–30) y devuelve
  `422 INVALID_SCENARIO` si el escenario no es uno de los tres del presupuesto. Una mudanza ajena es `404`.
- **Compatibilidad:** `PUT …/budget/inputs` y `PUT …/planner` siguen aceptando los campos compartidos (marcados como
  obsoletos en OpenAPI) y los **reenvían al perfil**; `GET …/budget` no cambia de contrato ni de importes. Límite
  conocido: un campo borrado con `null` puede volver a salir del respaldo antiguo si el presupuesto o el planificador
  aún lo guardan.
- **Escenario elegido:** el presupuesto permite «Elegir este escenario» y «Quitar elección». **No cambia ningún
  importe.** El modo de mudanza del planificador se deriva de él (empresa con embalaje o solo transporte = con
  empresa; por tu cuenta = por tu cuenta); sin escenario vale el modo indicado en «Datos de la mudanza» o la pregunta
  del planificador. El cambio de municipio se deriva de origen ≠ destino cuando ambos existen.
- **Datos cambiados:** si hay planificador y los datos compartidos difieren de los que usó al generarse (el
  planificador guarda su copia), aparece un aviso con **«Revisar y regenerar»** (`dry_run` + confirmación). **Nunca se
  regenera nada sin confirmación.**
- **Peticiones:** el perfil se pide **una vez por mudanza** en el `MoveFlowProvider`; las pantallas lo leen de ahí.
  Inicio lo pide en su carga solo si el flujo aún no lo tiene.

## Presupuesto orientativo de mudanza (spec 11)

Pantalla «Presupuesto» dentro de cada mudanza (`/moves/{id}/budget`): compara tres escenarios con **rangos**
(mínimo, típico, máximo), desglose, supuestos y «lo que más pesa»: **A** empresa con embalaje, **B** empresa solo
transporte y **C** por tu cuenta (furgoneta de alquiler, combustible y materiales). Es una **estimación orientativa
y no vinculante**, con IVA, basada en datos recogidos en una fecha. Sin LLM: cálculo determinista en dominio.

- **Entradas** (por mudanza, `PUT/GET/DELETE /api/v1/moves/{id}/budget/inputs`): municipio de origen y destino,
  plantas, ascensor, desmontaje/montaje, ayudantes y corrección opcional de la distancia. **Desde la spec 13 el
  formulario solo pide ayudantes, montaje y distancia:** origen y destino se editan en «Datos de la mudanza». **Solo se guarda el
  municipio, nunca direcciones.** El resultado (`GET /api/v1/moves/{id}/budget`) **no se guarda**: se calcula desde el
  plan de cajas actual en cada petición. Errores: `404 BUDGET_INPUTS_NOT_FOUND`, `409 NO_INVENTORY`,
  `422 ESTIMATE_NOT_SUPPORTED` (islas, Ceuta, Melilla), `422 UNKNOWN_MUNICIPALITY`, `503 BUDGET_UNAVAILABLE`.
- **Volumen y materiales:** salen del plan de cajas existente (spec 02/06), sin recalcularlos. El volumen es el de
  las cajas más el mobiliario, que es lo que cotizan las empresas. Los objetos añadidos a mano no se distinguen en el
  plan (limitación conocida).
- **Distancia:** línea recta entre los centroides de los municipios × un factor de carretera, sin geocodificar
  direcciones ni llamar a ningún servicio externo; se puede corregir a mano.
- **Autocompletado** `GET /api/v1/geo/municipalities?q=&limit=` (autenticado, 2–60 caracteres, hasta 10 resultados),
  insensible a acentos y mayúsculas y con denominaciones cooficiales.
- **Planificador:** las tareas «Pedir presupuestos a empresas» y «Reservar la furgoneta» enlazan aquí
  (`app_link: budget`).

### Tarifario y catálogo de municipios

Los precios son **datos, no código**: `data/budget/tariff.v1.json` (formato en la spec 11, Anexo A; plantilla vacía
en `data/budget/tariff.template.json` y guía de recogida en `docs/plantilla-tarifario.md`). Se valida **al
arrancar** (un fichero inválido impide arrancar; sin fichero, el presupuesto no está disponible) y en CI. **Hoy el
repositorio no contiene ningún precio real:** los tests usan un tarifario ficticio y el catálogo de municipios es una selección
de municipios del TFM en fichero plano (`data/geo/municipalities.csv`); el tarifario `data/budget/tariff.v1.json` es **ficticio y pendiente de revisión** (`"synthetic": true`): en pro deja el presupuesto no disponible salvo `BUDGET_ALLOW_SYNTHETIC=true` (solo para probar; la pantalla muestra «Datos de prueba»). Para pasar a datos reales, sustitúyelo por el tarifario real (`synthetic: false`) y quita la variable. `data/budget/contraste.ficticio.csv` es un CSV de contraste inventado para ensayar `scripts/calibrate_budget.py`.

- **Verificar un tarifario:** `python scripts/validate_tariff.py data/budget/tariff.v1.json`.
- **Recalibrar:** recoge precios con la plantilla, sube `tariff_version`, y contrasta con presupuestos reales:
  `python scripts/calibrate_budget.py contraste.csv` (≥ 70 % de aciertos; ver `docs/calibracion-presupuesto.md`).
- **Municipios:** `scripts/build_municipality_catalog.py` genera `data/geo/municipalities.v1.json` desde un fichero
  plano (CSV exportado del Nomenclátor del CNIG/IGN). Los datos reales solo se incluirán con la licencia
  confirmada.
- **Atribución:** municipios y coordenadas © Instituto Geográfico Nacional / CNIG (Nomenclátor Geográfico de
  Municipios y Entidades de Población), licencia CC BY 4.0. Se muestra en la pantalla del presupuesto.
- **Ajustes:** `BUDGET_TARIFF_PATH`, `MUNICIPALITIES_PATH`, `BUDGET_ALLOW_SYNTHETIC`, `TARIFF_MAX_AGE_DAYS`, `RATE_LIMIT_BUDGET` y
  `RATE_LIMIT_MUNICIPALITIES` (tabla de configuración).

### Mapa de empresas cercanas (spec 11b)

Bloque «Empresas cercanas» en la pantalla del presupuesto: un mapa de **Google Maps** (Maps Embed API, modo `search`,
iframe) con empresas de mudanzas o de alquiler de furgonetas de la zona del **municipio de origen**. Es informativo:
no cambia ningún cálculo. Un selector elige qué buscar (las dos opciones con empresa comparten búsqueda).

- **Bajo demanda:** el iframe no se carga hasta pulsar «Ver empresas…». «Abrir en Google Maps» (enlace de búsqueda,
  sin clave) está siempre visible.
- **Privacidad:** a Google solo se envían el **municipio y la provincia** de origen; nunca la dirección ni datos del
  usuario. Sin Places API, sin caché, sin tablas y sin llamadas del backend a Google.
- **Clave opcional** `NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY` (`.env.example`). Se fija en el **build**: en local, ponla en
  `.env.dev` (dev, se lee al arrancar) o en `.env.pro` y reconstruye (`make pro`); en la nube, pásala como
  `--build-arg` al construir la imagen web (no sirve como variable de Cloud Run). **Sin clave** la app funciona y solo
  muestra el enlace.
- **Crear la clave:** Google Cloud Console → *APIs y servicios* → habilitar **Maps Embed API** → *Credenciales* →
  crear clave de API → restringirla por **referrer HTTP** (`localhost:3000/*`, `localhost:3001/*` y el dominio
  futuro) y limitarla a **Maps Embed API**. La Embed API no tiene coste de uso, pero el proyecto necesita una cuenta de
  facturación vinculada; crea una alerta de presupuesto (p. ej. 1 €). La clave es **pública por diseño** (viaja en el
  iframe): la restricción por referrer y por API es lo que impide un uso indebido.
- **CSP:** la pantalla del presupuesto (y solo ella) añade `frame-src https://www.google.com`.
- **Limitación:** sin consentimiento de cookies (la app no tiene banner); al mostrar el mapa Google carga contenido
  propio y la pantalla lo avisa.

**Riesgos aceptados:** el resultado es orientativo (muestra de calibración pequeña); el municipio de origen y
destino es un dato personal de la mudanza (se borra con la mudanza o la cuenta, los logs no lo contienen y solo se
envían a Google el municipio y la provincia de origen si el usuario abre el mapa); el escenario C no se contrasta con presupuestos de empresas.

## Asistente de chat (spec 07a)

Un botón flotante «Abrir asistente» (solo con sesión iniciada) abre un panel de chat que responde sobre
**mudanzas, embalaje y uso de MoveEasy**. Responde en español, cita sus fuentes («Fuentes» al final de cada
respuesta) y admite 👍/👎 por respuesta. Si enfocas un campo de un formulario antes de abrirlo, el panel lo
muestra («Pregunta sobre el campo: …», con un botón para quitarlo) y la ayuda sale del catálogo
`data/field_help.json`, no del conocimiento del modelo.

**Cómo funciona.** `POST /api/v1/assistant/chat` (SSE) recupera fragmentos de `data/knowledge/*.md` (18 documentos
propios) por similitud vectorial (pgvector, `gemini-embedding-001` a 768 dimensiones) y se los pasa a Gemini
(`ASSISTANT_LLM_MODEL`) como **datos delimitados, no instrucciones**. El agente es un grafo de LangGraph en
`infrastructure` (recuperar → decidir → generar o respuesta fija); `domain` y `application` no lo conocen. Sin
documentación fiable ni ayuda de campo **y sin herramientas registradas**, respondería con una frase fija sin
llamar al modelo; con las herramientas de la 07b (siguiente sección) ese atajo no existe: una pregunta sobre tus
datos («¿qué tengo en el salón?») no tiene fragmentos y debe poder llegar a ellas.
El historial vive **solo en la memoria del navegador**: se pierde al recargar y se vacía al cerrar sesión.

| Endpoint | Qué hace |
|---|---|
| `POST /api/v1/assistant/chat` | Cuerpo `{"messages": [{"role": "user\|assistant", "content"}], "screen_context": {"route", "field_id"?, "move_id"?}}`. Responde `text/event-stream` con eventos `token`, `citation`, `done` (con `message_id` y `usage`) y `error`. Los fallos **previos** al stream (401, 403, 422, 429, 503) son HTTP reales con el sobre de error estándar |
| `POST /api/v1/assistant/feedback` | `{"message_id", "rating": "up\|down", "route"}` → `204`. Solo metadatos: no acepta texto libre |

Errores propios: `ASSISTANT_RATE_LIMITED` (429, con `Retry-After`), `QUOTA_EXCEEDED` (429, con `details`),
`ASSISTANT_CAPACITY_REACHED` (429, con `Retry-After`), `ASSISTANT_NOT_ENABLED` (403) y `ASSISTANT_UNAVAILABLE`
(503: proveedor caído, con timeout o con el límite del nivel gratuito, o BD vectorial inalcanzable). Detalle en la
spec 00 §6.

**Coste y abuso.** Unidad de coste = **un mensaje** (solo si se llega a invocar al modelo). Cuota diaria por usuario
(`ASSISTANT_DAILY_MESSAGE_QUOTA`, override con `make set-quota ... KIND=assistant`), tope global diario
(`ASSISTANT_GLOBAL_DAILY_CAP`, obligatorio en pro) y límite por minuto, sobre los contadores de la spec 03b
(`kind = "assistant"`). Si el proveedor no estaba disponible, la unidad se **devuelve**; un timeout sí cuenta.
**Los límites del nivel gratuito de Gemini los comparten el análisis de fotos y el chat**: un uso intenso de uno
puede dar `ASSISTANT_UNAVAILABLE` en el otro.

**Dev y pro.** En dev no hay red ni clave: el modelo y los embeddings son *fakes* deterministas (la respuesta es una
frase simulada y el RAG **no es semántico**; con el umbral por defecto casi nunca recupera nada, así que lo normal
es ver la respuesta fija, salvo con un campo enfocado). Para ver respuestas y citas reales hay que usar pro con
Gemini. Pasos: `make ingest-supabase CONFIRM=yes` (una vez, y al cambiar `data/knowledge`), `make pro-supabase`.
**Supabase gratuito pausa el proyecto tras una semana de inactividad**: si el chat responde
`ASSISTANT_UNAVAILABLE`, comprueba con `make db-check-supabase` que el proyecto está activo (en el panel,
*Restore project*).

**Calibrar el umbral.** `make eval-assistant` (Gemini real, **en memoria, sin tocar ninguna BD**) ejecuta las
20 preguntas de `tests/eval/assistant_questions.yaml` y recomienda `ASSISTANT_MIN_SIMILARITY`; con `WITH_LLM=1`
comprueba además las citas y que no se filtre el prompt de sistema. El valor `0.55` es provisional hasta que el
autor lo ejecute (guía de pruebas manuales, PM-T12).

**Contenido que se mantiene a mano.** `data/knowledge/*.md` (front-matter validado en el CI),
`data/field_help.json` (esquema validado al arrancar; un test comprueba que cada `data-help-id` del frontend existe
en él y viceversa) y `data/assistant/system_prompt.md`. Tras cambiar `field_help.json`, `make catalog-types`
regenera `frontend/src/lib/assistant/field-help.generated.ts`.

### Herramientas de lectura: «¿qué tengo en el salón?» (spec 07b)

Además de la documentación, el asistente puede **consultar tus datos reales** con seis herramientas de **solo
lectura**: `list_rooms`, `get_room_objects`, `list_boxes`, `get_box_contents`, `explain_box_estimate` y
`list_fragile_items`. Sirven preguntas como «¿qué tengo en el salón?», «¿por qué me salen 14 cajas?», «¿qué hay en la
caja 3?» o «¿qué tengo de frágil?».

- **No calculan nada propio.** Las cajas se derivan del inventario con `BuildPackingPlan`, el mismo caso de uso de la
  pantalla del plan, así que las cifras coinciden con las de la pantalla (hay tests que comparan ambas salidas). El
  modelo solo las narra: el prompt le prohíbe calcular o inventar cifras.
- **Aislamiento por usuario.** El `user_id` lo pone siempre el servidor (nunca es un argumento de ninguna herramienta)
  y cada consulta filtra por él en la propia consulta SQL; un id ajeno es **indistinguible** de uno inexistente
  (`not_found`). Los argumentos desconocidos se rechazan. Un test de arquitectura impide que las herramientas importen
  puertos de escritura o infraestructura.
- **Mudanza por defecto.** Sin `move_id`, la de la pantalla que estás viendo (si es tuya) o la última que modificaste;
  toda salida indica `move_name` y si tienes más mudanzas. Las herramientas de cajas aceptan un `content_level`
  opcional (por defecto `normal`, el de la pantalla del plan).
- **Resultados = datos no confiables.** El nombre de un objeto lo escribe el usuario y puede decir «ignora tus
  instrucciones…»: los resultados llegan al modelo delimitados con una marca aleatoria y etiquetados como datos.
- **Coste acotado.** Un mensaje = **una** unidad de cuota aunque haya varios pasos; `ASSISTANT_AGENT_MAX_STEPS` (el
  último paso se hace sin herramientas y siempre termina en texto), `ASSISTANT_AGENT_MAX_TOOL_CALLS`, un tiempo por
  herramienta y límites de tamaño de resultado (más arriba) lo acotan. Una consulta repetida igual se corta.
- **Interfaz.** El panel muestra con **texto visible** qué está consultando («Consultando tus habitaciones…», sin
  argumentos ni resultados, con etiquetas fijas del servidor) y lo anuncia sin saturar; ofrece preguntas sugeridas
  navegables con teclado. En dev el modelo es el *fake*: no llama a herramientas (ver la guía de pruebas, bloque U).
- **Pendiente de ti:** con Gemini real hay que comprobar que el modelo configurado admite *function calling* con
  *streaming* (`pytest -m external`, guía PM-U05); si no, `ASSISTANT_LLM_MODEL=gemini-3.8-flash`.

### Herramientas del checklist: «¿qué me toca esta semana?» (spec 07c)

Con el planificador creado (spec 09), el asistente consulta también **tu checklist** con cinco herramientas más, igual
de **solo lectura**: `get_move_overview` (fecha, días que faltan, fase, progreso, vencidas y siguiente tarea),
`list_checklist_tasks` (filtros por fase, estado, urgencia, categoría y propias), `get_upcoming_tasks` (vencidas y
próximos días), `get_task_details` (detalle y **por qué** te aparece la tarea) y `search_checklist_tasks` (búsqueda por
palabras, sin distinguir mayúsculas ni tildes). Preguntas de ejemplo: «¿qué me toca esta semana?», «¿cuánto llevo
hecho?», «¿cuántos días me quedan?», «¿tengo tareas vencidas?», «¿tengo algo del banco?», «¿por qué tengo la tarea de las
mascotas?».

- **Una sola mudanza por consulta**, la que estás viendo o, si no, la última que modificaste (la misma regla que las
  herramientas de cajas). Ninguna herramienta recibe `move_id` ni `user_id`; el resultado indica `other_moves_exist`. Una
  tarea de **otra** mudanza tuya se comporta como una ajena: `found:false`.
- **Sin planificador**: todas responden `has_planner:false` (y `other_moves_exist`) sin error, y el asistente te sugiere
  crearlo desde la pantalla de la mudanza.
- **El modelo no calcula fechas ni cifras**: `days_from_today`, `urgency`, `percent_done` y los recuentos salen de las
  mismas funciones de dominio que usa el planificador (hay tests que comparan ambas salidas con `GET /planner/progress`).
- **Privacidad**: el perfil (mascotas, niños…) **no se expone**; solo aparece como motivo puntual al preguntar por una tarea
  («Indicaste que tienes mascotas»). Las notas solo salen en `get_task_details`. Títulos y notas son texto del usuario:
  llegan al modelo como **datos** delimitados (nunca como instrucciones) y no se escriben en logs. Las herramientas no
  recalculan el plan de cajas (si una tarea depende de él lo indican con `depends_on_box_estimate`).
- **Resultados acotados**: el tope efectivo es el de caracteres (`ASSISTANT_TOOL_MAX_RESULT_CHARS`); un resultado
  recortado conserva lo más urgente y trae `truncated:true` y `total_matching` real. El asistente debe acotar con filtros.
- **Interfaz**: cuatro etiquetas nuevas de estado en español («Revisando tu checklist…»…) anunciadas con `aria-live`, y
  **dos preguntas sugeridas** más (seis en total, siempre visibles).
- **Arquitectura**: solo se registraron herramientas: `AskAssistant`, el agente y los puertos de la 07a/07b no cambian. Un
  test de arquitectura limita lo que importan a una lista blanca de puertos de lectura (`ChecklistReader`,
  `PlannerReader`, `TaskCatalogRepository`, `LocalCalendar`).
- **Limitaciones**: en dev el modelo es el *fake* y no llama a herramientas (se prueban con modelos de guion en los tests
  y con Gemini real en pro); en pantallas muy bajas (p. ej. 360×640) los dos últimos chips obligan a desplazar el panel.
  Evaluación manual con el modelo real: [`docs/evaluacion-asistente-checklist.md`](docs/evaluacion-asistente-checklist.md).

### Privacidad y uso de IA

- **Qué se envía a Google (Gemini).** Cada mensaje del chat se envía a la API de Gemini junto con el resto de la
  conversación (la que ves en el panel), la pantalla en la que estás (ruta y campo enfocado) y los fragmentos de
  documentación recuperados. Para recuperarlos se envía **tu pregunta** al modelo de embeddings. En el análisis de
  fotos se envía la foto de la habitación. **Con las herramientas de lectura (07b), el modelo recibe los datos de tu
  inventario que consulte para responderte**: nombres de mudanza, habitaciones y objetos, cantidades, volúmenes y
  cajas; nunca tu email, identificadores internos de cuenta ni las notas de los objetos. Por eso: no escribas datos
  personales en los nombres de tus objetos ni habitaciones.
- **Nivel gratuito.** Con una clave del nivel gratuito de Google AI Studio, Google puede **usar el contenido para
  mejorar sus productos y puede ser revisado por personas**. Por eso el panel muestra siempre la línea «No incluyas
  datos personales»: no escribas nombres, direcciones, teléfonos, DNI ni datos bancarios. Con una clave de pago el
  tratamiento es distinto (consulta las condiciones vigentes de Google).
- **Qué guardamos.** El servidor **no conserva ningún mensaje**: ni tuyo ni del asistente. Del 👍/👎 solo se guarda
  la valoración, la pantalla, la fecha, el identificador del mensaje y tu usuario; se borra con tu cuenta. El
  historial vive en la memoria de la pestaña y no se escribe en `localStorage`, `sessionStorage` ni cookies.
- **Logs.** Se registran la latencia, los tokens, el número de citas y el resultado de cada respuesta; **nunca el
  texto** de los mensajes, ni la clave de la API.
- **Pendiente (fuera de la 07):** un aviso de privacidad antes de subir una foto en el análisis, que hoy no lo tiene.

### Riesgos aceptados del asistente (spec 07a §11)

- Los límites por minuto y por IP son **en memoria por instancia** (como los del análisis): con varias instancias
  el cupo real es mayor; el tope global diario (en BD) sí es exacto.
- El modelo puede equivocarse o ser manipulado con texto hostil: los fragmentos van delimitados y etiquetados como
  datos, el historial del cliente no tiene prioridad sobre el prompt de sistema y la respuesta se muestra con un
  renderizador propio que nunca crea HTML. La reducción del riesgo es de capas, no una garantía.
- **OWASP / LLM:** A01 `user_id` solo de la sesión y el cliente no puede enviar roles `system`/`tool`
  (esquemas `extra="forbid"`); A03 consultas SQL parametrizadas y salida del modelo tratada como texto; A04 límite por
  minuto, cuota, tope global, tamaños y tiempo acotados; A05 tablas con RLS sin políticas y dimensión del índice
  verificada; A09 logs sin contenido; LLM01 inyección (delimitadores aleatorios por petición, datos ≠ instrucciones);
  LLM02 sin datos de usuario en el prompt; LLM10 consumo acotado por mensaje.
- **Herramientas (07b):** A01 filtro por usuario en la consulta y `not_found` indistinguible; LLM06 solo lectura,
  puertos segregados y registro cerrado; LLM01 resultados delimitados como datos; A04/LLM10 pasos, llamadas, tiempo y
  tamaño acotados y una unidad de cuota por mensaje; A09 un log por consulta con herramienta, usuario, duración y
  resultado, **sin argumentos ni datos**.
- **Telemetría de LangChain/LangSmith:** basta una variable de entorno (`LANGSMITH_TRACING=true`...) para que enviaran
  las conversaciones a un tercero. La API **se niega a arrancar** (`Configuración inválida: LANGSMITH_TRACING está
  activa…`) y los comandos que usan el agente también; los contenedores no reciben esas variables.

## Despliegue en GCP (Fase B, spec 05b)

Cloud Run (API y web) en `europe-southwest1`, Supabase por *session pooler* y secretos en Secret Manager. El inventario de
variables y la revisión técnica están en [docs/despliegue-gcp.md](docs/despliegue-gcp.md) y
[docs/despliegue-gcp-revision-fase1.md](docs/despliegue-gcp-revision-fase1.md). La web envía HSTS en producción
(`max-age=31536000; includeSubDomains`).

> **Aviso: el presupuesto muestra datos de prueba.** El despliegue arranca con `BUDGET_ALLOW_SYNTHETIC=true` porque el
> tarifario (`data/budget/tariff.v1.json`) y el catálogo de municipios del repositorio son **ficticios**: los importes
> **no son reales**. La pantalla del presupuesto lo indica con «Datos de prueba: los importes NO son reales.». Para pasar
> a datos reales, sustituye ambos ficheros (`"synthetic": false`) y quita la variable.

**Limitaciones conocidas y aceptadas** (detalle en la spec 05b, D-13 y D-20):

- **La IP del cliente puede falsearse llamando directamente a la API pública.** Los límites por IP (login, registro,
  refresh, análisis y escrituras) no son una barrera frente a un atacante deliberado. Siguen protegiendo las cuotas por
  usuario y el tope global de coste, los límites por usuario tras autenticar y el coste de Argon2id. **El bloqueo de
  login no es por cuenta**: se cuenta por (email, IP) y por IP, no hay un contador solo por cuenta. Mejora opcional: API
  privada con ID token de Cloud Run.
- **La aplicación se conecta a Supabase con el usuario del pooler (`postgres.<ref>`)**, que tiene `BYPASSRLS`: RLS está
  activo en todo el esquema `moveeasy` y protege frente a la API de datos de Supabase, pero **no protege frente a un
  fallo de la aplicación**. Los roles `moveeasy_app` y `moveeasy_migrator` de la spec 05 quedan aplazados.
- **El rate limiting vive en memoria de cada instancia:** con `max-instances=2` el límite efectivo puede duplicarse.

## Tests y calidad
```bash
make test       # pytest + cobertura (en el contenedor dev); incluye tests de arquitectura
make lint       # ruff, ruff format --check, lint-imports y mypy
pip-audit -r requirements.txt
pytest -m external --no-cov   # opcional: llama a Gemini de verdad (necesita GEMINI_API_KEY)
```
(Sin Docker: `pytest`, `ruff check . && ruff format --check .`, `PYTHONPATH=src lint-imports` y `mypy`.)
Los tests de integración usan **Postgres real** (no SQLite): crean y borran su propia base `moveeasy_test` en el
servidor de `TEST_DATABASE_URL`, que `make test` fija siempre (en el CI es obligatoria; en local, sin ella, esos
tests se saltan). Los tests nunca llaman a la API real de Gemini: el test marcado `external` está excluido por defecto. Fijan
`APP_ENV=dev` ellos mismos, no leen ningún `.env*` y se niegan a ejecutarse con `APP_ENV=pro` heredado.
El CI (GitHub Actions) ejecuta lint, tests, `pip-audit` y un job `docker` que construye ambos stages, valida
el compose, escanea la imagen de producción con **Trivy** (bloquea en CRITICAL/HIGH con parche disponible; las
excepciones, solo en `.trivyignore` y justificadas) y hace un *smoke test* de la imagen. No despliega.

**Frontend:** `make web-lint` y `make web-test` (también en el job `web` del CI: ESLint, `tsc`, Vitest con cobertura, `next build`,
`npm audit`, `docker build` de la imagen web, Trivy y `scripts/web_smoke.sh`); Playwright con `make e2e`.

**Clean Architecture como check:** `lint-imports` impide que `domain` y `application` importen `fastapi`,
`sqlalchemy`, `asyncpg`, `reportlab`, el SDK de Gemini u otras librerías de infraestructura, y que `infrastructure`
importe `interfaces`.

**Puerta de la Fase B:** no se despliega a Cloud Run hasta que la autenticación y el rate limiting cubran
los endpoints de análisis (RN-15 de `specs/deployment.md`): llaman a Gemini con tu API key, y un despliegue
público sin auth ni rate limiting dejaría que cualquiera gaste tu cuota o tu dinero. En local no hay problema.

**Riesgo R-01 (specs 01 y 02) cerrado por la spec 03:** `/api/v1/rooms/analyze` y `/api/v1/packing/estimate`
exigen autenticación, con límites por IP y por usuario y cuota diaria de análisis. Sigue pendiente de la Fase B
fijar `TRUSTED_PROXY_HOPS` y un máximo de instancias bajo (los límites son en memoria por instancia). Las etiquetas de habitación son texto del usuario y se devuelven tal cual: quien las pinte
(frontend, PDF) debe escaparlas.

## Estructura
```
src/moveeasy/
  domain/          # reglas de negocio puras (incluye labels.py: contenido de las etiquetas, spec 08)
  application/     # casos de uso y puertos
  infrastructure/  # adaptadores (config, logging, catálogo y reglas JSON, Pillow, Gemini, Postgres,
                   #  persistence/ SQLAlchemy + Alembic, security/ Argon2 y JWT, pdf/ ReportLab)
  interfaces/api/  # FastAPI: routers, schemas, errores, guardia de tamaño, rate limit y auth
  interfaces/cli/  # seed_demo (usuarios y mudanzas de ejemplo, solo dev) y set_quota
  main.py          # construye la app; los adaptadores los elige interfaces/api/composition.py
data/              # catálogo de volúmenes, reglas de embalaje y planner/ (catálogo de tareas) versionados
specs/             # especificaciones SDD
scripts/           # docker_smoke.sh (smoke de la imagen runtime, usado por el CI)
Dockerfile         # stages dev y runtime
docker-compose.yml # perfiles dev y pro
Makefile           # make dev | pro | seed-demo | down | logs | test | lint | clean
tests/unit, tests/integration, tests/architecture
frontend/          # Next.js (src/app, src/features: auth, analysis, moves, rooms, navigation…), src/lib, e2e/ (Playwright), Dockerfile
docs/              # pruebas-manuales.md y ejemplos/ (imágenes de prueba)
```
