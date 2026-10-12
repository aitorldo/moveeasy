# Spec 12 — Navegación y flujo guiado (UX)

| Campo | Valor |
|---|---|
| Estado | **Implementada** (fases A–F; cerrada el 2026-10-13) |
| Fecha | 2026-10-12 |
| Afecta a | Frontend (rutas, cabecera, stepper, Inicio, habitación). Backend: solo `moves.updated_at`, que refleja la actividad (R5.12); sin endpoint nuevo ni migración |
| Relacionada con | Specs 04 (frontend; enmendada su RN-1), 09 (planificador), 11 (presupuesto) |
| Fuera de esta spec | Perfil de mudanza compartido (`MoveProfile`) y borrador de propuestas IA en servidor → iteración 2 |

### Changelog

- **v1.0 (2026-10-13)**: cierre. Estado «Implementada». Erratas corregidas: §4.1 (fila de `/moves/[id]/rooms` ambigua), §6.2 (Presupuesto «completado» = datos guardados **y** al menos un objeto; el resultado no se guarda y no se calcula solo para pintar el stepper), §7 (datos de Inicio: 4 peticiones paralelas, sin endpoint `summary`), §14 (tests reales por fase) y §16 (preguntas resueltas). Decisiones confirmadas durante las fases y recogidas aquí: el aviso de salir con propuesta pendiente se mantiene al salir de la mudanza; `/packing` solo usa la última abierta válida (no la mudanza por defecto); el flag de diagnóstico no se comprueba en la API (§11).

- **v0.6 (2026-10-13)**: fase F2. Detalla la pantalla de habitación (R8.4 a R8.7): pestaña en la URL, patrón de pestañas, conmutador sin N+1 y sin confirmación al cambiar de habitación, borrador de la propuesta con esquema estricto, habitación borrada y vuelta a «Objetos» tras guardar. Amplía R5.11 con `moveeasy.lastRoom:{moveId}` y el borrador en `sessionStorage`.

- **v0.5 (2026-10-13)**: fase F. Añade R5.12 (mudanza por defecto = la modificada más recientemente), R5.13 (desplegable de la cabecera con acceso directo a los pasos) y R5.14 (origen del estado de los pasos), AC-28 a AC-31, CL13 y CL14, y la fila F de §15. Se numeran R5.12–R5.14 porque R5.8–R5.11 ya existían desde la fase C. «Modificada» = actividad: `moves.updated_at` se actualiza también al crear, editar o borrar habitaciones y objetos o importar una propuesta (antes solo al renombrar o cambiar la fecha). Sustituye la decisión de la fase E de mostrar «Elige una mudanza» cuando hay mudanzas pero ninguna última abierta válida: ahora Inicio muestra el resumen de la mudanza por defecto; «Elige una mudanza» solo queda para el fallo del listado (CL13).

- **v0.4 (2026-10-12)**: fase E. Datos de Inicio con las llamadas existentes (decisión abierta nº 1): 4 peticiones paralelas para la mudanza activa (`GET /moves/{id}`, `/packing-plan`, `/budget`, `/planner/progress`) y ninguna para las demás; `budget` 200/404 y `progress` 200/404 sustituyen a `budget/inputs` y `planner` para saber qué pasos están completos, con una 5.ª petición puntual solo si fallan de verdad. Sin endpoint `summary`. «Cajas estimadas» = suma de `boxes_planned` del plan de cajas (sin fórmula en el frontend). «Rango de presupuesto» = mínimo más bajo y máximo más alto de los escenarios disponibles. Caso no cubierto: hay mudanzas pero `lastMove` no vale → «Elige una mudanza» con la lista y «Nueva mudanza» (no se elige ninguna). Lista de mudanzas compartida con la cabecera.
- **v0.3 (2026-10-12)**: fase B. El flag de diagnóstico NO puede comprobarse en servidor: `POST /api/v1/rooms/analyze` es un único endpoint sin estado (lo usan `/analyze` y «Analizar fotos» de la habitación) y no distingue el origen. §11 se corrige: el control de coste es autenticación + cuota + límites + tope global (spec 03b) y el flag solo gobierna la pantalla `/analyze` (build + redirección en el servidor Next). Se absorbe `ManualRoomForm` como «Objetos iniciales» opcionales de *Añadir habitación* (§4, fila del paso 1) y se limpia el catálogo de ayudas (1.4.0).
- **v0.2 (2026-10-12)**: erratas y decisiones de la fase C. Corrige la numeración de las specs relacionadas (09 = planificador, 11 = presupuesto). Define el selector (R5.8), la validación del id guardado con `GET /moves` (R5.4/R5.5), el comportamiento ante una mudanza inexistente o ajena (R5.9, AC-06, CL9), la limpieza al perder la sesión (R5.10) y la excepción acotada a la RN-1 de la spec 04 (R5.11).

