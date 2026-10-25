# Spec 05b — Despliegue a GCP (Fase B), actualizada tras las specs 06–14

**Estado:** borrador v0.1 · **Depende de:** 00, 03, 03b, 03c, 05a, 07a–c, 08–11, 13, 14 · **Región:** `europe-southwest1` (Madrid)

> Esta spec **actualiza** la spec 05 y el checklist de despliegue que ya tienes: incorpora todo lo que se ha añadido después (chat con RAG, captcha y modo de registro, PDF, cámara, presupuesto, rediseño, dos servicios). Claude Code debe reconciliarla con la 05 existente. Si hay contradicciones, gana esta spec y lo señala como **[A]** (necesita tu aprobación). Los ajustes mecánicos son **[B]**.

---

## 1. Objetivo y alcance

Publicar MoveEasy en Cloud Run (frontend y backend), con despliegue automático desde `main` mediante GitHub Actions, sin claves de larga vida, con rollout sin tráfico, smoke tests y rollback documentado.

**Dentro:** identidades y permisos, secretos, Artifact Registry, dos servicios Cloud Run, pipeline, migraciones, smoke tests, control de costes, documentación de despliegue.

**Fuera:** dominio propio, WAF/Cloud Armor, endurecimiento de roles de Supabase y RLS (aplazado por decisión tuya), entorno staging, almacenamiento de objetos (las fotos se descartan tras el análisis).

## 2. Decisiones

| ID | Decisión |
|---|---|
| D-01 | Dos servicios Cloud Run: `moveeasy-api` (FastAPI) y `moveeasy-web` (Next.js standalone). Mismo repositorio de Artifact Registry `moveeasy`. |
| D-02 | Dos service accounts: **runtime** (solo `secretmanager.secretAccessor` por secreto) y **deploy** (`run.developer`, `artifactregistry.writer` sobre el repo, `iam.serviceAccountUser` solo sobre la SA de runtime). Prohibida la SA por defecto de Compute. |
| D-03 | GitHub Actions se autentica con **Workload Identity Federation**. Sin claves JSON. Provider restringido a tu repo y a `refs/heads/main`. |
| D-04 | Gemini por API key de AI Studio (no Vertex). La SA de runtime no recibe roles de Vertex ni de Cloud SQL. |
| D-05 | Supabase por **session pooler** (IPv4, compatible con Cloud Run). Presupuesto de conexiones en RN-06. |
| D-06 | Rollout: `--no-traffic` con tag por SHA, smoke tests, promoción. Rollback con `update-traffic`. |
| D-07 **[A]** | Migraciones Alembic con un **Cloud Run Job** (`moveeasy-migrate`), misma imagen y misma SA de runtime, ejecutado por el pipeline antes de promover. Así la SA de deploy no lee secretos. Migraciones siempre compatibles hacia atrás (expandir/contraer). |
| D-08 | Frontend con rewrite de `/api/*` hacia la API (mismo origen, por la cookie de refresh `SameSite=Strict`). La URL de la API entra como `build-arg` no secreto. Orden: API primero, web después. |
| D-09 | La API es pública a nivel de red (la autenticación es la de la app). En pro, `/docs`, `/openapi.json` y `/diagnostics` devuelven 404. |
| D-10 | Costes: `min-instances=0`, `max-instances` bajo, alerta de presupuesto en facturación, topes de la 03b activos y registro **cerrado** al inicio. Para la demo y el vídeo se sube temporalmente a `min-instances=1` con `--cpu-boost`. |
| D-11 | Imágenes etiquetadas con el SHA del commit (nunca `latest` para desplegar). Política de limpieza de Artifact Registry (conserva las 5 últimas). |
| D-12 | El job de despliegue solo corre en `push` a `main`, tras CI verde, y **no repite los E2E** (el CI ya tarda ~40 min). Fallback manual `make gcp-deploy` si se agotan los minutos de Actions. |

## 3. Arquitectura

```
Navegador ──HTTPS──> moveeasy-web (Next.js, Cloud Run)
                          │  rewrite /api/*  (mismo origen)
                          ▼
                     moveeasy-api (FastAPI, Cloud Run) ──> Gemini (API key)
                          │
                          └──> Supabase Postgres + pgvector (session pooler)

Secretos: Secret Manager ──(--set-secrets)──> moveeasy-api
Migraciones: Cloud Run Job moveeasy-migrate (misma imagen que la API)
CI/CD: GitHub Actions ──OIDC/WIF──> sa-moveeasy-deploy ──> Artifact Registry + Cloud Run
```

## 4. Identidades y permisos

| Identidad | Roles | Dónde |
|---|---|---|
| `sa-moveeasy-runtime` | `roles/secretmanager.secretAccessor` | Solo sobre cada secreto necesario |
| `sa-moveeasy-deploy` | `roles/run.developer` | Proyecto |
| | `roles/artifactregistry.writer` | Solo repo `moveeasy` |
| | `roles/iam.serviceAccountUser` | Solo sobre `sa-moveeasy-runtime` |
| Principal WIF (repo) | `roles/iam.workloadIdentityUser` | Solo sobre `sa-moveeasy-deploy` |

