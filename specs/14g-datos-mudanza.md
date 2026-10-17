# Spec 14g — Datos de la mudanza (`/moves/[id]/details`, paso 1)

> Fase del rediseño visual (marco: `14-rediseno-visual.md`). **Requiere 14a, 14b, 14b-bis, 14d, 14e y 14f mergeadas** (shell, Inicio y ancho fluido ya implementados). Rama: `feat/spec-14g-datos-mudanza` desde `main`. Aplican las reglas comunes del marco. **Referencia visual: `14g-datos-mudanza-objetivo.png`** (adjunta, 1920 px). Fija composición, jerarquía y estilo; **no** fija textos ni lógica (ver §2).
>
> Es una fase **solo visual**: la funcionalidad (perfil, `PATCH /profile`, escenario elegido, cambios sin guardar) es la de la spec 13 ya implementada. No se toca backend, API, rutas ni contratos.

## 0. Análisis previo obligatorio (antes de tocar código)

1. Leer `CLAUDE.md`, `frontend/AGENTS.md` y las specs `14`, `14a`, `14b`, `14b-bis`, `14d-14e`, `14f` y `13` (§7.1: pantalla «Datos de la mudanza»).
2. Leer la pantalla actual (`features/…/details`), sus componentes (`MunicipalityCombobox`, `Field`, selector «Con empresa / Por tu cuenta», control de ascensor, `useUnsavedGuard`, `LiveStatus`, `Alert`) y el marco `MoveFlowFrame` (¿dónde sale hoy «Paso 1 de 5»?, ¿botones Anterior/Siguiente?).
3. Inventariar el comportamiento y los textos **actuales**: título, frase de «qué se usará cada dato», etiquetas de campo, texto de días restantes («Faltan N días»), ayudas/errores por campo, aviso de cambios sin guardar, texto del botón Guardar, mensajes de éxito/error por código, estado «Mudanza no encontrada», estado de primera vez, y cómo se representa el ascensor (¿radiogrupo, botones con `aria-pressed`, `select`?) y el modo de mudanza.
4. Localizar los tests de esta pantalla (Vitest y Playwright) y los roles/nombres accesibles que consultan.
5. Comprobar que existen: `renders/house-pin.webp` en `public/images/`; iconos `calendar`, `pin`, `house-pin`, `truck`, `euro`, `checklist`, `search`, `chevron-down`, `check`, `arrow-right`.
6. Comparar la pantalla actual con la imagen objetivo y listar diferencias (ancho, tarjetas con icono, banner, columna derecha, control de ascensor, barra de guardado).
7. Resumir hallazgos. Si hay una contradicción real con esta spec, **parar y preguntar**.

## 1. Alcance

Dentro: presentación de la pantalla en escritorio, tablet y móvil; sus estados; el ancho fluido.

Fuera: shell, Inicio, otros pasos; lógica de perfil, validaciones y API; nuevos campos; modo oscuro; el diálogo de «cambios sin guardar» del guard de navegación (14l).

**Se conserva todo**: campos, validaciones, `useUnsavedGuard`, `PATCH /profile`, peticiones (sin nuevas; el perfil sigue viniendo de `MoveFlowProvider`), `?next=`/`safeNext`, nombres accesibles, orden de foco y comportamiento del combobox.

## 2. Reglas sobre textos y datos

- **Los textos de la imagen son indicativos.** Donde existe un texto equivalente (título, etiquetas, frase de uso de los datos, días restantes, «Elegido», «Cambiar en Presupuesto», aviso de cambios, «Guardar», estados) **se conserva el actual**.
- La **columna «Para qué se usan»** y el **banner de introducción** salen de la frase actual de «qué se usará cada dato» (spec 13 §7.1). Si hoy es **una sola frase**, va en el banner y la columna derecha **no se implementa**; si hoy ya hay un texto por uso (presupuesto/planificador), se usan esos textos. **No se redactan textos de ayuda nuevos.** Si hoy esa frase solo aparece la primera vez (campos vacíos), se conserva esa condición.
- Textos nuevos aceptados, estáticos y sin lógica: ninguno. Si «Paso 1 de 5» no existe hoy en el marco de pasos, la píldora **no se implementa** (se anota).
- No se añade nada que la app no tenga: autoguardado, porcentaje de completitud, sugerencias, mapa.

## 3. Composición (escritorio ≥ 1024 px)

Contenedor **fluido** (mismo padding y sin `max-width`, como Inicio y 14f). Las migas son las del shell. De arriba abajo:

