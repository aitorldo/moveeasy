# Spec deployment — Entornos y despliegue (dev / pro)

- **ID:** deployment
- **Versión:** 0.5 (v0.4 + puerta de la Fase B y riesgos abiertos)
- **Estado:** Borrador listo para implementar la Fase A
- **Depende de:** 00-platform, 01-room-analysis (v1.1), 02-box-calculation
- **Relacionada con:** requisitos 4 (seguridad), 6 (CI/CD), 7 (README)

## 1. Objetivo

Poder ejecutar MoveEasy con **una sola imagen Docker** en dos modos, controlados por un `Makefile`:

- **dev**: iteración rápida en local, sin costes ni dependencias de red.
- **pro**: configuración de producción, ejecutable en local (paridad) y desplegable a GCP (Cloud Run).

Principio: **un artefacto, dos configuraciones**. Solo cambian variables de entorno y adaptadores inyectados; nunca el código de `domain` ni `application`.

## 2. Alcance

**Incluye:** Dockerfile, docker-compose, Makefile, variables de entorno, selección de adaptadores por entorno, pipeline de despliegue.
**Excluye:** Kubernetes/GKE, Terraform completo, emuladores de servicios GCP, almacenamiento de fotos (se descartan tras el análisis, spec 01).

### 2.1 Fases

- **Fase A — entorno local:** Dockerfile multi-stage, docker-compose, Makefile (`help`, `dev`, `pro`, `down`, `logs`, `test`, `lint`), `Settings` por entorno, composition root, `/health/live` y `/health/ready`, y un job `docker` en el CI (build de ambos stages, validación del compose, **Trivy** sobre la imagen runtime y smoke). Sin despliegue.
- **Fase B — despliegue a Cloud Run (tras la spec 03, autenticación):** `make deploy`, CD desde `main`, Workload Identity Federation, Secret Manager y Supabase en producción. En la Fase A el target `make deploy` existe y falla con un mensaje claro.

Los criterios de aceptación y reglas que pertenecen a la Fase B se marcan con **(Fase B)**.

**Puerta de la Fase B (RN-15):** no se despliega a Cloud Run hasta que la autenticación (spec 03) y el rate limiting global (spec de seguridad) cubran los endpoints de análisis. Es una condición, no una recomendación.

## 3. Entornos

| Aspecto | dev | pro |
|---|---|---|
| Ejecución | `docker compose` local, hot reload | Imagen de producción, sin reload |
| Base de datos | Postgres + pgvector en contenedor (imagen `pgvector/pgvector`) | **PostgreSQL en Supabase** (con pgvector, región UE). En local, `make pro` usa un contenedor Postgres + pgvector (paridad) |
| LLM con visión | `FakeVisionAnalyzer` (respuestas fijas, sin red) | `GeminiVisionAnalyzer`: **Gemini vía Google AI Studio con API key** (`GEMINI_API_KEY`, modelo `GEMINI_VISION_MODEL`). No se usa Vertex AI |
| RAG / vector store | pgvector (misma instancia Postgres) | pgvector (misma instancia Postgres de Supabase) |
| Fotos | Se descartan tras el análisis (spec 01): no hay almacenamiento | Se descartan tras el análisis (spec 01): no hay almacenamiento |
| Secretos | `.env.dev` (no versionado, generado por `make dev`) | Secret Manager (GCP) / `.env.pro` local (no versionado) |
| Logs | Legibles, nivel DEBUG | JSON estructurado, nivel INFO |
| Docs OpenAPI (`/docs`) | Activados | Desactivados |
| CORS | `ALLOWED_ORIGINS` más `localhost` en cualquier puerto | Solo `ALLOWED_ORIGINS` (lista blanca explícita, obligatoria) |
| Puerto en el host | API en `:8000`; Postgres solo en `127.0.0.1` | API en `:8080`; Postgres sin publicar |

### 3.1 Regiones

