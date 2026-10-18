# Spec 14j — Presupuesto (`/moves/[id]/budget`, paso 4)

> Fase del rediseño visual (marco: `14-rediseno-visual.md`). **Requiere 14a, 14b, 14b-bis, 14d, 14e, 14f, 14g, 14h y 14i mergeadas** (shell, Inicio y ancho fluido ya implementados; spec 13 ya implementada). Rama: `feat/spec-14j-presupuesto` desde `main`. Aplican las reglas comunes del marco. **Referencia visual: `14j-presupuesto-objetivo.png`** (adjunta, 1920 px). Fija composición, jerarquía y estilo; **no** fija textos, importes ni lógica (ver §2). Los importes de la imagen son de ejemplo.
>
> Fase **solo visual**. No se toca backend, API, cálculo del presupuesto, tarifario, perfil ni elección de escenario (spec 13). El mapa de empresas conserva su implementación (iframe bajo demanda); los diálogos de confirmación son de 14l.

## 0. Análisis previo obligatorio (antes de tocar código)

1. Leer `CLAUDE.md`, `frontend/AGENTS.md` y las specs `13`, `14`, `14a`, `14b`, `14b-bis`, `14d-14e`, `14f`, `14g`, `14h`, `14i`.
2. Leer `features/budget/budget-page.tsx` y sus componentes: formulario (`budget-form.tsx`, tras la spec 13), tarjeta de resumen de origen/destino, `budget-results.tsx` (escenarios, desglose, avisos), controles «Elegir este escenario»/«Quitar elección», `ProvidersMapCard`, y estados (cargando, `NO_INVENTORY`, `429` con cuenta atrás, borrado con confirmación, primera vez).
3. Inventariar los textos, datos y comportamientos **actuales**: título (¿«Presupuesto» o «Presupuesto orientativo»?), subtítulo si existe, aviso de tarifa orientativa/sintética, texto del botón de calcular/guardar y cuándo se calcula (al entrar si hay datos y tras guardar), «Borrar datos» y su confirmación, etiquetas y unidades de **Ayudantes** y **Distancia** (y tipo de control), resumen de origen/destino y «Editar datos» (con `?next=`), nombres y descripciones de los **3 escenarios**, filas de desglose, avisos por escenario, estado «Elegido» y cómo está implementado hoy (¿botón con `aria-pressed`?, ¿píldora?), «Quitar elección», texto del bloque de mapa y su botón, texto «calculado» anunciado, mensajes de `NO_INVENTORY`, `429` y falta de origen/destino.
4. Localizar los tests de la pantalla (Vitest y Playwright) y los roles/nombres accesibles que consultan (botones de escenario, tablas del resultado, etc.).
5. Comprobar que existen: `illustrations/route.svg` (o equivalente en `public/images/`), `empty-state.webp` y los iconos `pin`, `users`, `truck`, `user`, `refresh`, `trash`, `pencil`, `check`, `info`, `alert`, `lightbulb`, `arrow-right`.
6. Medir las **peticiones actuales** (perfil, `budget/inputs`, `budget`) para no empeorarlas.
7. Comparar la app actual con la imagen y listar diferencias.
8. Resumir hallazgos. Si hay una contradicción real con esta spec, **parar y preguntar**.

## 1. Alcance

Dentro: presentación de la pantalla en escritorio, tablet y móvil; estados; ancho fluido.

Fuera: cálculo y contenido del presupuesto, tarifario, perfil, escenario elegido (lógica), mapa (implementación), diálogos (14l), nuevos campos, gráficos, comparativas o exportaciones.

**Se conserva todo**: ruta, cálculo automático al entrar con datos guardados y tras guardar, `PUT/DELETE budget/inputs`, `PATCH profile` para elegir/quitar escenario, `?next=` seguro, anuncio del resultado calculado, nombres accesibles, orden de foco y peticiones.

## 2. Reglas sobre textos y datos

