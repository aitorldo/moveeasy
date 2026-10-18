# Spec 14i — Cajas y materiales (`/moves/[id]/packing`, paso 3)

> Fase del rediseño visual (marco: `14-rediseno-visual.md`). **Requiere 14a, 14b, 14b-bis, 14d, 14e, 14f, 14g y 14h mergeadas** (shell, Inicio y ancho fluido ya implementados). Rama: `feat/spec-14i-cajas-materiales` desde `main`. Aplican las reglas comunes del marco. **Referencia visual: `14i-cajas-materiales-objetivo.png`** (adjunta, 1920 px). Fija composición, jerarquía y estilo; **no** fija textos, cifras ni lógica (ver §2). Las cifras de la imagen son de ejemplo y no son coherentes entre sí (p. ej. «8 cajas» con 3 tarjetas visibles).
>
> Fase **solo visual**. No se toca backend, API, cálculo del plan, etiquetas PDF ni el diálogo de detalle de caja (14l).

## 0. Análisis previo obligatorio (antes de tocar código)

1. Leer `CLAUDE.md`, `frontend/AGENTS.md` y las specs `14`, `14a`, `14b`, `14b-bis`, `14d-14e`, `14f`, `14g`, `14h`.
2. Leer `features/…/packing-plan-page.tsx` y sus componentes: control de **nivel de contenido**, resumen, aviso de provisionales, descarga de etiquetas, filtros, **las tres tablas actuales** (anotar qué muestra cada una), «fuera de cajas», materiales y `box-detail-dialog.tsx`.
3. Inventariar los textos, datos y comportamientos **actuales**: título («Plan de cajas»), subtítulo si existe, etiquetas del nivel de contenido y **tipo de control** (select, radios, segmentado), cifras del resumen (¿hay recuento de «fuera de cajas»?, ¿«cajas delicadas»?), texto del aviso de provisionales, texto del botón de etiquetas y sus estados, filtros (etiquetas y tipo de control; «solo delicadas» ¿checkbox?), campos de cada caja (nombre/nº, tamaño, delicada, llenado en %, contenido estimado, volumen, ¿QR?), **identificadores o nombres de materiales** y unidades, y si cada fila de caja abre hoy el detalle (y con qué nombre accesible).
4. Localizar los tests de la pantalla (Vitest y Playwright) y los roles/nombres accesibles que consultan.
5. Comprobar en `public/images/renders/`: `packing-tape`, `bubble-wrap`, `corner-guard`, `rope-bungee` (y otros renders de material si el plan los usa: `box-closed`, `moving-label`…), `empty-state`; y en `icons.tsx`: `box`, `cube`, `fragile`, `sofa`, `tag`, `download`, `alert`, `chevron-down`.
6. Medir las **peticiones actuales** (`GET packing-plan` al entrar y al cambiar el nivel) para no empeorarlas.
7. Comparar la app actual con la imagen y listar diferencias.
8. Resumir hallazgos. Si hay una contradicción real con esta spec, **parar y preguntar**.

## 1. Alcance

Dentro: presentación de la pantalla en escritorio, tablet y móvil; estados; ancho fluido; imágenes de materiales.

Fuera: cálculo del plan, niveles de contenido, PDF, detalle de caja (14l), nuevos filtros o campos, modo oscuro.

**Se conserva todo**: ruta, `GET /packing-plan?content_level=…` (se repite al cambiar el nivel, como hoy), descarga de PDF, filtros (sin persistencia, como hoy), nombres accesibles, orden de foco y peticiones.

## 2. Reglas sobre textos y datos