1. **Cabecera de página**: `<h1>` «Datos de la mudanza» y, a la derecha, la píldora «Paso 1 de 5» (tokens `brand-soft`/`blue-900`) **si ya existe** en el marco.
2. **Banner** de ancho completo (radio 16–18 px, fondo `brand-soft`, borde suave): `house-pin.webp` a la izquierda (`DecorativeImage`, `alt=""`, ≈ 100 px, `mix-blend-multiply`) y la frase actual de uso de los datos, con su primera línea como título en semibold (`blue-950`) si el texto actual tiene esa estructura; si es una sola frase, va en un único párrafo.
3. **Rejilla de dos columnas**: **columna principal** (fluida) + **columna derecha de 320 px** («Para qué se usan», §2). La derecha pasa **debajo** de la principal por debajo de 1280 px, como en Inicio.
4. **Columna principal**, tarjetas blancas (borde `line`, radio 16–18 px, padding 22–24 px, separación 18–20 px). Cada tarjeta tiene cabecera con **círculo de 40 px `brand-soft` + icono `blue-800` (`aria-hidden`) + `<h2>`**:
   - **Fecha** (`calendar`): campo «Fecha de la mudanza» con icono `calendar` decorativo a la izquierda **sin romper el selector nativo**; ancho ≈ 340 px; debajo, en `slate-600` 13 px, el texto actual de días restantes («Faltan 41 días.») cuando existe.
   - **Origen** (`pin`) y **Destino** (`house-pin`), **una al lado de la otra** cuando la columna principal mide ≥ 720 px (usar *container query* de Tailwind 4, sin dependencias nuevas; si no es viable, breakpoint equivalente) y apiladas en caso contrario. Cada una: **Municipio** (el `MunicipalityCombobox` actual con icono `search` a la izquierda y `chevron-down` a la derecha, mismo comportamiento y teclado), y debajo, en fila, **Planta** (campo numérico) y **Ascensor** (control Sí / No, ver §4.2).
   - **Cómo te mudas** (`truck`):
     - con escenario elegido: panel `brand-soft` con píldora «Elegido» (tokens `ok` o `blue`, solo texto + color), la etiqueta actual del escenario («Con empresa · solo transporte», etc.) y a la derecha el enlace actual **«Cambiar en Presupuesto»** con `arrow-right`;
     - sin escenario: el selector actual «Con empresa / Por tu cuenta», con el mismo control segmentado del §4.2.
5. **Barra de guardado** (tarjeta blanca de ancho completo, al final del formulario, **no sticky**): a la izquierda, cuando hay cambios sin guardar, punto `warn` (CSS, `aria-hidden`) + el texto actual («Hay cambios sin guardar»); a la derecha el botón primario **«Guardar»** (≥ 44 px) con su texto y estados actuales (deshabilitado/«Guardando…»). El mensaje de éxito sigue en `LiveStatus` anunciado.

## 4. Detalle y accesibilidad

### 4.1 Campos
- Mismas `label`/`htmlFor`, `aria-describedby`, `aria-invalid` y mensajes de error por campo que hoy; el error se muestra bajo el campo con `danger` + icono `alert`, no solo color.
- Foco: anillo `blue-900` visible (campos, combobox, control de ascensor, enlace, botón). Altura de campos ≥ 48 px (`rounded-xl`). Texto de placeholder en `slate-600`.

### 4.2 Control Sí / No (ascensor y, si aplica, modo de mudanza)
- Control **segmentado** de dos opciones (borde `line`, radio 12 px, cada opción ≥ 44 px). La opción activa: fondo `blue-800`, texto blanco, icono `check` delante; la inactiva: fondo blanco, texto `blue-950`.
- **Conservar la semántica actual** (radiogrupo nativo, `role="radiogroup"` o botones con `aria-pressed`); no cambiar nombres accesibles. El estado no depende solo del color (el `check` y la semántica lo anuncian). Navegación por teclado como hoy (flechas en radiogrupo).
- Si hoy el ascensor es un `select` o checkbox, **sustituirlo por el control segmentado conservando el mismo valor, nombre accesible y comportamiento** y avisar en el resumen; si hay un test que lo impida, parar y preguntar.

### 4.3 Estados
- **Cargando**: texto actual en `LiveStatus`, sin skeletons nuevos.
- **Error**: `Alert` + «Reintentar» actuales. **404**: «Mudanza no encontrada» actual con su enlace, restilizado.
- **Primera vez / campos vacíos**: mismas tarjetas con campos vacíos y la frase de uso del banner; ningún texto nuevo.
- **Con errores de validación al guardar**: `Alert` resumen actual (si existe) + errores por campo; foco al primer error como hoy.
- **429**: mensaje actual; la pantalla sigue siendo editable.

### 4.4 Seguridad
- Texto de municipio y datos siempre renderizados como texto (sin `dangerouslySetInnerHTML`); sin `<img>` creados a partir de datos.

## 5. Tablet y móvil

