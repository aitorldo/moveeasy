# Spec 14d + 14e — Shell de la app, Inicio y Mis mudanzas

> Fases del rediseño visual (marco: `14-rediseno-visual.md`). **Requiere 14a, 14b y 14b-bis mergeadas.** Dos fases, **dos ramas y dos PR**: `feat/spec-14d-shell` (parte A) y, sobre ella, `feat/spec-14e-inicio` (parte B). Aplican las reglas comunes del marco. Referencia visual: **maqueta «muestra v3» de Inicio (web y móvil)** y el mockup objetivo del autor, ambos adjuntos como imágenes. La maqueta fija composición, jerarquía y estilo; **no** fija textos ni lógica (ver §3).

## 0. Análisis previo obligatorio (antes de tocar código)

1. Leer `CLAUDE.md`, `frontend/AGENTS.md` y las specs `14`, `14a`, `14b`, `14b-bis`.
2. Leer `AppShell` (y su variante inmersiva de `/login`), la cabecera, el selector de mudanza, el stepper actual, `MoveFlowProvider`/`deriveStepStates`, el botón del asistente, la navegación móvil existente, `features/home` (Inicio) y `/moves`.
3. Inventariar **cómo se llega hoy a cada paso y a Cuenta/Cerrar sesión en móvil y en escritorio**, en especial el paso 1 (Datos de la mudanza), y cómo se cambia de mudanza. La nueva navegación no puede dejar nada inalcanzable.
4. Inventariar los datos reales de Inicio: peticiones que hace hoy (son 5, en paralelo), qué significa exactamente «objetos por revisar», si existe el desglose de cajas por tamaño, qué muestra hoy el presupuesto, el texto actual de la fecha/días restantes y del aviso «pasos no bloqueantes». **Medir el nº de peticiones al cargar Inicio y al navegar Inicio → paso → Inicio** (límite de la API: 20/min).
5. Localizar los tests de cabecera, `app-shell`, selector, stepper, Inicio y `/moves` (Vitest y Playwright), con los roles/textos que consultan. Nota de 14b-bis: los tests de cabecera exigen que no haya `<img>` en ella (símbolo = fondo CSS `BrandMark`); y existe la comprobación de que un nombre de mudanza con HTML no crea `<img>` en la cabecera.
6. Comprobar CSP, `img-src 'self'`, y que `hero-move.webp`, `next-action.webp` y `robot.webp` están en `public/images/`.
7. Resumir hallazgos. Si hay una contradicción real con esta spec (p. ej. los estados de pasos no se pueden obtener sin superar el límite de peticiones), **parar y preguntar**.

## 1. Alcance

Dentro:
- **A (14d)**: shell autenticado: barra lateral (escritorio), cabecera y navegación inferior (móvil/tablet), selector de mudanza, chip de cuenta, lanzador del asistente (solo el botón), estados de los 5 pasos en la navegación.
- **B (14e)**: página Inicio y `/moves`.

Fuera: contenido de los pasos 1–5 (14f–14j), panel/modales del asistente y estados vacíos/errores globales (14k), `/login` y `/register` (variante inmersiva: **no se toca**), modo oscuro, funcionalidades nuevas.

**Se conservan**: rutas, contratos de API, textos accesibles de enlaces/botones/landmarks existentes, orden lógico de foco, el flujo de cambio de mudanza y de cierre de sesión, el skip link, el `<main>` único.

## 2. Parte A — Shell (14d)

### 2.1 Escritorio (≥ 1024 px)
- **Barra lateral fija** (ancho ≈ 248 px, fondo `blue-950`, texto blanco / `blue-300`, foco en blanco con `data-surface="dark"` ya existente). `<nav aria-label="Principal">` con, de arriba abajo:
  1. `BrandLogo` variante `on-dark` (logo completo, ≥ 140 px de ancho) enlazando a Inicio, con el nombre accesible que hoy tiene la marca.
  2. «Inicio» y «Mis mudanzas» (iconos `home`, `list`).
  3. Bloque «Mudanza activa»: el **selector de mudanza actual**, restilizado (nombre + fecha + chevron; misma interacción y semántica de hoy), y debajo los **5 pasos** con su estado (§2.3). Si no hay mudanza activa, el bloque no se muestra.
  4. Al fondo: «Cuenta» y «Cerrar sesión» (iconos `user`, `logout`), con el comportamiento actual.
