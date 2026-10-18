# Spec 14l — Asistente (lanzador, panel de chat, nuevo icono)

> Fase del rediseño visual (marco: `14-rediseno-visual.md`). **Requiere 14a, 14b, 14b-bis, 14d–14k mergeadas** (shell, tokens, `Icon`, ancho fluido). Rama: `feat/spec-14l-asistente` desde `main`. Aplican las reglas comunes del marco.
>
> **Referencias visuales** (adjuntas, 1920 px; fijan composición, jerarquía y estilo, **no** textos ni lógica):
> - `14l-asistente-lanzador-objetivo.png` — Inicio con el lanzador cerrado (escritorio).
> - `14l-asistente-panel-objetivo.png` — panel con conversación, cita, 👍/👎 y sugerencias.
> - `14l-asistente-primera-vez-objetivo.png` — conversación vacía (saludo + sugerencias).
> - `14l-asistente-estados-objetivo.png` — «Escribiendo…», error con reintento, espera por límite (429).
> - `14l-asistente-movil-objetivo.png` — lanzador sobre la navegación inferior y panel a pantalla completa (390 px).
>
> **Assets** (pack `moveeasy-assets.zip` actualizado): `brand/assistant-icon.svg` (icono nuevo «robot-casa», 96×96, ~1 KB) y los iconos `thumb-up` / `thumb-down` (el catálogo pasa a **50 iconos**; ver `icons.tsx` y `README`).
>
> Fase **solo visual**. No se toca backend, API, SSE, prompts, RAG, citas, feedback (`POST /assistant/feedback`), contexto de pantalla/campo ni límites. Los diálogos/modales del resto de la app y el barrido global son de **14m**.

## 0. Análisis previo obligatorio (antes de tocar código)

1. Leer `CLAUDE.md`, `frontend/AGENTS.md` y las specs `14`, `14a`, `14b`, `14b-bis`, `14d-14e` y `14k`.
2. Leer `features/assistant/assistant-widget.tsx`, `assistant-context.tsx`, `assistant/suggestions.ts` y todos los componentes que renderizan el chat (mensajes, citas, feedback, sugerencias, entrada, errores, espera por 429).
3. Inventariar los comportamientos y textos **actuales**: texto/etiqueta del lanzador (¿visible «Asistente» o solo `aria-label`?), título y subtítulo del panel, botón de «Nueva conversación» (¿texto o icono?, ¿dónde?), botón de cerrar, saludo/estado vacío, las 6 sugerencias y cuándo se muestran, formato de cita, textos de feedback (`¿Te ha servido?` u otro), indicador «Escribiendo…», mensajes de error por código y botón de reintento (si existe), cuenta atrás del 429, placeholder y botón de enviar, y el marcador `●` (o equivalente) y los emojis 👍/👎.
4. Determinar la **modalidad actual** del panel: ¿modal con trampa de foco y scrim, o panel no modal? En escritorio, ¿anclado a la derecha? En móvil, ¿pantalla propia o bottom sheet? **Se conserva exactamente** (roles, `aria-modal`, trampa de foco, Escape, devolución del foco al lanzador). La imagen muestra el panel **sin scrim**: si hoy hay scrim/overlay, se mantiene.
5. Localizar los tests (Vitest y Playwright, incl. `assistant.spec.ts`) y los roles/nombres accesibles que consultan. **Aviso:** `assistant.spec.ts:72` es un fallo conocido ajeno a esta fase; no se «arregla» relajándolo ni se oculta; informar si cambia su estado.
6. Comprobar el origen de la imagen actual del robot (`renders/robot.webp`) y dónde se usa (lanzador, cabecera del panel, mensajes, otros), y el guard/test de peso de `public/images/brand/`.
7. Comparar la app actual con las imágenes y listar diferencias.
8. Resumir hallazgos. Si hay una contradicción real con esta spec, **parar y preguntar**.

## 1. Alcance

Dentro: icono nuevo, lanzador (escritorio y móvil), panel de chat (cabecera, mensajes, citas, feedback, sugerencias, entrada), estados (vacío/primera vez, escribiendo, error, espera 429), pantalla completa/hoja en móvil, sustitución de 👍/👎 y `●` por iconos/CSS.

Fuera: lógica del chat, SSE, persistencia (la conversación sigue **solo en memoria**), contexto, límites, nuevas funciones (historial, adjuntos, voz…), diálogos de otras pantallas (14m).

