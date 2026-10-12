# SPEC-04: Frontend de validación (local)

- **Estado:** Borrador v0.2 (reconciliada con el repo en el paso 0; proxy en runtime verificado empíricamente)
- **Depende de:** 00-platform, 01 (análisis de habitación), 02 (packing), 03 (auth), deployment (Fase A)
- **Desbloquea:** Fase B (despliegue a Supabase y GCP): no se despliega hasta validar aquí todo lo construido
- **Entregable adicional:** `docs/pruebas-manuales.md` (guía de pruebas, ver sección 9)

## 1. Objetivo

Tener un frontend **real pero mínimo** (será la base del frontend final) que permita **validar en local, a mano y de forma guiada**, todo lo que el backend hace hoy: autenticación y sesión, análisis de habitación, estimación de packing, cuota y rate limiting, y comportamiento dev frente a pro. Además de la interfaz, el entregable incluye una **guía de pruebas manuales** con pasos exactos y resultado esperado.

No es un prototipo desechable: se estructura por *features* para que las specs futuras (checklist, presupuesto, PDF, chat RAG) añadan pantallas sin reescribir nada.

## 2. Alcance

**Incluye:** registro, login, logout, sesión persistente por refresh, protección de rutas, panel de cuenta (perfil, cuota, borrado), pantalla de análisis de habitación, pantalla de estimación de packing, página de diagnóstico (solo dev), proxy `/api/*` a la API, Dockerfile y servicios de compose, integración en el Makefile y el CI, tests unitarios/componente/e2e, accesibilidad básica WCAG AA, y la guía de pruebas manuales.

**Excluye:** checklist por fases, presupuesto, PDF, chat RAG (no existen en backend), recuperación de contraseña y verificación de email (fuera de la spec 03), internacionalización (solo español), diseño visual elaborado, despliegue a nube (Fase B).

## 3. Decisiones de diseño

| Tema | Decisión | Motivo |
|---|---|---|
| Stack | Next.js (App Router) + React + TypeScript estricto + Tailwind | Stack ya decidido para el proyecto |
| Dependencias | Mínimas: sin gestor de estado ni librería de fetching; `fetch` + hooks | Menos superficie y menos riesgo (A06) |
| Acceso a la API | Next reenvía `/api/*` a la API **sin reescribir la ruta** mediante un *route handler* propio que lee `API_INTERNAL_URL` **en runtime** (no `rewrites`, ver RN-8); el navegador ve **un único origen** | Decisión de la spec 03; la cookie de refresh usa `Path=/api/v1/auth`. Una imagen, dos configuraciones (spec deployment) |
| Access token | Solo en memoria (módulo de sesión). **Nunca** en `localStorage`, `sessionStorage`, URL ni cookie legible | Mitiga XSS (A02/A07) |
| Sesión al cargar | Llamada a `POST /api/v1/auth/refresh` para restaurar la sesión desde la cookie `HttpOnly` | Sobrevive a recargas |
| Refresh | **Reactivo**: ante un `401` en un endpoint protegido, un refresh y un único reintento. Un refresh fallido cierra la sesión | Simple y compatible con reutilización estricta |
| Refresh concurrente | Una sola petición en vuelo por pestaña (promesa compartida) + `navigator.locks` entre pestañas | Obligatorio por RN-18 de la spec 03 |
| Tipos de la API | Generados del OpenAPI de la API en dev con `openapi-typescript` y versionados en el repo | El contrato no se duplica a mano |
| Errores | Se traducen por `error.code` (spec 00 §6) a mensajes en español; nunca se muestra texto crudo del servidor | Evita fugas de información (A05) |
| Tests | Vitest + Testing Library + MSW (unitarios y componente), Playwright (e2e), axe (accesibilidad) | Cubre lógica, interfaz y a11y |
| Idioma | Español, `<html lang="es">` | |

## 4. Estructura propuesta

```
frontend/
  src/
    app/                 # rutas (App Router): layout, páginas, not-found
    features/
      auth/              # formularios, contexto de sesión, guardia de rutas
      analysis/          # subida de fotos y resultados
      packing/           # estimación de cajas y materiales
      account/           # perfil, cuota, borrado de cuenta
      diagnostics/       # solo dev
    lib/
      api/               # cliente tipado, errores, tipos generados
      session/           # token en memoria, refresh single-flight, locks, canal entre pestañas
      a11y/              # utilidades de foco y anuncios
  e2e/                   # Playwright
  Dockerfile
```

