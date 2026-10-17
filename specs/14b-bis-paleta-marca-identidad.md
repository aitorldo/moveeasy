# Spec 14b-bis — Paleta de marca e identidad (logo, iconos de app, favicon)

> Complemento de 14a/14b (marco: `14-rediseno-visual.md`). Se implementa en la rama `feat/spec-14b-iconos-imagenes` (aún sin PR), con commits propios. Aplican las reglas comunes del marco. Sin cambios funcionales, de rutas, de textos accesibles ni de contratos.

## 0. Análisis previo obligatorio (antes de tocar código)

1. Leer `CLAUDE.md`, `frontend/AGENTS.md` y las specs 14, 14a, 14b del repo.
2. Leer `globals.css` (`@theme`) tal como lo dejó 14a: nombres reales de los tokens (escala `blue-*`, `slate-*`, tokens semánticos como `brand-soft`, `ink-muted`, `canvas`, `line`…). El mapeo de §2 es por rol; los nombres reales mandan.
3. Buscar hex y `rgba` sueltos del sistema anterior: `#1D5FD6`, `#1648A8`, `#0F2554`, `#E1ECFF`, `rgba(15, 37, 84, …)` (scrim del login), en CSS, TSX, tests y docs. Listarlos.
4. Localizar los tests que fijan colores o contrastes (unitarios de tokens, axe, e2e) y los de cabecera/login que consultan el nombre «MoveEasy».
5. Ver cómo se muestra hoy la marca (texto «MoveEasy» en cabecera/login, favicon actual de `app/`).
6. Verificar que el pack actualizado `moveeasy-assets.zip` (adjunto) incluye `brand/` y 48 iconos (`lightbulb` nuevo). Si falta, parar y pedirlo.
7. Resumir hallazgos; si hay una contradicción real con esta spec, parar y preguntar.

## 1. Alcance

Dentro:
- Sustituir la paleta de 14a por la de la hoja de marca (§2), vía tokens.
- Assets de identidad: icono de app, favicon, apple-touch-icon y componente `BrandLogo` (§3).
- Logotipo SVG, icono `lightbulb` (48 iconos) e ilustraciones de marca copiadas a `public/` (§4).
- Tests y documentación.

Fuera: rediseño de cabecera/shell (14d), de Inicio (14e), manifest/PWA, modo oscuro, cambios de texto.

## 2. Paleta (hoja de marca)

Valores de la hoja de marca: Azul principal `#0F2D5B`, Azul acción `#2863EB`, Azul claro `#89CBFD`, Fondo `#EEF4FF`, Texto secundario `#6174BB`.

| Rol | Antes (14a) | Ahora | Notas de contraste |
|---|---|---|---|
| Acción / botón primario / enlace (`blue-800`) | `#1D5FD6` | `#2863EB` | blanco sobre él 5,15:1 ✔ |
| Hover, foco, enlaces sobre claro (`blue-900`) | `#1648A8` | `#1D4ED8` (derivado, no está en la hoja) | 6,7:1 sobre blanco ✔ |
| Navy (`blue-950`): titulares, sidebar, scrim | `#0F2554` | `#0F2D5B` | ~13:1 sobre blanco ✔ |
| Azul claro (decorativo, énfasis sobre navy) | — | `#89CBFD` (nuevo token, p. ej. `blue-300`) | sobre navy ~7,8:1 ✔; no usar como texto sobre claro |
| Fondo suave (`brand-soft`, pastillas, tarjeta activa) | `#E1ECFF` | `#EEF4FF` | texto `blue-900` sobre él ≥ 6:1 ✔ |
| Lienzo (`slate-50`), líneas (`slate-200`), texto `slate-900` | sin cambios | sin cambios | — |
| Texto secundario (`slate-600` `#475673`) | sin cambios | sin cambios | ver nota |

**Nota crítica:** `#6174BB` (texto secundario de la hoja) da ~4,4:1 sobre blanco: no cumple AA y menos aún sobre `#EEF4FF`. No se usa para texto de la app; el texto secundario sigue siendo `slate-600` `#475673` (≥ 7:1). `#6174BB` queda solo para el eslogan del logotipo (texto de marca) o elementos decorativos.

