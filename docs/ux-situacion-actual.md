# MoveEasy — Situación actual del frontend (base para el rediseño UX/UI)

| | |
|---|---|
| **Qué es** | Análisis de solo lectura del frontend actual. No se ha modificado código, estilos ni navegación. |
| **Estado analizado** | `main` en `9fa21c5` (PR #51, fase F2 de la spec 12 fusionada) |
| **Alcance** | `frontend/` completo. El backend solo se cita para explicar qué consume cada pantalla. |
| **Convenciones** | Rutas con `[id]` = UUID de mudanza. «No determinado» = no se puede asegurar desde el código. «A)» = confirmado por el código; «B)» = a revisar con criterio de diseño. |
| **Documentos relacionados** | `specs/12-ux-navigation.md` (decisiones de navegación ya implementadas), `docs/ux-navegacion-propuesta.md` (análisis previo, **anterior** a las fases A–F: su diagnóstico ya no describe la app actual). |

---

## 1. Arquitectura actual del frontend

### 1.1 Stack

| Pieza | Valor | Dónde |
|---|---|---|
| Framework | Next.js 16.3.8, App Router, React 19.3, TypeScript 5.9 estricto | `frontend/package.json`, `frontend/src/app` |
| Estilos | Tailwind CSS 4.3 con utilidades en línea. **Sin tema propio** (sin tokens, sin fuentes definidas, sin modo oscuro) | `src/app/globals.css` (solo foco visible y `prefers-reduced-motion`), `postcss.config.mjs` |
| Tipos de la API | Generados con `openapi-typescript` | `src/lib/api/schema.d.ts`, alias en `src/lib/api/types.ts` |
| Tests | Vitest + Testing Library + MSW + axe (unitarios/componente); Playwright + axe (E2E) | `src/**/*.test.*`, `e2e/` |
| Seguridad web | CSP con nonce por petición, `style-src 'self'`, cabeceras en el proxy de Next | `src/proxy.ts`, `src/lib/security/csp.ts` |
| Proxy a la API | *Route handler* que reenvía `/api/*` a `API_INTERNAL_URL` (un único origen para el navegador) | `src/app/api/[...path]/route.ts`, `src/lib/proxy/` |

### 1.2 Estructura de carpetas

```
frontend/src/
  app/                      Rutas (App Router): solo montan una pantalla de features/
    layout.tsx              Layout raíz: providers + AppShell + AssistantWidget
    (private)/layout.tsx    Grupo privado: RequireAuth + ProfileProvider
    (private)/moves/[id]/layout.tsx   Marco de pasos (stepper + botones) de una mudanza
    login/ register/        Públicas
    api/[...path]/ health/  Route handlers (no son pantallas)
  components/               UI genérica: app-shell, form (Field/Alert/SubmitButton), modal, confirm-dialog, live-status
  features/                 Una carpeta por dominio (pantallas + componentes + hooks propios)
    auth/ account/ home/ moves/ rooms/ budget/ planner/ assistant/
    navigation/ proposals/ analysis/ diagnostics/ common/
  lib/                      Lógica sin React (cliente API, sesión, validaciones, formateo)
    api/ session/ navigation/ home/ rooms/ inventory/ budget/ planner/ assistant/ photo/ labels/ ...
  test/                     Utilidades de test
```

### 1.3 Layouts y orden de proveedores

| Capa | Archivo | Qué aporta |
|---|---|---|
| Raíz | `app/layout.tsx` | `AppProvider` (sesión + cliente API) → `NavigationGuardProvider` (aviso de cambios sin guardar) → `ProposalProvider` (propuestas de IA en memoria) → `AssistantProvider` (chat) → `AppShell` + `AssistantWidget` |
| `AppShell` | `components/app-shell.tsx` | Cabecera (logo, selector de mudanza, Cuenta, Diagnóstico si hay flag, Cerrar sesión), migas, `<main>` enfocable, enlace «Saltar al contenido». Dentro monta `NavigationDataProvider` (lista de mudanzas + activa) y `MoveFlowProvider` (estado de los pasos) |
| Privado | `app/(private)/layout.tsx` | `RequireAuth` + `ProfileProvider` (`GET /users/me`) |
| Mudanza | `app/(private)/moves/[id]/layout.tsx` | `MoveFlowFrame`: stepper, aviso del paso, contenido, botones Anterior/Siguiente |

### 1.4 Componentes principales

| Pieza | Dónde |
|---|---|
| Cabecera y menú móvil | `components/app-shell.tsx` |
| Selector de mudanza + acceso directo a pasos | `features/navigation/move-selector.tsx` |
| Migas | `features/navigation/breadcrumb-nav.tsx`, lógica en `lib/navigation/breadcrumbs.ts` |
| Stepper, aviso del paso, Anterior/Siguiente | `features/navigation/stepper.tsx`, `step-notice.tsx`, `step-actions.tsx`, `move-flow-frame.tsx` |
| Pantallas | ver §2 |
| Asistente de chat (flotante) | `features/assistant/assistant-widget.tsx` + `assistant-context.tsx` |

### 1.5 Gestión de estado

| Estado | Mecanismo | Dónde | Persistencia |
|---|---|---|---|
| Sesión (token de acceso) | Variable de módulo + `useSyncExternalStore` | `lib/session/session.ts`, `features/auth/session-context.tsx` | **Solo memoria**; la sesión se restaura con la cookie HttpOnly de refresh |
| Perfil y cuota | Contexto con `GET /users/me` | `features/account/profile-context.tsx` | Memoria |
| Lista de mudanzas y mudanza activa | Contexto compartido (lo calcula la cabecera) | `features/navigation/use-navigation-data.ts`, `navigation-data-context.tsx` | Memoria; «última abierta» en `localStorage` (`moveeasy.lastMoveId`) |
| Estado de los pasos de la mudanza | Proveedor único, eager dentro de `/moves/[id]/*`, perezoso fuera | `features/navigation/move-flow-provider.tsx` | Memoria |
| Datos de cada pantalla | `useResource` (carga con `AbortController`; **sin caché**) | `features/common/use-resource.ts` (11 usos) | Memoria |
| Propuestas de IA | Contexto por habitación | `features/proposals/proposal-context.tsx` | Memoria + borrador en `sessionStorage` |
| Conversación del asistente | Contexto | `features/assistant/assistant-context.tsx` | **Solo memoria** (no persiste) |
| Cambios sin guardar | Contexto con confirmación | `features/navigation/navigation-guard.tsx` | Memoria |
| Última habitación abierta | Servicio | `lib/rooms/last-room.ts` | `localStorage` (`moveeasy.lastRoom:{moveId}`) |
| Filtros, nivel de contenido, pestaña de formularios | `useState` local de cada pantalla | cada `*-page.tsx` | Se pierden al salir (pestaña de habitación: en la URL `?tab=`) |

Sin librería global de estado (ni Redux, Zustand, React Query o SWR).

### 1.6 Formularios

- **Sin librería de formularios.** Campos no controlados con `ref` y validación manual (login, registro, crear mudanza, diálogos) o controlados con `useState` (presupuesto, planificador, alta de habitación con objetos iniciales).
- Componentes comunes: `Field` (etiqueta + pista + error asociados), `Alert` (región `aria-live`), `SubmitButton` — `components/form.tsx`.
- Las validaciones viven en `lib/` (`lib/inventory/text.ts`, `initial-items.ts`, `lib/budget/budget.ts`, `lib/planner/planner.ts`) y se repiten en servidor.
- Patrón común: bloqueo de doble envío con `ref`, cuenta atrás ante `429` (`useCountdown`), error por código de la API.

### 1.7 Autenticación

| Aspecto | Implementación | Dónde |
|---|---|---|
| Token de acceso | Solo en memoria, nunca en almacenamiento | `lib/session/session.ts` |
| Refresh | Cookie HttpOnly con `Path=/api/v1/auth`; un único refresh en vuelo por pestaña y entre pestañas (`navigator.locks`) | `lib/session/refresher.ts` |
| Restauración al cargar | `session.restore()` una vez; mientras tanto las rutas privadas muestran «Cargando…» | `session-context.tsx`, `require-auth.tsx` |
| Protección de rutas | `RequireAuth` redirige a `/login?next=<ruta>`; `RedirectIfAuthenticated` saca de `/login` y `/register` | `features/auth/` |
| Destino tras entrar | `safeNext` (solo rutas internas) | `features/auth/safe-next.ts` |
| Cierre de sesión entre pestañas | `BroadcastChannel` | `session.ts` |
| Registro | Pide a la API si el registro está abierto y la clave del captcha (falla cerrado) | `register-screen.tsx`, `turnstile-widget.tsx` |

### 1.8 Errores

- `ApiError` con `status`, `code`, `details` y `Retry-After` — `lib/api/errors.ts`. Un diccionario traduce **cada código de la API a un mensaje en español** (`MESSAGES`, ~55 códigos) con un genérico de reserva.
- Un único cliente (`lib/api/client.ts`) con refresh reactivo (un refresh y un reintento ante `401`) y cierre de sesión si el refresh falla de verdad.
- Cada pantalla decide cómo mostrarlo (ver §10). **No hay `error.tsx` ni `loading.tsx` de Next** ni *error boundary* global: un fallo de renderizado no tiene pantalla propia. **No determinado** qué vería el usuario ante una excepción no controlada (comportamiento por defecto de Next).