- **Zona de contenido** a la derecha: `<header>` ligero con el chip de cuenta a la derecha (inicial en círculo + correo + chevron, enlazando a `/account`; nombre accesible = el actual del enlace de cuenta) y el `<h1>` de cada página dentro de `<main>`. Sin campana, sin nombre ni foto de perfil, sin saludo (no existen en la app).
- El asistente: lanzador flotante abajo a la derecha (§2.4).

### 2.2 Móvil y tablet (< 1024 px)
- **Cabecera** (alto ≈ 64 px, fondo blanco, borde `line`): símbolo de marca (`BrandMark`, fondo CSS, sin `<img>`), **selector de mudanza** compacto en el centro (≥ 44 px) y avatar de cuenta (inicial) a la derecha. Si la cabecera actual tiene un botón de menú que da acceso a algo no cubierto abajo (Mis mudanzas, Cerrar sesión, paso 1…), **se conserva** dentro del selector o del avatar; decidirlo tras el análisis §0.3 sin dejar nada inalcanzable.
- **Navegación inferior** fija (alto ≈ 68 px, `<nav aria-label="Secciones">`): Inicio · Habitaciones · Cajas · Presupuesto · Planificador (iconos `home`, `door`, `box`, `euro`, `checklist`, etiqueta visible, objetivo ≥ 44 px, `aria-current="page"` en la activa, píldora `brand-soft` tras el icono activo). El **paso 1 «Datos de la mudanza»** es accesible desde la lista de pasos de Inicio y desde el selector/menú (decisión de diseño: 5 pestañas, no 6). Respetar `safe-area-inset-bottom`.
- Solo uno de los dos navs (lateral / inferior) está en el árbol de accesibilidad a cada ancho (`hidden`/`display:none` con clases, no solo opacidad).
- El contenido deja margen inferior suficiente para la navegación y el lanzador del asistente (nada tapado a 360 px ni con zoom 200 %).

### 2.3 Estados de los 5 pasos
- Estados **Completado / En curso / Pendiente**, derivados con **la lógica existente** (`deriveStepStates`), no con reglas nuevas. «En curso» = paso actual recomendado, igual que hoy.
- Representación: círculo con número (Pendiente: borde), punto azul (En curso, `blue-800`), círculo `ok` con icono `check` (Completado). **No depender solo del color**: el estado se anuncia también como texto (visible en Inicio, `sr-only` o `aria-label` en la barra) y la actual lleva `aria-current="page"` si es la ruta abierta.
- **Carga de datos**: `MoveFlowProvider` se monta a nivel de shell **una sola vez por mudanza activa** y su caché la comparten barra lateral, stepper de los pasos e Inicio. Sin polling; refrescar solo tras mutaciones que ya invalidan hoy. **Máximo 10 peticiones al cargar Inicio** y ninguna adicional al volver a él con datos en caché.
- **Degradación**: si los estados fallan (error o 429), la navegación sigue funcionando **sin insignias de estado**, con un `LiveStatus` discreto; nunca bloquea ni deja la barra vacía.

### 2.4 Lanzador del asistente
- Se mantiene el **botón flotante global** (misma acción, mismo nombre accesible). Estilo: píldora blanca con borde `line` y sombra, avatar circular con `robot.webp` (≤ 56 px, sobre fondo blanco con `mix-blend-multiply`) y, en escritorio, la etiqueta actual del botón; en móvil, botón circular de 56 px **por encima de la navegación inferior**.
- El panel, el chat y los modales **no se tocan** (14k).

### 2.5 Estilo
- Tokens de 14a/14b-bis; sin hex nuevos. Radio de ítems 12 px, tarjetas 16–18 px. Ítem activo: fondo `blue-800`, texto blanco (≥ 4,5:1). Hover: `white/10`. Texto secundario sobre navy: `blue-300`.
- Los restantes `amber-/green-/red-` **de los componentes del shell** pasan a `warn/ok/danger`; el barrido global es de 14k.

## 3. Parte B — Inicio y Mis mudanzas (14e)

### 3.1 Reglas sobre textos y datos
- **Los textos de la maqueta son indicativos.** Donde ya existe un texto equivalente (título, fecha y días restantes, aviso de pasos no bloqueantes, cuota, «Otras mudanzas»…) **se conserva el actual**. Solo se aceptan como textos nuevos estas etiquetas estáticas, sin lógica: títulos de sección «Tu mudanza en 5 pasos» y «Resumen de la mudanza», y los literales de §3.3. Cualquier otro texto nuevo → no se implementa; se anota.
- **No se implementa** nada que la app no tiene: campana, nombre/foto de perfil, saludo, «Ver todos los pasos», «Gestionar fotos», «se guarda automáticamente», **textos de ayuda por paso**, tarjeta de asistente en Inicio (el asistente es el lanzador flotante). Si el análisis §0.4 muestra que un dato de la maqueta no existe (p. ej. desglose de cajas por tamaño), la línea correspondiente **se omite**.
- Sin peticiones nuevas más allá de §2.3.

