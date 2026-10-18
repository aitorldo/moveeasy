# Spec 14h — Habitaciones y Habitación (`/moves/[id]/rooms` y `/moves/[id]/rooms/[roomId]`, paso 2)

> Fase del rediseño visual (marco: `14-rediseno-visual.md`). **Requiere 14a, 14b, 14b-bis, 14d, 14e, 14f y 14g mergeadas** (shell, Inicio y ancho fluido ya implementados). Rama: `feat/spec-14h-habitaciones` desde `main`. Aplican las reglas comunes del marco. **Referencias visuales (adjuntas, 1920 px):** `14h-habitaciones-objetivo.png`, `14h-habitacion-objetos-objetivo.png` y `14h-habitacion-analizar-objetivo.png`. Fijan composición, jerarquía y estilo; **no** fijan textos ni lógica (ver §2).
>
> Fase **solo visual**. No se toca backend, API, rutas, contratos, privacidad de las fotos ni la lógica de propuestas, cuota o guardado. Los formularios/diálogos de añadir, renombrar y borrar (habitación y objeto) **conservan su implementación**; su rediseño es de 14l.

## 0. Análisis previo obligatorio (antes de tocar código)

1. Leer `CLAUDE.md`, `frontend/AGENTS.md` y las specs `14`, `14a`, `14b`, `14b-bis`, `14d-14e`, `14f`, `14g`.
2. Leer `features/moves/rooms-page.tsx`, `features/rooms/room-page.tsx`, `ProposalPanel`, el conmutador de habitaciones, las pestañas, el filtro de objetos, la tabla/tarjetas de objetos, el panel de foto/cuota, el formulario de «Añadir habitación» y los diálogos de objeto y de renombrar/borrar. Ver cómo Inicio muestra la **cuota de análisis** (reutilizar ese componente, no duplicarlo) y cómo resuelve el contenedor de ancho fluido.
3. Inventariar los textos y comportamientos **actuales**: título, subtítulo, «Continuar en {habitación}», cómo se muestran hoy los **pendientes** (texto exacto) y si existe algún texto para «todo revisado», los **tipos de habitación** disponibles (lista real), «Añadir habitación» y sus ayudas, conmutador, «← Volver a la mudanza» (y su confirmación con propuesta sin guardar), pestañas (`?tab=objects|analyze`), filtros (etiquetas), grupos por categoría y «Sin catalogar», estados de objeto (etiquetas reales), aviso de «sin catalogar», cuota, texto de privacidad de la foto, consejo si existe, aviso de propuesta recuperable, «Sin guardar», resultado del guardado y cómo se edita la cantidad en la propuesta (¿input numérico o botones −/+?).
4. Localizar los tests de ambas pantallas (Vitest y Playwright) y los roles/nombres accesibles que consultan (botones por objeto, pestañas, conmutador, tarjetas de habitación).
5. Comprobar en `public/images/renders/` la existencia de `room-living`, `bedroom`, `kitchen-tools`, `office`, `dining`, `box-stack`, `empty-state`, y en `icons.tsx`: `box`, `cube`, `alert`, `plus`, `pencil`, `trash`, `arrow-right`, `search`, `chevron-down`, `sparkles`, `camera`, `image`, `upload`, `check`, `x`, `refresh`, `lightbulb`, `chevron-left`.
6. Medir las **peticiones actuales** al cargar cada pantalla (incluida la duplicación conocida de `GET /rooms/{id}`) para no empeorarlas.
7. Comparar la app actual con las tres imágenes y listar diferencias.
8. Resumir hallazgos. Si hay una contradicción real con esta spec, **parar y preguntar**.

## 1. Alcance

Dentro: presentación de Habitaciones (lista) y Habitación (pestañas Objetos y Analizar con IA) en escritorio, tablet y móvil; estados; ancho fluido; mapeo tipo de habitación → ilustración.

Fuera: shell, Inicio y otros pasos; lógica de objetos, catálogo, propuestas, cuota y guardado; diálogos de añadir/renombrar/borrar y de «cambios sin guardar» (14l); nuevos campos, tipos de habitación u opciones; modo oscuro.

**Se conserva todo**: rutas y `?tab=`, `?aviso=`, conmutador (conserva la pestaña), confirmación al salir con propuesta sin guardar, guardado atómico, borrador en `sessionStorage` sin fotos, foto reducida en el navegador y descartada tras el análisis, cuota, límites, nombres accesibles, orden de foco y peticiones.