- **Cloud Run, Artifact Registry y Secret Manager: `europe-southwest1` (Madrid).** Es un parámetro de despliegue (`GCP_REGION` del Makefile/CI), no una variable que lea la aplicación.
- **Supabase:** el proyecto se crea en una región de la UE (la más cercana a Madrid disponible en ese momento). La BD y los embeddings viven ahí.
- **Gemini (Google AI Studio, API key):** la aplicación no fija región de procesamiento (a verificar al contratar). Mitigación de privacidad, ya resuelta en la spec 01: las fotos se envían sin EXIF, solo durante el análisis, y se descartan; no se persisten ni se registran.

### 3.2 Entornos descartados

No hay entorno `staging`. La validación previa al despliegue se hace con `make pro` en local (paridad de imagen y configuración) más el smoke test post-deploy. Riesgo asumido: no hay ensayo en infraestructura real antes de producción; se mitiga con rollback implícito de Cloud Run (RN-7, casos límite).

## 4. Entradas

1. Variable `APP_ENV` ∈ {`dev`, `pro`}. **Es obligatoria y no tiene valor por defecto**: si falta o tiene otro valor, el arranque aborta. (Sin valor por defecto, olvidar `APP_ENV` en producción nunca deja la app en modo dev.) No existe un entorno `test`: los tests fijan `APP_ENV=dev` explícitamente y usan adaptadores fake.
2. Variables de configuración (validadas al arranque con Pydantic Settings, ver sección 6). En `pro` son obligatorias `DATABASE_URL`, `GEMINI_API_KEY` y `ALLOWED_ORIGINS`.
3. Targets del Makefile (sección 5).

## 5. Contrato del Makefile

| Target | Comportamiento |
|---|---|
| `make dev` | Si no existe `.env.dev`, lo crea desde `.env.example` (permisos 600, con una contraseña aleatoria de Postgres). Levanta API + Postgres con reload y adaptadores fake. Postgres se publica solo en `127.0.0.1` |
| `make pro` | Construye la imagen de producción y la ejecuta en local con `APP_ENV=pro`. Nunca genera `.env.pro`: si falta, falla indicando que se copie `.env.example` y se rellenen los valores reales |
| `make deploy` | **(Fase B)** Construye, sube a Artifact Registry y despliega a Cloud Run (requiere `gcloud` autenticado). En la Fase A falla con un mensaje claro |
| `make test` | Ejecuta pytest con cobertura (unitarios + integración) |
| `make lint` | Ejecuta `ruff check`, `ruff format --check`, `lint-imports` (contratos de Clean Architecture) y `mypy` |
| `make down` | Para y elimina los contenedores del entorno activo. **No borra volúmenes** |
| `make clean` | Borra contenedores, volúmenes y `.env.dev` del entorno dev juntos (la contraseña de Postgres queda fijada en el volumen al crearlo) |
| `make logs` | Sigue los logs del entorno activo |
| `make help` | Lista targets con descripción (target por defecto) |

## 6. Reglas de negocio / técnicas

