# Spec 14n — Primera vez (estados vacíos guiados e ilustraciones)

> Fase del rediseño visual (marco: `14-rediseno-visual.md`). **Requiere 14a–14m mergeadas** (shell, Inicio, pantallas del flujo, asistente, diálogos y estados globales; el patrón de estado vacío de 14m es la base). Rama: `feat/spec-14n-primera-vez` desde `main`. Aplican las reglas comunes del marco.
>
> **Referencias visuales** (adjuntas, 1920 px): carpeta `flujo-primera-vez/` (también en `flujo-primera-vez.zip` y `flujo-primera-vez-moveeasy.pdf`), 11 pantallas:
> `01-inicio-sin-mudanzas` · `02-inicio-mudanza-nueva` · `03-mis-mudanzas-vacio` · `04-datos-primera-vez` · `05-habitaciones-vacio` · `06-habitacion-sin-objetos` · `07-habitacion-analizar-sin-foto` · `08-cajas-sin-objetos` · `09-presupuesto-sin-datos` · `10-planificador-primera-vez` · `11-asistente-primera-vez`.
> Fijan composición, jerarquía, estilo y **dónde va cada ilustración**; **no** fijan textos ni lógica (ver §2). Los assets están en `moveeasy-assets.zip` (`renders/*.webp`, ya en el repo desde 14b).
>
> Fase **solo visual**. No se toca backend, API, lógica de pasos ni de datos. «Primera vez» **no es un estado nuevo**: son los estados vacíos o pendientes que ya existen, con mejor composición, una ilustración y una acción clara.

## 0. Análisis previo obligatorio (antes de tocar código)

1. Leer `CLAUDE.md`, `frontend/AGENTS.md` y las specs `14`, `14b`, `14d-14e`, `14f`–`14m`, `ux-situacion-actual.md` (§10 estados por pantalla).
2. Para cada una de las 11 pantallas de la carpeta, localizar **cómo se detecta hoy** el estado y qué se muestra: sin mudanzas (`GET /moves` vacío), mudanza recién creada (sin fecha, sin habitaciones), sin habitaciones, habitación sin objetos, plan de cajas sin inventario, presupuesto sin datos de origen/destino, planificador sin checklist (cuestionario), conversación vacía del asistente. Anotar textos, CTAs, destinos y condiciones **actuales**.
3. Comprobar que existe un **componente de estado vacío** reutilizable (14m §4). Si no, usar el patrón de 14m; no crear uno distinto por pantalla.
4. Comprobar cómo se cargan hoy `renders/*.webp` y `DecorativeImage` (`alt=""`, `aria-hidden`, dimensiones, `loading`), el guard de peso de `public/images/` y la regla `mix-blend-multiply` de `moveeasy-assets/README.md`.
5. Verificar qué existe hoy en Inicio sin mudanzas y con mudanza nueva (hero, tarjetas de los 5 pasos, texto «Se activa al crear tu mudanza», «Siguiente acción recomendada»…), y si el Inicio de 14e ya contempla ambos estados.
6. Comparar app y carpeta de imágenes; listar diferencias y omisiones.
7. Resumir hallazgos. Si hay contradicción real con esta spec, **parar y preguntar**.

## 1. Alcance y decisión sobre el «tutorial»

Dentro: las 11 pantallas/estados de la carpeta, en escritorio, tablet y móvil; ilustraciones decorativas; CTAs claros; coherencia de patrón (estado vacío de 14m).

**Decisión de alcance:** el «tutorial» se resuelve como **guía integrada y contextual**: cada estado vacío explica qué hace la pantalla y empuja a la siguiente acción (Inicio → Datos → Habitaciones → Cajas → Presupuesto → Planificador), apoyándose en el stepper, el botón «Continuar: …» y el asistente, que **ya existen**. **No** se crea un recorrido modal paso a paso, ni tooltips, ni «ver una sola vez», ni bandera persistida de «tutorial visto», ni datos de ejemplo: serían funcionalidad nueva. Quedan como **recomendación aparte** (§12).

**Se conserva todo**: rutas, condiciones de cada estado, enlaces y destinos, «Los pasos no se bloquean», textos, nombres accesibles, orden de foco y peticiones.

## 2. Reglas sobre textos

- **Los textos de las imágenes son indicativos.** Donde existe un texto equivalente (títulos, descripciones, CTAs, avisos, «Aún no tienes ninguna mudanza», «Aún no has añadido habitaciones», etc.) **se conserva el actual**.
- **Textos nuevos aceptados: ninguno.** Se omiten sin sustituir los de la imagen que no existan hoy (p. ej. «Se activa al crear tu mudanza» en las tarjetas del Inicio sin mudanzas, «Crea tu primera mudanza» si el título actual es otro, «Prueba con una pregunta», pistas bajo los campos). Anotar cada omisión.
- **No se añaden interacciones nuevas**: los CTAs de la imagen deben existir hoy; los que no, se omiten.
- Las ilustraciones **no llevan texto** y son decorativas.

