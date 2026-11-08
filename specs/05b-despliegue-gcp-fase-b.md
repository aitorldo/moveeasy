# Spec 05b — Despliegue a GCP (Fase B), actualizada tras las specs 06–14

**Estado:** borrador v0.5 (decisiones de las fases 1 y 2, D-28 y D-29 incorporadas; ver §13) · **Depende de:** 00, 03, 03b, 03c, 05a, 07a–c, 08–11, 13, 14 · **Región:** la de Cloud Run elegida (`$REGION`)

> Esta spec **actualiza** la spec 05 y el checklist de despliegue que ya tienes: incorpora todo lo que se ha añadido después (chat con RAG, captcha y modo de registro, PDF, cámara, presupuesto, rediseño, dos servicios). Claude Code debe reconciliarla con la 05 existente. Si hay contradicciones, gana esta spec y lo señala como **[A]** (necesita tu aprobación). Los ajustes mecánicos son **[B]**.

---

## 1. Objetivo y alcance

Publicar MoveEasy en Cloud Run (frontend y backend), con despliegue automático desde `main` mediante GitHub Actions, sin claves de larga vida, con rollout sin tráfico, smoke tests y rollback documentado.

**Dentro:** identidades y permisos, secretos, Artifact Registry, dos servicios Cloud Run, pipeline, migraciones, smoke tests, control de costes, documentación de despliegue.

**Fuera:** dominio propio, WAF/Cloud Armor, endurecimiento de roles de Supabase y RLS (aplazado por decisión tuya), entorno staging, almacenamiento de objetos (las fotos se descartan tras el análisis).

## 2. Decisiones