- **Los textos de la imagen son indicativos.** Donde existe uno equivalente (título, etiquetas, aviso de provisionales, filtros, estados, nombres y unidades de materiales, «Fuera de cajas», «Llenado», «Delicada»…) **se conserva el actual**.
- **Textos nuevos aceptados: ninguno.** Se **omiten, sin sustituirlos**, los de la imagen que no existan hoy (subtítulo «{mudanza} · {fecha}», título en negrita del aviso si hoy es una sola frase, etc.) y las cifras que no se puedan derivar de datos ya cargados (p. ej. el recuento de «Fuera de cajas» si hoy solo hay la lista). Anotar cada omisión.
- **Cada tarjeta de caja incluye todos los datos que muestra hoy su fila de tabla** (y ninguno inventado). Si hoy una tabla muestra un dato que la imagen no recoge, se añade a la tarjeta de forma discreta.
- No se añade nada que la app no tenga: ordenación, edición de cajas, arrastrar objetos entre cajas, marcar cajas como hechas.

## 3. Composición (escritorio ≥ 1024 px)

Contenedor **fluido** (mismo padding que Inicio, sin `max-width`). De arriba abajo:

1. **Cabecera**: `<h1>` «Plan de cajas» (y subtítulo solo si existe hoy). A la derecha, en una fila: **Nivel de contenido** (etiqueta pequeña encima + **el control actual** con apariencia de selector: borde `line`, radio 12 px, `chevron-down`, ≥ 44 px; no se cambia el tipo de control ni sus opciones) y **«Descargar etiquetas (PDF)»** (primario, icono `download`, texto y estados actuales).
2. **Aviso de provisionales** (si aplica hoy): `Alert` `warn` de ancho completo (fondo `warn-soft`, icono `alert`, texto `warn`, ≥ 4,5:1) con el texto actual.
3. **Resumen**: 4 tarjetas en una fila (rejilla `repeat(4, 1fr)`; cada una: círculo `brand-soft` de 40 px con icono, etiqueta pequeña `slate-600`, cifra grande semibold `blue-950`):
   - **Cajas a comprar** (`box`) — total actual.
   - **Grandes · medianas · pequeñas** (`cube`) — el desglose actual por tamaño, en el formato actual (p. ej. «8 · 12 · 6»), cifra algo menor.
   - **Cajas delicadas** (`fragile`) — recuento actual.
   - **Fuera de cajas** (`sofa`) — solo si hay una cifra actual o derivable (§2).
   Las tarjetas sin dato se omiten y el resto se reparte; sin líneas vacías.
4. **Filtros** en una fila: **Habitación** y **Tamaño** (selectores con etiquetas actuales, `chevron-down`, los dos crecen) y **«Solo delicadas»** como chip conmutable (icono `fragile`; activo: fondo `brand-soft`, borde `blue-800`, texto `blue-900`). **Se conserva la semántica actual** (checkbox/`aria-pressed`) y nombres accesibles; no se cambia el tipo de control de los selectores.
5. **Cajas por habitación**: una **tarjeta blanca por habitación** (borde `line`, radio 16–18 px, padding 22–24 px, separación 18 px), con cabecera: círculo `brand-soft` + icono (`sofa` para salón, `box` para el resto; si el análisis muestra que no hay tipo de habitación disponible aquí, `box` en todas), `<h2>` con el nombre y, a la derecha, el resumen actual de la habitación («N cajas · volumen») en `slate-600`.
   - Dentro, **rejilla de tarjetas de caja** (`<ul>`, `repeat(auto-fill, minmax(280px, 1fr))`, gap 12 px). Cada caja (borde `line`, radio 14 px, padding 14 px):
     - fila superior: círculo de 34 px con `box`, nombre/nº de la caja (semibold), a la derecha **píldora de tamaño** (neutra `slate`) y, si es delicada, **píldora «Delicada»** (`warn`, icono `fragile`; texto siempre presente);
     - fila «Llenado» + porcentaje (semibold) y **barra** (`blue-800` sobre `slate-200`, `aria-hidden`; el valor se anuncia por el texto); la barra no cambia de color por umbral;
     - **contenido estimado** (`slate-600`, 13 px, textos actuales; truncado a 2 líneas con el texto completo accesible si hoy se recorta).
   - Si hoy una caja abre el **detalle**, la tarjeta completa pasa a ser un único `<button>`/enlace con el nombre accesible actual (≥ 44 px, foco visible) y abre el diálogo actual sin cambios. Si hoy no abre nada, la tarjeta no es interactiva.
   - Pie de la tarjeta de habitación, si existe hoy: **«Fuera de cajas»** (semibold `blue-950`) seguido de la lista actual en `slate-600`, separado con línea `line`.