## 3. Reglas de ilustración (comunes)

- Solo los renders del pack: **no** se generan ni se añaden imágenes nuevas. Servir como estáticos de `public/images/renders/` (`img-src 'self'`; sin `data:`, sin `style=`, sin `next/image fill`).
- Decorativas: `alt=""` + `aria-hidden` mediante `DecorativeImage`, con `width`/`height` intrínsecos para evitar *layout shift*, `loading="lazy"` salvo las que estén en la primera pantalla visible.
- `mix-blend-multiply` **solo** sobre superficies claras (blanco, `canvas`, `brand-soft`); nunca sobre fondos oscuros ni detrás de datos o formularios.
- Tamaño de visualización **≤ ancho nativo** del asset (los renders miden 120–600 px).
- **Responsive:** en < 640 px las ilustraciones se reducen (≤ 140 px de ancho en estados vacíos, ≤ 48 px en las tarjetas de paso) o se ocultan las meramente ornamentales (marcadas «se oculta en móvil»). Nunca desplazan el CTA por debajo del pliegue innecesariamente.
- Fallback: si el render no carga, el estado vacío se ve correctamente sin él (sin hueco ni icono roto).
- Revisión de derechos de los renders: pendiente global (recomendación); esta fase no la resuelve.

## 4. Estados y composición (pantalla a pantalla)

Cada estado usa el patrón de estado vacío (14m §4): círculo/ilustración centrada, título, texto, CTA(s) **actuales**. Ilustraciones por pantalla:

| # | Pantalla / estado | Composición (ver imagen) | Ilustración | Tamaño | Móvil |
|---|---|---|---|---|---|
| 01 | **Inicio sin mudanzas** | Hero de 14e (`brand/hero-move.webp`) con el título/CTA actuales de «crear primera mudanza»; debajo, «Tu mudanza en 5 pasos» con las 5 tarjetas en estado «pendiente» | En cada tarjeta, en lugar del círculo de icono: `house-pin`, `bedroom`, `box-stack`, `van-removal`, `calendar-desk` (Datos, Habitaciones, Cajas, Presupuesto, Planificador) | 60 px (alto/ancho máx.) | 48 px; si las tarjetas pasan a lista, a la izquierda del texto |
| 02 | **Inicio con mudanza nueva** (sin fecha, sin datos) | Estructura normal de Inicio de 14e: hero con «Continuar: Datos de la mudanza», 5 pasos (1 «En curso»), resumen a 0 y columna derecha (cuota, otras mudanzas) | Solo las de 14e (hero) | — | — |
| 03 | **Mis mudanzas sin mudanzas** | Tarjeta «Nueva mudanza» (14f) con `boxes-pile` a la izquierda; sección «Tus mudanzas» con estado vacío | Formulario: `boxes-pile` 130 px; vacío: `van-removal` | 190 px | form: se oculta; vacío: 140 px |
| 04 | **Datos de la mudanza (nueva)** | Banner «Rellénalos una sola vez» (`house-pin`, 14g) + tarjetas Fecha/Origen/Destino/Cómo te mudas + columna «Para qué se usan»; botón Guardar deshabilitado hasta haber cambios | Banner: `house-pin` 100 px; tarjeta Fecha: `calendar-desk` 96 px de alto a la derecha | ver tabla | `calendar-desk` se oculta |
| 05 | **Habitaciones sin habitaciones** | Estado vacío con CTA actual «Añadir habitación» (el botón de cabecera se mantiene) | `bedroom` | 190 px | 140 px |
| 06 | **Habitación sin objetos** | Cabecera y pestañas normales; estado vacío con los CTAs actuales «Añadir objeto» y «Analizar con IA» | Trío `books-a`, `lamp`, `framed-photo` en fila | 96 px de alto cada uno | solo `lamp` y `framed-photo`, 72 px |
| 07 | **Habitación · Analizar con IA sin foto** | Zona punteada de foto (14h) + columna cuota y consejo | `room-living` en la zona punteada (como 14h) | 150 px | 96 px |
| 08 | **Cajas sin objetos** | Estado vacío con el CTA actual «Ir a Habitaciones» | `boxes-pile` | 200 px | 140 px |
| 09 | **Presupuesto sin datos** | Aviso de tarifas orientativas, tarjeta «Origen y destino» con aviso «Faltan los datos…» y enlace a Datos; tarjeta «Ayudantes y distancia» con «Calcular» deshabilitado (comportamiento actual) | `van-removal` en la cabecera de «Origen y destino» | 86 px de alto | se oculta |
| 10 | **Planificador (cuestionario de primera vez)** | Aviso de fecha ausente (si aplica), tarjetas «Cómo te mudas» y «Tu vivienda actual», «Crear mi planificador» deshabilitado con su motivo; columna derecha «Datos de la mudanza» | `calendar-desk` decorativa **sin texto** bajo la tarjeta de datos | 230 px | se oculta |
| 11 | **Asistente, conversación vacía** | Panel de 14l con saludo actual y sugerencias | Solo el icono de 14l (sin ilustración nueva) | — | — |