| ID | Decisión |
|---|---|
| D-01 | Dos servicios Cloud Run: `$API_SERVICE` (FastAPI) y `$WEB_SERVICE` (Next.js standalone). Mismo repositorio de Artifact Registry (`$AR_REPO`). |
| D-02 | Tres service accounts, sin la SA por defecto de Compute: **runtime de la API y del Job** (`$SA_RUNTIME`, solo `secretmanager.secretAccessor` por secreto), **web** (`$SA_WEB`, **sin ningún rol**: la web no lee secretos) y **deploy** (`run.developer`, `artifactregistry.writer` sobre el repo, `iam.serviceAccountUser` sobre `$SA_RUNTIME` **y sobre `$SA_WEB`**). |
| D-03 | GitHub Actions se autentica con **Workload Identity Federation**. Sin claves JSON. Provider restringido a tu repo y a `refs/heads/main`. |
| D-04 | Gemini por API key de AI Studio (no Vertex). La SA de runtime no recibe roles de Vertex ni de Cloud SQL. |
| D-05 | Supabase por **session pooler** (puerto 5432, IPv4, compatible con Cloud Run) para runtime y migraciones. Presupuesto de conexiones en RN-06 (pool de 2 + 1 por instancia, D-15). |
| D-06 | Rollout: `--no-traffic` con tag por SHA, smoke tests, promoción. Rollback con `update-traffic`. |
| D-07 **[A]** | Migraciones Alembic con un **Cloud Run Job** (`$MIGRATE_JOB`), misma imagen y misma SA de runtime, ejecutado por el pipeline antes de promover. Así la SA de deploy no lee secretos. Migraciones siempre compatibles hacia atrás (expandir/contraer). |
| D-08 | Frontend con proxy `/api/*` hacia la API (mismo origen, por la cookie de refresh). La URL de la API es la variable de **ejecución** `API_INTERNAL_URL` (se lee en cada petición; no hay `build-arg` para ella): la imagen web es independiente de la API y se construye en paralelo. Los únicos build args son `NEXT_PUBLIC_ENABLE_DIAGNOSTICS` (vacío en pro) y `NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY` (opcional, pública). Orden de despliegue: API primero, web después. |
| D-09 | La API es pública a nivel de red (la autenticación es la de la app; ver D-13). En pro, `/docs`, `/redoc` y `/openapi.json` de la API devuelven 404; `/diagnostics` y `/health/*` son rutas **del frontend** y su imagen de producción las sirve con 404. |
| D-10 | Costes: `min-instances=0`, `max-instances=2` en ambos servicios, alerta de presupuesto en facturación, topes de la 03b activos y registro **cerrado** al inicio. Para la demo y el vídeo se sube temporalmente a `min-instances=1` con `--cpu-boost`. |
| D-11 | Imágenes etiquetadas con el SHA del commit (nunca `latest` para desplegar). Política de limpieza de Artifact Registry (conserva las 5 últimas). |
| D-12 | El job de despliegue solo corre en `push` a `main`, tras CI verde, y **no repite los E2E** (el CI no los ejecuta: los E2E se lanzan en local con `make e2e`). Fallback manual `make gcp-deploy` si se agotan los minutos de Actions. |
| D-13 **[A]** | **IP del cliente: opción C (limitación documentada).** La API pública se queda así: un cliente que la llame directamente puede falsear su IP, así que los límites por IP no son una barrera frente a un atacante deliberado. Se documenta como riesgo aceptado (RN-07, CA-15). La opción A (API privada con ID token en `X-Serverless-Authorization`) queda como **mejora opcional** posterior. |
| D-14 | **Recursos de la API:** 2 GiB de memoria, `--concurrency=4`, `max-instances=2`, `--timeout=300`. **No se modifica `MAX_IMAGE_PIXELS`** (spec 01 R-03). Medido en local: una foto de 40 Mpx lleva la API a ~870 MiB; dos a la vez no caben en 1 GiB. El PDF de 200 etiquetas añade ~3 MiB. **Web:** 512 MiB, concurrencia por defecto, `max-instances=2`. |
| D-15 | **Pool de BD:** `DB_POOL_SIZE=2` y `DB_MAX_OVERFLOW=1` (3 conexiones por instancia), `max-instances=2`. Cumple RN-06 incluso con la revisión nueva solapada. |
| D-16 | `$SA_WEB` separada y sin roles (ver D-02). |
| D-17 **[A]** | `BUDGET_ALLOW_SYNTHETIC=true` en pro: el tarifario y los municipios del repo son ficticios (spec 11 D14). La pantalla del presupuesto muestra el aviso «Datos de prueba: los importes NO son reales.» (`TARIFF_SYNTHETIC`) y el README lo advierte. Debe quitarse al aportar datos reales. |
| D-18 | **HTTPS obligatorio y HSTS (recupera RN-13 y RN-14 de la 05):** en pro la API no arranca si algún origen de `ALLOWED_ORIGINS` no es `https://` (salvo `localhost`, `127.0.0.1` y `[::1]`, para `make pro` local), y la web envía `Strict-Transport-Security: max-age=31536000; includeSubDomains` en producción. |
| D-19 | **Cookie de refresh `SameSite=Lax`** (spec 03 RN-13; la 05b v0.1 decía `Strict`). |
| D-20 | **Roles de BD aplazados** (decisión del autor): la app se conecta con una cuenta de base de datos de permisos amplios. RLS está activo por migración (05a), pero **esa cuenta lo ignora, así que RLS no protege frente a un fallo de la aplicación**: solo protege frente a la API de datos de Supabase (`anon`/`authenticated`). Riesgo aceptado (R-13). |
| D-21 **[A]** | **Valores iniciales de pro (propuesta, a calibrar con el coste real, 03b RN-12):** `ANALYSIS_DAILY_QUOTA_PER_USER=5`, `ANALYSIS_GLOBAL_DAILY_CAP=40`, `ASSISTANT_GLOBAL_DAILY_CAP=100` (`ASSISTANT_DAILY_MESSAGE_QUOTA` queda en 30). Las cuentas con override (TFM) no consumen el tope global. |
| D-22 | El deploy usa la imagen por **digest** (`imagen@sha256:…`), `environment: production` (también en `build`: sin aprobación no se sube ninguna imagen) y el grupo de concurrencia `deploy-production` sin cancelar. Trivy se ejecuta en el CI sobre el mismo Dockerfile y commit (el deploy reconstruye con caché de capas: no es el mismo artefacto bit a bit). |
| D-23 | **Despliegue manual y workflow sin variables de GitHub:** `make gcp-deploy` y `scripts/gcp/first-deploy.sh` obtienen la URL de la API con `gcloud run services describe $API_SERVICE --region=$REGION --format='value(status.url)'`, ejecutan lint y tests locales antes de construir, exigen `git status` limpio y etiquetan con el SHA corto. El workflow `deploy.yml` solo se ejecuta si existe la variable `vars.GCP_WIF_PROVIDER`. `API_URL` deja de ser variable de GitHub. |
| D-24 | **D-07 confirmada:** migraciones con el Cloud Run Job `$MIGRATE_JOB` (misma imagen que la API). Usa `$SA_RUNTIME`; solo se le monta `DATABASE_URL`. |
| D-25 | **«Tras CI verde» sin `workflow_run`:** `deploy.yml` llama al CI (`uses: ./.github/workflows/ci.yml`, que añade el disparador `workflow_call`) y los jobs de despliegue dependen de él con `needs`. `ci.yml` pierde su disparador `push`: en `main` lo ejecuta `deploy.yml` (una sola vez) y en las ramas, el `pull_request`. Los jobs `build` y `deploy` solo corren si existe `vars.GCP_WIF_PROVIDER`; sin ella el workflow ejecuta solo el CI. |
| D-26 | **Un solo flujo, dos formas de lanzarlo:** `scripts/gcp/deploy.sh` (migración → API sin tráfico → smoke → promoción → web → smoke → promoción → verificación final con rollback) lo usan el workflow y `make gcp-deploy`. Los despliegues posteriores al primero solo actualizan imagen, recursos, `APP_VERSION`, `ALLOWED_ORIGINS` y, en la web, `API_INTERNAL_URL`: **las cuotas, `TRUSTED_PROXY_HOPS` y el resto de variables las fija solo `first-deploy.sh`**, para que un cambio manual (interruptor de emergencia, calibración de la IP) no se deshaga en el siguiente despliegue. |
| D-27 | **Secretos montados con `:latest`** (la 05 RN-4 pedía versión explícita): la SA de despliegue no tiene acceso a Secret Manager y no puede listar versiones. Una rotación se aplica al crear una revisión nueva. Se acepta. |
| D-28 | **La clave pública de Google Maps Embed llega al build del frontend:** `NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY` se fija en el **build** (viaja en el JavaScript público, restringida por *referrer*; no es un secreto). El pipeline la pasa como `build-arg` solo a la imagen del frontend desde la variable de GitHub `GCP_MAPS_EMBED_KEY` (opcional) y `make gcp-deploy` la lee de la variable de entorno del mismo nombre que la clave. Sin ella, el mapa degrada a un enlace a Google Maps (spec 11b). |
| D-29 | **El modelo de visión se fija en las variables base del primer despliegue:** el valor por defecto de la aplicación (`gemini-2.5-flash`) ya no lo sirve Google a cuentas nuevas y el análisis devolvía 503 (`vision_error ... http_404`). `api_baseline_env` incluye `GEMINI_VISION_MODEL=gemini-3.5-flash-lite`. Como el resto de variables base, solo lo aplica el primer despliegue: los siguientes no lo tocan. |