### 1.9 Cliente y servicios de la API

| Pieza | Dónde |
|---|---|
| Cliente HTTP (JSON, multipart, blobs, refresh, errores) | `lib/api/client.ts` |
| Un método por endpoint (con `id()` que codifica ids de la URL) | `lib/api/endpoints.ts` |
| Composición (`createApp`: sesión, API, procesador de fotos) | `lib/app.ts` |
| Asistente (SSE por `fetch`) | `lib/assistant/sse.ts` + `assistantChat` |

### 1.10 Hooks y utilidades relevantes

`useResource`, `useCountdown` (esperas por `429`), `useDebounced`, `usePhotoAnalysis` (foto → reducida → análisis), `useNavigationData`, `useMoveSummary` (Inicio), `useRoomDraft` (borrador de propuesta), `useFocusHeadingOnStep` (foco al `h1`), `useUnsavedGuard`. Funciones puras con tests: `deriveStepStates`/`recommendedStep` (`lib/navigation/steps.ts`), `buildMoveSummary`/`daysUntil` (`lib/home/`), `resolveActiveMove`/`pickDefaultMove` (`lib/navigation/last-move.ts`), `proposalDraft`, `lastRoom`, `parseRoomTab` (`lib/rooms/`).

---

## 2. Mapa completo de pantallas

### 2.1 Resumen

| # | Pantalla | Ruta | Componente | Estado |
|---|---|---|---|---|
| 1 | Iniciar sesión | `/login` | `features/auth/login-form.tsx` | Completa |
| 2 | Crear cuenta | `/register` | `register-screen.tsx` + `register-form.tsx` | Completa (depende de la config del servidor) |
| 3 | Inicio | `/` | `features/home/home-page.tsx` | Completa |
| 4 | Mis mudanzas | `/moves` | `features/moves/moves-page.tsx` | Completa |
| 5 | (Entrada a una mudanza) | `/moves/[id]` | `features/moves/move-entry.tsx` | Completa (sin contenido: redirige) |
| 6 | Habitaciones (paso 1) | `/moves/[id]/rooms` | `features/moves/rooms-page.tsx` | Completa |
| 7 | Habitación | `/moves/[id]/rooms/[roomId]` | `features/rooms/room-page.tsx` | Completa |
| 8 | Cajas y materiales (paso 2) | `/moves/[id]/packing` | `features/moves/packing-plan-page.tsx` | Completa |
| 9 | Presupuesto (paso 3) | `/moves/[id]/budget` | `features/budget/budget-page.tsx` | Completa; **tarifario sintético en dev** (en pro depende de los datos cargados: No determinado) |
| 10 | Planificador (paso 4) | `/moves/[id]/planner` | `features/planner/planner-page.tsx` | Completa |
| 11 | Cuenta | `/account` | `features/account/account-page.tsx` | Completa |
| 12 | Mudanza no encontrada | (dentro de las rutas de mudanza) | `features/navigation/move-not-found.tsx` | Completa |
| 13 | Página no encontrada | cualquier ruta inexistente | `app/not-found.tsx` |
|  | ↳ **Estado tras 14m: mejorado, no resuelto del todo.** «Página no encontrada» y «Mudanza no encontrada» usan el patrón centrado con icono y enlace; sigue sin cabecera contextual de la mudanza (no se sabe si existe) ni sugerencias. | | Mínima |
| 14 | Redirección de `/packing` | `/packing` | `features/moves/packing-redirect.tsx` | Completa (sin contenido) |
| 15 | Analizar habitación (calibración) | `/analyze` | `features/analysis/analyze-page.tsx` | **Provisional**: solo con el flag de diagnóstico |
| 16 | Diagnóstico | `/diagnostics` | `features/diagnostics/diagnostics-page.tsx` | **Provisional**: solo en desarrollo |
| 17 | Asistente (panel flotante) | todas las privadas | `features/assistant/assistant-widget.tsx` | Completa (ver §12) |

### 2.2 Ficha de cada pantalla

**1. Iniciar sesión — `/login`**
- Finalidad: entrar. Acceso: usuario sin sesión; redirección desde `RequireAuth`; tras cerrar sesión.
- Muestra: email, contraseña, enlace «Crear cuenta». Datos: ninguno previo (`?next=`).
- Acciones: entrar. Llamadas: `POST /auth/login`. Sale a: la ruta `next` válida o `/`; a `/register`.
- Llega desde: `RequireAuth` (cualquier ruta privada sin sesión), cierre de sesión, borrado de cuenta.
- Estados: validación local, error por código, cuenta atrás en `429`, «Entrando…».

**2. Crear cuenta — `/register`**
- Finalidad: alta. Antes de pintar el formulario consulta la configuración pública (registro abierto o cerrado, captcha).
- Llamadas: config pública del servidor (al cargar), `POST /auth/register`; luego inicia sesión y va a `/`.
- Estados: comprobando, error con «Reintentar» (**falla cerrado**: no muestra formulario), registro cerrado, captcha (Turnstile) obligatorio si el servidor lo pide.
- Presentación (spec 14c): layout inmersivo del login (`AccessLayout`: foto, bienvenida y tarjeta con el h1 «Crear cuenta»); a 360 px el grupo de Turnstile ocupa todo el ancho útil de la tarjeta para que el widget de 300 px quepa.

**3. Inicio — `/`**
- Finalidad: resumen y punto de entrada. Acceso: tras login; logo de la cabecera.
- Muestra: «Has iniciado sesión como…», cuota de análisis, y uno de tres estados: **tutorial** (sin mudanzas), **tarjeta de resumen** de la mudanza activa, o **error del listado** con «Reintentar». Lista breve de «Otras mudanzas».
- Primera vez (spec 14n): sin mudanzas, el tutorial va en un hero (con el CTA «Nueva mudanza») y debajo «Tu mudanza en 5 pasos» con un render por paso (tarjetas sin enlace); los estados vacíos de Mis mudanzas, Habitaciones, Habitación, Analizar, Cajas y Planificador llevan una ilustración decorativa (`EmptyState` o fondo CSS) que solo aparece con el vacío confirmado y desaparece si no carga.
- Resumen: nombre, fecha y días restantes, m³ totales, objetos pendientes de revisión, cajas estimadas, rango de presupuesto, % del checklist y **un único CTA «Continuar: {paso}»**.
- Datos: lista de mudanzas (compartida con la cabecera), perfil, y 4 peticiones paralelas de la mudanza activa.
- Llamadas: `GET /users/me`, `GET /moves`, `GET /moves/{id}`, `GET /moves/{id}/packing-plan`, `GET /moves/{id}/budget`, `GET /moves/{id}/planner/progress` (+ `budget/inputs` o `planner` solo si fallan los anteriores).
- Sale a: `/moves` («Nueva mudanza»), el paso recomendado, `/moves/{id}` (otras mudanzas).

**4. Mis mudanzas — `/moves`**
- Finalidad: crear, renombrar, borrar y abrir mudanzas. Acceso: desplegable de la cabecera («Todas mis mudanzas», «Nueva mudanza»), «Nueva mudanza» de Inicio, redirecciones.
- Muestra: formulario (nombre + fecha opcional) y lista (nombre, fecha, «Renombrar», «Borrar»).
- Llamadas: `GET /moves`, `POST /moves`, `PATCH /moves/{id}` (solo nombre), `DELETE /moves/{id}`. Tras crear: `router.push(/moves/{nuevo}/rooms)`.
- **Importante:** la fecha solo se puede fijar **al crear**; no hay forma en la interfaz de cambiarla después (el diálogo de renombrar solo edita el nombre).

**5. Entrada a una mudanza — `/moves/[id]`**
- No tiene contenido: espera a los datos del flujo y hace `router.replace` al **primer paso sin completar** (Habitaciones → Cajas → Presupuesto → Planificador; si todo está completo, el último). Muestra «Mudanza no encontrada» ante 404 y «Reintentar» ante un fallo de red.
- Llega desde: la lista de mudanzas, el selector, «Otras mudanzas» de Inicio.

**6. Habitaciones — `/moves/[id]/rooms`**
- Finalidad: paso 1. Muestra: título «Habitaciones», nombre y fecha de la mudanza, volumen total y objetos pendientes de revisión, enlace «Continuar en {última habitación}», tarjetas de habitación (nombre, tipo, nº de objetos, volumen, pendientes).
- Acciones: «Añadir habitación» (nombre, tipo y **objetos iniciales opcionales**), abrir una habitación.
- Llamadas: `GET /moves/{id}` (una vez más que el flujo), `POST /moves/{id}/rooms`, `POST /rooms/{id}/items/import` y `PATCH /items/{id}` (objetos iniciales; si falla se borra la habitación con `DELETE /rooms/{id}`).
- Aviso opcional por `?aviso=habitacion-borrada`.