Notas:
- **Orden y acción principal:** en cada estado el CTA primario es el que hoy existe y es la «siguiente acción» natural; los pasos no se bloquean (se mantiene el texto actual si existe).
- Las tarjetas del Inicio sin mudanzas con renders (fila 01) **solo** se usan mientras no hay mudanza activa; con mudanza activa vuelven los círculos de icono con estado de 14e.
- Si la app hoy muestra otra pantalla para alguno de estos estados (p. ej. redirige), **se conserva** y se anota.

## 5. Tablet y móvil

- Mismas reglas de fluidez de 14d/14e (sin `max-width`; contenedor con *container queries* donde la spec lo pida).
- Estados vacíos: ilustración arriba, texto centrado, CTA a ancho completo en < 480 px, objetivo ≥ 44 px.
- Sin imagen móvil por pantalla: capturar 360 y 768 px de cada estado y adjuntarlas al resumen.

## 6. Accesibilidad y seguridad

- Ilustraciones `alt=""`/`aria-hidden`; el significado lo dan título y texto (no depender de la imagen).
- Contraste AA; foco visible; orden de foco: contenido → CTA principal → secundarios. Un único `<h1>`.
- Estados de carga/error de 14m intactos: la ilustración **no** aparece mientras carga ni en error (solo en el estado vacío confirmado), para no «anunciar vacío» antes de tiempo.
- CSP estricta; sin dependencias nuevas; sin recursos externos.

## 7. Tests

- Vitest: cada estado vacío renderiza título, texto y CTA **actuales**; la ilustración es decorativa (`alt=""`, `aria-hidden`) y **no** se muestra en carga/error; el patrón de 14m se reutiliza (sin duplicar).
- Playwright: **recorrido de usuario nuevo** (registro/login → Inicio sin mudanzas → crear mudanza → Datos → añadir habitación → habitación sin objetos → Cajas vacío → Presupuesto sin datos → Planificador → asistente vacío) en 360/768/1280, con axe en cada estado; CLS sin saltos al cargar la ilustración.
- Peso: el guard de `public/images/` sigue en verde; no se añaden assets nuevos (solo se referencian los existentes).
- No relajar aserciones; cobertura ≥ 80 %. `assistant.spec.ts:72` y `analyze.spec.ts:28` (fallos conocidos) informar estado.

## 8. Plan de commits

1. `feat(ui)`: estado vacío con ilustración (variante del patrón de 14m: tamaños, móvil, *fallback*).
2. `feat(home)`: Inicio sin mudanzas (renders en las tarjetas) y con mudanza nueva.
3. `feat(moves)`: Mis mudanzas vacío y Datos de la mudanza (primera vez).
4. `feat(rooms)`: Habitaciones vacío, Habitación sin objetos y Analizar sin foto.
5. `feat(packing,budget,planner)`: Cajas, Presupuesto y Planificador (primera vez).
6. `test` + `docs/pruebas-manuales.md`.

## 9. Pruebas manuales (añadir a `docs/pruebas-manuales.md`)

1. Cuenta nueva: Inicio muestra el hero y los 5 pasos con ilustración; crear mudanza lleva a un Inicio con «Continuar: Datos de la mudanza».
2. Recorrer cada pantalla vacía en 360/768/1280: ilustración correcta, CTA visible sin desplazarse en 768, sin scroll horizontal.
3. Bloquear imágenes (DevTools): los estados vacíos siguen siendo correctos.
4. Lector de pantalla: no se anuncia ninguna ilustración; los títulos son comprensibles solos.
5. Añadir un dato en cada pantalla: el estado vacío desaparece y no queda ilustración residual.
6. Simular error de red en Habitaciones: aparece el error de 14m, no el vacío con ilustración.

## 10. Criterios de aceptación

- Las 11 pantallas coinciden en composición con las imágenes; textos actuales; omisiones anotadas.
- Todas las ilustraciones son del pack, decorativas, sin layout shift y sin romper el estado vacío si no cargan.
- Cero textos o interacciones nuevos; peticiones sin cambios; tests, axe, CSP y cobertura en verde; `make dev` y `make pro` OK.

## 11. Fuera de esta fase

Recorrido modal/tutorial interactivo, bandera persistida de «visto», datos de ejemplo, vídeos, logros; modo oscuro; nuevas ilustraciones; revisión de derechos.

## 12. Recomendaciones aparte (no implementar aquí)

- **Bienvenida descartable** en el Inicio de la primera sesión (con persistencia en cuenta, no solo `localStorage`), que resuma los 5 pasos y señale al asistente.
- **Mudanza de ejemplo** con datos de muestra que el usuario pueda borrar.
- **Mini-tour** del shell (stepper, selector de mudanza, asistente) accesible desde Cuenta o desde el asistente.
- Medir en analítica propia (si existe) la finalización de cada paso para ajustar los CTAs.