## 2. Reglas sobre textos y datos

- **Los textos de las imágenes son indicativos.** Donde existe uno equivalente (títulos, subtítulos, «Continuar en…», pendientes, etiquetas de filtros, categorías, estados, «Sin catalogar», avisos, cuota, privacidad, botones, «Sin guardar», «Guardar en la habitación», «Reemplazar», «Descartar») **se conserva el actual**.
- Textos nuevos aceptados: únicamente la etiqueta **«Objetos en total»** del resumen de Habitaciones, porque es la suma del nº de objetos de las tarjetas ya mostradas (sin petición nueva). Si por cualquier razón no se puede derivar sin datos nuevos, se omite.
- Se **omiten, sin sustituirlos**, textos de la imagen que no existan hoy: pastilla «Todo revisado» (si hoy una habitación sin pendientes no muestra nada, no muestra nada), subtítulo de la tarjeta «Añadir habitación» («Nombre, tipo y objetos iniciales opcionales»), tarjeta «Consejo» si no existe, y cualquier otra ayuda. Anota cada omisión en el resumen.
- No se añade nada que la app no tenga: ordenar, arrastrar, duplicar habitación, mover objetos entre habitaciones, edición en línea nueva, nuevos tipos de habitación o categorías.

## 3. Habitaciones (`/rooms`) — escritorio ≥ 1024 px

Contenedor **fluido** (mismo padding que Inicio, sin `max-width`). De arriba abajo:

1. **Cabecera**: `<h1>` «Habitaciones», debajo nombre y fecha de la mudanza (`slate-600`, texto actual). A la derecha: **«Añadir habitación»** (secundario outline `blue-800`, icono `plus`) y **«Continuar en {última habitación}»** (primario, icono `arrow-right`; solo si existe hoy). Si hay `?aviso=`, el `Alert` actual encima.
2. **Resumen** (fila de chips, tarjetas blancas pequeñas con borde `line`, radio 16 px; círculo `brand-soft` de 40 px con icono): **Volumen total** (`cube`), **Objetos por revisar** (`alert`, tokens `warn` solo en el icono y cifra si > 0) y **Objetos en total** (`box`, §2). Cifras grandes (semibold, `blue-950`), etiqueta pequeña `slate-600`. Los valores actuales; sin líneas sin datos.
3. **Rejilla de tarjetas de habitación** (`<ul>`), `grid` con `repeat(auto-fill, minmax(≈ 260 px, 1fr))` (5 por fila a 1920, 3–4 a 1280). Cada tarjeta es **un único enlace** a `/rooms/{roomId}` (mismo nombre accesible actual):
   - Zona de ilustración (alto ≈ 140 px, fondo blanco, borde inferior `line`): render del tipo de habitación con `DecorativeImage` (`alt=""`, `object-contain`, `mix-blend-multiply`, `loading="lazy"`).
   - Cuerpo: nombre (semibold 18 px, `blue-950`), a la derecha **píldora de pendientes** (tokens `warn`, con el texto actual y solo si hay pendientes), debajo el tipo (`slate-600`), y una fila con `box` + «N objetos» y `cube` + volumen, tal como los muestra hoy.
   - Hover: sombra suave y borde `blue-300`; foco visible.
4. **Tarjeta «Añadir habitación»** al final de la rejilla: borde discontinuo `blue-300`, fondo `brand-soft`/blanco, círculo con `plus` y el texto «Añadir habitación». Abre **el mismo formulario/diálogo actual**. Si el botón de cabecera y esta tarjeta comparten nombre accesible y rompen un test por ambigüedad, **no se relaja el test**: parar y preguntar (alternativa: la tarjeta con `aria-label` distinto solo si el análisis lo aprueba).
5. **Mapeo tipo → ilustración** (función pura con test): Salón → `room-living`; Dormitorio → `bedroom`; Cocina → `kitchen-tools`; Despacho/Oficina → `office`; Comedor → `dining`; **cualquier otro tipo o tipo desconocido → `box-stack`**. Usar los **tipos reales** del repo (la lista de §0.3 manda); no crear tipos nuevos.
6. **Vacío** (sin habitaciones): `empty-state.webp` + el texto y la acción actuales; la tarjeta «Añadir habitación» sigue disponible.