El código de `lib/` no depende de React, para poder testearse sin interfaz.

## 5. Pantallas y rutas

| Ruta | Acceso | Contenido |
|---|---|---|
| `/login`, `/register` | Público | Formularios con validación de la política de contraseña (spec 03 RN-1), errores por código, `429` con cuenta atrás de `Retry-After` |
| `/` | Privado | Resumen: email, cuota (`limit`, `used`, `resets_at`) y accesos a las funcionalidades |
| `/analyze` | Privado | Subida de foto(s) de una habitación (límites de tipo, tamaño y número **según la spec 01**), vista previa con texto alternativo, resultados (objetos, volúmenes) y botón "ver respuesta cruda (JSON)" *(Spec 12: solo existe con `NEXT_PUBLIC_ENABLE_DIAGNOSTICS=true`, para calibración; sin él redirige a `/moves`. Ya no ofrece «Añadir a mi mudanza».)* |
| `/packing` | Privado | Estimación de cajas y materiales a partir del último análisis ("usar resultado del análisis") o de datos introducidos a mano (**según la spec 02**), con "ver respuesta cruda (JSON)" *(Spec 12: **retirada**; redirige a *Cajas y materiales* de la última mudanza válida o a `/moves`. La entrada manual pasó a «Añadir habitación» con objetos iniciales.)* |
| `/account` | Privado | Perfil, cuota, cierre de sesión y borrado de cuenta (pide la contraseña) |
| `/diagnostics` | Privado, **solo dev** (404 en pro) | Ver sección 6 |

Comportamientos comunes:
- Rutas privadas sin sesión redirigen a `/login?next=<ruta>`; `next` solo se acepta si es una **ruta relativa interna** (evita *open redirect*).
- Tras login, se vuelve a `next` o a `/`.
- Cierre de sesión (o borrado de cuenta) en una pestaña se propaga a las demás mediante `BroadcastChannel`.
- El resultado del análisis vive solo en memoria del navegador: las fotos y los resultados **no se guardan** en ningún almacenamiento (coherente con la decisión de descartar fotos).
- Los nombres de objetos devueltos por el modelo se renderizan **siempre como texto**, nunca como HTML.

## 6. Página de diagnóstico (solo dev)

Activada únicamente con `NEXT_PUBLIC_ENABLE_DIAGNOSTICS=true` en **tiempo de build** (la imagen de pro se construye sin ella y la ruta devuelve 404). Sirve para forzar situaciones difíciles de provocar a mano:

| Acción | Qué muestra o provoca |
|---|---|
| Estado de salud | Respuesta de `/health/live` y `/health/ready` |
| Sesión | Claims no sensibles del access token (`sub`, `exp`) y cuenta atrás de caducidad. **Nunca** el token completo |
| Forzar refresh | Un refresh normal y su resultado |
| Refresh doble concurrente | Dos `refresh` simultáneos con el mismo cookie, saltándose el *single-flight*. Resultado esperado: un `200`, un `401`, familia revocada y sesión cerrada (spec 03 RN-5/RN-18) |
| Llamada protegida sin token | Petición a `/api/v1/users/me` sin cabecera `Authorization`. Esperado: `401` |
| Cuota | Estado actual de la cuota y botón de refrescar |

## 7. Reglas de negocio y técnicas

