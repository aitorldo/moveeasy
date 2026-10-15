# Spec 14a — Colores globales, tipografía, foco y pantalla de Login

> Fase 1 del rediseño visual (marco: `14-rediseno-visual.md`). Lee primero el marco: sus reglas comunes aplican aquí.

## 0. Análisis previo obligatorio (antes de tocar código)

Claude Code debe, antes del primer cambio:

1. Leer `CLAUDE.md`, `frontend/AGENTS.md` y, como indica este último, la documentación relevante de `node_modules/next/dist/docs/` (Next 16: fuentes con `next/font`, estáticos, CSP/nonce).
2. Leer `frontend/app/globals.css`, `postcss.config.*`, el layout raíz, la página y componentes de `/login`, y los componentes compartidos (`Field`, `Alert`, `SubmitButton`, `LiveStatus`, `Modal`, `ConfirmDialog`, `AppShell`).
3. Localizar la configuración de la CSP (middleware/`next.config`) y comprobar las directivas reales (`style-src 'self'`, `img-src 'self' blob:`, `font-src 'self'`).
4. Contar el uso real de `slate-*`, `blue-*`, `amber-*`, `green-*`, `red-*` y hex sueltos en `frontend/` para dimensionar el impacto.
5. Localizar los tests de `/login` (Vitest y Playwright) y anotar qué roles/textos consultan.
6. Verificar que existe `frontend/public/images/login-hero.webp`. **Si no existe, parar y pedirlo.**
7. Escribir un resumen breve (en el PR/primer commit de docs) con hallazgos y cualquier contradicción con esta spec. **Si hay una contradicción real, parar y preguntar.**

## 1. Alcance

Dentro:
- Tokens de color globales en `globals.css` (`@theme`) que recolorean toda la web sin editar los ~63 ficheros.
- Tipografía Plus Jakarta Sans autoalojada.
- Estilo de foco global accesible.
- Rediseño visual de `/login` (web y móvil) con foto de fondo.
- Tests de contraste de tokens y actualización de tests visuales/axe de login.

Fuera (fases posteriores): registro, cuenta, shell, resto de pantallas, iconografía e imágenes (14b), modo oscuro. En el resto de pantallas solo cambia el color por el remapeo global; **no se tocan layouts ni componentes** salvo que un contraste falle.

## 2. Estrategia de color

En Tailwind 4 se redefinen en `@theme` las escalas `--color-blue-*` y `--color-slate-*` con una escala **por roles**, de modo que las utilidades existentes (`bg-blue-800`, `hover:bg-blue-900`, `text-slate-600`…) pasan a la nueva paleta sin editar componentes.

```css
@theme {
  --color-blue-50:  #EEF4FF;
  --color-blue-100: #E1ECFF;
  --color-blue-200: #C7DBFF;
  --color-blue-300: #9DBCF5;
  --color-blue-400: #6A97EA;
  --color-blue-500: #4B80E3;
  --color-blue-600: #3A72DD;
  --color-blue-700: #2D68D9;
  --color-blue-800: #1D5FD6; /* marca */
  --color-blue-900: #1648A8; /* hover / foco en claro */
  --color-blue-950: #0F2554; /* navy */

  --color-slate-50:  #F5F8FD;
  --color-slate-100: #EBF1FA;
  --color-slate-200: #DCE6F6;
  --color-slate-300: #C3D1E8;
  --color-slate-400: #8896B3;
  --color-slate-500: #5A6A88;
  --color-slate-600: #475673;
  --color-slate-700: #354260;
  --color-slate-800: #25314D;
  --color-slate-900: #1B2B4B;
  --color-slate-950: #0F1A33;

  /* Estados (sustituyen amber/green/red en usos semánticos) */
  --color-ok: #177A4D;      --color-ok-soft: #DDF4E8;
  --color-warn: #8A5A00;    --color-warn-soft: #FFF1CF;
  --color-danger: #A8281F;  --color-danger-soft: #FDE4E1;
  --color-control-border: #7A89A6;

  /* Semánticos */
  --color-brand: var(--color-blue-800);
  --color-brand-strong: var(--color-blue-900);
  --color-navy: var(--color-blue-950);
  --color-brand-soft: var(--color-blue-100);
  --color-canvas: var(--color-slate-50);
  --color-surface: #FFFFFF;
  --color-line: var(--color-slate-200);
  --color-ink: var(--color-slate-900);
  --color-ink-muted: var(--color-slate-600);
}
```

Reglas:
- Solo se sobrescriben `blue` y `slate`. `amber/green/red` existentes se **revisan**: donde se usen para estados (alertas, avisos, éxito) se remapean a `ok/warn/danger` si el contraste actual no encaja con la paleta; si no, se dejan y se anota para la fase de la pantalla.
- Si Tailwind 4 requiere `--color-*: initial` para limpiar la escala por defecto, aplicarlo solo a `blue` y `slate`, comprobando en la documentación instalada.
- Fondo del `body`: `canvas`. Texto: `ink`. Tarjetas existentes con `bg-white` se quedan.
- Bordes de campos de formulario: al menos 3:1 sobre blanco (`control-border #7A89A6` ≈ 3.6:1). Revisar el componente `Field` y ajustarlo **solo en color**.

