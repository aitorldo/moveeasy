# SPEC-002: Entornos y despliegue (dev / pro)

- **Estado:** Borrador
- **Relacionada con:** requisitos 4 (seguridad), 6 (CI/CD), 7 (README)

## 1. Objetivo

Poder ejecutar MoveEasy con **una sola imagen Docker** en dos modos, controlados por un `Makefile`:

- **dev**: iteración rápida en local, sin costes ni dependencias de red.
- **pro**: configuración de producción, ejecutable en local (paridad) y desplegable a GCP (Cloud Run).

Principio: **un artefacto, dos configuraciones**. Solo cambian variables de entorno y adaptadores inyectados; nunca el código de `domain` ni `application`.

## 2. Alcance

**Incluye:** Dockerfile, docker-compose, Makefile, variables de entorno, selección de adaptadores por entorno, pipeline de despliegue.
**Excluye:** Kubernetes/GKE, Terraform completo, emuladores de servicios GCP.

## 3. Entornos

| Aspecto | dev | pro |
|---|---|---|
| Ejecución | `docker compose` local, hot reload | Imagen de producción, sin reload |
| Base de datos | Postgres + pgvector en contenedor (imagen `pgvector/pgvector`) | Postgres + pgvector local (paridad) / Cloud SQL for PostgreSQL (GCP) |
| LLM con visión | `FakeVisionProvider` (respuestas fijas) u Ollama | Proveedor real (Vertex AI / Gemini) |
| RAG / vector store | pgvector (misma instancia Postgres) | pgvector (misma instancia Cloud SQL) |
| Almacenamiento de fotos/PDF | Disco local (volumen) | Cloud Storage |
| Secretos | `.env.dev` (no versionado) | Secret Manager (GCP) / `.env.pro` local |
| Logs | Legibles, nivel DEBUG | JSON estructurado, nivel INFO |
| Docs OpenAPI (`/docs`) | Activados | Desactivados |
| CORS | Permisivo solo a `localhost` | Lista blanca explícita |

### 3.1 Región GCP

- **Región base: `europe-southwest1` (Madrid)** para Cloud Run, Cloud SQL, Cloud Storage, Artifact Registry y Secret Manager.
- Vertex AI se configura con una variable **independiente** (`VERTEX_LOCATION`), porque la disponibilidad de cada modelo varía por región. Madrid figura como ubicación de Vertex AI, pero hay que verificar que el modelo de visión elegido esté disponible ahí. Si no lo está, se usa una región europea cercana (p. ej. `europe-west1` o `europe-west4`) sin cambiar el resto de servicios.
- Impacto en privacidad: las fotos de las habitaciones son datos personales, así que se prioriza mantener almacenamiento y BD en UE.

### 3.2 Entornos descartados

No hay entorno `staging`. La validación previa al despliegue se hace con `make pro` en local (paridad de imagen y configuración) más el smoke test post-deploy. Riesgo asumido: no hay ensayo en infraestructura real antes de producción; se mitiga con rollback implícito de Cloud Run (RN-7, casos límite).

## 4. Entradas

1. Variable `APP_ENV` ∈ {`dev`, `pro`}. Cualquier otro valor aborta el arranque.
2. Variables de configuración (validadas al arranque con Pydantic Settings, ver sección 6).
3. Targets del Makefile (sección 5).

## 5. Contrato del Makefile

| Target | Comportamiento |
|---|---|
| `make dev` | Levanta API + Postgres (+ vector store) con reload y adaptadores fake/locales |
| `make pro` | Construye la imagen de producción y la ejecuta en local con `APP_ENV=pro` |
| `make deploy` | Construye, sube a Artifact Registry y despliega a Cloud Run (requiere `gcloud` autenticado) |
| `make test` | Ejecuta pytest con cobertura (unitarios + integración) |
| `make lint` | Ejecuta ruff + mypy |
| `make down` | Para y elimina contenedores del entorno activo |
| `make logs` | Sigue los logs del entorno activo |
| `make help` | Lista targets con descripción (target por defecto) |

## 6. Reglas de negocio / técnicas

