# Spec 14b — Biblioteca visual: iconos e imágenes decorativas

> Fase 2 del rediseño (marco: `14-rediseno-visual.md`). **Requiere 14a mergeada** (tokens de color, foco y tipografía). Aplican las reglas comunes del marco.

## 0. Análisis previo obligatorio (antes de tocar código)

1. Leer `CLAUDE.md`, `frontend/AGENTS.md` (y `node_modules/next/dist/docs/` para estáticos y `next/image`).
2. Inventariar **todos los iconos actuales** (glifos Unicode, emojis, símbolos en texto): dónde están, en qué componente, si van solos en un botón/enlace (¿tienen `aria-label`?) y qué tests los consultan.
3. Comprobar la CSP real y confirmar que `/public/images/**` se sirve desde `'self'` y que no se emiten estilos en línea.
4. Comprobar que Tailwind 4 incluye `mix-blend-multiply` (utilidad estándar). Si no, definir una clase en `globals.css`.
5. Verificar que existe el pack `moveeasy-assets` (adjunto). Si falta, **parar y pedirlo**.
6. Resumir hallazgos; si hay una contradicción real con esta spec, **parar y preguntar**.

## 1. Alcance

Dentro:
- Componente `Icon` (SVG inline) y sustitución de glifos Unicode por iconos **sin cambiar textos, roles ni comportamiento**.
- Imágenes decorativas (renders WebP) copiadas a `public/` y un componente mínimo `DecorativeImage`.
- Tests, presupuesto de peso y pruebas manuales.

Fuera: colocar ilustraciones en pantallas concretas (cada fase 14c–14k lo hace con esta biblioteca), icono de marca/favicon, animaciones, modo oscuro.

## 2. Contenido del pack (`moveeasy-assets`)

| Carpeta | Qué es | Uso |
|---|---|---|
| `icons.tsx` | 47 iconos de trazo (24×24, `currentColor`) | **Se copia a la app** como `frontend/components/ui/icons.tsx` |
| `icons/*.svg` | los mismos, sueltos (color marca) | Solo referencia/documentación; no se usan con `<img>` |
| `renders/*.webp` | 35 imágenes realistas (fondo normalizado a blanco) | Copiar a `frontend/public/images/renders/` |
| `illustrations/*.svg` | ilustraciones vectoriales propias (alternativa ligera) | Copiar a `frontend/public/images/illustrations/`; se usan donde no hay render adecuado (p. ej. `route.svg`) |
| `patterns/*.svg` | mosaico sutil y ondas | `frontend/public/images/patterns/` |

> **Nota de implementación:** el código del frontend vive en `frontend/src/`, así que el componente se ubica en `frontend/src/components/ui/icons.tsx` (alias `@/components/ui/icons`) y no en `frontend/components/ui/`.

## 3. Iconos

- `Icon` ya está escrito (`icons.tsx`): `<Icon name="home" className="h-6 w-6" />`. SVG inline, `aria-hidden`, `focusable="false"`, hereda color con `currentColor` (no fija colores).
- **No** usar los iconos 3D grises de la referencia visual: no heredan color, no escalan y no son accesibles en alto contraste.
- Tamaños: 20 px en texto/botones compactos, 24 px por defecto, 28–32 px en cabeceras. Grosor de trazo no se toca.
- Regla de accesibilidad: un control cuyo único contenido es un icono **debe** tener `aria-label` (o texto visualmente oculto). Si ya lo tenía, se conserva idéntico. Si el glifo Unicode era parte del texto accesible, el icono pasa a `aria-hidden` y el texto accesible no cambia (los tests consultan roles y nombres exactos).
- Mapa sugerido (ajustar a lo encontrado en el análisis):

| Uso | Icono |
|---|---|
| Inicio / Habitaciones / Cajas / Presupuesto / Planificador | `home` / `door` / `box` / `euro` / `checklist` |
| Datos de la mudanza (paso 1) | `pin` o `house-pin` |
| Cuenta / cambiar mudanza | `user` / `chevron-down` |
| Asistente | `chat` (botón) y `bot` (avatar) |
| Analizar con IA | `sparkles` |
| Foto / subir foto | `camera` / `image` / `upload` |
| Añadir / cerrar / confirmar | `plus` / `x` / `check` |
| Editar / borrar | `pencil` / `trash` |
| Descargar PDF / etiquetas | `download` / `file` |
| QR | `qr` |
| Frágil / volumen / etiqueta | `fragile` / `cube` / `tag` |
| Ascensor / ayudantes | `elevator` / `users` |
| Fecha | `calendar` |
| Mostrar/ocultar contraseña | `eye` / `eye-off` |
| Avisos | `alert` / `info` / `help` |

## 4. Imágenes decorativas

### 4.1 Reglas técnicas
- Ficheros en `frontend/public/images/renders/` servidos desde `'self'`. Sin `data:`, sin `style=""`, sin `next/image` con `fill`.
- `DecorativeImage`: componente mínimo que renderiza `<img>` con `alt=""`, `aria-hidden="true"`, `width`/`height` explícitos (evita saltos de maquetación), `decoding="async"`, `loading="lazy"` por defecto (`eager` solo para imágenes visibles al cargar). Props: `name`, `width`, `height`, `className`, `priority?`.
- **Fusión con el fondo**: los renders traen el fondo normalizado a blanco. Sobre superficies claras (`canvas`, blanco, `brand-soft`) se aplica `mix-blend-multiply` para que el fondo desaparezca. **Nunca** sobre fondos oscuros, scrims ni encima de otras imágenes. Excepción: `room-living.webp`, que es una escena con esquinas redondeadas y fondo propio (se usa tal cual, como tarjeta/imagen).
- **Tamaño máximo de visualización = ancho nativo** (los renders son de baja resolución, ver 4.3). No escalar por encima.
- Decorativas: no aportan información, no llevan texto ni datos encima y no reciben foco.
- Presupuesto de peso: pack completo ≤ 400 KB; ninguna pantalla carga más de 150 KB de imágenes decorativas.

