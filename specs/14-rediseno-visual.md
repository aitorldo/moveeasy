# Spec 14 — Rediseño visual de MoveEasy (marco y plan por fases)

> Documento marco. Cada fase tiene su propia spec (`14a`, `14b`…) y se implementa en su propia rama con commits pequeños. Esta spec NO se implementa directamente: define reglas comunes, orden de fases y criterios globales.

## 1. Objetivo

Llevar la interfaz actual (funcional, accesible, con utilidades Tailwind `slate/blue/amber/green/red` sin tokens) al estilo visual de la maqueta: azul de marca, navy profundo, superficies claras azuladas, tarjetas redondeadas, tipografía Plus Jakarta Sans, iconos de línea y fotografía real en el login.

**Sin cambiar funcionalidad, rutas, contratos de API, textos accesibles ni comportamiento.** Es un rediseño de presentación.

## 2. Reglas comunes a todas las fases

1. **Respetar el flujo real** (5 pasos, orientativos, nunca bloqueantes): 1 Datos de la mudanza `/moves/[id]/details`, 2 Habitaciones `/rooms` (+ `/rooms/[roomId]` con pestañas Objetos / Analizar con IA), 3 Cajas y materiales `/packing`, 4 Presupuesto `/budget` (3 escenarios + elegir escenario), 5 Planificador `/planner`; además Inicio `/`, `/moves`, `/account`, `/login`, `/register` y el asistente global. **Las maquetas antiguas muestran 4 pasos: no son referencia del flujo, solo del estilo.**
2. **No inventar funcionalidad.** Si algo de la maqueta no existe en la app (p. ej. elementos decorativos con datos), no se implementa; se anota en "Recomendaciones" de la fase.
3. **CSP estricta intacta**: `style-src 'self'` (sin atributos `style=""`, sin librerías que los escriban, sin `next/image` con `fill`), `img-src 'self' blob:` (sin `data:`), `font-src 'self'`. No se relaja ninguna directiva.
4. **Sin dependencias nuevas** (ni de iconos, ni de animación, ni de UI).
5. **Accesibilidad**: contraste AA (4.5:1 texto, 3:1 componentes UI y foco), foco visible, objetivos táctiles ≥ 44 px, `prefers-reduced-motion` respetado. El anillo de foco naranja de la maqueta (`#F5A524`, ~2:1 sobre blanco) **no se usa**.
6. **Tests**: se mantienen los roles y textos exactos que consultan los tests actuales. Cualquier cambio de texto visible requiere actualizar test y justificarlo en el commit. Cobertura ≥ 80 %. axe en Vitest y Playwright (360 / 768 / 1280).
7. **Iconos e imágenes**: iconos = SVG inline (componente `Icon`, fase 14b), sin librería. Imágenes decorativas = renders WebP del pack visual (fase 14b), solo decorativas, nunca portadoras de datos. Cada fase posterior los consume; no se añaden assets nuevos sin pasar por 14b.
8. **Tokens, no valores sueltos**: desde 14a los colores se consumen por nombre semántico o por la escala redefinida; no se añaden hex nuevos en componentes.
9. **Cada fase**: rama `feat/spec-14X-…`, ~4–6 commits, actualización de `docs/pruebas-manuales.md`, y verificación con `make pro` además de `make dev`.

## 3. Fases

| Fase | Contenido | Pantallas |
|---|---|---|
| **14a** | Tokens de color globales + tipografía + foco + **Login** (foto de fondo) | global, `/login` |
| **14b** | Biblioteca visual: iconos SVG (`Icon`), imágenes decorativas (renders WebP) y componente `DecorativeImage`; sustitución de glifos Unicode | global |
| 14c | Registro y cuenta (reutilizan layout de acceso) | `/register`, `/account` |
| 14d | Shell de la app: cabecera, selector de mudanza, navegación inferior móvil / lateral web, botón del asistente | `AppShell` |
| 14e | Inicio y listado de mudanzas | `/`, `/moves` |
| 14f | Paso 1 — Datos de la mudanza | `/moves/[id]/details` |
| 14g | Paso 2 — Habitaciones y detalle (pestañas Objetos / IA) | `/rooms`, `/rooms/[roomId]` |
| 14h | Paso 3 — Cajas y materiales | `/packing` |
| 14i | Paso 4 — Presupuesto (3 escenarios, elegir) | `/budget` |
| 14j | Paso 5 — Planificador | `/planner` |
| 14k | Asistente global, modales, estados vacíos/errores, pasada final de QA visual | transversal |

Orden y dependencias: 14a → 14b → 14d → resto. 14c (registro/cuenta) puede ir en cualquier momento tras 14b.

## 4. Sistema de diseño (referencia común)

Definido y aplicado en 14a; valores de marca actualizados por 14b-bis (`14b-bis-paleta-marca-identidad.md` §2). Resumen:

- Marca: `blue-800 #2863EB`, hover `blue-900 #1D4ED8`, navy `blue-950 #0F2D5B`.
- Superficies: lienzo `slate-50 #F5F8FD`, tarjetas blancas, líneas `slate-200 #DCE6F6`.
- Texto: `slate-900 #1B2B4B`, secundario `slate-600 #475673`.
- Estados: ok `#177A4D / #DDF4E8`, aviso `#8A5A00 / #FFF1CF`, peligro `#A8281F / #FDE4E1`.
- Radios: controles 12 px, tarjetas 16–18 px, píldoras 999 px.
- Tipografía: Plus Jakarta Sans (400/500/600/700/800), autoalojada.

## 5. Criterios de aceptación globales (al cerrar 14k)

- Ninguna pantalla conserva colores fuera del sistema (revisión con búsqueda de hex y de `amber-/green-/red-` sin remapear).
- Suite completa en verde (salvo el fallo conocido `assistant.spec.ts:72`, que no se toca aquí).
- axe sin violaciones en las 3 anchuras para todas las rutas.
- `make pro` sin violaciones de CSP en consola.
- Revisión manual en 360, 768 y 1280 px.

## 6. Recomendaciones fuera de alcance (no implementar sin decisión)

- Versión de la foto del login a ≥ 2000 px de ancho para pantallas grandes.
- Añadir `/moves/[id]/details` a `field_help.json` (no tiene ayuda contextual).
- Actualizar la spec 12, que aún habla de 4 pasos.
- Modo oscuro: no incluido en este rediseño.
- Los renders del pack visual tienen resolución baja (120–600 px de ancho). Para uso a pantalla grande regenerarlos a ≥ 1200 px.