**7. Habitación — `/moves/[id]/rooms/[roomId]`**
- Finalidad: gestionar objetos y analizar fotos. Muestra: conmutador de habitaciones (si hay ≥ 2), título, tipo, nº de objetos y volumen, pendientes, aviso de **propuesta recuperable**, resultado del guardado, y dos pestañas (`?tab=objects|analyze`).
- Pestaña **Objetos**: filtros (texto, categoría, estado), objetos por categoría (tabla en escritorio, tarjetas en móvil), alta/edición/borrado, resolución de «sin catalogar».
- Pestaña **Analizar con IA**: cuota, foto (cámara/galería/archivo), propuesta editable con «Guardar en la habitación», «Reemplazar» o «Descartar».
- Acciones de cabecera: «Añadir objeto», «Renombrar habitación», «Borrar habitación».
- Llamadas: `GET /rooms/{id}` (la cabecera lo pide además para la miga), `GET /catalog`, `POST /rooms/{id}/items`, `PATCH`/`DELETE /items/{id}`, `POST /rooms/analyze` (multipart), `POST /rooms/{id}/items/import`, `PATCH`/`DELETE /rooms/{id}`.
- Sale a: otra habitación (conmutador), `/rooms` (volver, o tras borrar), `/rooms?aviso=…` si la habitación ya no existe.

**8. Cajas y materiales — `/moves/[id]/packing`**
- Finalidad: paso 2. Muestra: título **«Plan de cajas»**, nivel de contenido, resumen (cajas a comprar y previstas por tamaño, materiales, cajas delicadas), aviso de provisionales, descarga de **etiquetas PDF**, filtros (habitación, tamaño, solo delicadas), cajas por habitación con llenado, «fuera de cajas» y contenido estimado.
- Llamadas: `GET /moves/{id}/packing-plan?content_level=…` (se repite al cambiar el nivel), `POST …/box-labels` (PDF).
- Estados: calculando, error por código, vacío («Aún no hay objetos para encajar» con enlace).

**9. Presupuesto — `/moves/[id]/budget`**
- Finalidad: paso 3. Formulario: municipio de origen y destino (buscador con sugerencias), planta y ascensor de origen/destino, ayudantes, distancia opcional. Resultado: tres escenarios (empresa con embalaje, empresa solo transporte, por tu cuenta) con rango, desglose y avisos; mapa de empresas cercanas bajo demanda.
- Llamadas: `GET /moves/{id}` (extra), `GET …/budget/inputs`, `PUT …/budget/inputs`, `GET …/budget` (se calcula al entrar si hay datos guardados y tras guardar), `DELETE …/budget/inputs`, `GET /geo/municipalities?q=` (con *debounce*), y el iframe de Google Maps (sin backend).
- Estados: cargando, error, sin inventario («Aún no hay inventario…» con enlace), `429` con cuenta atrás, borrado con confirmación.

**10. Planificador — `/moves/[id]/planner`**
- Finalidad: paso 4. **Primera vez:** cuestionario (fecha, cómo te mudas, vivienda actual, ascensores, otros datos) → «Crear mi planificador». **Después:** checklist por fases con progreso, filtros (fase, estado, urgencia), tareas vencidas, tareas propias, acciones por tarea (hecha/pendiente/omitir, cambiar fecha, «Preguntar al asistente», enlace a Cajas o Presupuesto), editar datos, regenerar, eliminar.
- Llamadas: `GET /moves/{id}` (extra), `GET …/planner` (extra respecto al flujo), `GET …/planner/items`, `PUT …/planner` (también con `dry_run`), `PATCH`/`POST`/`DELETE …/planner/items`, `POST …/planner/regenerate`, `DELETE …/planner`.
- Estados: cargando, error, sin planificador (formulario), versión en conflicto (otra pestaña).

**11. Cuenta — `/account`**
- Muestra: email, fecha de alta, cuota de análisis; «Cerrar sesión»; «Borrar mi cuenta» (diálogo con contraseña). Llamadas: `GET /users/me`, `POST /auth/logout`, `DELETE /users/me`.
- Presentación (spec 14c): ancho fluido en el shell y cuadrícula de tarjetas por container query (1 columna; 2 desde ≈ 640 px de contenedor): Perfil, cuota, sesión y borrado de cuenta (tarjeta en tono `danger-soft`).

**12–14. Pantallas de apoyo**
- *Mudanza no encontrada*: título, texto, enlace a `/moves` (cuando la API devuelve 404 para una mudanza ajena o borrada).
- *Página no encontrada*: título y «Volver al inicio».
- `/packing`: redirige a `Cajas` de la última mudanza válida o a `/moves`.

**15–16. Provisionales**
- `/analyze`: análisis suelto para calibrar, **solo con `NEXT_PUBLIC_ENABLE_DIAGNOSTICS=true` en el build**; sin el flag redirige a `/moves`. Sin enlace en ningún menú.
- `/diagnostics`: estado de la API, sesión y cuota. Existe solo con el flag (404 real en producción). Enlace «Diagnóstico» en la cabecera solo con el flag.

---

## 3. Mapa de navegación actual

### 3.1 Flujo principal

```
                         ┌────────────── (cualquier ruta privada sin sesión) ──────────────┐
                         ▼                                                                  │
/register ──registro──►(login automático)──┐                                                │
   ▲                                       ▼                                                │
/login ◄──────── ?next=<ruta> ────────► INICIO  /                                           │
   │ entrar → next válido | /                │                                              │
   │                         ┌───────────────┼──────────────────────────────┐               │
   │                         ▼               ▼                              ▼               │
   │                  (sin mudanzas)   (con mudanzas)               (error del listado)     │
   │                   Tutorial 3 pasos  Tarjeta de resumen         «Reintentar»            │
   │                   [Nueva mudanza]   [Continuar: {paso}]                                │
   │                         │               │ + «Otras mudanzas»                           │
   │                         ▼               ▼                                              │
   │                    /moves  ──crear──► /moves/{id}/rooms (siempre)                      │
   │                    lista: abrir ──► /moves/{id} ──redirige──► PASO RECOMENDADO          │
   │                                                                                        │
   │   ┌─────────────────────── STEPPER (4 pasos, todos accesibles) ───────────────────────┐│
   │   │ 1 Habitaciones ── 2 Cajas y materiales ── 3 Presupuesto ── 4 Planificador         ││
   │   │  /rooms            /packing                /budget          /planner               ││
   │   │   │ tarjeta                                                                         ││
   │   │   ▼                                                                                 ││
   │   │ /rooms/{roomId}  [pestañas Objetos | Analizar con IA]  [conmutador de habitaciones]││
   │   └────────────────────────────────────────────────────────────────────────────────────┘│
   │  Cada paso: «← Anterior» / «Siguiente: {nombre} →»; migas; desplegable de la cabecera   │
   └── /account ── «Cerrar sesión» ──────────────────────────────────────────────────────────┘
```

Fuera del flujo: `/packing` → (redirección) Cajas de la última mudanza o `/moves`; `/analyze` y `/diagnostics` solo con flag.

### 3.2 Navegación por enlaces/botones (visible para el usuario)

| Desde | Elemento | Destino |
|---|---|---|
| Cabecera | Logo | `/` |
| Cabecera | Botón «Mudanza activa: …» (desplegable) | **4 pasos** de la activa, «Otras mudanzas», «Todas mis mudanzas» (`/moves`), «Nueva mudanza» (`/moves`) |
| Cabecera | «Cuenta» / «Cerrar sesión» / «Diagnóstico» (flag) | `/account` / logout / `/diagnostics` |
| Cabecera (móvil) | Botón «Menú» | Despliega Cuenta, Diagnóstico y Cerrar sesión |
| Migas | `Mudanzas › {mudanza} › {paso} › {habitación}` (móvil: `‹ {mudanza}`) | `/moves`, `/moves/{id}` (redirige), paso, — |
| Stepper (`/moves/{id}/*`) | 4 pasos | `/moves/{id}/{paso}` (móvil: botón «Paso N de 4» que despliega) |
| Barra de pasos | «← Anterior» / «Siguiente: … →» | Paso anterior/siguiente (barra fija inferior en móvil) |
| Inicio | CTA «Continuar: {paso}» | Paso recomendado |
| Inicio | «Nueva mudanza» (tutorial) | `/moves` |
| Inicio | «Otras mudanzas» | `/moves/{id}` → paso recomendado |
| `/moves` | Nombre de mudanza | `/moves/{id}` |
| `/moves` | Crear | `/moves/{nuevo}/rooms` |
| `/rooms` | Tarjeta de habitación / «Continuar en…» | `/rooms/{roomId}` |
| Habitación | Conmutador de habitaciones | `/rooms/{otra}` (conserva `?tab=`) |
| Habitación | Pestañas | misma ruta con `?tab=` |
| Habitación | «← Volver a la mudanza» | `/rooms` (pide confirmación si hay propuesta sin guardar) |
| Planificador | Enlace de una tarea | `/moves/{id}/packing` o `/budget` |
| Planificador | «Preguntar al asistente» | Abre el asistente con una pregunta |
| Cuenta | «Cerrar sesión» | `/login` (a través de `RequireAuth`) |