1. **RN-1 Un Dockerfile:** un único `Dockerfile` multi-stage sirve a dev y pro; dev usa el stage `dev` (con dependencias de desarrollo y recarga), pro usa el stage `runtime` (mínimo). `make pro` y el despliegue usan exactamente la misma imagen `runtime`. Python 3.11+ y dependencias con `pip` + `requirements*.txt` con versiones fijadas (`==`); no se usa uv ni poetry.
2. **RN-2 Config por entorno:** toda la configuración se lee de variables de entorno (12-factor). Prohibido leer `APP_ENV` fuera de la capa `infrastructure`/composición.
3. **RN-3 Inversión de dependencias:** la selección de adaptadores (`Fake*` en dev vs adaptadores reales en pro: `GeminiVisionAnalyzer`, sonda de Postgres) ocurre en un único *composition root*, `interfaces/api/composition.py`, que invoca `main.py`. `domain` y `application` no conocen el entorno.
4. **RN-4 Fallo rápido:** si falta o es inválida una variable obligatoria (`APP_ENV` siempre; en `pro` también `DATABASE_URL`, `GEMINI_API_KEY` y `ALLOWED_ORIGINS`), la app no arranca y el error nombra la variable sin imprimir su valor (ni siquiera el de otras variables). Los secretos (`GEMINI_API_KEY`, `DATABASE_URL`) son `SecretStr`. `ALLOWED_ORIGINS` es una lista de orígenes con esquema (`http(s)://host[:puerto]`); se rechazan `*` y los valores sin esquema.
5. **RN-5 Contenedor seguro:** usuario no-root, imagen base *slim* con versión fijada, sin secretos en capas de la imagen, `.dockerignore` que excluya `.env*`, `.git` y tests.
6. **RN-6 Healthchecks:** `GET /health/live` (proceso vivo; `GET /health` se mantiene como alias por la spec 00) y `GET /health/ready` (BD accesible; 503 si no responde). Usados por compose y por Cloud Run. La sonda de BD se usa siempre que haya `DATABASE_URL` (obligatoria en `pro`); en `dev` sin `DATABASE_URL` (p. ej. en los tests) se usa una sonda fake que siempre responde lista.
7. **RN-7 (Fase B) Despliegue desde CI:** el deploy a Cloud Run solo lo ejecuta GitHub Actions al hacer merge a `main` y tras pasar lint + tests + build. Autenticación mediante Workload Identity Federation (sin claves JSON).
8. **RN-8 Secretos:** (Fase B) en GCP se montan desde Secret Manager. Nunca en el repositorio ni en variables de Actions en texto plano si existe alternativa.
9. **RN-9 Aislamiento:** `make dev` y `make pro` usan nombres de proyecto compose y volúmenes distintos para que no se pisen.
10. **RN-10 Región configurable:** la región de Cloud Run es el parámetro de despliegue `GCP_REGION` (por defecto `europe-southwest1`), definido en el Makefile/CI (Fase B); la aplicación no lee ninguna variable de región ni hay valores de región fijos en `domain`, `application` o `infrastructure`.
11. **RN-11 (diferido a la spec de persistencia/RAG) pgvector versionado:** la extensión se habilita mediante una migración (`CREATE EXTENSION IF NOT EXISTS vector`), no a mano. La dimensión de los embeddings se define en configuración y se valida contra la columna al arrancar.
12. **RN-12 (diferido a la spec de persistencia/RAG) Un solo almacén de datos:** documentos del RAG y datos relacionales viven en el mismo Postgres (Supabase en pro); el acceso al vector store se hace tras un puerto del dominio (`KnowledgeBaseRepository`) para que `application` no dependa de pgvector.
13. **RN-13 Sin almacenamiento de fotos:** las fotos se descartan tras el análisis (spec 01). No existe almacenamiento de fotos en ningún entorno; no hay variables, volúmenes ni buckets para ello.
15. **RN-15 (Fase B) Puerta de despliegue:** no se despliega a Cloud Run hasta que **la autenticación (spec 03) y el rate limiting global (spec de seguridad) cubran los endpoints de análisis** (`/api/v1/rooms/analyze`) y de cajas. Esos endpoints llaman a Gemini con la API key del proyecto: un despliegue público sin auth ni rate limiting deja que cualquiera gaste la cuota o el dinero. Hoy solo los acotan un rate limit por IP y los límites de tamaño, y el contador está **en memoria por instancia** (con N instancias de Cloud Run el límite efectivo es N veces mayor). En local (Fase A) no hay problema.
14. **RN-14 Readiness acotada:** `/health/ready` es público y cada chequeo abre una conexión a Postgres, así que no puede depender del tráfico. Cachea el resultado **5 s** si es correcto y **1,5 s** si falla (el fallo se cachea con un TTL más corto para que una BD caída no se convierta en una cola de timeouts), con un **único chequeo en vuelo compartido** (`asyncio.Lock`): N llamadas concurrentes producen 1 sola consulta, y el máximo es 1 conexión a la BD por TTL y por instancia. La respuesta es solo `ready` / `not ready` (503), sin host, excepción ni mensaje del servidor. `/health/live` no toca la BD. El rate limiting global (requisito 4) llegará con la spec de seguridad; la caché es lo que protege este endpoint.