- **Los textos de la imagen son indicativos.** Donde existe uno equivalente (título, aviso de tarifas, etiquetas, botones, nombres/descripciones/desgloses de escenarios, avisos, «Elegido», «Quitar elección», «Editar datos», mapa, estados) **se conserva el actual**.
- **Textos nuevos aceptados:** la etiqueta de sección **«Escenarios»** (`<h2>` estático) si hoy no existe. Nada más.
- Se **omiten, sin sustituirlos**, los de la imagen que no existan hoy: subtítulo «Estimación orientativa según tu inventario y tus datos.», título en negrita del aviso si hoy es una sola frase, y la tarjeta lateral **«Elige cómo te mudas»** (solo se implementa con el texto actual si ya existe uno equivalente en la pantalla; no se redacta ayuda nueva). Anotar cada omisión.
- El «+» dentro del campo Ayudantes de la imagen **no se implementa** salvo que hoy exista un control incrementador; el tipo de control actual no cambia.
- El título actual se conserva aunque difiera del paso del stepper (inconsistencia A3 del análisis): recomendación aparte, no cambio aquí.
- No se añade nada que la app no tenga: gráficos de barras, comparativa entre escenarios, ordenar por precio, exportar PDF, «mejor opción».

## 3. Composición (escritorio ≥ 1024 px)

Contenedor **fluido** (mismo padding que Inicio, sin `max-width`). De arriba abajo:

1. **Cabecera**: `<h1>` actual (y subtítulo solo si existe hoy).
2. **Aviso de tarifas** (si existe hoy, incluido el aviso de tarifa sintética): `Alert` informativo de ancho completo (fondo `brand-soft`, borde suave, icono `info`, texto `blue-950`/`slate-600`, ≥ 4,5:1) con el texto actual.
3. **Fila superior en dos columnas**: **principal fluida** + **columna derecha de 320 px**; por debajo de 1280 px la derecha pasa **debajo** de la principal (o se omite si no tiene contenido, §2).
   - **Tarjeta «Origen y destino»** (círculo `brand-soft` 40 px + `pin` + `<h2>` + a la derecha el enlace actual «Editar datos» con `pencil`, `blue-900`): dos bloques de **solo lectura** (borde `line`, radio 12–14 px) unidos por `arrow-right` decorativo: etiqueta pequeña («Origen»/«Destino»), valor en semibold (municipio · planta) y el texto actual del ascensor en `slate-600`. Mismos textos y datos que hoy.
   - **Tarjeta «Ayudantes y distancia»** (círculo + `users` + `<h2>`): dos campos en rejilla de 2 columnas — **Ayudantes** y **Distancia (opcional)** con la unidad («km») como sufijo dentro del campo si hoy existe — con `label`, ayudas y errores actuales; debajo, los botones: **calcular/guardar** (primario, icono `refresh`, texto y estados actuales) y **«Borrar datos»** (secundario peligro, icono `trash`, con su confirmación actual). Altura de campos ≥ 48 px.
4. **«Escenarios»**: `<h2>` y una rejilla de **tarjetas de escenario** (`repeat(auto-fit, minmax(300px, 1fr))`, 3 columnas a ≥ 1280). Cada tarjeta (blanca, borde `line`, radio 16–18 px, padding 22–24 px, misma altura por fila; el botón queda siempre abajo):
   - cabecera: círculo `brand-soft` con `truck` (empresas) o `user` (por tu cuenta), nombre del escenario (semibold) y, si es el elegido, **píldora «Elegido»** (`ok`, con texto);
   - **rango de importe** grande (semibold 26–28 px, `blue-950`, `tabular-nums`, formato actual) y la descripción actual debajo (`slate-600`);
   - **desglose** como lista de filas (concepto `slate-600` a la izquierda, importe semibold a la derecha, línea `line` entre filas; `<dl>` o lista con la semántica actual — **sustituye a la tabla actual** y no tiene scroll horizontal);
   - **avisos del escenario** (si existen hoy) como `Alert` pequeño `warn` bajo el desglose;
   - **acción**: «Elegir este escenario» (secundario `blue-800`, ancho completo, ≥ 44 px) o, en el elegido, el estado actual de «Elegido» + enlace **«Quitar elección»** centrado. Si hoy «Elegido» es un botón con `aria-pressed`, se conserva con ese estilo (borde `ok`, `check`); si hoy no lo es, **no se duplica** el texto: solo la píldora y «Quitar elección».
   - La tarjeta del escenario elegido lleva borde de 2 px `blue-800`.
   - Escenario no disponible: el estado y texto actuales, con la tarjeta atenuada pero legible (contraste AA), sin botón de elegir si hoy no existe.
