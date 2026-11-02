# MoveEasy: dev y pro en local con Docker (spec deployment §5). `make` sin argumentos = ayuda.
# dev y pro usan nombres de proyecto compose distintos (moveeasy-dev / moveeasy-pro), así que
# contenedores, redes y volúmenes no se pisan. Ningún target pide privilegios ni borra volúmenes salvo `clean`.

# make ejecuta las recetas con /bin/sh, que en Debian/Ubuntu es dash y NO soporta pipefail: sin esto,
# `cmd | otro` ocultaría el fallo de `cmd`. -e aborta en el primer error y -u en variables sin definir.
SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c

.DEFAULT_GOAL := help
.PHONY: help dev pro pro-supabase migrate-supabase db-check-supabase ingest ingest-supabase eval-assistant no-ingest-in-pro check-env-supabase seed-demo set-quota create-user create-user-pro no-create-user-in-pro web-lint web-test e2e api-types catalog-types down logs test lint clean deploy gcp-deploy check-docker check-env check-env-pro dev-env no-seed-in-pro no-set-quota-in-pro

DOCKER ?= docker
ENV    ?=
FORCE  ?=
ARGS   ?=
NPX    ?= npx

COMPOSE := $(DOCKER) compose -f docker-compose.yml
DEV     := $(COMPOSE) -p moveeasy-dev --env-file .env.dev --profile dev
PRO     := $(COMPOSE) -p moveeasy-pro --env-file .env.pro --profile pro
# pro contra Supabase (spec 05a): `.env.pro` y después `.env.supabase` (solo DATABASE_URL y
# MIGRATION_DATABASE_URL), que sobrescribe. Proyecto compose propio; no levanta Postgres local.
SUPA_ENV := --env-file .env.pro --env-file .env.supabase
SUPA     := $(COMPOSE) -p moveeasy-supabase $(SUPA_ENV) --profile supabase
SUPA_RUN := $(COMPOSE) -p moveeasy-supabase $(SUPA_ENV) --profile supabase-migrate
SUPA_INGEST := $(COMPOSE) -p moveeasy-supabase $(SUPA_ENV) --profile supabase-ingest
SUPA_CREATE_USER := $(COMPOSE) -p moveeasy-supabase $(SUPA_ENV) --profile supabase-create-user
CREATE_USER_MODULE := moveeasy.interfaces.cli.create_user
INGEST_MODULE := moveeasy.interfaces.cli.ingest_knowledge
EVAL_MODULE := moveeasy.interfaces.cli.evaluate_assistant
MIGRATE_MODULE := moveeasy.infrastructure.persistence.migrate
CHECK_MODULE   := moveeasy.infrastructure.persistence.check
REQUIRED_PRO := POSTGRES_PASSWORD DATABASE_URL GEMINI_API_KEY ALLOWED_ORIGINS JWT_SECRET ANALYSIS_DAILY_QUOTA_PER_USER ANALYSIS_GLOBAL_DAILY_CAP ASSISTANT_GLOBAL_DAILY_CAP

help: ## Muestra esta ayuda (objetivo por defecto)
	@echo "MoveEasy - comandos:"
	@grep -E '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-14s %s\n", $$1, $$2}'

dev: check-docker dev-env ## Levanta dev (frontend :3000, API :8000 con recarga + Postgres/pgvector, adaptadores fake). Crea .env.dev (con JWT_SECRET) y aplica las migraciones
	@$(DEV) up -d --build --wait || { echo "dev no arrancó. Mira los logs: make logs ENV=dev"; exit 1; }
	@echo "dev listo -> frontend http://localhost:3000 (diagnóstico: /diagnostics) · API http://localhost:8000 (docs: /docs, salud: /health/ready). Postgres solo en 127.0.0.1."

seed-demo: no-seed-in-pro check-docker dev-env ## Crea el usuario de prueba (demo@moveeasy.dev, solo en dev; en pro no existe)
	@$(DEV) run --rm --build -T -e MOVEEASY_DEMO_PASSWORD api-dev python -m moveeasy.interfaces.cli.seed_demo