## 3. Arquitectura

```
Navegador ──HTTPS──> servicio web (Next.js, Cloud Run)
                          │  rewrite /api/*  (mismo origen)
                          ▼
                     servicio API (FastAPI, Cloud Run) ──> Gemini (API key)
                          │
                          └──> Supabase Postgres + pgvector (session pooler)

Secretos: Secret Manager ──(--set-secrets)──> servicio API
Migraciones: Cloud Run Job de migración (misma imagen que la API)
CI/CD: GitHub Actions ──OIDC/WIF──> SA de despliegue ──> Artifact Registry + Cloud Run
```

## 4. Identidades y permisos

| Identidad | Roles | Dónde |
|---|---|---|
| `$SA_RUNTIME` (API y Job de migración) | `roles/secretmanager.secretAccessor` | Solo sobre cada secreto necesario |
| `$SA_WEB` (web) | ninguno | La web no lee secretos |
| `$SA_DEPLOY` | `roles/run.developer` | Proyecto |
| | `roles/artifactregistry.writer` | Solo repo `moveeasy` |
| | `roles/iam.serviceAccountUser` | Solo sobre `$SA_RUNTIME` y sobre `$SA_WEB` |
| Principal WIF (repo) | `roles/iam.workloadIdentityUser` | Solo sobre `$SA_DEPLOY` |

`--allow-unauthenticated` requiere `run.admin`. Se aplica **una vez a mano** en el primer despliegue; el CI no lo necesita después.

## 5. Secretos y configuración

- **Secret Manager** (se montan con `--set-secrets`): `database-url` (`DATABASE_URL`), `gemini-api-key` (`GEMINI_API_KEY`) y `jwt-secret` (`JWT_SECRET`, ≥ 32 bytes). `captcha-secret-key` (`CAPTCHA_SECRET_KEY`) **solo se crea al abrir el registro con Turnstile**; con el registro cerrado no se lee. La lista exacta está en `docs/despliegue-gcp.md` §4.
- **Variables no secretas** (`--set-env-vars`), obligatorias o a fijar en la API: `APP_ENV=pro`, `ALLOWED_ORIGINS` (solo `https://`), `ANALYSIS_DAILY_QUOTA_PER_USER`, `ANALYSIS_GLOBAL_DAILY_CAP`, **`ASSISTANT_GLOBAL_DAILY_CAP`** (obligatoria; la API no arranca sin ella), `REGISTRATION_MODE=closed`, `DB_POOL_SIZE=2`, `DB_MAX_OVERFLOW=1`, `TRUSTED_PROXY_HOPS` (provisional 3, RN-07), `BUDGET_ALLOW_SYNTHETIC=true` (D-17) y `APP_VERSION` (SHA corto). Web: `API_INTERNAL_URL` (obligatoria) y `WEB_TRUSTED_PROXY_HOPS=1`.
- **Build args del frontend:** solo `NEXT_PUBLIC_ENABLE_DIAGNOSTICS` (vacío) y `NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY` (pública y opcional). Nunca secretos, y la URL de la API **no** es un build arg (D-08).
- **Variables de GitHub (no secrets):** `GCP_PROJECT_ID`, `GCP_REGION`, `GCP_WIF_PROVIDER` y `GCP_DEPLOY_SA`, más `GCP_MAPS_EMBED_KEY` (opcional, D-28). `API_URL` ya no es variable (D-23). No son sensibles, y las restricciones están en GCP.

## 6. Reglas de negocio y operativas

