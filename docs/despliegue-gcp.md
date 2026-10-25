# Despliegue en GCP (Fase B): inventario de configuración

> **Estado:** fase 1 de la spec [05b](../specs/05b-despliegue-gcp-fase-b.md). Este documento contiene solo el **inventario de variables**. La arquitectura, las URLs reales, el rollback y el runbook se añaden tras el primer despliegue. La revisión técnica (contradicciones entre specs, pool, Dockerfile, memoria) está en [despliegue-gcp-revision-fase1.md](despliegue-gcp-revision-fase1.md).
>
> Los nombres salen de `src/moveeasy/infrastructure/config/settings.py` (backend) y de `process.env` en `frontend/` (frontend). El nombre de la variable es el campo en mayúsculas. Ninguna variable lleva valores reales en este documento.

## Cómo leer las tablas

- **Clase:** `SECRETO` (Secret Manager, `--set-secrets`), `VAR` (variable no secreta, `--set-env-vars`), `BUILD` (argumento de build del frontend; viaja en el JavaScript público, así que nunca es un secreto).
- **Pro:** `obligatoria` (la app no arranca sin ella), `fijar` (tiene valor por defecto, pero en la nube hay que fijarla expresamente) u `opcional` (el valor por defecto es válido).

## 1. Servicio `moveeasy-api` (backend)

### 1.1 Secretos (Secret Manager)

| Variable | Pro | Spec | Por defecto | Notas |
|---|---|---|---|---|
| `DATABASE_URL` | obligatoria | 05a | — | Cadena del **session pooler** de Supabase (puerto 5432, `?sslmode=require`, contraseña codificada en URL). TLS exigido por la app fuera de `localhost`. |
| `MIGRATION_DATABASE_URL` | opcional | 05a | usa `DATABASE_URL` | Con el session pooler basta `DATABASE_URL`; la app **rechaza el puerto 6543** (pooler de transacción) en migraciones. Solo la ve el Job de migración si se define. |
| `GEMINI_API_KEY` | obligatoria | 01, 05a | — | Clave de AI Studio. También la usa la ingesta (`ingest_knowledge`). |
| `JWT_SECRET` | obligatoria | 03 | — | Mínimo 32 bytes. Rotarla cierra todas las sesiones. |
| `CAPTCHA_SECRET_KEY` | solo si `CAPTCHA_PROVIDER=turnstile` | 03c | — | **No hace falta con el registro cerrado.** Con `REGISTRATION_MODE=open` en pro, Turnstile es obligatorio. |

### 1.2 Variables no secretas obligatorias o a fijar en pro

| Variable | Pro | Spec | Por defecto | Notas |
|---|---|---|---|---|
| `APP_ENV` | obligatoria | 00, 05a | — (sin valor por defecto) | `pro`. En pro `/docs`, `/redoc` y `/openapi.json` no existen. |
| `ALLOWED_ORIGINS` | obligatoria | 00 | — | URL pública de la web (`https://…run.app`), separadas por comas. Sin `*`, sin ruta. |
| `ANALYSIS_DAILY_QUOTA_PER_USER` | obligatoria | 03b | dev: 20 | Cuota diaria de análisis por usuario sin override. `0` = modo emergencia. |
| `ANALYSIS_GLOBAL_DAILY_CAP` | obligatoria | 03b | dev: 10000 | Tope global diario de análisis. |
| `ASSISTANT_GLOBAL_DAILY_CAP` | obligatoria | 07a (RN-18/RN-20) | dev: 200 | Tope global diario de mensajes del chat. **Falta en la lista de variables de la 05b §5** y sin ella la API no arranca. |
| `TRUSTED_PROXY_HOPS` | fijar | 01, 03 (RN-10), 04 | 0 | Saltos de proxy de confianza para el rate limiter. **No es 1 en la nube**: ver revisión §4. Valor a calibrar empíricamente. |
| `REGISTRATION_MODE` | fijar | 03c | `closed` | `closed` / `open` / otros. Fail-closed si falta; un valor inválido impide arrancar. |
| `DB_POOL_SIZE` | fijar | 07a §8.1 | 3 | Ver revisión §3 (propuesta: 2). |
| `DB_MAX_OVERFLOW` | fijar | 07a §8.1 | 2 | Ver revisión §3 (propuesta: 1). |
| `APP_VERSION` | fijar | 00 | `0.1.0` | Conviene fijarla al SHA corto desplegado (aparece en la salud y los logs). |
| `BUDGET_ALLOW_SYNTHETIC` | fijar | 11 | `false` | El tarifario y el catálogo de municipios del repo son **ficticios** (`synthetic: true`). Con `false` el presupuesto queda no disponible en pro. Decisión pendiente [A] (revisión §2). |
| `CAPTCHA_PROVIDER` | opcional | 03c | `disabled` | `turnstile` solo al abrir el registro. |
| `CAPTCHA_SITE_KEY` | si turnstile | 03c | — | Pública (se sirve en `/config/public`). No es un secreto. |
| `CAPTCHA_ALLOWED_HOSTNAMES` | si turnstile | 03c | vacío | Hostname de la web (sin esquema ni puerto). Vacío = sin comprobación. |
| `LOG_LEVEL` | opcional | 00 | pro: `INFO` | |

