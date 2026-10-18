# Spec 14c — Registro y Cuenta

> Fase del rediseño visual (marco: `14-rediseno-visual.md`). **Requiere 14a, 14b y 14b-bis mergeadas** (tokens, foco, tipografía, layout inmersivo del login, `Icon`, `DecorativeImage`, paleta de marca) y, por haberse dejado para el final, **14d–14e (shell e Inicio) y 14l (asistente) ya implementadas**: `/account` va dentro del shell actual (barra lateral de 220 px, cabecera con cuenta, lanzador del asistente nuevo) y con **ancho fluido**. Rama: `feat/spec-14c-registro-cuenta` desde `main`. Aplican las reglas comunes del marco.
>
> **Referencias visuales** (adjuntas, 1920 px; fijan composición, jerarquía y estilo, **no** textos ni lógica):
> - `14c-registro-objetivo.png` — `/register` (modo abierto) con el layout inmersivo del login.
> - `14c-cuenta-objetivo.png` — `/account` dentro del shell: Datos de la cuenta, Cuota de análisis, Sesión y Zona de peligro.
>
> Los textos de las imágenes son indicativos; se conservan los actuales (ver §1). **El diálogo de borrar cuenta (contraseña) se rediseña en 14m**: aquí solo se garantiza que no se rompe. Sin imagen móvil: capturar 360 y 768 px y adjuntarlas al resumen.

## 0. Análisis previo obligatorio (antes de tocar código)

1. Leer `CLAUDE.md`, `frontend/AGENTS.md` y las specs `14`, `14a`, `14b` del repo.
2. Leer `features/auth/register-screen.tsx`, `register-form.tsx`, el componente de Turnstile, el layout/variante inmersiva que la 14a dejó para `/login`, y `features/account/account-page.tsx` + `profile-context.tsx`.
3. Identificar los **estados reales** de `/register` (modo cerrado, modo abierto, captcha pendiente/resuelto/fallido, errores 403/409/429, éxito → `/login`) y de `/account` (cargando, error, datos, cuota, diálogo de borrado, error de contraseña).
4. Revisar la CSP específica de `/register` (relajada para el iframe de Turnstile): `frame-src`, `script-src`, y confirmar que nada de esta spec la amplía.
5. Medir el ancho real del widget de Turnstile (tamaño normal / compact / flexible según la integración actual) frente al ancho útil de la tarjeta a 360 px.
6. Localizar los tests de ambas rutas (Vitest y Playwright) y anotar qué roles/textos consultan.
7. Resumir hallazgos; si hay una contradicción real con esta spec, **parar y preguntar**.

## 1. Alcance

**Textos:** los de las imágenes son indicativos. Se conservan los actuales de ambas pantallas. **Textos nuevos aceptados: ninguno.** Se omiten sin sustituir los elementos de la imagen que no existan hoy (p. ej. pista «Mínimo 10 caracteres.», botón de mostrar/ocultar contraseña `eye`, etiqueta «Verificación de seguridad (Turnstile)» del placeholder, «Cuenta creada el», «La cuota se renueva cada día.», iconos dentro de los campos si el login no los tiene); anotar cada omisión. Los iconos de campo (`mail`, `lock`) y el ojo de la contraseña solo si ya los lleva el login rediseñado (14a/14b) y la lógica ya existe.

Dentro:
- `/register` con el mismo lenguaje visual que `/login` (fondo a pantalla completa + tarjeta a la derecha, variante inmersiva ya existente).
- `/account` rediseñada con tarjetas, iconos de la 14b y zona de peligro.
- Tests, pruebas manuales.

Fuera: shell (14d), cambios de política de contraseña o de campos, exportación de datos de usuario (no existe), nuevos textos o funciones, modo oscuro.

**Se conservan**: campos, etiquetas, textos, roles, validaciones, mensajes de error, comportamiento de Turnstile y de los modos cerrado/abierto, contratos de API, redirecciones y el flujo de borrado con contraseña. Solo cambia la presentación.

## 2. `/register`

