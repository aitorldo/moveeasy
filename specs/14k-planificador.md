# Spec 14k — Planificador (`/moves/[id]/planner`, paso 5)

> Fase del rediseño visual (marco: `14-rediseno-visual.md`). **Requiere 14a, 14b, 14b-bis, 14d, 14e, 14f, 14g, 14h, 14i y 14j mergeadas** (shell, Inicio y ancho fluido ya implementados; spec 13 ya implementada). Rama: `feat/spec-14k-planificador` desde `main`. Aplican las reglas comunes del marco. **Referencia visual: `14k-planificador-objetivo.png`** (adjunta, 1920 px; muestra el checklist ya creado). Fija composición, jerarquía y estilo; **no** fija textos, tareas ni lógica (ver §2). Las tareas, fechas y cifras de la imagen son de ejemplo.
>
> Fase **solo visual**. No se toca backend, API, motor de reglas, generación/regeneración, perfil ni la lógica de tareas. Los diálogos (revisar y regenerar, cambiar fecha, añadir tarea, confirmaciones) conservan su implementación; su rediseño es de 14l.
>
> **Nota de numeración:** en este plan el paso 5 es el Planificador y esta fase es la 14k; el barrido global `amber/green/red`, 👍/👎 y `●` que otras specs situaban en «14k» pasan a **14l**.

## 0. Análisis previo obligatorio (antes de tocar código)

1. Leer `CLAUDE.md`, `frontend/AGENTS.md` y las specs `09`, `13`, `14`, `14a`, `14b`, `14b-bis`, `14d-14e`, `14f`, `14g`, `14h`, `14i`, `14j`.
2. Leer `features/planner/planner-page.tsx` y sus componentes: cuestionario de primera vez (`planner-settings-form.tsx`), barra de progreso, filtros, aviso de vencidas, fases, fila de tarea, acciones por tarea, tareas propias, aviso de **datos cambiados** y «Revisar y regenerar» (spec 13 §7.4), tarjeta de datos compartidos de solo lectura, editar datos del planificador, regenerar, eliminar y el estado de **conflicto de versión**.
3. Inventariar los textos, datos y comportamientos **actuales**: título (¿«Planificador» o «Planificador de la mudanza»?), subtítulo si existe, texto del progreso, filtros (etiquetas y tipo de control), aviso de vencidas, nombres de fase, **qué muestra hoy cada fase** (¿contador «N de M»?, ¿se pliega?), campos de cada tarea (título, fecha, estado, urgencia, origen propia/automática, enlaces), **cómo se hacen hoy las acciones** (marcar hecha, pendiente, omitir, cambiar fecha, eliminar tarea propia, «Preguntar al asistente», enlace a Cajas/Presupuesto: ¿botones visibles, menú, diálogo?), los **estados de tarea** y sus etiquetas, dónde están hoy «Añadir tarea», «Regenerar», «Eliminar planificador» y «Editar datos», y qué respuestas propias del planificador se muestran (vivienda actual, mascotas, niños, trastero).
4. Localizar los tests de la pantalla (Vitest y Playwright) y los roles/nombres accesibles que consultan (botones por tarea, filtros, fases, avisos).
5. Comprobar si existe un **componente de menú/desplegable** reutilizable (selector de mudanza u otro) y si es accesible por teclado; comprobar que existen los iconos `checklist`, `calendar`, `plus`, `refresh`, `pin`, `pencil`, `bot`, `dots`, `arrow-right`, `check`, `alert`, `chevron-down`.
6. Medir las **peticiones actuales** (incluida la duplicación conocida de `GET /moves/{id}` y `GET …/planner`) para no empeorarlas.
7. Comparar la app actual con la imagen y listar diferencias.
8. Resumir hallazgos. Si hay una contradicción real con esta spec, **parar y preguntar**.

## 1. Alcance