### 1.3 Variables con valor por defecto válido en pro (ajustes finos)

| Grupo | Variables (por defecto) | Spec |
|---|---|---|
| Gemini | `GEMINI_VISION_MODEL` (`gemini-2.5-flash`), `GEMINI_THINKING_LEVEL` (vacío) | 01 |
| Análisis de fotos | `RATE_LIMIT_ANALYZE` (`10/minute`), `RATE_LIMIT_ANALYZE_USER` (`20/minute`), `MAX_BODY_BYTES` (11 MiB) | 01, 03b |
| Plan de cajas | `RATE_LIMIT_PACKING` (`30/minute`), `MAX_BODY_BYTES_PACKING` (256 KiB) | 02 |
| Autenticación | `JWT_ISSUER` (`moveeasy`), `JWT_AUDIENCE` (`moveeasy-api`), `ACCESS_TOKEN_TTL_MINUTES` (15), `REFRESH_TOKEN_TTL_DAYS` (7), `RATE_LIMIT_LOGIN` (`5/15 minutes`), `RATE_LIMIT_LOGIN_IP` (`30/15 minutes`), `RATE_LIMIT_REGISTER` (`5/hour`), `RATE_LIMIT_REFRESH` (`30/minute`), `MAX_BODY_BYTES_AUTH` (16 KiB), `REFRESH_COOKIE_PATH` (`/api/v1/auth`) | 03 |
| Argon2id | `ARGON2_TIME_COST` (3), `ARGON2_MEMORY_COST_KIB` (65536), `ARGON2_PARALLELISM` (4) | 03 |
| Captcha | `CAPTCHA_TIMEOUT_SECONDS` (3) | 03c |
| Presupuesto | `BUDGET_TARIFF_PATH`, `MUNICIPALITIES_PATH` (rutas por defecto en `data/`), `TARIFF_MAX_AGE_DAYS` (180), `RATE_LIMIT_BUDGET` (`20/minute`), `RATE_LIMIT_MUNICIPALITIES` (`120/minute`) | 11 |
| Inventario | `MAX_MOVES_PER_USER` (5), `MAX_ROOMS_PER_MOVE` (30), `MAX_ITEMS_PER_ROOM` (300), `MAX_PLAN_BOXES` (5000), `MAX_OBJECT_VOLUME_M3` (25), `UNCATALOGED_VOLUME_MIN_M3` (0.01), `UNCATALOGED_VOLUME_MAX_M3` (3.00), `RATE_LIMIT_WRITE_USER` (`60/minute`), `RATE_LIMIT_WRITE_IP` (`120/minute`), `MAX_BODY_BYTES_INVENTORY` (256 KiB) | 06 |
| Etiquetas PDF | `MAX_BOXES_PER_PDF` (200), `LABEL_RENDER_TIMEOUT_S` (15), `MAX_LABEL_PDF_BYTES` (10 MiB), `RATE_LIMIT_BOX_LABELS` (`10/minute`) | 08 |
| Planificador | `PLANNER_TIMEZONE` (`Europe/Madrid`), `MAX_PLANNER_CUSTOM_ITEMS` (100), `MAX_PLANNER_ITEMS` (300), `RATE_LIMIT_PLANNER_WRITE` (`60/minute`), `RATE_LIMIT_PLANNER_REGENERATE` (`6/minute`) | 09 |
| Asistente | `ASSISTANT_ENABLED` (`true`), `ASSISTANT_MAX_MESSAGE_CHARS` (1000), `ASSISTANT_MAX_HISTORY_MESSAGES` (20), `ASSISTANT_MAX_OUTPUT_TOKENS` (800), `ASSISTANT_REQUEST_TIMEOUT_S` (30), `ASSISTANT_RATE_LIMIT_PER_MINUTE` (10), `ASSISTANT_DAILY_MESSAGE_QUOTA` (30), `ASSISTANT_RETRIEVAL_TOP_K` (5), `ASSISTANT_MIN_SIMILARITY` (0.55), `ASSISTANT_SEARCH_TIMEOUT_S` (5), `ASSISTANT_LLM_MODEL` (`gemini-3.5-flash-lite`), `ASSISTANT_EMBEDDING_MODEL` (`gemini-embedding-001`), `ASSISTANT_EMBEDDING_DIM` (768) | 07a |
| Herramientas del asistente | `ASSISTANT_AGENT_MAX_STEPS` (4), `ASSISTANT_AGENT_MAX_TOOL_CALLS` (6), `ASSISTANT_TOOL_TIMEOUT_S` (5), `ASSISTANT_TOOL_MAX_ITEMS` (50), `ASSISTANT_TOOL_MAX_RESULT_CHARS` (6000) | 07b, 07c |

Variables del **entorno de ejecución de Cloud Run** que la app lee o necesita: `PORT` (la inyecta Cloud Run; el `CMD` usa `${PORT:-8080}`).