5. **«Empresas cercanas»** (tarjeta blanca de ancho completo): a la izquierda `route.svg` (`DecorativeImage`, `alt=""`, ≈ 150 px), el texto actual (título + descripción) y a la derecha el botón actual para mostrar el mapa (`pin`, secundario). Al activarse, **el iframe actual** aparece bajo la tarjeta o dentro de ella como hoy (ancho completo, alto actual, `title` actual, `loading="lazy"`); no se cambia la CSP ni el origen del iframe.

## 4. Estados

- **Cargando**: texto actual en `LiveStatus`, sin skeletons nuevos.
- **Primera vez / sin datos guardados**: formulario con campos vacíos y los textos actuales; el resultado no se muestra.
- **Faltan origen o destino** (spec 13): estado vacío actual con enlace a «Datos de la mudanza», con `empty-state.webp` (`DecorativeImage`, `alt=""`); no se calcula.
- **`NO_INVENTORY`**: `Alert` con el texto actual y su enlace a Habitaciones; los campos siguen visibles.
- **`429` con cuenta atrás**: `Alert` `warn` con el texto y la cuenta atrás actuales (anunciada de forma discreta como hoy); el botón de calcular deshabilitado mientras dure.
- **Calculado**: el aviso anunciado de hoy en `LiveStatus`; el resultado aparece sin saltos grandes de maquetación.
- **Error por código**: `Alert` + «Reintentar» actuales con tokens nuevos.
- **Borrado de datos**: confirmación actual; tras borrar, el estado de «primera vez».
- **Errores de validación** del formulario: por campo (`danger` + icono `alert`, no solo color), con el foco al primer error como hoy.

## 5. Tablet y móvil

- **768–1023 px**: una columna principal; la columna derecha (si existe) debajo del formulario; escenarios en 2 columnas (el tercero ocupa la fila siguiente a ancho completo o 2+1, sin huecos extraños); mapa a ancho completo.
- **< 640 px (360/390)**: una columna.
  - Origen/destino **apilados**, con la flecha girada 90° (`rotate-90`) o sustituida por `chevron-down` entre ambos.
  - Ayudantes y Distancia apilados; los botones de calcular y «Borrar datos» a ancho completo, uno bajo otro (≥ 44 px).
  - Escenarios en una columna **en el mismo orden**; el rango de importe a 24 px; desglose sin scroll horizontal; botón de elegir a ancho completo.
  - «Empresas cercanas»: ilustración reducida (≈ 96 px) o sobre el texto; botón a ancho completo; el iframe del mapa al ancho de la pantalla.
  - Margen inferior para la navegación inferior y el lanzador del asistente (nada tapado a 360 px ni con zoom 200 %).
- **No hay imagen objetivo de móvil**: seguir estas reglas y adjuntar capturas a 360 y 768.

## 6. Accesibilidad y seguridad

- Un único `<h1>`; `<h2>` por tarjeta y «Escenarios»; `<h3>` por escenario; listas de escenarios (`<ul>`) y desgloses con semántica de lista de definición o tabla **solo si hoy es tabla y no hay alternativa** (en ese caso `table-fixed`, sin scroll horizontal a 360 px).
- Estado «Elegido» siempre con texto; importes con `tabular-nums` y lectura natural («de X a Y euros» si hoy existe `aria-label`; se conserva).
- Iconos `aria-hidden`; flecha entre origen y destino decorativa; contraste AA por el test de tokens de 14b-bis; foco visible `blue-900`.
- Datos de municipio y nombres renderizados **solo como texto**; el iframe del mapa conserva su `title`, `src` y `sandbox`/`referrerpolicy` actuales; sin `<img>` derivadas de datos de usuario.

## 7. Tests