### Contrastes a cumplir (verificados)

| Par | Mínimo |
|---|---|
| Texto `ink` sobre `canvas`/blanco | ≥ 4.5 |
| `ink-muted` (slate-600) sobre blanco y canvas | ≥ 4.5 |
| Blanco sobre `blue-800` (botón primario) | ≥ 4.5 |
| Blanco sobre `blue-900` (hover) | ≥ 4.5 |
| `blue-900` sobre `blue-100` | ≥ 4.5 |
| `ok`/`warn`/`danger` sobre sus `-soft` | ≥ 4.5 |
| Borde de control sobre blanco | ≥ 3 |
| Foco (`blue-900`) sobre blanco y canvas | ≥ 3 |

Se añade un **test unitario** que calcula la razón de contraste WCAG de estos pares leyendo los valores de `globals.css` (parseo simple de las variables), para que un cambio futuro de token que rompa AA falle en CI.

## 3. Tipografía

- Plus Jakarta Sans, pesos 400/500/600/700/800.
- Autoalojada (por `font-src 'self'`): preferir `next/font/google` (se descarga en build y se sirve desde el propio dominio). Si el entorno de build/CI no tiene salida a Google Fonts o `next/font` genera algo incompatible con la CSP, usar `next/font/local` con los `.woff2` en `frontend/app/fonts/` (en ese caso parar y pedir los ficheros).
- Variable CSS `--font-sans` aplicada en `@theme` (`--font-sans`) y fallback `system-ui, sans-serif`.
- No introducir `<link>` a Google Fonts. Verificar en `make pro` que no hay violación de CSP.
- Tamaño base 16 px; títulos de página 26–28 px / 800; sin cambios de jerarquía HTML.

## 4. Foco global

En `globals.css`:
- `:focus-visible { outline: 3px solid var(--color-blue-900); outline-offset: 2px; }`
- Sobre superficies oscuras (`[data-surface="dark"]`): `outline-color: #FFFFFF`.
- Mantener la regla global `prefers-reduced-motion`.
- No usar naranja. No eliminar outlines sin sustituto.

## 5. Pantalla de Login

Ruta `/login`. **Se conservan**: campos, etiquetas, textos, roles, validaciones, mensajes de error/`Alert`, enlace a registro, comportamiento del envío (`SubmitButton`), redirecciones y contratos. Solo cambia la presentación.

### 5.1 Composición

**Escritorio (≥ 1024 px):** pantalla dividida.
- Izquierda (≈ 55 %): foto `login-hero.webp` a sangre, con scrim navy; sobre ella, marca (logo + "MoveEasy") arriba y un mensaje corto abajo **usando solo texto ya existente en la app** (si el login actual no tiene lema, no se inventa uno: solo marca + nombre). 
- Derecha (≈ 45 %): fondo `canvas`, tarjeta de formulario centrada (ancho máx. 420 px, blanca, borde `line`, radio 18 px, sombra suave).

**Móvil/tablet (< 1024 px):** la foto pasa a banda superior (alto ≈ 200–240 px) con scrim y marca; el formulario queda debajo en tarjeta que solapa ligeramente la banda (sin romper el orden de lectura ni el foco). Sin scroll horizontal a 360 px.

> **Decisión de implementación (autor, 2026-10-15) — sustituye a lo anterior donde lo contradiga.** `/login` se renderiza dentro de `AppShell` (cabecera, skip link y `<main>` con padding y ancho máximo), y los tests `a11y.spec.ts`, `header.test.tsx` y `app-shell.test.tsx` dependen de esa estructura. Por tanto:
> - **No se modifica `AppShell` ni se saca `/login` del shell.**
> - La pantalla dividida va **dentro del `<main>` existente**, respetando su padding y ancho máximo: en ≥ 1024 px dos columnas (izquierda panel de foto, derecha tarjeta del formulario); en < 1024 px el panel es una banda superior (200–240 px) y el formulario debajo.
> - El panel de foto es un contenedor redondeado (radio 24 px, `overflow-hidden`) con fondo base `blue-950`, imagen decorativa (`alt=""` + `aria-hidden`, sin `next/image` con `fill`, sin `style=""`) y scrim navy ≥ 0.70 si lleva texto encima.
> - **No se repite la marca sobre la foto** (la cabecera ya la muestra). Solo texto que ya exista en la app; si no hay, el panel va sin texto.
> - Se mantienen intactos: un único `<h1>`, un único `<main>`, skip link, orden de tabulación y los roles/nombres que consultan los tests citados; esos tests no deben necesitar cambios.

### 5.2 Imagen (compatible con CSP)

- Fichero: `frontend/public/images/login-hero.webp` (1171×729). Se sirve desde `'self'`.
- Usar `<img>` normal con `alt=""` (decorativa) y clases de posicionamiento (`absolute inset-0 h-full w-full object-cover`) **o** fondo CSS en clase de `globals.css`. **No** `next/image` con `fill` ni cualquier cosa que emita `style=""`. Si se usa `next/image` con `width/height` fijos, comprobar que no emite estilos en línea bajo la CSP.
- `loading="eager"`/`fetchpriority="high"` solo para esta imagen (es LCP en login); `decoding="async"`.
- Fondo base `blue-950` detrás de la imagen como fallback si no carga.
- La imagen no aporta información: `alt=""` y `aria-hidden`.