`--allow-unauthenticated` requiere `run.admin`. Se aplica **una vez a mano** en el primer despliegue; el CI no lo necesita después.

## 5. Secretos y configuración

- **Secret Manager** (se montan con `--set-secrets`): clave de Gemini, cadena de conexión a Supabase (contraseña codificada en URL), secreto(s) JWT/firmado de la spec 03, secreto del captcha de la 03c. La lista exacta sale del inventario de Claude Code (`docs/despliegue-gcp.md`).
- **Variables no secretas** (`--set-env-vars`): entorno `pro`, modo de registro, tamaño de pool, topes de cuota de la 03b, orígenes permitidos, clave pública del captcha.
- **Build args del frontend:** solo URL de la API y claves públicas. Nunca secretos.
- **Variables de GitHub (no secrets):** `GCP_PROJECT_ID`, `GCP_REGION`, `GCP_WIF_PROVIDER`, `GCP_DEPLOY_SA`, `API_URL`. No son sensibles, y las restricciones están en GCP.

## 6. Reglas de negocio y operativas

| ID | Regla |
|---|---|
| RN-01 | El despliegue arranca en `push` a `main` con CI verde. Nunca en `pull_request`, y nunca con `pull_request_target`. |
| RN-02 | Las acciones de terceros van fijadas por SHA de commit. Permisos del workflow: `contents: read` e `id-token: write`. |
| RN-03 | Orden: construir y subir imágenes (SHA) → ejecutar job de migración → desplegar API `--no-traffic --tag=sha-<corto>` → smoke API → promover API → construir web con `API_URL` → desplegar web `--no-traffic` → smoke web → promover web. |
| RN-04 | Smoke API: `/health/live` 200, `/health/ready` 200 (BD alcanzable), `/docs`, `/openapi.json`, `/diagnostics` 404, un endpoint privado sin token 401. Smoke web: `/` 200, `/login` 200, `/api/health/live` vía rewrite 200, cabeceras de seguridad y CSP presentes. |
| RN-05 | Ningún secreto en imagen, build args, logs ni salida del CI. |
| RN-06 | **Presupuesto de conexiones:** `max-instances × (pool_size + max_overflow)` de la API + 3 de reserva (job de migración, ingesta, tu local) ≤ 15. Propuesta: 2 instancias × 4 = 8, más reserva, queda holgado incluso con la revisión nueva solapada durante el rollout. Claude Code verifica los valores reales de la 05a/07. |
| RN-07 | **IP real del cliente:** hay que calibrar los *hops* de proxy de confianza (Google Front End → web → rewrite → API). Se verifica empíricamente enviando una cabecera `X-Forwarded-For` falsa: el rate limiter no debe usarla. |
| RN-08 | Rollback: `gcloud run services update-traffic --to-revisions=<REV_ANTERIOR>=100`. Documentado y probado una vez. |
| RN-09 | Logs JSON a Cloud Logging. Nunca se registran secretos, fotos ni contenido de los mensajes del chat. |
| RN-10 | En producción el registro arranca en modo **cerrado**. Las cuentas de pruebas y del TFM se crean con el script de la 03c contra Supabase. Se abre con captcha solo tras validar los dominios del captcha. |
| RN-11 | El backend corre como usuario no-root, escucha en `$PORT` y arranca con los flags de proxy de RN-07. El frontend usa `output: 'standalone'`. |
| RN-12 | CI añade `pip-audit` y `npm audit` (fallo a partir de severidad alta). |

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
| R-08 | Evasión del rate limit falsificando `X-Forwarded-For`. | A04 / A07 | RN-07, CA-15. |
| R-09 | Dependencias o imagen con CVEs. | A06 | RN-12, imagen slim no-root. |
| R-10 | Migración destructiva con la revisión anterior aún sirviendo. | A04 / A08 | D-07 (expandir/contraer), rollback RN-08. |
| R-11 | Cookie de refresh sin `Secure` o con esquema mal detectado tras el proxy. | A02 / A07 | Flags explícitos, CA-11. |
| R-12 | SSE del chat bufferizado o cortado por el proxy o el timeout. | Disponibilidad | CA-13, `compress: false` si hace falta, `--timeout=300`. |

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
| CL-08 | El build de web sin `API_URL` | Falla con mensaje explícito. |
| CL-09 | La limpieza de Artifact Registry borra la imagen de la revisión previa | Se conservan las 5 últimas. Los rollbacks usan revisiones recientes. |
| CL-10 | Gemini devuelve 429 (límite del plan gratuito) | Se mapea como en la 03b (error genérico controlado). Se verifica en pro. |
| CL-11 | Cold start en la primera petición | Aceptable en uso normal. Para demo, D-10. |

