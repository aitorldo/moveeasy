# MoveEasy

*Una mudanza es un caos de decisiones; MoveEasy la convierte en un plan.*

MoveEasy es un planificador inteligente de mudanzas con IA: a partir de fotos de las habitaciones calcula el volumen, las cajas y los materiales, genera un checklist por fases, estima un presupuesto y responde dudas con un asistente de chat. Es una aplicación web que también funciona en el móvil, cámara incluida.

Proyecto de fin de máster (TFM) del Máster en Desarrollo con IA de Big School.

## Demo y enlaces del TFM

- **Aplicación desplegada:** <https://moveeasy-web-fiyjzj2uuq-no.a.run.app>. Es el frontend; la API solo se usa a través de él. Con el registro cerrado (el valor por defecto), hace falta una cuenta creada por el autor.
- **Presentación del TFM:** [PDF](docs/DocMoveEasy_TFM.pdf). <!-- URL_PRESENTACION -->
- **Vídeo demostrativo de la aplicación:** *Pendiente de añadir.* <!-- URL_VIDEO -->

## Enlaces

- [Guía de pruebas manuales](docs/pruebas-manuales.md): casos paso a paso de todas las funcionalidades.
- Despliegue en GCP: [inventario de variables y runbook](docs/despliegue-gcp.md) y [revisión de la fase 1](docs/despliegue-gcp-revision-fase1.md).
- Calibración: [fotos](docs/calibracion-fotos.md), [presupuesto](docs/calibracion-presupuesto.md) y [plantilla del tarifario](docs/plantilla-tarifario.md).
- Asistente: [evaluación de las herramientas del checklist](docs/evaluacion-asistente-checklist.md).
- Gasto en Gemini: [controles de coste y modo de emergencia](docs/controles-de-coste.md).
- UX: [situación actual](docs/ux-situacion-actual.md) y [propuesta de navegación](docs/ux-navegacion-propuesta.md).
- Otros: [auditoría de arquitectura](docs/auditoria/ARQUITECTURA-ACTUAL-MOVE-EASY.md), [PR del presupuesto](docs/pr-budget-estimate.md) y [PR del mapa de empresas](docs/pr-spec-11b-mapa-proveedores.md).
- [Specs](specs/): una por funcionalidad, ver el [índice](#metodología-desarrollo-guiado-por-especificaciones-sdd).

## Qué hace

- **Analizar.** Una foto de cada habitación se convierte en una lista de objetos (también los pequeños) con su volumen, sacado de un catálogo propio, y en un plan de cajas con su contenido y los objetos delicados. Lo que no está en el catálogo se marca para revisarlo. El inventario se edita a mano y la foto se puede hacer con la cámara del móvil.
- **Planificar.** Un checklist por fases que se ajusta a la fecha de la mudanza y etiquetas de cajas en PDF con un código QR.
- **Presupuestar.** Tres escenarios (empresa con embalaje, empresa solo transporte y por tu cuenta) a partir de los datos de la mudanza, y un mapa de empresas de mudanzas o de alquiler de furgonetas de la zona.
- **Asistente.** Un chat con RAG y herramientas de lectura sobre la mudanza activa (habitaciones, objetos, cajas y checklist). Es efímero: no guarda el historial.
- **Cuenta.** Registro e inicio de sesión, perfil y borrado de la cuenta con sus datos. Una persona puede tener varias mudanzas y cada una ve solo las suyas.

## Recorrido del usuario

Un usuario nuevo recorre la aplicación en este orden. Los nombres son los de las pantallas reales.

![Recorrido del usuario: nueve pasos desde crear la cuenta hasta el planificador, con el asistente de chat disponible en todas las pantallas y la IA marcada en el análisis de la foto](docs/diagramas/03-recorrido-usuario.png)

*Diagrama 3. Fuente editable: [03-recorrido-usuario.excalidraw](docs/diagramas/03-recorrido-usuario.excalidraw).*

1. **Crear cuenta** e **Iniciar sesión**. El registro está cerrado o abierto (con captcha) según la configuración.
2. **Inicio** y **Mis mudanzas**: se crea la mudanza.
3. **Datos de la mudanza**: fecha, municipio y planta de origen y destino, y ascensor. El resto de pantallas los comparten.
4. **Habitaciones** y **Habitación**: se añade una habitación y se sube una foto (*Hacer foto* en el móvil o *Elegir foto*).
5. **Análisis con IA**: Gemini detecta los objetos; lo no catalogado queda por revisar.
6. **Habitación**: se revisan y editan los objetos, se añaden otros a mano o se identifican los pendientes.
7. **Cajas y materiales**: volumen desde el catálogo, plan de cajas, objetos delicados y etiquetas en PDF con QR.
8. **Presupuesto**: se elige un escenario y se consulta el mapa de empresas o de alquiler de furgonetas.
9. **Planificador**: checklist por fases según la fecha.

El **asistente de chat** es un botón flotante presente en todas las pantallas. Un indicador de pasos orienta el orden de los cinco pasos de la mudanza (datos, habitaciones, cajas, presupuesto y planificador), pero nunca bloquea ninguno.

## Cómo funciona la IA

El principio de diseño es **la IA propone, las reglas calculan**.

- **Visión:** Gemini (vía Google AI Studio) identifica los objetos de la foto. No decide ningún volumen: este sale del catálogo propio del repositorio (`data/`), y los objetos que no están en él se marcan para revisarlos.
- **Cajas y presupuesto:** reglas deterministas del dominio (volumen, embalaje, tarifario). El plan de cajas se calcula bajo demanda a partir del inventario guardado.
- **Asistente:** orquestado con LangGraph. Recupera conocimiento con RAG sobre PostgreSQL con pgvector (embeddings de Gemini) y consulta con herramientas de solo lectura los datos de la mudanza activa.
- **Privacidad:** las fotos se descartan tras el análisis y antes se les quitan los metadatos (EXIF, GPS). El chat no se persiste.

## Arquitectura

![Arquitectura del stack: navegador, frontend Next.js, API FastAPI con Clean Architecture y sus módulos, IA con Gemini y LangGraph, PostgreSQL con pgvector en Supabase, controles de coste y plataforma](docs/diagramas/01-arquitectura-stack.png)

*Diagrama 1. Fuente editable: [01-arquitectura-stack.excalidraw](docs/diagramas/01-arquitectura-stack.excalidraw).*

La API sigue **Clean Architecture** y la dependencia siempre apunta hacia dentro (`domain` ← `application` ← `infrastructure` / `interfaces`). Un contrato de `import-linter` lo comprueba en cada ejecución del CI.

- **Dominio** (`src/moveeasy/domain`): reglas puras sin librerías externas (volumen, cajas, presupuesto, plan, etiquetas, contraseñas).
- **Casos de uso** (`application`): orquestan el dominio y definen los puertos (`Protocol`) que necesitan.
- **Infraestructura e interfaces** (`infrastructure`, `interfaces/api`): adaptadores (PostgreSQL con SQLAlchemy, Gemini, Pillow, ReportLab, seguridad) y la API FastAPI.

El navegador solo habla con el frontend, que reenvía `/api/*` a la API. El mapa de empresas es la excepción: es un iframe de Google Maps Embed que carga el propio navegador, sin pasar por la API.

## Stack tecnológico

Las versiones salen de `requirements.txt`, `requirements-dev.txt`, `frontend/package.json` y los `Dockerfile`.

| Capa | Tecnología | Versión | Para qué |
|---|---|---|---|
| API | Python | 3.11 | Lenguaje del backend |
| API | FastAPI + Uvicorn | 0.142 / 0.54 | API REST |
| API | Pydantic + pydantic-settings | 2.13 / 2.15 | Esquemas y configuración por variables de entorno |
| Datos | SQLAlchemy (async) + asyncpg + Alembic | 2.1 / 0.31 / 1.20 | Acceso a PostgreSQL y migraciones |
| Datos | PostgreSQL con pgvector | 17 en local; Supabase en pro | Datos y búsqueda vectorial del RAG |
| IA | google-genai (Gemini vía Google AI Studio) | 2.26 | Visión, texto y embeddings |
| IA | LangGraph | 1.2 | Orquestación del asistente |
| API | Pillow / ReportLab | 13 / 5.0 | Saneado de fotos / PDF de etiquetas con QR |
| Seguridad | argon2-cffi / PyJWT / limits | 25 / 2.15 / 5.8 | Contraseñas, tokens y límites de uso |
| Frontend | Next.js (App Router) + React | 16.4 / 19 | Interfaz web y proxy a la API |
| Frontend | TypeScript + Tailwind CSS | 5.9 / 4.3 | Tipado y estilos |
| Calidad | pytest, ruff, mypy, import-linter | 9.1 / 0.16 / 2.4 / 2.15 | Tests, lint, tipos y contratos de arquitectura |
| Calidad | Vitest, Playwright, axe-core | 5.0 / 1.63 / 4.13 | Tests de frontend, E2E y accesibilidad |
| Plataforma | Docker (Python 3.11 y Node 24 en las imágenes), GitHub Actions, Cloud Run, Artifact Registry, Secret Manager | | Contenedores, CI/CD y producción |

## Estructura del proyecto

```text
moveeasy/
├── src/moveeasy/                  # Backend (Python 3.11), por capas de Clean Architecture
│   ├── domain/                    #   Reglas puras: volumen, cajas, presupuesto, plan, etiquetas, contraseñas
│   ├── application/               #   Casos de uso y puertos (Protocol); subpaquetes assistant, budget, planner, profile
│   ├── infrastructure/            #   Adaptadores: Gemini, Pillow, ReportLab, seguridad, configuración
│   │   └── persistence/           #     SQLAlchemy, repositorios y migraciones de Alembic (migrations/versions)
│   ├── interfaces/
│   │   ├── api/                   #   API FastAPI: routers/, esquemas, límites de uso, seguridad
│   │   └── cli/                   #   Comandos: create_user, seed_demo, set_quota, ingest_knowledge...
│   └── main.py                    #   Punto de entrada de la API
├── tests/
│   ├── unit/                      # Dominio, aplicación y scripts
│   ├── integration/               # API y persistencia contra PostgreSQL real
│   ├── architecture/              # Contratos de arquitectura y de documentación
│   └── eval/, data/               # Preguntas de evaluación del asistente y tarifario ficticio de pruebas
├── frontend/                      # Next.js (App Router) + React + TypeScript + Tailwind
│   ├── src/app/                   #   Rutas: login, registro y zona privada (moves, account...)
│   ├── src/features/              #   Pantallas por funcionalidad (rooms, budget, planner, assistant...)
│   ├── src/lib/                   #   Cliente de la API, sesión, inventario, fotos y utilidades
│   ├── src/components/            #   Componentes compartidos (shell, modales, estados vacíos)
│   ├── e2e/                       #   Pruebas de Playwright
│   └── public/                    #   Imágenes e iconos
├── data/                          # Catálogo de volúmenes, reglas de cajas, tarifario ficticio, municipios,
│                                  #   catálogo de tareas del planificador y base de conocimiento del asistente
├── specs/                         # Una especificación por funcionalidad y el plan de trabajo
├── docs/                          # Guías, calibraciones, auditoría y diagramas (docs/diagramas)
├── scripts/                       # Utilidades; scripts/gcp contiene el despliegue y el rollback
├── .github/workflows/             # ci.yml (pull requests) y deploy.yml (push a main)
├── Makefile                       # Todos los comandos (make help)
├── docker-compose.yml, Dockerfile # Entornos dev y pro
├── .env.example                   # Variables de entorno documentadas, sin secretos
└── pyproject.toml, requirements*.txt
```

## Inicio rápido (local)

**Requisitos:** Docker con Compose v2 y `make`. Node.js y Chrome solo para `make e2e`. Probado en Linux; macOS y WSL no se han probado.

```bash
git clone git@github.com:Aitorldo/moveeasy.git && cd moveeasy
make dev        # frontend en :3000, API en :8000 con recarga y Postgres con pgvector; IA simulada
make help       # lista todos los comandos
```

`make dev` crea `.env.dev` la primera vez (a partir de `.env.example`, con contraseñas y `JWT_SECRET` aleatorios), aplica las migraciones y arranca. En dev el análisis de fotos usa un **fake** con respuestas fijas: no hace falta clave de Gemini.

- **Acceso:** abre `http://localhost:3000`. Comprueba la API con `curl http://localhost:8000/health/ready`.
- **Cuenta de pruebas:** `make seed-demo` crea un usuario de ejemplo con una mudanza (solo en dev; la contraseña se muestra al ejecutarlo o se fija con `MOVEEASY_DEMO_PASSWORD`). Para una cuenta propia: `make create-user EMAIL=<tu-email>`, que pide la contraseña por un prompt oculto.
- **Parar:** `make down` (no borra los datos) y `make clean` (borra el volumen de Postgres y `.env.dev`).
- **Puertos y salud:** dev usa `:3000` (frontend) y `:8000` (API); pro, `:3001` y `:8080`. La API expone `/health/live` y `/health/ready`. Las variables de dev van en `.env.dev` (lo crea `make dev`) y las de pro en `.env.pro` (lo rellenas tú).
- **Otros comandos:** `make logs` sigue los logs, `make api-types` y `make catalog-types` regeneran los ficheros generados del frontend, y `make set-quota EMAIL=<email> LIMIT=<0..1000>` fija la cuota de un usuario en dev ([controles de coste](docs/controles-de-coste.md)).

**Modo pro contra Supabase.** Ejecuta la API y el frontend con las imágenes de producción en local (`:8080` y `:3001`), con Gemini real y la base en Supabase por *session pooler*. Necesita `.env.pro` y `.env.supabase` (fuera de git).

```bash
make db-check-supabase                # comprueba TLS, pgvector, revisión y RLS (solo lectura)
make migrate-supabase CONFIRM=yes     # aplica las migraciones
make ingest-supabase CONFIRM=yes      # ingesta la base de conocimiento del asistente
make pro-supabase                     # levanta pro contra Supabase
make create-user-pro EMAIL=<tu-email> # alta de una cuenta (el registro público está cerrado)
```

Detalle en la [guía de pruebas manuales](docs/pruebas-manuales.md) y en [specs/05a-supabase-pro-local.md](specs/05a-supabase-pro-local.md).

**Prueba desde el móvil con un túnel (ngrok).** No hay modo LAN: Docker publica solo en `127.0.0.1`, así que el móvil entra por un túnel HTTPS temporal hacia el frontend.

1. Arranca `make dev` y abre el túnel hacia el puerto del frontend (`:3000`) con ngrok.
2. Añade el dominio del túnel, sin `https://` ni puerto, a `WEB_ALLOWED_DEV_ORIGINS` en `.env.dev` y reinicia con `make dev`. Si no, el frontend se queda en «Cargando…».
3. Con captcha activo, el dominio va también en `CAPTCHA_ALLOWED_HOSTNAMES`.
4. Abre el dominio desde el móvil y prueba la cámara, la subida de fotos y la experiencia móvil. En dev el análisis es simulado; con Gemini real solo en el modo pro.

En pro el túnel es temporal: deja el registro en `closed`, usa una cuenta de pruebas creada con el CLI y cierra el túnel al terminar.

## Configuración

Toda la configuración llega por variables de entorno (`pydantic-settings`); ningún secreto va en el repositorio. [`.env.example`](.env.example) lista todas con su comentario y [docs/despliegue-gcp.md](docs/despliegue-gcp.md) clasifica cuáles hay que fijar en la nube. Las principales:

| Nombre | Obligatoria | Descripción | Ejemplo ficticio |
|---|---|---|---|
| `DATABASE_URL` | pro | Conexión a PostgreSQL; en Supabase, la del *session pooler* con TLS | `postgresql://usuario:clave@host:5432/base?sslmode=require` |
| `MIGRATION_DATABASE_URL` | no | Conexión para migrar; si falta, se usa `DATABASE_URL` | `postgresql://usuario:clave@host:5432/base` |
| `GEMINI_API_KEY` | pro | Clave de Google AI Studio | `<tu-clave>` |
| `GEMINI_VISION_MODEL` | no | Modelo de visión. El valor por defecto (`gemini-2.5-flash`) ya no lo sirve Google a cuentas nuevas: fija el que uses | `gemini-3.5-flash-lite` |
| `ASSISTANT_LLM_MODEL` | no | Modelo del asistente | `gemini-3.5-flash-lite` |
| `JWT_SECRET` | sí | Clave de firma de los tokens (mínimo 32 bytes); `make dev` genera una | `<cadena-aleatoria>` |
| `ALLOWED_ORIGINS` | pro | Orígenes del frontend, separados por comas; en pro solo `https://` | `https://app.ejemplo.com` |
| `REGISTRATION_MODE` | no | `closed` (por defecto) u `open`; en pro, `open` exige captcha | `closed` |
| `CAPTCHA_PROVIDER`, `CAPTCHA_SITE_KEY`, `CAPTCHA_SECRET_KEY` | con registro abierto en pro | Captcha (Turnstile) | `turnstile`, `<clave>`, `<clave>` |
| `ANALYSIS_DAILY_QUOTA_PER_USER` | pro | Cuota diaria de análisis por usuario | `5` |
| `ANALYSIS_GLOBAL_DAILY_CAP` | pro | Tope global diario de análisis | `40` |
| `ASSISTANT_GLOBAL_DAILY_CAP` | pro | Tope global diario de mensajes del chat | `100` |
| `TRUSTED_PROXY_HOPS` | en la nube | Proxies de confianza delante de la API, para la IP del cliente | `3` |
| `WEB_TRUSTED_PROXY_HOPS` | en la nube | Lo mismo, delante del frontend | `1` |
| `API_INTERNAL_URL` | producción | URL base de la API que usa el proxy del frontend; se lee en ejecución | `http://localhost:8000` |
| `BUDGET_ALLOW_SYNTHETIC` | no | Permite el tarifario ficticio en pro | `true` |
| `NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY` | no | Clave pública de Google Maps Embed, restringida por *referrer* | `<clave-restringida>` |
| `WEB_ALLOWED_DEV_ORIGINS` | solo dev | Dominio del túnel de ngrok, sin esquema ni puerto | `mi-tunel.ejemplo.dev` |

Las variables `NEXT_PUBLIC_*` se **fijan en el build** del frontend, no en ejecución: viajan en el JavaScript público y nunca son secretos. Para que lleguen a producción hay que pasarlas como argumento de build de la imagen: el workflow de despliegue pasa la clave de Maps desde la variable de GitHub `GCP_MAPS_EMBED_KEY` y `make gcp-deploy` la lee del entorno. Sin ella, el mapa se degrada a un enlace a Google Maps.

## Pruebas y calidad

```bash
make test        # pytest con cobertura, en el contenedor dev (con Postgres real)
make lint        # ruff, ruff format --check, lint-imports (Clean Architecture) y mypy
make web-test    # Vitest con cobertura del frontend
make web-lint    # ESLint y tsc --noEmit
make e2e         # Playwright contra el stack de dev
```

- **Alcance (a fecha de la última recogida):** pytest recoge 4497 tests y Vitest ejecuta 1487 en 88 ficheros. `make test` exige una cobertura mínima de `domain` y `application` y Vitest un 80 % en `lib/`.
- **Postgres real:** los tests de integración crean y borran su propia base; nunca llaman a Gemini (el único test que sí lo hace está marcado `external` y excluido por defecto).
- **CI (`ci.yml`, en cada PR):** `lint` (ruff, mypy, import-linter), `test` (pytest), `security` (`pip-audit`), `docker` (build de las imágenes, Trivy y smoke test) y `web` (ESLint, `tsc`, Vitest, `next build`, `npm audit`, Trivy y smoke test).
- La guía de pruebas manuales, con casos que solo se ven en un navegador o en un móvil real, está en [docs/pruebas-manuales.md](docs/pruebas-manuales.md).

## Desarrollo, pruebas y despliegue

![Desarrollo, pruebas y despliegue: spec, Claude Code, rama, pruebas locales con make dev, make pro-supabase y ngrok, CI en GitHub Actions y despliegue automático a Cloud Run mediante Artifact Registry](docs/diagramas/02-desarrollo-despliegue.png)

*Diagrama 2. Fuente editable: [02-desarrollo-despliegue.excalidraw](docs/diagramas/02-desarrollo-despliegue.excalidraw).*

1. **Spec y rama.** Cada funcionalidad empieza con una spec en Markdown, preparada en el chat con Claude. Claude Code la implementa en una rama `feat/*` con commits pequeños (Conventional Commits).
2. **Pruebas locales.** `make test` y `make lint`, y la aplicación en `make dev` (todo en Docker, con la IA simulada) o en `make pro-supabase` (modo pro contra Supabase y Gemini reales). Para probar la cámara y la experiencia móvil se expone el entorno local con un túnel HTTPS temporal (ngrok).
3. **CI.** Cada pull request ejecuta `ci.yml` (lint, tests, seguridad, build y escaneo de las imágenes). Una PR **solo** ejecuta el CI.
4. **Despliegue automatizado.** Un push a `main` ejecuta `deploy.yml`: primero el CI completo y, solo si pasa, construye en paralelo las imágenes de la API y del frontend (etiquetadas con el SHA corto del commit), las sube a Artifact Registry y las despliega **por digest** en Cloud Run:
   - se aplica la migración de la base de datos (si falla, no se despliega nada);
   - la API se despliega sin tráfico, se prueba con un smoke test y se promueve; después, lo mismo con el frontend;
   - una verificación final sobre las URLs públicas devuelve el tráfico a la revisión anterior (rollback) si algo falla.
5. **Secretos y acceso.** El workflow se autentica en GCP con Workload Identity Federation, sin claves JSON, y solo para este repositorio y la rama `main`. Las variables de GitHub no son secretas; los secretos de la aplicación viven en Secret Manager y se montan en Cloud Run.

Los cambios que solo tocan `docs/`, `specs/` o ficheros `.md` no lanzan el despliegue. Si no hay cuota de Actions, `make gcp-deploy` ejecuta el mismo flujo desde tu máquina (exige árbol limpio y pasa antes `make lint` y `make test`). El rollback manual es `scripts/gcp/rollback.sh`. Detalle: [specs/05b-despliegue-gcp-fase-b.md](specs/05b-despliegue-gcp-fase-b.md) y [docs/despliegue-gcp.md](docs/despliegue-gcp.md).

## Metodología: desarrollo guiado por especificaciones (SDD)

Ninguna funcionalidad se programa sin su spec. El ciclo es: **spec en Markdown cerrada, Claude Code implementa, tests derivados de los criterios de aceptación, PR y CI**. Los tests citan el criterio de aceptación (`AC-xx` o `CA-xx`) que cubren, y cada tarea cierra con una sección de riesgos OWASP.

El estado refleja el código, no la cabecera de cada spec (varias conservan la etiqueta «Borrador» de cuando se escribieron). No existe la `14m`.

| Nº | Título | Estado |
|---|---|---|
| [00](specs/00-platform.md) | Platform (esqueleto, configuración, CI/CD) | Implementada |
| [01](specs/01-room-analysis.md) | Room Analysis (análisis de habitación por foto) | Implementada |
| [02](specs/02-box-calculation.md) | Box Calculation (cálculo de cajas y materiales) | Implementada |
| [03](specs/03-auth.md) | Autenticación y control de acceso | Implementada |
| [03b](specs/03b-cost-controls.md) | Controles de coste del análisis (cuota por defecto, override por usuario y tope global) | Implementada |
| [03c](specs/03c-registration-control.md) | Control de registro (cerrado/abierto), captcha y alta de usuarios por script | Implementada |
| [04](specs/04-frontend.md) | Frontend de validación (local) | Implementada |
| [05](specs/05-deploy-gcp.md) | Fase B, despliegue a Supabase y GCP | Sustituida por la 05b |
| [05a](specs/05a-supabase-pro-local.md) | `make pro` contra Supabase en local (antes de la Fase B) | Implementada |
| [05b](specs/05b-despliegue-gcp-fase-b.md) | Despliegue a GCP (Fase B), actualizada tras las specs 06–14 | Implementada (despliegue automatizado) |
| [06](specs/06-inventario-y-cajas.md) | Inventario por habitación, análisis ampliado y detalle de cajas | Implementada |
| [07a](specs/07a-assistant-chat-base.md) | Asistente de chat base (RAG + ayuda contextual de campos) | Implementada |
| [07b](specs/07b-assistant-read-tools.md) | Herramientas de lectura del asistente (habitaciones, objetos y cajas) | Implementada |
| [07c](specs/07c-assistant-checklist-tools.md) | Herramientas de lectura del asistente sobre el checklist | Implementada |
| [08](specs/08-box-labels-pdf.md) | Etiquetas de cajas y exportación a PDF | Implementada |
| [09](specs/09-move-planner.md) | Planificador de mudanza (checklist personalizado por fases) | Implementada |
| [10](specs/10-mobile-photo-capture.md) | Captura de fotos con la cámara del móvil | Implementada |
| [11](specs/11-budget-estimate.md) | Presupuesto orientativo de mudanza | Implementada |
| [11b](specs/11b-mapa-proveedores.md) | Mapa de empresas de mudanzas y alquiler de furgonetas (presupuesto) | Implementada |
| [12](specs/12-ux-navigation.md) | Navegación y flujo guiado (UX) | Implementada |
| [13](specs/13-datos-mudanza-decision.md) | Datos de la mudanza unificados y decisión en el presupuesto | Implementada |
| [14](specs/14-rediseno-visual.md) | Rediseño visual de MoveEasy (marco y plan por fases) | Marco del rediseño (implementado en 14a-14n) |
| [14a](specs/14a-colores-login.md) | Colores globales, tipografía, foco y pantalla de Login | Implementada |
| [14b-bis](specs/14b-bis-paleta-marca-identidad.md) | Paleta de marca e identidad (logo, iconos de app, favicon) | Implementada |
| [14b](specs/14b-iconos-imagenes.md) | Biblioteca visual: iconos e imágenes decorativas | Implementada |
| [14c](specs/14c-registro-cuenta.md) | Registro y Cuenta | Implementada |
| [14d-14e](specs/14d-14e-shell-inicio.md) | Shell de la app, Inicio y Mis mudanzas | Implementada |
| [14f](specs/14f-mis-mudanzas.md) | Mis mudanzas (`/moves`) | Implementada |
| [14g](specs/14g-datos-mudanza.md) | Datos de la mudanza (`/moves/[id]/details`, paso 1) | Implementada |
| [14h](specs/14h-habitaciones.md) | Habitaciones y Habitación (`/moves/[id]/rooms` y `/moves/[id]/rooms/[roomId]`, paso 2) | Implementada |
| [14i](specs/14i-cajas-materiales.md) | Cajas y materiales (`/moves/[id]/packing`, paso 3) | Implementada |
| [14j](specs/14j-presupuesto.md) | Presupuesto (`/moves/[id]/budget`, paso 4) | Implementada |
| [14k](specs/14k-planificador.md) | Planificador (`/moves/[id]/planner`, paso 5) | Implementada |
| [14l](specs/14l-asistente.md) | Asistente (lanzador, panel de chat, nuevo icono) | Implementada |
| [14n](specs/14n-primera-vez.md) | Primera vez (estados vacíos guiados e ilustraciones) | Implementada |
| [15](specs/15-readme-diagramas.md) | Reescritura del README y diagramas de Excalidraw | Esta documentación |
| [—](specs/deployment.md) | Entornos y despliegue (dev / pro) | Implementada (Fase A en local; la Fase B, en la 05b) |

## Decisiones de diseño y trade-offs

| Elegí | En lugar de | Porque |
|---|---|---|
| Google Maps Embed (iframe en modo búsqueda) | Places API | Coste mínimo: sin caché, sin tablas nuevas y sin llamadas del backend a Google ([spec 11b](specs/11b-mapa-proveedores.md)) |
| Catálogo propio de volúmenes | Volumen estimado por el LLM | El volumen es reproducible y revisable; la IA solo identifica objetos ([spec 01](specs/01-room-analysis.md)) |
| Gemini vía Google AI Studio con API key | Vertex AI | Decisión de la [spec de despliegue](specs/deployment.md); la integración va tras puertos, así que se puede sustituir |
| PostgreSQL en Supabase con pgvector | Cloud SQL | Decisión de la spec de despliegue: PostgreSQL con pgvector gestionado |
| Plan de cajas calculado bajo demanda | Plan de cajas persistido | Un plan guardado quedaría obsoleto al editar el inventario ([spec 06](specs/06-inventario-y-cajas.md)) |
| Chat efímero y servidor sin estado | Historial de chat persistido | El servidor no guarda mensajes; el historial lo mantiene el cliente y es compatible con Cloud Run multi-instancia ([spec 07a](specs/07a-assistant-chat-base.md)) |
| Refresh token opaco, con hash en BD y rotatorio | Token de larga duración sin estado | Las sesiones son revocables y se detecta la reutilización ([spec 03](specs/03-auth.md)) |
| Workload Identity Federation en el CI | Claves JSON de service account | Ninguna credencial de larga vida que se pueda filtrar ([spec 05b](specs/05b-despliegue-gcp-fase-b.md)) |
| API pública con el riesgo documentado | API privada con ID token | Menos piezas para el alcance del TFM; la IP del cliente se puede falsear llamando a la API directamente, y lo compensan el registro cerrado, las cuotas por usuario y el tope global ([spec 05b](specs/05b-despliegue-gcp-fase-b.md)) |

## Seguridad y privacidad

Solo se listan controles que existen en el código; cada spec cierra con su sección de riesgos OWASP.

- **Acceso:** registro **cerrado o abierto**, conmutable por configuración (`closed` por defecto); abierto en producción exige captcha. Contraseñas con Argon2id y mínimo de 12 caracteres.
- **Sesión:** el token de acceso vive solo en memoria y el de refresco en una cookie `HttpOnly`; es opaco, se guarda con hash, rota en cada uso y su **reutilización se rechaza** sin periodo de gracia.
- **Cuotas y límites** ([detalle](docs/controles-de-coste.md)): cuota diaria de análisis y de mensajes del chat por usuario, **tope global diario** de ambos, límites de peticiones por IP y por usuario, y bloqueo temporal de los intentos de login fallidos.
- **Datos:** las fotos se descartan tras el análisis y se les quitan los metadatos; el chat no se persiste; los registros de seguridad usan identificadores y el hash del email, nunca contraseñas ni tokens.
- **Navegador y red:** cabeceras de seguridad (CSP, HSTS en producción, `nosniff`, `frame-ancestors`), orígenes permitidos explícitos (en producción solo `https://`) y la API sin documentación pública.
- **Cadena de suministro:** `pip-audit` y `npm audit` en el CI, escaneo de las imágenes con Trivy, acciones de despliegue fijadas por SHA, sin claves de larga vida y un test que busca secretos en el repositorio.
- **Base de datos:** RLS activo en el esquema de la aplicación y esquema no expuesto en la API de datos de Supabase. Además, el aislamiento entre usuarios lo aplica el código de la aplicación (ver «Limitaciones»).

## Limitaciones conocidas y mejoras futuras

- **API pública.** La API de Cloud Run es accesible directamente. Quien la llame sin pasar por el frontend puede falsear la IP que ven los límites por IP, así que no son una barrera por sí solos. Es un riesgo aceptado y documentado ([spec 05b](specs/05b-despliegue-gcp-fase-b.md)): lo compensan el registro cerrado, las cuotas por usuario y el tope global. Mejora prevista: API privada con ID token.
- **Bloqueo de login.** Limita los intentos fallidos por IP y por email. Una variante adicional por cuenta afectaría a la disponibilidad del usuario legítimo y está sin decidir.
- **Base de datos y RLS.** La aplicación se conecta a la base de datos con una cuenta de permisos amplios que ignora RLS (la seguridad a nivel de fila de PostgreSQL, que limita qué filas ve cada usuario de la base de datos). RLS está activo en el esquema de MoveEasy y ese esquema no está expuesto en la API de datos de Supabase, de modo que nadie puede leer los datos saltándose la aplicación. Pero las consultas de la propia aplicación no pasan por esas reglas: que cada usuario vea solo sus mudanzas lo garantiza el código, que filtra por el propietario, y la base de datos no actúa como segunda barrera frente a un fallo de la aplicación. Mejora prevista: una cuenta de base de datos dedicada para la aplicación, con el mínimo privilegio (y otra para las migraciones), para que RLS también se aplique a las consultas de la aplicación.
- **Límites en memoria.** Cada instancia de la API cuenta por separado; con varias instancias el límite efectivo puede multiplicarse.
- **QR de las etiquetas.** Lleva un código opaco y no abre el detalle de la caja (no hay *deep link*).
- **Precios.** El tarifario y el catálogo de municipios del repositorio son **ficticios**: en el despliegue actual el presupuesto muestra «Datos de prueba: los importes NO son reales.». Para datos reales hay que recopilar el tarifario a mano con la [plantilla](docs/plantilla-tarifario.md).
- **Mapa de empresas.** Usa Google Maps Embed: los resultados los elige Google y MoveEasy no valida las empresas ni sus webs.
- **Escala.** Las cuotas de los planes de Gemini (AI Studio) y de Supabase que usa el proyecto marcan hoy la escala máxima.
- **Una foto por análisis.** El análisis de varias fotos de una misma habitación queda fuera de alcance.
- **Sin entorno de staging:** solo existe producción. Las pruebas con la cámara y los navegadores móviles reales son manuales.

## Contexto académico y autoría

Trabajo de fin de máster del Máster en Desarrollo con IA de Big School, 2026. Autor: Aitor.