- Los tests existentes **siguen verdes**. Solo se adaptan (con justificación en el commit) las aserciones que fijan la **estructura antigua** (tablas del resultado → filas); **nunca** se relajan las de nombres accesibles, cálculo, estados de error/`429`, elección de escenario, `safeNext` ni peticiones. Las tablas se migran a consultas por rol/texto con las mismas cifras.
- **Vitest**: tarjeta de origen/destino de solo lectura con «Editar datos»; formulario (campos, unidades, errores, botones); escenario elegido vs no elegido (píldora, borde, «Quitar elección», sin duplicar «Elegido»); desglose sin tabla (mismas cifras); avisos por escenario; escenario no disponible; bloque de mapa (botón → iframe con los atributos actuales); estados primera vez, faltan datos, `NO_INVENTORY`, `429` con cuenta atrás, error, cargando; omisión de la tarjeta lateral sin texto actual.
- **axe** (Vitest + Playwright) a 360/768/1280, con resultado, elegido, `NO_INVENTORY`, `429`, falta de datos y mapa abierto.
- **E2E**: calcular con datos guardados; elegir y quitar escenario (persistencia al recargar); «Editar datos» y volver con `?next=`; borrar datos con confirmación; mostrar el mapa; sin scroll horizontal a 360; **conteo de peticiones igual al actual**.
- **CSP**: `make pro`, consola sin violaciones (iframe del mapa incluido); imágenes desde `'self'`.
- **Comparación visual manual** a 1920 y 1280 contra la imagen y capturas a 768 y 360.
- Cobertura ≥ 80 %. El fallo conocido `assistant.spec.ts:72` no es de esta fase.

## 8. Plan de commits (rama `feat/spec-14j-presupuesto`)

1. `docs: añade spec 14j` + resumen del análisis (diferencias con la imagen, tests afectados, peticiones medidas).
2. `feat(budget): cabecera, aviso, origen/destino y formulario en tarjetas`.
3. `feat(budget): escenarios en tarjetas con desglose y elección`.
4. `feat(budget): empresas cercanas, estados y composición móvil/tablet`.
5. `test: axe, e2e y CSP de Presupuesto` + `docs/pruebas-manuales.md`.

## 9. Pruebas manuales a documentar

- 1920, 1280, 768, 390 y 360: sin scroll horizontal; zoom 200 %.
- Mudanza sin datos de origen/destino (vacío con enlace), sin inventario (`NO_INVENTORY`), primera vez, con resultado, con escenario elegido y sin él, con escenario no disponible, con aviso de tarifa sintética (dev).
- Calcular, editar ayudantes/distancia, borrar datos (confirmar/cancelar), `429` con cuenta atrás, error de red.
- Elegir, cambiar y quitar escenario; recargar y comprobar persistencia; comprobar Inicio y Planificador (efecto del modo elegido).
- Mostrar el mapa (carga, error, bloqueo del iframe); teclado, lector de pantalla (importes, «Elegido», cuenta atrás) y alto contraste.

## 10. Criterios de aceptación

- [ ] La pantalla coincide con la imagen objetivo en composición, ancho fluido, tarjetas de origen/destino y formulario, escenarios con desglose y elección, y bloque de empresas cercanas.
- [ ] Todo el comportamiento, los textos existentes y los nombres accesibles se conservan; solo el texto nuevo permitido en §2; omisiones anotadas.
- [ ] Móvil y tablet sin scroll horizontal (el desglose ya no es una tabla con scroll) y sin elementos tapados.
- [ ] Importes y cálculo idénticos a los actuales; peticiones iguales.
- [ ] Tests existentes en verde (migradas las aserciones de estructura); axe y e2e nuevos en verde; cobertura ≥ 80 %.
- [ ] Sin dependencias nuevas, sin `style=""`, sin `data:`, sin hex nuevos; CSP limpia en `make pro`; `docs/pruebas-manuales.md` actualizado.

## 11. Fuera de alcance / recomendaciones

- Unificar el nombre de la pantalla («Presupuesto» frente a «Presupuesto orientativo», A3 del análisis) es un cambio de texto: decidir aparte.
- Una comparativa visual de escenarios (barras o ranking), exportar el presupuesto o recordar el resultado serían funcionalidades nuevas.
- Mostrar el escenario elegido en Inicio ya está cubierto por la spec 13 (§7.5); su aspecto es de 14e.
- Revisar la tarifa en producción («No determinado» en el análisis) antes de publicar; el aviso de tarifa orientativa debe seguir visible.
- Diálogo de borrado de datos y mapa a pantalla completa en móvil: 14l.