---

## 1. Contexto y objetivo

Hoy la navegación es plana y global, con flujos duplicados (`/analyze` y `/packing` sueltos frente a los de la mudanza) y sin concepto de «mudanza activa». El orden del negocio (Habitaciones → Cajas → Presupuesto → Planificador) no se ve.

**Objetivo:** un flujo guiado de cuatro pasos dentro de una mudanza, con una única versión de cada funcionalidad, que funcione igual de bien en móvil y en PC y cumpla WCAG AA.

## 2. Alcance

**Dentro:**
- Nuevo mapa de rutas y redirecciones.
- Cabecera con mudanza activa y migas.
- Stepper orientativo con botones Anterior / Siguiente.
- Pantalla Inicio con dos estados (sin mudanza / con mudanza).
- Conmutador de habitaciones.
- Requisitos responsive y de accesibilidad.

**Fuera (iteración 2):**
- Persistir `content_level` y compartir preguntas presupuesto → planificador (`MoveProfile`).
- Borrador de propuesta IA en servidor.
- Modo invitado (descartado, ver D1).

## 3. Decisiones de producto

| ID | Decisión |
|---|---|
| D1 | Se eliminan del menú `/analyze` y `/packing` sueltos. Sin modo invitado. |
| D2 | «Mudanza activa» = la de la URL. La última abierta se guarda en `localStorage` solo como conveniencia, nunca como fuente de verdad. Sin campo en servidor. |
| D3 | Stepper **orientativo**: todo accesible, con avisos que explican qué falta y enlazan a ello. |
| D4 | Orden definitivo: 1 Habitaciones → 2 Cajas y materiales → 3 Presupuesto → 4 Planificador. |
| D5 | Propuestas IA: siguen en memoria + aviso de salida; mitigación con `sessionStorage` (solo JSON de objetos, **nunca fotos**). |
| D6 | `/analyze` se conserva únicamente tras el flag de diagnóstico, para calibración. |

## 4. Mapa de rutas

| Paso | Ruta | Contenido |
|---|---|---|
| — | `/login`, `/register` | Sin cambios |
| — | `/` | Inicio (ver §7) |
| — | `/moves` | Seleccionar / crear / renombrar / borrar mudanza |
| — | `/moves/[id]` | Redirige al paso recomendado (ver §6.4) |
| 1 | `/moves/[id]/rooms` | Lista, alta y edición de habitaciones; total m³ y pendientes de revisión. El alta manual absorbe `ManualRoomForm`: «Añadir habitación» admite **objetos iniciales** opcionales (catálogo + cantidad; «Otro objeto» con volumen), que se guardan con la habitación (importación atómica; si falla, se borra la habitación creada) |
| 1a | `/moves/[id]/rooms/[roomId]` | Objetos (tabla, alta, personalizados) + pestaña «Analizar con IA» |
| 2 | `/moves/[id]/packing` | Cajas y materiales (única versión) |
| 3 | `/moves/[id]/budget` | Preguntas → resultado → mapa. Si ya hay resultado, se muestra primero |
| 4 | `/moves/[id]/planner` | Cuestionario → checklist por fases |
| — | `/account` | Sin cambios |
| — | `/diagnostics` | Sin cambios (flag) |

### 4.1 Redirecciones

| Origen | Destino |
|---|---|
| `/packing` | `/moves/[ultima-valida]/packing` si existe; si no, `/moves` |
| `/analyze` (sin flag) | `/moves` |
| `/moves/[id]` | Redirige al paso recomendado (§6.4); las tarjetas de habitaciones viven ahora en `/moves/[id]/rooms` |

## 5. Cabecera y mudanza activa