Dentro: presentación del Planificador en escritorio, tablet y móvil: checklist por fases, cuestionario de primera vez, avisos, columna lateral y estados; ancho fluido.

Fuera: motor de reglas, generación y regeneración, perfil y datos compartidos (spec 13), diálogos (14l), nuevas acciones o campos, calendario/notificaciones/exportación.

**Se conserva todo**: ruta, filtros (sin persistencia en URL, como hoy), cálculo y estados de las tareas, `dry_run` y «Revisar y regenerar», detección de versión en conflicto, enlaces a Cajas y Presupuesto, «Preguntar al asistente», confirmaciones, nombres accesibles, orden de foco y peticiones.

## 2. Reglas sobre textos y datos

- **Los textos de la imagen son indicativos.** Donde existe uno equivalente (título, progreso, filtros, vencidas, fases, estados, acciones, enlaces, «Datos de la mudanza», «Tus respuestas», «Editar datos»…) **se conserva el actual**.
- **Textos nuevos aceptados:** ninguno. El contador por fase «N de M» se acepta solo como **dato derivado** de las tareas ya cargadas (sin palabras añadidas) y solo si hoy no hay un equivalente; si lo hay, se usa el actual.
- Se **omiten, sin sustituirlos**, los de la imagen que no existan hoy (subtítulo «Tu checklist por fases, según la fecha de la mudanza.», título «Tus respuestas» si hoy no hay tarjeta de respuestas, etc.). Anotar cada omisión.
- **No se añade comportamiento nuevo**: plegado de fases, menú «⋮», arrastrar, ordenar o agrupar solo si ya existen hoy (§0.3). La imagen muestra chevron y «⋮»; se implementan **únicamente** si hoy existe esa interacción o un componente de menú accesible reutilizable que sirva para las **acciones que ya existen** (§4.3); en caso contrario, esas acciones se mantienen visibles (§4.3).
- El título actual se conserva aunque difiera del paso del stepper (A3): recomendación aparte.

## 3. Composición (escritorio ≥ 1024 px), checklist creado

Contenedor **fluido** (mismo padding que Inicio, sin `max-width`). De arriba abajo:

1. **Cabecera**: `<h1>` actual (y subtítulo solo si existe hoy). A la derecha, las acciones actuales de cabecera: **«Añadir tarea»** (secundario outline `blue-800`, `plus`) y **«Regenerar»** (secundario, `refresh`), con sus textos, estados y confirmaciones actuales. Las demás acciones globales que existan hoy (p. ej. eliminar planificador) se conservan con su texto y se muestran como secundario peligro en la ubicación que se decida tras el análisis (cabecera o final de la columna lateral), **sin dejarlas inalcanzables**.
2. **Dos columnas**: **principal fluida** + **columna derecha de 320 px**; por debajo de 1280 px la derecha pasa **debajo** de la principal.
3. **Columna principal**, de arriba abajo:
   - **Aviso de datos cambiados** (si aplica; spec 13 §7.4): `StepNotice`/`Alert` `warn` con su texto y su botón «Revisar y regenerar» actuales, **encima** del progreso.
   - **Tarjeta de progreso** (blanca, borde `line`, radio 16–18 px, padding 22–24 px): texto de progreso actual a la izquierda y el valor («30 % · 6 de 20 tareas», formato actual) a la derecha; **barra** (`blue-800` sobre `slate-200`, alto 8–10 px, `aria-hidden`; semántica `progress`/texto accesible como hoy); debajo, los **filtros** (Fase, Estado, Urgencia) en una fila de selectores iguales con `chevron-down`, con las etiquetas, opciones y tipo de control actuales (≥ 44 px).
   - **Aviso de vencidas** (si hay): `Alert` `warn` de ancho completo (fondo `warn-soft`, icono `alert`) con el texto actual.
   - **Una tarjeta por fase**, en el orden actual (blancas, borde `line`, radio 16–18 px, separación 16–18 px). Cabecera: círculo `brand-soft` de 40 px con `calendar` (con `check` sobre `ok` si todas están hechas), `<h2>` con el nombre de la fase, a la derecha el contador «N de M» (§2) y, solo si hoy se pliegan, `chevron-down` (el control de plegado es un `<button>` con `aria-expanded`).
   - Dentro, la **lista de tareas** (`<ul>`; filas separadas por línea `line`, padding vertical ≈ 14 px). Cada **fila**:
     - **Control de hecha** a la izquierda: círculo de 28 px (hecha: relleno `ok` con `check` blanco; pendiente: borde `slate-300` 2 px) con área táctil ≥ 44 px, **la misma acción y el mismo nombre accesible que hoy** (botón con `aria-pressed` o equivalente).
     - **Título** (semibold, `blue-950`; si está hecha: `slate-600` + `line-through`, siempre ≥ 4,5:1) y debajo icono `calendar` + fecha (`slate-600`, 13 px, formato actual).
     - **Píldora de estado** con el texto actual: Hecha (`ok`), Pendiente (neutra `slate`), Vencida (`danger`), Omitida u otras si existen hoy. El estado **nunca** depende solo del color.
     - **Enlaces de la tarea** (si existen hoy): «Ir a Cajas»/«Ir a Presupuesto» con `arrow-right` y «Preguntar al asistente» con `bot` (`blue-900`, semibold, subrayado en hover/foco; destinos y comportamiento actuales).
     - **Resto de acciones** actuales (omitir, cambiar fecha, eliminar tarea propia, volver a pendiente…): ver §4.3.
     - Las tareas propias del usuario conservan su marca actual (si existe) como píldora neutra con el texto actual.