6. **Materiales**: tarjeta blanca con cabecera (círculo `brand-soft` + `tag` + `<h2>`) y rejilla `repeat(auto-fill, minmax(240px, 1fr))` con una fila por material: **ilustración** de 52 × 44 px (`DecorativeImage`, `alt=""`, `object-contain`, `mix-blend-multiply`), nombre (semibold) y cantidad con unidad a la derecha (semibold `blue-950`), con línea `line` superior.
   - **Mapeo material → render** (función pura con test), según los **identificadores/nombres reales** de §0.3: cinta de embalar → `packing-tape`; papel burbuja → `bubble-wrap`; esquineros → `corner-guard`; cuerdas/gomas → `rope-bungee`; resto de materiales con render disponible (cajas → `box-closed`, etiquetas → `moving-label`) solo si existen en el plan real. **Material sin render: círculo `brand-soft` con `tag`** (decorativo). No se crean materiales ni cantidades.
7. **Vacío**: «Aún no hay objetos para encajar» (texto actual) con su enlace, `empty-state.webp` (`DecorativeImage`, `alt=""`).

## 4. Estados

- **Calculando** (carga inicial y al cambiar el nivel): texto actual en `LiveStatus`; el contenido anterior se mantiene visible con opacidad reducida solo si hoy ya ocurre así; sin skeletons ni animaciones nuevas; `prefers-reduced-motion` respetado.
- **Error por código**: `Alert` + «Reintentar» actuales con tokens nuevos. **429**: mensaje actual; la pantalla sigue siendo usable.
- **Descarga del PDF**: estados actuales (generando/error) en el propio botón y `LiveStatus`.
- **Sin resultados de filtro**: texto actual si existe; si no, no se añade ninguno.

## 5. Tablet y móvil

- **768–1023 px**: resumen en rejilla 2 × 2; filtros en dos filas si no caben; rejilla de cajas de 2 columnas; materiales en 2 columnas.
- **< 640 px (360/390)**: una columna.
  - Cabecera: título; **nivel de contenido** a ancho completo y debajo **«Descargar etiquetas (PDF)»** a ancho completo.
  - Resumen **2 × 2** (el icono se reduce a 32 px; las etiquetas pueden envolver).
  - Filtros apilados a ancho completo; «Solo delicadas» debajo (≥ 44 px).
  - Cajas: tarjetas **a ancho completo en una columna** (sustituyen las tablas actuales: **se elimina el scroll horizontal** de hoy); contenido estimado completo (sin recorte).
  - Materiales: una columna, ilustración 44 × 40 px, cantidad a la derecha.
  - Margen inferior para la navegación inferior y el lanzador del asistente (nada tapado a 360 px ni con zoom 200 %).
- **No hay imagen objetivo de móvil**: seguir estas reglas y adjuntar capturas a 360 y 768.

## 6. Accesibilidad y seguridad

- Un único `<h1>`; `<h2>` por habitación y para Materiales; cajas en `<ul>`; píldoras y estados siempre con texto; iconos `aria-hidden`; barras decorativas `aria-hidden`; contraste AA por el test de tokens de 14b-bis; foco visible `blue-900`.
- El porcentaje de llenado se anuncia en el texto («Llenado 92 %»); no se añade `role="progressbar"` si hoy no existe, y si existe se conserva.
- Nombres de habitación, objetos y materiales renderizados **solo como texto** (nombre con HTML → sin `<img>`); las únicas imágenes son los renders decorativos por mapeo, nunca derivadas de datos del usuario.

## 7. Tests