### 3.2 Composición (escritorio ≥ 1024 px)
Columna principal + columna derecha (≈ 280–320 px), en este orden:
1. **Hero «Mudanza activa»**: tarjeta de ancho completo (radio 22–24 px, fondo `brand-soft` con borde), píldora «Mudanza activa», nombre de la mudanza como `<h2>`, fecha y días restantes con iconos `calendar`/`clock`, botón primario «Continuar: {paso}» (acción y texto actuales) y el texto orientativo actual de «pasos no bloqueantes» si existe. Ilustración `hero-move.webp` (`DecorativeImage`, sin `mix-blend`) a la derecha con degradado de máscara hacia el texto. Sin imagen detrás del texto sin garantía de contraste.
2. **«Tu mudanza en 5 pasos»**: 5 tarjetas enlazadas a cada paso (icono en círculo, número + nombre, estado en texto). La del paso en curso con borde `blue-800` y fondo `brand-soft`.
3. **«Resumen de la mudanza»**: 4 tarjetas con los datos actuales — volumen total, objetos por revisar (con enlace «Ver objetos» a la pantalla donde hoy se revisan), cajas estimadas, presupuesto (valor actual o píldora «Pendiente» con su texto actual si no hay).
4. **«Siguiente acción recomendada»** (ver §3.3).
5. **Columna derecha**: tarjeta de **cuota de análisis** (icono `camera`, píldora, barra y texto actuales) y tarjeta **«Otras mudanzas»** (lista actual de otras mudanzas con enlace).

### 3.3 «Siguiente acción recomendada» (sin heurística nueva)
- **Una sola** acción recomendada: la del hero («Continuar: {paso}»). La tarjeta inferior **solo aparece si «objetos por revisar» > 0** y propone ir a revisarlos (enlace a la ruta existente), con la ilustración `next-action.webp` (circular, 132 px, decorativa), el contador real, la barra de «Progreso del planificador» (el **% del checklist actual**, con semántica `progress`/texto accesible, la barra visual `aria-hidden`) y un recuadro «¿Por qué es importante?» con **un texto estático corto**. Si el análisis muestra que «por revisar» significa otra cosa, adaptar el texto a su significado real y **avisar**.
- Si «objetos por revisar» = 0, la tarjeta no se renderiza (no se inventa otra recomendación).

### 3.4 Móvil (< 1024 px)
Una columna, en este orden: hero compacto (botón a ancho completo, ilustración como banda inferior), «Tu mudanza en 5 pasos» como **lista vertical de filas** (≥ 56 px; paso en curso resaltado), resumen en rejilla 2 × 2, siguiente acción (ilustración reducida; el recuadro «¿Por qué…» debajo), cuota, otras mudanzas. Sin scroll horizontal a 360 px; con la navegación inferior y el lanzador sin tapar contenido.

### 3.5 `/moves` (Mis mudanzas)
- Mismo lenguaje: título, botón «Nueva mudanza» primario (icono `plus`) con el texto y la acción actuales, lista de mudanzas como tarjetas (nombre, fecha, marca de la activa con píldora, enlace al detalle como hoy).
- **Estado vacío**: `empty-state.webp` (`DecorativeImage`) + el texto y la acción actuales.
- Sin acciones nuevas (renombrar, duplicar…).

### 3.6 Estados
- Cargando / error / vacío: `LiveStatus`/`Alert` existentes con los tokens nuevos, sin skeletons ni animaciones nuevas.
- Sin mudanza activa: se conserva el **tutorial actual** de Inicio, restilizado.
- Si faltan datos de algún bloque del resumen (p. ej. una petición falla), ese bloque muestra su estado de error local y **no rompe el resto**.

## 4. Accesibilidad
- Un único `<main>` y un único `<h1>` por página; landmarks: `nav` principal (o inferior, nunca ambos visibles), `header`, `main`; nombres de `nav` distintos.
- Estados de pasos, cuota y progreso anunciados por texto; barras decorativas `aria-hidden`.
- Foco visible en todo (blanco sobre navy); objetivos ≥ 44 px; `prefers-reduced-motion` respetado; orden de tabulación = orden visual; skip link intacto.
- Contraste AA verificado por el test de tokens de 14b-bis; texto sobre `hero-move.webp` nunca encima de la imagen.