| ID | Regla |
|---|---|
| RN-01 | El despliegue arranca en `push` a `main` con CI verde. Nunca en `pull_request`, y nunca con `pull_request_target`. |
| RN-02 | Las acciones de terceros van fijadas por SHA de commit. Permisos del workflow: `contents: read` e `id-token: write`. |
| RN-03 | Orden: construir las dos imágenes (SHA, en paralelo) y subirlas → ejecutar el job de migración → desplegar API `--no-traffic --tag=sha-<corto>` → smoke API → promover API → desplegar web `--no-traffic` con `API_INTERNAL_URL` = URL de la API → smoke web → promover web → comprobación final ligera (si falla, `rollback.sh`). |
| RN-04 | Smoke API: `/health/live` 200, `/health/ready` 200 (BD alcanzable), `/docs` y `/openapi.json` 404, un endpoint privado sin token 401. Smoke web: `/` 200, `/login` 200, `/diagnostics` 404, `/api/v1/users/me` 401 (prueba que el proxy llega a la API con la autenticación activa), cabeceras de seguridad, CSP y HSTS presentes. (`/api/health/live` no existe: la API sirve `/health/*` y la web de producción no lo reenvía.) |
| RN-05 | Ningún secreto en imagen, build args, logs ni salida del CI. |
| RN-06 | **Presupuesto de conexiones:** `max-instances × (pool_size + max_overflow)` + 3 de reserva (migración, ingesta, tu local) ≤ 15, contando la revisión nueva solapada durante el rollout. Con 2 + 1 por instancia y hasta 4 instancias a la vez (2 de cada revisión): 4 × 3 + 3 = 15. En régimen normal (2 instancias): 9. |
| RN-07 | **IP real del cliente (limitación documentada, D-13).** Cadena: navegador → Google Front End → web → Google Front End → API. `WEB_TRUSTED_PROXY_HOPS=1` y `TRUSTED_PROXY_HOPS=3` son valores **calibrados el 2026-11-02** (primer despliegue real) enviando una cabecera `X-Forwarded-For` falsa por la web y comprobando qué IP resuelve el limitador. Un cliente que llame **directamente** a la API puede falsear su IP; por tanto los límites por IP no son una barrera fiable. Siguen siendo efectivos las cuotas por usuario y el tope global (03b), los límites por usuario tras autenticar, el coste de Argon2id y la contraseña mínima. El bloqueo de login limita los intentos fallidos por IP y por email (spec 03 RN-9); una variante por cuenta es una decisión de producto sin tomar. |
| RN-08 | Rollback: `gcloud run services update-traffic --to-revisions=<REV_ANTERIOR>=100`. Documentado y probado una vez. |
| RN-09 | Logs JSON a Cloud Logging. Nunca se registran secretos, fotos ni contenido de los mensajes del chat. |
| RN-10 | En producción el registro arranca en modo **cerrado**. Las cuentas de pruebas y del TFM se crean con el script de la 03c contra Supabase. Se abre con captcha solo tras validar los dominios del captcha. |
| RN-11 | El backend corre como usuario no-root, escucha en `$PORT` y arranca con `--no-proxy-headers` (la IP la resuelve la propia aplicación, RN-07; nunca `--forwarded-allow-ips`). El frontend usa `output: 'standalone'`, `HOSTNAME=0.0.0.0` y el hook `client-ip.cjs`. |
| RN-12 | CI mantiene `pip-audit` y `npm audit` (fallo a partir de severidad alta en producción; el de desarrollo es informativo, como hoy). |
| RN-13 | **Orígenes HTTPS en pro (D-18):** con `APP_ENV=pro`, cada origen de `ALLOWED_ORIGINS` debe ser `https://`, salvo `localhost`, `127.0.0.1` y `[::1]` (en cualquier puerto). Si no, la API no arranca y el error nombra la variable, nunca su valor. |
| RN-14 | **HSTS (D-18):** la web de producción envía `Strict-Transport-Security: max-age=31536000; includeSubDomains`. No se envía en el servidor de desarrollo. |
| RN-15 | **Interruptor de emergencia:** `gcloud run services update $API_SERVICE --update-env-vars=ANALYSIS_DAILY_QUOTA_PER_USER=0,ANALYSIS_GLOBAL_DAILY_CAP=0,ASSISTANT_GLOBAL_DAILY_CAP=0` corta el análisis y el chat para los usuarios sin override, sin redeploy de código. Va al runbook (spec 05 RN-18). |
| RN-16 | **Memoria:** la API se despliega con 2 GiB y concurrencia 4 (D-14). El PDF y la subida de fotos no requieren paquetes del sistema: las fuentes del PDF vienen dentro de `reportlab`. |

## 7. Riesgos OWASP