4. **Columna derecha** (tarjetas blancas de 16–18 px):
   - **«Datos de la mudanza»** (círculo `brand-soft` + `pin` + `<h3>`): el resumen de solo lectura actual (fecha, origen → destino, cómo te mudas con su enlace a Presupuesto si hoy existe) y el enlace actual **«Editar datos»** (`pencil`, `blue-900`) que lleva a `/details` con `?next=` seguro, como hoy.
   - **Respuestas del planificador** (solo si hoy se muestran: vivienda actual, mascotas, niños, trastero): lista simple `etiqueta: valor` en `slate-600` con el texto actual y su acción de editar actual (la que abre el formulario/diálogo vigente).

## 4. Detalle y accesibilidad

### 4.1 Primera vez (sin planificador): cuestionario
- **No hay imagen objetivo**: aplicar el mismo lenguaje. Misma estructura de dos columnas: principal con **una o varias tarjetas** (círculo + icono + `<h2>`) que contienen **solo las preguntas que hoy hace el cuestionario** (tras la spec 13: vivienda actual, mascotas, niños, trastero y, si no hay escenario elegido, «Cómo te mudas»), con los `Field`, ayudas y errores actuales; **tarjeta «Datos de la mudanza»** de solo lectura a la derecha (como §3.4) y botón primario **«Crear mi planificador»** (texto y estados actuales) al final.
- Sin fecha: el botón sigue deshabilitado/guardado como hoy y se muestra el enlace actual a «Datos de la mudanza».
- Los controles (radios, selects, checkboxes) **conservan su tipo**; solo cambian aspecto y espaciado (altura ≥ 48 px, radio 12 px).

### 4.2 Vacío y estados
- **Cargando**: texto actual en `LiveStatus`, sin skeletons nuevos.
- **Error**: `Alert` + «Reintentar» actuales. **Sin tareas por filtro**: el texto actual si existe; si no, no se añade.
- **Conflicto de versión** (otra pestaña): `Alert` `warn` con el texto y las acciones actuales, encima del progreso.
- **Datos cambiados** (§3.3), **vencidas** y **429**: mensajes y comportamientos actuales con tokens nuevos.
- Acciones en curso: estados «guardando…» actuales en el propio control, anunciados por `LiveStatus` como hoy.