## 5. Tests
- **Los tests existentes** de cabecera, shell, selector, stepper, Inicio y `/moves` siguen verdes. Solo se adaptan (con justificación en el commit) las aserciones que fijan la **estructura antigua** (p. ej. posición de la cabecera); **nunca** se relajan las de nombres accesibles, redirecciones, seguridad (nombre con HTML → sin `<img>` en cabecera) ni límites de peticiones.
- **Vitest**: barra lateral y navegación inferior (items, `aria-current`, un solo nav expuesto por ancho vía clases), estados de pasos (completado/en curso/pendiente, degradación sin insignias), tarjeta «siguiente acción» (con y sin objetos por revisar), omisión de líneas sin datos, `/moves` con y sin mudanzas.
- **axe** (Vitest + Playwright) en `/`, `/moves` y una ruta de paso a 360/768/1280, sin violaciones.
- **E2E**: navegar por los 5 pasos desde la barra lateral y desde la inferior (360), cambiar de mudanza desde el selector, cerrar sesión, llegar al paso 1 en móvil, Inicio con estados en 429 simulado (sigue usable), **conteo de peticiones** al cargar Inicio (≤ 10) y al volver con caché (0 nuevas de estados), sin scroll horizontal a 360 px.
- **CSP**: `make pro`, consola sin violaciones; imágenes desde `'self'`.
- Cobertura ≥ 80 %. El fallo conocido `assistant.spec.ts:72` no es de esta fase.

## 6. Planes de commits

**14d** (`feat/spec-14d-shell`): 
1. `docs: añade spec 14d-14e` + resumen del análisis (alcance móvil, peticiones medidas, tests afectados).
2. `feat(shell): barra lateral de escritorio con marca, selector y pasos`.
3. `feat(shell): cabecera móvil y navegación inferior`.
4. `feat(shell): estados de pasos con MoveFlowProvider a nivel de shell (caché y degradación)`.
5. `feat(assistant): lanzador flotante restilizado`.
6. `test: axe, e2e de navegación, conteo de peticiones y CSP` + `docs/pruebas-manuales.md`.

**14e** (`feat/spec-14e-inicio`, sobre 14d):
1. `feat(home): hero, pasos y resumen`.
2. `feat(home): siguiente acción, cuota y otras mudanzas (escritorio)`.
3. `feat(home): composición móvil`.
4. `feat(moves): lista y estado vacío`.
5. `test: axe, e2e y CSP de Inicio y /moves` + `docs/pruebas-manuales.md`.

## 7. Pruebas manuales a documentar
- Escritorio 1280/1920 y móvil 360/390, tablet 768: navegar los 5 pasos, cambiar de mudanza, cuenta y cerrar sesión, llegar al paso 1 en móvil.
- Inicio con mudanza nueva (todo pendiente), a medias, completada, sin mudanza (tutorial) y con una mudanza sin fecha.
- Teclado (foco visible, orden, skip link), lector de pantalla (estados y cuota), zoom 200 %, alto contraste, red lenta (imágenes decorativas no bloquean).
- Simular límite de peticiones (429): navegación y Inicio siguen utilizables.

## 8. Criterios de aceptación
- [ ] Shell nuevo (lateral en escritorio, cabecera + inferior en móvil) sin dejar ninguna ruta o acción inalcanzable.
- [ ] Estados de pasos con la lógica existente, caché compartida, ≤ 10 peticiones al cargar Inicio y degradación correcta.
- [ ] Inicio y `/moves` con la composición de la maqueta v3 **sin funcionalidad ni textos no aprobados** (§3.1).
- [ ] Asistente: mismo botón y nombre accesible; panel intacto.
- [ ] Tests existentes en verde (solo adaptados los de estructura antigua, justificado); axe y e2e nuevos en verde; cobertura ≥ 80 %.
- [ ] Sin dependencias nuevas, sin `style=""`, sin `data:`, sin hex nuevos; CSP limpia en `make pro`; `docs/pruebas-manuales.md` actualizado.

## 9. Fuera de alcance / recomendaciones
- Decidir en 14k qué hacer con 👍/👎, `●` de «propuesta sin guardar» y el barrido global `amber/green/red`.
- Saludo con nombre, avatar con foto, notificaciones y desglose de cajas por tamaño: serían funcionalidades nuevas (spec aparte).
- Si el desglose de cajas por tamaño existiera en la API, mostrarlo es solo presentación.
- Actualizar la spec 12 (aún habla de 4 pasos) y añadir `/moves/[id]/details` a `field_help.json`.