**Se conserva todo**: apertura desde «Preguntar al asistente» en el planificador (con la pregunta), contexto de pantalla/campo, consulta de datos propios y checklist, «Nueva conversación» (también al cerrar sesión/cambiar de cuenta), 6 sugerencias fijas, espera tras 429, nombres accesibles, orden de foco y peticiones.

## 2. Reglas sobre textos

- **Los textos de las imágenes son indicativos.** Se conservan los actuales (saludo, subtítulo, sugerencias, errores, límite, placeholder, feedback, cita).
- **Textos nuevos aceptados:** ninguno. Los que aparezcan en la imagen y no existan hoy (p. ej. subtítulo «Pregúntame sobre tu mudanza», «Prueba con una pregunta», «Reintentar» si no hay reintento hoy) **se omiten sin sustituir**; anotar cada omisión.
- No se añaden interacciones: «Reintentar» solo si hoy existe reintento; «Nueva conversación» (icono `plus`) conserva su nombre accesible actual.

## 3. Icono nuevo (robot-casa)

- Usar `public/images/brand/assistant-icon.svg` (del pack) mediante `<img>`/`DecorativeImage` — **no** inline con `style`, **no** `data:` (CSP). Decorativo (`alt=""`) cuando va junto a texto; el nombre accesible lo dan el botón/título.
- Sustituye a `renders/robot.webp` en lanzador y cabecera del panel (y cualquier otro uso del robot en el asistente). Si el `.webp` queda sin usos, **retirarlo** (y actualizar README de assets/guard de peso). Peso del SVG ~1 KB: dentro del guard de `brand/`.
- Añadir `thumb-up` y `thumb-down` a `Icon` (`icons.tsx` del pack: mismos paths) y actualizar el test que cuenta/valida los iconos (**50**).

## 4. Composición

### 4.1 Lanzador
- **Escritorio**: píldora blanca (borde `line`, sombra suave) en la esquina inferior derecha, avatar circular de 46 px con el icono (34 px) y la etiqueta **actual** (la imagen muestra «Asistente»; si hoy es solo icono con `aria-label`, mantener y no añadir texto). Objetivo táctil ≥ 44 px; foco visible. No debe tapar el contenido: respetar el espacio inferior ya reservado en el shell.
- **Móvil/tablet estrecha**: círculo blanco de 56 px con el icono (40 px), **por encima** de la navegación inferior (sin solaparla), `aria-label` actual.

### 4.2 Panel (escritorio)
- Anclado a la derecha (anchura 420 px, márgenes 24 px arriba/abajo/derecha, radio 22 px, sombra, borde `#CFE0FA`), tal como está hoy en posición/modalidad (§0.4).
- **Cabecera** `blue-950`: avatar blanco circular 46 px con el icono; título (texto actual) en blanco 16 px/700; subtítulo solo si existe hoy (`blue-300`); acciones a la derecha como botones de icono 40 px (≥ 44 px de objetivo efectivo si el layout lo permite): «Nueva conversación» (`plus`) y cerrar (`x`), con nombres accesibles actuales.
- **Área de mensajes** fondo `canvas`, scroll interno, `aria-live` actual.
  - Mensaje del usuario: burbuja `blue-800`, texto blanco 600, alineada a la derecha, radio 18/18/4/18, máx. 82 %.
  - Mensaje del asistente: burbuja blanca con borde `line`, alineada a la izquierda, radio 18/18/18/4, máx. 92 %, texto 14,5 px/1,5; Markdown actual (negritas, listas) con estilos coherentes.
  - **Citas**: píldora `brand-soft` con texto `blue-900` 700 y `Icon file` 13 px (mismo contenido/enlace actual).
  - **Feedback**: texto actual + dos botones de icono 40 px (`thumb-up`, `thumb-down`) con borde `line`, icono `blue-900`; estado seleccionado con fondo `brand-soft` y `aria-pressed` si hoy lo hay. **Se sustituyen los emojis 👍/👎**; nombres accesibles actuales.
  - **Sugerencias**: chips blancos con borde `line`, texto 13 px/700, min-alto 40 px, en columna alineados a la izquierda (las 6 fijas, con la regla de visibilidad actual).
- **Entrada**: barra inferior blanca con borde superior `line`; campo (borde 1,5 px `#B9C7DD`, radio 12, min-alto 48) y botón enviar 48 px `blue-800` con `arrow-right`; deshabilitado en `#A9B8D3`.