### 4.3 Acciones por tarea (decidir tras el análisis §0.3/§0.5)
- **Si hoy las acciones son botones visibles**, se mantienen visibles: la principal (marcar hecha) en el círculo; el resto como botones de icono o enlaces secundarios compactos (≥ 44 px, mismos nombres accesibles) alineados a la derecha; en pantallas estrechas pasan a una segunda línea.
- **Si hoy existe un menú por tarea** (o hay un componente de menú accesible reutilizable y el análisis lo aprueba), las acciones **secundarias que ya existen** (omitir, cambiar fecha, eliminar…) se agrupan tras un botón de icono `dots` con el **nombre accesible actual del menú** (o, si no existe, el que el análisis proponga **sin texto nuevo visible**) y soporte de teclado completo (Enter/Espacio abre, flechas navegan, Esc cierra y devuelve el foco, cierre al hacer clic fuera). Si no hay componente reutilizable, **no se crea uno**: se aplica la opción anterior y se recomienda el menú aparte.
- Eliminar una tarea propia conserva su confirmación actual y se presenta con tono `danger`.

### 4.4 Accesibilidad y seguridad
- Un único `<h1>`; `<h2>` por fase y tarjetas de formulario; `<h3>` en la columna lateral; listas con `<ul>`; estados con texto; iconos `aria-hidden`; barra decorativa `aria-hidden`; contraste AA por el test de tokens de 14b-bis; foco visible `blue-900`; `prefers-reduced-motion` respetado.
- Títulos de tareas y nombres propios renderizados **solo como texto** (HTML sin interpretar, sin `<img>`); enlaces internos solo a rutas actuales; `?next=` seguro como hoy.

## 5. Tablet y móvil

- **768–1023 px**: una columna principal; la columna derecha debajo del checklist; filtros en una fila de 3 si caben o 2 + 1; filas de tarea con enlaces en segunda línea si no caben.
- **< 640 px (360/390)**: una columna.
  - Cabecera: título y, debajo, «Añadir tarea» y «Regenerar» a partes iguales (o apiladas a ancho completo si no caben), ≥ 44 px.
  - Progreso: texto y valor en dos líneas; filtros apilados a ancho completo.
  - Fila de tarea en **tres líneas**: (1) control de hecha + título (+ menú/acciones a la derecha), (2) fecha + píldora de estado, (3) enlaces («Ir a Cajas», «Preguntar al asistente») envolviendo. Sin scroll horizontal a 360 px ni con zoom 200 %.
  - Las tarjetas de la columna derecha, al final del checklist, a ancho completo.
  - Margen inferior para la navegación inferior y el lanzador del asistente (nada tapado).
- **No hay imagen objetivo de móvil ni de primera vez**: seguir estas reglas y adjuntar capturas a 360 y 768 de ambos estados.

## 6. Tests

- Los tests existentes **siguen verdes**. Solo se adaptan (con justificación en el commit) las aserciones que fijan la **estructura antigua**; **nunca** se relajan las de nombres accesibles, estados de tarea, `dry_run`/regenerar, conflicto de versión, enlaces a pasos, `safeNext` ni peticiones.
- **Vitest**: tarjeta de progreso (texto, valor, barra `aria-hidden`, semántica); filtros (mismas opciones y comportamiento); aviso de vencidas y de datos cambiados (con «Revisar y regenerar»); fase (contador derivado, plegado solo si existe); fila de tarea (control de hecha con su nombre, título tachado + contraste, fecha, píldoras Hecha/Pendiente/Vencida/otras, enlaces, tarea propia); acciones según §4.3 (visibles o menú con teclado/Esc/foco); columna derecha con y sin respuestas; cuestionario de primera vez (preguntas actuales, sin fecha, enlace a Datos); estados cargando/error/conflicto/429/sin resultados; título con HTML sin `<img>`.
- **axe** (Vitest + Playwright) a 360/768/1280, con checklist, primera vez, conflicto de versión, datos cambiados y vencidas.
- **E2E**: crear el planificador (primera vez); marcar y desmarcar tareas (progreso se actualiza); filtrar; cambiar fecha de una tarea; omitir; añadir y eliminar una tarea propia; ir a Cajas/Presupuesto desde una tarea; cambiar datos en «Datos de la mudanza» → aviso → «Revisar y regenerar»; sin scroll horizontal a 360; **conteo de peticiones igual o menor que hoy**.
- **CSP**: `make pro`, consola sin violaciones.
- **Comparación visual manual** a 1920 y 1280 contra la imagen y capturas a 768 y 360 (checklist y primera vez).
- Cobertura ≥ 80 %. El fallo conocido `assistant.spec.ts:72` no es de esta fase.