Estados ok/aviso/peligro: sin cambios.

Reglas:
- Se cambian los valores de los tokens en `@theme`; los componentes no cambian de clases (por eso 14a usó roles). Los hex sueltos hallados en §0.3 se sustituyen por token, no por el hex nuevo.
- Foco: anillo `blue-900` (nuevo valor) sobre claro y blanco sobre oscuro, ≥ 3:1. Sin cambios de grosor.
- Scrim del login: `rgba(15, 45, 91, …)` (navy nuevo) manteniendo opacidad ≥ 0,70 bajo texto. Revisar contraste del texto blanco/subtítulo sobre el scrim con el fondo real.
- Actualizar los valores documentados en `14-rediseno-visual.md` §4 y `14a-colores-login.md` (solo valores; añadir nota «actualizado por 14b-bis»).

## 3. Identidad: icono de app, favicon y BrandLogo

Del pack (`brand/`):

| Fichero | Destino | Uso |
|---|---|---|
| `app-icon-256.png` | `frontend/app/icon.png` | icono de la app/pestaña (convención de Next) |
| `apple-touch-icon-180.png` | `frontend/app/apple-icon.png` | iOS (opaco, sin transparencia) |
| `favicon.ico` | `frontend/app/favicon.ico` | favicon clásico 16/32/48 |
| `app-icon-96.png` | `frontend/public/images/brand/app-icon-96.png` | icono de app redondeado (solo si hace falta un avatar de app) |
| `moveeasy-logo.svg` | `frontend/public/images/brand/moveeasy-logo.svg` | logotipo completo (icono + «MoveEasy» + eslogan) sobre fondo claro |
| `moveeasy-logo-on-dark.svg` | `frontend/public/images/brand/moveeasy-logo-on-dark.svg` | el mismo sobre navy/oscuro |
| `moveeasy-mark.svg` | `frontend/public/images/brand/moveeasy-mark.svg` | solo el símbolo (casa + flecha), para cabecera compacta/móvil |

> **Nota de implementación:** el código vive en `frontend/src/`, así que los iconos de app van en `frontend/src/app/` (`icon.png`, `apple-icon.png`, `favicon.ico`) y sustituyen al `icon.svg` anterior; el matcher del proxy excluye estos ficheros estáticos.

- Comprobar con la documentación de Next 16 en `node_modules/next/dist/docs/` la convención de iconos de `app/`; si difiere, adaptar sin tocar la CSP (todo se sirve desde `'self'`).
- Logotipo vectorial: los tres SVG del pack son vectorizaciones del logotipo de marca (símbolo en trazado con degradados; «MoveEasy» y eslogan en curvas, sin depender de fuentes). Se sirven desde `public/images/brand/` con `<img>` (permitido por `img-src 'self'`); no se inlinan ni se editan.
- Componente `BrandLogo` (`components/ui/brand-logo.tsx`): props `variant: "full" | "mark"`, `onDark?: boolean`, `className`, y `width`/`height` explícitos (relación 592:189 para `full`, 172:152 para `mark`). Sin `next/image` `fill`, sin `style=""`. Nombre accesible = el que hoy tiene la marca (p. ej. «MoveEasy»): `alt="MoveEasy"` si es la única referencia; si los tests actuales localizan por texto, usar `alt=""` + texto `sr-only` equivalente. Los tests actuales de cabecera/login siguen verdes sin modificarse.
- Tamaños mínimos: `full` ≥ 140 px de ancho (por debajo el eslogan es ilegible: usar `mark`); `mark` ≥ 24 px. Respetar el espacio libre alrededor igual a la altura de la ventana del símbolo.
- Colocación: solo sustituye la marca que ya existe (cabecera/login). No se crean ubicaciones nuevas; el rediseño de la cabecera es 14d.

## 4. Otros assets del pack