| ID | Riesgo | OWASP | Mitigación |
|---|---|---|---|
| R-01 | Credencial de larga vida del CI filtrada (repo público). | A02 / A05 | WIF, sin claves JSON (D-03). |
| R-02 | Un fork o rama ajena despliega en tu proyecto. | A08 | Condición del provider (repo + `main`), RN-01, RN-02. |
| R-03 | SA por defecto con rol Editor. | A05 | SA dedicadas con mínimo privilegio (D-02). |
| R-04 | Secretos en logs, imagen o build args. | A02 / A09 | RN-05, RN-09, Secret Manager. |
| R-05 | Agotar el session pooler (15) por DoS o por rollout. | A04 / API4 | RN-06, `max-instances` bajo, rate limiting. |
| R-06 | Coste descontrolado (Gemini, Cloud Run). | A04 | D-10, topes 03b, alerta de presupuesto. |
| R-07 | Exposición de `/docs`, `/openapi.json`, `/diagnostics`. | A05 | D-09, RN-04. |
| R-08 | Evasión del rate limit por IP falsificando `X-Forwarded-For` llamando directamente a la API. | A04 / A07 | **Riesgo aceptado (D-13, RN-07, CA-15).** Mitigan las cuotas y límites por usuario, Argon2id y el tope global. Mejora opcional: API privada con ID token. |
| R-09 | Dependencias o imagen con CVEs. | A06 | RN-12, imagen slim no-root. |
| R-10 | Migración destructiva con la revisión anterior aún sirviendo. | A04 / A08 | D-07 (expandir/contraer), rollback RN-08. |
| R-11 | Cookie de refresh sin `Secure` o con esquema mal detectado tras el proxy. | A02 / A07 | Flags explícitos, CA-11. |
| R-12 | SSE del chat bufferizado o cortado por el proxy o el timeout. | Disponibilidad | CA-13, `compress: false` si hace falta, `--timeout=300`. |
| R-13 | La app se conecta con el usuario privilegiado del pooler; RLS no protege frente a un fallo de la aplicación. | A01 / A05 | **Riesgo aceptado (D-20).** Reabrir con los roles `moveeasy_app` y `moveeasy_migrator` de la spec 05. |
| R-14 | Agotar la memoria de la API con subidas de fotos concurrentes de 40 Mpx. | A04 / disponibilidad | D-14 (2 GiB, concurrencia 4), `MAX_BODY_BYTES`, rate limiting. |
| R-15 | Presupuesto con datos ficticios visible en producción. | A04 | D-17: aviso «Datos de prueba» en la UI y en el README. |

## 8. Casos límite

| ID | Caso | Resultado esperado |
|---|---|---|
| CL-01 | PR desde un fork | El job de despliegue no corre. |
| CL-02 | Workflow lanzado desde otra rama | WIF rechaza el token. |
| CL-03 | Falla el smoke test | No se promueve. El tráfico sigue en la revisión previa y la nueva queda para diagnóstico. |
| CL-04 | Falla la migración | No se despliega nada. |
| CL-05 | Secreto nuevo sin permiso para la SA de runtime | El despliegue falla con error claro de `secretAccessor`. |
| CL-06 | Primer despliegue (los servicios no existen) | Lo hace `scripts/gcp/first-deploy.sh`, manual, con `run.admin` del usuario. |
| CL-07 | Se agotan los minutos de GitHub Actions | Fallback `make gcp-deploy` desde local, con tu usuario de gcloud. |
| CL-08 | La web arranca sin `API_INTERNAL_URL` | El proxy apunta a `localhost` y responde 503: lo detecta el smoke (`/api/v1/users/me` debe dar 401). |
| CL-09 | La limpieza de Artifact Registry borra la imagen de la revisión previa | Se conservan las 5 últimas. Los rollbacks usan revisiones recientes. |
| CL-10 | Gemini devuelve 429 (límite del plan gratuito) | Se mapea como en la 03b (error genérico controlado). Se verifica en pro. |
| CL-11 | Cold start en la primera petición | Aceptable en uso normal. Para demo, D-10. |

## 9. Criterios de aceptación

**Identidad y secretos**
- **CA-01**: No existe ninguna clave JSON de SA en el repo ni en los secrets de GitHub.
- **CA-02**: La API y el Job corren con `$SA_RUNTIME` y la web con `$SA_WEB` (sin roles). Ninguno con la SA por defecto de Compute.
- **CA-03**: La SA de runtime solo tiene `secretAccessor` sobre sus secretos (verificado listando políticas).
- **CA-04**: Prueba negativa: un workflow desde otra rama no obtiene token de GCP.

**Pipeline**
- **CA-05**: Un push a `main` con CI verde despliega API y web con tag SHA, migración incluida.
- **CA-06**: Con un smoke test forzado a fallar, el tráfico no cambia.
- **CA-07**: El rollback se ejecuta y se verifica una vez (documentado con tiempos).
- **CA-08**: El job de despliegue no corre en pull requests.