**Reglas**
- R5.1 La cabecera muestra: logo · selector de mudanza activa · Cuenta · Cerrar sesión.
- R5.2 Sin mudanzas: el selector es el enlace «Crear mi primera mudanza».
- R5.3 Dentro de `/moves/[id]/*` la mudanza activa es la de la URL y se guarda como «última abierta» en `localStorage` (clave `moveeasy.lastMoveId`).
- R5.4 Fuera de una mudanza (Inicio, Cuenta), la activa es la última abierta, **si la API confirma que existe y pertenece al usuario**. Si no hay última abierta válida, se aplica R5.12.
- R5.5 Si el id guardado no es válido (404/403), se descarta en silencio y se muestra el selector.
- R5.6 Migas en escritorio: `Mudanzas › {mudanza} › {paso} › {habitación}`. En móvil: solo el nivel superior, `‹ {mudanza}`.
- R5.7 Crear una mudanza redirige a `/moves/[id]/rooms` (corrige P7). *(Fase D: depende de la ruta `/rooms`.)*
- R5.8 *(ampliada por R5.13)* El selector es un desplegable: botón con el nombre de la mudanza activa (truncado con elipsis y tooltip) que lista las mudanzas del usuario, con «Ver todas las mudanzas» (`/moves`) y «Nueva mudanza». Con mudanzas pero sin activa, el botón dice «Elegir mudanza». La cabecera sustituye los enlaces «Inicio», «Mudanzas», «Analizar habitación» y «Cajas y materiales»; el logo lleva a Inicio. `/analyze` y `/packing` siguen existiendo hasta la fase B y se alcanzan desde Inicio.
- R5.9 Si la mudanza de la URL no existe o no es del usuario (404 de la API, que no distingue ambos casos), la pantalla permanece en la ruta, muestra «Mudanza no encontrada» con un enlace a `/moves`, no se guarda como última abierta y la cabecera muestra el selector sin activa. Sustituye a la redirección automática actual.
- R5.10 La cabecera valida el id guardado con `GET /api/v1/moves` (lista del propio usuario, acotada por `max_moves_per_user`): solo es válido si figura en ella. Se borra `moveeasy.lastMoveId` al cerrar sesión, al caducar o perder la sesión (incluida la propagada desde otra pestaña) y al detectar que ya no es válido. Un error de red no lo borra.
- R5.11 Excepción acotada a la RN-1 de la spec 04. En `localStorage` solo se admiten `moveeasy.lastMoveId` y `moveeasy.lastRoom:{moveId}` (un UUID cada una, sin datos de sesión ni del usuario). En `sessionStorage` solo el borrador de la propuesta de IA, `moveeasy.proposal:{moveId}:{roomId}` (R6.4): únicamente el JSON de los objetos propuestos, nunca fotos. Las cookies legibles siguen vacías. Todo se borra al perder la sesión (AC-07). Un test E2E inspecciona los tres almacenes.

- R5.12 Si no hay última abierta válida y el usuario tiene mudanzas, la activa por defecto es la **modificada más recientemente** según la API (empate: la creada más recientemente). Así Inicio siempre puede mostrar el resumen. «Modificada» incluye renombrar o cambiar la fecha y también la **actividad sobre su contenido** (crear, editar o borrar habitaciones y objetos, e importar una propuesta): el servidor actualiza `updated_at` de la mudanza en esas operaciones. La elección por defecto no se guarda como «última abierta» hasta que el usuario entra en una mudanza. Solo si falla la carga del listado se muestra el estado de error recuperable (CL13).
- R5.13 El selector de la cabecera es un desplegable (escritorio y móvil) que permite moverse sin pasar por pantallas intermedias. Contiene: (a) los 4 pasos de la mudanza activa como enlaces directos a `/moves/{activa}/{paso}`, con su estado en texto e icono, accesibles desde cualquier pantalla (Inicio, Cuenta u otro paso) y nunca bloqueados; (b) las otras mudanzas (nombre y fecha): elegir una lleva a su paso recomendado; (c) «Todas mis mudanzas» (`/moves`); (d) «Nueva mudanza». Es un botón de disclosure con una lista de enlaces (no `role="menu"`).
- R5.14 El estado de los pasos del desplegable sale del mismo punto de carga que el stepper y el resumen de Inicio, sin peticiones propias adicionales. De las otras mudanzas solo se muestran nombre y fecha (sin N+1). Los cambios sin guardar pasan por `NavigationGuard`. Elegir otra mudanza actualiza «última abierta».