# El email llega por entorno (SQ_EMAIL), no pegado en el texto de la receta: así ni una comilla ni un
# `;` en EMAIL pueden ejecutar nada en el shell. En producción el equivalente es el Job de
# administración (Fase B); aquí solo se toca la BD local de dev.
set-quota: export SQ_EMAIL := $(EMAIL)
set-quota: export SQ_LIMIT := $(LIMIT)
set-quota: export SQ_KIND := $(KIND)
set-quota: no-set-quota-in-pro check-docker dev-env ## Fija el override de cuota de un usuario en dev: make set-quota EMAIL=... LIMIT=n (0..1000) | EMAIL=... CLEAR=1 | KIND=assistant para la cuota del chat
	@usage="Uso: make set-quota EMAIL=<email> LIMIT=<0..1000> [KIND=assistant]   o   make set-quota EMAIL=<email> CLEAR=1 [KIND=assistant]"; \
	[ -n "$$SQ_EMAIL" ] || { echo "Falta EMAIL. $$usage"; exit 1; }; \
	case "$$SQ_KIND" in ""|analysis|assistant) ;; *) echo "KIND debe ser analysis o assistant. $$usage"; exit 1;; esac; \
	kind_arg=""; [ -z "$$SQ_KIND" ] || kind_arg="--kind $$SQ_KIND"; \
	if [ -n "$(CLEAR)" ]; then \
	  [ -z "$$SQ_LIMIT" ] || { echo "LIMIT y CLEAR son excluyentes. $$usage"; exit 1; }; \
	  $(DEV) run --rm --build -T api-dev python -m moveeasy.interfaces.cli.set_quota --email "$$SQ_EMAIL" --clear $$kind_arg; \
	else \
	  [ -n "$$SQ_LIMIT" ] || { echo "Falta LIMIT (o CLEAR=1). $$usage"; exit 1; }; \
	  $(DEV) run --rm --build -T api-dev python -m moveeasy.interfaces.cli.set_quota --email "$$SQ_EMAIL" --limit "$$SQ_LIMIT" $$kind_arg; \
	fi

# Alta de usuarios por el operador (spec 03c): funciona con el registro cerrado. El email llega por
# entorno (CU_EMAIL), no pegado en la receta. La contraseña NUNCA se pasa como argumento: el
# comando la pide por prompt oculto o la lee de MOVEEASY_NEW_USER_PASSWORD (`-e VAR` la hereda de tu
# shell sin ponerla en la línea de comandos).
create-user: export CU_EMAIL := $(EMAIL)
create-user: export CU_QUOTA := $(QUOTA)
create-user: no-create-user-in-pro check-docker dev-env ## Crea un usuario en la BD de dev (registro cerrado o abierto): make create-user EMAIL=<email> [QUOTA=<0..1000>]. Pide la contraseña por prompt oculto o usa MOVEEASY_NEW_USER_PASSWORD
	@[ -n "$$CU_EMAIL" ] || { echo "Falta EMAIL. Uso: make create-user EMAIL=<email> [QUOTA=<0..1000>]"; exit 1; }
	@quota_arg=""; [ -z "$$CU_QUOTA" ] || quota_arg="--daily-quota $$CU_QUOTA"; \
	$(DEV) run --rm --build -e MOVEEASY_NEW_USER_PASSWORD api-dev python -m $(CREATE_USER_MODULE) --email "$$CU_EMAIL" $$quota_arg

create-user-pro: export CU_EMAIL := $(EMAIL)
create-user-pro: export CU_QUOTA := $(QUOTA)
create-user-pro: check-docker check-env-supabase ## Crea un usuario en Supabase (pro): make create-user-pro EMAIL=<email> [QUOTA=<0..1000>]. Pide escribir 'pro' para confirmar; contraseña por prompt oculto o MOVEEASY_NEW_USER_PASSWORD
	@[ -n "$$CU_EMAIL" ] || { echo "Falta EMAIL. Uso: make create-user-pro EMAIL=<email> [QUOTA=<0..1000>]"; exit 1; }
	@quota_arg=""; [ -z "$$CU_QUOTA" ] || quota_arg="--daily-quota $$CU_QUOTA"; \
	$(SUPA_CREATE_USER) run --rm --build -e MOVEEASY_NEW_USER_PASSWORD create-user-supabase python -m $(CREATE_USER_MODULE) --environment pro --email "$$CU_EMAIL" $$quota_arg