## 9. Criterios de aceptación

**Identidad y secretos**
- **CA-01**: No existe ninguna clave JSON de SA en el repo ni en los secrets de GitHub.
- **CA-02**: Ambos servicios corren con `sa-moveeasy-runtime`. Ninguno con la SA por defecto de Compute.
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
- **CA-11**: Login desde el navegador: cookie de refresh `HttpOnly`, `Secure`, `SameSite=Strict`. El refresh tras caducidad funciona.
- **CA-12**: Análisis de una foto real con Gemini (cuenta TFM): resultado correcto y la cuota baja.
- **CA-13**: El chat transmite por SSE de forma progresiva a través del front, con RAG respondiendo con la base ya ingestada.
- **CA-14**: El PDF de etiquetas se genera y descarga en Cloud Run (memoria suficiente).
- **CA-15**: Una cabecera `X-Forwarded-For` falsa no evade el rate limit.
- **CA-16**: Con registro cerrado, un alta nueva se rechaza. La cuenta TFM entra.
- **CA-17**: Tras un despliegue, `pg_stat_activity` muestra ≤ 10 conexiones de la app.
- **CA-18**: Existe alerta de presupuesto en facturación.
- **CA-19**: `docs/despliegue-gcp.md` y el README recogen URLs, rollback, variables y credenciales de la cuenta de pruebas (cuenta de demo con cuota limitada).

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
export REGION="europe-southwest1"
export GH_REPO="TU_USUARIO/moveeasy"
export AR_REPO="moveeasy"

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
gcloud iam service-accounts create sa-moveeasy-runtime --display-name="MoveEasy runtime"
gcloud iam service-accounts create sa-moveeasy-deploy  --display-name="MoveEasy deploy (GitHub Actions)"

export SA_RUNTIME="sa-moveeasy-runtime@${PROJECT_ID}.iam.gserviceaccount.com"
export SA_DEPLOY="sa-moveeasy-deploy@${PROJECT_ID}.iam.gserviceaccount.com"

gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:$SA_DEPLOY" --role="roles/run.developer"

gcloud artifacts repositories add-iam-policy-binding $AR_REPO --location=$REGION \
  --member="serviceAccount:$SA_DEPLOY" --role="roles/artifactregistry.writer"

gcloud iam service-accounts add-iam-policy-binding $SA_RUNTIME \
  --member="serviceAccount:$SA_DEPLOY" --role="roles/iam.serviceAccountUser"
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
for S in gemini-api-key database-url jwt-secret captcha-secret; do   # ajusta a tu inventario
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
1. Repo → Settings → Secrets and variables → Actions → **Variables**: `GCP_PROJECT_ID`, `GCP_REGION`, `GCP_WIF_PROVIDER`, `GCP_DEPLOY_SA` (= `$SA_DEPLOY`). `API_URL` se añade tras el primer despliegue.
2. Activa la protección de `main` si no la tienes (PR obligatorio, CI verde).
3. Ejecuta `scripts/gcp/first-deploy.sh` (lo genera el Prompt 1). Crea el job de migración y los dos servicios con `--allow-unauthenticated`, y se detiene para pedirte confirmación antes de cada acción sobre GCP.
4. Obtén la URL de la API y guárdala como variable `API_URL`:
```bash
gcloud run services describe moveeasy-api --region=$REGION --format='value(status.url)'
```
5. Si usas captcha: añade la URL del frontend (`*.run.app`) a los dominios permitidos de tu proveedor de captcha.
6. Haz un push trivial a `main` (por ejemplo un cambio de README) y comprueba que el pipeline despliega solo (CA-05).

### E. Verificación
1. Lanza el **Prompt 2** (sección 11): documentación y bloque de pruebas manuales.
2. Ejecuta el bloque nuevo de `docs/pruebas-manuales.md` en la URL real (usa la siguiente letra libre tras las que ya tienes).
3. Para grabar el vídeo o la demo: sube a `min-instances=1` el día antes y bájalo después.
```bash
gcloud run services update moveeasy-api --region=$REGION --min-instances=1 --cpu-boost
gcloud run services update moveeasy-api --region=$REGION --min-instances=0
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
   moveeasy-migrate), deploy --no-traffic con tag, smoke tests, promoción y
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

- **[A] D-07:** migraciones con Cloud Run Job. Si prefieres lanzarlas siempre a mano desde local (como hoy), se elimina el job y el paso del pipeline, a costa de un paso manual en cada despliegue con cambios de esquema.
- Asumo que tu repo es el que ejecuta el CI (con minutos limitados). Si es privado, los minutos de Actions son un riesgo real: de ahí D-12.
- Los nombres de secretos del ejemplo (`gemini-api-key`, `database-url`, `jwt-secret`, `captcha-secret`) son orientativos. Manda el inventario real de Claude Code.
- No hay staging (decisión previa): por eso el rollout `--no-traffic` con smoke tests es obligatorio.