## 7. Salidas

- `make dev` → API accesible en `http://localhost:8000` con recarga automática.
- `make pro` → API accesible en `http://localhost:8080` con configuración de producción.
- `make deploy` / merge a `main` → URL de servicio Cloud Run impresa en logs.
- Imagen etiquetada con el SHA del commit (`moveeasy:<sha>`), nunca solo `latest`.

## 8. Casos límite

| Caso | Comportamiento esperado |
|---|---|
| `APP_ENV` ausente o inválido | Arranque abortado con mensaje claro |
| Falta `.env.dev` | `make dev` lo crea desde `.env.example` con una contraseña aleatoria de Postgres y permisos 600 |
| Falta `.env.pro` | `make pro` falla indicando que se copie `.env.example` y se rellenen los valores reales |
| `.env.dev` regenerado con el volumen de Postgres ya creado | La API no autentica (Postgres fija la contraseña al crear el volumen). Por eso `make down` no borra volúmenes y `make clean` borra volumen y `.env.dev` juntos |
| Puerto 8000/8080 ocupado | Error explícito de compose; no se cambia puerto en silencio |
| Ráfaga de llamadas a `/health/ready` (o BD caída) | Como mucho 1 conexión a la BD por TTL y por instancia (RN-14); las llamadas concurrentes comparten el resultado |
| BD no lista al arrancar la API | La API arranca igualmente (no depende de la BD para vivir); `/health/ready` devuelve 503 hasta que responda. En compose, `depends_on` con `service_healthy` y reintentos del healthcheck |
| Falta `GEMINI_API_KEY` en `pro` | Arranque abortado (RN-4); en `dev` se usa el fake |
| (Fase B) `make deploy` sin `gcloud` autenticado | Falla antes de construir, con instrucciones |
| API key de Gemini inválida o `GEMINI_VISION_MODEL` inexistente | El arranque no se aborta (no hay llamadas de red al arrancar); `POST /api/v1/rooms/analyze` responde 503 `VISION_UNAVAILABLE`; se corrige la variable, no el código |
| Extensión pgvector no habilitada en Supabase | La migración falla y el despliegue no enruta tráfico |
| Dimensión de embeddings distinta a la de la columna | Arranque abortado con error explícito |
| Migraciones pendientes al desplegar | Se ejecutan como paso previo; si fallan, no se enruta tráfico a la nueva revisión |
| (Fase B) Despliegue fallido en Cloud Run | La revisión anterior sigue sirviendo tráfico (rollback implícito) |

## 9. Seguridad (OWASP Top 10)

| Riesgo | Mitigación en esta spec |
|---|---|
| A02 Fallos criptográficos / A05 Misconfiguration | `/docs` off en pro, CORS restrictivo, HTTPS terminado por Cloud Run, cabeceras de seguridad |
| A05 Misconfiguration | Config validada al arranque, imagen no-root, sin puertos innecesarios |
| A06 Componentes vulnerables | `pip-audit` y escaneo de la imagen con Trivy en CI: bloquea en `CRITICAL,HIGH` con parche disponible (`--ignore-unfixed`); las excepciones, solo en `.trivyignore` con un comentario que las justifique. La imagen runtime se actualiza con `apt-get upgrade` y no lleva `pip`, `setuptools` ni `wheel` |
| A07 Autenticación / A02 Secretos | Secret Manager, WIF, `.env*` ignorados por git y docker |
| A01 Control de acceso / API4 Consumo ilimitado de recursos (R-01 de las specs 01 y 02) | Los endpoints de análisis y de cajas no tienen autenticación y gastan la cuota de Gemini. **Abierto**: puerta de la Fase B (RN-15), no se despliega hasta que auth y rate limiting los cubran |
| A04 Consumo ilimitado de recursos | `/health/ready` es público y abre una conexión por chequeo: caché de 5 s / 1,5 s con un único chequeo en vuelo (RN-14) |
| A09 Logging insuficiente | Logs JSON en pro; prohibido loguear secretos, tokens, API keys, bytes de imágenes o etiquetas de usuario |
| A08 Integridad de software | Imágenes con tag por SHA; base de la imagen fijada por versión y digest; actions de GitHub fijadas por versión o SHA (Trivy, por SHA del commit) |