## 6. Stepper (dentro de `/moves/[id]/*`)

### 6.1 Estados de paso

| Estado | Símbolo + texto | Condición |
|---|---|---|
| Completado | ✔ «Completado» | Cumple su criterio (tabla 6.2) |
| En curso | ● «En curso» | Es el paso de la ruta actual |
| Pendiente | ○ «Pendiente» | No completado y no actual |
| Aviso | ⚠ «Falta: {motivo}» | Su dependencia no se cumple. **Sigue siendo accesible** |

Los estados se transmiten siempre con texto e icono, nunca solo con color.

### 6.2 Criterios y dependencias

| Paso | Completado cuando | Aviso si falta |
|---|---|---|
| 1 Habitaciones | ≥ 1 habitación con ≥ 1 objeto | — |
| 2 Cajas | ≥ 1 habitación con ≥ 1 objeto (se calcula al vuelo) | «Añade objetos para calcular cajas» → enlace a paso 1 |
| 3 Presupuesto | Datos guardados **y** al menos un objeto (hay con qué calcular; el resultado no se guarda, spec 11 D3) | «Calcula cajas y volumen primero» (aviso, no bloqueo) |
| 4 Planificador | Checklist generado | Sin fecha: «Indica la fecha de mudanza» |

### 6.3 Botones

- R6.1 Cada paso muestra «← Anterior» y «Siguiente: {nombre} →». El primero no tiene Anterior; el último no tiene Siguiente.
- R6.2 Siguiente nunca está deshabilitado: si falta algo, navega igualmente y el paso destino muestra el aviso.

### 6.4 Paso recomendado (`/moves/[id]`)

Redirige al primer paso no completado en el orden 1→4. Si todos están completados, al paso 4.

### 6.5 Cambios sin guardar

- R6.3 `NavigationGuard` se amplía al cambio de paso del stepper, a las migas y al selector de mudanza.
- R6.4 Propuesta IA pendiente: se guarda en `sessionStorage` bajo clave por mudanza y habitación (solo el JSON de objetos propuestos). Al volver a la habitación se ofrece «Recuperar propuesta». Se borra al aceptar, descartar o cerrar sesión.

## 7. Pantalla Inicio

**Sin mudanzas:** tutorial de 3 pasos (Crea → Añade habitaciones y fotos → Calcula y planifica) + botón primario «Nueva mudanza».

**Con mudanza activa** (la última abierta válida o, si no la hay, la modificada más recientemente, R5.12; «Elige una mudanza» solo si falla el listado):
- Tarjeta de resumen: nombre, fecha, días restantes, m³ totales, objetos pendientes de revisión, cajas estimadas, rango de presupuesto, % de checklist.
- Un único CTA primario: «Continuar: {paso recomendado}».
- Cuota de análisis visible (lateral en escritorio, bajo la tarjeta en móvil).
- Lista breve de otras mudanzas.

**Datos (decidido en la fase E):** llamadas existentes, 4 peticiones paralelas para la mudanza activa (`GET /moves/{id}`, `/packing-plan`, `/budget`, `/planner/progress`) y ninguna para las demás; `budget` 200/404 y `progress` 200/404 indican si hay datos guardados y planificador. No se añadió `GET /moves/{id}/summary` (opción 2, descrita abajo, queda como mejora si el presupuesto pesa en producción).
Si se opta por la 2: caso de uso `GetMoveSummary` en `application`, que solo orquesta puertos existentes; el `domain` no cambia y el endpoint comprueba propiedad (A01).

## 8. Habitación