1. **RN-1 Token en memoria:** ni el access token ni datos de sesión sensibles se escriben en almacenamiento del navegador. Un test e2e inspecciona `localStorage`, `sessionStorage` y `document.cookie`. *(Excepción acordada en la spec 12, R5.11: `moveeasy.lastMoveId` y `moveeasy.lastRoom:{moveId}`, UUID sin datos de sesión, pueden estar en `localStorage`, y el borrador de la propuesta de IA (solo JSON de objetos, nunca fotos) en `sessionStorage`; todo se borra al perder la sesión y el test e2e admite solo esas claves.)*
2. **RN-2 Refresh single-flight:** como máximo una petición de refresh en vuelo por pestaña, y serializada entre pestañas con `navigator.locks`. Si el navegador no lo soporta, solo se garantiza dentro de la pestaña y se documenta como limitación.
3. **RN-3 `StrictMode`:** en desarrollo React ejecuta los efectos dos veces. La carga inicial de sesión no debe provocar dos refresh simultáneos (lo evita RN-2); hay un test específico, porque con reutilización estricta un doble refresh cerraría la sesión.
4. **RN-4 Un solo reintento:** ante `401`, un refresh y una repetición de la petición original; si vuelve a fallar, sesión cerrada. Sin bucles.
5. **RN-5 Errores por código:** el cliente mapea `error.code` (`UNAUTHORIZED`, `INVALID_CREDENTIALS`, `INVALID_REFRESH_TOKEN`, `EMAIL_ALREADY_REGISTERED`, `QUOTA_EXCEEDED`, `VISION_UNAVAILABLE`, `VISION_TIMEOUT`, `VISION_BAD_RESPONSE`, `SERVICE_UNAVAILABLE`, validación, etc.) a mensajes en español; un código desconocido muestra un mensaje genérico. `error.details` solo se usa para cuota (`limit`, `used`, `resets_at`).
6. **RN-6 `429`:** se lee `Retry-After`, se deshabilita la acción y se muestra cuenta atrás o la hora de reinicio de la cuota.
7. **RN-7 Validación en cliente:** tipo, tamaño y número de ficheros se validan **antes** de enviar, con los límites de la spec 01. El servidor sigue siendo la autoridad.
8. **RN-8 Proxy en runtime:** un *route handler* (`app/api/[...path]`) reenvía a `API_INTERNAL_URL` (variable **solo de servidor**, sin prefijo `NEXT_PUBLIC_`, leída en cada petición). Se descartó `rewrites` porque Next los resuelve en `next build`: la imagen de pro quedaría atada a una URL y lo probado en `make pro` no valdría para la nube (principio de deployment: una imagen, dos configuraciones). Salvaguardas: URL base fija (del cliente solo se toma la ruta, validada contra `/api/` y `/health`, sin `..`, `//`, `\` ni saltos de línea: nunca un proxy abierto); cabeceras *hop-by-hop*, `Host` y `Expect` filtradas; límite de cuerpo alineado con el backend (11 MB, también sin `Content-Length`); `redirect: manual`; timeout de 120 s (`PROXY_TIMEOUT_MS`, mayor que los 30 s del proveedor de visión, para que el usuario vea `VISION_TIMEOUT` y no un corte del proxy); si la API no responde, `503 SERVICE_UNAVAILABLE` sin detalles internos, y `504 GATEWAY_TIMEOUT` al agotar el tiempo. En dev también reenvía `/health/*` para la página de diagnóstico. **Verificado:** `Origin` y `Cookie` llegan intactos, los varios `Set-Cookie` se preservan (la cookie con `Path=/api/v1/auth` llega al navegador), subida multipart de 9 MB correcta, 413 por encima del tope y 504 por timeout.
9. **RN-9 IP real tras el proxy:** al pasar por Next, la API ve la IP del servidor del frontend. **Hallazgo:** Next NO añade la IP del cliente a `X-Forwarded-For` (ni con route handler ni con `rewrites`) y reenvía tal cual el que mande el navegador, que es falsificable: con `TRUSTED_PROXY_HOPS=1` en la API, un cliente podría elegir su IP. Por eso: (a) un hook de precarga (`server-hooks/client-ip.cjs`, `NODE_OPTIONS=--require`) copia la IP del socket a una cabecera interna y descarta la que mande el cliente; (b) el proxy reconstruye `X-Forwarded-For` = últimas `WEB_TRUSTED_PROXY_HOPS` entradas (proxies de confianza delante de Next; 0 en local) + la IP del socket. En compose, `TRUSTED_PROXY_HOPS=1` en la API y `WEB_TRUSTED_PROXY_HOPS=0` (valor y justificación en el paso 8, **entrada para la Fase B**).
10. **RN-10 Cabeceras de seguridad** (todas las rutas): `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy` restrictiva y `frame-ancestors 'none'`. **CSP** estricta en pro (`script-src 'self'` sin `unsafe-inline` ni `unsafe-eval`, `connect-src 'self'`, `img-src 'self' blob:`); en dev se relaja lo mínimo que exija el servidor de desarrollo.
11. **RN-11 Sin secretos en el cliente:** ninguna variable `NEXT_PUBLIC_*` contiene claves secretas ni URLs internas. *(Excepción acordada en la spec 11b: `NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY`, clave de la Maps Embed API, pública por diseño, restringida por referrer HTTP y a esa API.)* Sin `dangerouslySetInnerHTML`. Sin *source maps* públicos en pro.
12. **RN-12 Contenedor:** imagen multi-stage con salida `standalone`, usuario no-root, base Node LTS con versión fijada, `.dockerignore` que excluya `.env*`, `node_modules` y tests. `package-lock.json` versionado y `npm ci` en builds.
13. **RN-13 Accesibilidad (WCAG AA):** contraste mínimo 4,5:1 en texto, etiquetas asociadas a cada campo, errores anunciados con `aria-live`, foco visible y gestionado tras navegar o abrir diálogos, *skip link*, navegación completa por teclado, `prefers-reduced-motion` respetado, imágenes con texto alternativo, interfaz usable con zoom al 200 %.
14. **RN-14 Estado de carga y vacío:** toda llamada a la API muestra estado de carga y de error; ningún botón de envío puede pulsarse dos veces mientras hay una petición en curso.
15. **RN-15 Dev frente a pro:** en dev el frontend usa la API en `:8000` con proveedor de visión *fake* (salvo que se configure `GEMINI_API_KEY`); en pro usa la imagen de producción y el proveedor real. El frontend de dev escucha en `:3000` y el de pro en `:3001`, para que ambos entornos no se pisen.

## 8. Integración con el repositorio

**Compose:** servicios `web-dev` (hot reload, volumen del código) y `web-pro` (imagen de producción), dependientes de la API correspondiente. Alternativa documentada para iterar más rápido: backend en Docker y `npm run dev` fuera del contenedor con `API_INTERNAL_URL=http://localhost:8000`.

**Makefile (objetivos nuevos o ampliados):**

| Target | Comportamiento |
|---|---|
| `make dev` | Ahora levanta también el frontend en `http://localhost:3000` |
| `make pro` | Ahora levanta también el frontend de producción en `http://localhost:3001` |
| `make web-lint` | ESLint + `tsc --noEmit` |
| `make web-test` | Vitest con cobertura (mínimo 80 % en `lib/`) |
| `make e2e` | Playwright contra el stack de dev (requiere `make dev`) |
| `make api-types` | Regenera los tipos desde el OpenAPI de la API en dev |

**Configuración:** `.env.example` documenta `API_INTERNAL_URL` y `NEXT_PUBLIC_ENABLE_DIAGNOSTICS`, y añade `http://localhost:3001` a `ALLOWED_ORIGINS` del ejemplo de pro (ya incluye `http://localhost:3000`).

**CI (job nuevo `web`, sin romper los existentes):** `npm ci`, ESLint, `tsc`, Vitest con cobertura, `next build`, `npm audit --audit-level=high`, `docker build` de la imagen web y Trivy sobre ella con la misma política que la imagen de la API. Dependabot incluye el ecosistema `npm`. Playwright queda como ejecución local por ahora.

## 9. Entregable: guía de pruebas manuales

Fichero `docs/pruebas-manuales.md`, redactado **a partir de lo realmente implementado** y con **cada paso ejecutado y verificado** durante el desarrollo (no copiado de esta spec). Estructura obligatoria:

1. **Requisitos previos:** herramientas, navegador recomendado (Chrome o Firefox; Safari puede rechazar cookies `Secure` sobre `http`), puertos, cómo arrancar dev y pro, cómo conseguir y poner la `GEMINI_API_KEY`.
2. **Datos de prueba:** usuario demo de dev (`make seed-demo`), usuarios a crear en las pruebas, imágenes de ejemplo incluidas en el repo (una válida, una de tipo no permitido, una demasiado grande, una que no sea habitación).
3. **Preparaciones por escenario:** valores exactos a poner en `.env.dev` para casos concretos (por ejemplo `ACCESS_TOKEN_TTL_MINUTES=1` para ver caducidad, `ANALYSIS_DAILY_QUOTA_PER_USER=2` para agotar cuota, límites de login bajos), el comando para aplicar el cambio y el comando exacto para **restablecer la cuota o el estado** de un usuario en la BD local (`docker compose ... exec ... psql ...`).
4. **Casos de prueba**, cada uno con: ID (`PM-xx`), **qué se valida** (criterio de aceptación o regla de la spec 00/01/02/03/deployment que cubre), **precondiciones**, **pasos numerados exactos** (URL, campo, botón, dato a introducir; y dónde mirar en DevTools: pestaña, panel y qué comprobar), **resultado esperado** concreto (texto, código HTTP, cabecera, valor), y casilla `☐ OK  ☐ KO` con campo de notas.
5. **Plantilla de registro de resultados** (fecha, entorno, versión/commit, resultado por caso) y **tabla de hallazgos** (ID, descripción, gravedad, caso asociado, estado).
6. **Trazabilidad:** tabla final que relaciona cada criterio de aceptación de las specs 00-04 y deployment con los casos `PM-xx` que lo verifican, y lista de criterios **no verificables en local** (por ejemplo el RLS en Supabase), que quedan para la Fase B.

**Bloques de casos mínimos:**

| Bloque | Qué debe cubrir |
|---|---|
| A. Arranque y salud | `make dev` en limpio, `/health/live` y `/health/ready` desde el diagnóstico, comportamiento con la BD parada |
| B. Registro y login | Alta correcta, email duplicado, contraseña corta o común, login correcto e incorrecto, mensaje idéntico para email inexistente y contraseña errónea, `429` tras 5 fallos con cuenta atrás |
| C. Sesión | Recarga con sesión viva, caducidad del access token y refresh transparente, logout, logout propagado a otra pestaña, **dos pestañas recargando a la vez sin perder la sesión**, refresh doble concurrente en diagnóstico (un `200`, un `401`, sesión cerrada) |
| D. Control de acceso | Rutas privadas sin sesión redirigen a `/login`, `next` externo rechazado, endpoints de análisis y packing con `401` sin token (con `curl`), `/docs` y `/openapi.json` en dev frente a pro |
| E. Análisis de habitación | Foto válida (fake en dev), fichero no permitido, fichero demasiado grande, fallo del proveedor (cómo provocarlo), caso con Gemini real en pro, nombres de objetos mostrados como texto |
| F. Packing | Estimación a partir del análisis, entrada manual, entradas inválidas, coherencia entre volumen y número de cajas |
| G. Cuota y límites | Cuota visible y que baja tras cada análisis, agotarla (`429`, botón deshabilitado, hora de reinicio), la cuota de un usuario no afecta a otro, límite por minuto en análisis |
| H. Cuenta | Borrado con contraseña incorrecta (`403`) y correcta, imposibilidad de volver a entrar, otra pestaña expulsada |
| I. Seguridad en el navegador | Flags de la cookie de refresh (`HttpOnly`, `Secure` en pro, `SameSite`, `Path`), sin tokens en almacenamiento ni URL, cabeceras de seguridad y CSP en pro, `/diagnostics` 404 en pro, sin *source maps* en pro |
| J. Accesibilidad | Recorrido completo solo con teclado, foco visible, lector de pantalla en login y análisis, contraste, zoom 200 %, resultados de axe |
| K. Dev frente a pro | Qué cambia entre ambos (fake frente a Gemini real, diagnóstico, logs JSON, cabeceras) y cómo comprobarlo |

## 10. Casos límite

| Caso | Comportamiento esperado |
|---|---|
| Recarga con refresh caducado o revocado | Se muestra anónimo y se pide login, sin bucles |
| Dos pestañas recargan a la vez | Ninguna pierde la sesión (locks) |
| `StrictMode` en dev ejecuta el efecto de sesión dos veces | Un único refresh efectivo |
| Access token caducado durante una subida de imagen | Refresh y un reintento; si falla, vuelta a login sin perder la pantalla |
| `429` con `Retry-After` ausente | Mensaje genérico con espera por defecto |
| API caída (`503` o error de red) | Mensaje de servicio no disponible, con opción de reintentar |
| Fichero con extensión válida pero contenido distinto | El cliente lo deja pasar si cumple la validación básica; el servidor lo rechaza y se muestra el error por código |
| Cierre de sesión en una pestaña | Las demás pasan a anónimas |
| Usuario borrado con otra pestaña abierta | La siguiente llamada devuelve `401`, el refresh falla y se pasa a anónimo |
| Parámetro `next=https://otro-sitio.com` | Se ignora y se redirige a `/` |
| Doble clic en "Analizar" | Una sola petición |
| Respuesta del modelo con texto que parece HTML | Se muestra literal |
| Imagen de teléfono muy grande | Rechazo claro en cliente según el límite de la spec 01 |

## 11. Seguridad (OWASP Top 10)

| Riesgo | Mitigación |
|---|---|
| A01 Control de acceso | Guardia de rutas y manejo de `401`; la autoridad sigue en la API. Aviso: la guardia del cliente no es un control de seguridad |
| A02 Fallos criptográficos | Token solo en memoria, cookie `HttpOnly`, sin secretos en el cliente |
| A03 Inyección (XSS) | Renderizado como texto, sin `dangerouslySetInnerHTML`, CSP estricta en pro |
| A04 Diseño inseguro | Refresh single-flight, un solo reintento, diagnóstico excluido de pro |
| A05 Misconfiguration | Cabeceras de seguridad, sin *source maps* ni diagnóstico en pro, imagen no-root |
| A06 Componentes vulnerables | `npm audit`, Dependabot (npm), Trivy sobre la imagen web, lockfile |
| A07 Fallos de autenticación | Mensajes genéricos, cuenta atrás de `429`, sin credenciales en URL |
| A08 Integridad | `npm ci`, actions fijadas, imagen base con versión fijada |
| A09 Logging | No se registran tokens ni contraseñas en consola; el diagnóstico no muestra el token |

**Riesgos aceptados:** la guardia de rutas del cliente es de conveniencia; `navigator.locks` no existe en navegadores antiguos; el diagnóstico en dev permite acciones que en pro no existen, por eso se excluye en tiempo de build.

## 12. Criterios de aceptación

- [ ] **CA-1** En un clon limpio, `make dev` deja API y frontend operativos (`:8000` y `:3000`) y `make pro` el frontend de producción en `:3001`.
- [ ] **CA-2** Registro, login, página privada y logout funcionan de extremo a extremo.
- [ ] **CA-3** Ni el access token ni datos de sesión aparecen en `localStorage`, `sessionStorage`, URL o `document.cookie` (test e2e).
- [ ] **CA-4** Recargar la página restaura la sesión; tras logout, recargar deja anónimo.
- [ ] **CA-5** Dos pestañas recargadas a la vez conservan ambas la sesión (e2e).
- [ ] **CA-6** El refresh doble del diagnóstico produce un `200` y un `401` y cierra la sesión.
- [ ] **CA-7** El análisis de habitación funciona con el proveedor fake en dev y con Gemini real en pro; los ficheros inválidos se rechazan en cliente y los errores del proveedor se muestran por código.
- [ ] **CA-8** La estimación de packing funciona desde el resultado del análisis y con entrada manual.
- [ ] **CA-9** La cuota se muestra, baja tras cada análisis y, agotada, deshabilita la acción con la hora de reinicio.
- [ ] **CA-10** El login muestra la cuenta atrás tras el límite de intentos.
- [ ] **CA-11** El borrado de cuenta pide contraseña, impide volver a entrar y expulsa otras pestañas.
- [ ] **CA-12** Las rutas privadas redirigen a `/login`; `next` externo se ignora.
- [ ] **CA-13** En pro, `/diagnostics` devuelve 404, hay cabeceras de seguridad y CSP, y no hay *source maps*.
- [ ] **CA-14** Cero violaciones axe de gravedad *serious* o *critical* en todas las pantallas; uso completo con teclado; contraste AA.
- [ ] **CA-15** Lint, `tsc`, tests con ≥ 80 % de cobertura en `lib/`, build, `npm audit`, `docker build` y Trivy en verde en el CI, sin romper los jobs existentes.
- [ ] **CA-16** La imagen web se ejecuta como no-root con salida `standalone`.
- [ ] **CA-17** `docs/pruebas-manuales.md` existe con la estructura de la sección 9, todos los casos ejecutados y verificados por quien lo redacta, y la tabla de trazabilidad completa.
- [ ] **CA-18** El README documenta cómo arrancar el frontend, los puertos, `make e2e` y enlaza la guía.

## 13. Plan de tests derivados

| Test | Tipo | Valida |
|---|---|---|
| `test_refresh_single_flight_shares_one_request` | Unitario (`lib/session`) | RN-2 |
| `test_refresh_serialized_across_tabs_with_locks` | Unitario (simulando `navigator.locks`) | RN-2 |
| `test_bootstrap_under_strict_mode_issues_one_refresh` | Componente | RN-3 |
| `test_401_triggers_one_refresh_and_one_retry` | Unitario | RN-4 |
| `test_failed_refresh_clears_session` | Unitario | RN-4 |
| `test_error_codes_map_to_spanish_messages` | Unitario | RN-5 |
| `test_unknown_error_code_shows_generic_message` | Unitario | RN-5 |
| `test_429_uses_retry_after_and_disables_action` | Componente | RN-6, CA-9, CA-10 |
| `test_file_validation_rejects_type_size_and_count` | Unitario | RN-7 |
| `test_next_param_rejects_external_urls` | Unitario | CA-12 |
| `test_model_text_is_rendered_as_text` | Componente | caso límite XSS |
| `test_submit_buttons_ignore_double_click` | Componente | RN-14 |
| `test_pages_have_no_serious_axe_violations` | Componente (axe) | RN-13, CA-14 |
| e2e: registro, login, análisis (fake), packing, cuota, logout | Playwright | CA-2, CA-7, CA-8, CA-9 |
| e2e: sin tokens en almacenamiento | Playwright | CA-3 |
| e2e: dos pestañas recargan a la vez | Playwright | CA-5 |
| e2e: refresh doble desde diagnóstico | Playwright | CA-6 |
| e2e: logout y borrado propagados a otra pestaña | Playwright | CA-11 |
| e2e: axe en cada página | Playwright | CA-14 |
| e2e (contra `make pro`): `/diagnostics` 404 y cabeceras | Playwright | CA-13 |

## 14. Plan de implementación (un commit pequeño por paso)

1. Esqueleto Next.js + TypeScript + Tailwind, ESLint, Vitest, estructura de carpetas y proxy `/api/*`.
2. `lib/api` y `lib/session`: cliente tipado, errores por código, token en memoria, refresh single-flight con locks (tests primero).
3. Auth: `/login`, `/register`, guardia de rutas, `next` seguro, propagación entre pestañas.
4. Inicio y cuenta: perfil, cuota, logout, borrado.
5. Análisis de habitación.
6. Packing.
7. Diagnóstico (solo dev) y cabeceras de seguridad/CSP.
8. Dockerfile, compose, Makefile, `.env.example` y configuración de `TRUSTED_PROXY_HOPS`.
9. CI: job `web`, Dependabot npm, Trivy de la imagen web.
10. Tests e2e y de accesibilidad.
11. Guía `docs/pruebas-manuales.md`, ejecutando cada caso, y actualización del README.

## 15. Decisiones del paso 0

1. **Catálogo (solución temporal):** el frontend no tiene endpoint de catálogo. Se genera `src/lib/catalog/catalog.generated.ts` (versionado) desde `data/volume_catalog.json` con `make catalog-types`; la imagen web se construye con el contexto `frontend/` y no puede leer `../data`. Un test lo mantiene sincronizado y corre también en el job `web` del CI. La entrada manual de `catalog_key` es una ayuda de validación: **el servidor sigue siendo la autoridad**. Candidato posterior a la Fase B: `GET /api/v1/catalog` (cambio de backend con su propia mini-spec; el frontend final lo necesitará, p. ej. para corregir objetos detectados).
2. **Una foto por análisis:** la API acepta un solo `file` por petición (JPEG, PNG o WEBP, máx. 10 MB, más `room_type`). Varias habitaciones = varios análisis.
3. **Packing desde el análisis:** el frontend guarda en memoria las habitaciones analizadas (etiqueta editable, única, 1-60 caracteres, máx. 30); los objetos `otro` envían su volumen estimado.
4. **CSP en pro con nonce:** `script-src 'self' 'nonce-…'` (sin `unsafe-inline` ni `unsafe-eval`); el nonce se genera por petición en `proxy.ts`, lo que hace dinámicas las páginas. Con `'self'` literal, Next no hidrata (scripts inline).
5. **`make e2e`:** relanza solo `api-dev` con límites holgados exportados en el shell (registro, login, análisis, cuota) y avisa de que `make dev` los restablece. Playwright en el host con Chrome del sistema.
6. **Gemini real:** requiere `GEMINI_API_KEY` y una foto real de una habitación; si no hay clave, el caso se marca "no verificable en local".

## 16. Supuestos confirmados en el paso 0

1. Contratos exactos (campos, límites de imagen, códigos de error) de las specs 01, 02 y 03 tal como están implementados; esta spec no los fija.
2. Puertos `:3000` (dev) y `:3001` (pro).
3. Que `Origin` y `Set-Cookie` atraviesan correctamente el proxy de Next.js y que la cookie con `Path=/api/v1/auth` llega al navegador.
4. Valor correcto de `TRUSTED_PROXY_HOPS` con Next.js en medio.