### 2.1 Composición
- Reutilizar **el mismo layout inmersivo del login** (misma variante de `AppShell`, mismo `login-hero-full.webp`, mismo scrim ≥ 0.70 bajo texto), sin duplicar código: si la 14a lo dejó acoplado a `/login`, extraer lo mínimo a un componente de layout de acceso compartido. No refactorizar más de lo necesario.
- Texto de bienvenida: **el mismo ya aprobado en el login** («Tu mudanza, más fácil que nunca» + subtítulo). No añadir textos nuevos.
- Tarjeta a la derecha en escritorio; en móvil, titular compacto arriba y tarjeta debajo (igual que login). Un único `<h1>` (el actual del formulario), un único `<main>`.

### 2.2 Estados
- **Modo cerrado:** mensaje existente dentro de la misma tarjeta, estilo `Alert` informativo (`brand-soft` / `blue-900`), sin formulario. Enlace a login visible.
- **Modo abierto:** formulario con los campos actuales; botón primario `bg-blue-800 hover:bg-blue-900`, alto ≥ 48 px, radio 12 px.
- **Errores** (403, 409, 429, validación): `Alert` en estilo `danger`; `role` y `aria-describedby` actuales intactos; la cuenta atrás del 429 sigue como está.
- **Texto de ayuda de contraseña / requisitos:** color `ink-muted` (≥ 4.5:1), sin depender solo del color para indicar estado válido/inválido.
- Enlace "ya tengo cuenta": `blue-900`, subrayado al hover y foco, objetivo ≥ 44 px.

### 2.3 Turnstile (punto delicado)
- El widget vive en un **iframe externo**: no se puede estilar ni auditar con axe. No se modifica su integración ni su configuración funcional.
- A 360 px, la tarjeta no debe provocar scroll horizontal ni recortar el widget. Si el ancho útil es menor que el del widget, resolver por este orden: (a) reducir padding horizontal de la tarjeta en pantallas ≤ 380 px, (b) usar el tamaño del widget que ya soporte la integración (p. ej. flexible/compact) **solo si es un cambio de presentación sin efecto funcional**, (c) si ninguna es viable, parar y preguntar.
- El contenedor del widget con margen vertical suficiente y sin `overflow-hidden` que lo recorte; foco por teclado alcanza el widget sin trampa.
- No se amplía la CSP. Verificar con claves de prueba de Turnstile en `make dev` y, si es posible, en `make pro`.

## 3. `/account`

Usa el shell normal (no inmersivo), con el mismo padding y **ancho fluido** que el resto de pantallas (sin `max-width` global). Tarjetas blancas (radio 16–18 px, borde `line`, sombra suave) sobre `canvas`, en **cuadrícula de 2 columnas** (Datos + Sesión a la izquierda; Cuota + Zona de peligro a la derecha, como en `14c-cuenta-objetivo.png`) cuando el contenido principal mide ≥ 720 px (container query, sin depender del viewport); en estrecho, una columna en el orden: Datos, Cuota, Sesión, Zona de peligro. Las tarjetas no se estiran en alto artificialmente. `<h1>` actual de la pantalla («Cuenta» u otro) y migas actuales del shell.

1. **Datos de cuenta:** tarjeta con icono `user` en círculo `brand-soft`, correo y datos actuales tal cual, etiquetas visibles.
2. **Cuota de análisis:** tarjeta con icono `sparkles`. Se mantienen los textos/valores actuales. Se puede añadir una **barra de progreso visual** derivada de los mismos datos (usada / total) con `aria-hidden` y el texto existente como fuente accesible; si la página ya expone un `progressbar` o equivalente, se conserva su semántica. No inventar umbrales ni colores de alerta nuevos; si ya hay un estado "agotada", usar el estilo `warn`.
3. **Sesión:** botón secundario (borde `blue-800`, texto `blue-900`) «Cerrar sesión» con icono `logout` (`aria-hidden`; nombre accesible sin cambios).
4. **Zona de peligro (borrar cuenta):** tarjeta con borde `danger` y fondo `danger-bg` suave, icono `alert`, texto actual de advertencia, botón de borrar en `danger` (fondo `#A8281F`, texto blanco, ≥ 7:1). El `ConfirmDialog` con contraseña mantiene exactamente su flujo, foco y mensajes; su re-estilizado es de 14m (aquí solo se verifica que sigue funcionando con los tokens nuevos). El campo de contraseña y su error siguen asociados como hoy.
- Estados cargando / error: usar `LiveStatus` y `Alert` existentes con los tokens nuevos; sin skeletons ni animaciones nuevas.
- Sin imágenes decorativas en esta pantalla (es de gestión, no de bienvenida).