**Aplicación en pro**
- **CA-09**: `/health/ready` devuelve 200 en la URL de la API.
- **CA-10**: `/docs`, `/openapi.json` y `/diagnostics` devuelven 404.
- **CA-11**: Login desde el navegador: cookie de refresh `HttpOnly`, `Secure`, `SameSite=Lax`. El refresh tras caducidad funciona.
- **CA-12**: Análisis de una foto real con Gemini (cuenta TFM): resultado correcto y la cuota baja.
- **CA-13**: El chat transmite por SSE de forma progresiva a través del front, con RAG respondiendo con la base ya ingestada.
- **CA-14**: El PDF de etiquetas se genera y descarga en Cloud Run (memoria suficiente).
- **CA-15** *(limitación documentada)*: Con una cabecera `X-Forwarded-For` falsa por la web, la IP resuelta es la real (calibra `WEB_TRUSTED_PROXY_HOPS` y `TRUSTED_PROXY_HOPS`). **Verificado el 2026-11-02 en producción:** la IP registrada por la web fue la real y, directo a la API, la falsa. La evasión llamando directo a la API **queda documentada como limitación aceptada** (D-13, RN-07) en `docs/despliegue-gcp.md` y en el README.
- **CA-16**: Con registro cerrado, un alta nueva se rechaza. La cuenta TFM entra.
- **CA-17**: Tras un despliegue, `pg_stat_activity` muestra ≤ 10 conexiones de la app en estado estable (≤ 15 en el peor caso del solape, RN-06).
- **CA-18**: Existe alerta de presupuesto en facturación.
- **CA-19**: `docs/despliegue-gcp.md` y el README recogen URLs, rollback, variables y credenciales de la cuenta de pruebas (cuenta de demo con cuota limitada).
- **CA-20**: Con `APP_ENV=pro`, un origen `http://` que no sea localhost impide arrancar la API (test unitario).
- **CA-21**: La web de producción envía `Strict-Transport-Security: max-age=31536000; includeSubDomains` y la de desarrollo no (test unitario y smoke de la imagen).
- **CA-22**: La imagen del frontend lee `API_INTERNAL_URL` **en ejecución**: la misma imagen, arrancada con dos URLs distintas, habla con dos APIs distintas (smoke de la imagen `scripts/web_smoke.sh`).
- **CA-23**: Con `BUDGET_ALLOW_SYNTHETIC=true` el presupuesto responde con el aviso `TARIFF_SYNTHETIC`, visible en la pantalla, y el README advierte de los datos de prueba.
- **CA-24**: El workflow pasa `NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY` como `build-arg` solo a la imagen del frontend, desde una variable de GitHub y no desde un secret; la imagen de la API no recibe ningún `build-arg`. `make gcp-deploy` lo pasa desde el entorno.
- **CA-25**: El primer despliegue fija `GEMINI_VISION_MODEL` en la API (D-29), de modo que un despliegue desde cero no vuelve al modelo retirado.

## 10. Pasos manuales (para ti)

**Orden:** A → B → C → D → E. Si vas justo de tiempo, lo imprescindible es todo salvo los puntos marcados *(diferible)*.

### A. Antes de nada
1. Lanza el **Prompt 1** (sección 11) en Claude Code. Solo lee el repo y genera ficheros, no toca GCP. Te deja `docs/despliegue-gcp.md` con la lista exacta de variables y secretos que necesitas en el paso B6.
2. **Comprueba el tier de Gemini.** Cloud Run exige facturación activa. Si tu API key de AI Studio pertenece a **ese mismo proyecto**, pasa a **tier de pago** y se factura el uso. Revisa en AI Studio → *API keys* qué tier muestra. Si quieres seguir en el plan gratuito, crea la key en **otro proyecto sin facturación**. Si prefieres el de pago, asúmelo con la alerta de presupuesto (B1) y los topes de la 03b.

### B. GCP (consola y `gcloud`)

**B1. Facturación y alerta de presupuesto** (consola → Facturación → Presupuestos y alertas): crea un presupuesto pequeño (por ejemplo 5 € o 10 €) con alertas al 50 %, 90 % y 100 %.

**B2. Variables y APIs**
```bash
export PROJECT_ID="TU_PROYECTO"
export REGION="<región-de-cloud-run>"
export GH_REPO="TU_USUARIO/moveeasy"
export AR_REPO="<repositorio-de-artifact-registry>"
export API_SERVICE="<servicio-api>"
export WEB_SERVICE="<servicio-frontend>"
export MIGRATE_JOB="<job-de-migracion>"

gcloud config set project $PROJECT_ID
export PROJECT_NUMBER=$(gcloud projects describe $PROJECT_ID --format='value(projectNumber)')

gcloud services enable run.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com iamcredentials.googleapis.com sts.googleapis.com
```

**B3. Artifact Registry**
```bash
gcloud artifacts repositories create $AR_REPO \
  --repository-format=docker --location=$REGION --description="MoveEasy images"
```
*(diferible)* Limpieza automática. Crea `cleanup.json`:
```json
[
  {"name": "delete-old", "action": {"type": "Delete"},
   "condition": {"tagState": "any", "olderThan": "30d"}},
  {"name": "keep-last-5", "action": {"type": "Keep"},
   "mostRecentVersions": {"keepCount": 5}}
]
```
```bash
gcloud artifacts repositories set-cleanup-policies $AR_REPO \
  --location=$REGION --policy=cleanup.json --no-dry-run
```

**B4. Service accounts**
```bash
gcloud iam service-accounts create <sa-runtime> --display-name="MoveEasy runtime (API y Job)"
gcloud iam service-accounts create <sa-web>     --display-name="MoveEasy web (sin roles)"
gcloud iam service-accounts create <sa-deploy>  --display-name="MoveEasy deploy (GitHub Actions)"

export SA_RUNTIME="<sa-runtime>@${PROJECT_ID}.iam.gserviceaccount.com"
export SA_WEB="<sa-web>@${PROJECT_ID}.iam.gserviceaccount.com"
export SA_DEPLOY="<sa-deploy>@${PROJECT_ID}.iam.gserviceaccount.com"

gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:$SA_DEPLOY" --role="roles/run.developer"

gcloud artifacts repositories add-iam-policy-binding $AR_REPO --location=$REGION \
  --member="serviceAccount:$SA_DEPLOY" --role="roles/artifactregistry.writer"

for SA in $SA_RUNTIME $SA_WEB; do
  gcloud iam service-accounts add-iam-policy-binding $SA \
    --member="serviceAccount:$SA_DEPLOY" --role="roles/iam.serviceAccountUser"
done
```

