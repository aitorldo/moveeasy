# Despliegue en GCP (Fase B): inventario de configuración

> **Estado:** fase 1 de la spec [05b v0.2](../specs/05b-despliegue-gcp-fase-b.md) (decisiones D-13 a D-24 aplicadas). Este documento contiene solo el **inventario de variables**. La arquitectura, las URLs reales, el rollback y el runbook se añaden tras el primer despliegue. La revisión técnica (contradicciones entre specs, pool, Dockerfile, memoria) está en [despliegue-gcp-revision-fase1.md](despliegue-gcp-revision-fase1.md).
>
> Los nombres salen de `src/moveeasy/infrastructure/config/settings.py` (backend) y de `process.env` en `frontend/` (frontend). El nombre de la variable es el campo en mayúsculas. Ninguna variable lleva valores reales en este documento.

## Variables de los comandos de este documento

Los comandos usan variables de shell en lugar de valores reales (el repositorio es público). Expórtalas una sola vez en tu terminal, con los valores de tu proyecto:

```bash
export PROJECT_ID=<tu-proyecto-de-gcp>
export REGION=<región-de-cloud-run>          # p. ej. la de tu elección en europe-*
export API_SERVICE=<servicio-api>            # servicio de Cloud Run de la API
export WEB_SERVICE=<servicio-frontend>       # servicio de Cloud Run del frontend
export MIGRATE_JOB=<job-de-migracion>        # Job de Cloud Run que aplica las migraciones
export AR_REPO=<repositorio-de-artifact-registry>
export SA_RUNTIME=<cuenta-de-servicio-de-la-api>@$PROJECT_ID.iam.gserviceaccount.com
export SA_WEB=<cuenta-de-servicio-del-frontend>@$PROJECT_ID.iam.gserviceaccount.com
export SA_DEPLOY=<cuenta-de-servicio-de-despliegue>@$PROJECT_ID.iam.gserviceaccount.com
```

Las URLs de los servicios no se guardan: se obtienen cuando hacen falta con `gcloud run services describe "$API_SERVICE" --region="$REGION" --project="$PROJECT_ID" --format='value(status.url)'`.

## Cómo leer las tablas

- **Clase:** `SECRETO` (Secret Manager, `--set-secrets`), `VAR` (variable no secreta, `--set-env-vars`), `BUILD` (argumento de build del frontend; viaja en el JavaScript público, así que nunca es un secreto).
- **Pro:** `obligatoria` (la app no arranca sin ella), `fijar` (tiene valor por defecto, pero en la nube hay que fijarla expresamente) u `opcional` (el valor por defecto es válido).

## 1. Servicio `$API_SERVICE` (backend)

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
| `ALLOWED_ORIGINS` | obligatoria | 00, 05b RN-13 | — | URL pública de la web (`https://<frontend>.run.app`, la de `gcloud run services describe`), separadas por comas. Sin `*`, sin ruta. **En pro solo `https://`** (salvo `localhost`, `127.0.0.1`, `[::1]`): si no, la API no arranca. |
| `ANALYSIS_DAILY_QUOTA_PER_USER` | obligatoria | 03b | dev: 20 | Cuota diaria de análisis por usuario sin override. `0` = modo emergencia. **Pro: 5** (§1.5). |
| `ANALYSIS_GLOBAL_DAILY_CAP` | obligatoria | 03b | dev: 10000 | Tope global diario de análisis. **Pro: 40** (§1.5). |
| `ASSISTANT_GLOBAL_DAILY_CAP` | obligatoria | 07a (RN-18/RN-20) | dev: 200 | Tope global diario de mensajes del chat. Era la que faltaba en la lista de la 05b v0.1; sin ella la API no arranca. **Pro: 100** (§1.5). |
| `TRUSTED_PROXY_HOPS` | fijar | 01, 03 (RN-10), 05b RN-07 | 0 | Saltos de proxy de confianza para el rate limiter. **No es 1 en la nube**: valor **3** (navegador → GFE → web → GFE → API), **calibrado el 2026-11-02** (ver §6.1). Limitación aceptada: ver §5. |
| `REGISTRATION_MODE` | fijar | 03c | `closed` | **Pro: `closed`** al inicio. Fail-closed si falta; un valor inválido impide arrancar. |
| `DB_POOL_SIZE` | fijar | 07a §8.1, 05b D-15 | 3 | **Pro: 2.** |
| `DB_MAX_OVERFLOW` | fijar | 07a §8.1, 05b D-15 | 2 | **Pro: 1.** Con 2 + 1 por instancia y hasta 4 instancias solapadas: 4 × 3 + 3 de reserva = 15. |
| `APP_VERSION` | fijar | 00 | `0.1.0` | Se fija al SHA corto desplegado (aparece en la salud y los logs). |
| `BUDGET_ALLOW_SYNTHETIC` | fijar | 11, 05b D-17 | `false` | **Pro: `true`.** El tarifario y el catálogo de municipios del repo son **ficticios** (`synthetic: true`); con `false` el presupuesto quedaría no disponible. Con `true` la pantalla avisa «Datos de prueba: los importes NO son reales.» y el README lo advierte. Quitar al aportar datos reales. |
| `CAPTCHA_PROVIDER` | opcional | 03c | `disabled` | `turnstile` solo al abrir el registro. |
| `CAPTCHA_SITE_KEY` | si turnstile | 03c | — | Pública (se sirve en `/config/public`). No es un secreto. |
| `CAPTCHA_ALLOWED_HOSTNAMES` | si turnstile | 03c | vacío | Hostname de la web (sin esquema ni puerto). Vacío = sin comprobación. |
| `LOG_LEVEL` | opcional | 00 | pro: `INFO` | |