## 7. Plan de commits (rama `feat/spec-14k-planificador`)

1. `docs: añade spec 14k` + resumen del análisis (diferencias con la imagen, acciones por tarea, tests afectados, peticiones medidas).
2. `feat(planner): cabecera, progreso, filtros y avisos`.
3. `feat(planner): fases y filas de tarea`.
4. `feat(planner): columna lateral y cuestionario de primera vez`.
5. `feat(planner): composición móvil/tablet y estados`.
6. `test: axe, e2e y CSP del Planificador` + `docs/pruebas-manuales.md`.

## 8. Pruebas manuales a documentar

- 1920, 1280, 768, 390 y 360: checklist y primera vez, sin scroll horizontal; zoom 200 %.
- Mudanza sin planificador (sin fecha y con fecha), con checklist nuevo, a medias, completo, con vencidas, con tareas propias, con datos cambiados y con conflicto de versión (dos pestañas).
- Marcar/desmarcar, omitir, cambiar fecha, añadir/eliminar tarea propia, regenerar (con `dry_run`), eliminar planificador (confirmar/cancelar).
- Filtros combinados y sin resultados; enlaces a Cajas y Presupuesto; «Preguntar al asistente».
- Teclado (orden, foco visible, menú si existe), lector de pantalla (estado de cada tarea, progreso, avisos) y alto contraste de Windows; 429 y error de red.

## 9. Criterios de aceptación

- [ ] La pantalla coincide con la imagen objetivo en composición, ancho fluido, progreso y filtros, fases, filas de tarea y columna lateral; la primera vez usa el mismo lenguaje.
- [ ] Todo el comportamiento, los textos existentes y los nombres accesibles se conservan; sin textos nuevos; sin interacciones nuevas (menú o plegado solo si ya existen); omisiones anotadas.
- [ ] Ninguna acción existente queda inalcanzable.
- [ ] Móvil y tablet sin scroll horizontal y sin elementos tapados.
- [ ] Peticiones iguales o menores que hoy.
- [ ] Tests existentes en verde; axe y e2e nuevos en verde; cobertura ≥ 80 %.
- [ ] Sin dependencias nuevas, sin `style=""`, sin `data:`, sin hex nuevos; CSP limpia en `make pro`; `docs/pruebas-manuales.md` actualizado.

## 10. Fuera de alcance / recomendaciones

- Un **menú «⋮» por tarea** con las acciones secundarias, el **plegado de fases** y un **contador por fase** son mejoras de interacción; si hoy no existen, se proponen como spec aparte.
- Vista de calendario, recordatorios, notificaciones o exportar a calendario: funcionalidades nuevas (fuera de la spec 13 también).
- Unificar el nombre («Planificador» frente a «Planificador de la mudanza», A3): cambio de texto, decidir aparte.
- Eliminar las peticiones duplicadas de `GET /moves/{id}` y `GET …/planner`: mejora técnica aparte.
- Diálogos (revisar y regenerar, cambiar fecha, añadir tarea, confirmaciones) y barrido global `amber/green/red`: 14l.