## 4. Habitación (`/rooms/{roomId}`) — cabecera común, escritorio

1. **Conmutador de habitaciones** (solo si hay ≥ 2, como hoy): fila de píldoras (radio completo, ≥ 40 px, borde `line`); la activa en `blue-950` con texto blanco y `aria-current="page"`; conserva `?tab=`. Si hoy existe «← Volver a la mudanza» (con confirmación ante propuesta sin guardar), **se conserva** como enlace discreto con icono `chevron-left` encima del conmutador (la imagen no lo muestra por simplificar).
2. **Título y datos**: `<h1>` con el nombre; debajo `tipo · N objetos · volumen · N por revisar` (el último segmento en `warn`, semibold, solo si hay pendientes; formato y textos actuales). Aviso de **propuesta recuperable** y resultado del guardado: `Alert`/`LiveStatus` actuales, con tokens nuevos, bajo la cabecera.
3. **Acciones** a la derecha: **«Añadir objeto»** (primario, `plus`), **«Renombrar»** (secundario, `pencil`) y **«Borrar»** (secundario peligro, `trash`), con sus textos y diálogos actuales.
4. **Pestañas**: «Objetos» (`cube`) y «Analizar con IA» (`sparkles`), subrayado `blue-800` en la activa, `border-b line` a todo el ancho. Misma semántica y comportamiento actuales (`?tab=`, teclado).

## 5. Pestaña «Objetos» — escritorio

- **Filtros** en una fila: búsqueda (campo ancho con icono `search`), selector de categoría y selector de estado, con las etiquetas y comportamientos actuales (selectores nativos o los actuales con `chevron-down`; no cambiar el tipo de control). Altura ≥ 44 px.
- **Lista agrupada por categoría** dentro de **una tarjeta blanca** de ancho completo (borde `line`, radio 16–18 px). Cada grupo: cabecera con icono de categoría (decorativo; si hoy no hay iconos por categoría, usar `box` para todas y `alert` para «Sin catalogar»), nombre en semibold, contador en gris y, para «Sin catalogar», icono y texto en `warn`.
- **Tabla** por grupo con columnas **Objeto · Cant. · Medidas · Volumen · Estado · acciones** (cabeceras en mayúsculas pequeñas `slate-600`, filas de ≈ 64 px con línea `line`, nombre en semibold `blue-950`). **Las columnas deben alinearse verticalmente entre los grupos** (`table-fixed` con anchos compartidos o rejilla CSS común); la imagen objetivo tiene pequeñas desalineaciones entre grupos que **no** deben reproducirse.
- **Estado** como píldora con los textos actuales: catálogo (neutra `slate`), personalizado (`brand-soft`/`blue-900`), por revisar (`warn`). El estado nunca depende solo del color (es texto).
- **Acciones por fila**: botones de icono `pencil` y `trash` (≥ 44 px de área, nombres accesibles actuales, p. ej. «Editar {objeto}»); `trash` con hover `danger`.
- **Aviso de «sin catalogar»**: si existe hoy, se muestra al final dentro de la tarjeta como `Alert` `warn` con su texto actual; si no existe, no se añade.
- Estados actuales: «aún no tiene objetos», «ningún objeto coincide con el filtro», cargando y error con «Reintentar».

## 6. Pestaña «Analizar con IA» — escritorio

Rejilla de dos columnas: **principal fluida** + **columna derecha de 320 px** (debajo de la principal por debajo de 1280 px, como en Inicio).