1. **RN-1 Una imagen:** el mismo `Dockerfile` (multi-stage) sirve a dev y pro; dev usa el stage `dev` (con dependencias de desarrollo), pro usa el stage `runtime` (mínimo).
2. **RN-2 Config por entorno:** toda la configuración se lee de variables de entorno (12-factor). Prohibido leer `APP_ENV` fuera de la capa `infrastructure`/composición.
3. **RN-3 Inversión de dependencias:** la selección de adaptadores (`Fake*` vs `Gcp*`) ocurre en un único *composition root* en `interfaces/api`. `domain` y `application` no conocen el entorno.
4. **RN-4 Fallo rápido:** si falta una variable obligatoria en `pro`, la app no arranca y el error indica cuál falta (sin imprimir su valor).
5. **RN-5 Contenedor seguro:** usuario no-root, imagen base *slim* con versión fijada, sin secretos en capas de la imagen, `.dockerignore` que excluya `.env*`, `.git` y tests.
6. **RN-6 Healthchecks:** `GET /health/live` (proceso vivo) y `GET /health/ready` (BD accesible). Usados por compose y por Cloud Run.
7. **RN-7 Despliegue desde CI:** el deploy a Cloud Run solo lo ejecuta GitHub Actions al hacer merge a `main` y tras pasar lint + tests + build. Autenticación mediante Workload Identity Federation (sin claves JSON).
8. **RN-8 Secretos:** en GCP se montan desde Secret Manager. Nunca en el repositorio ni en variables de Actions en texto plano si existe alternativa.
9. **RN-9 Aislamiento:** `make dev` y `make pro` usan nombres de proyecto compose y volúmenes distintos para que no se pisen.
10. **RN-10 Región configurable:** `GCP_REGION` (por defecto `europe-southwest1`) y `VERTEX_LOCATION` son variables de entorno obligatorias en `pro`; nunca valores fijos en código.
11. **RN-11 pgvector versionado:** la extensión se habilita mediante una migración (`CREATE EXTENSION IF NOT EXISTS vector`), no a mano. La dimensión de los embeddings se define en configuración y se valida contra la columna al arrancar.
12. **RN-12 Un solo almacén de datos:** documentos del RAG y datos relacionales viven en el mismo Postgres; el acceso al vector store se hace tras un puerto del dominio (`KnowledgeBaseRepository`) para que `application` no dependa de pgvector.

## 7. Salidas

- `make dev` → API accesible en `http://localhost:8000` con recarga automática.
- `make pro` → API accesible en `http://localhost:8080` con configuración de producción.
- `make deploy` / merge a `main` → URL de servicio Cloud Run impresa en logs.
- Imagen etiquetada con el SHA del commit (`moveeasy:<sha>`), nunca solo `latest`.

## 8. Casos límite

| Caso | Comportamiento esperado |
|---|---|
| `APP_ENV` ausente o inválido | Arranque abortado con mensaje claro |
| Falta fichero `.env.dev` / `.env.pro` | `make` falla indicando que se copie `.env.example` |
| Puerto 8000/8080 ocupado | Error explícito de compose; no se cambia puerto en silencio |
| BD no lista al arrancar la API | Reintentos con backoff; `/health/ready` devuelve 503 hasta que responda |
| Proveedor LLM real sin credenciales en `pro` | Arranque abortado (RN-4); en `dev` se usa el fake |
| `make deploy` sin `gcloud` autenticado | Falla antes de construir, con instrucciones |
| Modelo de visión no disponible en `VERTEX_LOCATION` | Arranque/health `ready` falla con mensaje claro; se cambia la variable, no el código |
| Extensión pgvector no habilitada en Cloud SQL | La migración falla y el despliegue no enruta tráfico |
| Dimensión de embeddings distinta a la de la columna | Arranque abortado con error explícito |
| Migraciones pendientes al desplegar | Se ejecutan como paso previo; si fallan, no se enruta tráfico a la nueva revisión |
| Despliegue fallido en Cloud Run | La revisión anterior sigue sirviendo tráfico (rollback implícito) |

## 9. Seguridad (OWASP Top 10)