- R8.1 Conmutador de habitaciones (pestañas en escritorio, desplegable en móvil) que conserva la pestaña activa (Objetos / Analizar con IA).
- R8.2 Pestañas «Objetos» y «Analizar con IA» claramente diferenciadas (resuelve la brecha de §7 del análisis).
- R8.3 Se recuerda la última habitación abierta por mudanza (`localStorage`, clave `moveeasy.lastRoom:{moveId}`, solo conveniencia). Se valida contra las habitaciones de esa mudanza que devuelve la API y se descarta si no existe. Uso: enlace secundario «Continuar en {habitación}» en `/moves/[id]/rooms`.
- R8.4 La pestaña activa va en la URL (`?tab=objects|analyze`), validada contra esa lista cerrada (cualquier otro valor cae en `objects`). Patrón WAI-ARIA de pestañas (`tablist`/`tab`/`tabpanel`, flechas, Inicio y Fin). Una propuesta pendiente se indica con texto en la pestaña «Analizar con IA».
- R8.5 El conmutador usa las habitaciones que ya carga el flujo de la mudanza (sin pedir el detalle de cada una). Con una sola habitación no se muestra. En escritorio es una fila de enlaces que se desplaza dentro de su contenedor; en móvil, un desplegable nativo. Son enlaces normales: cambiar de habitación con una propuesta pendiente no la pierde y no pide confirmación; el aviso de cambios sin guardar solo salta al salir de la mudanza o de la habitación por otros enlaces. Cambiar de habitación mueve el foco al `h1` y actualiza el título del documento.
- R8.6 Recuperación de la propuesta (R6.4): el borrador usa un esquema estricto y versionado (lista de campos permitidos; sin imágenes, `data:`/`blob:` ni base64) y su contenido se trata como no fiable al leerlo. Si la habitación ya no existe o no es de esa mudanza se descarta. «Recuperar propuesta» no vuelve a llamar al análisis (no gasta cuota) y la propuesta recuperada pasa por la misma validación de servidor al guardarla.
- R8.7 Una habitación borrada desde otra pestaña lleva a `/moves/[id]/rooms?aviso=habitacion-borrada` con un aviso (valor validado contra una lista cerrada). Tras guardar una propuesta se vuelve a «Objetos» y el resultado del guardado se muestra sobre las pestañas.

## 9. Responsive

**Breakpoints de referencia:** 360 px (móvil), 768 px (tablet), 1280 px (escritorio).

| Elemento | Móvil (< 768) | Escritorio (≥ 768) |
|---|---|---|
| Cabecera | Menú colapsado; selector de mudanza siempre visible | Barra completa |
| Stepper | «Paso 2 de 4: Cajas» + hoja inferior/desplegable con los 4 pasos | Horizontal con 4 pasos |
| Migas | `‹ {mudanza}` | Completas |
| Tabla de objetos | Tarjetas, acciones visibles, **sin scroll horizontal** | Tabla con filtros |
| Subida de fotos | Permite abrir la cámara (`capture`) o galería | Selector de archivos / arrastrar |
| Botones Anterior/Siguiente | Barra inferior fija | Al final del contenido |
| Asistente flotante | No tapa Anterior/Siguiente (se reposiciona o se oculta bajo la barra) | Esquina inferior derecha |
| Mapa (presupuesto) | Ancho completo, altura limitada, no atrapa el scroll | Junto al resultado |

**Reglas generales**
- R9.1 Objetivos táctiles ≥ 44×44 px.
- R9.2 Sin scroll horizontal de página en 360 px.
- R9.3 Texto legible sin zoom (≥ 16 px en campos de formulario para evitar zoom automático en iOS).
- R9.4 Reflujo correcto al 200 % de zoom.
- R9.5 Orientación vertical y horizontal soportadas.

## 10. Accesibilidad (WCAG 2.1 AA)

- R10.1 Contraste ≥ 4.5:1 (texto) y ≥ 3:1 (componentes e iconos).
- R10.2 Todo operable por teclado; orden de tabulación lógico; foco visible en todos los controles.
- R10.3 Stepper: `<nav aria-label="Pasos de la mudanza">`, lista ordenada, `aria-current="step"` en el paso actual; estado dentro del texto accesible.
- R10.4 Migas: `<nav aria-label="Migas de pan">` con `aria-current="page"` en el último elemento.
- R10.5 Al cambiar de paso, el foco se mueve al `h1` de la nueva pantalla y se anuncia el cambio (`aria-live="polite"` o título de documento actualizado).
- R10.6 Hoja inferior del stepper en móvil: gestión de foco, cierre con Escape, `role="dialog"` con etiqueta.
- R10.7 Avisos de dependencia con `role="status"`, no solo color.

## 11. Seguridad (OWASP)