1. **Tarjeta «Foto de la habitación»** (círculo `brand-soft` + `camera` + `<h2>`): a la izquierda, **vista previa** de la foto elegida (≈ 190 × 130 px, `object-cover`, radio 12 px; se muestra con `blob:` ya permitido por la CSP; sin `data:`), a la derecha nombre de archivo, el texto actual de privacidad («se descarta tras el análisis») y los botones: **«Analizar con IA»** (primario, `sparkles`), **«Hacer foto»** (`camera`), **«Galería»** (`image`) y **«Archivo»** (`upload`), con sus textos, estados y permisos actuales. Sin foto: el estado actual, con la misma tarjeta.
2. **Tarjeta «Propuesta de la IA»** (círculo `brand-soft` + `sparkles` + `<h2>`), solo cuando hay propuesta, como hoy: a la derecha la píldora **«Sin guardar»** (`warn`, punto CSS `aria-hidden` + texto actual), el texto de ayuda actual y la tabla **Objeto · Cantidad · Volumen · acciones** con el mismo estilo de filas que Objetos (§5). La cantidad **conserva el control actual**: si hoy es un campo numérico se estiliza como campo (no se añaden botones −/+); si ya son botones −/+, se estilizan como en la imagen (grupo de 3 con borde `line`, ≥ 44 px). Los objetos «por revisar» llevan la píldora debajo del nombre. Acciones: **«Guardar en la habitación»** (primario, `check`), **«Reemplazar»** (secundario `blue-800`, `refresh`) y **«Descartar»** (secundario neutro, `x`), con sus textos, confirmaciones y estados («Guardando…») actuales.
3. **Columna derecha**: tarjeta de **cuota de análisis** (componente de Inicio: icono `camera`, píldora, barra `aria-hidden` y texto actuales, con semántica `progress`/texto accesible) y, **solo si existe un texto actual equivalente**, tarjeta «Consejo» (`lightbulb`, fondo `brand-soft`).
4. Estados actuales: analizando (`LiveStatus`), error del análisis por código (`Alert`), cuota agotada/429 (botón deshabilitado con su texto actual), sin proveedor, propuesta recuperada tras recargar.

## 7. Tablet y móvil

- **Habitaciones**: 768–1023 px, rejilla de 2–3 columnas; < 640 px, **una columna** con tarjeta **horizontal** (ilustración ≈ 88 px a la izquierda, texto a la derecha) para no gastar altura. El resumen en chips que **envuelven** (sin scroll horizontal). Los botones de cabecera pasan bajo el título a ancho completo («Continuar en…» primero).
- **Habitación**: el conmutador **envuelve** en varias líneas (sin scroll horizontal de página); acciones: «Añadir objeto» a ancho completo y «Renombrar»/«Borrar» a partes iguales debajo; pestañas a ancho completo (cada una 50 %).
- **Objetos < 640 px**: las **tarjetas actuales** (no tabla) con el nuevo estilo de píldoras y botones de icono ≥ 44 px; filtros apilados.
- **Analizar < 640 px**: foto con vista previa arriba a ancho completo (alto ≈ 160 px), los cuatro botones en rejilla 2 × 2 (≥ 44 px); la **propuesta como lista de tarjetas** (objeto, cantidad, volumen, acciones) para **eliminar el scroll horizontal** de hoy; botones de la propuesta apilados a ancho completo; la cuota y el consejo debajo.
- Márgenes inferiores para la navegación inferior y el lanzador del asistente (nada tapado a 360 px ni con zoom 200 %).
- **No hay imágenes objetivo de móvil**: seguir estas reglas y adjuntar capturas a 360 y 768 de las tres vistas.

## 8. Accesibilidad y seguridad

- Un único `<h1>` por pantalla; `<h2>` por tarjeta; lista de habitaciones como `<ul>`; tarjeta de habitación = un solo enlace con nombre accesible actual.
- Pestañas con semántica actual (`role="tablist"`/`tab`/`tabpanel` o enlaces con `aria-current`), flechas de teclado como hoy.
- Iconos `aria-hidden`; estados (pendientes, estado de objeto, «Sin guardar») siempre con texto; barras decorativas `aria-hidden`; contraste AA por el test de tokens de 14b-bis; foco visible `blue-900`.
- Nombres de habitación/objeto y nombre de archivo renderizados **solo como texto**, truncados o con salto sin romper la fila; nombre con HTML → sin `<img>` creado; la vista previa de la foto es la única `<img>` dinámica y se sirve desde `blob:`.
- Nada de las fotos se persiste ni se envía a ningún lugar nuevo.

## 9. Tests

