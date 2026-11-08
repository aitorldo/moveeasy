# shellcheck shell=bash disable=SC2034  # las variables las usan los scripts que cargan esta librería
# Funciones y valores comunes de scripts/gcp/* (spec 05b). Se carga con `source`; no se ejecuta.
#
# Reglas:
#  - Ningún script lee variables de GitHub: PROJECT_ID y REGION llegan por el entorno (el workflow las
#    toma de la configuración del repositorio; en local salen de `gcloud config` y de los valores por defecto).
#  - La URL de la API se obtiene SIEMPRE con `gcloud run services describe` (spec 05b D-23).
#  - Nada de lo que imprimen estos scripts contiene secretos: solo nombres de secretos, nunca valores.

REGION="${REGION:-europe-southwest1}"
AR_REPO="${AR_REPO:-moveeasy}"
API_SERVICE="moveeasy-api"
WEB_SERVICE="moveeasy-web"
MIGRATE_JOB="moveeasy-migrate"

log() { printf '%s\n' "$*"; }
fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

require_project() {
  PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || true)}"
  [ -n "$PROJECT_ID" ] && [ "$PROJECT_ID" != "(unset)" ] \
    || fail "no hay proyecto de GCP: exporta PROJECT_ID o ejecuta 'gcloud config set project <id>'."
  SA_RUNTIME="sa-moveeasy-runtime@${PROJECT_ID}.iam.gserviceaccount.com"
  SA_WEB="sa-moveeasy-web@${PROJECT_ID}.iam.gserviceaccount.com"
  REGISTRY="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}"
  export PROJECT_ID SA_RUNTIME SA_WEB REGISTRY
}

# gcloud con proyecto y región fijos (los scripts nunca dependen de la configuración implícita).
gc_run() { gcloud run "$@" --project "$PROJECT_ID" --region "$REGION"; }

service_url() { gc_run services describe "$1" --format='value(status.url)'; }

# URL de la revisión etiquetada (--no-traffic --tag), a partir del estado del servicio.
tag_url() {
  gc_run services describe "$1" --format=json | python3 -c '
import json, sys
tag = sys.argv[1]
for entry in json.load(sys.stdin).get("status", {}).get("traffic", []):
    if entry.get("tag") == tag and entry.get("url"):
        print(entry["url"])
        break
' "$2"
}

# Revisión que hoy recibe tráfico (la primera con porcentaje > 0).
serving_revision() {
  gc_run services describe "$1" --format=json | python3 -c '
import json, sys
for entry in json.load(sys.stdin).get("status", {}).get("traffic", []):
    if entry.get("percent", 0) > 0 and entry.get("revisionName"):
        print(entry["revisionName"])
        break
'
}

# Revisión inmediatamente anterior (más antigua) a la que sirve hoy.
previous_revision() {
  local serving="$2"
  gc_run revisions list --service "$1" --format=json | SERVING="$serving" python3 -c '
import json, os, sys
items = json.load(sys.stdin)
meta = lambda r: r.get("metadata", {})
by_age = sorted(items, key=lambda r: meta(r).get("creationTimestamp", ""), reverse=True)
names = [meta(r).get("name") for r in by_age]
serving = os.environ["SERVING"]
if serving in names:
    older = names[names.index(serving) + 1:]
    if older:
        print(older[0])
'
}

# Solo https (o localhost para pruebas): el smoke y el rollback no aceptan otras URLs.
require_https_url() {
  case "$1" in
    https://?*|http://localhost*|http://127.0.0.1*) ;;
    *) fail "URL no válida (se exige https://): '$1'" ;;
  esac
}

# SHA corto del commit que se despliega: es la etiqueta de la imagen y de la revisión.
short_sha() { git rev-parse --short=7 HEAD; }

# Árbol limpio: lo que se despliega es exactamente un commit (sin cambios sin commitear ni ficheros nuevos).
require_clean_tree() {
  [ -z "$(git status --porcelain)" ] \
    || fail "hay cambios sin commitear (git status no está limpio). Haz commit o descártalos antes de desplegar."
}

# Lint y tests locales antes de construir (spec 05b D-23).
run_local_checks() {
  log "== make lint =="
  make lint
  log "== make test =="
  make test
}

# Construye y sube las dos imágenes con el SHA corto como etiqueta. Deja los digests en
# API_IMAGE y WEB_IMAGE (imagen@sha256:..., despliegue inmutable, D-22).
build_and_push() {
  local sha="$1" api_tag web_tag
  api_tag="${REGISTRY}/${API_SERVICE}:${sha}"
  web_tag="${REGISTRY}/${WEB_SERVICE}:${sha}"
  gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet
  docker build -t "$api_tag" .
  # La clave pública de Maps Embed se fija en el build (spec 05b D-28); vacía = el mapa degrada a un enlace.
  docker build --build-arg "NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY=${NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY:-}" -t "$web_tag" frontend
  docker push "$api_tag"
  docker push "$web_tag"
  API_IMAGE="$(docker inspect --format='{{index .RepoDigests 0}}' "$api_tag")"
  WEB_IMAGE="$(docker inspect --format='{{index .RepoDigests 0}}' "$web_tag")"
  case "$API_IMAGE$WEB_IMAGE" in *@sha256:*@sha256:*) ;; *) fail "no se obtuvo el digest de las imágenes." ;; esac
  export API_IMAGE WEB_IMAGE
}

# Recursos de Cloud Run (spec 05b D-14, D-10). Una sola definición para el pipeline y el despliegue manual.
API_RESOURCES=(--cpu 1 --memory 2Gi --concurrency 4 --min-instances 0 --max-instances 2 --timeout 300)
WEB_RESOURCES=(--cpu 1 --memory 512Mi --min-instances 0 --max-instances 2)

# Variables no secretas de la API que fija SOLO el primer despliegue. Los despliegues siguientes no las
# tocan (solo APP_VERSION y ALLOWED_ORIGINS): así un cambio manual, como el interruptor de emergencia
# (RN-15) o la calibración de TRUSTED_PROXY_HOPS, no se deshace en el siguiente despliegue.
api_baseline_env() {
  printf '%s' "APP_ENV=pro,REGISTRATION_MODE=closed,DB_POOL_SIZE=2,DB_MAX_OVERFLOW=1,TRUSTED_PROXY_HOPS=3,BUDGET_ALLOW_SYNTHETIC=true,ANALYSIS_DAILY_QUOTA_PER_USER=5,ANALYSIS_GLOBAL_DAILY_CAP=40,ASSISTANT_GLOBAL_DAILY_CAP=100,GEMINI_VISION_MODEL=gemini-3.5-flash-lite"
}
API_SECRETS="DATABASE_URL=database-url:latest,GEMINI_API_KEY=gemini-api-key:latest,JWT_SECRET=jwt-secret:latest"