### 3.3 Navegación programática, redirecciones y condicionantes

| Origen | Condición | Destino |
|---|---|---|
| `RequireAuth` | sin sesión | `/login?next=<ruta>` |
| `RedirectIfAuthenticated` (`/login`, `/register`) | con sesión | `next` interno o `/` |
| Login / Registro correcto | — | `next` interno o `/` (el registro inicia sesión solo) |
| `MoveEntry` (`/moves/{id}`) | datos cargados | `router.replace(paso recomendado)` |
| Crear mudanza | — | `router.push(/moves/{id}/rooms)` |
| Borrar habitación | — | `router.push(/rooms)` |
| Habitación inexistente (404) | — | `router.replace(/rooms?aviso=habitacion-borrada)` |
| `/packing` | última mudanza válida | `/moves/{id}/packing`; si no, `/moves` |
| `/analyze` | sin flag | `redirect("/moves")` (en el servidor) |
| Mudanza 404 | — | **No redirige**: muestra «Mudanza no encontrada» |
| Borrar cuenta | — | sesión cerrada, `/login` |
| Cambio de pestaña/habitación | — | `router.replace` (pestaña) / `router.push` (selector móvil) |
| Enlaces internos con cambios sin guardar | propuesta de IA pendiente | Confirmación «Tienes cambios sin guardar» (los enlaces del conmutador no la piden) |

### 3.4 Condicionada por «existencia de mudanza»

| Situación | Qué ocurre |
|---|---|
| Usuario sin mudanzas | Inicio muestra tutorial; la cabecera ofrece «Crear mi primera mudanza»; `/packing` va a `/moves` |
| Con mudanzas, sin «última abierta» válida | La activa es la **modificada más recientemente** (se guarda como «última abierta» solo al entrar en una) |
| URL con mudanza ajena/borrada | «Mudanza no encontrada»; el selector queda sin activa |
| Fallo al cargar el listado | La cabecera muestra «Reintentar mudanzas»; Inicio, error con «Reintentar» |

### 3.5 Atrás/adelante del navegador

- La pestaña activa (`?tab=`) y la habitación están en la URL, así que Atrás/Adelante funcionan; el cambio de pestaña usa `replace` (no añade historial).
- `/moves/{id}` es una redirección con `replace`: no queda en el historial.
- Los **filtros, el nivel de contenido, el formulario de presupuesto sin enviar y los formularios del planificador no están en la URL**: volver atrás los reinicia.
- El aviso de «cambios sin guardar» **no se dispara con Atrás/Adelante** del navegador (limitación del App Router, documentada en el código); sí con enlaces internos, cierre de sesión y recarga/cierre de pestaña (`beforeunload`).

---

## 4. Relación pantalla ↔ API

### 4.1 Llamadas comunes a toda pantalla privada

| Llamada | Cuándo | Quién la hace | Observación |
|---|---|---|---|
| `POST /auth/refresh` | Al cargar la app | `session.restore()` | Mientras tanto: «Cargando…» |
| `GET /users/me` | Al montar la zona privada | `ProfileProvider` | Una vez por carga; se repite si se pulsa «Reintentar» |
| `GET /moves` | **En cada cambio de ruta**, al abrir el selector y tras crear/renombrar/borrar | `useNavigationData` (cabecera) | Lista acotada (máx. 5 por usuario) |
| `GET /moves/{id}` + `budget/inputs` + `planner` | En cada cambio de ruta **dentro de `/moves/{id}/*`**; fuera, solo al abrir el desplegable | `MoveFlowProvider` | Alimentan stepper, aviso del paso y desplegable |
| `GET /rooms/{id}` | En rutas de habitación | `useNavigationData` (miga) | **Duplica** la que hace `RoomPage` |

### 4.2 Por pantalla

| Pantalla | Llamadas propias | Cuándo | Qué ocurre si carga / falla / no hay datos |
|---|---|---|---|
| Login | `POST /auth/login` | Al enviar | «Entrando…» / mensaje por código; `429` → cuenta atrás / — |
| Registro | config pública; `POST /auth/register` | Al montar / al enviar | «Comprobando…» / «Reintentar» (sin formulario) / registro cerrado |
| Inicio | `GET /moves/{id}`, `/packing-plan?content_level=normal`, `/budget`, `/planner/progress` en paralelo | Al montar con mudanza activa | Cada bloque por separado: «Cargando…» / «No disponible» + «Reintentar» / «Pendiente» (404 esperado) |
| Mis mudanzas | `GET /moves`, `POST`, `PATCH`, `DELETE` | Al montar / al actuar | «Cargando tus mudanzas…» / error + «Reintentar» / «Aún no tienes ninguna mudanza» |
| Habitaciones | `GET /moves/{id}`; altas con `POST rooms`, `import`, `PATCH` | Al montar / al actuar | «Cargando la mudanza…» / error + «Reintentar», 404 → «Mudanza no encontrada» / estado vacío con CTA |
| Habitación | `GET /rooms/{id}`, `GET /catalog`, mutaciones, `POST /rooms/analyze`, `POST …/items/import` | Al montar / al actuar | «Cargando la habitación…» / error + «Reintentar», 404 → vuelve a `/rooms` / «aún no tiene objetos», «ningún objeto coincide» |
| Cajas | `GET …/packing-plan?content_level=`, `POST …/box-labels` | Al montar y **cada vez que cambia el nivel** / al descargar | «Calculando el plan de cajas…» / error por código + «Reintentar» / «Aún no hay objetos…» |
| Presupuesto | `GET …/budget/inputs`, `PUT`, `GET …/budget`, `DELETE`, `GET /geo/municipalities` | Al montar; cálculo automático si hay datos guardados; búsqueda con *debounce* | «Cargando…» / error o `NO_INVENTORY` con enlace / formulario vacío la primera vez |
| Planificador | `GET …/planner`, `…/planner/items`, `PUT` (también `dry_run`), `PATCH/POST/DELETE items`, `regenerate`, `DELETE` | Al montar / al actuar | «Cargando…» / error + «Reintentar» / formulario inicial si `PLANNER_NOT_FOUND` |
| Cuenta | `POST /auth/logout`, `DELETE /users/me` | Al actuar | Error en el diálogo; `403` = contraseña incorrecta |
| Asistente | `POST /assistant/chat` (SSE), `POST /assistant/feedback` | Al enviar / al valorar | «Escribiendo…», errores por código, espera por `429`; ver §12 |

### 4.3 Duplicadas o innecesarias — A) confirmado por el código

| Duplicación | Detalle |
|---|---|
| `GET /moves/{id}` | Se pide en el flujo **y** otra vez en `rooms-page`, `budget-page` y `planner-page`; en Inicio se pide aparte (`useMoveSummary`) aunque el flujo ya lo tenga si se abre el desplegable |
| `budget/inputs` | Flujo + `budget-page` |
| `planner` | Flujo + `planner-page` |
| `GET /rooms/{id}` | Miga de la cabecera + `RoomPage` |
| `GET /moves` | Una vez por **cada cambio de ruta**, aunque nadie haya modificado mudanzas |
| `packing-plan` | Se recalcula al entrar y al cambiar el nivel; Inicio lo pide con `normal` fijo |
| `GET /budget` | Se calcula en cada visita a Inicio y a la pantalla de presupuesto (el resultado no se guarda) |
| `useResource` | **No cachea**: volver a una pantalla ya visitada la recarga entera |

No determinado: el impacto real en latencia en producción (solo se midió en desarrollo: unos 35–70 ms por llamada).

---

## 5. Flujo de datos del usuario

| Dato | Dónde se introduce | Dónde se guarda | Dónde se vuelve a usar |
|---|---|---|---|
| Email y contraseña | Registro/Login | Servidor; token solo en memoria | Cuenta (email), Inicio |
| Nombre de la mudanza | Crear mudanza | Servidor | Cabecera, migas, Inicio, todas las pantallas de la mudanza |
| **Fecha de la mudanza** | **Crear mudanza (opcional)** y **otra vez en el cuestionario del planificador** | La de la mudanza (`Move.move_date`) y la del planificador son **dos campos distintos** | Inicio muestra la de la mudanza (días restantes); el planificador usa la suya |
| Habitaciones (nombre, tipo) | «Añadir habitación» | Servidor | Rooms, conmutador, Cajas, asistente, planificador (reglas) |
| Objetos | Manual (catálogo/personalizado), objetos iniciales, o propuesta de IA | Servidor | Cajas, presupuesto (a través del plan de cajas), Inicio (m³, pendientes) |
| Fotografías | Pestaña «Analizar con IA» | **No se guardan**: se reducen en el navegador, se envían y se descartan | Solo producen una propuesta |
| Propuesta de IA | Resultado del análisis | Memoria + borrador en `sessionStorage` (sin fotos) hasta guardar/descartar | Panel de propuesta |
| Cuota de análisis | — (la gestiona el servidor) | Servidor | Cuenta, Inicio, pestaña de análisis |
| **Nivel de contenido** (minimalista/normal/abundante) | Pantalla de Cajas (selector) | **Solo estado local de esa pantalla** | Etiquetas PDF; **Inicio usa `normal` fijo**; el asistente tiene su propio parámetro |
| Origen/destino, plantas, ascensores, ayudantes, km | Formulario de Presupuesto | Servidor (`budget/inputs`) | Presupuesto; **no** se comparten con el planificador |
| Perfil de mudanza (modo, vivienda, ascensores, mascotas, niños, trastero, cambio de municipio) | Cuestionario del planificador | Servidor (planificador) | Checklist; **no** se comparten con el presupuesto |
| Tareas del checklist (estado, fecha, propias) | Planificador | Servidor | Inicio (% y tareas), asistente |
| Conversación con el asistente | Chat | **Solo memoria** | Se pierde al recargar, al «Nueva conversación» y al cerrar sesión |
| Última mudanza / habitación abierta | Navegación | `localStorage` (solo conveniencia, se valida en cada uso) | Inicio, cabecera, «Continuar en…» |