- Los tests existentes **siguen verdes**. Solo se adaptan (con justificación en el commit) las aserciones que fijan la **estructura antigua** (tablas → tarjetas); **nunca** se relajan las de nombres accesibles, cálculos, descarga del PDF, peticiones ni seguridad. Si un test fija la tabla, se migra a consultas por rol/texto equivalentes (las mismas cifras y textos).
- **Vitest**: mapeo material → render (incluido respaldo con icono); resumen (4 tarjetas, omisión de las que no tienen dato); tarjeta de caja (píldora de tamaño, «Delicada» solo si lo es, «Llenado» con texto y barra `aria-hidden`, contenido); caja interactiva solo si hoy abre el detalle; filtros (habitación, tamaño, «Solo delicadas») con las mismas semánticas; cambio de nivel → misma petición que hoy; estados vacío/calculando/error/429; nombre con HTML sin `<img>`.
- **axe** (Vitest + Playwright) a 360/768/1280, con plan completo, con aviso de provisionales, vacío y con error.
- **E2E**: entrar con inventario → ver resumen y cajas; cambiar nivel de contenido; filtrar por habitación, tamaño y «Solo delicadas»; abrir detalle de caja (si aplica); descargar etiquetas; sin scroll horizontal a 360; **conteo de peticiones igual al actual**.
- **CSP**: `make pro`, consola sin violaciones; imágenes desde `'self'`.
- **Comparación visual manual** a 1920 y 1280 contra la imagen y capturas a 768 y 360.
- Cobertura ≥ 80 %. El fallo conocido `assistant.spec.ts:72` no es de esta fase.

## 8. Plan de commits (rama `feat/spec-14i-cajas-materiales`)

1. `docs: añade spec 14i` + resumen del análisis (diferencias con la imagen, tablas actuales, tests afectados, peticiones medidas).
2. `feat(packing): cabecera, aviso, resumen y filtros`.
3. `feat(packing): cajas por habitación en tarjetas y «fuera de cajas»`.
4. `feat(packing): materiales con ilustración`.
5. `feat(packing): composición móvil/tablet y estados`.
6. `test: axe, e2e y CSP de Cajas y materiales` + `docs/pruebas-manuales.md`.

## 9. Pruebas manuales a documentar

- 1920, 1280, 768, 390 y 360: sin scroll horizontal; zoom 200 %.
- Mudanza sin inventario (vacío), con pocos objetos, con objetos por revisar (aviso), con cajas delicadas y con muchos objetos «fuera de cajas».
- Cambiar nivel de contenido (comprobar que se recalcula y el foco se mantiene); filtros combinados; descarga del PDF y error de descarga.
- Material sin ilustración (icono de respaldo); nombre de habitación largo; 429.
- Teclado, lector de pantalla (píldoras, llenado, filtros) y alto contraste.

## 10. Criterios de aceptación

- [ ] La pantalla coincide con la imagen objetivo en composición, ancho fluido, resumen, cajas en tarjetas, «fuera de cajas» y materiales con ilustración.
- [ ] Todo el comportamiento, los textos existentes y los nombres accesibles se conservan; sin textos nuevos; omisiones anotadas.
- [ ] Móvil y tablet sin scroll horizontal (las tablas ya no existen) y sin elementos tapados.
- [ ] Peticiones iguales a las actuales; cálculos y PDF intactos.
- [ ] Tests existentes en verde (migradas las aserciones de estructura); axe y e2e nuevos en verde; cobertura ≥ 80 %.
- [ ] Sin dependencias nuevas, sin `style=""`, sin `data:`, sin hex nuevos; CSP limpia en `make pro`; `docs/pruebas-manuales.md` actualizado.

## 11. Fuera de alcance / recomendaciones

- Diálogo de detalle de caja y de descarga: 14l.
- Si la API incluye el tipo de habitación en el plan, el icono por tipo es solo presentación; si no, se usa `box`.
- Colorear el llenado por umbral (p. ej. cajas > 90 %), editar cajas o mover objetos entre cajas serían funcionalidades nuevas.
- Ilustraciones de materiales: son rasters pequeños (no ampliar por encima de su tamaño nativo); revisar derechos antes de publicar (pendiente general).
- Persistir el nivel de contenido y los filtros (hoy se pierden al recargar) es una mejora funcional aparte.
