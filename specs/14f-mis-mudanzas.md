# Spec 14f — Mis mudanzas (`/moves`)

> Fase del rediseño visual (marco: `14-rediseno-visual.md`). **Requiere 14a, 14b, 14b-bis, 14d y 14e mergeadas** (shell, Inicio y ancho fluido ya implementados). Rama: `feat/spec-14f-mis-mudanzas` desde `main`. Aplican las reglas comunes del marco. **Referencia visual: `14f-mis-mudanzas-objetivo.png`** (adjunta, 1920 px). Fija composición, jerarquía y estilo; **no** fija textos ni lógica (ver §2).
>
> **Esta spec sustituye a `14d-14e` §3.5** (`/moves`), que se implementó de forma parcial. No toca el shell, Inicio ni ninguna otra pantalla.

## 0. Análisis previo obligatorio (antes de tocar código)

1. Leer `CLAUDE.md`, `frontend/AGENTS.md` y las specs `14`, `14a`, `14b`, `14b-bis`, `14d-14e`.
2. Leer `features/moves/moves-page.tsx` y sus componentes (formulario, lista, renombrar, borrar, estados), y cómo `AppShell`/Inicio resuelven hoy el **contenedor de ancho fluido** (mismo padding y ausencia de `max-width`; **reutilizar**, no duplicar).
3. Inventariar el comportamiento **actual**: texto del subtítulo (si existe), del botón de crear, de «Renombrar»/«Borrar», del texto de fecha ausente, de la píldora de activa, de los estados (cargando, error + «Reintentar», vacío), cómo se renombra (inline o diálogo), el diálogo de borrado, el aviso del **límite de 5 mudanzas** y qué hace al alcanzarlo, y qué es hoy un enlace (¿el nombre enlaza a `/moves/{id}`?).
4. Localizar los tests de `/moves` (Vitest y Playwright) y los **roles/nombres accesibles que consultan** (enlace por nombre de mudanza, botones «Renombrar {nombre}»/«Borrar {nombre}», etc.).
5. Comprobar que están en `public/images/`: `renders/boxes-pile.webp` y `empty-state.webp`, y en `icons.tsx`: `house-pin`, `calendar`, `plus`, `arrow-right`, `pencil`, `trash`. Si falta algo, **parar y preguntar**.
6. Comparar la pantalla actual con la imagen objetivo y listar las diferencias (icono de cada mudanza, ancho, acciones, tarjeta «Nueva mudanza», pill…).
7. Resumir hallazgos. Si hay una contradicción real con esta spec (p. ej. «Abrir» colisiona con un test que no se puede mantener), **parar y preguntar**.

## 1. Alcance

Dentro: presentación de `/moves` en escritorio, tablet y móvil: tarjeta «Nueva mudanza», lista de mudanzas, estados y ancho fluido.

Fuera: shell, Inicio y pasos 1–5; renombrar/borrar con lógica nueva; duplicar, ordenar, buscar o archivar; cambios de API, rutas o contratos; modo oscuro.

**Se conserva todo el comportamiento**: crear (`POST /moves`, tras crear → `/moves/{nuevo}/rooms`), renombrar (`PATCH`, solo nombre), borrar con confirmación (`DELETE`), límite de 5, mensajes de error, foco tras acciones y las peticiones actuales (**sin peticiones nuevas**).

## 2. Reglas sobre textos y datos

- **Los textos de la imagen son indicativos.** Donde ya existe un texto equivalente (subtítulo, botón de crear, «Renombrar», «Borrar», aviso del límite, mensajes de estado) **se conserva el actual**.
- Textos nuevos aceptados, estáticos y sin lógica: los títulos de sección **«Nueva mudanza»** y **«Tus mudanzas»**, la etiqueta visible **«Abrir»** (§4.3) y **«Sin fecha»** si hoy no hay texto para una mudanza sin fecha. Cualquier otro texto nuevo → no se implementa; se anota.
- No se añade nada que la app no tenga: contadores («3 de 5»), ordenación, progreso por mudanza, menú de tres puntos.

## 3. Composición (escritorio ≥ 1024 px)

Contenedor **fluido**, mismo padding horizontal que Inicio, **sin `max-width`**. De arriba abajo:

1. **Cabecera de página**: `<h1>` «Mis mudanzas» (único de la página) y, si existe hoy, el subtítulo actual en `slate-600`.
2. **Tarjeta «Nueva mudanza»** (ancho completo, radio 16–18 px, fondo `brand-soft` con borde `line`/`blue-300` suave):
   - Izquierda: `boxes-pile.webp` con `DecorativeImage` (`alt=""`, ≈ 130 px de ancho, `mix-blend-multiply` porque el render va sobre fondo claro; no tapa texto).
   - Derecha: `<h2>` «Nueva mudanza» y una **fila** con: campo **Nombre** (crece, ≈ 2/3), campo **Fecha (opcional)** (≈ 1/3, con icono `calendar` decorativo a la izquierda sin romper el selector de fecha nativo) y botón primario **«Crear»** con icono `plus` (texto actual del botón; alto ≥ 44 px), alineados por la base. Las etiquetas siguen asociadas con `label`/`htmlFor`.
3. **«Tus mudanzas»**: `<h2>` y una lista (`<ul>`) de tarjetas de ancho completo (blanco, borde `line`, radio 16 px, padding ≈ 18 × 22 px, separación 12 px). Cada fila, de izquierda a derecha:
   - **Icono**: círculo de 48 px `brand-soft` con `house-pin` (`blue-800`, `aria-hidden`). *(Es la diferencia principal con el estado actual.)*
   - **Texto**: nombre (semibold, 17 px, `blue-950`; usar un nivel de encabezado coherente o texto en la lista; no añadir más `<h1>`), a su derecha la píldora **«Activa»** (tokens `ok`) solo en la mudanza activa, y debajo `calendar` + fecha (`slate-600`, 13,5 px) o «Sin fecha».
   - **Acciones** (alineadas a la derecha, ≥ 44 px de alto, separación 10–12 px): **«Abrir»** primario con `arrow-right`; **«Renombrar»** secundario (borde `line`, texto `blue-950`, icono `pencil`); **«Borrar»** secundario peligro (borde y texto `danger`, icono `trash`).
4. Sin scroll interno; el resto de la altura queda en blanco (lienzo `slate-50`). El lanzador del asistente y el shell no se tocan.

## 4. Detalle de comportamiento y accesibilidad

### 4.1 Formulario
- Mismos campos, validaciones, mensajes y `aria-describedby` actuales. Estado «creando…» y errores en `Alert` existente con tokens nuevos.
- Al alcanzar el límite de 5: se mantiene el comportamiento actual (aviso/botón deshabilitado), restilizado, sin texto nuevo.

### 4.2 Icono
- `Icon` de `components/ui/icons.tsx`, decorativo (`aria-hidden`). Prohibido usar `<img>` con SVG nuevos.

### 4.3 «Abrir»
- Es un **enlace** (`<a>`/`Link`) a la misma ruta que hoy abre la mudanza. Nombre accesible: **«Abrir {nombre}»** (`aria-label`), para que varias filas no sean indistinguibles.
- Si hoy el **nombre ya es un enlace**, se conserva tal cual (mismo nombre accesible y destino) y «Abrir» es un segundo acceso al mismo destino. Si esto rompe un test existente (p. ej. `getByRole('link', { name: … })` ambiguo) **no se relaja el test**: parar y preguntar.

### 4.4 Renombrar y borrar
- Misma interacción, mismos nombres accesibles actuales (incluido el nombre de la mudanza si hoy lo llevan), mismo diálogo de confirmación, mismo foco al abrir/cerrar. Solo cambian aspecto e icono. El diálogo de borrado no se rediseña aquí (14l).
- Nombres con HTML o muy largos: se renderizan como texto, **truncados con `truncate`** o con salto de línea sin romper la fila (probar con 80 caracteres y con `<img src=x onerror=…>`: sin `<img>` creado).

### 4.5 Píldora y color
- «Activa» no depende solo del color: es texto. Contrastes AA verificados por el test de tokens de 14b-bis.

## 5. Tablet y móvil

- **768–1023 px**: misma composición; si el formulario no cabe en una fila, Nombre ocupa una fila y Fecha + botón la siguiente. Las acciones de cada mudanza siguen a la derecha mientras quepan; si no, pasan debajo del texto.
- **< 640 px (360/390)**: una columna.
  - Tarjeta «Nueva mudanza»: la imagen **se oculta** (o banda decorativa de ≤ 72 px de alto arriba, a elegir tras el análisis sin empujar el formulario fuera de pantalla); campos y botón **a ancho completo**, uno bajo otro.
  - Cada mudanza: fila superior con icono + nombre (+ «Activa») + fecha; debajo las tres acciones **en una fila** a partes iguales (≥ 44 px), con icono y texto, o «Abrir» a ancho completo y «Renombrar»/«Borrar» debajo en dos columnas si no caben. Sin scroll horizontal a 360 px ni con zoom 200 %.
  - Margen inferior para la navegación inferior y el lanzador del asistente (nada tapado).
- **No hay imagen objetivo de móvil**: seguir estas reglas y adjuntar capturas a 360 y 768 en el resumen para revisión.