### 1.4 Jobs de Cloud Run

Cada Job recibe solo lo que necesita (las clases de configuración mínimas del código lo garantizan):

| Job | Comando | Variables |
|---|---|---|
| `moveeasy-migrate` | `python -m moveeasy.infrastructure.persistence.migrate` | `DATABASE_URL` (o `MIGRATION_DATABASE_URL`) — nada más |
| Ingesta del conocimiento del chat | `python -m moveeasy.interfaces.cli.ingest_knowledge` | `APP_ENV=pro`, `DATABASE_URL`, `GEMINI_API_KEY`, `ASSISTANT_EMBEDDING_MODEL`, `ASSISTANT_EMBEDDING_DIM` |
| Alta de usuarios | `python -m moveeasy.interfaces.cli.create_user` | `DATABASE_URL`, `ARGON2_*` |

La 05b prevé ingesta y altas **desde el local** (`make ingest-supabase`, `make create-user-pro`/perfil `supabase-create-user`), no como Jobs. Solo `moveeasy-migrate` se crea en la nube.

## 2. Servicio `moveeasy-web` (frontend)

Sin secretos: la SA de este servicio no necesita acceso a Secret Manager.

### 2.1 Variables de ejecución (no secretas)

| Variable | Pro | Spec | Por defecto | Notas |
|---|---|---|---|---|
| `API_INTERNAL_URL` | **obligatoria** | 04 (RN-8) | `http://localhost:8000` | URL base **fija** de la API (`https://moveeasy-api-…run.app`). Se lee **en cada petición, en runtime**, no en el build. Si falta, el proxy apunta a `localhost` y responde con errores sin avisar. |
| `WEB_TRUSTED_PROXY_HOPS` | fijar | 04 (RN-9) | 0 | Proxies de confianza delante de Next (en Cloud Run, el Google Front End). Ver revisión §4. |
| `PROXY_TIMEOUT_MS` | opcional | 04 | 120000 | Mayor que el timeout del proveedor de visión. Revisar frente al SSE del chat (revisión §6). |
| `PORT` | la inyecta Cloud Run | 04 | 3001 (imagen) | Cloud Run sobrescribe el valor. |
| `HOSTNAME` | en la imagen | 04 | `0.0.0.0` | |
| `NODE_OPTIONS` | en la imagen | 04 | `--require /app/server-hooks/client-ip.cjs` | Precarga el hook que copia la IP del socket a `x-real-client-ip`. No tocar. |
| `NODE_ENV`, `NEXT_TELEMETRY_DISABLED` | en la imagen | 04 | `production`, `1` | |

### 2.2 Argumentos de build (`BUILD`, públicos)

| Argumento | Pro | Spec | Por defecto | Notas |
|---|---|---|---|---|
| `NEXT_PUBLIC_ENABLE_DIAGNOSTICS` | debe ir **vacío** | 04 (RN-10/11) | vacío | Con `"true"` aparecen `/diagnostics` y `/health/*`. Nunca en la imagen de producción. |
| `NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY` | opcional | 11b | vacío | Clave pública restringida por referrer; sin ella solo hay enlace a Google Maps. |

`NEXT_PUBLIC_PHOTO_TARGET_LONG_SIDE_PX` y `NEXT_PUBLIC_PHOTO_JPEG_QUALITY` (spec 10, calibración) **no** son argumentos de la imagen de producción: en pro valen siempre 1600 px y 0,8. `WEB_ALLOWED_DEV_ORIGINS` es solo de dev.

> **Discrepancia con la 05b:** la 05b §5 y D-08 dicen que la URL de la API entra al frontend como `build-arg`. En el código la URL es una variable de **ejecución** (`API_INTERNAL_URL`) y no hay ningún `ARG` para ella. Detalle en la revisión §2.

## 3. Variables de GitHub (no secretas) para el pipeline

Definidas en la 05b §5: `GCP_PROJECT_ID`, `GCP_REGION`, `GCP_WIF_PROVIDER`, `GCP_DEPLOY_SA`. `API_URL` se obtiene con `gcloud run services describe` y deja de ser necesaria como variable de GitHub (ajuste pedido en la fase 2). El workflow solo se ejecuta si `vars.GCP_WIF_PROVIDER` está definida.

## 4. Secretos de Secret Manager: lista propuesta

| Secreto | Variable que alimenta | Consumidores | Cuándo |
|---|---|---|---|
| `database-url` | `DATABASE_URL` | `moveeasy-api`, `moveeasy-migrate` | siempre |
| `gemini-api-key` | `GEMINI_API_KEY` | `moveeasy-api` | siempre |
| `jwt-secret` | `JWT_SECRET` | `moveeasy-api` | siempre |
| `captcha-secret-key` | `CAPTCHA_SECRET_KEY` | `moveeasy-api` | solo al abrir el registro con Turnstile |

Los nombres de la 05b (`gemini-api-key`, `database-url`, `jwt-secret`, `captcha-secret`) coinciden salvo `captcha-secret` → `captcha-secret-key` (se alinea con la variable). Se aplica [B].