pro: check-docker check-env-pro ## Levanta pro en local (frontend :3001, API :8080, imágenes runtime, sin /docs). Exige .env.pro relleno por ti
	@$(PRO) up -d --build --wait || { echo "pro no arrancó. Mira los logs: make logs ENV=pro"; exit 1; }
	@echo "pro listo -> frontend http://localhost:3001 · API http://localhost:8080 (sin /docs; salud: /health/ready)."

pro-supabase: check-docker check-env-supabase ## Levanta pro (:3001 y :8080) contra Supabase, sin Postgres local. Antes comprueba que la BD está migrada (make migrate-supabase CONFIRM=yes)
	@$(SUPA_RUN) run --rm --build -T migrate-supabase python -m $(MIGRATE_MODULE) --check || { echo "La BD de Supabase no está lista. Revisa make db-check-supabase y, si faltan migraciones, make migrate-supabase CONFIRM=yes"; exit 1; }
	@$(SUPA) up -d --build --wait || { echo "pro-supabase no arrancó. Mira los logs: docker compose -p moveeasy-supabase logs"; exit 1; }
	@echo "pro-supabase listo -> frontend http://localhost:3001 · API http://localhost:8080 (BD: Supabase)."

migrate-supabase: check-docker check-env-supabase ## Aplica las migraciones en Supabase (modifica la BD): make migrate-supabase CONFIRM=yes. Sin CONFIRM solo muestra el destino
	@$(SUPA_RUN) run --rm --build -T migrate-supabase python -m $(MIGRATE_MODULE) --show-target
	@[ "$(CONFIRM)" = yes ] || { echo "No se ha cambiado nada. Esto modifica la base de datos de arriba: repite con CONFIRM=yes"; exit 1; }
	@$(SUPA_RUN) run --rm -T migrate-supabase python -m $(MIGRATE_MODULE)

db-check-supabase: check-docker check-env-supabase ## Comprueba Supabase en solo lectura: TLS, versión, pgvector, revisión, RLS y Exposed schemas
	@$(SUPA_RUN) run --rm --build -T migrate-supabase python -m $(CHECK_MODULE)

ingest: no-ingest-in-pro check-docker dev-env ## Ingiere la base de conocimiento del asistente en la BD local de dev (embedder fake: en dev el RAG no es semántico). PRUNE=1 borra los documentos que ya no existen
	@$(DEV) run --rm --build -T api-dev python -m $(INGEST_MODULE) $(if $(PRUNE),--prune,)

ingest-supabase: check-docker check-env-supabase ## Ingiere el conocimiento en Supabase con embeddings reales de Gemini: make ingest-supabase CONFIRM=yes (muestra el destino enmascarado; se niega con el embedder fake)
	@$(SUPA_INGEST) run --rm --build -T ingest-supabase python -m $(INGEST_MODULE) --require-real-embedder --show-target
	@[ "$(CONFIRM)" = yes ] || { echo "No se ha cambiado nada. Esto escribe en la base de datos de arriba y llama a Gemini: repite con CONFIRM=yes"; exit 1; }
	@$(SUPA_INGEST) run --rm -T ingest-supabase python -m $(INGEST_MODULE) --require-real-embedder $(if $(PRUNE),--prune,)

# Evaluación MANUAL (spec 07a §12.4): embebe data/knowledge EN MEMORIA con Gemini real y no abre
# ninguna conexión a la BD (aunque el servicio de ingesta la tenga configurada). Reutiliza el servicio
# `ingest-supabase` por sus variables (clave de Gemini) y monta tests/eval, que no va en la imagen.
eval-assistant: check-docker check-env-supabase ## Evalúa la recuperación del asistente con embeddings reales de Gemini (en memoria, sin BD) y recomienda ASSISTANT_MIN_SIMILARITY. WITH_LLM=1 ejecuta también el agente y WITH_TOOLS=1 las preguntas con herramientas. Llama a Gemini
	@$(SUPA_INGEST) run --rm --build -T -v "$(CURDIR)/tests/eval:/app/tests/eval:ro" ingest-supabase python -m $(EVAL_MODULE) $(if $(WITH_LLM),--with-llm,) $(if $(WITH_TOOLS),--with-tools,)

WEB := $(DEV) run --rm --no-deps -T web-dev