### 5.1 Datos que se pierden al cambiar de pantalla — A)

- Nivel de contenido y filtros de Cajas; filtros del planificador y de la lista de objetos; formulario de presupuesto **sin enviar**; foto elegida y vista previa al cambiar de habitación o salir (la propuesta ya generada sí se conserva).
- Conversación del asistente (también al recargar).
- Resultado del presupuesto (se recalcula cada vez).

### 5.2 Datos que se piden de más — A)

- **La fecha de la mudanza** (crear mudanza y planificador).
- **Ascensor** de origen y destino (presupuesto y planificador) y **cambio de municipio** (planificador) frente a **origen/destino** (presupuesto).
- Tipo de habitación (al crearla; el análisis suelto de calibración lo vuelve a preguntar, pero esa pantalla no es de usuario).

### 5.3 Datos que podrían estar disponibles globalmente — B)

Nivel de contenido, la fecha de la mudanza, ascensores/plantas y el modo de mudanza (empresa o por cuenta propia): hoy cada pantalla los pide o calcula por separado. La spec 12 deja como iteración 2 compartir preguntas entre presupuesto y planificador (`MoveProfile`).

### 5.4 Dependencias entre pantallas — A)

| De | A | Cómo |
|---|---|---|
| Objetos (Habitaciones) | Cajas | El plan se calcula al vuelo desde el inventario; sin objetos, aviso «Añade objetos…» |
| Cajas (inventario) | Presupuesto | `GET /budget` usa el plan de cajas; sin inventario devuelve `NO_INVENTORY` |
| Presupuesto (datos guardados) | Inicio | Define si el CTA recomendado pasa a «Planificador» |
| Planificador | Cajas / Presupuesto | Tareas con enlaces a esas pantallas; qué tareas aparecen depende del perfil y del inventario (regeneración) |
| Cualquier pantalla de mudanza | Todas | Estado de los pasos (`MoveFlowProvider`) |

---

## 6. Flujo funcional de una mudanza (lo que realmente existe)

| Fase | ¿Existe? | Cómo es hoy |
|---|---|---|
| Registro | Sí | Formulario con captcha si el servidor lo exige; puede estar cerrado; inicia sesión automáticamente |
| Login | Sí | Con `?next=`; cuenta atrás ante `429` |
| Creación de mudanza | Sí | `/moves`: nombre + fecha opcional; aterriza en Habitaciones |
| Configuración de la mudanza | **Parcial** | Nombre editable; **la fecha no se puede cambiar** desde la interfaz; no hay un paso de «datos de la mudanza» unificado |
| Presupuesto | Sí (paso 3) | Formulario + comparativa de 3 escenarios + mapa de empresas |
| Planificación | Sí (paso 4) | Cuestionario inicial → checklist por fases |
| Habitaciones | Sí (paso 1) | Alta con objetos iniciales opcionales; renombrar y borrar desde la habitación |
| Objetos | Sí | Catálogo, personalizados, edición, borrado, filtros |
| Fotografías | Sí | Cámara/galería/archivo; una foto por análisis |
| Análisis con IA | Sí | Propuesta editable, recuperable tras recargar, con cuota diaria |
| Cajas y materiales | Sí (paso 2) | Plan detallado, materiales, etiquetas en PDF |
| Checklist | Sí | Dentro del planificador |
| Seguimiento de la mudanza | **Parcial** | Marcar tareas, progreso, tareas vencidas e Inicio con % y «Continuar». **No existen en el frontend:** recordatorios, notificaciones, calendario/exportación, ni una pantalla específica del «día de la mudanza» |
| Asistente | Sí | Chat flotante con contexto de pantalla y consulta de datos propios |
| Orden del flujo | — | El orden recomendado (Habitaciones → Cajas → Presupuesto → Planificador) es **orientativo**: ningún paso está bloqueado |

---

## 7. Problemas potenciales de UX

### A) Confirmados por el código

| # | Problema | Evidencia |
|---|---|---|
| A1 | **La fecha de la mudanza se pide dos veces y no se sincroniza**; la del movimiento no se puede editar | `moves-page.tsx` (solo al crear), `planner-settings-form.tsx` (campo propio) |
| A2 | **Preguntas duplicadas** entre presupuesto y planificador (ascensores, municipio) | `budget-form.tsx` vs `planner-settings-form.tsx` |
| A3 | **Nombres inconsistentes de un mismo paso**: stepper «Cajas y materiales» / `h1` «Plan de cajas»; «Presupuesto» / «Presupuesto orientativo»; «Planificador» / «Planificador de la mudanza» | `lib/navigation/breadcrumbs.ts` vs cada página |
| A4 | **No hay sistema de componentes de botón**: ~45 usos de la clase del botón secundario y 19 del primario repetidos; cada pantalla compone sus propias clases | `features/*` |
| A5 | **El nivel de contenido solo vive en Cajas** y se pierde al salir; Inicio usa `normal` fijo | `packing-plan-page.tsx`, `use-move-summary.ts` |
| A6 | **`GET /moves` en cada cambio de ruta** y 3 llamadas del flujo + las de la pantalla (ver §4.3) | `use-navigation-data.ts`, `move-flow-provider.tsx` |
| A7 | **Atrás del navegador no avisa de cambios sin guardar** | `navigation-guard.tsx` (comentario del código) |
| A8 | **Ancho máximo fijo `max-w-4xl` (896 px)** en toda la app: en escritorio ancho queda un tercio de la pantalla | `components/app-shell.tsx` |
| A9 | **Sin tema ni modo oscuro**: colores `slate/blue/red/amber` repetidos en cada componente | `globals.css` sin tokens |
|  | ↳ **Estado tras 14m: resuelto salvo el modo oscuro.** Tokens de marca (14a/14b-bis); en 14m, 0 clases `amber/green/red` y 0 hex literales fuera de los tokens, con una guardia automática (`src/test/palette-guard.test.ts`). El modo oscuro sigue fuera de alcance. | |
| A10 | **Sin pantalla de error ni de carga global** (`error.tsx`/`loading.tsx` ausentes); la restauración de sesión muestra solo «Cargando…» sin estructura | `src/app` |
|  | ↳ **Estado tras 14m: resuelto.** `app/error.tsx` y `app/global-error.tsx` (texto fijo, sin `error.message` ni `digest`) y esqueleto de pantalla en la restauración de sesión. No se añade `loading.tsx` (las rutas privadas esperan a la sesión, no a datos del servidor). | |
| A11 | **Tablas con scroll horizontal** en móvil: plan de cajas (3 tablas), resultado del presupuesto, propuesta de IA, detalle de caja | `packing-plan-page.tsx`, `budget-results.tsx`, `proposal-panel.tsx`, `box-detail-dialog.tsx` |
|  | ↳ **Estado tras 14m: casi resuelto.** El plan de cajas (14i), el presupuesto (14j) y la propuesta de IA (14h) ya no usan tablas con scroll horizontal. **Pendiente:** la tabla «Contenido» del diálogo de detalle de caja conserva su `overflow-x-auto`. | |
| A12 | **Conversación del asistente no persiste** ni se guarda por mudanza | `assistant-context.tsx` |
| A13 | **El asistente sugiere seis preguntas fijas** que no dependen de la pantalla ni de la mudanza | `assistant/suggestions.ts` |
| A14 | La pantalla de **Cuenta no muestra nada de la mudanza ni vuelve al flujo** (solo perfil, cuota y salir) | `account-page.tsx` |
| A15 | «Página no encontrada» sin cabecera contextual propia de la mudanza ni sugerencias | `app/not-found.tsx` |
| A16 | **Barra de progreso del planificador usa un estilo en línea** (`style={{width}}`) mientras la CSP de producción no admite estilos en línea; el resto de barras usan `<progress>` | `planner-progress.tsx` vs `quota-panel.tsx` |
|  | ↳ **Estado tras 14k: resuelto** (`<progress>` nativo). | |

### B) Posibles problemas a revisar (criterio de diseño, no objetivos)

