#!/usr/bin/env bash
# Smoke de la imagen runtime (CI y local). Sin secretos reales: solo valores falsos.
#   docker build -t moveeasy:ci . && bash scripts/docker_smoke.sh moveeasy:ci
# Comprueba: no-root, sin .env* ni dependencias de dev (RN-5), CA-4 (pro sin una variable
# obligatoria sale con código != 0 y la nombra sin imprimir valores) y CA-3 (pro en marcha:
# /docs 404, readiness 503 sin BD, todas las líneas de log en JSON).
set -euo pipefail

IMAGE="${1:-moveeasy:ci}"
PORT="${SMOKE_PORT:-18080}"
NAME="moveeasy-smoke-$$"

fail() { echo "SMOKE FALLÓ: $*" >&2; exit 1; }
cleanup() { docker rm -f "$NAME" >/dev/null 2>&1 || true; }
trap cleanup EXIT

echo "1/7 usuario, ficheros y dependencias"
uid="$(docker run --rm --entrypoint id "$IMAGE" -u)"
[ "$uid" != "0" ] || fail "la imagen corre como root"
if docker run --rm --entrypoint sh "$IMAGE" -c 'ls -A /app | grep -q "^\.env"'; then
  fail "hay ficheros .env* dentro de la imagen"
fi
if docker run --rm --entrypoint python "$IMAGE" -c 'import pytest' >/dev/null 2>&1; then
  fail "la imagen runtime trae dependencias de desarrollo (pytest)"
fi
# Sin herramientas de empaquetado: su setuptools vendoriza librerías con CVE y en producción no
# debe poder hacerse `pip install`.
for module in pip setuptools wheel; do
  if docker run --rm --entrypoint python "$IMAGE" -c "import $module" >/dev/null 2>&1; then
    fail "la imagen runtime trae $module"
  fi
done

echo "2/7 CA-4: pro sin GEMINI_API_KEY"
set +e
out="$(docker run --rm -e APP_ENV=pro \
  -e DATABASE_URL=postgresql://u:ci-secret-pw@db.invalid:5432/x?sslmode=require \
  -e ALLOWED_ORIGINS=http://localhost:3000 \
  -e ANALYSIS_DAILY_QUOTA_PER_USER=3 -e ANALYSIS_GLOBAL_DAILY_CAP=100 \
  -e ASSISTANT_GLOBAL_DAILY_CAP=200 \
  -e JWT_SECRET=ci-fake-jwt-secret-0123456789-abcdefghijklmnop "$IMAGE" 2>&1)"
code=$?
set -e
[ "$code" -ne 0 ] || fail "pro arrancó sin GEMINI_API_KEY"
echo "$out" | grep -q "GEMINI_API_KEY" || fail "el error no nombra GEMINI_API_KEY"
if echo "$out" | grep -q "ci-secret-pw"; then fail "el error imprime un valor secreto"; fi

echo "3/7 CA-4: sin APP_ENV"
set +e
out="$(docker run --rm "$IMAGE" 2>&1)"
code=$?
set -e
[ "$code" -ne 0 ] || fail "arrancó sin APP_ENV"
echo "$out" | grep -q "APP_ENV" || fail "el error no nombra APP_ENV"

echo "4/7 spec 03b CA-6: pro sin ANALYSIS_DAILY_QUOTA_PER_USER y ANALYSIS_GLOBAL_DAILY_CAP"
set +e
out="$(docker run --rm -e APP_ENV=pro \
  -e DATABASE_URL=postgresql://u:ci-secret-pw@db.invalid:5432/x?sslmode=require \
  -e GEMINI_API_KEY=AIza-fake-not-real \
  -e ALLOWED_ORIGINS=http://localhost:3000 \
  -e JWT_SECRET=ci-fake-jwt-secret-0123456789-abcdefghijklmnop "$IMAGE" 2>&1)"
code=$?
set -e
[ "$code" -ne 0 ] || fail "pro arrancó sin las variables de coste"
echo "$out" | grep -q "ANALYSIS_DAILY_QUOTA_PER_USER" || fail "el error no nombra ANALYSIS_DAILY_QUOTA_PER_USER"
echo "$out" | grep -q "ANALYSIS_GLOBAL_DAILY_CAP" || fail "el error no nombra ANALYSIS_GLOBAL_DAILY_CAP"
if echo "$out" | grep -q "ci-secret-pw"; then fail "el error imprime un valor secreto"; fi