| Riesgo | Control exigido |
|---|---|
| A01 Control de acceso | El id de `localStorage` no es de confianza: cada petición `/moves/{id}/*` valida propiedad en el servidor. Redirecciones solo a rutas internas |
| A01 / A04 Abuso de coste LLM | `POST /rooms/analyze` exige autenticación, cuota diaria por usuario, límites por IP y por usuario y tope global (spec 03b); el análisis de usuario ocurre dentro de una habitación. `/analyze` queda tras el flag de build (`NEXT_PUBLIC_ENABLE_DIAGNOSTICS`) y, sin él, redirige en el servidor Next. **El flag no se comprueba en la API** (endpoint único sin estado; hacerlo rompería el análisis de la habitación): atar el análisis a una habitación propia (`/rooms/{id}/analyze`) queda como mejora futura |
| A03 Inyección / XSS | Nombres de mudanza, habitación y objeto se renderizan escapados en cabecera, migas y selector |
| A04 Privacidad | `sessionStorage` solo guarda el JSON de la propuesta, **nunca fotos**; se borra al cerrar sesión |
| A05 Configuración | Flag de diagnóstico controlado en servidor |
| A07 Autenticación | Al cerrar sesión se limpian `lastMoveId`, propuestas y estado cacheado |
| Open redirect | Parámetros de retorno (`?next=`) validados contra lista de rutas internas |

## 12. Casos límite

| ID | Caso | Comportamiento esperado |
|---|---|---|
| CL1 | Usuario sin mudanzas | Inicio con tutorial; `/packing` y `/analyze` redirigen a `/moves` |
| CL2 | `lastMoveId` apunta a mudanza borrada o de otro usuario | Se descarta; selector / `/moves` |
| CL3 | Mudanza sin habitaciones | `/moves/[id]` → paso 1 con estado vacío y CTA «Añadir habitación» |
| CL4 | Mudanza con habitaciones pero sin objetos | Paso 2 muestra aviso y enlace; no hay error |
| CL5 | Mudanza sin fecha | Paso 4 pide la fecha; el resto funciona |
| CL6 | Fecha de mudanza pasada | Inicio muestra «Fecha pasada» en vez de días negativos |
| CL7 | Recarga con propuesta IA pendiente | Se ofrece recuperarla desde `sessionStorage` |
| CL8 | Recarga de ruta profunda (`/moves/[id]/budget`) | Carga directa; el stepper se reconstruye desde la API |
| CL9 | Mudanza activa borrada desde otra pestaña | La siguiente petición devuelve 404 → «Mudanza no encontrada» (R5.9) y selector sin activa; se limpia `lastMoveId` |
| CL10 | Nombre de mudanza/habitación muy largo | Se trunca con elipsis y tooltip; no rompe el layout en 360 px |
| CL11 | Dos pestañas con mudanzas distintas | Cada una usa su URL; `lastMoveId` es solo la última escrita |
| CL12 | Pérdida de red al cambiar de paso | Mensaje de error recuperable; el stepper no cambia de estado |
| CL13 | El usuario tiene mudanzas pero falla la carga del listado | Error recuperable con «Reintentar»; no se muestra «sin mudanzas» ni el tutorial |
| CL14 | Dos mudanzas con la misma fecha de modificación | Gana la creada más recientemente |

## 13. Criterios de aceptación

Formato Dado / Cuando / Entonces. Cada criterio mapea a uno o más tests (§14).

**Rutas y redirecciones**
- **AC-01** Dado un usuario autenticado, cuando abre `/packing`, entonces es redirigido a `/moves/{última válida}/packing`, o a `/moves` si no hay.
- **AC-02** Dado un usuario sin flag de diagnóstico, cuando abre `/analyze`, entonces es redirigido a `/moves` (en el servidor, sin pintar la pantalla) y ni la cabecera ni Inicio muestran «Analizar habitación» ni «Cajas y materiales» (tampoco con el flag).
- **AC-03** Dado un usuario, cuando crea una mudanza, entonces aterriza en `/moves/{nuevo-id}/rooms`.
- **AC-04** Dado `/moves/{id}`, cuando se carga, entonces redirige al primer paso no completado (o al 4 si todos lo están).