| Riesgo | Mitigación en esta spec |
|---|---|
| A02 Fallos criptográficos / A05 Misconfiguration | `/docs` off en pro, CORS restrictivo, HTTPS terminado por Cloud Run, cabeceras de seguridad |
| A05 Misconfiguration | Config validada al arranque, imagen no-root, sin puertos innecesarios |
| A06 Componentes vulnerables | `pip-audit` y escaneo de imagen (Trivy) en CI |
| A07 Autenticación / A02 Secretos | Secret Manager, WIF, `.env*` ignorados por git y docker |
| A09 Logging insuficiente | Logs JSON en pro; prohibido loguear secretos, tokens o URLs firmadas |
| A08 Integridad de software | Imágenes con tag por SHA; actions de GitHub fijadas por versión/SHA |

## 10. Criterios de aceptación

- [ ] **CA-1** Tras clonar el repo y copiar `.env.example` a `.env.dev`, `make dev` deja la API respondiendo en `/health/ready` en **< 2 minutos**.
- [ ] **CA-2** `make dev` funciona sin conexión a internet (usa fake provider).
- [ ] **CA-3** `make pro` arranca la imagen de producción: sin reload, `/docs` devuelve 404, logs en JSON, proceso no-root.
- [ ] **CA-4** Con `APP_ENV=pro` y una variable obligatoria ausente, el contenedor termina con código ≠ 0 y el mensaje nombra la variable.
- [ ] **CA-5** `make test` ejecuta unitarios e integración y falla si la cobertura de `domain`+`application` es < 80 %.
- [ ] **CA-6** Un push a una rama/PR ejecuta lint, tests y build, sin desplegar.
- [ ] **CA-7** Un merge a `main` con checks en verde despliega una nueva revisión en Cloud Run y `/health/ready` responde 200 en la URL pública.
- [ ] **CA-8** No existe ninguna clave JSON de service account en el repo ni en los secretos de Actions.
- [ ] **CA-9** `grep` de `domain/` y `application/` no encuentra imports de `fastapi`, `sqlalchemy`, `google.cloud` ni del SDK del LLM.
- [ ] **CA-10** El README documenta `make dev`, `make pro` y `make deploy`.
- [ ] **CA-11** Los recursos de Cloud Run, Cloud SQL y Cloud Storage están en `europe-southwest1`.
- [ ] **CA-12** Una consulta de similitud sobre pgvector devuelve resultados idénticos en dev (contenedor) y pro (misma imagen en local), verificado por un test de integración.
- [ ] **CA-13** El modelo de visión configurado responde correctamente desde `VERTEX_LOCATION` (comprobado una vez antes del primer despliegue).

## 11. Plan de tests derivados

| Test | Tipo | Valida |
|---|---|---|
| `test_settings_rejects_invalid_app_env` | Unitario | RN-2, CA-4 |
| `test_settings_pro_requires_all_secrets` | Unitario | RN-4, CA-4 |
| `test_composition_root_selects_fake_provider_in_dev` | Unitario | RN-3 |
| `test_composition_root_selects_real_provider_in_pro` | Unitario | RN-3 |
| `test_health_live_returns_200` | Integración | RN-6 |
| `test_health_ready_503_when_db_down` | Integración | RN-6, caso límite BD |
| `test_docs_disabled_in_pro` | Integración | CA-3, OWASP A05 |
| `test_cors_rejects_unlisted_origin_in_pro` | Integración | OWASP A05 |
| `test_domain_has_no_framework_imports` | Arquitectura | CA-9 |
| `test_settings_pro_requires_region_and_vertex_location` | Unitario | RN-10 |
| `test_vector_dimension_mismatch_aborts_startup` | Integración | RN-11 |
| `test_knowledge_base_similarity_search_returns_ranked_chunks` | Integración (Postgres+pgvector real) | RN-12, CA-12 |
| `test_application_depends_only_on_knowledge_base_port` | Arquitectura | RN-12, CA-9 |
| Smoke post-deploy en workflow (curl a `/health/ready`) | CI | CA-7 |

## 12. Decisiones tomadas

1. Vector store: **pgvector** (una sola BD, RN-12).
2. Región: **Madrid (`europe-southwest1`)** para infraestructura; `VERTEX_LOCATION` separada y a verificar (sección 3.1).
3. Sin entorno **staging** (sección 3.2).

## 13. Preguntas abiertas

1. ¿Qué modelo de visión concreto se usará en Vertex AI? Determina si `VERTEX_LOCATION` puede ser Madrid.
