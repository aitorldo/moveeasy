#!/usr/bin/env bash
# Rollback de un servicio de Cloud Run (spec 05b RN-08): devuelve el 100 % del tráfico a la revisión
# anterior. Es un cambio de tráfico, no un redespliegue: tarda segundos (se imprime el tiempo, CA-07).
#
#   scripts/gcp/rollback.sh moveeasy-api            # a la revisión inmediatamente anterior a la que sirve
#   scripts/gcp/rollback.sh moveeasy-web <revisión> # a una revisión concreta
#   scripts/gcp/rollback.sh moveeasy-api --yes      # sin pedir confirmación (lo usa el pipeline)
#
# PROJECT_ID y REGION llegan por el entorno (o PROJECT_ID de `gcloud config`).
# Una migración no se deshace: las migraciones son siempre compatibles hacia atrás (expandir/contraer).
set -euo pipefail
# shellcheck source=scripts/gcp/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

SERVICE="${1:-}"
case "$SERVICE" in "$API_SERVICE" | "$WEB_SERVICE") ;; *) fail "uso: $0 $API_SERVICE|$WEB_SERVICE [revisión] [--yes]" ;; esac
shift
TARGET="" ASSUME_YES=0
for arg in "$@"; do
  case "$arg" in
    --yes) ASSUME_YES=1 ;;
    -*) fail "opción desconocida: $arg" ;;
    *) TARGET="$arg" ;;
  esac
done
require_project

SERVING="$(serving_revision "$SERVICE")"
[ -n "$SERVING" ] || fail "no se pudo determinar la revisión que sirve $SERVICE."
if [ -z "$TARGET" ]; then
  TARGET="$(previous_revision "$SERVICE" "$SERVING")"
  [ -n "$TARGET" ] || fail "no hay una revisión anterior a $SERVING: no hay a dónde volver."
fi
[ "$TARGET" != "$SERVING" ] || fail "$TARGET ya recibe el 100 % del tráfico."

log "Servicio:       $SERVICE ($PROJECT_ID, $REGION)"
log "Sirve hoy:      $SERVING"
log "Volver a:       $TARGET"
if [ "$ASSUME_YES" = 0 ]; then
  printf '¿Devolver el 100 %% del tráfico a %s? [y/N] ' "$TARGET"
  read -r answer || answer=n
  case "$answer" in y | Y | s | S | si | sí) ;; *) fail "cancelado." ;; esac
fi

start="$(date +%s)"
gc_run services update-traffic "$SERVICE" --to-revisions="$TARGET=100"
log "ROLLBACK OK: $SERVICE -> $TARGET en $(($(date +%s) - start)) s."