**B5. Workload Identity Federation**
```bash
gcloud iam workload-identity-pools create github-pool \
  --location=global --display-name="GitHub"

gcloud iam workload-identity-pools providers create-oidc github-provider \
  --location=global --workload-identity-pool=github-pool \
  --issuer-uri="https://token.actions.githubusercontent.com" \
  --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref" \
  --attribute-condition="assertion.repository=='${GH_REPO}' && assertion.ref=='refs/heads/main'"

gcloud iam service-accounts add-iam-policy-binding $SA_DEPLOY \
  --role="roles/iam.workloadIdentityUser" \
  --member="principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/github-pool/attribute.repository/${GH_REPO}"

echo "projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/github-pool/providers/github-provider"
```
Copia la última línea: es el valor de `GCP_WIF_PROVIDER`.

**B6. Secretos** (uno por cada secreto del inventario de `docs/despliegue-gcp.md`). Ejemplo; repite cambiando el nombre. `read -s` evita dejar el valor en el historial del shell:
```bash
read -rs -p "Valor: " V; echo
printf '%s' "$V" | gcloud secrets create gemini-api-key \
  --replication-policy=user-managed --locations=$REGION --data-file=-
unset V

# para el secreto JWT, si es simétrico, puedes generarlo:
openssl rand -base64 48 | gcloud secrets create jwt-secret \
  --replication-policy=user-managed --locations=$REGION --data-file=-
```
Recuerda: la contraseña de la cadena de Supabase va **codificada en URL**. Después, da acceso a la SA de runtime a cada secreto:
```bash
for S in gemini-api-key database-url jwt-secret; do   # captcha-secret-key solo al abrir el registro (sección 5)
  gcloud secrets add-iam-policy-binding $S \
    --member="serviceAccount:$SA_RUNTIME" --role="roles/secretmanager.secretAccessor"
done
```

**B7. Restricción de la API key de Gemini** *(diferible)*: consola → APIs y servicios → Credenciales → tu key → restringir a *Generative Language API*.

### C. Supabase (desde tu local, con los `make` de las specs 05a, 03c y 07)
1. Confirma que la extensión `vector` está habilitada (Database → Extensions).
2. Aplica las migraciones contra Supabase con el comando de la 05a.
3. Lanza la **ingesta** de la base de conocimiento del chat (spec 07a).
4. Crea con el script de la 03c la cuenta de pruebas y la del TFM.
5. Verifica que la cadena del session pooler que guardaste en `database-url` es la misma que usas en local.

### D. GitHub y primer despliegue
1. Repo → Settings → Secrets and variables → Actions → **Variables**: `GCP_PROJECT_ID`, `GCP_REGION`, `GCP_WIF_PROVIDER`, `GCP_DEPLOY_SA` (= `$SA_DEPLOY`). El workflow de despliegue no se ejecuta hasta que existe `GCP_WIF_PROVIDER`. No hace falta una variable `API_URL` (D-23).
2. Activa la protección de `main` si no la tienes (PR obligatorio, CI verde).
3. Ejecuta `scripts/gcp/first-deploy.sh` (lo genera el Prompt 1). Crea el job de migración y los dos servicios con `--allow-unauthenticated`, y se detiene para pedirte confirmación antes de cada acción sobre GCP.
4. Obtén la URL de la API (el pipeline y `make gcp-deploy` la obtienen igual; no se guarda como variable):
```bash
gcloud run services describe $API_SERVICE --region=$REGION --format='value(status.url)'
```
5. Si usas captcha: añade la URL del frontend a los dominios permitidos de tu proveedor de captcha.
6. Haz un push trivial a `main` (por ejemplo un cambio de README) y comprueba que el pipeline despliega solo (CA-05).

### E. Verificación
1. Lanza el **Prompt 2** (sección 11): documentación y bloque de pruebas manuales.
2. Ejecuta el bloque nuevo de `docs/pruebas-manuales.md` en la URL real (usa la siguiente letra libre tras las que ya tienes).
3. Para grabar el vídeo o la demo: sube a `min-instances=1` el día antes y bájalo después.
```bash
gcloud run services update $API_SERVICE --region=$REGION --min-instances=1 --cpu-boost
gcloud run services update $API_SERVICE --region=$REGION --min-instances=0
```

## 11. Prompts para Claude Code

### Prompt 1 — Análisis y ficheros (sin tocar GCP)

