#!/usr/bin/env bash
# Despliegue de las dos imágenes ya subidas a Artifact Registry (spec 05b RN-03). Lo ejecutan el
# workflow deploy.yml y `make gcp-deploy`: un solo flujo, dos formas de lanzarlo.
#
#   scripts/gcp/deploy.sh <imagen-api@sha256:...> <imagen-web@sha256:...> <sha-corto>
#
# Orden: migración -> API sin tráfico (etiqueta sha-<corto>) -> smoke API -> promover API -> web sin
# tráfico -> smoke web -> promover web -> verificación final (si falla, rollback del servicio).
# Si falla la migración no se despliega nada (CL-04); si falla un smoke no se promueve y el tráfico sigue
# en la revisión anterior (CL-03, CA-06); la revisión nueva queda etiquetada para diagnosticarla.
#
# Los servicios y el Job ya deben existir (primer despliegue: scripts/gcp/first-deploy.sh, CL-06). Este
# script no usa --allow-unauthenticated (requiere run.admin) y no toca secretos ni cuotas.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/gcp/lib.sh
source "$DIR/lib.sh"

[ "$#" -eq 3 ] || fail "uso: $0 <imagen-api> <imagen-web> <sha-corto>"
API_IMAGE="$1" WEB_IMAGE="$2" SHA="$3"
case "$API_IMAGE$WEB_IMAGE" in *@sha256:*@sha256:*) ;; *) fail "las imágenes se despliegan por digest (imagen@sha256:...)." ;; esac
[[ "$SHA" =~ ^[0-9a-f]{7,40}$ ]] || fail "el SHA corto no es válido: '$SHA'"
require_project
TAG="sha-${SHA}"

for service in "$API_SERVICE" "$WEB_SERVICE"; do
  gc_run services describe "$service" --format='value(metadata.name)' >/dev/null 2>&1 \
    || fail "el servicio $service no existe: ejecuta primero scripts/gcp/first-deploy.sh."
done

log "== 1/8 migración de la base de datos (Job $MIGRATE_JOB) =="
gc_run jobs deploy "$MIGRATE_JOB" --image "$API_IMAGE" --service-account "$SA_RUNTIME" \
  --set-secrets "DATABASE_URL=database-url:latest" \
  --command python --args=-m,moveeasy.infrastructure.persistence.migrate \
  --cpu 1 --memory 512Mi --max-retries 0 --task-timeout 300s \
  || fail "no se pudo actualizar el Job de migración. No se despliega nada."
gc_run jobs execute "$MIGRATE_JOB" --wait \
  || fail "la migración falló. No se despliega nada; el tráfico sigue en la revisión anterior."

log "== 2/8 API sin tráfico (etiqueta $TAG) =="
WEB_URL="$(service_url "$WEB_SERVICE")"
gc_run deploy "$API_SERVICE" --image "$API_IMAGE" --service-account "$SA_RUNTIME" \
  --no-traffic --tag "$TAG" "${API_RESOURCES[@]}" \
  --update-env-vars "APP_VERSION=${SHA},ALLOWED_ORIGINS=${WEB_URL}" \
  || fail "no se pudo desplegar la API."
API_TAG_URL="$(tag_url "$API_SERVICE" "$TAG")"
[ -n "$API_TAG_URL" ] || fail "la revisión etiquetada $TAG de la API no tiene URL."

log "== 3/8 smoke de la API en la revisión nueva =="
"$DIR/smoke.sh" api "$API_TAG_URL" \
  || fail "el smoke de la API falló: la revisión $TAG NO recibe tráfico (queda para diagnóstico)."

log "== 4/8 promover la API =="
gc_run services update-traffic "$API_SERVICE" --to-tags "${TAG}=100" || fail "no se pudo promover la API."
API_URL="$(service_url "$API_SERVICE")"

log "== 5/8 web sin tráfico (etiqueta $TAG, API_INTERNAL_URL=$API_URL) =="
gc_run deploy "$WEB_SERVICE" --image "$WEB_IMAGE" --service-account "$SA_WEB" \
  --no-traffic --tag "$TAG" "${WEB_RESOURCES[@]}" \
  --update-env-vars "API_INTERNAL_URL=${API_URL},WEB_TRUSTED_PROXY_HOPS=1" \
  || fail "no se pudo desplegar la web (la API nueva ya sirve tráfico)."
WEB_TAG_URL="$(tag_url "$WEB_SERVICE" "$TAG")"
[ -n "$WEB_TAG_URL" ] || fail "la revisión etiquetada $TAG de la web no tiene URL."

log "== 6/8 smoke de la web en la revisión nueva =="
"$DIR/smoke.sh" web "$WEB_TAG_URL" \
  || fail "el smoke de la web falló: la revisión $TAG NO recibe tráfico (la API nueva sí lo recibe)."

log "== 7/8 promover la web =="
gc_run services update-traffic "$WEB_SERVICE" --to-tags "${TAG}=100" || fail "no se pudo promover la web."

log "== 8/8 verificación final sobre las URLs públicas =="
"$DIR/smoke.sh" api "$API_URL" --quick || { "$DIR/rollback.sh" "$API_SERVICE" --yes; fail "verificación final de la API fallida: rollback hecho."; }
"$DIR/smoke.sh" web "$(service_url "$WEB_SERVICE")" --quick || { "$DIR/rollback.sh" "$WEB_SERVICE" --yes; fail "verificación final de la web fallida: rollback hecho."; }

log "DESPLIEGUE OK: commit $SHA"
log "  API: $API_URL"
log "  web: $(service_url "$WEB_SERVICE")"