## 6. Estados

- **Cargando**: texto actual («Cargando tus mudanzas…») en `LiveStatus`, sin skeletons ni animaciones nuevas.
- **Error**: `Alert` + «Reintentar» actuales, con tokens nuevos.
- **Vacío** (sin mudanzas): `empty-state.webp` (`DecorativeImage`, `alt=""`) + el texto actual; **el formulario de «Nueva mudanza» sigue visible** arriba.
- **429**: mensaje actual; la página sigue utilizable.
- **Sin fecha**: «Sin fecha» (texto estático aprobado) con el mismo icono `calendar`.

## 7. Tests

- Los tests existentes de `/moves` **siguen verdes**. Solo se adaptan (con justificación en el commit) las aserciones que fijan la **estructura antigua**; **nunca** se relajan las de nombres accesibles, redirecciones, seguridad ni límites.
- **Vitest**: fila con icono `aria-hidden`; píldora «Activa» solo en la activa; fecha y «Sin fecha»; «Abrir» con nombre accesible `Abrir {nombre}` y destino correcto; «Renombrar»/«Borrar» conservan nombres y diálogo; estados cargando/error/vacío/límite; nombre con HTML sin `<img>`; nombre largo sin romper la fila.
- **axe** (Vitest + Playwright) en `/moves` a 360/768/1280, con 0, 1 y 5 mudanzas, sin violaciones.
- **E2E**: crear mudanza → aterriza en Habitaciones; renombrar; borrar con confirmación; «Abrir» navega a la mudanza; sin scroll horizontal a 360 px; conteo de peticiones sin variación respecto a hoy.
- **CSP**: `make pro`, consola sin violaciones; imágenes desde `'self'`.
- **Comparación visual manual** a 1920 y 1280 contra `14f-mis-mudanzas-objetivo.png` (ancho, alineaciones, icono, botones, píldora) y capturas a 768 y 360.
- Cobertura ≥ 80 %. El fallo conocido `assistant.spec.ts:72` no es de esta fase.

## 8. Plan de commits (rama `feat/spec-14f-mis-mudanzas`)

1. `docs: añade spec 14f` + resumen del análisis (diferencias con la imagen, tests afectados).
2. `feat(moves): tarjeta Nueva mudanza con ancho fluido`.
3. `feat(moves): lista de mudanzas con icono, píldora y acciones`.
4. `feat(moves): estados, límite y composición móvil/tablet`.
5. `test: axe, e2e y CSP de /moves` + `docs/pruebas-manuales.md`.

## 9. Pruebas manuales a documentar

- 1920, 1280, 768, 390 y 360: formulario, lista, acciones, sin scroll horizontal; zoom 200 %.
- Con 0, 1, 3 y 5 mudanzas; con una sin fecha; nombre de 80 caracteres; nombre con HTML.
- Crear, renombrar, borrar (confirmar y cancelar), alcanzar el límite de 5, abrir.
- Teclado (orden, foco visible, foco tras cerrar diálogos), lector de pantalla (nombres de acciones por mudanza), alto contraste.
- Simular 429 y error de red.

## 10. Criterios de aceptación

- [ ] `/moves` coincide con la imagen objetivo en composición, ancho fluido, icono por mudanza, píldora y acciones.
- [ ] Todo el comportamiento, textos existentes, nombres accesibles y peticiones conservados; solo los textos nuevos aprobados en §2.
- [ ] Móvil y tablet sin scroll horizontal y sin nada tapado por navegación o asistente.
- [ ] Tests existentes en verde; axe y e2e nuevos en verde; cobertura ≥ 80 %.
- [ ] Sin dependencias nuevas, sin `style=""`, sin `data:`, sin hex nuevos; CSP limpia en `make pro`; `docs/pruebas-manuales.md` actualizado.

## 11. Renumeración y recomendaciones

- **Renumeración de fases pendientes**: 14f Mis mudanzas (esta) · 14g Datos de la mudanza · 14h Habitaciones y Habitación · 14i Cajas y materiales · 14j Presupuesto · 14k Planificador · 14l asistente, modales, estados y QA global. Donde las specs anteriores digan «14f–14j» (pasos 1–5) o «14k» (barrido `amber/green/red`, 👍/👎, `●`), léase con esta numeración; actualizar esas referencias en `14-rediseno-visual.md` y `14d-14e` con una nota.
- Si se quiere mostrar «mudanzas usadas / máximo (3 de 5)» o el progreso por mudanza, sería funcionalidad nueva (spec aparte).
- Valorar un único componente `MoveRow` reutilizable si «Otras mudanzas» de Inicio pasa a compartir el icono.