```
Lee /specs/05b-despliegue-gcp-fase-b.md, la spec 05 existente, el checklist de despliegue,
las specs 00, 03, 03b, 03c, 05a, 07a-c, 08 y 13, y el repo. Trabaja en una rama
feat/deployment-phase-b. NO ejecutes ningún comando gcloud ni toques GCP, Supabase ni
GitHub settings. Solo lectura del repo y creación/edición de ficheros.

Reglas: Clean Architecture intacta, SDD, OWASP. Marca cada discrepancia entre las specs
y el repo como [A] (necesita mi aprobación) o [B] (ajuste mecánico). Si algo es ambiguo,
pausa y pregunta; no inventes reglas de negocio.

Fase 1 (pausa al terminar y espera mi OK):
1. Genera docs/despliegue-gcp.md con el inventario: cada variable de entorno que usan
   backend y frontend en modo pro, clasificada como secreto (Secret Manager),
   variable no secreta o build arg. Incluye nombre real, spec de origen y valor por defecto.
2. Reconcilia la spec 05b con la 05: lista de contradicciones.
3. Revisa pool_size + max_overflow reales (05a/07) y confirma si RN-06 se cumple con
   max-instances=2; propone ajuste si no.
4. Revisa los Dockerfile del backend y del frontend contra RN-11 (no-root, $PORT,
   output standalone, flags de proxy). Antes de decidir los flags de proxy (RN-07),
   revisa cómo obtiene hoy la IP del cliente el rate limiter.
5. Verifica que el PDF (spec 08) y la subida de fotos caben en 1 GiB de memoria; si hay
   dependencias de sistema (fuentes, libs), asegúrate de que están en la imagen.

Fase 2 (tras mi OK):
6. Crea .github/workflows/deploy.yml según RN-01..RN-04 y RN-12: dispara en push a main
   tras CI verde, acciones fijadas por SHA, permisos mínimos, auth con WIF vía variables
   de GitHub, build con caché, tag por SHA, job de migración (Cloud Run Job
   $MIGRATE_JOB), deploy --no-traffic con tag, smoke tests, promoción y
   deploy secuencial api -> web. No repitas los E2E.
7. Crea scripts/gcp/smoke.sh (RN-04), scripts/gcp/rollback.sh (RN-08) y
   scripts/gcp/first-deploy.sh (idempotente, imprime cada comando gcloud y pide
   confirmación antes de ejecutarlo).
8. Añade el target make gcp-deploy (fallback manual, mismo flujo que el pipeline
   con el usuario gcloud local).
9. Añade pip-audit y npm audit al CI.
10. Tests: tests de los scripts de smoke (con respuestas simuladas) y verificación de
    que ningún fichero del repo contiene claves de SA ni secretos (CA-01).

Entrega: un PR para la fase 1 y otro para la fase 2. Resumen final con tabla
[A]/[B] y checklist de CA-xx cubiertos por código frente a CA-xx que solo se verifican
a mano en la nube.
```

### Prompt 2 — Documentación y pruebas manuales (tras el primer despliegue)

```
Con el despliegue ya hecho (URLs reales en docs/despliegue-gcp.md), en una rama
docs/deployment-phase-b:
1. Completa docs/despliegue-gcp.md: arquitectura, URLs, cómo desplegar, cómo hacer
   rollback (RN-08), cómo subir/bajar min-instances, presupuesto de conexiones (RN-06)
   y qué hacer si se agotan los minutos de Actions (make gcp-deploy).
2. Añade a docs/pruebas-manuales.md un bloque nuevo con la siguiente letra libre para
   los CA-09 a CA-17 que se verifican en la nube: pasos exactos, resultado esperado y
   casillas OK/KO, más trazabilidad CA-xx -> PM-xx.
3. Actualiza el README solo en las secciones de despliegue y credenciales de pruebas
   (la limpieza completa del README es otra tarea). No incluyas ningún secreto.
4. No toques el código de la aplicación.
```

## 12. Supuestos y preguntas abiertas

- **D-07** (migraciones con Cloud Run Job): confirmada (D-24).
- Asumo que tu repo es el que ejecuta el CI (con minutos limitados). Si es privado, los minutos de Actions son un riesgo real: de ahí D-12.
- Los nombres de secretos del ejemplo (`gemini-api-key`, `database-url`, `jwt-secret`, `captcha-secret`) son orientativos. Manda el inventario real de Claude Code.
- No hay staging (decisión previa): por eso el rollout `--no-traffic` con smoke tests es obligatorio.

## 13. Historial

| Versión | Cambios |
|---|---|
| v0.1 | Borrador inicial. |
| v0.2 | Decisiones de la fase 1 (D-13 a D-24): IP del cliente (opción C), 2 GiB y concurrencia 4, pool 2+1, `$SA_WEB`, `BUDGET_ALLOW_SYNTHETIC=true`, HTTPS obligatorio y HSTS (RN-13, RN-14), cookie `Lax`, roles de BD aplazados y valores iniciales de cuotas. Correcciones [B]: la URL de la API es variable de ejecución (D-08), smoke sin `/api/health/live` (RN-04), `ASSISTANT_GLOBAL_DAILY_CAP` obligatoria, captcha solo al abrir el registro, digest y concurrencia (D-22), interruptor de emergencia (RN-15) y sin la cifra «~40 min» en D-12. CA-02, CA-11, CA-15 y CA-17 reformulados; CA-20 a CA-23 nuevos. |
| v0.3 | Fase 2: `deploy.yml` con CI por `workflow_call` (D-25), flujo único `scripts/gcp/*` (D-26), secretos con `:latest` (D-27). |
| v0.4 | La clave de Maps Embed llega al build del frontend (D-28, CA-24). |
| v0.5 | El modelo de visión se fija en las variables base (D-29, CA-25). |