- Añadir `lightbulb` a `components/ui/icons.tsx` (pack nuevo: 48 iconos); actualizar el test que itera el mapa y los documentos que digan «47».
- Copiar `brand/hero-move.webp`, `brand/next-action.webp`, `brand/brand-illustration.webp` a `frontend/public/images/brand/` (los usa 14e; no se colocan en pantallas en esta spec). Se consumen con `DecorativeImage` (`alt=""`). `hero-move` y `next-action` llevan fondo azul claro propio: sin `mix-blend-multiply`.
- Presupuesto de peso: `public/images/brand/` ≤ 150 KB en total; la guarda de 14b se amplía a esa carpeta. Los renders siguen con su presupuesto.

## 5. Tests

- Vitest: test de tokens (si existe) actualizado a los valores nuevos; nuevo test de contraste que calcule la razón desde los tokens: blanco/`blue-800` ≥ 4,5, `blue-900` sobre blanco y sobre `brand-soft` ≥ 4,5, `slate-600` sobre `canvas` y `brand-soft` ≥ 4,5, foco ≥ 3, `blue-300` sobre `blue-950` ≥ 4,5. `BrandLogo`: nombre accesible, `alt=""` del icono, dimensiones, variante `onDark`.
- Los tests existentes siguen verdes sin modificarse, salvo los que fijaban hex antiguos (justificar en el commit).
- axe (Vitest + Playwright 360/768/1280) sin violaciones, con foco especial en `/login` (scrim) y estados hover/foco de botones.
- E2E: `favicon.ico`, `icon.png`, `apple-icon.png` y las imágenes de `public/images/brand/` responden 200 desde el mismo origen; sin violaciones CSP en consola con `make pro`.
- Cobertura ≥ 80 %. El fallo conocido `assistant.spec.ts:72` no es de esta fase.

## 6. Plan de commits (misma rama `feat/spec-14b-iconos-imagenes`)

1. `docs: añade spec 14b-bis` + resumen del análisis (lista de hex sueltos y tests afectados).
2. `refactor(theme): paleta de marca en tokens` (valores de `@theme`, scrim del login, hex sueltos → tokens) + test de contraste.
3. `feat(brand): icono de app, favicon y BrandLogo` (+ tests).
4. `feat(ui): icono lightbulb (48) e ilustraciones de marca en public/images/brand` (+ guarda de peso).
5. `test: axe, e2e de iconos y CSP en make pro` + `docs/pruebas-manuales.md`.

## 7. Pruebas manuales a documentar

- `/login` y las pantallas existentes en 360, 768 y 1280: botones, enlaces, foco y estados hover con la paleta nueva; texto sobre el scrim legible.
- Pestaña del navegador: favicon visible en claro y oscuro; añadir a pantalla de inicio en iOS (icono 180).
- Alto contraste de Windows y zoom 200 %.
- Búsqueda en el código de los hex antiguos: ninguno restante.

## 8. Criterios de aceptación

- [ ] Paleta de §2 aplicada por tokens; ningún hex antiguo en código, tests ni docs (salvo nota de histórico).
- [ ] `#6174BB` no se usa como color de texto de la app.
- [ ] Favicon, `icon.png`, `apple-icon.png`, SVG del logotipo y `BrandLogo` funcionando; tests existentes de cabecera/login en verde sin modificar.
- [ ] 48 iconos; ilustraciones de marca en `public/images/brand/`; presupuesto de peso respetado.
- [ ] Sin `style=""`, sin `data:`, sin dependencias nuevas; CSP limpia en `make pro`.
- [ ] axe y e2e en verde; cobertura ≥ 80 %; `docs/pruebas-manuales.md` actualizado.

## 9. Fuera de alcance / recomendaciones

- Los SVG del logotipo son una vectorización a partir de un PNG de 592 px: fieles en forma y color, pero el eslogan usa Inter con tracking ancho (no la tipografía original) y el trazado de «MoveEasy» es una réplica. Si el diseñador original dispone del vectorial, sustituirlo (mismo nombre de fichero) sin tocar código.
- El icono de app grande tiene resplandor y degradado: a 16–32 px pierde detalle; valorar una versión simplificada para favicon.
- Valorar `theme-color` y manifest (PWA) como mejora separada.
- `hero-move`/`next-action`/`brand-illustration` son rasters pequeños: no ampliar por encima de su tamaño nativo.