## 4. Tests

- **Vitest**: los tests actuales de `register-form`, `register-screen`, `login-form` y `account-page` siguen verdes **sin modificarse**. Añadir: la tarjeta de registro renderiza en modo cerrado y abierto con las mismas etiquetas; barra de cuota es `aria-hidden` y no duplica anuncio; el diálogo de borrado conserva foco y mensajes.
- **axe (Vitest + Playwright)** en `/register` y `/account` a 360/768/1280, sin violaciones. El iframe de Turnstile se excluye de axe solo si ya lo estaba.
- **E2E**: registro cerrado/abierto (con clave de prueba de Turnstile o mock existente), error 409/429, éxito → `/login`; `/account`: ver cuota, cerrar sesión, borrar cuenta con contraseña errónea y correcta. Sin scroll horizontal a 360 px en `/register` con el widget visible.
- **CSP**: `make pro`, consola sin violaciones en `/register` y `/account`; la CSP de `/register` no se amplía.
- Cobertura ≥ 80 %. El fallo conocido `assistant.spec.ts:72` no es de esta fase.

## 5. Plan de commits (rama `feat/spec-14c-registro-cuenta`)

1. `docs: añade spec 14c` + resumen del análisis (estados, ancho de Turnstile).
2. `refactor(auth): layout de acceso compartido entre login y registro` (solo si hace falta; sin cambios visuales en login).
3. `feat(register): diseño inmersivo y estados cerrado/abierto/errores`.
4. `feat(account): tarjetas de datos, cuota, sesión y zona de peligro`.
5. `test: axe, e2e y CSP de register y account` + `docs/pruebas-manuales.md`.

## 6. Pruebas manuales a documentar

- `/register` en 360, 768, 1280 y 1920 px, con y sin widget de Turnstile cargado; sin scroll horizontal ni recorte del widget.
- Modo cerrado y modo abierto (cambiando la configuración pública).
- Navegación solo con teclado en ambas pantallas (foco visible, sin trampas, el widget accesible por Tab).
- `/account`: borrar con contraseña errónea (error asociado y anunciado) y correcta (redirección); cuota con valores bajo/alto/agotado.
- Zoom 200 % y texto ampliado.

## 7. Criterios de aceptación

- [ ] `/register` con el mismo lenguaje visual que `/login`, sin cambios funcionales ni de textos accesibles.
- [ ] Turnstile sigue funcionando y sin recorte a 360 px; CSP de `/register` sin ampliar.
- [ ] `/account` rediseñada; flujo de borrado idéntico; barra de cuota decorativa y accesible.
- [ ] Tests existentes de ambas rutas en verde sin modificar; axe y e2e nuevos en verde.
- [ ] Sin dependencias nuevas, sin `style=""`, sin `data:`, sin iconos fuera de `Icon`.
- [ ] Cobertura ≥ 80 %; `docs/pruebas-manuales.md` actualizado.

## 8. Fuera de alcance / recomendaciones

- Diálogo de borrar cuenta (14m), estados globales de carga/error (14m), asistente (14l, ya hecho).

- Exportación de datos del usuario desde `/account`: no existe; si fuera requisito, spec aparte.
- Fuerza de contraseña como medidor visual: no se añade (sería funcionalidad nueva).
- Si el widget de Turnstile desentona (es un iframe de Cloudflare), valorar más adelante su apariencia (`theme`) como mejora separada.
