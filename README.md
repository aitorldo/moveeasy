# MoveEasy

*Una mudanza es un caos de decisiones; MoveEasy la convierte en un plan.*

MoveEasy es un planificador inteligente de mudanzas con IA: a partir de fotos de las habitaciones calcula el volumen, las cajas y los materiales, genera un checklist por fases, estima un presupuesto y responde dudas con un asistente de chat. Es una aplicación web que también funciona en el móvil, cámara incluida.

Proyecto de fin de máster (TFM) del Máster en Desarrollo con IA de Big School.

## Demo y enlaces

- **Demo desplegada:** <!-- VERIFICAR: URL pública del frontend; hoy el acceso a los servicios de Cloud Run está cerrado -->
- [Guía de pruebas manuales](docs/pruebas-manuales.md): casos paso a paso de todas las funcionalidades.
- Despliegue en GCP: [inventario de variables y runbook](docs/despliegue-gcp.md) y [revisión de la fase 1](docs/despliegue-gcp-revision-fase1.md).
- Calibración: [fotos](docs/calibracion-fotos.md), [presupuesto](docs/calibracion-presupuesto.md) y [plantilla del tarifario](docs/plantilla-tarifario.md).
- Asistente: [evaluación de las herramientas del checklist](docs/evaluacion-asistente-checklist.md).
- UX: [situación actual](docs/ux-situacion-actual.md) y [propuesta de navegación](docs/ux-navegacion-propuesta.md).
- Otros: [auditoría de arquitectura](docs/auditoria/ARQUITECTURA-ACTUAL-MOVE-EASY.md), [PR del presupuesto](docs/pr-budget-estimate.md) y [PR del mapa de empresas](docs/pr-spec-11b-mapa-proveedores.md).
- [Specs](specs/): una por funcionalidad, ver el [índice](#metodología-desarrollo-guiado-por-especificaciones-sdd).

## Qué hace

- **Analizar.** Una foto de cada habitación se convierte en una lista de objetos (también los pequeños) con su volumen, sacado de un catálogo propio, y en un plan de cajas con su contenido y los objetos delicados. Lo que no está en el catálogo se marca para revisarlo. El inventario se edita a mano y la foto se puede hacer con la cámara del móvil.
- **Planificar.** Un checklist por fases que se ajusta a la fecha de la mudanza y etiquetas de cajas en PDF con un código QR.
- **Presupuestar.** Tres escenarios (empresa con embalaje, empresa solo transporte y por tu cuenta) a partir de los datos de la mudanza, y un mapa de empresas de mudanzas o de alquiler de furgonetas de la zona.
- **Asistente.** Un chat con RAG y herramientas de lectura sobre la mudanza activa (habitaciones, objetos, cajas y checklist). Es efímero: no guarda el historial.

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

<!-- CAPTURA: Inicio de un usuario sin mudanzas -->
<!-- CAPTURA: Habitación con el resultado del análisis -->
<!-- CAPTURA: Presupuesto con los tres escenarios -->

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

## Inicio rápido (local)

**Requisitos:** Docker con Compose v2 y `make`. Node.js y Chrome solo para `make e2e`. Probado en Linux; macOS y WSL no se han probado.

```bash
git clone <url-del-repositorio> && cd moveeasy
make dev        # frontend en :3000, API en :8000 con recarga y Postgres con pgvector; IA simulada
make help       # lista todos los comandos
```

`make dev` crea `.env.dev` la primera vez (a partir de `.env.example`, con contraseñas y `JWT_SECRET` aleatorios), aplica las migraciones y arranca. En dev el análisis de fotos usa un **fake** con respuestas fijas: no hace falta clave de Gemini.

- **Acceso:** abre `http://localhost:3000`. Comprueba la API con `curl http://localhost:8000/health/ready`.
- **Cuenta de pruebas:** `make seed-demo` crea un usuario de ejemplo con una mudanza (solo en dev; la contraseña se muestra al ejecutarlo o se fija con `MOVEEASY_DEMO_PASSWORD`). Para una cuenta propia: `make create-user EMAIL=<tu-email>`, que pide la contraseña por un prompt oculto.
- **Parar:** `make down` (no borra los datos) y `make clean` (borra el volumen de Postgres y `.env.dev`).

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

1. Arranca `make dev` y abre el túnel hacia el puerto del frontend (`:3000`) con ngrok. <!-- VERIFICAR: comando exacto de ngrok; no consta en el repo -->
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

Las variables `NEXT_PUBLIC_*` se **fijan en el build** del frontend, no en ejecución: viajan en el JavaScript público y nunca son secretos. Para que lleguen a producción hay que pasarlas como argumento de build de la imagen. <!-- VERIFICAR: el workflow de despliegue no pasa NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY al build; sin ella el mapa se degrada a un enlace a Google Maps -->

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
