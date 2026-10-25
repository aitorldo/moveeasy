#!/usr/bin/env bash
# Smoke test NO destructivo de un servicio de Cloud Run (spec 05b RN-04). Solo peticiones GET.
#
#   scripts/gcp/smoke.sh api <url>           comprobación completa de la API
#   scripts/gcp/smoke.sh web <url>           comprobación completa de la web
#   scripts/gcp/smoke.sh api <url> --quick   solo lo esencial (verificación tras promover)
#
# <url> es la de la revisión etiquetada (antes de promover) o la pública (después). Sale con 1 al
# primer fallo, con un mensaje que dice qué comprobación falló. Reintenta cada comprobación unas veces
# (arranque en frío): SMOKE_RETRIES (5) y SMOKE_SLEEP (5 s). No usa credenciales ni imprime secretos.
set -euo pipefail

CURL="${CURL:-curl}"
RETRIES="${SMOKE_RETRIES:-5}"
SLEEP="${SMOKE_SLEEP:-5}"

fail() { echo "SMOKE FALLÓ: $*" >&2; exit 1; }

usage() { echo "uso: $0 api|web <url-https> [--quick]" >&2; exit 2; }
[ "$#" -ge 2 ] || usage
KIND="$1"
BASE="${2%/}"
QUICK=0
[ "${3:-}" = "--quick" ] && QUICK=1
case "$KIND" in api | web) ;; *) usage ;; esac
case "$BASE" in
  https://?* | http://localhost* | http://127.0.0.1*) ;;
  *) fail "la URL debe ser https:// (recibida: '$BASE')" ;;
esac

HEADERS="$(mktemp)"
trap 'rm -f "$HEADERS"' EXIT

# GET (sigue redirecciones: `/` de la web redirige según la sesión). Imprime el código final y deja las
# cabeceras de la última respuesta en $HEADERS.
fetch() {
  : >"$HEADERS"
  "$CURL" -s -L --max-time 30 -o /dev/null -D "$HEADERS" -w '%{http_code}' "$BASE$1" || true
}

# expect <ruta> <código> : con reintentos (la primera petición puede pagar un arranque en frío).
expect() {
  local path="$1" want="$2" got="" try
  for try in $(seq 1 "$RETRIES"); do
    got="$(fetch "$path")"
    [ "$got" = "$want" ] && { echo "  ok  $path -> $want"; return 0; }
    [ "$try" -lt "$RETRIES" ] && sleep "$SLEEP"
  done
  fail "$path devolvió '$got' (se esperaba $want)"
}

# expect_header <ruta> <expresión sobre la cabecera, sin distinguir mayúsculas>
expect_header() {
  local path="$1" pattern="$2" code
  code="$(fetch "$path")"
  tr -d '\r' <"$HEADERS" | grep -qiE "$pattern" \
    || fail "$path (HTTP $code) no trae la cabecera '$pattern'"
  echo "  ok  $path cabecera $pattern"
}

echo "smoke $KIND $BASE"
if [ "$KIND" = "api" ]; then
  expect /health/live 200
  expect /health/ready 200 # la BD es alcanzable
  expect /api/v1/users/me 401 # endpoint privado sin token
  if [ "$QUICK" = 0 ]; then
    expect /docs 404
    expect /openapi.json 404
    expect_header /health/live '^x-content-type-options: nosniff'
    expect_header /health/live '^x-frame-options: deny'
  fi
else
  expect /login 200
  expect /api/v1/users/me 401 # el proxy llega a la API con la autenticación activa
  if [ "$QUICK" = 0 ]; then
    expect / 200
    expect /diagnostics 404
    expect_header /login '^x-content-type-options: nosniff'
    expect_header /login '^content-security-policy: .*frame-ancestors'
    expect_header /login '^strict-transport-security: max-age=31536000; includeSubDomains'
  fi
fi
echo "SMOKE OK ($KIND)"