### 1.2 bis Valores propuestos de cuota en pro (D-21, a calibrar)

| Variable | Valor | Por qué |
|---|---|---|
| `ANALYSIS_DAILY_QUOTA_PER_USER` | 5 | Basta para evaluar el flujo (foto → propuesta) varias veces al día. |
| `ANALYSIS_GLOBAL_DAILY_CAP` | 40 | Cubre unos 8 usuarios sin override agotando la cuota. |
| `ASSISTANT_GLOBAL_DAILY_CAP` | **100** | Con `ASSISTANT_DAILY_MESSAGE_QUOTA=30` por usuario, cubre ~3 usuarios saturando la cuota o ~10 usos normales al día. Cada mensaje hace como mucho `ASSISTANT_AGENT_MAX_STEPS=4` llamadas al modelo de ≤ 800 tokens de salida (≤ 400 llamadas/día en el peor caso). |

La cuenta del TFM y la de demostración llevan un *override* propio y **no consumen** el tope global. No he consultado los precios por token de Gemini: antes de abrir el registro hay que calcular el peor caso diario con el coste real medido en pruebas (spec 03b RN-12) y comprobar que cabe en la alerta de presupuesto. Interruptor de emergencia: poner las tres variables a `0` (spec 05b RN-15).

### 1.3 Variables con valor por defecto válido en pro (ajustes finos)

| Grupo | Variables (por defecto) | Spec |
|---|---|---|
| Gemini | `GEMINI_VISION_MODEL` (por defecto `gemini-2.5-flash`, que Google ya no sirve a cuentas nuevas: en pro se fija `gemini-3.5-flash-lite`), `GEMINI_THINKING_LEVEL` (vacío) | 01 |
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
| `$MIGRATE_JOB` | `python -m moveeasy.infrastructure.persistence.migrate` | `DATABASE_URL` (o `MIGRATION_DATABASE_URL`) — nada más |
| Ingesta del conocimiento del chat | `python -m moveeasy.interfaces.cli.ingest_knowledge` | `APP_ENV=pro`, `DATABASE_URL`, `GEMINI_API_KEY`, `ASSISTANT_EMBEDDING_MODEL`, `ASSISTANT_EMBEDDING_DIM` |
| Alta de usuarios | `python -m moveeasy.interfaces.cli.create_user` | `DATABASE_URL`, `ARGON2_*` |

La 05b prevé ingesta y altas **desde el local** (`make ingest-supabase`, `make create-user-pro`/perfil `supabase-create-user`), no como Jobs. Solo `$MIGRATE_JOB` se crea en la nube.

## 2. Servicio `$WEB_SERVICE` (frontend)

Sin secretos: la SA de este servicio no necesita acceso a Secret Manager.

### 2.1 Variables de ejecución (no secretas)

| Variable | Pro | Spec | Por defecto | Notas |
|---|---|---|---|---|
| `API_INTERNAL_URL` | **obligatoria** | 04 (RN-8) | `http://localhost:8000` | URL base **fija** de la API (la que devuelve `gcloud run services describe "$API_SERVICE" … --format='value(status.url)'`). Se lee **en cada petición, en runtime**, no en el build. Si falta, el proxy apunta a `localhost` y responde con errores sin avisar. |
| `WEB_TRUSTED_PROXY_HOPS` | fijar | 04 (RN-9), 05b RN-07 | 0 | Proxies de confianza delante de Next (en Cloud Run, el Google Front End). **Pro: 1** (calibrado el 2026-11-02 junto con `TRUSTED_PROXY_HOPS`, ver §6.1). |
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

