#!/usr/bin/env bash
# Primer despliegue (spec 05b CL-06): crea el Job de migración y los dos servicios. Es manual y lo ejecuta
# TU usuario de gcloud (hace falta run.admin por --allow-unauthenticated). Idempotente: lo que ya existe se
# omite, así que se puede repetir tras un fallo a medias.
#
# Imprime CADA comando gcloud antes de ejecutarlo. Los que modifican algo piden confirmación [y/N]; los de
# solo lectura (marcados «lectura») se ejecutan sin preguntar. No lee variables de GitHub: la URL de la API
# sale de `gcloud run services describe` (D-23).
#
# Requisitos previos (pasos B de la spec 05b): APIs activadas, Artifact Registry, las tres service accounts,
# los secretos database-url, gemini-api-key y jwt-secret con sus permisos, y el árbol de git limpio.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/gcp/lib.sh
source "$DIR/lib.sh"

# Ejecuta un comando de lectura: lo imprime (en stderr, para no mezclarse con lo que se captura) y lo
# ejecuta sin preguntar.
read_cmd() {
  printf '  (lectura) $ %s\n' "$*" >&2
  "$@"
}

# Ejecuta un comando que modifica algo: lo imprime y pide confirmación.
confirm_run() {
  printf '\n$ %s\n' "$*"
  printf '¿Ejecutar? [y/N] '
  local answer
  read -r answer || answer=n
  case "$answer" in
    y | Y | s | S | si | sí) "$@" ;;
    *) fail "cancelado por el usuario. Puedes repetir el script: lo ya creado se omite." ;;
  esac
}

# ¿Existe el recurso? Imprime el comando como los demás de lectura; descarta su salida.
exists() {
  printf '  (lectura) $ %s\n' "$*" >&2
  "$@" >/dev/null 2>&1
}

command -v gcloud >/dev/null 2>&1 || fail "gcloud no está instalado o no está en el PATH."
command -v docker >/dev/null 2>&1 || fail "docker no está instalado o no está en el PATH."
require_project
require_clean_tree
SHA="$(short_sha)"
log "Proyecto $PROJECT_ID · región $REGION · commit $SHA"

log ""
log "== Comprobaciones previas (solo lectura) =="
for sa in "$SA_RUNTIME" "$SA_WEB"; do
  read_cmd gcloud iam service-accounts describe "$sa" --project "$PROJECT_ID" --format='value(email)' >/dev/null \
    || fail "no existe la service account $sa (paso B4 de la spec)."
done
for secret in database-url gemini-api-key jwt-secret; do
  read_cmd gcloud secrets describe "$secret" --project "$PROJECT_ID" --format='value(name)' >/dev/null \
    || fail "no existe el secreto $secret (paso B6 de la spec)."
done
read_cmd gcloud artifacts repositories describe "$AR_REPO" --project "$PROJECT_ID" --location "$REGION" --format='value(name)' >/dev/null \
  || fail "no existe el repositorio de Artifact Registry $AR_REPO (paso B3)."

log ""
run_local_checks
log ""
log "== Imágenes (se construyen y suben con el SHA corto $SHA) =="
printf '¿Construir y subir las imágenes a %s? [y/N] ' "$REGISTRY"
read -r answer || answer=n
case "$answer" in y | Y | s | S | si | sí) build_and_push "$SHA" ;; *) fail "cancelado por el usuario." ;; esac

log ""
log "== Job de migración =="
if exists gcloud run jobs describe "$MIGRATE_JOB" --project "$PROJECT_ID" --region "$REGION"; then
  log "  $MIGRATE_JOB ya existe: se omite la creación."
else
  confirm_run gcloud run jobs create "$MIGRATE_JOB" --project "$PROJECT_ID" --region "$REGION" \
    --image "$API_IMAGE" --service-account "$SA_RUNTIME" --set-secrets "DATABASE_URL=database-url:latest" \
    --command python --args=-m,moveeasy.infrastructure.persistence.migrate \
    --cpu 1 --memory 512Mi --max-retries 0 --task-timeout 300s
fi
confirm_run gcloud run jobs execute "$MIGRATE_JOB" --project "$PROJECT_ID" --region "$REGION" --wait

log ""
log "== API =="
if exists gcloud run services describe "$API_SERVICE" --project "$PROJECT_ID" --region "$REGION"; then
  log "  $API_SERVICE ya existe: se omite la creación (usa make gcp-deploy para actualizarlo)."
else
  # ALLOWED_ORIGINS exige https y la URL de la web aún no existe: se pone un valor provisional y se corrige abajo.
  confirm_run gcloud run deploy "$API_SERVICE" --project "$PROJECT_ID" --region "$REGION" \
    --image "$API_IMAGE" --service-account "$SA_RUNTIME" --allow-unauthenticated "${API_RESOURCES[@]}" \
    --set-env-vars "$(api_baseline_env),APP_VERSION=${SHA},ALLOWED_ORIGINS=https://pendiente.invalid" \
    --set-secrets "$API_SECRETS"
fi
API_URL="$(read_cmd gcloud run services describe "$API_SERVICE" --project "$PROJECT_ID" --region "$REGION" --format='value(status.url)')"
[ -n "$API_URL" ] || fail "no se obtuvo la URL de la API."

log ""
log "== Web =="
if exists gcloud run services describe "$WEB_SERVICE" --project "$PROJECT_ID" --region "$REGION"; then
  log "  $WEB_SERVICE ya existe: se omite la creación."
else
  confirm_run gcloud run deploy "$WEB_SERVICE" --project "$PROJECT_ID" --region "$REGION" \
    --image "$WEB_IMAGE" --service-account "$SA_WEB" --allow-unauthenticated "${WEB_RESOURCES[@]}" \
    --set-env-vars "API_INTERNAL_URL=${API_URL},WEB_TRUSTED_PROXY_HOPS=1"
fi
WEB_URL="$(read_cmd gcloud run services describe "$WEB_SERVICE" --project "$PROJECT_ID" --region "$REGION" --format='value(status.url)')"
[ -n "$WEB_URL" ] || fail "no se obtuvo la URL de la web."

log ""
log "== Orígenes permitidos de la API =="
confirm_run gcloud run services update "$API_SERVICE" --project "$PROJECT_ID" --region "$REGION" \
  --update-env-vars "ALLOWED_ORIGINS=${WEB_URL}"

log ""
log "== Smoke (solo lectura) =="
"$DIR/smoke.sh" api "$API_URL"
"$DIR/smoke.sh" web "$WEB_URL"

log ""
log "PRIMER DESPLIEGUE OK"
log "  API: $API_URL"
log "  web: $WEB_URL"
log "Siguientes pasos: calibrar TRUSTED_PROXY_HOPS (spec 05b RN-07), añadir las URLs a los dominios del captcha si abres el registro y,"
log "para los despliegues siguientes, 'make gcp-deploy' o el push a main."