- **768–1023 px**: una columna; Origen y Destino apilados (o en dos columnas solo si el contenedor llega a 720 px); la tarjeta «Para qué se usan» (si existe) al final, sobre la barra de guardado o tras ella, a decidir tras el análisis sin duplicar texto.
- **< 640 px (360/390)**: una columna; banner compacto con la imagen reducida (≤ 72 px) o sin ella; campos a ancho completo; **Planta y Ascensor** en una fila si caben, o apilados; control Sí/No a partes iguales; panel «Elegido» con el enlace «Cambiar en Presupuesto» **debajo** del texto, a ancho completo.
- **Barra de guardado**: en móvil también estática al final, con el botón a **ancho completo** y margen inferior suficiente para la navegación inferior y el lanzador del asistente (nada tapado a 360 px ni con zoom 200 %).
- Sin scroll horizontal. **No hay imagen objetivo de móvil**: seguir estas reglas y adjuntar capturas a 360 y 768 en el resumen.

## 6. Tests

- Los tests existentes de la pantalla **siguen verdes**. Solo se adaptan (con justificación en el commit) las aserciones que fijan la **estructura antigua**; **nunca** se relajan las de nombres accesibles, `useUnsavedGuard`, `safeNext`, validaciones ni límites de peticiones.
- **Vitest**: iconos `aria-hidden` en las cabeceras de tarjeta; banner con la frase actual (y condición de primera vez si aplica); control Sí/No (selección, teclado, nombre accesible, `check` visible en la activa); «Cómo te mudas» con y sin escenario elegido (enlace «Cambiar en Presupuesto» y selector); punto y texto de cambios sin guardar solo cuando hay cambios; botón Guardar deshabilitado/guardando; estados cargando/error/404/vacío.
- **axe** (Vitest + Playwright) a 360/768/1280, con datos completos, vacío y con errores de validación.
- **E2E**: editar fecha, municipios, planta y ascensor → Guardar → recarga conserva los datos; aviso de cambios sin guardar al navegar; «Cambiar en Presupuesto» navega a Presupuesto; sin scroll horizontal a 360; **conteo de peticiones** igual al actual (sin `GET profile` repetido).
- **CSP**: `make pro`, consola sin violaciones; imágenes desde `'self'`.
- **Comparación visual manual** a 1920 y 1280 contra `14g-datos-mudanza-objetivo.png` y capturas a 768 y 360.
- Cobertura ≥ 80 %. El fallo conocido `assistant.spec.ts:72` no es de esta fase.

## 7. Plan de commits (rama `feat/spec-14g-datos-mudanza`)

1. `docs: añade spec 14g` + resumen del análisis (diferencias con la imagen, tests afectados).
2. `feat(details): cabecera, banner y estructura en tarjetas con ancho fluido`.
3. `feat(details): origen y destino, control Sí/No y cómo te mudas`.
4. `feat(details): barra de guardado, estados y composición móvil/tablet`.
5. `test: axe, e2e y CSP de Datos de la mudanza` + `docs/pruebas-manuales.md`.

## 8. Pruebas manuales a documentar

- 1920, 1280, 768, 390 y 360: composición, sin scroll horizontal, zoom 200 %.
- Mudanza nueva (vacía), con datos, con escenario elegido y sin él, con fecha pasada o sin fecha.
- Combobox por teclado y con lector de pantalla; control Sí/No por teclado; foco visible.
- Cambiar datos y navegar sin guardar (aviso); guardar y recargar; error de validación y 429.
- Alto contraste de Windows.

## 9. Criterios de aceptación

- [ ] La pantalla coincide con la imagen objetivo en composición, ancho fluido, tarjetas con icono, control Sí/No y barra de guardado.
- [ ] Todo el comportamiento, los textos existentes y los nombres accesibles se conservan; ningún texto nuevo salvo lo permitido en §2.
- [ ] Móvil y tablet sin scroll horizontal ni elementos tapados.
- [ ] Tests existentes en verde; axe y e2e nuevos en verde; cobertura ≥ 80 %.
- [ ] Sin dependencias nuevas, sin `style=""`, sin `data:`, sin hex nuevos; CSP limpia en `make pro`; `docs/pruebas-manuales.md` actualizado.

## 10. Fuera de alcance / recomendaciones

- Autoguardado, indicador de completitud o validación en vivo con sugerencias serían funcionalidades nuevas (spec aparte).
- Añadir `/moves/[id]/details` a `field_help.json` (pendiente de la spec 14e) y valorar la ayuda contextual por campo.
- Los renders del banner/iconos son rasters pequeños: no ampliar por encima de su tamaño nativo.
- La fecha pasada: hoy no hay aviso específico; valorarlo como mejora funcional separada.