## 10. Criterios de aceptación

- [ ] **CA-1** En un clon limpio, `make dev` deja la API lista (`/health/ready` responde 200) en **< 2 minutos**, con las imágenes Docker ya descargadas.
- [ ] **CA-2** `make dev` funciona sin conexión a internet (usa `FakeVisionAnalyzer`; las imágenes Docker ya descargadas).
- [ ] **CA-3** `make pro` arranca la imagen de producción: sin reload, `/docs` devuelve 404, logs en JSON, proceso no-root.
- [ ] **CA-4** Con `APP_ENV=pro` y una variable obligatoria ausente, el contenedor termina con código ≠ 0 y el mensaje nombra la variable.
- [ ] **CA-5** `make test` ejecuta unitarios e integración y falla si la cobertura de `domain`+`application` es < 80 %.
- [ ] **CA-6** Un push a una rama/PR ejecuta lint, tests y build, sin desplegar.
- [ ] **CA-7 (Fase B)** Con la puerta RN-15 superada, un merge a `main` con checks en verde despliega una nueva revisión en Cloud Run y `/health/ready` responde 200 en la URL pública.
- [ ] **CA-8 (Fase B)** No existe ninguna clave JSON de service account en el repo ni en los secretos de Actions.
- [ ] **CA-9** `lint-imports` (contratos de import-linter, también en el CI) garantiza que `domain` y `application` no importan `fastapi`, `sqlalchemy`, `asyncpg`, `google` (SDK `google-genai`) ni otras librerías de infraestructura, ni las capas exteriores.
- [ ] **CA-10** El README documenta `make dev` y `make pro` (y `make deploy` en la Fase B).
- [ ] **CA-11 (Fase B)** Cloud Run, Artifact Registry y Secret Manager están en `europe-southwest1` y la BD de Supabase en una región de la UE.
- [ ] **CA-12 (diferido a la spec de persistencia/RAG)** Una consulta de similitud sobre pgvector devuelve resultados idénticos en dev (contenedor) y en `make pro` local (misma imagen), verificado por un test de integración.
- [ ] **CA-14 (Fase B)** Antes del primer despliegue, los endpoints de análisis y de cajas exigen autenticación (spec 03) y están cubiertos por un rate limiting global, verificado con tests de integración (RN-15).
- [ ] **CA-13 (Fase B)** La API key de Gemini configurada responde correctamente con `GEMINI_VISION_MODEL` (comprobado una vez antes del primer despliegue con `pytest -m external`).

## 11. Plan de tests derivados