| # | Posible problema | Por qué revisarlo |
|---|---|---|
| B1 | **Cuatro pasos con muchas tareas cada uno y un solo «Siguiente»**: el usuario puede no entender qué completa cada paso hasta ver el estado del stepper | El estado «Completado» depende de reglas (`steps.ts`) que no se explican en pantalla |
| B2 | **El presupuesto como «paso 3» antes del planificador**: ¿es una decisión o una consulta? (ver §14) | El código los trata como independientes |
| B3 | **Pantallas largas**: Cajas (resumen + etiquetas + filtros + muchas tablas), Planificador (cuestionario, filtros, fases, tareas propias) y Habitación | Mucha información secundaria al mismo nivel |
| B4 | **El desplegable de la cabecera concentra mucho** (pasos, otras mudanzas, accesos): puede ser difícil de descubrir como navegación principal | Depende de pruebas con usuarios |
| B5 | **Dos mecanismos de «dónde estoy»** (migas + stepper + selector) a la vez | Posible redundancia en móvil |
| B6 | **Avisos y estados con muchos textos largos** (mensajes de error en frases completas) | Acertado para accesibilidad; revisar tono y longitud |
| B7 | **El formulario de presupuesto exige municipios del catálogo** y puede no estar disponible (islas, Ceuta, Melilla) | Mensajes ya explicativos; revisar alternativas |
| B8 | **Alta de habitación con «objetos iniciales»** puede ser densa en móvil | Filas con 3 controles y botones |
| B9 | **La IA es opcional pero ocupa una pestaña completa** de la habitación | Priorización visual |
| B10 | **Inicio y el CTA «Continuar: …»**: depende de reglas internas | Verificar si el paso recomendado coincide con lo que el usuario espera |

---

## 8. Responsive y diferencias PC/Móvil

### 8.1 Cómo está planteado

- **Enfoque mobile-first con un único punto de corte efectivo: `md` (768 px).** Uso de variantes en el código: `md:` 76 veces, `sm:` 16, `max-md:` 29, `lg:`/`xl:` ninguna. No hay variante para pantallas grandes (≥ 1024 px).
- Breakpoints de referencia de la spec 12: 360, 768 y 1280 px (se prueban en E2E; solo 768 es un corte de CSS).
- Contenedor único `mx-auto max-w-4xl px-4` para todo el contenido.
- Un solo árbol de componentes: en la mayoría de pantallas lo que cambia es el `grid` (`sm:grid-cols-2/3/4`, `md:grid-cols-[…]`).

### 8.2 Componentes con comportamiento distinto por tamaño

| Componente | Móvil (< 768) | Escritorio (≥ 768) |
|---|---|---|
| Cabecera (`app-shell`) | Botón «Menú» que oculta Cuenta/Diagnóstico/Cerrar sesión; selector siempre visible | Barra completa |
| Selector de mudanza | Panel de margen a margen bajo la cabecera | Panel de 20 rem bajo el botón |
| Migas | Solo `‹ {mudanza}` (nivel superior) | Cadena completa |
| Stepper | Botón «Paso N de 4: …» que despliega la lista | 4 columnas |
| Anterior/Siguiente | **Barra fija inferior** con hueco reservado | Al final del contenido |
| Asistente flotante | Se eleva sobre la barra de pasos (altura medida en CSS variable) | Esquina inferior derecha |
| Conmutador de habitaciones | Desplegable nativo | Enlaces con scroll horizontal interno |
| Objetos de la habitación | **Tarjetas** (la misma tabla plegada por CSS) | Tabla |
| Foto | «Hacer foto» (cámara) + galería si el dispositivo es táctil | «Elegir archivo» |
| Inicio | Una columna (tarjeta, cuota, otras) | Tarjeta + cuota lateral (`md:`) |

### 8.3 Lo que simplemente se adapta (sin experiencia propia)

Formularios (login, registro, presupuesto, planificador), diálogos (`Modal` a pantalla con margen), listas de mudanzas, planificador completo, cuenta, `Cajas`, resultado del presupuesto, mapa de empresas.

### 8.4 Oportunidades para una UX distinta por dispositivo — B)

| Área | Móvil | Escritorio |
|---|---|---|
| Navegación | Barra inferior con las secciones principales (hoy hay un desplegable arriba y una barra de pasos abajo) | Navegación lateral o superior fija con los pasos siempre visibles |
| Cajas y presupuesto | Resúmenes en tarjetas y detalle bajo demanda (hoy tablas con scroll horizontal) | Vistas de tablas y comparativas lado a lado |
| Habitación | Foco en una tarea por pantalla (objetos / foto) | Dos columnas: objetos y propuesta a la vez |
| Planificador | Lista por fases con acciones táctiles | Vista tipo calendario/línea de tiempo |
| Asistente | Pantalla propia o hoja inferior | Panel lateral anclado |
| Aprovechamiento del ancho | — | Hoy el contenido se limita a 896 px |

---

## 9. Componentes reutilizables

| Componente | Finalidad | Dónde se usa | ¿Bien abstraído? | Candidato a *design system* |
|---|---|---|---|---|
| `Field` | Campo con etiqueta, pista y error asociados | Login, registro, crear mudanza, diálogos, presupuesto | Sí | **Sí** |
| `Alert` | Región de aviso `aria-live` | Casi todos los formularios | Sí | **Sí** |
| `SubmitButton` | Botón de envío con estado «pendiente» | Formularios | Sí, pero **no hay `Button` genérico** | Sí (como parte de `Button`) |
| `Modal` | Diálogo con foco atrapado | 7 diálogos | Sí | **Sí** |
| `ConfirmDialog` | Confirmación destructiva/informativa | Borrados, salir sin guardar | Sí | **Sí** |
| `NameDialog` | Diálogo de nombre (+ campos extra) | Crear/renombrar mudanza y habitación | Sí | Parcial (genérico de «diálogo con formulario») |
| `LiveStatus` | Anuncio accesible de acciones | Mudanzas, habitaciones, planificador | Sí | Sí |
| `QuotaPanel`, `ProfileGate` | Cuota y estados de carga del perfil | Inicio, Cuenta, análisis | Sí | Parcial |
| `MoveNotFound` | Estado 404 de mudanza | Pasos de la mudanza | Sí | Parcial (patrón «estado vacío/error») |
| `Stepper`, `StepNotice`, `StepActions` | Flujo guiado | `moves/[id]` | Sí | Específico del producto |
| `MoveSelector`, `BreadcrumbNav` | Navegación contextual | Cabecera | Sí | Específico del producto |
| `RoomTabs`, `RoomSwitcher` | Pestañas y conmutador | Habitación | Sí | `Tabs` genérico candidato |
| `ItemGroups` | Objetos por categoría (tabla ↔ tarjetas) | Habitación | Específico | No |
| `PhotoCapture` | Cámara/galería + vista previa | Habitación, calibración | Sí | Parcial |
| `MunicipalityCombobox` | Buscador con sugerencias | Presupuesto | Sí | **Sí** (`Combobox`) |
| `ProvidersMapCard` | Iframe de Google Maps bajo demanda | Presupuesto | Específico | No |
| `BoxLabelsDownload` | Descarga de PDF | Cajas | Específico | No |
| `ProposalPanel` | Propuesta editable de IA | Habitación | Complejo (~300 líneas) | No |
| `AssistantWidget` | Chat flotante | Global | Complejo | No |

### 9.1 Duplicaciones — A)

- **Botones**: clases repetidas en línea (primario `bg-blue-800 … text-white`, secundario `border-slate-600 …`, destructivo `border-red-800 …`, 45/19/11 usos).
- **Tarjetas**: `rounded border border-slate-300 bg-white p-4` en 11 sitios.
- **Estados de carga/error/vacío**: bloque «Cargando… / mensaje + Reintentar» reescrito en 13 ficheros.
- **Formularios de filtros** (`role="search"` con selects) repetidos en Habitación, Cajas y Planificador.
- **Títulos** `text-2xl font-bold` (15) y `text-xl font-bold` (18) sin componente.
- **Tablas** con cabeceras y `overflow-x-auto` repetidas.

---

## 10. Estados de cada pantalla

Leyenda: ✅ contemplado · ◐ parcial · ✖ no contemplado · — no aplica.