web-lint: check-docker dev-env ## Frontend: ESLint y tsc --noEmit en el contenedor web-dev
	@$(WEB) npm run lint

web-test: check-docker dev-env ## Frontend: Vitest con cobertura (>= 80 % en lib/) en el contenedor web-dev. ARGS="..." para filtrar
	@$(WEB) npm test -- $(ARGS)

# Los límites por IP de la API (registro, refresh...) y la cuota diaria harían fallar una suite que
# crea decenas de usuarios: aquí se relajan SOLO para el e2e (variables del shell > .env.dev). La cuota
# queda en 3 para poder agotarla. `make dev` restablece los valores de .env.dev. Los límites de login
# por (email, IP) se dejan como están: el e2e los prueba. El registro se abre sin captcha (solo dev, spec 03c):
# la suite crea los usuarios por la UI y la API. Requiere Node.js en el host (y Chrome).
e2e: check-docker dev-env ## Playwright contra el stack de dev (relaja los límites de la API; luego `make dev` los restablece). Requiere Node.js y Chrome
	@command -v $(firstword $(NPX)) >/dev/null 2>&1 || { echo "make e2e necesita Node.js ($(NPX)) en el host."; exit 1; }
	@REGISTRATION_MODE=open CAPTCHA_PROVIDER=disabled RATE_LIMIT_REGISTER=1000/hour RATE_LIMIT_REFRESH=1000/minute RATE_LIMIT_ANALYZE=1000/minute \
	  RATE_LIMIT_ANALYZE_USER=1000/minute RATE_LIMIT_PACKING=1000/minute RATE_LIMIT_LOGIN_IP="1000/15 minutes" \
	  RATE_LIMIT_WRITE_USER=1000/minute RATE_LIMIT_WRITE_IP=1000/minute \
	  ANALYSIS_DAILY_QUOTA_PER_USER=3 $(DEV) up -d --build --wait || { echo "dev no arrancó. Mira los logs: make logs ENV=dev"; exit 1; }
	@cd frontend && $(NPX) playwright test --project=dev $(ARGS)
	@echo "e2e terminado. La API sigue con los límites del e2e: usa make dev para restablecer los de .env.dev."

api-types: check-docker dev-env ## Regenera frontend/src/lib/api/schema.d.ts desde el OpenAPI de la API en dev (requiere make dev)
	@$(WEB) env OPENAPI_URL=http://api-dev:8000/openapi.json npm run api-types

catalog-types: check-docker dev-env ## Regenera los ficheros generados del frontend: catálogo de objetos e ids de ayuda del asistente
	@$(WEB) npm run catalog-types

down: check-docker check-env ## Para y elimina los contenedores del entorno activo (ENV=dev|pro). NO borra volúmenes
	@done=0; \
	for env in dev pro supabase; do \
	  if [ -n "$(ENV)" ] && [ "$(ENV)" != "$$env" ]; then continue; fi; \
	  if [ -n "$$($(DOCKER) compose -p moveeasy-$$env ps -a -q)" ]; then \
	    $(DOCKER) compose -p moveeasy-$$env down || exit 1; done=1; \
	  fi; \
	done; \
	[ "$$done" = 1 ] || echo "No hay ningún entorno en marcha."

logs: check-docker check-env ## Sigue los logs del entorno activo (ENV=dev|pro si hay ambos)
	@target="$(ENV)"; \
	if [ -z "$$target" ]; then \
	  d=$$($(DOCKER) compose -p moveeasy-dev ps -a -q); \
	  p=$$($(DOCKER) compose -p moveeasy-pro ps -a -q); \
	  if [ -n "$$d" ] && [ -n "$$p" ]; then echo "Hay dev y pro en marcha: indica ENV=dev o ENV=pro."; exit 1; \
	  elif [ -n "$$d" ]; then target=dev; \
	  elif [ -n "$$p" ]; then target=pro; \
	  else echo "No hay ningún entorno en marcha. Arranca uno con make dev o make pro."; exit 1; fi; \
	fi; \
	$(DOCKER) compose -p moveeasy-$$target logs -f --tail=100

test: check-docker dev-env ## Ejecuta pytest en el contenedor dev (levanta db-dev: tests con Postgres real). Falla si la cobertura de domain+application < umbral (pyproject). ARGS="..." para filtrar
	@$(DEV) run --rm --build -T api-dev pytest $(ARGS)