> **Resuelto en la 05b v0.2 (D-08):** la URL de la API es una variable de **ejecución** (`API_INTERNAL_URL`). Lo comprueba un test de arquitectura y `scripts/web_smoke.sh` (la misma imagen, arrancada con dos APIs de prueba distintas, habla con cada una).

## 3. Variables de GitHub (no secretas) para el pipeline

Definidas en la 05b §5: `GCP_PROJECT_ID`, `GCP_REGION`, `GCP_WIF_PROVIDER`, `GCP_DEPLOY_SA` y, opcional, `GCP_MAPS_EMBED_KEY` (clave pública de Maps Embed que el workflow pasa como `build-arg` solo a la imagen del frontend, 05b D-28). `API_URL` se obtiene con `gcloud run services describe` y deja de ser necesaria como variable de GitHub (ajuste pedido en la fase 2). El workflow solo se ejecuta si `vars.GCP_WIF_PROVIDER` está definida.

## 4. Secretos de Secret Manager: lista propuesta

| Secreto | Variable que alimenta | Consumidores | Cuándo |
|---|---|---|---|
| `database-url` | `DATABASE_URL` | `$API_SERVICE`, `$MIGRATE_JOB` | siempre |
| `gemini-api-key` | `GEMINI_API_KEY` | `$API_SERVICE` | siempre |
| `jwt-secret` | `JWT_SECRET` | `$API_SERVICE` | siempre |
| `captcha-secret-key` | `CAPTCHA_SECRET_KEY` | `$API_SERVICE` | solo al abrir el registro con Turnstile |

Los nombres de la 05b (`gemini-api-key`, `database-url`, `jwt-secret`, `captcha-secret`) coinciden salvo `captcha-secret` → `captcha-secret-key` (se alinea con la variable). Se aplica [B].

## 5. Recursos de Cloud Run

| Servicio | SA | CPU | Memoria | Concurrencia | Timeout | Instancias |
|---|---|---|---|---|---|---|
| `$API_SERVICE` | `$SA_RUNTIME` | 1 | **2 GiB** | **4** | 300 s | mín. 0 (1 en demo), **máx. 2** |
| `$WEB_SERVICE` | `$SA_WEB` (sin roles) | 1 | 512 MiB | por defecto | por defecto | mín. 0 (1 en demo), máx. 2 |
| Job `$MIGRATE_JOB` | `$SA_RUNTIME` (solo se monta `DATABASE_URL`) | 1 | 512 MiB | n/a | corto | n/a |

Por qué 2 GiB: medido en local, una foto de 40 Mpx (el máximo de `MAX_IMAGE_PIXELS`, que **no se modifica**) lleva la API a ~870 MiB (207 MiB de base + ~670 MiB de pico del sanitizador); dos a la vez no caben en 1 GiB. El PDF de 200 etiquetas añade ~3 MiB y no necesita paquetes del sistema (las fuentes vienen dentro de `reportlab`).

## 6. Limitaciones aceptadas y documentadas

1. **IP del cliente (spec 05b D-13, RN-07, CA-15).** La API es pública. Un cliente que la llame directamente puede falsear su IP con `X-Forwarded-For`: los límites **por IP** (login por IP y por (email, IP), registro, refresh, análisis y escrituras) no son una barrera frente a un atacante deliberado. Siguen siendo efectivos: las cuotas por usuario y el tope global (03b), los límites por usuario tras autenticar, el coste de Argon2id y la política de contraseña.
   - **Calibración (2026-11-02, CA-15).** Un intento de login fallido con email inventado y `X-Forwarded-For` falso, leyendo `security_event ip=` en Cloud Logging: **por la web** (`X-Forwarded-For: 1.2.3.4, 5.6.7.8`) la API registró la IP real del cliente, así que `WEB_TRUSTED_PROXY_HOPS=1` y `TRUSTED_PROXY_HOPS=3` son correctos; **directo a la API** (`X-Forwarded-For: 1.1.1.1, 2.2.2.2`) registró `1.1.1.1`, es decir, la IP se puede falsear (limitación aceptada de arriba).
   - **El bloqueo de login no es por cuenta.** Se cuenta por `hash(email)|IP` y por `IP` (`routers/auth.py`, spec 03 RN-9). No existe un contador solo por email: con IPs rotadas se pueden probar contraseñas contra una cuenta sin que se bloquee, y cada intento fuerza un cálculo Argon2id.
   - **Mejora opcional A:** API privada (`roles/run.invoker` solo para `$SA_WEB`) con ID token en `X-Serverless-Authorization`. Eliminaría el acceso directo.
   - **Mejora de bajo coste, sin decidir:** un tope de fallos por cuenta (independiente de la IP). Requiere enmendar la spec 03 RN-9 y permitiría a un atacante bloquear la cuenta de un tercero; por eso no se incluye sin tu decisión.