| Test | Tipo | Valida |
|---|---|---|
| `test_settings_rejects_invalid_app_env` | Unitario | RN-2, CA-4 |
| `test_settings_pro_requires_all_secrets` | Unitario | RN-4, CA-4 |
| `test_composition_root_selects_fake_provider_in_dev` | Unitario | RN-3 |
| `test_composition_root_selects_real_provider_in_pro` | Unitario | RN-3 |
| `test_health_live_returns_200` | Integración | RN-6 |
| `test_health_ready_503_when_db_down` | Integración | RN-6, caso límite BD |
| `test_concurrent_calls_produce_one_single_query` | Unitario | RN-14 |
| `test_after_the_success_ttl_a_new_query_is_made` | Unitario | RN-14 |
| `test_after_the_failure_ttl_it_retries_much_sooner_than_for_a_success` | Unitario | RN-14 |
| `test_a_hundred_ready_calls_open_a_single_connection` | Integración | RN-14 |
| `test_docs_disabled_in_pro` | Integración | CA-3, OWASP A05 |
| `test_cors_rejects_unlisted_origin_in_pro` | Integración | OWASP A05 |
| `test_domain_has_no_framework_imports` | Arquitectura | CA-9 |
| `test_settings_pro_requires_gemini_api_key` | Unitario | RN-4, CA-4 |
| `test_settings_pro_requires_database_url` | Unitario | RN-4, CA-4 |
| `test_settings_error_names_the_variable_but_not_its_value` | Unitario | RN-4, OWASP A09 |
| `test_gemini_live_smoke` (`@pytest.mark.external`, manual) | Integración externa | CA-13 |
| (diferido) `test_vector_dimension_mismatch_aborts_startup` | Integración | RN-11 |
| (diferido) `test_knowledge_base_similarity_search_returns_ranked_chunks` | Integración (Postgres+pgvector real) | RN-12, CA-12 |
| (diferido) `test_application_depends_only_on_knowledge_base_port` | Arquitectura | RN-12, CA-9 |
| (Fase B) Smoke post-deploy en workflow (curl a `/health/ready`) | CI | CA-7 |

## 12. Decisiones tomadas

1. Vector store: **pgvector** (una sola BD, RN-12).
2. Región: **Madrid (`europe-southwest1`)** para Cloud Run, Artifact Registry y Secret Manager; Supabase en región UE (sección 3.1).
3. Sin entorno **staging** (sección 3.2).
4. LLM: **Gemini vía Google AI Studio con API key** (`GEMINI_API_KEY`), no Vertex AI.
5. Base de datos en producción: **PostgreSQL en Supabase** (con pgvector), no Cloud SQL.
6. **Las fotos se descartan** tras el análisis: no hay almacenamiento de fotos ni Cloud Storage.
7. Stack: Python 3.11+, `pip` + `requirements.txt` (no uv).
8. El trabajo se divide en **Fase A** (local, ahora) y **Fase B** (Cloud Run, tras la spec 03).

## 13. Preguntas abiertas

Ninguna. Las de la v0.2 se resolvieron así: `APP_ENV` = `dev` | `pro` sin `test` (§4); la BD de la Fase A se limita al contenedor y a `/health/ready` (RN-11, RN-12 y CA-12 diferidos); `make dev` genera `.env.dev` (§5); `ALLOWED_ORIGINS` es obligatoria en `pro` (RN-4); y `make lint` incluye mypy, `lint-imports` y `ruff format --check` (§5).

## 14. Notas para otras specs

- **Spec de persistencia (SQLAlchemy + Alembic + Supabase):** `asyncpg` con el pooler de Supabase en **modo transacción** necesita desactivar la caché de sentencias preparadas (`statement_cache_size=0`); es un fallo típico que solo aparece en `pro`. La sonda de `/health/ready` de la Fase A ya lo hace. La conexión a Supabase debe usar TLS (`sslmode=require` en `DATABASE_URL`). Migraciones: RN-11.
- **Spec de RAG:** `KnowledgeBaseRepository` (RN-12) y la verificación de CA-12.
- **Spec 03 (autenticación) y Fase B:** `make deploy`, WIF y Secret Manager (RN-7, RN-8, CA-7, CA-8, CA-11, CA-13).

## 15. Riesgos abiertos

| Riesgo | Estado | Condición para cerrarlo |
|---|---|---|
| R-01 (specs 01 y 02): endpoints de análisis y de cajas sin autenticación, gastando la cuota de Gemini | **Abierto.** Aceptable en la Fase A (local), **no en la Fase B** | Puerta RN-15: autenticación (spec 03) y rate limiting global (spec de seguridad) antes de desplegar a Cloud Run |
| Rate limit por IP en memoria por instancia | Abierto | Rate limiting global compartido entre instancias (spec de seguridad) |
| Vulnerabilidades sin parche en la imagen base | Aceptado: Trivy solo bloquea las que tienen parche (`--ignore-unfixed`) | Revisar cuando Debian publique arreglos; Dependabot actualiza la base |