### 5.3 Scrim y legibilidad

- Capa `bg-blue-950` con opacidad ≥ 0.70 detrás de cualquier texto sobre la foto (≥ 0.75 si el texto secundario es `blue-100`). Puede ser degradado (más opaco abajo, donde va el texto).
- axe no verifica texto sobre imagen: se cubre con (a) el test de tokens, (b) la regla de scrim anterior y (c) revisión manual descrita en pruebas manuales.
- Los campos y el botón **nunca** van directamente sobre la foto: siempre sobre la tarjeta.

### 5.4 Componentes del login

- Botón primario: `bg-blue-800 hover:bg-blue-900 text-white`, alto ≥ 48 px, radio 12 px, peso 700.
- Inputs: alto ≥ 48 px, borde `control-border`, radio 12 px, fondo blanco; foco = outline global + borde `blue-800`.
- Etiquetas siempre visibles (no placeholder como etiqueta).
- Errores con `Alert` en estilo `danger` (fondo `danger-soft`, texto `danger`), `role` y asociación `aria-describedby` actuales intactos.
- Enlace "crear cuenta": `blue-900` subrayado al hover y al foco, objetivo ≥ 44 px de alto.
- Logo: usar el existente; si es Unicode/glifo, sustituir por un SVG inline propio simple (caja) `aria-hidden`, junto al texto "MoveEasy".

### 5.5 Heading y landmarks

Un único `<h1>` (el actual). `<main>` único. La región de foto es decorativa (sin landmarks nuevos). Orden de tabulación: formulario primero, sin trampas.

## 6. Tests

- **Unitario (Vitest)**: contraste de tokens (tabla de la sección 2). Test de que `globals.css` define la escala completa blue/slate.
- **Componentes (Vitest + axe)**: `/login` renderiza los mismos roles/textos que antes; sin violaciones axe (jsdom no mide contraste).
- **E2E (Playwright)**: login en 360, 768 y 1280 con axe (contraste real sobre la tarjeta y controles); login correcto e incorrecto siguen funcionando; sin scroll horizontal; `login-hero.webp` responde 200 desde el mismo origen.
- **Regresión visual de color**: verificar que botones primarios existentes (`bg-blue-800`) y enlaces de otras pantallas siguen pasando axe tras el remapeo (la suite e2e existente de otras rutas debe seguir verde).
- **CSP**: con `make pro`, abrir `/login` y comprobar consola sin violaciones (estilo, imagen, fuente).
- Cobertura ≥ 80 %. El fallo conocido `assistant.spec.ts:72` no es de esta fase.

## 7. Plan de commits (rama `feat/spec-14a-colores-login`)

1. `docs: añade specs 14 y 14a` (copiar ambas a `specs/`) + resumen del análisis previo.
2. `feat(ui): tokens de color y escala blue/slate en @theme` + test de contraste.
3. `feat(ui): tipografía Plus Jakarta Sans autoalojada y foco global accesible`.
4. `feat(login): layout con foto de fondo, scrim y tarjeta de formulario`.
5. `test(login): axe y e2e en 360/768/1280, CSP en make pro`.
6. `docs: actualiza docs/pruebas-manuales.md` (checklist de login y de recoloreado global).

## 8. Pruebas manuales a documentar

- Recorrer todas las rutas en 360 y 1280: sin texto ilegible, sin botones con color antiguo, sin fondos blancos puros fuera de tarjetas inesperados.
- Login: texto de marca legible sobre la foto en ambos tamaños; zoom 200 % y texto ampliado; navegación solo con teclado (foco visible en todos los controles); lector de pantalla no anuncia la imagen.
- Con red lenta: login usable con la foto sin cargar (fondo navy).

## 9. Criterios de aceptación

- [ ] Toda la web usa la nueva paleta sin editar componentes salvo ajustes de contraste justificados.
- [ ] Tests de contraste de tokens en verde y en CI.
- [ ] Plus Jakarta Sans servida desde el propio dominio; sin violaciones CSP en `make pro`.
- [ ] Foco visible `blue-900` (o blanco sobre oscuro) en todos los controles.
- [ ] Login rediseñado en 360/768/1280, sin cambios funcionales ni de textos accesibles.
- [ ] Sin dependencias nuevas, sin estilos en línea, sin `data:` URIs.
- [ ] axe y e2e en verde; cobertura ≥ 80 %.
- [ ] `docs/pruebas-manuales.md` actualizado.

## 10. Fuera de alcance / recomendaciones

- Registro (14c) reutilizará el layout de acceso: dejar el layout del login en un componente reutilizable **solo si el código existente ya lo estructura así**; no refactorizar de más.
- Subir la foto a ≥ 2000 px de ancho si se ve blanda en pantallas grandes.
- No añadir lema ni textos nuevos en el login sin decisión del autor.