2. **Usuario de BD (D-20).** La app se conecta con el usuario del pooler (`postgres.<ref>`), que tiene `BYPASSRLS`. RLS está activo (migración 0004) y protege frente a la API de datos de Supabase (`anon`/`authenticated`), pero **no frente a un fallo de la aplicación** (una inyección SQL vería todos los datos). Los roles `moveeasy_app` y `moveeasy_migrator` de la spec 05 quedan aplazados.
3. **Rate limiting en memoria por instancia:** con `max-instances=2`, el límite efectivo puede duplicarse.
4. **Presupuesto con datos de prueba (D-17).** Ver `BUDGET_ALLOW_SYNTHETIC`.

## 7. Pipeline y scripts (fase 2)

| Pieza | Para qué |
|---|---|
| `.github/workflows/deploy.yml` | Push a `main` → CI completo (`workflow_call`) → `build` (API y web en paralelo, etiqueta = SHA corto, `environment: production`) → `deploy` (`environment: production`, concurrencia `deploy-production`). Solo corre si existe `vars.GCP_WIF_PROVIDER`. Autenticación por Workload Identity Federation; acciones fijadas por SHA. |
| `scripts/gcp/deploy.sh` | El flujo de RN-03, compartido por el workflow y `make gcp-deploy`. |
| `scripts/gcp/smoke.sh` | Smoke no destructivo (RN-04). `api\|web <url> [--quick]`. |
| `scripts/gcp/rollback.sh` | `$API_SERVICE\|$WEB_SERVICE [revisión] [--yes]`: 100 % del tráfico a la revisión anterior y tiempo empleado (RN-08). |
| `scripts/gcp/first-deploy.sh` | Primer despliegue, idempotente: imprime cada comando `gcloud`, pide confirmación antes de los que modifican algo y crea los servicios con `--allow-unauthenticated`. |
| `make gcp-deploy` | Fallback manual (agotados los minutos de Actions): `PROJECT_ID=… GCP_REGION=… make gcp-deploy`. Exige `git status` limpio, ejecuta `make lint` y `make test`, etiqueta con el SHA corto y obtiene la URL de la API con `gcloud run services describe`. No lee ninguna variable de GitHub. |

Variables de GitHub que usa el workflow: `GCP_PROJECT_ID`, `GCP_REGION`, `GCP_WIF_PROVIDER`, `GCP_DEPLOY_SA` y `GCP_MAPS_EMBED_KEY` (opcional). Los scripts no las leen (`make gcp-deploy` toma la clave de Maps de la variable de entorno `NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY`): el workflow las convierte en `PROJECT_ID` y `REGION`.

**Rollback:** `bash scripts/gcp/rollback.sh $API_SERVICE` (o `$WEB_SERVICE`). Una migración no se deshace; las migraciones deben ser siempre compatibles hacia atrás (expandir/contraer).

## 8. Cambios manuales de configuración en Cloud Run

`deploy.sh` solo toca `APP_VERSION` y `ALLOWED_ORIGINS` (`--update-env-vars`): el resto de variables que cambies a mano se conserva en los despliegues siguientes. Pero el pipeline promueve con `update-traffic --to-tags`, lo que **fija el tráfico a una revisión concreta**. Un `gcloud run services update` crea una revisión nueva que queda con el 0 % del tráfico hasta que se mueve:

```bash
gcloud run services update $API_SERVICE --region="$REGION" --project="$PROJECT_ID" \
  --update-env-vars CLAVE=valor
gcloud run revisions list --service=$API_SERVICE --region="$REGION" --project="$PROJECT_ID" --limit=2
gcloud run services update-traffic $API_SERVICE --region="$REGION" --project="$PROJECT_ID" \
  --to-revisions=<revisión-nueva>=100
```

**Modelo de visión en pro (2026-11-02):** el análisis de fotos devolvía 503 porque el valor por defecto `gemini-2.5-flash` ya no lo sirve Google a cuentas nuevas (`vision_error ... code=http_404` en los logs). Se fijó a mano `GEMINI_VISION_MODEL=gemini-3.5-flash-lite` con los comandos de arriba. Pendiente para un despliegue de código: añadirlo a `api_baseline_env` de `scripts/gcp/lib.sh`, para que un primer despliegue desde cero lo incluya (no se hizo para no lanzar un despliegue ahora).