**Mudanza activa y seguridad**
- **AC-05** Dado un `lastMoveId` de otro usuario o inexistente, cuando carga Inicio, entonces se descarta y se muestra el selector sin error visible.
- **AC-06** Dado un usuario A, cuando solicita `/moves/{id-de-B}/*`, entonces la API responde 404 (nunca 200 ni 403 que revele existencia) y la UI muestra «Mudanza no encontrada» sin guardarla como última abierta.
- **AC-07** Dado un cierre de sesión, entonces `lastMoveId` y las propuestas en `sessionStorage` quedan eliminados.

**Stepper**
- **AC-08** Dentro de `/moves/{id}/*`, el stepper muestra los 4 pasos en el orden definido con estado en texto e icono.
- **AC-09** Dada una mudanza sin objetos, cuando el usuario abre Cajas, entonces ve el aviso «Añade objetos para calcular cajas» con enlace al paso 1 y la pantalla no devuelve error.
- **AC-10** Dado cualquier paso, el botón «Siguiente» está habilitado aunque falten datos y navega al paso siguiente.
- **AC-11** Dado el paso 1, no hay «Anterior»; dado el paso 4, no hay «Siguiente».
- **AC-12** Dado un cambio de paso con cambios sin guardar, se muestra la confirmación de `NavigationGuard`.

**Inicio**
- **AC-13** Sin mudanzas, Inicio muestra el tutorial de 3 pasos y un solo CTA primario «Nueva mudanza».
- **AC-14** Con mudanza activa, Inicio muestra la tarjeta de resumen y un único CTA «Continuar: {paso}».

**Habitación**
- **AC-15** Dentro de una habitación, el conmutador permite cambiar a otra sin pasar por la lista y conserva la pestaña activa.
- **AC-16** Dada una propuesta IA pendiente, cuando se recarga la página, entonces se ofrece recuperarla; tras aceptar o descartar, se elimina del `sessionStorage`.
- **AC-17** `sessionStorage` nunca contiene datos de imagen (comprobable inspeccionando el contenido guardado).

**Responsive**
- **AC-18** A 360, 768 y 1280 px no hay scroll horizontal de página en ninguna pantalla del flujo.
- **AC-19** A 360 px el stepper se muestra como «Paso N de 4: {nombre}» con acceso a la lista completa de pasos.
- **AC-20** A 360 px la tabla de objetos se muestra como tarjetas con todas sus acciones accesibles.
- **AC-21** En móvil, el campo de foto permite abrir la cámara.
- **AC-22** En móvil, el asistente flotante no solapa los botones Anterior/Siguiente.
- **AC-23** Todos los controles interactivos miden ≥ 44×44 px en táctil.

**Accesibilidad**
- **AC-24** Todo el flujo (login → los 4 pasos → cuenta) es operable solo con teclado, con foco visible.
- **AC-25** Al cambiar de paso, el foco pasa al `h1` y el título del documento refleja el paso.
- **AC-26** Cero violaciones críticas/serias de axe en cada pantalla del flujo a 360 y 1280 px.
- **AC-27** El contraste cumple AA en estados del stepper y avisos.

**Mudanza por defecto y desplegable de la cabecera**
- **AC-28** Dado un usuario con mudanzas y sin última abierta válida, cuando entra en Inicio, entonces se muestra el resumen de la mudanza modificada más recientemente (R5.12).
- **AC-29** Dada una mudanza activa, cuando se abre el desplegable de la cabecera desde cualquier pantalla, entonces lista los 4 pasos con su estado y cada uno navega directamente a `/moves/{id}/{paso}`.
- **AC-30** El desplegable es operable por teclado (Enter/Espacio abre, Escape cierra y devuelve el foco al botón), tiene etiqueta accesible, objetivos ≥ 44×44 px y funciona sin scroll horizontal a 360 y 1280 px.
- **AC-31** Dado el desplegable, cuando se elige otra mudanza, entonces se navega a su paso recomendado y se actualiza «última abierta»; con cambios sin guardar se muestra la confirmación de `NavigationGuard`.

## 14. Plan de tests (junto al código)

