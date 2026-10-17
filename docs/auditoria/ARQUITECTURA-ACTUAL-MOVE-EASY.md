# Auditoría de arquitectura actual de MoveEasy (base para el rediseño UX/UI)

| | |
|---|---|
| **Fecha** | 2026-10-14 |
| **Rama / commit auditado** | `main` @ `64e40bb` (incluye la spec 13 fusionada, PR #52) |
| **Árbol de trabajo** | Limpio salvo dos ficheros sin versionar (`docs/ux-navegacion-propuesta.md`, `docs/ux-situacion-actual.md`) y este informe |
| **Alcance** | Frontend, backend, API, persistencia, integraciones, seguridad, pruebas e infraestructura |
| **Modo** | Solo lectura. No se ha modificado código, configuración ni especificaciones. Único fichero creado: este informe (y el directorio `docs/auditoria/`) |

**Etiquetas de estado:** `CONFIRMADO` (visto en código/configuración ejecutable) · `PARCIAL` (existe pero incompleto o con condiciones) · `INFERIDO` (deducido de código o documentación, sin comprobación directa) · `NO DETERMINADO` (no se pudo establecer).

## Índice

1. [Método y límites de la auditoría](#1-método-y-límites-de-la-auditoría)
2. [Resumen ejecutivo](#2-resumen-ejecutivo)
3. [Arquitectura general](#3-arquitectura-general)
4. [Auditoría del frontend](#4-auditoría-del-frontend)
5. [Auditoría del backend](#5-auditoría-del-backend)
6. [Contratos de API y relación frontend-backend](#6-contratos-de-api-y-relación-frontend-backend)
7. [Modelo de datos y persistencia](#7-modelo-de-datos-y-persistencia)
8. [Flujo completo de una mudanza](#8-flujo-completo-de-una-mudanza)
9. [Limitaciones para la nueva UX/UI](#9-limitaciones-para-la-nueva-uxui)
10. [Seguridad, privacidad y accesibilidad](#10-seguridad-privacidad-y-accesibilidad)
11. [Pruebas y calidad](#11-pruebas-y-calidad)
12. [Infraestructura, configuración y despliegue](#12-infraestructura-configuración-y-despliegue)
13. [Especificaciones SDD y trazabilidad](#13-especificaciones-sdd-y-trazabilidad)
14. [Matriz de impacto del rediseño](#14-matriz-de-impacto-del-rediseño)
15. [Diagnóstico y recomendaciones](#15-diagnóstico-y-recomendaciones)
16. [Anexos](#16-anexos)

---

## 1. Método y límites de la auditoría

**Qué se hizo.** Lectura de `CLAUDE.md`, `frontend/AGENTS.md`, `specs/*`, `README.md`, `docs/*`, `Makefile`, `docker-compose.yml`, `Dockerfile`s, `.github/workflows/ci.yml`, `pyproject.toml`, `requirements*.txt`, `frontend/package.json`, el código de `src/moveeasy` y `frontend/src`, las migraciones y las pruebas (por nombre, estructura y contenido). Contraste de cada afirmación importante con el código.

**Única ejecución en esta fase.** Se importó la aplicación FastAPI (`create_app()`) con entorno `dev` y una clave ficticia para leer su esquema OpenAPI **en memoria** (sin base de datos, sin red, sin escribir nada). De ahí sale el inventario de endpoints del §6 (45 operaciones). Ese esquema es la fuente ejecutable de los contratos.

**No se ejecutó en esta fase:** `pytest`, `vitest`, `playwright`, `ruff`, `mypy`, `lint-imports`, `docker`, migraciones ni llamadas a servicios externos. Los resultados de pruebas que aparecen en el §11 son **observaciones hechas en la misma sesión de trabajo, antes de esta auditoría** (al implementar la spec 13), y se señalan como tales; no se han repetido ahora.

**Secretos.** Se buscaron patrones de claves/credenciales en los ficheros versionados sin reproducir valores. Solo aparecen credenciales **ficticias** de CI y tests (p. ej. la contraseña de servicio de Postgres del workflow y cadenas de ejemplo en documentación/tests). Los ficheros `.env`, `.env.dev`, `.env.pro` y `.env.supabase` existen en local, están ignorados por git (`.gitignore`: `.env`, `.env.*`, salvo `.env.example`) y **no se han abierto**. `CONFIRMADO` que no hay `.env` versionado; `NO DETERMINADO` que no haya ningún secreto en el historial de git (no se auditó el historial).

**Limitación general.** No se ha visto la interfaz renderizada en un navegador en esta fase. Las afirmaciones sobre aspecto, contraste real o comportamiento táctil se apoyan en código y en pruebas existentes.

---

## 2. Resumen ejecutivo

1. **Arquitectura sólida y coherente.** Backend FastAPI en Clean Architecture real (`domain` ← `application` ← `infrastructure`/`interfaces`), reforzada con contratos `import-linter` y tests de arquitectura. Frontend Next.js 16 / React 19 / Tailwind 4 con una capa de datos tipada (`openapi-typescript`) y un único punto de carga del estado del flujo (`MoveFlowProvider`).
2. **El producto está funcionalmente completo en su recorrido principal:** registro/login, mudanzas, habitaciones, objetos manuales y por IA (una foto por análisis), plan de cajas, etiquetas PDF, presupuesto (3 escenarios), planificador/checklist, asistente RAG con herramientas de lectura, cuenta con cuotas. Lo que **no** existe: persistencia de fotos, exportación de presupuesto/checklist, despliegue a producción (Fase B) y datos reales de tarifas/municipios (son sintéticos).
3. **El diseño visual es casi inexistente como sistema:** solo clases utilitarias Tailwind (`slate`/`blue`), sin tokens, sin tema, sin iconos (se usan glifos Unicode), sin tipografía propia, sin modo oscuro y con una sola utilidad de transición. Esto es **una ventaja** para el rediseño (no hay estilos que desmontar), pero implica construir el sistema visual desde cero.
4. **La restricción técnica más importante para la nueva UI es la CSP estricta:** `style-src 'self'` (sin estilos en línea), `img-src 'self' blob:` y `font-src 'self'`. Condiciona librerías de animación/gráficos que escriben `style=""`, fuentes y logos remotos.
5. **El orden del flujo es orientativo, no obligatorio**, y su estado se **deriva en el cliente** a partir de varias llamadas. No hay endpoint de progreso global. Tras la spec 13 el flujo tiene **5 pasos** (Datos de la mudanza → Habitaciones → Cajas → Presupuesto → Planificador).
6. **Varias de las ideas de la maqueta ya están resueltas** (elegir escenario y usarlo en el planificador; no repetir fecha/ascensores/modo; habitación unificada con pestañas Objetos/IA; tarjetas en móvil para objetos). Otras requieren solo frontend (navegación lateral/inferior, Inicio con progreso, gráficos), y unas pocas requieren backend (persistir fotos, `content_level`, progreso agregado).
7. **Deuda de coherencia documental/técnica detectada:** el contexto de ayuda del asistente quedó desfasado tras la spec 13 (la ruta `/moves/[id]/details` no existe en `field_help.json`); la spec 12 sigue hablando de 4 pasos; `PLAN_MOVEEASY.md` mezcla un plan genérico antiguo sin marcar con listas por spec ya cerradas; `CLAUDE.md` cita `slowapi` pero el código usa `limits`.

---

## 3. Arquitectura general

### 3.1 Tecnologías y versiones (fuente: `requirements.txt`, `frontend/package.json`, `Dockerfile`s, `docker-compose.yml`)

| Capa | Tecnología | Versión | Estado |
|---|---|---|---|
| Lenguaje backend | Python | 3.11 (imagen `python:3.11.16-slim-trixie`) | CONFIRMADO |
| API | FastAPI / Uvicorn | 0.142.2 / 0.54.0 | CONFIRMADO |
| Validación | Pydantic / pydantic-settings | 2.13.5 / 2.15.0 | CONFIRMADO |
| Persistencia | SQLAlchemy asyncio / asyncpg / Alembic | 2.1.3 / 0.31.0 / 1.20.0 | CONFIRMADO |
| Base de datos | PostgreSQL 17 con `pgvector` (imagen `pgvector/pgvector:pg17`); Supabase como destino previsto | — | CONFIRMADO (compose); Supabase en pro: PARCIAL (spec 05a, probado por el autor según el plan) |
| IA | `google-genai` (Gemini), LangGraph | 2.26.0 / 1.2.14 | CONFIRMADO |
| PDF | reportlab | 5.0.1 | CONFIRMADO |
| Imágenes | Pillow (saneado de fotos) | 12.3.0 | CONFIRMADO |
| Seguridad | argon2-cffi, PyJWT, `limits` (rate limiting propio) | 25.1.0 / 2.15.1 / 5.8.0 | CONFIRMADO |
| Frontend | Next.js (App Router) / React / TypeScript | 16.3.8 / 19.3.0 / 5.9.3 | CONFIRMADO |
| Estilos | Tailwind CSS (`@tailwindcss/postcss`) | 4.3.3 | CONFIRMADO |
| Pruebas FE | Vitest 5.0.3, Testing Library, MSW 2.15.0, Playwright 1.63.0, axe-core 4.13.0 | — | CONFIRMADO |
| Calidad | ruff, mypy, import-linter (backend); ESLint 9 + `tsc` (frontend) | — | CONFIRMADO |

Tamaño aproximado: ~25 900 líneas de Python en `src/`, 220 ficheros TS/TSX versionados en `frontend/src` (~13 900 líneas sin tests ni generados).

### 3.2 Estructura de carpetas relevante

```
CLAUDE.md                 instrucciones permanentes (SDD, Clean Architecture, OWASP)
src/moveeasy/
  domain/                 entidades, reglas puras (sin FastAPI/SQLAlchemy/red)
  application/            casos de uso + puertos (ABC). Subpaquetes: assistant/, budget/, planner/, profile/
  infrastructure/         adaptadores: persistence/ (modelos, repos, migraciones), gemini_*, pdf/, security/, config/
  interfaces/api/         routers, esquemas Pydantic, dependencias, errores, rate limiting
  interfaces/cli/         create_user, seed_demo, set_quota, ingest_knowledge, evaluate_assistant, ...
  main.py                 composition root (create_app)
frontend/src/
  app/                    rutas App Router (+ proxy.ts de Next para CSP/nonce)
  features/               pantallas y lógica por funcionalidad
  components/             app-shell + piezas compartidas (form, modal, confirm-dialog, live-status)
  lib/                    cliente API tipado, lógica pura (steps, breadcrumbs, budget, planner, profile...), sesión, seguridad
frontend/e2e/             Playwright (17 specs)
data/                     catálogos y datos versionados (volúmenes, reglas de cajas, tareas, tarifario, municipios, conocimiento RAG)
specs/                    especificaciones SDD (00–13) + PLAN_MOVEEASY.md
docs/                     guía de pruebas manuales, calibraciones, análisis UX previos
tests/{unit,integration,architecture}
.github/workflows/ci.yml  único workflow (CI; no hay CD)
```

### 3.3 Comunicación entre componentes

- El navegador solo habla con **Next.js** (mismo origen). Next reenvía `/api/*` y `/health*` al backend con un **proxy de runtime** (`frontend/src/app/api/[...path]/route.ts` + `lib/proxy/proxy.ts`): URL base fija `API_INTERNAL_URL` (solo servidor), solo prefijos permitidos, tope de cuerpo ~11 MB, sin saltos de ruta. `CONFIRMADO`.
- `frontend/src/proxy.ts` (equivalente al antiguo *middleware* de Next 16) genera el **nonce de CSP** por petición y corta `/diagnostics` si el build no lo habilita. `CONFIRMADO`.
- Servicios externos: **Gemini** (visión, LLM del asistente, embeddings) desde el backend; **Cloudflare Turnstile** (widget en el navegador solo en `/register` + verificación en backend); **Google Maps Embed** (iframe bajo demanda en el presupuesto, solo si hay clave pública). `CONFIRMADO`.
- No hay almacenamiento de objetos: las fotos **se descartan** tras el análisis (no existe tabla ni bucket de imágenes). `CONFIRMADO`.

### 3.4 Diagrama de arquitectura real

```mermaid
flowchart LR
  subgraph Browser["Navegador"]
    UI["Next.js App Router (React 19)\ntoken de acceso solo en memoria"]
  end
  subgraph Web["Contenedor web (Next standalone)"]
    PX["proxy.ts\nCSP con nonce"]
    RH["/api/[...path] route handler\nproxy de runtime (API_INTERNAL_URL)"]
  end
  subgraph Api["Contenedor API (FastAPI)"]
    IF["interfaces/api\nrouters + esquemas + límites"]
    AP["application\ncasos de uso + puertos"]
    DM["domain\nreglas puras"]
    INF["infrastructure\nadaptadores"]
  end
  DB[("PostgreSQL 17 + pgvector\nesquema moveeasy")]
  GEM["Gemini (google-genai)\nvisión · LLM · embeddings"]
  TS["Cloudflare Turnstile"]
  GM["Google Maps Embed\n(iframe, opcional)"]
  FILES["data/*.json·csv·md\ncatálogos, tarifario, municipios, conocimiento"]

  UI -->|HTML/JS| PX
  UI -->|"/api/v1/*"| RH --> IF --> AP --> DM
  AP -->|puertos| INF
  INF --> DB
  INF --> GEM
  INF --> FILES
  UI -. widget solo en /register .-> TS
  INF -. verificación servidor .-> TS
  UI -. iframe solo en Presupuesto .-> GM
```

### 3.5 Configuración, entornos y ejecución

- **Selección de adaptadores por entorno** en el composition root (`main.py`, `interfaces/assistant_wiring.py`): en `dev` se usan adaptadores *fake* (visión, LLM, embeddings) sin red ni claves; en `pro`, los reales. `application` no conoce el entorno. `CONFIRMADO`.
- **Variables de entorno** con `pydantic-settings` (`infrastructure/config/settings.py`), ~70 ajustes documentados en `.env.example` (límites, cuotas, tamaños, tarifario, captcha, asistente, zona horaria del planificador…). Los ficheros reales (`.env.dev`, `.env.pro`, `.env.supabase`) no se versionan. `CONFIRMADO`.
- **Ejecución local** (Makefile): `make dev` (web :3000, API :8000 con recarga, Postgres), `make pro` (imágenes de runtime, paridad con producción), `make test`, `make lint`, `make e2e`, `make seed-demo`, `make api-types`, `make catalog-types`. Todo corre en contenedores; requiere Docker. `CONFIRMADO`.
- **Despliegue a Cloud Run:** `make deploy` devuelve error a propósito (Fase B no implementada); el workflow no tiene CD. Ver §12. `CONFIRMADO`.

---

## 4. Auditoría del frontend

### 4.1 Tecnologías y estructura

| Elemento | Hallazgo | Dónde | Estado |
|---|---|---|---|
| Framework / build | Next 16.3.8 App Router, `output: "standalone"`, sin source maps públicos, `poweredByHeader: false` | `frontend/next.config.ts` | CONFIRMADO |
| Nota de versión | `frontend/AGENTS.md` avisa de que esta versión de Next tiene cambios incompatibles y remite a `node_modules/next/dist/docs/` | `frontend/AGENTS.md` | CONFIRMADO |
| Rutas y layouts | Grupo `(private)` con `RequireAuth` + `ProfileProvider`; layout de mudanza con `MoveFlowFrame` (stepper/avisos/Anterior-Siguiente) | `app/(private)/layout.tsx`, `app/(private)/moves/[id]/layout.tsx` | CONFIRMADO |
| Shell global | `AppShell` (cabecera, selector de mudanza, migas, menú) dentro de proveedores globales: `AppProvider` (sesión/API) → `NavigationGuardProvider` → `ProposalProvider` → `AssistantProvider`; el `AssistantWidget` está en el layout raíz | `app/layout.tsx`, `components/app-shell.tsx` | CONFIRMADO |
| Librerías visuales | **Ninguna** (ni UI kit, ni iconos, ni gráficos, ni animación). `package.json` solo tiene `next`, `react`, `react-dom` como dependencias de ejecución | `frontend/package.json` | CONFIRMADO |
| Estilos | Tailwind 4 por utilidades; `globals.css` solo contiene `@import "tailwindcss"`, el foco visible (`outline 3px #1d4ed8`) y la regla global `prefers-reduced-motion` | `app/globals.css` | CONFIRMADO |
| Tipografía / tema / tokens | Sin fuentes propias (pila del sistema), sin tema, sin tokens, **sin modo oscuro** (0 usos de `dark:`) | `app/layout.tsx`, `app/globals.css` | CONFIRMADO |
| Iconos | Glifos Unicode (`✔ ● ○ ⚠ ▾ ←`) con `aria-hidden` y texto equivalente | `features/navigation/stepper.tsx`, otros | CONFIRMADO |
| Animaciones | Una sola utilidad `transition/animate` en todo el código; `prefers-reduced-motion` desactiva animaciones globalmente | `app/globals.css` | CONFIRMADO |
| Estado global | React Context: sesión (`session-context`), mudanza activa/migas (`use-navigation-data` + `navigation-data-context`), estado de los pasos y perfil (`move-flow-provider`), guardia de cambios sin guardar (`navigation-guard`), propuestas de IA en memoria (`proposal-context`), asistente (`assistant-context`), cuota/perfil de usuario (`profile-context`). Sin Redux/Zustand/React Query | `features/*` | CONFIRMADO |
| Datos de servidor | Hook `useResource` (propio) en pantallas de presupuesto/planificador; `useBlock` en Inicio; `MoveFlowProvider` para el flujo. Sin caché compartida entre pantallas salvo `MoveFlowProvider` | `features/common/use-resource.ts`, `features/home/use-move-summary.ts` | CONFIRMADO |
| Cliente API | `createEndpoints()` sobre `ApiClient`; tipos generados con `openapi-typescript` en `lib/api/schema.d.ts` (~4 800 líneas) y alias en `lib/api/types.ts` | `lib/api/{client,endpoints,types,errors}.ts` | CONFIRMADO |
| Formularios | Sin librería: estado local por componente y validación en funciones puras (`lib/*/`), mensajes por código de error en `lib/api/errors.ts` | `features/*`, `lib/*` | CONFIRMADO |
| Autenticación | Token de acceso (15 min) **solo en memoria**; refresco con cookie `HttpOnly` (7 días, `SameSite=Lax`, ruta `/api/v1/auth`); refresco silencioso y expiración en `lib/session`; redirección a `/login?next=` con `safeNext` | `lib/session/*`, `features/auth/*`, `interfaces/api/cookies.py` | CONFIRMADO |
| Errores / notificaciones | `Alert` (región `aria-live="assertive"` siempre en el DOM), `LiveStatus` (`role="status"`, `polite`), `ConfirmDialog`/`Modal`; textos en español por código, nunca el mensaje crudo del servidor | `components/form.tsx`, `components/live-status.tsx`, `lib/api/errors.ts` | CONFIRMADO |
| Almacenamiento en cliente | `localStorage`: `moveeasy.lastMoveId`, `moveeasy.lastRoom:{moveId}`. `sessionStorage`: `moveeasy.proposal:{move}:{room}` (solo JSON de objetos, sin fotos). Todo envuelto en try/catch y limpiado al cerrar sesión | `lib/navigation/last-move.ts`, `lib/rooms/*` | CONFIRMADO |
| Responsive | Utilidades `md:`; stepper plegable en móvil («Paso N de 5»), barra de acciones fija abajo en móvil (`StepActions`, altura publicada en `--step-actions-h`), cabecera con menú plegable, `min-h-11` (44 px) en 28 ficheros | `features/navigation/*` | CONFIRMADO |
| Accesibilidad | Foco al `h1` al cambiar de paso (`use-focus-heading`), enlace «Saltar al contenido», patrón ARIA combobox/tabs, diálogos con foco atrapado, tests axe en Vitest y Playwright | `features/navigation`, `features/rooms/room-tabs.tsx`, `test/axe.ts`, `e2e/*` | CONFIRMADO |

### 4.2 Inventario de pantallas (rutas reales)

Convenciones: **FP** = flujo de pasos (stepper de 5 pasos + Anterior/Siguiente); «Carga/error/vacío» resume los estados implementados.

| Ruta | Componente principal | Propósito | Datos que necesita / llamadas API | Acciones | Entrada → salida | Estados | Grado | Limitaciones |
|---|---|---|---|---|---|---|---|---|
| `/login` | `features/auth/login-form.tsx` | Iniciar sesión | `POST auth/login`; `auth/refresh` al arrancar | Entrar; ir a registro | Pública; → `safeNext(next)` o `/` | Error por código, 429 con cuenta atrás | CONFIRMADO | Mensajes genéricos a propósito |
| `/register` | `register-screen.tsx` + `register-form.tsx` + Turnstile | Alta (modo cerrado/abierto + captcha) | `GET config/public`, `POST auth/register` | Registrar | Pública → `/login` | Cerrado / abierto / captcha / error | CONFIRMADO | CSP relajada solo aquí |
| `/` | `features/home/home-page.tsx` | Inicio: tutorial (sin mudanzas) o resumen de la activa + CTA «Continuar: {paso}» + cuota | `GET moves`, y para la activa: `GET moves/{id}`, `packing-plan`, `budget` (+`/profile`), `planner/progress` | Continuar, ver otras mudanzas, cuota | Tras login → cualquier paso | Por bloque: cargando/ausente/error con «Reintentar» | CONFIRMADO | Progreso global = solo % checklist; 5 peticiones paralelas |
| `/moves` | `features/moves/moves-page.tsx` | Listar, crear (nombre + fecha opcional), renombrar, borrar | `GET/POST moves`, `PATCH/DELETE moves/{id}` | CRUD con confirmación | → `/moves/{id}/details` al crear | Vacío / error / límite alcanzado | CONFIRMADO | Fecha opcional en el alta se duplica con «Datos de la mudanza» (mismo campo `move_date`) |
| `/moves/[id]` | `features/moves/move-entry.tsx` | Sin contenido: redirige al primer paso no completado | Datos del `MoveFlowProvider` | — | → paso recomendado | Cargando / 404 / error | CONFIRMADO | Con el perfil sin cargar no recomienda «Datos» |
| `/moves/[id]/details` (FP 1) | `features/profile/details-page.tsx` | **Datos de la mudanza**: fecha, origen, destino, cómo te mudas | `GET/PATCH moves/{id}/profile` (perfil del provider); `GET geo/municipalities` | Guardar; `?next=` seguro | Stepper / «Editar datos» → paso de origen | Cargando / error+reintentar / 404 / primera vez | CONFIRMADO | Ayuda del asistente no contemplada (ver §13) |
| `/moves/[id]/rooms` (FP 2) | `features/moves/rooms-page.tsx` | Tarjetas de habitaciones, alta con objetos iniciales, «Continuar en {habitación}» | `GET moves/{id}`, `POST moves/{id}/rooms`, `DELETE rooms/{id}`, import/update de objetos | Crear/borrar habitación | → habitación | Vacío / error / 404 | CONFIRMADO | — |
| `/moves/[id]/rooms/[roomId]` | `features/rooms/room-page.tsx` (+ tabs, switcher, proposal-panel…) | Pestañas **Objetos** y **Analizar con IA**, conmutador de habitación | `GET rooms/{id}`, `PATCH/DELETE rooms/{id}`, `POST rooms/{id}/items`, `PATCH/DELETE items/{id}`, `GET catalog`, `POST rooms/analyze`, `POST rooms/{id}/items/import` | Alta/edición/borrado, resolver sin catalogar, analizar foto, guardar propuesta | Desde `/rooms` | Cargando / vacío / error / habitación borrada | CONFIRMADO | La propuesta de IA solo vive en memoria + borrador `sessionStorage`; una foto por análisis |
| `/moves/[id]/packing` (FP 3) | `features/moves/packing-plan-page.tsx` + `box-labels-download.tsx` + `box-detail-dialog.tsx` | Plan de cajas y materiales, detalle de cajas, PDF de etiquetas | `GET packing-plan` (`content_level`, `room_id`), `GET box-labels.pdf` | Cambiar nivel de contenido, filtrar, descargar PDF | Stepper | Aviso «Añade objetos…», error 409 | CONFIRMADO | `content_level` no se persiste; 3 tablas con scroll horizontal |
| `/moves/[id]/budget` (FP 4) | `features/budget/budget-page.tsx` (+ form, results, providers-map-card) | Presupuesto: tarjeta de datos, ayudantes/montaje/distancia, 3 escenarios, elegir escenario, mapa de empresas | `GET/PUT/DELETE budget/inputs`, `GET budget`, `PATCH profile` | Guardar y calcular; elegir/quitar escenario; borrar datos | Stepper; «Editar datos» | Estado vacío (faltan datos), 409 sin inventario, 422 no soportada, 503, 429 | CONFIRMADO | Resultado no se guarda; tabla con scroll horizontal; datos de tarifa **sintéticos** |
| `/moves/[id]/planner` (FP 5) | `features/planner/planner-page.tsx` + `planner-view.tsx` + `planner-settings-form.tsx` | Alta y seguimiento del checklist por fases, avisos de «datos cambiados» | `GET/PUT/DELETE planner`, `GET planner/items`, `POST/PATCH/DELETE planner/items`, `POST planner/regenerate`, `GET planner/progress` | Marcar/omitir/reprogramar/nota, tarea propia, regenerar, revisar y aplicar | Stepper | Cargando / alta / lista / 404 / conflicto de versión | CONFIRMADO | Exige fecha en el perfil; sin exportación |
| `/account` | `features/account/account-page.tsx` | Datos de cuenta, cuota de análisis, borrar cuenta | `GET users/me`, `DELETE users/me` | Cerrar sesión, borrar cuenta | Menú | Cargando / error | CONFIRMADO | — |
| `/packing` | `features/moves/packing-redirect.tsx` | Redirección antigua → «Cajas» de la última mudanza válida o `/moves` | `GET moves` | — | Obsoleta (compatibilidad) | — | CONFIRMADO | Ruta heredada |
| `/analyze` | `features/analysis/analyze-page.tsx` | Herramienta de calibración (análisis suelto) | `POST rooms/analyze`, `POST packing/estimate`* | Analizar | Solo con `NEXT_PUBLIC_ENABLE_DIAGNOSTICS=true`; si no, redirige a `/moves` | — | PARCIAL (herramienta interna) | *`packing/estimate` no tiene consumidor FE localizado |
| `/diagnostics` | `features/diagnostics/diagnostics-page.tsx` | Estado de API/token (desarrollo) | `GET health/live`, `health/ready` | — | Solo con el flag; si no, 404 | — | PARCIAL (interna) | — |
| `/health/*` | `app/health/[[...path]]/route.ts` | Proxy de salud | — | — | Solo con el flag | — | CONFIRMADO | — |
| `*` | `app/not-found.tsx` | 404 | — | — | — | — | CONFIRMADO | — |

Tras la spec 13, el **stepper tiene 5 pasos** y `/moves/[id]/details` es el primero (decisión revisada por el autor; ver §13).

### 4.3 Componentes y reutilización

**Compartidos reales (`components/`):** `app-shell`, `form` (`Field`, `Alert`, `SubmitButton`), `live-status`, `modal`, `confirm-dialog`. Es el embrión de un sistema de diseño, pero pequeño.

**Compartidos por funcionalidad:** navegación (`stepper`, `step-actions`, `step-notice`, `move-selector`, `breadcrumb-nav`, `navigation-guard`), `MunicipalityCombobox` (reutilizado en «Datos de la mudanza»), `ElevatorGroup` y `ProfileSummaryCard` (perfil), `RoomTabs`/`RoomSwitcher`.

**Duplicaciones y patrones sin abstraer (evidencia por conteo de clases):**

| Patrón | Dónde | Observación |
|---|---|---|
| Tarjeta `rounded border border-slate-300 bg-white p-4` | 12 usos en 10 ficheros | Candidato claro a componente/clase de diseño |
| Botón primario `bg-blue-800 … hover:bg-blue-900` | 21 usos en 17 ficheros | Sin componente `Button`; solo `SubmitButton` para formularios |
| Título de página `text-2xl font-bold` | 16 ficheros | Sin componente de cabecera de página |
| Objetivo táctil `min-h-11` | 59 usos en 28 ficheros | Se repite a mano en cada control |
| Grupos de radio | `RadioGroup` privado en `planner-settings-form.tsx` frente a `ElevatorGroup` en `features/profile` y radios inline en `details-page.tsx` | Tres implementaciones del mismo patrón |
| Tablas con `overflow-x-auto` | `budget-results`, `packing-plan-page` (×3), `proposal-panel`, `box-detail-dialog`, `analysis-result` | Tablas que en móvil dependen de scroll horizontal |
| Modales | `Modal` base + `ConfirmDialog` + `name-dialog` + diálogos de objetos | Razonablemente factorizado |

**Componentes con demasiadas responsabilidades:** `rooms/room-page.tsx` (546 líneas), `planner/planner-view.tsx` (384), `assistant/assistant-context.tsx` (352), `moves/packing-plan-page.tsx` (350), `profile/details-page.tsx` (320). Son los que más cuesta reorganizar visualmente sin tocar lógica.

**Difícil de cambiar globalmente:** colores (`slate-*`, `blue-*`, `amber-*`, `green-*`, `red-*`) escritos como utilidades en cada componente, sin tokens; el foco en `globals.css` usa `#1d4ed8` literal.

**Adecuados para un futuro design system (con valor real):** (1) tokens de color/espaciado/tipografía en CSS de Tailwind 4 (`@theme`), (2) `Button`, (3) `Card`/`Section`, (4) `PageHeader`, (5) `StatusBadge` (ya hay un patrón de «icono + texto» en el stepper, la insignia «Elegido» y los avisos), (6) campo de formulario (`Field` ya existe). No se justifica abstraer tablas ni diálogos más de lo que están.

### 4.4 Experiencia actual por pantalla

Formato: *objetivo del usuario · necesita saber · acciones · resultado · decisiones · repetición de datos · dependencias · problemas confirmados · posibles problemas UX a validar*.

**Inicio (`/`)**
- Objetivo: saber qué hacer ahora. Acciones: «Continuar: {paso}», abrir otra mudanza. Resultado: tarjeta con fecha y días restantes, m³, objetos pendientes, cajas, presupuesto (o «Elegido: …»), % del checklist.
- Dependencias: 5 peticiones paralelas (mudanza, plan de cajas, presupuesto, progreso, perfil). Cada bloque falla por separado.
- Confirmado: el único «progreso» es el % del checklist; no hay indicador de pasos completados. El presupuesto se **calcula** al cargar Inicio (`GET budget`), con límite de 20/min por usuario.
- A validar: si el CTA «Continuar: Datos de la mudanza» es lo bastante claro para un usuario nuevo.

**Datos de la mudanza (`/details`)**
- Objetivo: indicar una vez fecha, origen/destino (municipio, planta, ascensor) y cómo se mudará. Resultado: el presupuesto y el planificador dejan de preguntarlo. Decisión: modo manual si no hay escenario elegido.
- Confirmado: no se repite la información entre presupuesto y planificador (spec 13); la fecha puede aparecer también en el alta de `/moves` (mismo campo).
- Confirmado (limitación técnica): un campo borrado puede reaparecer desde el respaldo antiguo (doble escritura; §7).

**Habitaciones (`/rooms`) y habitación (`/rooms/[id]`)**
- Objetivo: construir el inventario. Acciones: crear habitación (con objetos iniciales opcionales), añadir objetos del catálogo, **analizar una foto** y revisar/guardar la propuesta.
- Confirmado: una foto por análisis; la propuesta no se guarda en servidor (borrador JSON en `sessionStorage`, recuperable al recargar); cada análisis consume cuota diaria. Objetos «sin catalogar» exigen resolverlos (asignar, aceptar como personalizado o descartar).
- A validar: percepción de la cuota diaria (3–20 análisis según entorno) como fricción.

**Cajas y materiales (`/packing`)**
- Objetivo: saber cuántas cajas y materiales comprar. Resultado: plan calculado **bajo demanda** a partir del inventario (no se guarda), detalle por caja, PDF de etiquetas.
- Confirmado: el «nivel de contenido» (`content_level`) es solo un parámetro de consulta (no persiste entre sesiones).
- Dependencia: sin objetos, avisa «Añade objetos para calcular cajas» (no bloquea).

**Presupuesto (`/budget`)**
- Objetivo: comparar tres formas de mudarse y decidir. Acciones: indicar ayudantes/montaje/distancia, calcular, **elegir escenario**.
- Confirmado: sin origen/destino del perfil no se calcula (estado vacío con enlace); sin inventario devuelve 409; los importes de `data/budget/tariff.v1.json` son **sintéticos** (el producto lo avisa en pantalla).
- Confirmado: elegir un escenario no cambia importes y alimenta el planificador (modo) y Inicio.

**Planificador (`/planner`)**
- Objetivo: seguir un checklist por fases con fechas. Preguntas propias: vivienda actual, mascotas, niños, trastero (+ las que el perfil no resuelva).
- Confirmado: exige fecha en el perfil; si cambian los datos compartidos muestra un aviso y **nunca regenera solo**; «Revisar y regenerar» usa vista previa (`dry_run`) y confirmación.

**Cuenta (`/account`)**: cuota visible, cerrar sesión, borrar cuenta (con contraseña). Sin exportación de datos del usuario (`NO DETERMINADO` si es requisito).

**Problemas confirmados por el código (no estéticos):** (a) ayuda contextual del asistente desfasada tras la spec 13; (b) tablas con scroll horizontal en presupuesto y plan de cajas; (c) `content_level` y propuestas de IA no persistidos; (d) tres implementaciones de grupo de radios; (e) estado de pasos derivado en cliente con peticiones repetidas entre Inicio y flujo.
**Problemas puramente visuales:** ausencia de sistema visual (tokens, iconos, tipografía), un solo tema.

---

## 5. Auditoría del backend

### 5.1 Arquitectura

Capas reales (`src/moveeasy`): **`domain`** (entidades y reglas puras: `inventory`, `box_allocation`, `plan_calculator`, `budget`, `budget_tariff`, `geo`, `planner`, `planner_rules`, `move_profile`, `assistant`, `labels`, `session`, `user`…), **`application`** (casos de uso planos como módulos, p. ej. `inventory.py`, `build_packing_plan.py`, `login_user.py`; y subpaquetes `assistant/`, `budget/`, `planner/`, `profile/`; puertos en `ports.py` y `*/ports.py`), **`infrastructure`** (SQLAlchemy, Gemini, PDF, seguridad, configuración, memoria para evaluación), **`interfaces/api`** (routers, esquemas, dependencias, errores, límites) e **`interfaces/cli`**.

Diferencia con la organización de referencia del encargo: **no existe `application/use_cases/`**; los casos de uso viven directamente en `application/*.py` o en subpaquetes por funcionalidad. Es una variante coherente, no un defecto.

- **Reglas de dependencia** (`pyproject.toml`, `[tool.importlinter]`): 3 contratos (domain no depende de otras capas ni de librerías externas de infraestructura; application no depende de infrastructure/interfaces ni de librerías de framework; infrastructure no depende de interfaces). `CONFIRMADO`; contratos observados cumplidos en la sesión previa (3 kept, 0 broken). Hay además tests de arquitectura (19 ficheros en `tests/architecture`).
- **Inyección de dependencias:** composition root en `main.py` + `interfaces/api/composition.py`; los routers reciben casos de uso con `Depends(get_*)` definidos en `interfaces/api/dependencies.py`. Estado compartido en `app.state`.
- **Excepciones:** `DomainError` y derivados en `domain/exceptions.py`; mapeo a códigos HTTP y mensajes en `interfaces/api/errors.py` (sobre común `{error:{code,message}}`).
- **Acoplamiento relevante para la UX:** los casos de uso **no devuelven vistas de pantalla**; las respuestas son DTO por recurso. La composición de pantallas (qué se muestra junto a qué) se hace en el frontend. Los cambios de presentación no chocan con la arquitectura backend.

### 5.2 Inventario de funcionalidades

| Funcionalidad | Casos de uso (módulo) | Endpoints | Entidades / persistencia | Dependencias externas | Validaciones y restricciones | Estado |
|---|---|---|---|---|---|---|
| Registro / login / sesión | `RegisterUserPublic`, `LoginUser`, `refresh_session`, `Logout`, `AuthenticateUser`, `GetPublicConfig` | `auth/*`, `config/public` | `users`, `refresh_tokens` | Turnstile (si modo abierto con captcha) | argon2, política de contraseña, rate limits por IP/email, modo de registro cerrado/abierto, refresco rotatorio | CONFIRMADO |
| Usuario y cuota | `GetCurrentUser`, `GetAnalysisQuota`, `DeleteAccount`, `set_quota_override` | `users/me` | `users`, `usage_counters`, `global_usage_counters` | — | Cuota diaria por usuario + tope global; borrado en cascada | CONFIRMADO |
| Mudanzas | `CreateMove`, `ListMoves`, `GetMove`, `UpdateMove`, `DeleteMove`, `GetMoveProfile`, `UpdateMoveProfile` | `moves`, `moves/{id}`, `moves/{id}/profile` | `moves` (+ columnas de perfil, migración 0009) | Catálogo de municipios | Máx. mudanzas por usuario; fecha 0–730 días; 404 uniforme a ajenas | CONFIRMADO |
| Habitaciones y objetos manuales | `CreateRoom`, `GetRoomDetail`, `UpdateRoom`, `DeleteRoom`, `AddItem`, `UpdateItem`, `DeleteItem`, `ListItems`, `ListCatalog` | `moves/{id}/rooms`, `rooms/*`, `items/*`, `catalog` | `rooms`, `room_items` | Catálogo `volume_catalog.json` (versionado, con lock) | Límites por mudanza/habitación, cantidades 1–1000, volumen máximo, notas ≤ 200 | CONFIRMADO |
| Fotografías | (no hay persistencia) `AnalyzeRoom` descarta la imagen | `rooms/analyze` | Ninguna | Gemini (visión) | Saneado Pillow (JPEG sin metadatos, ≤ 2048 px, 40 MP máx.), tipo/tamaño, una foto | CONFIRMADO |
| Análisis IA | `AnalyzeRoom`, `ImportAnalysisProposal`, `QuotaMeteredVisionAnalyzer` | `rooms/analyze`, `rooms/{id}/items/import` | `room_items` (origen `ai`/`manual`) | Gemini | Salida del modelo tratada como no confiable; volumen siempre lo calcula el backend | CONFIRMADO |
| Cajas y materiales | `BuildPackingPlan`, `EstimatePacking` | `moves/{id}/packing-plan`, `packing/estimate` | Calculado (no persiste) | `packing_rules.json` (versionado, con lock) | Determinista; tope de cajas del plan | CONFIRMADO |
| Etiquetas PDF | `GenerateBoxLabels` | `moves/{id}/box-labels.pdf` | Generado en memoria | reportlab | Límite de cajas por PDF, tiempo y tamaño, 10/min | CONFIRMADO |
| Presupuesto | `UpsertBudgetInputs`, `GetBudgetInputs`, `DeleteBudgetInputs`, `ComputeBudget`, `SearchMunicipalities` | `moves/{id}/budget[/inputs]`, `geo/municipalities` | `budget_inputs` (entradas); resultado **no** persiste | Tarifario y municipios en fichero | Cálculo en céntimos; zonas no soportadas (islas, Ceuta, Melilla); 20/min | CONFIRMADO (datos sintéticos) |
| Planificador / checklist | `UpsertPlanner`, `GetPlanner`, `DeletePlanner`, `RegenerateChecklist`, `ListItems`, `CreateCustomItem`, `UpdateItem`, `DeleteCustomItem`, `GetProgress` | `moves/{id}/planner[...]` | `planners`, `checklist_items` | Catálogo `task_catalog.v1.json` | Fecha 0–730 días; versión optimista (`expected_version`); máx. tareas; reglas deterministas | CONFIRMADO |
| Asistente IA | `AskAssistant`, `SubmitAssistantFeedback`, `IngestKnowledge`, 11 herramientas de lectura (`list_rooms`, `get_room_objects`, `list_boxes`, `get_box_contents`, `list_fragile_items`, `explain_box_estimate`, `get_move_overview`, `list_checklist_tasks`/`get_upcoming_tasks`/`get_task_details`/`search_checklist_tasks`) | `assistant/chat` (SSE), `assistant/feedback` | `knowledge_documents`, `knowledge_chunks` (pgvector), `assistant_feedback` | Gemini (LLM y embeddings), LangGraph | Solo lectura, filtrado por propietario, topes de pasos/herramientas/longitud; telemetría remota prohibida | CONFIRMADO |
| Cuenta y datos | `DeleteAccount` | `users/me` | Cascada | — | Requiere contraseña | CONFIRMADO |
| Exportaciones / informes | Solo `GenerateBoxLabels` | `box-labels.pdf` | — | reportlab | — | PARCIAL: **no existe** exportación de presupuesto, checklist ni inventario |

---

## 6. Contratos de API y relación frontend-backend

**Fuente:** OpenAPI generado por la aplicación (45 operaciones). `CONFIRMADO`. Todos los routers son **privados por defecto** (dependencia `get_current_user_id` a nivel de router); públicos: `auth/*`, `config/public`, `health/*`. Errores comunes: `401` (sin sesión), `404` (recurso ajeno = inexistente), `409`, `422`, `429`, `503`. Los contratos están documentados en `specs/*` y en `/docs` (solo en dev: en pro `docs_url`/`openapi_url` son `None`) y se **deducen** del código por los esquemas Pydantic.

| Método | Ruta | Entrada | Salida (2xx) | Errores propios | Consumidor FE |
|---|---|---|---|---|---|
| POST | `/api/v1/auth/register` | `RegisterRequest` | 201 `RegisterResponse` | 403 cerrado/captcha, 409 email, 429 | `lib/api/auth.ts` |
| POST | `/api/v1/auth/login` | `LoginRequest` | 200 `TokenResponse` | 401, 429 | `lib/api/auth.ts` |
| POST | `/api/v1/auth/refresh` | cookie | 200 `TokenResponse` | 401 | `lib/api/auth.ts`, `lib/session` |
| POST | `/api/v1/auth/logout` | cookie | 204 | — | `lib/api/auth.ts` |
| GET | `/api/v1/config/public` | — | `PublicConfigResponse` | — | `lib/api/auth.ts` (registro) |
| GET | `/api/v1/users/me` | — | `UserResponse` (incluye cuota) | 401, 403 | `account/profile-context.tsx` |
| DELETE | `/api/v1/users/me` | `DeleteAccountRequest` | 204 | 403 contraseña | `account/account-page.tsx` |
| GET | `/api/v1/moves` | — | `[MoveResponse]` | — | `moves-page`, `use-navigation-data`, `packing-redirect` |
| POST | `/api/v1/moves` | `CreateMoveRequest` (nombre, `move_date?`) | 201 `MoveResponse` | 409 límite | `moves-page` |
| GET | `/api/v1/moves/{id}` | — | `MoveDetailResponse` (con habitaciones, m³, pendientes) | 404 | `move-flow-provider`, `budget-page`, `planner-page`, `use-move-summary`, `rooms-page` |
| PATCH | `/api/v1/moves/{id}` | `UpdateMoveRequest` (nombre y/o `move_date`) | `MoveResponse` | 404 | `moves-page` (nombre) |
| DELETE | `/api/v1/moves/{id}` | — | 204 | 404 | `moves-page` |
| GET | `/api/v1/moves/{id}/profile` | — | `ProfileResponse` | 404 | `move-flow-provider`, `use-move-summary` |
| PATCH | `/api/v1/moves/{id}/profile` | `ProfilePatchRequest` (parcial; `null` borra) | `ProfileResponse` | 422 `INVALID_MOVE_DATE`/`UNKNOWN_MUNICIPALITY`/`INVALID_SCENARIO`/validación | `details-page`, `budget-page` |
| POST | `/api/v1/moves/{id}/rooms` | `CreateRoomRequest` | 201 `RoomResponse` | 409 límite | `rooms-page` |
| GET/PATCH/DELETE | `/api/v1/rooms/{id}` | `UpdateRoomRequest` | `RoomDetailResponse` / `RoomResponse` / 204 | 404 | `room-page`, `rooms-page`, `use-navigation-data` |
| POST | `/api/v1/rooms/{id}/items` | `AddItemRequest` | 201 `ItemResponse` | 422 clave de catálogo | `add-item-dialog` |
| POST | `/api/v1/rooms/{id}/items/import` | `ImportItemsRequest` (propuesta, modo `add`/`replace_ai`) | `ImportResponse` (con `item_ids`) | 409 límite | `proposal-panel`, `rooms-page`, `lib/inventory/save.ts` |
| PATCH/DELETE | `/api/v1/items/{id}` | `UpdateItemRequest` (con `action` para resolver sin catalogar) | `ItemResponse` / 204 | 404, 422 | `room-page`, `edit-item-dialog`, `proposal-panel` |
| GET | `/api/v1/catalog` | `q?` | `CatalogResponse` (ETag/304) | — | `catalog-picker`, `room-page` |
| POST | `/api/v1/rooms/analyze` | multipart: foto + `room_type` | `RoomAnalysisResponse` | 400/413/415/429/502/503/504, cuota | `lib/api/endpoints.ts` → `analyze-room-panel` / `analyze-page` |
| POST | `/api/v1/packing/estimate` | `EstimatePackingRequest` | `EstimatePackingResponse` | 413, 429 | **Sin consumidor FE localizado** (spec 02/herramienta) |
| GET | `/api/v1/moves/{id}/packing-plan` | `room_id?`, `content_level` | `PackingPlanResponse` | 409 | `packing-plan-page`, `use-move-summary` |
| GET | `/api/v1/moves/{id}/box-labels.pdf` | `layout`, `content_level`, `room_id?`, `box_ids?` | PDF | 409, 500 | `box-labels-download` |
| GET/PUT/DELETE | `/api/v1/moves/{id}/budget/inputs` | `BudgetInputsRequest` (campos compartidos **obsoletos**) | `BudgetInputsResponse` | 404 `BUDGET_INPUTS_NOT_FOUND`, 422 | `budget-page`, `move-flow-provider`, `use-move-summary` |
| GET | `/api/v1/moves/{id}/budget` | — | `BudgetResponse` | 404, 409 `NO_INVENTORY`, 422 no soportada, 503 | `budget-page`, `use-move-summary` |
| GET | `/api/v1/geo/municipalities` | `q?`, `limit` | `[MunicipalityResponse]` | 422 | `municipality-combobox` |
| PUT | `/api/v1/moves/{id}/planner` | `PlannerUpsertRequest` (+`dry_run`) | `PlannerUpsertResponse` | 409 versión, 422 fecha | `planner-page`, `planner-view` |
| GET/DELETE | `/api/v1/moves/{id}/planner` | — | `PlannerResponse` / 204 | 404 `PLANNER_NOT_FOUND` | `planner-page`, `move-flow-provider`, `planner-view` |
| GET/POST | `/api/v1/moves/{id}/planner/items` | filtros / `PlannerItemCreateRequest` | `[PlannerItemResponse]` / 201 | 409 límite | `planner-page`, `planner-view` |
| PATCH/DELETE | `/api/v1/moves/{id}/planner/items/{item}` | `PlannerItemUpdateRequest` | `PlannerItemResponse` / 204 | 404, 422 | `planner-view` |
| POST | `/api/v1/moves/{id}/planner/regenerate` | — | `PlannerUpsertResponse` | 429 (6/min) | `planner-view` |
| GET | `/api/v1/moves/{id}/planner/progress` | — | `PlannerProgressResponse` | 404 | `use-move-summary` |
| POST | `/api/v1/assistant/chat` | `ChatRequest` (mensaje, historial, `screen_context`) | SSE | 403 no habilitado, 413, 429, 503 | `assistant-context` |
| POST | `/api/v1/assistant/feedback` | `FeedbackRequest` | 204 | — | `assistant-context` |
| GET | `/health/live`, `/health/ready` | — | `HealthResponse` / `ReadyResponse` | 503 | diagnóstico; Docker/CI |

### 6.1 Qué obliga hoy el contrato al frontend

- **Construir/transformar en el cliente:** estado de los pasos (`toFlowData` + `withProfile`: combina `GET moves/{id}`, existencia de `budget/inputs` y `planner`, y el perfil); «datos cambiados» del planificador (`changedSharedFields`: compara el perfil con la copia que guarda el planificador); rango global de presupuesto en Inicio; cuerpo del `PUT budget/inputs` y del `PUT planner` a partir del perfil.
- **Identificadores necesarios:** `move_id` en casi todas las rutas; `room_id` para objetos/plan por habitación; `expected_version` (planificador) en actualizaciones; `item_ids` devueltos por `items/import`.
- **Operaciones de varias llamadas consecutivas:** análisis de foto → (revisión local) → `items/import`; guardar entradas de presupuesto → `GET budget`; crear planificador → `GET planner` + `GET planner/items`; elegir escenario (`PATCH profile`) y, después, `PUT planner` si se quiere reflejar en un planificador existente.
- **No hay una respuesta única con el estado global de una mudanza** (pasos completados, datos pendientes). Inicio hace 5 peticiones; el flujo, 4 (mudanza, entradas de presupuesto, planificador, perfil).
- **El análisis de foto no está ligado a una habitación** hasta la importación: `rooms/analyze` recibe tipo de habitación, no `room_id`.
- **Ausencias relevantes (sin proponer aún endpoints):** progreso agregado; listado de fotos/análisis históricos; persistencia de `content_level`; exportación de presupuesto/checklist/inventario; notificaciones/recordatorios; edición de plantas/ascensores fuera del perfil/presupuesto.
- **Riesgo de compatibilidad:** `PUT budget/inputs` y `PUT planner` siguen aceptando los campos compartidos y los **reenvían al perfil** (doble escritura). Los campos están marcados `deprecated` en OpenAPI. Cambiar flujos sin respetar esta compatibilidad rompe clientes antiguos y las pruebas de regresión de importes.

---

## 7. Modelo de datos y persistencia

### 7.1 Tablas (esquema `moveeasy`; 9 migraciones `0001`–`0009`)

| Tabla | Clave | Propiedad / relación | Campos relevantes | Migración |
|---|---|---|---|---|
| `users` | `id` | — | email, `password_hash`, `is_active`, `analysis_quota_override`, `assistant_quota_override` | 0001, 0005 |
| `refresh_tokens` | — | → `users` (cascada) | token, expiración, uso/revocación | 0001 |
| `usage_counters`, `global_usage_counters` | (usuario/fecha/tipo), (fecha/tipo) | → `users` | contador diario por tipo (análisis, asistente) | 0002 |
| `moves` | `id`; único `(id, owner_id)` | `owner_id` → `users` (cascada) | `name` (1–80), **`move_date`**, `origin_*`/`destination_*` (`municipality` INE 5 dígitos, `floor` 0–30, `elevator` yes/no/unknown), **`chosen_scenario`**, **`moving_mode`** (company/self); todos opcionales | 0003, 0009 |
| `rooms` | `id`; único `(id, owner_id)` | FK compuesta `(move_id, owner_id)` → `moves` | name, `room_type`, `position` | 0003 |
| `room_items` | `id` | FK compuesta → `rooms` | catálogo/nombre, categoría, `quantity` 1–1000, `approximate`, volumen y origen (`catalog`/`dimensions`/…), dimensiones, `fragile`, `boxable`, `source` (`ai`/`manual`), `status` (`confirmed`/`needs_review`), `notes`, `user_edited`, versión de catálogo | 0003 |
| `planners` | `move_id` (1:1 con la mudanza) | FK compuesta → `moves` | **copia** de `move_date` y del perfil usado al generar (modo, ascensores, cambio de municipio, vivienda, mascotas, niños, trastero), `version`, `catalog_version` | 0007 |
| `checklist_items` | `id` | FK compuesta → `planners` | plantilla/propia, fase, `due_date`, estado, prioridad, nota, enlaces de app, `sort_order` | 0007 |
| `budget_inputs` | `move_id` (1:1) | FK compuesta → `moves` | municipios, plantas, ascensores (**NOT NULL**), distancia, montaje, ayudantes | 0008 |
| `knowledge_documents`, `knowledge_chunks`, `assistant_feedback` | — | corpus RAG global; feedback por usuario | embeddings `vector`, versión de modelo | 0006 |

- **Propiedad:** toda tabla de datos de usuario lleva `owner_id` y **claves foráneas compuestas** `(id, owner_id)`: la base de datos impide que un recurso cuelgue de un propietario distinto. Borrado en cascada desde `users`. **RLS** activada sin políticas en todas las tablas del esquema (migración 0004). `CONFIRMADO`.
- **Datos persistidos vs. calculados:** persisten inventario, perfil, entradas de presupuesto, planificador y checklist. **No persisten:** plan de cajas, materiales, resultado del presupuesto, etiquetas PDF, `content_level`, la foto y la propuesta de IA (esta última solo en memoria del navegador + borrador `sessionStorage`). `CONFIRMADO`.
- **Datos derivados del perfil (no guardados):** `effective_moving_mode`, `municipality_changed`, resolución con fuentes antiguas. `CONFIRMADO` (`domain/move_profile.py`).
- **Estado temporal solo en cliente:** token de acceso, mudanza/habitación activas (`localStorage`), borrador de propuesta (`sessionStorage`), estado de pasos (`MoveFlowProvider`), historial del chat (se pierde al recargar).

### 7.2 Diagrama entidad-relación (modelos y migraciones reales)

```mermaid
erDiagram
  users ||--o{ refresh_tokens : tiene
  users ||--o{ usage_counters : consume
  users ||--o{ moves : posee
  moves ||--o{ rooms : contiene
  rooms ||--o{ room_items : contiene
  moves ||--o| planners : "0..1"
  planners ||--o{ checklist_items : genera
  moves ||--o| budget_inputs : "0..1 (respaldo antiguo)"
  users ||--o{ assistant_feedback : emite
  knowledge_documents ||--o{ knowledge_chunks : "se trocea en"

  moves {
    uuid id PK
    uuid owner_id FK
    string name
    date move_date "opcional"
    string origin_municipality "opcional"
    int origin_floor "opcional"
    string origin_elevator "opcional"
    string destination_municipality "opcional"
    int destination_floor "opcional"
    string destination_elevator "opcional"
    string chosen_scenario "opcional"
    string moving_mode "opcional"
  }
  planners {
    uuid move_id PK
    date move_date "copia"
    string moving_mode "copia"
    int version
  }
  budget_inputs {
    uuid move_id PK
    string origin_municipality "NOT NULL"
    int diy_helpers
    int distance_km_override
  }
```

### 7.3 Qué se puede compartir entre pantallas sin tocar backend, y qué no

| Necesidad | ¿Sin backend? | Evidencia |
|---|---|---|
| Fecha, origen, destino, ascensores, escenario y modo entre presupuesto, planificador, Inicio | **Sí** (ya existe) | Perfil (`GET/PATCH profile`), columnas de `moves` |
| Estado de pasos y «siguiente acción» | **Sí** (derivado en cliente) | `lib/navigation/steps.ts`; coste en peticiones |
| Progreso global (nº de pasos completados) | **Sí, en cliente** | `deriveStepStates` ya lo calcula; solo faltaría mostrarlo |
| Persistir `content_level` entre sesiones | **No** → campo/columna o preferencia | No existe en `moves` ni en el perfil; hoy es parámetro de consulta |
| Guardar fotos / galería por habitación / historial de análisis | **No** → almacenamiento + entidad + migración | No hay tablas ni bucket; spec 01/deployment: «las fotos se descartan» |
| Propuesta de IA entre dispositivos | **No** | Borrador solo en `sessionStorage` (spec 12, «iteración 2») |
| Exportar presupuesto/checklist | **No** | Solo existe `box-labels.pdf` |
| Progreso agregado en una llamada | **No** (hoy 4–5 llamadas) | Sin endpoint agregado (spec 12 lo descartó en la fase E) |

---

## 8. Flujo completo de una mudanza

### 8.1 Recorrido real

| # | Paso | Pantalla | Acción | Endpoint(s) | Caso de uso | Datos generados/modificados (persistencia) | Siguiente | Dependencias | Al recargar/abandonar |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Registro | `/register` | Alta | `GET config/public`, `POST auth/register` | `GetPublicConfig`, `RegisterUserPublic` | `users` | Login | Modo abierto + captcha | Estado de formulario perdido |
| 2 | Login | `/login` | Entrar | `POST auth/login` (+ cookie de refresco) | `LoginUser` | `refresh_tokens`; token en memoria | `/` | — | Al recargar: `auth/refresh` restaura la sesión |
| 3 | Crear mudanza | `/moves` | Nombre (+ fecha opcional) | `POST moves` | `CreateMove` | `moves` | `/moves/{id}/details` | Límite de mudanzas | `lastMoveId` en `localStorage` |
| 4 | **Datos de la mudanza** | `/details` | Fecha, origen, destino, modo | `PATCH profile` | `UpdateMoveProfile` | Columnas de `moves` | Habitaciones | Municipio del catálogo; fecha 0–730 días | Recarga: perfil se vuelve a pedir una vez; cambios sin guardar → aviso |
| 5 | Habitaciones | `/rooms` | Crear habitaciones (objetos iniciales opcionales) | `POST moves/{id}/rooms`, `POST …/items` | `CreateRoom`, `AddItem` | `rooms`, `room_items` | Habitación | Límites | Persistente |
| 6 | Fotos + análisis IA | `/rooms/{id}` pestaña IA | Subir **una** foto | `POST rooms/analyze` | `AnalyzeRoom` | Contador de cuota; **foto descartada** | Revisar propuesta | Cuota diaria; Gemini | Propuesta en memoria; borrador en `sessionStorage` recuperable |
| 7 | Revisión/edición de objetos | idem | Editar, resolver sin catalogar, guardar | `POST items/import`, `PATCH/DELETE items/{id}` | `ImportAnalysisProposal`, `UpdateItem` | `room_items` | Cajas | — | Persistente al guardar |
| 8 | Cajas | `/packing` | Ver plan, filtrar, nivel de contenido | `GET packing-plan` | `BuildPackingPlan` | Nada (calculado) | Presupuesto | ≥ 1 objeto | `content_level` se pierde |
| 9 | Etiquetas | `/packing` | Descargar PDF | `GET box-labels.pdf` | `GenerateBoxLabels` | Nada (PDF en memoria) | — | Cajas calculadas | — |
| 10 | Presupuesto | `/budget` | Ayudantes/montaje/distancia; calcular | `PUT budget/inputs`, `GET budget` | `UpsertBudgetInputs` (+ reenvío al perfil), `ComputeBudget` | `budget_inputs` y columnas de `moves`; resultado no se guarda | Elegir escenario | Origen+destino del perfil; inventario | El resultado se recalcula |
| 11 | Elegir escenario | `/budget` | «Elegir este escenario» | `PATCH profile` | `UpdateMoveProfile` | `moves.chosen_scenario` | Planificador | Resultado calculado | Persistente |
| 12 | Planificador | `/planner` | Crear checklist | `PUT planner` | `UpsertPlanner` | `planners`, `checklist_items`; reenvía al perfil | Seguimiento | **Fecha en el perfil** | Persistente |
| 13 | Seguimiento | `/planner` | Marcar/omitir/reprogramar/nota | `PATCH planner/items/{id}` | `UpdateItem` (checklist) | `checklist_items` | — | `expected_version` en cambios de ajustes | Persistente |
| 14 | Datos cambiados | `/planner` | «Revisar y regenerar» | `PUT planner?dry_run`, `PUT planner` | `UpsertPlanner` | `planners.version+1` | — | Aviso solo si el perfil difiere de la copia | Nunca automático |
| 15 | Asistente | Todas las pantallas autenticadas | Preguntar | `POST assistant/chat` (SSE) | `AskAssistant` | Contador de cuota; feedback opcional | — | Asistente habilitado; contexto de pantalla conocido | Historial en memoria; se pierde |
| 16 | Exportación | — | Solo etiquetas PDF | `GET box-labels.pdf` | `GenerateBoxLabels` | — | — | — | — |

### 8.2 Diagrama del flujo real

```mermaid
flowchart TD
  R["Registro /register"] --> L["Login /login"]
  L --> H["Inicio /"]
  H -->|"Continuar: {paso}"| M["/moves"]
  M -->|"Crear mudanza"| D
  subgraph Pasos["Stepper orientativo (5 pasos, ninguno bloquea)"]
    D["1 Datos de la mudanza\n/details"] --> RM["2 Habitaciones\n/rooms"]
    RM --> RR["Habitación /rooms/{id}\nObjetos · Analizar con IA"]
    RR --> RM
    RM --> P["3 Cajas y materiales\n/packing"]
    P --> B["4 Presupuesto\n/budget"]
    B -->|"elige escenario"| PL["5 Planificador\n/planner"]
    D -. "Editar datos (?next=)" .-> B
    D -. "Editar datos (?next=)" .-> PL
  end
  RR -->|"POST rooms/analyze"| IA(("Gemini"))
  RR -->|"items/import"| DB[("PostgreSQL")]
  P -->|"PDF etiquetas"| PDF["box-labels.pdf"]
  A["Asistente (widget global)"] -. contexto de pantalla .- Pasos
```

### 8.3 Obligatorio, recomendado o independiente

- **Obligatorio (por datos, no por navegación):** inventario ≥ 1 objeto para calcular cajas/presupuesto (`409 NO_INVENTORY` o aviso); origen y destino en el perfil para calcular presupuesto; **fecha** en el perfil para crear el planificador.
- **Recomendación de navegación (nunca bloquea):** el orden del stepper y el CTA «Continuar», `recommendedStep` (primer paso no completado). Todos los pasos son enlaces siempre accesibles (spec 12, D3).
- **Independiente:** cuenta, cuota, asistente, etiquetas PDF (tras tener cajas), diagnóstico.

---

## 9. Limitaciones para la nueva UX/UI

### 9.1 Clasificación de cambios

| Cat. | Descripción | Ejemplos en MoveEasy |
|---|---|---|
| **A. Presentación pura** | Sin tocar contratos ni lógica | Paleta, tipografía, espaciado, tarjetas, iconos, ilustraciones, distribución dentro de un componente |
| **B. Composición de pantallas** | Reorganizar con datos ya disponibles | Dividir/agrupar secciones de presupuesto, plan de cajas o Inicio; sustituir tablas por tarjetas |
| **C. Navegación y estado frontend** | Rutas, contexto, formularios, persistencia en cliente | Navegación lateral/inferior, agrupar pasos, cambiar rutas, mudanza activa |
| **D. Coordinación entre funcionalidades** | Conectar lo existente | Reutilizar perfil, escenario y modo entre pantallas; cambiar el orden del flujo |
| **E. Contrato o backend** | Nuevos campos/endpoints/entidades/migraciones | Persistir fotos o `content_level`, progreso agregado, exportaciones |

### 9.2 Las doce posibilidades

Clasificación de viabilidad: **COMP** = compatible con la implementación actual · **FE** = compatible con cambios de frontend · **CONTRATO** = requiere modificar contratos o lógica de aplicación · **PERSIST** = requiere cambios de persistencia · **ND** = no determinado.

| # | Posibilidad | Estado actual y evidencia | Viabilidad | Limitación | Archivos/módulos afectados | Dónde cambia | Riesgo | Dependencias previas | Pruebas necesarias |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Navegación lateral (desktop) y barra inferior (móvil) | Hoy: cabecera con selector de mudanza + stepper superior; en móvil **ya hay una barra fija inferior** (`StepActions`: Anterior/Siguiente) y el asistente flota abajo a la derecha. Rutas y estado de pasos no dependen del layout | **FE** | Compatibilidad con la barra fija existente y el lanzador del asistente (`--step-actions-h`, AC-22 de la spec 12); foco al `h1` y migas deben conservarse | `components/app-shell.tsx`, `features/navigation/{stepper,step-actions,move-selector,breadcrumb-nav}.tsx`, `assistant-widget.tsx` | Frontend | Medio (regresión de foco/teclado/solapes) | Decisión de producto sobre qué es navegación primaria (5 pasos + Inicio/Mudanzas/Cuenta) | `stepper.test`, `header.test`, `guided-flow.spec`, `navigation-header.spec`, axe a 360/768/1280 |
| 2 | Inicio con progreso global y siguiente acción | Ya existe «Continuar: {paso}» (`recommendedStep`) y % de checklist; el estado de los 5 pasos lo calcula `deriveStepStates` en el provider (perezoso fuera de la mudanza vía `ensure()`) | **FE** | No hay endpoint agregado: mostrar los 5 estados en Inicio exige cargar los datos del flujo (3–4 peticiones) además de las 5 actuales | `features/home/*`, `lib/home/summary.ts`, `move-flow-provider.tsx` | Frontend | Medio (peticiones duplicadas; límite de 20/min del presupuesto si Inicio lo calcula) | Decidir si el progreso global exige un endpoint agregado (no necesario para una primera versión) | `home-page.test`, `summary.test`, `home.spec` |
| 3 | Agrupar conceptualmente Habitaciones, Cajas, Presupuesto, Planificador | Son 4 rutas independientes de un mismo layout (`moves/[id]/layout.tsx`); orden y etiquetas viven en `lib/navigation/breadcrumbs.ts` y `steps.ts` | **FE** | Cambiar nombres/agrupación toca STEP_LABELS, migas, títulos, tests y la guía manual; el asistente identifica rutas por plantilla exacta | `lib/navigation/{breadcrumbs,steps}.ts`, `stepper`, `move-selector`, `home` | Frontend (+ `data/field_help.json` si se renombran rutas) | Medio | Decisión de taxonomía (¿fases?) | `steps.test`, `breadcrumbs.test`, e2e de navegación |
| 4 | Mostrar Cajas y Presupuesto como secciones relacionadas | Comparten solo el inventario; el presupuesto lee el plan de cajas **en el servidor** (`PlanSummaryProvider`), no desde el frontend | **FE** (composición); si se quiere un único cálculo/respuesta → **CONTRATO** | Dos pantallas con peticiones y límites distintos; presupuesto no se recalcula al cambiar `content_level` en Cajas | `packing-plan-page.tsx`, `budget-page.tsx`, rutas | Frontend (agrupar en una pantalla/subpestañas) | Medio-alto si se unen páginas (dos cargas, errores independientes) | Decidir si son pestañas de una ruta o rutas separadas | Tests de ambas pantallas + e2e |
| 5 | Elegir escenario y usarlo en el Planificador | **Ya implementado** (spec 13): `PATCH profile` guarda `chosen_scenario`; `UpsertPlanner` deriva el modo; aviso «datos cambiados» | **COMP** | Un planificador ya creado solo recoge el cambio tras «Revisar y regenerar» (diseño D8). «Mixto» no se puede guardar | `budget-page`, `budget-results`, `planner-*`, `domain/move_profile.py` | Ninguno (ya hecho) | Bajo si solo se restyle | — | `budget.test` (elegir/quitar), `planner.test`, `test_profile_api` |
| 6 | No pedir dos veces fecha, ascensores ni modalidad | **Ya implementado** (spec 13): pantalla única «Datos de la mudanza»; presupuesto y planificador leen del perfil | **COMP** | Persisten dos puntos: la fecha opcional en el alta de `/moves` y el respaldo antiguo en `budget_inputs`/`planners` (doble escritura) | `moves-page.tsx`, `details-page.tsx`, `UpsertBudgetInputs`, `UpsertPlanner` | Ninguno | Bajo | — | `details-page.test`, `planner.test`, `profile.spec` |
| 7 | Experiencia unificada de habitaciones, objetos y análisis IA | **Ya implementada en gran parte**: pantalla de habitación con pestañas Objetos / Analizar con IA y conmutador de habitaciones (spec 12 fase F2) | **COMP** (la actual) / **FE** (rediseño) | El análisis no está ligado a una habitación hasta importar; una foto por análisis; la lista de habitaciones es otra ruta | `rooms/room-page.tsx` (546 líneas), `room-tabs`, `room-switcher`, `proposal-panel`, `rooms-page.tsx` | Frontend | Medio-alto (componente grande, estado de propuesta/borrador) | — | `room-screen.test`, `room.test`, `proposal.test`, `room-screen.spec` |
| 8 | Sustituir tablas por tarjetas en móvil | Objetos ya se pliegan en tarjetas (spec 12 R8.3); siguen siendo tablas con scroll horizontal: resultado del presupuesto, plan de cajas (×3), propuesta de IA, detalle de caja | **FE** | Hay que conservar semántica accesible (cabeceras, `caption`) o sustituirla correctamente | `budget-results.tsx`, `packing-plan-page.tsx`, `proposal-panel.tsx`, `box-detail-dialog.tsx` | Frontend | Medio (axe y tests que buscan `table`/`rowheader`) | — | `budget.test`, `packing-plan.test`, `proposal.test`, e2e a 360 px |
| 9 | Gráficos para resultados, volúmenes y cajas | Datos disponibles: `PackingPlanResponse` (volúmenes totales/mobiliario/en cajas, cajas por tamaño, por habitación), `BudgetResponse` (rangos y desglose por escenario), `PlannerProgress` (por fase) | **FE** | **No hay librería de gráficos** y la **CSP prohíbe estilos en línea** (`style-src 'self'`): las librerías que escriben `style=""` fallarían; SVG/CSS propios sí | Nuevos componentes; `packing-plan-page`, `budget-results`, `planner-progress.tsx` | Frontend | Medio (CSP, accesibilidad: equivalente textual; no hay dependencias nuevas aprobadas) | Decidir librería vs SVG propio; revisar CSP | Tests axe, texto alternativo, e2e |
| 10 | Asistente contextual en todas las pantallas | Widget montado en el layout raíz (todas las pantallas autenticadas); el contexto es la **plantilla de ruta** + `data-help-id` del campo enfocado | **COMP** (presencia) / **CONTRATO** (contexto de pantallas nuevas) | El servidor solo acepta rutas y campos de `data/field_help.json` (v1.4.0): `/moves/[id]/details` **no existe** y `screenFromPath` la manda a `/` (sin contexto de mudanza ni ayuda); las rutas de presupuesto/planificador listan ids que ahora viven en otra pantalla | `lib/assistant/route.ts`, `data/field_help.json`, `field-help.generated.ts`, `domain/assistant.py` (`ScreenContext`) | Frontend **y** datos del backend | Medio (silencioso: no hay error visible) | Decidir qué pantallas/campos tienen ayuda | `field-help.sync.test`, `assistant.test`, tests del backend de `ScreenContext` |
| 11 | Experiencia móvil distinta de la de escritorio | Hay adaptaciones puntuales (stepper plegable, barra inferior, tarjetas de objetos); mismas rutas y componentes | **FE** | Mantener una sola ruta por pantalla (el asistente y las migas dependen de ellas) | Layouts y componentes de cada pantalla | Frontend | Medio | — | e2e a 360/768/1280, axe, `guided-flow.spec` (viewports) |
| 12 | Transiciones y animaciones accesibles | Hay regla global `prefers-reduced-motion` (anula animaciones/transiciones); una sola utilidad `transition` en el código | **FE** (CSS) | Librerías JS de animación que apliquen `style=""` quedarían bloqueadas por la CSP; foco y `aria-live` no deben depender de la animación | `app/globals.css`, componentes | Frontend | Bajo-medio | Decidir si se admite una dependencia nueva (hoy ninguna) | Pruebas con `prefers-reduced-motion`, axe, e2e de foco |

### 9.3 Otras limitaciones relevantes para el diseño

1. **CSP estricta (`frontend/src/lib/security/csp.ts`):** `default-src 'self'`, `script-src 'self' 'nonce-…'`, `style-src 'self'` (sin `unsafe-inline`), `img-src 'self' blob:`, `font-src 'self'`, `connect-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`. Implicaciones: fuentes y logos **autoalojados**; sin imágenes remotas ni CDN; sin atributos `style` generados por librerías; iframes solo donde se habilitan por ruta (Turnstile en `/register`, Google Maps en Presupuesto). `CONFIRMADO`.
2. **Estados con muchas peticiones:** cualquier pantalla nueva que reutilice datos del flujo debe consumirlos del `MoveFlowProvider` (hay pruebas que cuentan peticiones; la spec 13 prohibió peticiones duplicadas).
3. **Límites de frecuencia en memoria por instancia** (`interfaces/api/rate_limiting.py`, riesgo aceptado en la spec 03): un diseño que dispare más peticiones (p. ej. un dashboard que calcule el presupuesto) choca con 20/min de presupuesto y 60/min de escrituras por usuario.
4. **El análisis IA es una operación costosa y con cuota:** diseños que animen a «analizar varias fotos» no encajan (una foto por análisis, cuota diaria visible).
5. **Datos sintéticos:** el tarifario y el catálogo de municipios son de prueba; la interfaz muestra avisos. Un rediseño no debe ocultar esos avisos.
6. **Contenido/fotos:** al no almacenar fotos, la interfaz no puede mostrar miniaturas ni galería de habitaciones.

---

## 10. Seguridad, privacidad y accesibilidad

### 10.1 Protecciones que deben conservarse

| Área | Qué hay hoy | Dónde | Debe seguir en servidor |
|---|---|---|---|
| Autenticación | Contraseñas con argon2; JWT de acceso de 15 min; refresco rotatorio en cookie `HttpOnly`, `Secure` en pro, `SameSite=Lax`, ruta `/api/v1/auth` | `infrastructure/security`, `interfaces/api/cookies.py` | Sí |
| Token en cliente | Solo en memoria; nunca en `localStorage`/`sessionStorage` (hay tests que lo verifican) | `lib/session`, tests `storage.spec` | Sí (decisión de cliente) |
| Autorización | Toda consulta filtra por `owner_id`; recurso ajeno = 404 indistinguible; FK compuestas en BD; RLS activada | `application/*`, `models.py`, migración 0004 | **Sí** (no trasladable al frontend) |
| Rutas | `RequireAuth` en `(private)`, `safeNext` contra *open redirect*, `?next=` de «Datos de la mudanza» limitado a la propia mudanza | `features/auth`, `details-page.tsx` | El control real es del servidor |
| Entrada | Esquemas Pydantic `extra="forbid"`, tipos estrictos, patrones (INE, planta 0–30, enums), topes de cuerpo por ruta | `interfaces/api/*_schemas.py` | **Sí** |
| Fotografías | Saneado (JPEG sin metadatos, ≤ 2048 px, ≤ 40 MP), tipos permitidos, tamaño máx., descartadas tras el análisis, nombre de fichero normalizado en el cliente | `infrastructure/image_sanitizer.py`, `lib/photo` | **Sí** |
| Datos personales | Sin direcciones: solo municipio, planta y ascensor; logs con ids y nombres de campo, sin datos | `application/profile/use_cases.py`, spec 13 §OWASP | Sí |
| Almacenamiento cliente | Solo ids y borradores JSON; se limpia al cerrar sesión | `lib/navigation`, `lib/rooms` | Sí |
| Cabeceras | Next: nosniff, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, `Permissions-Policy`, COOP + CSP con nonce; API: nosniff, DENY, no-referrer y `Cache-Control: no-store` en `/auth` y `/users` | `csp.ts`, `interfaces/api/security.py` | Ambos |
| CORS | `allow_credentials=True` con orígenes en lista explícita (`ALLOWED_ORIGINS`) | `main.py` | Sí |
| Proxy | URL base fija, prefijos permitidos, sin `..` ni barras invertidas (anti-SSRF) | `lib/proxy/proxy.ts` | Sí |
| Secretos | Solo por entorno; `.env*` ignorados; `pro` no expone `/docs` ni `/openapi.json` | `.gitignore`, `main.py` | Sí |
| Cuotas y límites | Cuota diaria de análisis y asistente + tope global; rate limits por IP/usuario | `application/quota.py`, `rate_limiting.py` | **Sí** |
| Asistente | Solo lectura; herramientas con lista blanca; propiedad comprobada en cada herramienta; telemetría remota de LangSmith prohibida (`ensure_no_remote_tracing`); defensa ante *prompt injection* | `application/assistant/*`, `infrastructure/assistant_agent.py` | Sí |

### 10.2 Accesibilidad (implementada)

- Teclado: enlace «Saltar al contenido»; foco al `h1` al cambiar de paso/habitación (`use-focus-heading`); stepper, selector de mudanza, pestañas y combobox con patrones ARIA y `Esc`; diálogos con foco atrapado y devuelto.
- Etiquetas y nombres: `Field` asocia `label`, `aria-describedby` y `aria-invalid`; estados con **texto + icono** (nunca solo color); regiones `aria-live` siempre en el DOM (`Alert`, `LiveStatus`).
- Objetivos táctiles ≥ 44 px (`min-h-11`, comprobado en tests a 360 px).
- Movimiento: regla global `prefers-reduced-motion`.
- Contraste: **medido en el navegador** por los e2e con axe (`color-contrast` activado en Playwright; desactivado en jsdom).
- Pruebas: `test/axe.ts` (Vitest/jsdom, serious+critical) y `@axe-core/playwright` (e2e, WCAG 2 A/AA y 2.1 A/AA) en `a11y.spec`, `inventory-a11y.spec`, `guided-flow.spec`, `profile.spec`, `home.spec`, etc.

### 10.3 Riesgos de regresión durante el rediseño visual

Pérdida de foco al cambiar de ruta; solapes entre barra fija, asistente y contenido; contraste de nuevos colores; estados solo por color; eliminación accidental de `aria-live`/`role="status"`; sustitución de tablas por tarjetas sin conservar semántica; inclusión de estilos en línea (bloqueados por la CSP); nuevas fuentes/imágenes remotas (bloqueadas); filtración de datos al cliente en nuevas pantallas. **Pruebas que los detectarían:** `stepper.test`, `header.test`, `guided-flow.spec`, `navigation-header.spec`, `header-dropdown.spec`, `home.spec`, `room-screen.spec`, `inventory-a11y.spec`, `a11y.spec`, `storage.spec` (sin secretos en almacenamiento) y los tests de CSP (`csp.test`, `proxy.test`).

---

## 11. Pruebas y calidad

### 11.1 Inventario (ficheros contados)

| Tipo | Cantidad | Dónde | Notas |
|---|---|---|---|
| Unitarias backend | 101 ficheros | `tests/unit` (domain, application, infrastructure, interfaces) | Incluye propiedades (Hypothesis) en cajas |
| Integración backend | 64 ficheros | `tests/integration` (api, auth, inventory, planner, budget, assistant, persistence, infrastructure) | **Postgres real** (`TEST_DATABASE_URL`; sin ella se omiten) |
| Arquitectura | 19 ficheros | `tests/architecture` | Capas, locks semánticos de catálogos, README/.env.example, Docker, Makefile, CI |
| Unitarias/componentes frontend | 70 ficheros `*.test.ts(x)` | `frontend/src` (Vitest + Testing Library + MSW) | Umbral de cobertura 80 % (líneas, funciones, ramas, sentencias) |
| E2E | 17 specs | `frontend/e2e` (Playwright, Chrome del sistema) | Proyectos `dev` y `pro` (`pro.spec.ts` solo contra `make pro`) |
| Accesibilidad | axe en Vitest y en Playwright | ver §10.2 | Contraste real solo en e2e |
| Responsive | e2e por viewport 360/768/1280 | `guided-flow.spec`, `home.spec`, `navigation-header.spec`, `room-screen.spec` | `CONFIRMADO` por lectura |

### 11.2 Comandos

`make lint` (ruff, ruff format --check, lint-imports, mypy), `make test` (pytest en contenedor con Postgres; exige cobertura de `domain`+`application` ≥ umbral), `make web-lint` / `cd frontend && npm run lint` (ESLint + `tsc --noEmit`), `make web-test` / `npm test` (Vitest con cobertura), `make e2e` (levanta el stack de dev con límites relajados y lanza Playwright), `make api-types`, `make catalog-types`. CI (`.github/workflows/ci.yml`): jobs `lint`, `test` (Postgres como *service*), `security` (`pip-audit`), `docker` (build, `compose config`, Trivy, *smoke*) y `web` (lint, tests, build, `npm audit`, Trivy, *smoke*).

### 11.3 Resultados

- **Observados en la misma sesión, antes de esta auditoría (no repetidos ahora):** backend 4 251 tests y ~99 % de cobertura; frontend 1 279 tests y ~98 % de cobertura; ruff, mypy, lint-imports y ESLint/`tsc` sin errores; Playwright: suite completa en verde salvo `assistant.spec.ts:72` (espera 4 preguntas sugeridas y la app muestra 6), un fallo **previo** y ajeno a la spec 13 (no verificado en `main` limpio).
- **No verificados en esta auditoría:** cualquier resultado actual de pruebas. Deben re-ejecutarse antes de empezar el rediseño para fijar una línea base.

### 11.4 Flujos críticos y huecos

- Cubiertos de punta a punta: flujo guiado y estepper, Inicio, cabecera/selector, habitación, planificador y presupuesto (parcial por Vitest + e2e de la spec 13), acceso cruzado entre usuarios, sesión/almacenamiento.
- **Sin prueba automática detectada o solo con herramientas internas:** `packing/estimate` en frontend (sin consumidor); exportación (no existe); `pro.spec.ts` requiere un entorno `pro` y no corre con `make e2e`; la evaluación del asistente real (Gemini) es manual (`make eval-assistant`).
- **Fallo conocido:** `assistant.spec.ts:72` (chips sugeridos 4 vs 6).
- **Limitaciones para validar visualmente un rediseño:** no hay *visual regression* (capturas de referencia) ni Storybook; la comparación contra la maqueta sería manual. Los tests de componente buscan roles y textos exactos en español, por lo que cambios de copy o de estructura semántica los rompen con facilidad (esperable y deseable).

---

## 12. Infraestructura, configuración y despliegue

| Elemento | Hallazgo | Estado |
|---|---|---|
| Docker (API) | `Dockerfile` multietapa (`builder` → `dev`, `runtime`), usuario no root `10001`, imagen fijada por digest, `PORT` de Cloud Run | CONFIRMADO |
| Docker (web) | `frontend/Dockerfile` (`deps`, `dev`, `build`, `runtime`); `NEXT_PUBLIC_ENABLE_DIAGNOSTICS` y `NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY` se fijan **en build** | CONFIRMADO |
| Compose | Perfiles `dev`, `pro`, `supabase`, `supabase-migrate`, `supabase-ingest`, `supabase-create-user`; servicios `db-*`, `migrate-*`, `api-*`, `web-*`; volúmenes `pgdata-dev/pro` | CONFIRMADO |
| Base de datos | Postgres 17 + pgvector; migraciones Alembic ejecutadas por un servicio de un solo uso antes de la API; verificación `db-check-supabase` | CONFIRMADO |
| Variables | `.env.example` versionado; `.env.dev`/`.env.pro`/`.env.supabase` locales; `Makefile` valida variables obligatorias de `pro` | CONFIRMADO |
| Servicios externos | Gemini, Turnstile, Google Maps Embed (opcional) | CONFIRMADO |
| Health checks | `/health/live` y `/health/ready` (comprueba BD; caché) y *healthchecks* en compose | CONFIRMADO |
| CI | Un workflow con 5 jobs (ver §11.2); sin pasos de despliegue | CONFIRMADO |
| CD / Cloud Run | **No implementado**: `make deploy` falla a propósito (Fase B); no hay Artifact Registry/WIF en el repo; `specs/05-deploy-gcp.md` es «Borrador v0.1» | CONFIRMADO |
| Dependabot | Configurado en `.github/dependabot.yml` (ecosistemas listados en el fichero; no se revisó su contenido en detalle) | CONFIRMADO (existencia) |

**Qué facilita probar la nueva interfaz de forma aislada:** `make dev` levanta el frontend con recarga y el backend con adaptadores *fake* (sin claves ni red) y `make seed-demo` crea un usuario/mudanza de prueba; el frontend se prueba con MSW sin backend (Vitest); `make e2e` usa el mismo stack. **Qué lo dificulta:** requiere Docker para casi todo (incluido `make test`/`lint`); la CSP de producción (más estricta que la de dev: dev permite `unsafe-eval` y websockets) solo se ejercita con `make pro`; no hay entorno desplegado compartido para revisar la maqueta.

---

## 13. Especificaciones SDD y trazabilidad

### 13.1 Estado de las especificaciones (cabeceras)

`00` cerrada v1.5 · `01` cerrada · `02` «lista para revisión» · `03` borrador v0.3 · `03b` implementada v0.2 · `03c` (estado no localizado en cabecera) · `04` borrador v0.2 · `05a` implementada v0.4 · `05` borrador v0.1 · `06` borrador v0.5 · `07a`/`07b`/`07c`/`11` (estado no localizado con búsqueda de cabecera) · `08` cerrada v1.1 · `09` cerrada v1.0 · `10` v1.3 · `11b` cerrada · `12` **implementada** · `13` v1.0 (implementada). *(La lectura de estado es por la cabecera; `INFERIDO` donde no se encontró.)*

### 13.2 Discrepancias relevantes y fuente que prevalece

| # | Discrepancia | Evidencia | Fuente que prevalece para describir el estado actual |
|---|---|---|---|
| 1 | **Pasos del flujo**: la spec 12 (marcada «Implementada») describe **4 pasos** en 9 puntos; el código y la spec 13 (D6 revisada) tienen **5** con «Datos de la mudanza» primero | `specs/12-ux-navigation.md` vs `lib/navigation/steps.ts` (`STEP_ORDER`) | **Código ejecutable** (`steps.ts`) y sus tests |
| 2 | **Ayuda contextual del asistente desfasada**: `field_help.json` (v1.4.0) no tiene `/moves/[id]/details`; los ids `budget_origin_*`/`planner_move_date` están asociados a rutas distintas de la pantalla donde ahora se muestran. `screenFromPath` envía `/details` a `/`. El test `field-help.sync` pasa porque solo comprueba que cada id exista en el código, no que su ruta coincida | `data/field_help.json`, `lib/assistant/route.ts`, `field-help.sync.test.ts` | **Código** (`route.ts` + datos) |
| 3 | **Rate limiting**: `CLAUDE.md` lista `slowapi`; el código usa `limits` con `HitLimiter` propio | `requirements.txt` (`limits==5.8.0`), `rate_limiting.py` | **Código/dependencias** |
| 4 | **Plan de proyecto**: `PLAN_MOVEEASY.md` mantiene las fases genéricas iniciales con casillas sin marcar (líneas ~7–151, numeración de specs distinta de la real) junto a secciones por spec ya cerradas | `specs/PLAN_MOVEEASY.md` | Las secciones por spec posteriores; la parte genérica es histórica |
| 5 | **Estados de cabecera de spec desfasados**: `03`, `04`, `06` figuran como «Borrador» pese a estar implementadas; `05` (despliegue) sigue en borrador y **no** está implementado | cabeceras de `specs/*` | **Código** para lo implementado; la spec `05` describe una Fase B inexistente |
| 6 | **Despliegue**: `deployment.md`/`05` describen CD, WIF y Cloud Run; el repositorio no los contiene | `Makefile` (`deploy`), `ci.yml` | **Código** (no implementado) |
| 7 | **`PATCH /moves/{id}`**: la spec 13 decía que solo editaba el nombre; el contrato acepta también `move_date` | `UpdateMoveRequest` | **Contrato implementado** |
| 8 | **`packing/estimate`**: endpoint implementado y especificado (spec 02) sin consumidor en el frontend actual | grep de consumidores | **Contrato** (disponible, sin uso en UI) |
| 9 | **Análisis UX previos** (`docs/ux-situacion-actual.md`, `ux-navegacion-propuesta.md`): no versionados y anteriores a las fases A–F de la spec 12 y a la spec 13 | cabecera de `ux-situacion-actual.md` | No usar como descripción actual |
| 10 | **Datos reales**: tarifario y municipios sintéticos frente a la intención del producto | `data/budget/tariff.v1.json` (`synthetic`), README | **Datos del repo** |
| 11 | **Pruebas manuales pendientes**: todos los bloques de `docs/pruebas-manuales.md` están «pendientes de ejecución por el autor» (salvo PM-AG07) | `PLAN_MOVEEASY.md`, guía manual | La guía indica lo previsto, no lo verificado por una persona |

### 13.3 Funcionalidades sin respaldo completo

- **Documentadas pero no implementadas:** CD/Cloud Run (Fase B), exportación de presupuesto/checklist (`plan` general), tarifario y municipios reales.
- **Implementadas con especificación parcial:** herramientas de diagnóstico (`/analyze`, `/diagnostics`) y su flag de build; reenvío de campos compartidos de `PUT budget/inputs`/`PUT planner` (spec 13 lo recoge).
- **Documentos a actualizar o crear antes de cambios de UX que alteren comportamiento:** (1) nueva spec de UX/navegación (o `12` v2) que sustituya la lista de 4 pasos, defina la taxonomía de navegación primaria y las reglas de progreso; (2) actualizar `data/field_help.json` + regenerar `field-help.generated.ts` si se crean/renombran pantallas; (3) spec de sistema visual (tokens, componentes, CSP); (4) actualizar `PLAN_MOVEEASY.md`; (5) revisar estados de cabecera de las specs implementadas; (6) actualizar `docs/pruebas-manuales.md` con los casos nuevos. *No se ha modificado ninguna.*

---

## 14. Matriz de impacto del rediseño

Riesgo = probabilidad de regresión o de conflicto con restricciones (técnico). El esfuerzo no se estima en tiempo por falta de base.

| Cambio UX/UI | Frontend | API/backend | Base de datos | Tests | Riesgo | Dependencias |
|---|---|---|---|---|---|---|
| Sistema visual (tokens, tipografía autoalojada, iconos SVG propios) | Alto volumen (63 ficheros `.tsx` no-test usan clases de color escritas a mano) | No | No | Axe/contraste e2e; tests por texto no cambian | **Medio**: contraste y CSP (sin estilos en línea ni fuentes remotas) | Decisión de marca; revisión CSP |
| Navegación lateral / barra inferior | `app-shell`, `stepper`, `step-actions`, `move-selector`, `assistant-widget` | No | No | `stepper`, `header`, `guided-flow`, `navigation-header` | **Medio**: foco, solapes, rutas | Taxonomía de navegación |
| Inicio con progreso y siguiente acción | `home-page`, `summary`, `move-flow-provider` | No (opcional: endpoint agregado) | No | `home-page`, `summary`, `home.spec` | **Medio**: peticiones y límites (presupuesto 20/min) | Decidir 5 pasos vs. agrupación |
| Agrupar Habitaciones/Cajas/Presupuesto/Planificador | `breadcrumbs`, `steps`, rutas, migas | Datos de ayuda del asistente si cambian rutas | No | `steps`, `breadcrumbs`, e2e | **Medio** | Spec de navegación |
| Cajas + Presupuesto como secciones relacionadas | `packing-plan-page`, `budget-page` | No (salvo respuesta única) | No | ambas pantallas + e2e | **Medio-alto** (dos cargas y errores independientes) | Decidir pestañas vs. rutas |
| Habitación/objetos/IA unificados (rediseño) | `room-page` y satélites | No | No | `room-screen`, `proposal`, `room.test`, e2e | **Medio-alto** (546 líneas, borrador) | — |
| Tablas → tarjetas en móvil | `budget-results`, `packing-plan-page`, `proposal-panel`, `box-detail-dialog` | No | No | `budget`, `packing-plan`, `proposal`, axe 360 px | **Medio** (semántica) | — |
| Gráficos de volúmenes/cajas/presupuesto | Nuevos componentes SVG/CSS | No | No | axe + alternativa textual | **Medio** (sin librería; CSP) | Decisión SVG propio vs. dependencia |
| Animaciones/transiciones | CSS; `globals.css` | No | No | Pruebas `prefers-reduced-motion`, foco | **Bajo-medio** | Política de dependencias |
| Asistente contextual en pantallas nuevas | `route.ts`, `field-help.generated.ts` | `data/field_help.json` y validación `ScreenContext` | No | `field-help.sync`, `assistant.test`, backend | **Medio** (fallo silencioso) | Spec/catálogo de ayuda |
| Persistir `content_level` | Preferencia en pantalla | Campo/endpoint nuevo | Columna o tabla de preferencias + migración | API, migración, FE | **Medio** | Decisión de producto |
| Galería/fotos por habitación | Nueva UI | Almacenamiento, endpoints, privacidad | Entidad + migración + (posible) bucket | Seguridad/privacidad nuevas | **Alto** (privacidad, coste, RGPD, CSP de imágenes) | Decisión de producto y legal |
| Exportar presupuesto/checklist | Botones | Casos de uso + render | No (o ninguno) | API + PDF | **Medio** | Decisión de producto |
| Progreso agregado en una llamada | Consumo | Endpoint nuevo | No | API | **Bajo-medio** | Solo si el coste de peticiones lo exige |
| Cambiar el orden de pasos o su número | `steps`, `breadcrumbs`, textos, e2e, guía | No | No | ver §11 | **Medio** (la spec 12 y 13 deben actualizarse) | Spec de navegación |
| Modo oscuro | Tokens + utilidades | No | No | Contraste e2e | **Medio** (hoy 0 usos de `dark:`) | Sistema visual |

---

## 15. Diagnóstico y recomendaciones

### A. Estado actual

Producto funcionalmente completo para el recorrido de una mudanza, con arquitectura limpia y muy bien probada, pero con una capa visual mínima y sin sistema de diseño. El backend es estable y su contrato cubre casi todo lo que la maqueta pide mostrar. La madurez de seguridad y accesibilidad es **alta** (fue requisito desde las primeras specs). Lo más inmaduro: datos reales (tarifas/municipios), despliegue a producción, ejecución humana de las pruebas manuales y mantenimiento documental.

### B. Fortalezas que debemos preservar

- Clean Architecture verificada por contratos y tests; contratos de API tipados y generados.
- Un único punto de carga de estado (`MoveFlowProvider`) y lógica pura de pasos/migas/perfil con tests.
- Perfil unificado de la mudanza (spec 13): evita duplicar preguntas y permite elegir escenario.
- Seguridad: token en memoria, propiedad en BD, CSP con nonce, proxy cerrado, privacidad de fotos.
- Accesibilidad como requisito: foco, ARIA, `aria-live`, 44 px, `prefers-reduced-motion`, axe en unit y e2e.
- Batería de pruebas amplia (≈ 4 250 backend + ≈ 1 280 frontend + 17 specs e2e) y cobertura alta.

### C. Limitaciones principales (las que más condicionan la UX)

1. **CSP estricta**: sin estilos en línea, fuentes/imágenes remotas ni librerías que los usen.
2. **Estado de pasos derivado en cliente**, sin endpoint agregado: Inicio y flujo repiten peticiones; hay límites por usuario.
3. **Perfil con respaldo antiguo y `budget_inputs` NOT NULL**: no se pueden «desasignar» ciertos datos de forma limpia; helpers/distancia existen solo si hay municipios.
4. **Sin persistencia de fotos ni de propuestas de IA**; `content_level` tampoco persiste; el análisis es una foto por vez y con cuota.
5. **Contexto del asistente acoplado a un catálogo de rutas del servidor** (`field_help.json`): pantallas nuevas o renombradas pierden ayuda sin error visible.

### D. Cambios que podemos hacer sin tocar backend

Sistema visual completo (tokens, tipografía autoalojada, iconos SVG propios, modo oscuro); navegación lateral/inferior; Inicio con progreso por pasos y mejor CTA; tarjetas en móvil para presupuesto, plan de cajas y propuesta de IA; gráficos SVG/CSS con los datos que ya devuelve la API; agrupar o renombrar pasos (con actualización de pruebas y migas); animaciones CSS; rediseño de la pantalla de habitación. Todo ello conservando foco, `aria-live`, 44 px y la CSP.

### E. Cambios que requieren una decisión de producto

- Taxonomía de navegación: 5 pasos actuales, agrupación por fases o secciones relacionadas.
- ¿«Datos de la mudanza» es paso 1, ficha editable o ambos? ¿Se mantiene la fecha opcional en el alta de `/moves`?
- ¿Se desea galería de fotos, guardar fotos (privacidad/RGPD, coste) o seguir descartándolas?
- Exportaciones (presupuesto, checklist, inventario) y su formato.
- Política de dependencias nuevas (gráficos/animación) frente a SVG/CSS propios.
- Alcance móvil frente a escritorio y modo oscuro.

### F. Cambios que requieren backend

Persistir `content_level`; almacenar fotos/galería (almacenamiento, entidad, migración, privacidad); persistir propuestas de IA entre dispositivos; endpoint de progreso agregado (solo si el coste de peticiones lo justifica); exportaciones; recordatorios/notificaciones; actualizar `field_help.json` y validación del contexto de pantalla para rutas nuevas; retirar la doble escritura/columnas antiguas (spec posterior).

### G. Riesgos de regresión

- Contratos con doble escritura (`PUT budget/inputs`, `PUT planner`) y su regresión de importes.
- Foco/teclado/lector de pantalla al cambiar de ruta; solapes entre barra fija, asistente y contenido.
- CSP (estilos/fuentes/imágenes nuevos bloqueados), contraste de nuevos colores, tablas convertidas en tarjetas sin semántica.
- Peticiones duplicadas y límites por usuario al reutilizar datos en más pantallas.
- Propiedad por usuario/mudanza (no debe moverse al cliente); almacenamiento en cliente (no guardar token ni datos sensibles).
- Tests que buscan textos/roles en español: un cambio de copy los rompe (conviene decidir el copy antes).

### H. Orden recomendado

1. **Decisiones de UX y alcance** (§15.E): taxonomía de navegación, papel de «Datos de la mudanza», exportaciones/fotos, dependencias.
2. **Especificaciones**: spec de navegación/UX (sucesora de 12 con 5 pasos), spec de sistema visual (tokens, componentes, CSP), actualización de `field_help.json` si hay rutas nuevas; actualizar `PLAN_MOVEEASY.md`.
3. **Línea base de pruebas**: re-ejecutar toda la batería (lint, `make test`, Vitest, e2e) y resolver o documentar `assistant.spec.ts:72`.
4. **Sistema visual** (tokens y 5–6 componentes con valor real) con comprobación de contraste y CSP.
5. **Navegación** (shell, stepper, barra inferior) antes de las pantallas, porque condiciona migas, foco y solapes.
6. **Pantallas** de menor a mayor riesgo: Inicio → Datos → Presupuesto → Cajas → Planificador → Habitación (la más compleja al final).
7. **Integración con la lógica existente**: reutilizar `MoveFlowProvider`/perfil; no añadir peticiones; mantener los contratos.
8. **Pruebas funcionales, responsive y de accesibilidad**, actualizando textos esperados; añadir comprobación de contexto del asistente por ruta.
9. **Revisión visual contra la maqueta** (manual; considerar capturas de referencia).

---

## 16. Anexos

### 16.1 Documentos auxiliares propuestos (no creados)

| Documento | Por qué |
|---|---|
| `specs/14-ux-navegacion-v2.md` (o v2 de la 12) | Sustituye las referencias de 4 pasos y recoge la decisión de navegación del rediseño |
| `specs/15-sistema-visual.md` | Tokens, componentes base, restricciones de CSP y reglas de accesibilidad compartidas |
| `docs/auditoria/MATRIZ-PANTALLAS-MAQUETA.md` | Correspondencia pantalla actual ↔ pantalla de la maqueta, campo a campo, para detectar datos faltantes |
| Actualización de `data/field_help.json` | Contexto del asistente para las rutas nuevas (requiere cambio de datos del backend) |

### 16.2 Qué no se ha podido verificar

- Ejecución actual de las pruebas y linters (no se ejecutaron en esta fase).
- Aspecto real de las pantallas, contraste efectivo y comportamiento táctil.
- El contenido del historial de git (secretos antiguos) y el detalle de la configuración de Dependabot.
- Funcionamiento con Gemini real, Supabase real y claves reales de Turnstile/Maps (según el plan, pendientes del autor).
- Que el fallo `assistant.spec.ts:72` ya existiera en `main` limpio (se asume por no haber tocado ese código).
- Cuál es el consumidor previsto de `POST /packing/estimate` en la UI.
- Rendimiento y comportamiento con varias instancias (los límites de frecuencia son por instancia).