lint: check-docker dev-env ## Ejecuta ruff, ruff format --check, lint-imports (Clean Architecture) y mypy en el contenedor dev
	@$(DEV) run --rm --build --no-deps -T api-dev sh -c "ruff check . && ruff format --check . && lint-imports --cache-dir /tmp/import_linter_cache && mypy"

clean: check-docker check-env ## Borra el volumen de Postgres y .env.dev (dev). Con ENV=pro solo su volumen. FORCE=1 sin preguntar
	@[ "$(ENV)" != supabase ] || { echo "No hay volumen que borrar: la BD está en Supabase y no se toca desde aquí."; exit 1; }
	@env="$(ENV)"; [ -n "$$env" ] || env=dev; \
	if [ "$$env" = dev ]; then what="el volumen de Postgres de dev Y el fichero .env.dev"; \
	else what="el volumen de Postgres de pro (.env.pro se conserva)"; fi; \
	if [ "$(FORCE)" != 1 ]; then \
	  printf "Esto borrará %s. ¿Continuar? [y/N] " "$$what"; read -r answer || answer=n; \
	  case "$$answer" in y|Y|yes|YES|s|S|si|sí) ;; *) echo "Cancelado."; exit 1;; esac; \
	fi; \
	$(DOCKER) compose -p moveeasy-$$env down -v --remove-orphans || exit 1; \
	if [ "$$env" = dev ]; then rm -f .env.dev; fi; \
	echo "Hecho."

deploy: ## (Fase B) No se usa: el despliegue manual es `make gcp-deploy`
	@echo "make deploy no se usa en la Fase B: el despliegue manual es 'make gcp-deploy' (spec 05b) y el automático lo hace el workflow deploy.yml. La puerta de despliegue sigue vigente: no se despliega a Cloud Run sin autenticación y rate limiting en los endpoints de análisis (RN-15). Ver specs/deployment.md §2.1."; exit 1

# Fallback manual del pipeline (spec 05b CL-07, D-23): mismo flujo que deploy.yml con TU usuario de gcloud y
# sin variables de GitHub. Exige git limpio, ejecuta make lint y make test, etiqueta con el SHA corto y
# despliega por digest (migración, sin tráfico, smoke, promoción). La URL de la API sale de `gcloud`.
# El primer despliegue (servicios aún inexistentes) es scripts/gcp/first-deploy.sh.
GCP_REGION ?= europe-southwest1
gcp-deploy: ## (Fase B) Despliegue manual a Cloud Run (lint, tests, build, migración, smoke y promoción). PROJECT_ID=... GCP_REGION=...
	@REGION="$(GCP_REGION)" bash scripts/gcp/local-deploy.sh

# --- Ayudas internas ------------------------------------------------------------------------------
check-docker:
	@command -v $(DOCKER) >/dev/null 2>&1 || { echo "Docker no está instalado o no está en el PATH (DOCKER=$(DOCKER))."; exit 1; }

no-set-quota-in-pro:
	@[ "$(ENV)" != pro ] || { echo "make set-quota solo actúa sobre dev. En producción se usa el Job de administración (Fase B)."; exit 1; }

no-create-user-in-pro:
	@[ "$(ENV)" != pro ] || { echo "make create-user solo actúa sobre dev. Para Supabase: make create-user-pro EMAIL=<email>."; exit 1; }

no-ingest-in-pro:
	@[ "$(ENV)" != pro ] || { echo "make ingest solo actúa sobre la BD de dev. Para Supabase: make ingest-supabase CONFIRM=yes."; exit 1; }

no-seed-in-pro:
	@[ "$(ENV)" != pro ] || { echo "seed-demo solo existe en dev: el usuario de prueba nunca se crea en pro."; exit 1; }

check-env:
	@case "$(ENV)" in ""|dev|pro|supabase) ;; *) echo "ENV debe ser dev, pro o supabase."; exit 1;; esac