| Nivel | Qué | Cubre |
|---|---|---|
| Unitario (frontend) | Función pura `deriveStepStates(moveData)` → estados y aviso por paso; función `recommendedStep(...)` | AC-04, AC-08, AC-09, AC-11 |
| Unitario | Servicio `lastMove` (lectura/validación/descartado de `localStorage`) y utilidad de migas | AC-05, AC-07, CL2, CL9, CL10, R5.6, R10.4 |
| Unitario | Servicio `proposalDraft` (guardar/recuperar/borrar; rechaza payloads con imagen) | AC-16, AC-17, CL7 |
| Componente | Cabecera, migas, stepper (desktop y móvil), Inicio con 2 estados | AC-08, AC-13, AC-14, AC-19 |
| Integración (API) | Propiedad en `/moves/{id}/*`: usuario A vs. recurso de B → 404 (ya cubierto por `test_cross_user_access_returns_404_on_every_endpoint`; la fase C añade el caso de la lista y de las rutas de paso) | AC-06 |
| Integración (API) | Si se añade `GET /moves/{id}/summary`: contenido, propiedad, mudanza vacía | AC-14 |
| E2E (Playwright) | Flujo completo a 360, 768 y 1280 px; redirecciones; crear mudanza → rooms | AC-01…AC-04, AC-10, AC-18, AC-20…AC-23 |
| E2E + axe | Auditoría a11y por pantalla; navegación solo teclado | AC-24…AC-27 |
| Cobertura | Los servicios y funciones puras de esta spec deben alcanzar ≥ 80 % | Objetivo del TFM |

**Tests por fase (reales):** A/C: `last-move`, `breadcrumbs`, `header`. D: `steps`, `move-flow-provider`, `stepper`, `use-focus-heading`, `guided-flow`. B: `packing-redirect`, `analyze-route`, `initial-items`, alta en `rooms-page`. E: `days-until`, `summary`, `home-page`, `home.spec`. F: `pickDefaultMove`, `header` (desplegable), `header-dropdown.spec`, repositorios y API (`moves.updated_at`), `proposal-draft`, `last-room`, `tab`, `room-screen`, `room-screen.spec`. Los tests de `/analyze` y `/packing` sueltos y de `PlanProvider` se retiraron en la fase B.

## 15. Plan de implementación (una PR por fase, cada una con sus tests)

| Fase | Cambio | Riesgo |
|---|---|---|
| A | Esta spec aprobada y fusionada en `/specs` | Bajo |
| C | Cabecera con mudanza activa y migas (§5) | Bajo |
| D | Stepper, Anterior/Siguiente, ruta `/rooms` (§4, §6) | Medio |
| B | Retirar `/analyze` y `/packing` del menú + redirecciones; absorber `ManualRoomForm`; eliminar `PlanProvider` | Medio |
| E | Inicio con resumen (§7) | Medio |
| F | Pantalla de habitación: conmutador de habitaciones y pestañas Objetos / Analizar con IA (§8); recuperación de propuesta IA desde `sessionStorage` (R6.4); tabla de objetos en tarjetas y subida de foto con cámara en móvil (§9); desplegable de la cabecera con acceso directo a los pasos (R5.13, R5.14); mudanza por defecto = última modificada (R5.12) | Medio (cambio de backend mínimo: `moves.updated_at` refleja la actividad) |

Orden: **A → C → D → B → E → F**. Iteración 2: `MoveProfile` (persistir `content_level`, compartir preguntas presupuesto → planificador; cambia specs 09 y 11) y borrador de propuesta IA en servidor.

## 16. Preguntas abiertas (resueltas)

1. Fase E: ¿llamadas existentes o endpoint agregado `summary`? → **Llamadas existentes** (4 peticiones paralelas, ~70 ms medidos en dev).
2. ¿«Presupuesto completado» exige resultado calculado? → **Datos guardados y al menos un objeto** (§6.2).
3. ¿Hoja inferior o desplegable para el stepper en móvil? → **Desplegable** («Paso N de 4: …»).

## 17. Cierre

Las fases A–F están implementadas y probadas. Pendiente fuera de esta spec (iteración 2 y otros): `MoveProfile` (persistir `content_level` y compartir preguntas presupuesto → planificador), borrador de la propuesta de IA en servidor, atar el análisis a una habitación propia (`POST /rooms/{id}/analyze`) para poder controlar el flag y la propiedad en servidor, y retirar `POST /packing/estimate`, que ningún cliente usa.