- Los tests existentes de ambas pantallas **siguen verdes**. Solo se adaptan (con justificación en el commit) las aserciones que fijan la **estructura antigua**; **nunca** se relajan las de nombres accesibles, confirmación de salida con propuesta, privacidad de fotos, cuota, límites ni peticiones.
- **Vitest**: mapeo tipo→render (incluido fallback); tarjeta de habitación (enlace único, píldora solo con pendientes, objetos y volumen); resumen con las tres cifras y omisión sin datos; conmutador (`aria-current`, conserva `?tab=`); pestañas; tabla de objetos con columnas alineadas entre grupos (mismas clases/anchos), estados con texto; filtros; «Sin catalogar»; propuesta («Sin guardar», cantidades, «Por revisar», acciones); cuota (semántica `progress`); estados vacío/cargando/error/429; nombre con HTML sin `<img>`.
- **axe** (Vitest + Playwright) en `/rooms`, `/rooms/{id}?tab=objects` y `?tab=analyze` a 360/768/1280, con y sin propuesta y con 0, 1 y N habitaciones.
- **E2E**: añadir habitación → aparece con su ilustración; abrir; cambiar de habitación conservando pestaña; añadir/editar/borrar objeto; analizar (proveedor *fake*) → editar propuesta → guardar; descartar; recargar con propuesta recuperada; cuota agotada; sin scroll horizontal a 360 en las tres vistas; **conteo de peticiones igual o menor que hoy**.
- **CSP**: `make pro`, consola sin violaciones; imágenes desde `'self'` y `blob:` solo para la vista previa.
- **Comparación visual manual** a 1920 y 1280 contra las tres imágenes y capturas a 768 y 360.
- Cobertura ≥ 80 %. El fallo conocido `assistant.spec.ts:72` no es de esta fase.

## 10. Plan de commits (rama `feat/spec-14h-habitaciones`)

1. `docs: añade spec 14h` + resumen del análisis (diferencias con las imágenes, tests afectados, peticiones medidas).
2. `feat(rooms): cabecera, resumen y rejilla de habitaciones con ilustración por tipo`.
3. `feat(room): cabecera, conmutador y pestañas`.
4. `feat(room): pestaña Objetos (filtros, grupos y tablas alineadas)`.
5. `feat(room): pestaña Analizar con IA (foto, propuesta y cuota)`.
6. `feat(rooms): composición móvil/tablet y estados`.
7. `test: axe, e2e y CSP de Habitaciones y Habitación` + `docs/pruebas-manuales.md`.

## 11. Pruebas manuales a documentar

- 1920, 1280, 768, 390 y 360: las tres vistas, sin scroll horizontal; zoom 200 %.
- Habitaciones: 0, 1, 5 y 8 habitaciones; tipo desconocido (ilustración de respaldo); con y sin pendientes; nombre de 60 caracteres.
- Habitación: sin objetos, con objetos de varias categorías, con «Sin catalogar», filtros sin resultados; renombrar y borrar (confirmar/cancelar).
- Analizar: sin foto, con foto (cámara/galería/archivo), propuesta con cantidades editadas, guardar, reemplazar, descartar, recargar con propuesta, cuota agotada, 429, error del proveedor; salir con propuesta sin guardar (confirmación).
- Teclado y lector de pantalla (pestañas, conmutador, estados, cuota); alto contraste de Windows.

## 12. Criterios de aceptación

- [ ] Las tres vistas coinciden con las imágenes objetivo en composición, ancho fluido, ilustraciones por tipo, tablas alineadas, pestañas, propuesta y cuota.
- [ ] Todo el comportamiento, los textos existentes y los nombres accesibles se conservan; solo el texto nuevo permitido en §2; omisiones anotadas.
- [ ] Móvil y tablet sin scroll horizontal (incluida la propuesta) y sin elementos tapados.
- [ ] Peticiones iguales o menores que hoy; fotos sin persistir.
- [ ] Tests existentes en verde; axe y e2e nuevos en verde; cobertura ≥ 80 %.
- [ ] Sin dependencias nuevas, sin `style=""`, sin `data:`, sin hex nuevos; CSP limpia en `make pro`; `docs/pruebas-manuales.md` actualizado.

## 13. Fuera de alcance / recomendaciones

- Eliminar la petición duplicada de `GET /rooms/{id}` (cabecera + página) es una mejora técnica aparte.
- Diálogos de añadir habitación/objeto, renombrar y borrar, y el de «cambios sin guardar»: 14l.
- Los renders por tipo son rasters pequeños: no ampliar por encima de su tamaño nativo; revisar derechos de las ilustraciones antes de publicar (pendiente general).
- Nuevos tipos de habitación (baño, terraza, trastero…) con su ilustración serían una ampliación de catálogo, no visual.
- Mover objetos entre habitaciones, duplicar o reordenar habitaciones: funcionalidad nueva (spec aparte).
