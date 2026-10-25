#!/usr/bin/env bash
# Smoke de la imagen web de producción (CI y local). Sin secretos reales.
#   docker build -t moveeasy-web:ci frontend && bash scripts/web_smoke.sh moveeasy-web:ci
# Comprueba (spec 04, RN-10..RN-12, CA-13, CA-16): no-root, sin npm ni .env*, salida standalone,
# CSP con nonce y cabeceras, /diagnostics y /health/* 404, sin source maps públicos y que el
# frontend arranca sin la API (la API caída da 503, nunca un error con detalles), que envía HSTS y que
# lee la URL de la API EN EJECUCIÓN (la misma imagen habla con dos APIs distintas: spec 05b CA-21/CA-22).
set -euo pipefail

IMAGE="${1:-moveeasy-web:ci}"
PORT="${SMOKE_PORT:-13001}"
NAME="moveeasy-web-smoke-$$"

fail() { echo "SMOKE WEB FALLÓ: $*" >&2; exit 1; }
STUB_PIDS=()
cleanup() {
  docker rm -f "$NAME" "$NAME-a" "$NAME-b" >/dev/null 2>&1 || true
  for pid in "${STUB_PIDS[@]:-}"; do [ -z "$pid" ] || kill "$pid" >/dev/null 2>&1 || true; done
}
trap cleanup EXIT

echo "1/5 usuario, ficheros y herramientas"
uid="$(docker run --rm --entrypoint id "$IMAGE" -u)"
[ "$uid" != "0" ] || fail "la imagen corre como root"
if docker run --rm --entrypoint sh "$IMAGE" -c 'ls -A /app | grep -q "^\.env"'; then
  fail "hay ficheros .env* dentro de la imagen"
fi
for tool in npm npx yarn corepack; do
  if docker run --rm --entrypoint sh "$IMAGE" -c "command -v $tool" >/dev/null 2>&1; then
    fail "la imagen runtime trae $tool"
  fi
done
docker run --rm --entrypoint sh "$IMAGE" -c 'test -f /app/server.js' || fail "no hay salida standalone (server.js)"
if docker run --rm --entrypoint sh "$IMAGE" -c 'find /app/.next/static -name "*.map" | grep -q .'; then
  fail "hay source maps públicos en .next/static"
fi

echo "2/5 arranque (con una API inexistente)"
docker run -d --name "$NAME" -p "127.0.0.1:${PORT}:3001" -e API_INTERNAL_URL=http://127.0.0.1:1 "$IMAGE" >/dev/null
for _ in $(seq 1 30); do
  curl -fs -o /dev/null "http://127.0.0.1:${PORT}/login" && break
  sleep 1
done
curl -fs -o /dev/null "http://127.0.0.1:${PORT}/login" || fail "el frontend no arrancó"

echo "3/5 cabeceras de seguridad y CSP"
headers="$(curl -s -D - -o /dev/null "http://127.0.0.1:${PORT}/login")"
echo "$headers" | grep -qi '^x-content-type-options: nosniff' || fail "falta X-Content-Type-Options"
echo "$headers" | grep -qi '^referrer-policy:' || fail "falta Referrer-Policy"
echo "$headers" | grep -qi '^permissions-policy:' || fail "falta Permissions-Policy"
echo "$headers" | grep -qi '^strict-transport-security: max-age=31536000; includeSubDomains' \
  || fail "falta Strict-Transport-Security (max-age=31536000; includeSubDomains)"
csp="$(echo "$headers" | grep -i '^content-security-policy:' || true)"
[ -n "$csp" ] || fail "falta la CSP"
echo "$csp" | grep -q "frame-ancestors 'none'" || fail "la CSP no tiene frame-ancestors 'none'"
echo "$csp" | grep -q "script-src 'self' 'nonce-" || fail "la CSP no usa nonce en script-src"
if echo "$csp" | grep -qE "unsafe-inline|unsafe-eval"; then fail "la CSP de pro admite unsafe-inline o unsafe-eval"; fi

echo "4/5 rutas que no existen en pro y API caída"
code="$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:${PORT}/diagnostics")"
[ "$code" = "404" ] || fail "/diagnostics devolvió $code (debe ser 404 en pro)"
code="$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:${PORT}/health/live")"
[ "$code" = "404" ] || fail "/health/live devolvió $code (el proxy de salud solo existe en dev)"
body="$(curl -s -w ' %{http_code}' "http://127.0.0.1:${PORT}/api/v1/users/me")"
echo "$body" | grep -q 'SERVICE_UNAVAILABLE.* 503$' || fail "con la API caída el proxy debe dar 503 SERVICE_UNAVAILABLE: $body"
if echo "$body" | grep -qE '127\.0\.0\.1|ECONNREFUSED'; then fail "el 503 revela detalles internos"; fi
echo "5/5 la URL de la API se lee en ejecución (misma imagen, dos APIs distintas)"
# APIs de prueba que se identifican con su cabecera x-stub. Con --network host el contenedor llega a
# 127.0.0.1 del anfitrión; el proxy reenvía las cabeceras de la respuesta de la API.
start_stub() {
  python3 - "$1" "$2" <<'PY' &
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

port, ident = int(sys.argv[1]), sys.argv[2]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'{"error":{"code":"UNAUTHORIZED","message":"stub"}}'
        self.send_response(401)
        self.send_header("content-type", "application/json")
        self.send_header("x-stub", ident)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


HTTPServer(("127.0.0.1", port), Handler).serve_forever()
PY
  STUB_PIDS+=("$!")
}
check_runtime_url() { # $1 sufijo del contenedor, $2 puerto web, $3 puerto de la API de prueba, $4 identificador
  start_stub "$3" "$4"
  docker run -d --name "$NAME-$1" --network host -e PORT="$2" -e API_INTERNAL_URL="http://127.0.0.1:$3" "$IMAGE" >/dev/null
  for _ in $(seq 1 30); do
    curl -fs -o /dev/null "http://127.0.0.1:$2/login" && break
    sleep 1
  done
  seen="$(curl -s -D - -o /dev/null "http://127.0.0.1:$2/api/v1/users/me" | tr -d '\r' | grep -i '^x-stub:' || true)"
  echo "$seen" | grep -qi "^x-stub: $4$" || fail "la imagen no usó API_INTERNAL_URL de ejecución (esperaba x-stub: $4, obtuvo: '$seen')"
}
check_runtime_url a $((PORT + 1)) $((PORT + 11)) api-a
check_runtime_url b $((PORT + 2)) $((PORT + 12)) api-b
echo "SMOKE WEB OK ($IMAGE)"