echo "5/7 spec 07a RN-18: pro sin ASSISTANT_GLOBAL_DAILY_CAP"
set +e
out="$(docker run --rm -e APP_ENV=pro \
  -e DATABASE_URL=postgresql://u:ci-secret-pw@db.invalid:5432/x?sslmode=require \
  -e GEMINI_API_KEY=AIza-fake-not-real \
  -e ALLOWED_ORIGINS=http://localhost:3000 \
  -e ANALYSIS_DAILY_QUOTA_PER_USER=3 -e ANALYSIS_GLOBAL_DAILY_CAP=100 \
  -e JWT_SECRET=ci-fake-jwt-secret-0123456789-abcdefghijklmnop "$IMAGE" 2>&1)"
code=$?
set -e
[ "$code" -ne 0 ] || fail "pro arrancó sin ASSISTANT_GLOBAL_DAILY_CAP"
echo "$out" | grep -q "ASSISTANT_GLOBAL_DAILY_CAP" || fail "el error no nombra ASSISTANT_GLOBAL_DAILY_CAP"
if echo "$out" | grep -q "ci-secret-pw"; then fail "el error imprime un valor secreto"; fi

echo "6/7 spec 05a CA-3: pro con una BD externa sin TLS no arranca y no imprime la URL"
set +e
out="$(docker run --rm -e APP_ENV=pro \
  -e DATABASE_URL=postgresql://u:ci-secret-pw@db.invalid:5432/x \
  -e GEMINI_API_KEY=AIza-fake-not-real \
  -e ALLOWED_ORIGINS=http://localhost:3000 \
  -e ANALYSIS_DAILY_QUOTA_PER_USER=3 -e ANALYSIS_GLOBAL_DAILY_CAP=100 \
  -e ASSISTANT_GLOBAL_DAILY_CAP=200 \
  -e JWT_SECRET=ci-fake-jwt-secret-0123456789-abcdefghijklmnop "$IMAGE" 2>&1)"
code=$?
set -e
[ "$code" -ne 0 ] || fail "pro arrancó con una BD externa sin TLS"
echo "$out" | grep -q "DATABASE_URL" || fail "el error no nombra DATABASE_URL"
if echo "$out" | grep -q "ci-secret-pw\|db.invalid"; then fail "el error imprime la URL o su contraseña"; fi

echo "7/7 CA-3: pro en marcha con valores falsos"
docker run -d --name "$NAME" -p "127.0.0.1:${PORT}:8080" \
  -e APP_ENV=pro \
  -e DATABASE_URL=postgresql://u:ci-secret-pw@127.0.0.1:1/x \
  -e GEMINI_API_KEY=AIza-fake-not-real \
  -e JWT_SECRET=ci-fake-jwt-secret-0123456789-abcdefghijklmnop \
  -e ALLOWED_ORIGINS=http://localhost:3000 \
  -e ANALYSIS_DAILY_QUOTA_PER_USER=3 -e ANALYSIS_GLOBAL_DAILY_CAP=100 \
  -e ASSISTANT_GLOBAL_DAILY_CAP=200 \
  "$IMAGE" >/dev/null

for _ in $(seq 1 30); do
  curl -fsS "http://127.0.0.1:${PORT}/health/live" >/dev/null 2>&1 && break
  sleep 1
done
status() { curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:${PORT}$1"; }
[ "$(status /health/live)" = "200" ] || fail "/health/live no responde 200"
[ "$(status /docs)" = "404" ] || fail "/docs está abierto en pro"
[ "$(status /openapi.json)" = "404" ] || fail "/openapi.json está abierto en pro"
[ "$(status /health/ready)" = "503" ] || fail "/health/ready debería ser 503 sin BD"

if docker logs "$NAME" 2>&1 | grep -v '^{' | grep -q .; then
  fail "hay líneas de log que no son JSON en pro"
fi
if docker logs "$NAME" 2>&1 | grep -q -e "ci-secret-pw" -e "AIza-fake-not-real"; then
  fail "un secreto aparece en los logs"
fi

echo "SMOKE OK ($IMAGE)"