### 4.2 Asignación prevista (se aplica en cada fase, no en 14b)

| Fase | Pantalla | Imágenes sugeridas |
|---|---|---|
| 14d | Shell (avatar asistente) | `robot.webp` (≤ 56 px) |
| 14e | Inicio / `/moves` | `boxes-pile`, `truck-semi`, `calendar`, estado vacío: `empty-state` |
| 14f | Paso 1 Datos | `house-pin`, `illustrations/route.svg` |
| 14g | Paso 2 Habitaciones | `room-living`, `bedroom`, `office`, `dining`; objetos: `desk`, `lamp`, `books-a/b`, `framed-photo`, `plant-*` |
| 14h | Paso 3 Cajas y materiales | `boxes-pile`, `box-open`, `box-closed`, `bubble-wrap`, `packing-tape`, `corner-guard`, `food-containers`, `kitchen-tools`, `textiles`, `toolbox`, `rope-bungee`, `spice-jars`, `furniture-kit` |
| 14i | Paso 4 Presupuesto | `truck-semi`, `van-removal`, `illustrations/route.svg` |
| 14j | Paso 5 Planificador | `calendar`, `calendar-desk` |
| 14k | Asistente / vacíos / errores | `robot`, `empty-state`, `box-open` |

Los renders de objetos (`lamp`, `desk`, `books`…) son **ilustrativos de categorías**, nunca la foto del objeto del usuario ni dato de la app.

### 4.3 Limitaciones conocidas (no bloqueantes)
- Resolución: 120–600 px de ancho. Aptos como ilustración de tarjeta; para héroes a pantalla completa hay que regenerarlos a ≥ 1200 px.
- Textos dentro de los renders (en inglés): `calendar` muestra «OCT 2026» con fechas fijas; `books` y `van-removal` llevan rótulos; `moving-label` dice «DO NOT OPEN». Son decorativos: **no usar `calendar` junto a campos de fecha reales** (confunde) ni `moving-label` en la interfaz en español salvo decisión expresa.
- No se incluyen furgonetas con marca/logotipo ajeno (courier, cold chain, etc.).

## 5. Tests

- **Unitario**: `Icon` renderiza SVG con `aria-hidden="true"` y `focusable="false"`, hereda `currentColor` y acepta `className`; todos los nombres de `IconName` tienen contenido (test que itera el mapa).
- **Componentes**: `DecorativeImage` emite `alt=""`, `aria-hidden`, `width/height` y `loading`.
- **Regresión de accesibilidad**: tras sustituir glifos, axe en Vitest sin violaciones; los tests existentes que consultan roles/nombres siguen verdes sin cambios.
- **E2E (Playwright)**: cada fichero de `public/images/**` referenciado responde 200 desde el mismo origen; sin violaciones CSP en consola con `make pro`.
- **Guardas**: test/chequeo que falla si `public/images/renders/` supera el presupuesto de peso.
- Cobertura ≥ 80 %. El fallo conocido `assistant.spec.ts:72` no es de esta fase.

## 6. Plan de commits (rama `feat/spec-14b-iconos-imagenes`)

1. `docs: añade spec 14b` + resumen del análisis (inventario de glifos).
2. `feat(ui): añade assets visuales (renders, ilustraciones, patrones)`.
3. `feat(ui): componente Icon (47 iconos SVG)` + tests.
4. `feat(ui): componente DecorativeImage` + tests y guarda de peso.
5. `refactor(ui): sustituye glifos Unicode por Icon` (sin cambios de texto/roles).
6. `test: axe, e2e de assets y CSP en make pro` + `docs/pruebas-manuales.md`.

## 7. Pruebas manuales a documentar

- Recorrer rutas en 360 y 1280: ningún glifo Unicode antiguo, iconos alineados con el texto, sin saltos de maquetación.
- Navegación con teclado: foco visible en todo control con icono; lector de pantalla anuncia el mismo nombre que antes.
- Alto contraste de Windows / forzar colores: los iconos siguen visibles.
- Red lenta: las imágenes decorativas no bloquean el contenido.

## 8. Criterios de aceptación

- [ ] `Icon` en `frontend/components/ui/icons.tsx` (ver nota de implementación: `frontend/src/components/ui/icons.tsx`); sin librerías nuevas.
- [ ] Ningún glifo Unicode funcional restante (anotar excepciones justificadas).
- [ ] Todo control solo-icono con nombre accesible idéntico al anterior.
- [ ] Renders en `public/images/renders/`, `DecorativeImage` disponible, presupuesto de peso respetado.
- [ ] Sin `style=""`, sin `data:`, sin `next/image` con `fill`; CSP limpia en `make pro`.
- [ ] Tests y axe en verde; cobertura ≥ 80 %; `docs/pruebas-manuales.md` actualizado.

## 9. Fuera de alcance / recomendaciones

- Regenerar los renders a mayor resolución y, si se quiere, con fondo transparente (PNG/WebP con alfa) para no depender de `mix-blend-multiply`.
- Una pasada de revisión de derechos de uso de los renders antes de publicar el TFM.
- Decidir si se prefiere el avatar robot realista (`robot.webp`) o el vectorial (`illustrations/assistant.svg`) en el asistente.
