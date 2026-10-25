#!/usr/bin/env bash
# Despliegue manual desde tu máquina (spec 05b CL-07, D-23): `make gcp-deploy`. Mismo flujo que el
# pipeline (scripts/gcp/deploy.sh), con tu usuario de gcloud y sin ninguna variable de GitHub.
#
# Antes de construir: árbol de git limpio, `make lint` y `make test`. La imagen se etiqueta con el SHA
# corto del commit y se despliega por digest. Requiere `gcloud auth login` con permisos de despliegue.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/gcp/lib.sh
source "$DIR/lib.sh"

command -v gcloud >/dev/null 2>&1 || fail "gcloud no está instalado o no está en el PATH."
command -v docker >/dev/null 2>&1 || fail "docker no está instalado o no está en el PATH."
require_project
require_clean_tree
SHA="$(short_sha)"
log "Proyecto $PROJECT_ID · región $REGION · commit $SHA"

run_local_checks
build_and_push "$SHA"
"$DIR/deploy.sh" "$API_IMAGE" "$WEB_IMAGE" "$SHA"