| Pantalla | Carga | Éxito (feedback) | Error | Vacío | Parcial | Primera vez | Sin mudanza | Con mudanza | Avanzada |
|---|---|---|---|---|---|---|---|---|---|
| Login | ✅ «Entrando…» | ✅ redirige | ✅ por código + cuenta atrás | — | — | — | — | — | — |
| Registro | ✅ | ✅ redirige | ✅ (fail-closed) | — | — | ✅ cerrado/captcha | — | — | — |
| **Inicio** | ✅ | — | ✅ listado y por bloque | ✅ tutorial | ✅ por bloque («No disponible»/«Pendiente») | ✅ | ✅ | ✅ | ✅ (CTA cambia con el avance) |
| Mis mudanzas | ✅ | ✅ aviso anunciado | ✅ | ✅ | — | ✅ | ✅ | ✅ | — |
| Habitaciones | ✅ | ✅ aviso anunciado | ✅ | ✅ CTA «Añadir habitación» | — | ✅ | — | ✅ | — |
| Habitación | ✅ | ✅ avisos y resultado del guardado | ✅ | ✅ «sin objetos», «sin coincidencias» | ✅ pendientes de revisión, provisionales | ✅ | — | ✅ | — |
| Cajas | ✅ «Calculando…» | — | ✅ por código | ✅ enlace a Habitaciones | ✅ provisionales, avisos | ◐ no explica qué es el nivel de contenido más allá de una línea | — | ✅ | ✅ |
| Presupuesto | ✅ | ✅ aviso «calculado» | ✅ + `NO_INVENTORY` + `429` | ✅ formulario inicial | ✅ escenarios no disponibles, tarifa sintética (aviso) | ✅ | — | ✅ | ✅ |
| Planificador | ✅ | ✅ avisos | ✅ + conflicto de versión | ✅ formulario inicial | ✅ filtros sin resultados | ✅ | — | ✅ | ✅ progreso, vencidas |
| Cuenta | ✅ | — | ✅ | — | — | — | — | — | — |
| Asistente | ✅ «Escribiendo…» | ✅ | ✅ por código + espera | ✅ sugerencias | ◐ | ✅ | ✅ | ✅ | ◐ |
| Mudanza no encontrada | — | — | ✅ | — | — | — | — | — | — |
| Pantalla de error inesperado | ✖ | — | ✖ **sin `error.tsx`** | — | — | — | — | — | — |

Notas: no hay indicador de «guardado/sin guardar» general; el feedback tras acciones es una línea de texto anunciada (`LiveStatus`), sin *toasts* ni confirmaciones visuales más ricas.

---

## 11. Autenticación y contexto global

| Pregunta | Respuesta |
|---|---|
| ¿Quién es el usuario? | `GET /users/me` en `ProfileProvider` (email, fecha de alta, cuota). Disponible en todo `(private)` |
| ¿Está autenticado? | `useSession()` (`loading` / `authenticated` / `anonymous`), con el token en memoria |
| ¿Cuál es su mudanza activa? | **Se calcula**, no es un estado global guardado: URL > última abierta válida (`localStorage`) > la modificada más recientemente según la API. Lo resuelve la cabecera (`useNavigationData`) y lo comparte por contexto |
| ¿Qué información global hay? | Sesión, perfil/cuota, lista de mudanzas, mudanza activa, estado de los pasos de la mudanza activa (cuando se carga), conversación del asistente, propuestas de IA, aviso de cambios sin guardar |
| ¿Cómo se mantiene al cambiar de pantalla? | Providers por encima de las rutas (layout raíz, `AppShell`); la mudanza activa se re-deriva en cada ruta con una nueva petición |
| ¿Qué pasa al recargar? | Se pierde todo el estado en memoria. Se restauran: la sesión (cookie de refresh), la mudanza activa (URL o `localStorage`), la pestaña y la habitación (URL), y la propuesta de IA (borrador en `sessionStorage`). Se pierden: la conversación del asistente, filtros, nivel de contenido y cualquier formulario sin enviar |
| ¿Y al cerrar sesión o caducar? | Se borran `lastMove`, `lastRoom`, borradores y propuestas, y la sesión se cierra en las demás pestañas |
| Dos pestañas | Cada una usa su URL; solo «última abierta» es compartida |

No determinado: qué ocurre exactamente con el estado si el refresh falla de forma transitoria durante una sesión larga más allá de lo que documentan los tests (la sesión se conserva ante fallos transitorios).

---

## 12. Funcionalidades actualmente implementadas

| Funcionalidad | Estado | Comentario |
|---|---|---|
| Registro | **Completa** | Captcha opcional; cierre por configuración |
| Login / cierre de sesión | **Completa** | Con `next` seguro, límite de intentos, varias pestañas |
| Creación de mudanza | **Completa** | Nombre, fecha opcional; renombrar y borrar. Fecha no editable |
| Habitaciones | **Completa** | Alta con objetos iniciales, renombrar, borrar, conmutador, «Continuar en…» |
| Fotografías | **Completa** | Cámara/galería, reducción y limpieza de metadatos en el navegador, vista previa |
| Objetos | **Completa** | Catálogo, personalizados con medidas/volumen, edición, borrado, filtros, resolución de «sin catalogar» |
| Análisis mediante IA | **Completa** | Propuesta editable, guardado atómico, recuperación tras recargar, cuota diaria y límites. En desarrollo el proveedor es simulado (*fake*) |
| Cálculo de cajas | **Completa** | Plan por habitación, materiales, delicadas, provisionales, etiquetas PDF |
| Presupuesto | **Completa** | 3 escenarios, desglose, avisos, mapa de empresas; datos de tarifa: **No determinado** en producción |
| Checklist (planificador) | **Completa** | Fases, fechas límite, progreso, tareas propias, regeneración, conflicto de versión |
| Asistente IA | **Completa** | Chat con SSE, citas, valoración, contexto de pantalla y de campo, consulta de sus propios datos y del checklist; sin persistencia de conversación |
| Detalles de cuenta | **Parcial** | Email, fecha de alta, cuota, cerrar sesión, borrar cuenta. No hay cambio de contraseña ni edición de perfil (no existen en el código) |
| Detalles de mudanza | **Parcial** | No hay pantalla de «datos de la mudanza» (fecha/dirección): se reparten entre la creación, el presupuesto y el planificador |
| Calibración de análisis (`/analyze`) | **Provisional** | Solo con flag |
| Diagnóstico | **Provisional** | Solo desarrollo |
| Recordatorios / notificaciones / exportación | **No existe** en el frontend | — |
| Cambio de idioma | **No existe** (todo en español) | — |

---

## 13. Elementos que NO deberían romperse

| Elemento | Por qué |
|---|---|
| **Seguridad de sesión**: token solo en memoria, refresh por cookie HttpOnly, validación de `next`, cierre en todas las pestañas | Requisito de seguridad probado |
| **Privacidad de las fotos**: se reducen en el navegador, no se guardan, y el borrador de propuesta nunca contiene imágenes | Requisito de privacidad |
| **Control de acceso por usuario**: la API devuelve 404 a lo ajeno; el frontend nunca se fía de ids guardados (`lastMove`, `lastRoom`, borradores) | Seguridad |
| **Límites y cuotas visibles**: cuota de análisis, cuenta atrás por `429`, mensajes por código | Control de coste |
| **Accesibilidad (WCAG AA)**: etiquetas, `aria-live`, foco al `h1`, teclado, objetivos ≥ 44 px, contraste, `prefers-reduced-motion` | Hay tests axe en cada pantalla |
| **Todo lo que hace el flujo guiado**: stepper orientativo (nunca bloquea), Anterior/Siguiente, redirección de `/moves/{id}`, mudanza por defecto, desplegable de la cabecera | Es el resultado de las fases A–F de la spec 12 |
| **Propuesta de IA recuperable** y aviso de cambios sin guardar | Evita perder análisis que consumen cuota |
| **Etiquetas PDF**, plan de cajas y materiales, presupuesto con sus avisos y descargo de responsabilidad | Funcionalidad de negocio |
| **Redirecciones antiguas** (`/packing`, `/analyze`) y el flag de diagnóstico | Compatibilidad |
| **Textos de error en español por código** (`lib/api/errors.ts`) | Cobertura completa |
| **Mensajes anunciados a lectores de pantalla** (`LiveStatus`, `Alert`) | Accesibilidad |
| **Tests** (≈ 1190 unitarios/componente y ≈ 100 E2E) | Red de seguridad para el rediseño |

---

## 14. Propuesta de estructura conceptual (no implementada; a evaluar)

### 14.1 Lo que sugiere el código

La app ya se organiza alrededor de **una mudanza activa** y **cuatro pasos**. Las secciones transversales (cuenta, asistente) están fuera de ese eje.

| Concepto | Estado actual | Observación |
|---|---|---|
| **Inicio** | Resumen + CTA | Sólido; funciona como «panel de control» |
| **Mudanzas** (lista) | `/moves` | Pantalla de gestión; acceso secundario (desplegable) |
| **Habitaciones** (con objetos y análisis) | Paso 1 + habitación | Es la **fuente de datos** del resto |
| **Cajas y materiales** | Paso 2 | Derivado del inventario |
| **Presupuesto** | Paso 3 | Derivado del plan de cajas + datos del usuario |
| **Planificador / Checklist** | Paso 4 | Mezcla: cuestionario inicial + ejecución |
| **Asistente** | Flotante global | Transversal |
| **Cuenta** | Cabecera | Transversal |

### 14.2 Posible estructura — evaluación

```
INICIO (resumen y siguiente paso)
  └ MI MUDANZA (activa)
       ├ Preparar     → Habitaciones y objetos (+ fotos/IA)
       ├ Calcular     → Cajas y materiales · Presupuesto
       ├ Planificar   → Planificador / Checklist (ejecución y seguimiento)
       └ (Asistente y Cuenta, transversales)
```