### 4.3 Estados (ver `…-estados-objetivo.png` y `…-primera-vez-objetivo.png`)
- **Primera vez/vacío**: saludo actual en burbuja del asistente + sugerencias.
- **Escribiendo…**: burbuja con tres puntos (CSS puro, sin animación si `prefers-reduced-motion`) + texto actual; entrada y envío deshabilitados si hoy lo están.
- **Error por código**: aviso `danger` (icono `alert`, título + descripción actuales, `role="alert"` si ya lo tiene) y, si existe, botón secundario «Reintentar» (`refresh`).
- **Espera por 429**: aviso `warn` con `clock`, cuenta atrás actual; entrada y envío deshabilitados con el texto actual de espera.
- Sustituir el marcador `●` (o equivalente) por un punto CSS con el color del token correspondiente; no depender solo del color.

## 5. Tablet y móvil
- **≥ 768 px y < 1024**: lanzador como móvil si el shell usa navegación inferior; panel anclado a la derecha con anchura `min(420px, 100vw - 32px)`, o como hoy.
- **< 768 px**: lanzador circular (4.1) y panel **a pantalla completa** (como en `…-movil-objetivo.png`) o bottom sheet **si es lo que hay hoy**; cabecera 42 px de avatar, burbujas de 14 px, entrada fija abajo respetando `safe-area` y teclado virtual (el área de mensajes no debe quedar tapada).
- Sin imagen móvil por pantalla: capturar 360 y 768 px del lanzador y del panel y adjuntarlas al resumen.

## 6. Accesibilidad y seguridad
- Mantener roles, `aria-modal`/trampa de foco/Escape y devolución del foco (§0.4); contraste AA (texto secundario `slate-600`); objetivos ≥ 44 px donde sea posible; foco visible; `prefers-reduced-motion`.
- CSP estricta: sin `style=` inline, sin `data:` en imágenes, el SVG nuevo se sirve de `public/`.
- No registrar contenido de mensajes en logs/analytics; no se persisten conversaciones.
- Sin dependencias nuevas.

## 7. Tests
- Actualizar solo lo que cambie por **presentación** (selectores de emoji → botones con nombre accesible, imagen del robot). **No relajar** aserciones.
- Añadir: test del catálogo de iconos (50, incl. `thumb-up/down`); render del lanzador con el icono nuevo; feedback con iconos y `aria-pressed`; estados escribiendo/error/429 (clases y roles); sin emojis 👍/👎 ni `●` en el DOM del asistente.
- Playwright: abrir/cerrar, foco devuelto, sugerencia envía, feedback, estado de error simulado, 360/768/1280; **axe** sin violaciones en 360/768/1280 con el panel abierto.
- Cobertura ≥ 80 %. `make dev` y `make pro`: verificar ambas. `assistant.spec.ts:72` sigue su estado actual (informar).

## 8. Plan de commits
1. `feat(assets)`: `assistant-icon.svg`, `thumb-up/down` en `Icon`, test de iconos (50); retirar `robot.webp` si queda huérfano; README/guard.
2. `feat(assistant)`: lanzador (escritorio y móvil).
3. `feat(assistant)`: panel (cabecera, burbujas, citas, entrada).
4. `feat(assistant)`: feedback con iconos, sugerencias, marcador `●` → CSS.
5. `feat(assistant)`: estados (vacío, escribiendo, error, 429) y móvil/tablet.
6. `test(assistant)` + `docs/pruebas-manuales.md`.

## 9. Pruebas manuales (añadir a `docs/pruebas-manuales.md`)
1. Lanzador visible en escritorio (píldora) y móvil (círculo sobre la navegación); no tapa contenido.
2. Abrir/cerrar con ratón, teclado y Escape; el foco vuelve al lanzador.
3. Preguntar, ver «Escribiendo…», recibir respuesta con cita y feedback 👍/👎 (iconos).
4. «Nueva conversación» vacía el chat; se ven las sugerencias.
5. Forzar error (API caída) y 429 (20 mensajes/min): avisos y cuenta atrás.
6. «Preguntar al asistente» desde una tarea del planificador abre el panel con la pregunta.
7. Móvil 360: panel completo, teclado virtual no tapa la entrada.

## 10. Criterios de aceptación
- Icono nuevo en lanzador y cabecera; sin `robot.webp` huérfano; sin emojis ni `●`.
- Lanzador y panel coinciden en composición con las imágenes; textos actuales; omisiones anotadas.
- Modalidad, foco, aria, SSE, feedback y límites sin cambios; tests verdes (salvo el fallo conocido); axe limpio; `make dev` y `make pro` OK.

## 11. Fuera de esta fase (14m)
Diálogos/modales de toda la app (revisar y regenerar, cambiar fecha, añadir tarea, confirmaciones), estados globales de error/carga, barrido `amber/green/red` y QA final.