# .env.dev se genera UNA vez desde .env.example con una contraseña aleatoria (URL-safe) y permisos 600.
# La contraseña pasa a awk por entorno, no por argumento: los argumentos se ven con `ps`.
# `|| true`: con pipefail, `tr` muere por SIGPIPE (141) cuando `head` ya tiene sus 32 caracteres.
# Prerrequisito "order-only" (|): nunca se regenera aunque .env.example cambie. Si regenerases la
# contraseña con el volumen de Postgres ya creado, la API dejaría de autenticarse: usa make clean.
.env.dev: | .env.example
	@umask 077; \
	pw=$$(LC_ALL=C tr -dc 'A-Za-z0-9' < /dev/urandom | head -c 32 || true); \
	[ "$${#pw}" -eq 32 ] || { echo "No se pudo generar la contraseña de Postgres."; exit 1; }; \
	PW="$$pw" awk '/^POSTGRES_PASSWORD=/ { print "POSTGRES_PASSWORD=" ENVIRON["PW"]; next } { print }' .env.example > .env.dev; \
	chmod 600 .env.dev; \
	echo "Creado .env.dev con una contraseña de Postgres aleatoria (permisos 600). No lo subas a git."

# JWT_SECRET (spec 03, RN-11): se genera una vez, aleatorio (64 caracteres), junto a la contraseña de
# Postgres. Si .env.dev ya existía sin él (o con la línea vacía) se completa SIN tocar lo demás:
# cambiar la contraseña de Postgres rompería el volumen, pero un JWT_SECRET nuevo solo cierra sesiones.
dev-env: .env.dev
	@if grep -Eq '^JWT_SECRET=.+' .env.dev; then exit 0; fi; \
	umask 077; \
	secret=$$(LC_ALL=C tr -dc 'A-Za-z0-9' < /dev/urandom | head -c 64 || true); \
	[ "$${#secret}" -eq 64 ] || { echo "No se pudo generar JWT_SECRET."; exit 1; }; \
	if grep -q '^JWT_SECRET=' .env.dev; then \
	  JW="$$secret" awk '/^JWT_SECRET=/ { print "JWT_SECRET=" ENVIRON["JW"]; next } { print }' .env.dev > .env.dev.tmp && mv .env.dev.tmp .env.dev; \
	else \
	  tail -c1 .env.dev | od -An -c | grep -q '\\n' || echo >> .env.dev; \
	  printf 'JWT_SECRET=%s\n' "$$secret" >> .env.dev; \
	fi; \
	chmod 600 .env.dev; \
	echo "Añadido JWT_SECRET aleatorio a .env.dev (permisos 600)."

# .env.pro NUNCA se genera: lo rellenas tú (claves reales). Se comprueban los nombres, jamás los valores.
check-env-pro:
	@[ -f .env.pro ] || { echo "Falta .env.pro. Créalo con: cp .env.example .env.pro, rellena $(REQUIRED_PRO) y protégelo con chmod 600 .env.pro"; exit 1; }
	@missing=""; for v in $(REQUIRED_PRO); do grep -Eq "^$$v=.+" .env.pro || missing="$$missing $$v"; done; \
	[ -z "$$missing" ] || { echo "Faltan en .env.pro:$$missing"; exit 1; }
	@[ -n "$$(find .env.pro -perm 600)" ] || { chmod 600 .env.pro; echo "Ajustados los permisos de .env.pro a 600 (contiene secretos)."; }

check-env-supabase:
	@[ -f .env.pro ] || { echo "Falta .env.pro (Gemini, JWT, cuotas...). Créalo como indica make pro."; exit 1; }
	@[ -f .env.supabase ] || { echo "Falta .env.supabase con DATABASE_URL (session pooler de Supabase, con ?sslmode=require) y MIGRATION_DATABASE_URL. Ver .env.example"; exit 1; }
	@grep -Eq "^DATABASE_URL=.+" .env.supabase || { echo "Falta DATABASE_URL en .env.supabase"; exit 1; }
	@missing=""; for v in $(REQUIRED_PRO); do grep -Eq "^$$v=.+" .env.pro .env.supabase || missing="$$missing $$v"; done; \
	[ -z "$$missing" ] || { echo "Faltan en .env.pro o .env.supabase:$$missing"; exit 1; }
	@for f in .env.pro .env.supabase; do [ -n "$$(find $$f -perm 600)" ] || { chmod 600 $$f; echo "Ajustados los permisos de $$f a 600 (contiene secretos)."; }; done