| Pregunta | Evaluación basada en el código |
|---|---|
| ¿Se pueden agrupar Cajas y Presupuesto como «Calcular»? | Plausible: ambos son **derivados** del inventario y no se editan igual que los demás. Hoy los une la dependencia `packing-plan` → `budget`. Cuidado: Presupuesto es el único con formulario de datos propios |
| ¿Debe el Planificador separarse en «configurar» y «ejecutar»? | El código ya los separa en dos vistas (cuestionario / checklist), pero las comparte la misma ruta. El seguimiento diario (marcar tareas) es la parte de uso continuado y el cuestionario es de uso puntual |
| ¿Debe el asistente ser una sección y no solo un flotante? | No determinado desde el código; hoy es global y contextual, con acceso desde las tareas del planificador |
| ¿Debe existir una pantalla de «Datos de la mudanza»? | Hoy faltan: la fecha no se edita y varios datos se piden en distintos sitios (ver §5.2) |

### 14.3 Relación Presupuesto → decisiones del usuario → Planificador → ejecución

**Cómo está hoy (A):**

```
Habitaciones/objetos ──► Plan de cajas ──► Presupuesto (3 escenarios, solo informa)
                                                 │  (no hay "elegir un escenario" guardado)
Cuestionario del planificador (modo: por mi cuenta / empresa, ascensores…) ──► Checklist
                                                                                 │
                     Enlaces desde tareas ──► Cajas / Presupuesto                ▼
                                                                         Seguimiento (marcar tareas)
```

- El presupuesto **muestra tres escenarios pero no recoge una decisión**: no hay forma de marcar «voy con empresa» en el presupuesto.
- El planificador pregunta de nuevo cómo se hará la mudanza (`moving_mode`), con respuestas independientes del presupuesto.
- Consecuencia: **la decisión que une ambos pasos (cómo me mudo) se toma en el planificador**, no donde se comparan los costes.

**Opciones a evaluar (B), sin asumir ninguna:**

1. **Mantener independientes** y simplemente coordinar el lenguaje y los datos repetidos (ascensores, municipios, fecha).
2. **Convertir el presupuesto en «decisión»**: elegir escenario → alimentar el cuestionario del planificador (modo de mudanza, ascensores, fecha) → generar el checklist. Cambiaría el contrato entre ambos módulos (la spec 12 lo deja para la iteración 2).
3. **Presupuesto como consulta puntual** fuera del flujo secuencial y con el planificador como columna vertebral.

Qué dice el código sobre el orden: el stepper es orientativo y el CTA de Inicio recomienda Presupuesto antes que Planificador cuando hay objetos y no hay presupuesto guardado. No hay lógica que obligue a pasar por uno antes del otro.

---

## 15. Resumen ejecutivo

### Situación actual

MoveEasy es una aplicación Next.js (App Router) con **una mudanza activa** como eje y **cuatro pasos guiados pero no obligatorios** (Habitaciones → Cajas y materiales → Presupuesto → Planificador), más un asistente de IA flotante y una pantalla de cuenta. Inicio resume la mudanza activa y propone el siguiente paso. Todas las funcionalidades de negocio están implementadas y accesibles; las únicas pantallas provisionales son de desarrollo (`/analyze`, `/diagnostics`). La navegación es coherente (cabecera con desplegable, migas, stepper, Anterior/Siguiente) y está muy cubierta por tests de accesibilidad y responsive. Visualmente es una interfaz **funcional y accesible, pero sin sistema de diseño**: utilidades de Tailwind repetidas, un solo contenedor de 896 px, sin tema ni modo oscuro.

### Fortalezas

- Flujo guiado claro con una recomendación explícita («Continuar: …») y avisos que no bloquean.
- Accesibilidad y seguridad cuidadas (foco, teclado, `aria-live`, CSP, token en memoria, privacidad de fotos).
- Estados de carga, error y vacío presentes en casi todas las pantallas, con mensajes por código y recuperables.
- Lógica pura separada y probada (`lib/`), lo que permite cambiar la UI sin tocar reglas.
- Móvil con soluciones propias reales (barra inferior, tarjetas, desplegables, cámara).

### Problemas UX

1. Datos duplicados y no compartidos entre Presupuesto y Planificador, y fecha de la mudanza inconsistente y no editable (A1, A2).
2. Presupuesto que no recoge decisión; la decisión «cómo me mudo» vive solo en el planificador (§14.3).
3. Sin sistema de componentes/tema: las pantallas se ven uniformes por convención, no por diseño (A4, A9).
4. Tablas con scroll horizontal en móvil en las pantallas de más valor (Cajas, Presupuesto) (A11).
5. Contenedor limitado a 896 px en escritorio (A8).
6. Pantallas largas con mucha información secundaria al mismo nivel (B3).
7. Nombres de pasos inconsistentes entre stepper y título (A3).

### Riesgos

- **Romper la seguridad/privacidad al «simplificar»** (almacenamiento, ids guardados, fotos).
- **Perder accesibilidad** al cambiar componentes (hay tests axe que sirven de guía).
- **Duplicar de nuevo peticiones** al rediseñar el flujo de datos (hoy ya hay duplicadas, §4.3).
- Cambiar el contrato entre pantallas (por ejemplo, el CTA recomendado depende de `recommendedStep`).
- Un rediseño de navegación que olvide `/packing`, `/analyze`, el aviso de cambios sin guardar o la redirección de `/moves/{id}`.

### Oportunidades

- Un **sistema de diseño** pequeño (botón, tarjeta, estados, tabla responsive, pestañas, combobox) que sustituya las clases repetidas.
- **Navegación distinta por dispositivo** (barra inferior en móvil, navegación lateral en escritorio).
- **Datos de la mudanza unificados** (fecha, ascensores, modo de mudanza) pedidos una sola vez.
- **Presupuesto → decisión → Planificador** como columna vertebral.
- **Tablas del plan de cajas y del presupuesto** como tarjetas/resúmenes en móvil.
- Aprovechar ancho en escritorio (dos columnas en habitación, comparativas lado a lado).
- Persistir la conversación del asistente por mudanza y sugerir preguntas según la pantalla.
- Una pantalla de **error global** y un *skeleton* de carga.

### Decisiones UX pendientes (antes de implementar)

1. ¿El presupuesto debe **registrar una decisión** (escenario elegido) o seguir siendo informativo?
2. ¿Dónde viven los **datos de la mudanza** (fecha, ascensores, municipios, modo)? ¿Se editan después de crear?
3. ¿Qué **estructura de navegación** se adopta (cuatro pasos secuenciales, secciones agrupadas, o ejes «Preparar / Calcular / Planificar»)?
4. ¿Se mantiene el **orden orientativo** de los pasos o se convierte en recomendación más fuerte?
5. ¿Navegación **distinta en móvil y escritorio**? ¿Barra inferior, lateral, ambas?
6. ¿El **asistente** sigue siendo flotante o pasa a tener su propia sección/panel?
7. ¿Qué **lenguaje visual** (marca, color, tipografía, modo oscuro)?
8. ¿El **seguimiento** de la mudanza (día D, recordatorios) entra en el alcance del rediseño o es posterior?
9. ¿Qué **nombres** definitivos tienen los pasos y las pantallas?
10. ¿Cuál es el **ancho máximo** de contenido en escritorio y qué se hace con el espacio extra?

### Orden recomendado de trabajo

| # | Trabajo | Por qué primero |
|---|---|---|
| 1 | **Cerrar las decisiones UX** de la lista anterior (especialmente 1, 2 y 3) | Condicionan casi todo lo demás |
| 2 | **Maqueta visual** por dispositivo del flujo principal (Inicio, paso Habitaciones, Presupuesto, Planificador) | Valida la estructura antes de tocar código |
| 3 | **Definir tokens y componentes base** (botón, tarjeta, estados, tabla responsive) | Todo lo demás los usa |
| 4 | **Unificar datos y lenguaje** (fecha, nombres de pasos, preguntas duplicadas) | Reduce incoherencias antes de rediseñar pantallas |
| 5 | **Navegación** por dispositivo | Depende de la estructura decidida |
| 6 | **Pantallas por orden de valor**: Inicio → Presupuesto/Cajas (tablas) → Habitación → Planificador | Son las más densas |
| 7 | **Asistente y estados globales** (error, carga) | Transversales |
| 8 | **Reducción de peticiones duplicadas** si el rediseño toca el flujo de datos | Mejor tras fijar la estructura |

---

### Apéndice — Elementos «No determinado»

- Qué ve el usuario ante una excepción no controlada (no hay `error.tsx`).
- Si el tarifario de producción es real o sintético (depende de los datos cargados, no del frontend).
- Si el estilo en línea de la barra de progreso del planificador se aplica con la CSP de producción (React lo asigna desde JavaScript, que la CSP permite, pero no se ha verificado en el entorno de producción).
- Latencia real en producción de las llamadas repetidas (solo se midió en desarrollo).
- Si el servidor sincroniza la fecha del planificador con la de la mudanza: **el frontend no lo hace** y en el backend no se ha encontrado una sincronización, pero este documento no analiza el backend en detalle.
