# MoveEasy — Revisión de UX y propuesta de navegación

Estado: **propuesta para revisar**. No se ha modificado código. Análisis hecho sobre `frontend/src/app` y `frontend/src/features` en `main` (tras la PR #43).

---

## 1. Pantallas existentes

| # | Ruta | Pantalla | Persistencia |
|---|------|----------|--------------|
| 1 | `/login` | Iniciar sesión | — |
| 2 | `/register` | Registro (Turnstile) | — |
| 3 | `/` | Inicio: email + cuota + 4 tarjetas de acceso | — |
| 4 | `/moves` | Mis mudanzas: crear, renombrar, borrar | API |
| 5 | `/moves/[id]` | Detalle de mudanza: resumen + tarjetas de habitaciones + 4 botones (Planificador, Presupuesto, Estimar cajas, Añadir habitación) | API |
| 6 | `/moves/[id]/rooms/[roomId]` | Habitación: objetos (tabla, filtros), añadir/editar objetos, panel «Analizar fotos», panel de propuesta IA, renombrar/borrar | API (+ propuesta **en memoria**) |
| 7 | `/moves/[id]/packing` | **Plan de cajas** (calculado al vuelo desde el inventario, con etiquetas PDF) | Calculado, no se guarda |
| 8 | `/moves/[id]/budget` | Presupuesto: formulario + resultado + mapa de empresas | API (inputs guardados) |
| 9 | `/moves/[id]/planner` | Planificador: cuestionario inicial → checklist por fases | API |
| 10 | `/analyze` | **Analizar habitación** suelto (foto → objetos), sin mudanza | **Memoria** |
| 11 | `/packing` | **Cajas y materiales** suelto (habitaciones en memoria + alta manual) | **Memoria** |
| 12 | `/account` | Cuenta: perfil, cuota, borrar cuenta | API |
| 13 | `/diagnostics` | Diagnóstico (solo con flag) | — |
| — | Widget | Asistente de chat flotante, global | Sesión |

## 2. Navegación actual

```
Cabecera global (siempre): Inicio · Mudanzas · Analizar habitación · Cajas y materiales · Cuenta · Cerrar sesión

/login ──► /  (Inicio: 4 tarjetas que repiten la cabecera)
              ├─► /moves ─► /moves/[id] ─┬─► rooms/[roomId]   (← Volver a la mudanza)
              │                          ├─► /packing (plan)   (← Volver a la mudanza)
              │                          ├─► /budget           (← Volver a la mudanza)
              │                          └─► /planner          (← Volver a la mudanza)
              ├─► /analyze ─► (AddToPlan) ─► /packing  ← OTRO flujo, en memoria, sin mudanza
              └─► /account
```

Rasgos clave: la cabecera es **plana y global**, no sabe en qué mudanza estás; dentro de la mudanza todo es «hub y radios» (cada subpantalla solo vuelve al detalle). No hay migas, ni «siguiente paso», ni indicador de progreso.

## 3. Acciones, datos de entrada y datos generados por pantalla

| Pantalla | Acciones | Entra | Se genera |
|----------|----------|-------|-----------|
| Inicio | Ir a secciones | — | Cuota de análisis |
| Mis mudanzas | Crear / renombrar / borrar / abrir | Nombre, fecha opcional | Lista |
| Detalle mudanza | Añadir habitación; ir a planificador / presupuesto / cajas / habitación | Nombre y tipo de habitación | m³ totales, pendientes de revisión, tarjetas |
| Habitación | Añadir/editar/borrar objeto; analizar fotos; aceptar/descartar/asignar propuesta; renombrar/borrar | Objetos (catálogo o personalizados), fotos | Propuesta IA (sin guardar), totales, informe de guardado |
| Plan de cajas (mudanza) | Nivel de contenido, filtros, detalle de caja, descargar etiquetas PDF | Nivel (selector) | Cajas por habitación, materiales, contenido estimado |
| Presupuesto | Rellenar, calcular, borrar, ver mapa | Origen/destino, plantas, ascensor, ayudantes, km | Rango de coste, desglose, empresas cercanas |
| Planificador | Crear, editar ajustes, regenerar, marcar tareas, tareas propias | Fecha + cuestionario | Checklist por fases, progreso |
| `/analyze` | Subir foto, añadir a «mi mudanza» (memoria) | Tipo, foto, nombre | Objetos + volumen |
| `/packing` | Quitar habitaciones, añadir a mano, calcular | Nivel + habitaciones | Cajas y materiales |

## 4. Datos que deberían mantenerse al navegar

Hoy hay **cuatro mecanismos** de estado distintos: API, `PlanProvider` (memoria, hasta 6 habitaciones), `ProposalProvider` (propuestas IA en memoria) y estado local de cada página. Lo que se pierde o se pide dos veces:

1. **Mudanza activa**: no existe como concepto. Cada pantalla de la mudanza la recibe por URL, pero la cabecera global, `/analyze` y `/packing` no la conocen.
2. **Fecha de mudanza**: se pide al crear la mudanza, otra vez en el cuestionario del planificador (se precarga, bien) y su relación con el presupuesto no es visible.
3. **Nivel de contenido** (minimalista/normal/abundante): se pregunta en `/packing`, en el plan de cajas y no se reutiliza. Es un dato de la mudanza, no de la pantalla.
4. **Habitaciones analizadas en `/analyze`**: viven solo en memoria; recargar la página las pierde, y no llegan al inventario real (`/moves/[id]/rooms`).
5. **Propuestas IA sin guardar**: se pierden al recargar (hay aviso de salida, pero el análisis ya gastó cuota).
6. **Filtros/nivel del plan de cajas**: se pierden al salir.

Propuesta: persistir en la mudanza (servidor) `content_level` y la «mudanza activa» (última abierta, guardada en `localStorage`/cookie solo como conveniencia, con id validado por la API).

## 5. Flujos redundantes, confusos o poco naturales

| # | Problema | Gravedad |
|---|----------|----------|
| P1 | **Dos «cajas» distintas**: `/packing` (memoria, sin mudanza) y `/moves/[id]/packing` (inventario real). Mismo nombre, resultados distintos, y la cabecera enlaza al primero. | Alta |
| P2 | **Dos «analizar»**: `/analyze` (suelto) y «Analizar fotos» dentro de la habitación (el flujo real). El suelto es una «herramienta de validación de la spec 04» expuesta al usuario final. | Alta |
| P3 | La cabecera mezcla **nivel global** (Cuenta) con **nivel mudanza** (Analizar, Cajas) sin contexto. | Alta |
| P4 | El detalle de mudanza pone 3 botones de destino **dentro de la sección «Habitaciones»**, junto a «Añadir habitación»: acciones de otro nivel mezcladas, sin orden ni dependencia. | Media |
| P5 | **El orden del negocio no se ve**: Habitaciones → Cajas → Presupuesto → Planificador aparecen como botones iguales; Planificador va primero. | Alta |
| P6 | Inicio es un menú que **repite la cabecera**; no resume el estado de la mudanza ni orienta a la siguiente acción. | Media |
| P7 | Crear una mudanza deja al usuario en la lista; tiene que buscar y abrir la recién creada. | Media |
| P8 | Para llegar a un objeto: Mudanzas → Mudanza → Habitación; para ir a otra habitación hay que volver. Sin conmutador. | Media |
| P9 | Presupuesto y plan de cajas dependen del inventario pero no avisan antes («no hay objetos») sino al entrar. | Media |
| P10 | Planificador: cuestionario largo antes de ver nada; presupuesto: formulario largo. Sin indicar «por qué» ni «cuánto falta». | Baja |
| P11 | Asistente flotante global sin contexto de pantalla visible. | Baja |

## 6. Fusionar, dividir, eliminar

- **Eliminar `/packing` (suelto)** y la sección «Cajas y materiales» de la cabecera. Su valor (cálculo rápido sin cuenta de objetos) queda cubierto por el plan de cajas de la mudanza. El alta manual de habitación (`ManualRoomForm`) se absorbe en «Añadir habitación».
- **Eliminar `/analyze` (suelto)** del menú. El análisis solo ocurre en una habitación. (Mantener la ruta tras flag de diagnóstico si se quiere para calibración.)
- **Fusionar «Mis mudanzas» y «Detalle»** en un único selector: la lista pasa a ser un conmutador (desplegable/página) y el detalle es el panel de trabajo.
- **Fusionar «Inicio» con el resumen de la mudanza activa** (la tutoría de «Nueva mudanza» solo cuando no hay ninguna).
- **Dividir el detalle de mudanza** en pestañas/pasos con un «stepper» (ver §8).
- **Dividir `/budget`** en «Preguntas» y «Resultado + mapa» (el resultado ya se calcula tras guardar; la vista debería priorizarlo si existe).
- **Mantener sin cambios** `/account`, `/login`, `/register`, `/diagnostics`.

## 7. Encaje con el flujo de negocio solicitado

| Nodo del diagrama | Hoy | Brecha |
|-------------------|-----|--------|
| LOGIN | OK | — |
| INICIO (resumen / tutorial) | Menú de tarjetas | Falta resumen y tutorial |
| MI MUDANZA (nueva/selección/edición) | `/moves` + detalle | Falta «mudanza activa» persistente |
| HABITACIONES | Tarjetas dentro del detalle | Mezcladas con acciones de otros pasos |
| ANÁLISIS HABITACIÓN | Panel dentro de la habitación **y** `/analyze` suelto | Duplicado |
| OBJETOS | Tabla en la habitación | Bien; falta distinguir «Objetos» de «Análisis» visualmente |
| CAJAS Y MATERIALES | `/moves/[id]/packing` **y** `/packing` suelto | Duplicado; nivel no persistido |
| PRESUPUESTO | `/moves/[id]/budget` | Sin conexión visible con cajas |
| PLANIFICADOR | `/moves/[id]/planner` | Aparece primero, no último; no «recopila» lo anterior |

Nota sobre «PLANIFICADOR recopila preguntas anteriores»: hoy el planificador tiene su propio cuestionario (fecha + banderas) y el presupuesto el suyo (origen/destino, plantas…). Solo se comparte la **fecha** (precargada). Para cumplir el objetivo de negocio habría que decidir qué respuestas del presupuesto alimentan el planificador (p. ej. ascensor, plantas, ayudantes, empresa vs. por cuenta propia). Eso es un cambio de **spec 09/11**, no solo de interfaz (ver §10).

## 8. Propuesta de navegación mejorada

### 8.1 Estructura

Dos niveles: **global** (cuenta) y **mudanza** (flujo guiado). La mudanza activa se muestra siempre en cabecera.

```
[Cabecera]  MoveEasy · ▾ Mudanza activa: «Piso Madrid»   · Cuenta · Cerrar sesión
            (si no hay ninguna: «Crear mi primera mudanza»)

/login ─► /                 INICIO
            ├─ sin mudanzas  → tutorial 3 pasos + CTA «Nueva mudanza»
            └─ con mudanza   → resumen de estado + «Siguiente paso recomendado»

/moves                      MI MUDANZA: seleccionar / crear / editar / borrar
   └ crear ─► redirige a /moves/[id]/rooms  (P7)

/moves/[id]                 Stepper horizontal (en móvil: lista vertical):
   1 Habitaciones ─► 2 Cajas y materiales ─► 3 Presupuesto ─► 4 Planificador
```

### 8.2 Rutas propuestas

| Paso | Ruta | Contenido |
|------|------|-----------|
| 1 | `/moves/[id]/rooms` | Lista/alta/edición de habitaciones + total m³ y pendientes |
| 1a | `/moves/[id]/rooms/[roomId]` | **Objetos** (tabla, alta, personalizados) + pestaña **Analizar con IA** (fotos → propuesta) |
| 2 | `/moves/[id]/packing` | Cajas y materiales (única versión), nivel de contenido persistido |
| 3 | `/moves/[id]/budget` | Preguntas → resultado → mapa |
| 4 | `/moves/[id]/planner` | Resumen de respuestas previas + preguntas que falten → checklist |
| — | `/moves/[id]` | Redirige al paso actual o muestra resumen (equivale al «Inicio» de esa mudanza) |
| — | `/account` | Perfil, cuota, borrado |

Rutas a retirar del menú: `/analyze`, `/packing`. Posible redirección `/analyze → /moves`, `/packing → /moves/[active]/packing`.

### 8.3 Reglas de navegación

1. **Stepper persistente** dentro de `/moves/[id]/*` con estado por paso: ✔ completado · ● en curso · ○ pendiente · 🔒 bloqueado con motivo («Añade objetos para calcular cajas»). Siempre con texto, no solo color (WCAG).
2. **Botón «Siguiente: …»** al final de cada paso, y «Anterior».
3. **Migas** `Mudanzas › Piso Madrid › Habitaciones › Salón`.
4. **Conmutador de habitaciones** (pestañas o desplegable) dentro de la habitación.
5. **Dependencias**: Cajas ← objetos (al menos uno). Presupuesto ← cajas/volumen. Planificador ← fecha (+ presupuesto opcional). Los pasos bloqueados explican qué falta y enlazan a él.
6. **Mantener al navegar**: mudanza activa, nivel de contenido, fecha, respuestas del presupuesto, última habitación abierta.
7. **Guarda de cambios**: ya existe (`NavigationGuard`); ampliarla al cambio de paso del stepper y proponer **guardar la propuesta IA como borrador** en servidor para no perderla al recargar (decisión de producto, ver §10).
8. **Asistente**: mantenerlo global, pero abierto desde el contexto de cada paso (ya existe `openWith`).

### 8.4 Pantalla Inicio

- **Sin mudanza**: tutorial de 3 pasos (Crea → Añade habitaciones y fotos → Calcula y planifica) + botón primario «Nueva mudanza».
- **Con mudanza**: tarjeta de resumen (nombre, fecha, días restantes, m³, objetos pendientes de revisión, cajas estimadas, rango de presupuesto, % checklist) y un único CTA «Continuar: <siguiente paso>». Cuota de análisis en lateral. Lista breve de otras mudanzas.

### 8.5 Ejemplo de wireframe (detalle de mudanza)

```
Mudanzas › Piso Madrid                                   [Renombrar] [Borrar]
┌──────────────┬──────────────┬──────────────┬──────────────┐
│ ✔ 1 Habitac. │ ● 2 Cajas    │ ○ 3 Presup.  │ ○ 4 Planific.│
│  4 hab · 120 │  36 cajas    │  pendiente   │  pendiente   │
└──────────────┴──────────────┴──────────────┴──────────────┘
[ contenido del paso activo ]
                                         [← Anterior] [Siguiente: Presupuesto →]
```

## 9. Impacto estimado y orden de implementación

Cada punto sería una PR pequeña con su spec (regla 1 de CLAUDE.md).

| Fase | Cambio | Riesgo |
|------|--------|--------|
| A | Spec nueva `12-ux-navigation` (rutas, stepper, reglas, AC) | Bajo |
| B | Retirar `/analyze` y `/packing` del menú + redirecciones; absorber `ManualRoomForm` | Medio: hay tests (`analyze.test`, `packing.test`) que habría que reescribir o eliminar, y `PlanProvider` desaparece |
| C | Cabecera con mudanza activa y migas | Bajo |
| D | Stepper y botones Anterior/Siguiente en `/moves/[id]/*`; ruta `/rooms` | Medio |
| E | Inicio con resumen: necesita **endpoint de resumen agregado** (o 3 llamadas ya existentes) | Medio |
| F | Persistir `content_level` en la mudanza (migración + API) | Medio (backend) |
| G | Presupuesto → planificador compartiendo preguntas | Alto (cambia specs 09 y 11) |
| H | Borrador de propuesta IA en servidor | Medio (backend, privacidad: nunca guardar fotos) |

Recomendación: **A → C → D → B → E**, dejando F, G y H para una segunda iteración.

## 10. Decisiones que necesito de ti

1. ¿Eliminamos `/analyze` y `/packing` sueltos, o quieres conservar un «cálculo rápido» sin mudanza (modo invitado)?
2. ¿«Mudanza activa» = última abierta (conveniencia local) o un campo en el servidor?
3. ¿Stepper **obligatorio** (pasos bloqueados) o **orientativo** (todo accesible, con recomendación)? Yo recomiendo orientativo con avisos, para no frustrar a quien ya tiene datos.
4. ¿El planificador debe reutilizar preguntas del presupuesto (G)? Si sí, ¿cuáles?
5. ¿Las propuestas de IA se guardan como borrador en servidor (H) o seguimos con memoria + aviso?
6. ¿Orden definitivo: Cajas → Presupuesto → Planificador (como en tu diagrama)? Hoy el botón del Planificador aparece primero.

## 11. Riesgos OWASP de la propuesta

- **A01 Control de acceso**: la «mudanza activa» guardada en el cliente solo es una pista; toda petición sigue validando la propiedad en la API (404 si no es del usuario). Las redirecciones de rutas antiguas no deben aceptar ids arbitrarios sin comprobar.
- **A04 Diseño inseguro / A02 Datos sensibles**: si se guardan borradores de propuesta IA (H) no guardar fotos (spec 01); solo objetos. El resumen de Inicio no debe incluir datos de otras cuentas.
- **A05 Configuración**: redirecciones (`/analyze`, `/packing`) con rutas internas fijas, sin parámetro `next` libre (open redirect). Reutilizar `safeNext` del login.
- **A03 Inyección/XSS**: nombres de mudanza/habitación en cabecera y migas se renderizan como texto (React), nunca como HTML.
- **A07 Autenticación**: el cambio de nav no debe exponer el menú de mudanza en `/login` ni `/register`; `RequireAuth` se mantiene en el layout privado.
- **Accesibilidad (WCAG AA)**: stepper como `<nav aria-label>` con `aria-current="step"`, estado en texto, foco al contenido tras navegar (ya existe en `AppShell`).
