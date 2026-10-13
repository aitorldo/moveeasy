# Spec 13 — Datos de la mudanza unificados y decisión en el presupuesto

| | |
|---|---|
| **Versión** | v1.0 (implementada; ver «Decisiones durante la implementación») |
| **Estado base** | `main` con la spec 12 (navegación) fusionada hasta la fase F2 |
| **Depende de** | spec 09 (planificador), spec 11 y 11b (presupuesto y mapa), spec 12 (navegación; esta spec es su «iteración 2» de `MoveProfile`), `docs/ux-situacion-actual.md` |
| **Rama** | `feat/spec-13-datos-mudanza-decision` |
| **Nº de spec** | Se asume 13. Si ya existe un 13 en `specs/`, usa el siguiente libre y renombra este archivo. |

## 1. Problema

El análisis `ux-situacion-actual.md` confirma tres incoherencias que esta spec resuelve:

1. **La fecha de la mudanza se pide dos veces y no se sincroniza** (A1). `Move.move_date` se fija solo al crear y no se puede editar; el cuestionario del planificador pregunta otra fecha distinta.
2. **Preguntas duplicadas** (A2, §5.2). Ascensores y municipios se piden en el presupuesto y otra vez en el planificador (ascensor origen/destino, cambio de municipio).
3. **El presupuesto no recoge ninguna decisión** (§14.3). Muestra tres escenarios, pero «cómo me mudo» se vuelve a preguntar en el planificador (`moving_mode`) sin relación con lo que el usuario vio.

## 2. Objetivos y no objetivos

**Objetivos**

- Una única fuente de verdad por mudanza para: fecha, origen y destino (municipio, planta, ascensor) y modo de mudanza.
- La fecha de la mudanza pasa a ser editable.
- El usuario puede **elegir un escenario** en el presupuesto, y esa elección alimenta el planificador.
- Presupuesto y planificador dejan de preguntar lo que ya se sabe, y avisan cuando los datos cambian después de haber generado algo.

**No objetivos** (ver también §11)

- Ningún rediseño visual. Se usan los componentes y clases actuales.
- Ningún cálculo del presupuesto cambia. Elegir un escenario no modifica importes.
- No se cambia el motor de reglas del planificador, solo sus entradas.

## 3. Decisiones tomadas (revisables en el análisis previo)

| # | Decisión |
|---|---|
| D1 | `Move.move_date` es la única fecha. El planificador deja de preguntar la suya y la lee de la mudanza. |
| D2 | Los datos compartidos pasan a **columnas nuevas y opcionales de la tabla `Move`**, sin tabla nueva. `MoveProfile` queda como objeto de valor del dominio y como recurso de la API (`/profile`), no como tabla. Los datos que solo usa un módulo se quedan en ese módulo. |
| D3 | Compartidos: fecha, municipio/planta/ascensor de origen y destino, escenario elegido y modo de mudanza. Solo presupuesto: ayudantes y distancia. Solo planificador: vivienda actual, mascotas, niños, trastero. |
| D4 | «Cambio de municipio» del planificador **se deriva** (origen distinto de destino) cuando ambos municipios existen. Si faltan, el planificador lo sigue preguntando como hoy. |
| D5 | El modo de mudanza efectivo sale del escenario elegido: `empresa con embalaje` y `empresa solo transporte` dan «con empresa»; `por tu cuenta` da «por tu cuenta». Si no hay escenario elegido, se usa el modo que el usuario indique en el planificador, guardado en el perfil. |
| D6 | ~~No es un quinto paso~~ **Revisada (2026-10-13, a petición del autor):** «Datos de la mudanza» (`/moves/[id]/details`) es el **primer paso** del flujo, antes de Habitaciones: **cinco pasos**, igual de orientativos. Crear una mudanza aterriza en él. Completado = fecha, origen y destino indicados. |
| D7 | Sin relleno masivo de datos: las columnas nuevas de `Move` nacen vacías y el perfil se resuelve leyendo primero esas columnas y, si falta un campo, las fuentes antiguas (§4.2). Las columnas antiguas no se borran. |
| D8 | Cambiar datos compartidos **no** regenera nada solo. Si ya existe un planificador, se avisa y el usuario decide (reutiliza `dry_run` y regenerar). |
| D9 | Concurrencia: última escritura gana, documentado. Es una cuenta de un solo usuario. |

## 4. Modelo de datos

### 4.1 `MoveProfile` (objeto de valor sobre columnas nuevas de `Move`)

```
MoveProfile
  move_id            (es el propio Move; la propiedad del usuario ya la cubre Move)
  move_date          date | null        -> se guarda en Move.move_date (no se duplica)
  origin             { municipality | null, floor | null, has_elevator | null }
  destination        { municipality | null, floor | null, has_elevator | null }
  chosen_scenario    enum | null        -> los tres identificadores que ya usa la spec 11
  moving_mode        "company" | "self" | null   -> explícito, solo si no hay escenario
  updated_at
Derivados (solo lectura, no se guardan)
  effective_moving_mode   = modo del escenario elegido, si no moving_mode
  municipality_changed    = origin.municipality != destination.municipality, si ambos existen
```

Los tipos de `municipality`, `floor` y `has_elevator` **reutilizan exactamente** los del presupuesto (spec 11). Los nombres reales se mapean en el §0.

Cada campo es una columna nueva y **opcional** de la tabla `Move` (por ejemplo `origin_municipality`, `origin_floor`, `origin_has_elevator`, lo mismo para destino, más `chosen_scenario` y `moving_mode`), con la convención de nombres de `Move` y sin tabla nueva. `updated_at` es el de `Move` si ya existe. El borrado en cascada y la comprobación de propiedad no cambian, porque ya los cubre `Move`.

### 4.2 Resolución con fuentes antiguas (D7)

Para cada campo, el valor efectivo es el primero que exista:

| Campo | Orden de resolución |
|---|---|
| Fecha | `Move.move_date`, luego la fecha guardada en el planificador |
| Origen y destino (municipio, planta, ascensor) | columnas de `Move`, luego `budget/inputs`; para ascensores, si tampoco hay presupuesto, los del planificador |
| Modo de mudanza | escenario elegido, luego `moving_mode` de `Move`, luego el modo del planificador |

Si `Move.move_date` y la fecha del planificador existen y difieren, **gana la de la mudanza** y el planificador lo avisa como dato cambiado (§7.4).

Al guardar desde la nueva pantalla, o desde el presupuesto o el planificador, los campos compartidos se escriben **solo** en las columnas nuevas de `Move` (la fecha en `Move.move_date`). Las columnas antiguas de presupuesto y planificador quedan como respaldo de lectura, sin borrarse.

## 5. API

Todos los endpoints exigen sesión y devuelven 404 si la mudanza no es del usuario, igual que el resto.

| Método y ruta | Qué hace |
|---|---|
| `GET /api/v1/moves/{move_id}/profile` | Perfil resuelto (§4.2) más los derivados. Funciona aunque nunca se haya guardado nada. |
| `PATCH /api/v1/moves/{move_id}/profile` | Cambio parcial de cualquier campo del §4.1. `move_date` escribe en `Move`. Un valor `null` borra el campo. Valida con las mismas reglas de municipio, planta y fecha que ya usan presupuesto y planificador. |

Cambios compatibles hacia atrás:

- `PUT .../budget/inputs` y `PUT .../planner` siguen aceptando los campos compartidos, pero los reenvían al perfil y se marcan como obsoletos en el esquema OpenAPI.
- `GET .../budget` (cálculo) **no cambia** de contrato. Sus entradas se leen del perfil resuelto.
- `POST /moves` sigue aceptando `move_date` opcional.
- `PATCH /moves/{id}` sigue editando solo el nombre.

Códigos de error nuevos, con el mismo patrón que los existentes: escenario no válido y fecha no válida. Ambos tienen mensaje en español en `lib/api/errors.ts`.

## 6. Backend (Clean Architecture)

- **Dominio:** objeto de valor `MoveProfile` (parte del agregado `Move`), objetos de valor reutilizados del presupuesto, y la regla de resolución del §4.2 como función pura.
- **Aplicación:** casos de uso `GetMoveProfile` y `UpdateMoveProfile`, más un puerto de lectura `ProfileReader` que consumen presupuesto y planificador para obtener los datos compartidos. Presupuesto y planificador dejan de leer esos campos de sus propios repositorios.
- **Infraestructura:** ampliar el modelo de persistencia y el repositorio de `Move` con las columnas nuevas, con una migración que solo añade columnas nullable (sin relleno de datos y sin tabla nueva).
- **Interfaz:** router de perfil con esquemas Pydantic. Regenerar los tipos del frontend con `openapi-typescript`.
- Las herramientas del asistente (spec 07b y 07c) siguen operando con `resolve_move`. No deben cambiar ni romperse. Que el asistente conozca el perfil queda para una spec posterior.

## 7. Frontend

Se usan los componentes y clases actuales. No se introduce ningún sistema de diseño nuevo.

### 7.1 Pantalla «Datos de la mudanza» (`/moves/[id]/details`)

- Secciones: **Fecha**, **Origen** (municipio con el combobox existente, planta, ascensor), **Destino** (igual) y **Cómo te mudas**.
- **Cómo te mudas:** si hay escenario elegido, se muestra de solo lectura con el enlace «Cambiar en Presupuesto». Si no hay, se muestra un selector «Con empresa / Por tu cuenta».
- Un solo botón «Guardar», con el aviso de cambios sin guardar existente (`useUnsavedGuard`), mensaje anunciado con `LiveStatus` y errores por código con `Alert`.
- Acceso: nueva entrada «Datos de la mudanza» en el desplegable del selector de mudanza y botón «Editar datos» en las tarjetas de resumen del presupuesto y el planificador. Se vuelve al paso de origen con el mecanismo `?next=` seguro que ya existe (`safeNext`).
- Migas: `Mudanzas › {mudanza} › Datos de la mudanza`. En móvil, `‹ {mudanza}`.
- Estados: cargando, error con «Reintentar», 404 → «Mudanza no encontrada», y primera vez con campos vacíos y una frase de qué se usará cada dato.

### 7.2 Presupuesto

- El formulario conserva solo **ayudantes** y **distancia**. Origen y destino se muestran en una tarjeta de resumen de solo lectura con «Editar datos».
- Si faltan origen o destino, no se calcula y se muestra un estado vacío con enlace a «Datos de la mudanza». Los pasos del stepper no se bloquean.
- Cada tarjeta de escenario tiene el botón **«Elegir este escenario»**. El elegido se marca como «Elegido» y puede cambiarse o quitarse («Quitar elección»). Guarda con `PATCH .../profile`.
- La elección no cambia ningún importe ni aviso.

### 7.3 Planificador

- El cuestionario **deja de preguntar** fecha, ascensores y cambio de municipio cuando el perfil los tiene. Se muestran en una tarjeta de solo lectura con «Editar datos».
- Conserva sus preguntas propias: vivienda actual, mascotas, niños y trastero.
- «Cómo te mudas» se muestra derivado del escenario elegido (con enlace a Presupuesto) o como pregunta si no hay escenario (D5).
- Primera vez sin fecha: el cuestionario no deja crear el planificador y enlaza a «Datos de la mudanza».

### 7.4 Avisos de datos cambiados

Si existe planificador y los datos compartidos efectivos difieren de los usados al generarlo (fecha, ascensores, municipios o modo), el planificador muestra un `StepNotice`: «Los datos de la mudanza han cambiado desde que creaste el planificador». Con el botón «Revisar y regenerar», que usa `dry_run` para mostrar el efecto y luego el regenerar existente. No se regenera nada sin confirmación del usuario. Comparar con lo ya guardado en el planificador; no añadir estado nuevo si no hace falta (confirmarlo en el §0).

### 7.5 Inicio y estado de los pasos

- Inicio: el bloque de presupuesto muestra «Elegido: {escenario} · {rango}» cuando hay elección. El CTA «Continuar: …» no cambia de lógica.
- `deriveStepStates` y `recommendedStep` (`lib/navigation/steps.ts`) leen del perfil si «datos completos» forma parte de sus reglas. Mantener sus pruebas y añadir casos.
- **No añadir peticiones duplicadas** (§4.3 del análisis). El perfil se carga una vez en `MoveFlowProvider` y las pantallas lo consumen de ahí. Inicio lo pide en su carga en paralelo solo si el flujo no lo ha cargado.

### 7.6 Textos nuevos (español)

Los de las pantallas se ajustan al tono actual. Nombres de pasos sin cambios: Habitaciones, Cajas y materiales, Presupuesto, Planificador. El nombre de la pantalla nueva es **«Datos de la mudanza»**, sin variantes.

## 8. Lo que no puede romperse (§13 del análisis)

Seguridad de sesión (token solo en memoria, `safeNext`), control de acceso por usuario (404 a lo ajeno, nunca fiarse de ids guardados), privacidad de fotos, cuotas visibles, accesibilidad AA con tests axe en cada pantalla, el flujo guiado de la spec 12, redirecciones antiguas (`/packing`, `/analyze`), aviso de cambios sin guardar, etiquetas PDF y avisos del presupuesto, CSP sin estilos en línea nuevos y la suite de tests existente.

## 9. Plan de commits

Un commit por bloque, para poder probar cada parte. Si Claude Code necesita partir alguno, que lo haga y lo diga.

1. `docs`: esta spec en `specs/` y el resumen del análisis previo (§0) en la descripción de la rama. Sin código.
2. `feat(profile)` backend: dominio, resolución del §4.2, columnas nuevas en `Move` con su migración y tests unitarios.
3. `feat(profile)` API: endpoints del §5, lectura del perfil desde presupuesto y planificador con compatibilidad, tipos OpenAPI y tests de integración (incluido 404 a ajenos).
4. `feat(profile)` frontend: cliente, tipos, perfil en `MoveFlowProvider`, pantalla «Datos de la mudanza» y entrada en el selector.
5. `feat(profile)` frontend: presupuesto (resumen, elegir escenario), planificador (solo lectura, avisos de cambios), Inicio y estado de pasos.
6. `test/docs`: E2E, axe, sección nueva en `docs/pruebas-manuales.md`, índice de specs y README.

## 10. Pruebas

**Automáticas**

- Resolución del §4.2 con todas las combinaciones de campos presentes o ausentes, incluida la fecha en conflicto.
- `PATCH` parcial, borrado con `null`, validaciones, 404 para mudanzas ajenas y 401 sin sesión.
- Compatibilidad: `PUT budget/inputs` y `PUT planner` con el contrato antiguo siguen funcionando y escriben en el perfil.
- El cálculo del presupuesto devuelve **los mismos importes** antes y después con los mismos datos (prueba de regresión).
- Frontend: pantalla de datos (estados, cambios sin guardar, errores por código), elegir y quitar escenario con MSW, planificador sin preguntas duplicadas, aviso de datos cambiados y botón «Revisar y regenerar».
- Número de peticiones: ningún `GET profile` repetido al navegar entre pasos (comprobarlo con un contador en el test).
- axe en la pantalla nueva y en las modificadas.
- E2E: crear mudanza sin fecha → «Datos de la mudanza» con fecha, origen y destino → Presupuesto, elegir escenario → Planificador sin las preguntas duplicadas y con el modo derivado → cambiar la fecha → aviso en el planificador.

**Manuales** (añadir a `docs/pruebas-manuales.md`)

1. Mudanza con datos antiguos (presupuesto y planificador ya rellenos): la pantalla de datos muestra los valores resueltos y no se pierde nada.
2. Cambiar la fecha y comprobar Inicio, lista de mudanzas y aviso del planificador.
3. Elegir «por tu cuenta», abrir el planificador y ver el modo derivado. Quitar la elección y ver que el planificador vuelve a preguntar.
4. Dejar sin origen o destino y ver el estado vacío del presupuesto con su enlace.
5. En móvil, repetir 2 y 3 y comprobar que el botón «Editar datos» y los enlaces se alcanzan sin scroll horizontal.
6. Cerrar sesión y comprobar que no queda nada del perfil en el navegador.

## 11. Fuera de alcance

- Rediseño visual del frontend (maqueta aparte).
- Eliminar las columnas antiguas (spec posterior, cuando el perfil lleve un tiempo estable).
- Que el asistente conozca el perfil o recomiende un escenario.
- Persistir la conversación del asistente.
- Recordatorios, notificaciones y exportación a calendario.
- Nuevas preguntas en el perfil (mascotas, niños y similares siguen siendo del planificador).

## 12. Criterios de aceptación

- [x] La fecha, el origen y el destino se piden una sola vez y se pueden editar.
- [x] El usuario puede elegir y quitar un escenario, y el planificador deriva el modo de mudanza de esa elección.
- [x] Si los datos cambian con un planificador ya creado, hay aviso y nunca regeneración automática.
- [x] Ningún importe del presupuesto cambia.
- [x] Los contratos antiguos de presupuesto y planificador siguen funcionando.
- [x] Sin peticiones duplicadas nuevas; seguridad, privacidad y accesibilidad intactas.
- [x] Tests, lint y CI en verde; documentación, OpenAPI y `docs/pruebas-manuales.md` actualizados.

## 0. Análisis previo obligatorio (hacerlo antes de escribir código)

Claude Code debe analizar el repositorio y entregar un resumen breve con:

1. **Mapeo de nombres reales:** campos de `Move`, `budget/inputs` (municipio, planta, ascensor, ayudantes, distancia), los tres identificadores de escenario de la spec 11, la entidad y los ajustes del planificador (`moving_mode`, ascensores, cambio de municipio, fecha) y cómo se llaman en el esquema OpenAPI.
2. **Validaciones existentes** de fecha, municipio y planta para reutilizarlas tal cual.
3. **Qué guarda el planificador al generarse** (¿una copia de sus ajustes?). Decide con eso cómo detectar «datos cambiados» sin estado nuevo (§7.4).
4. **Dónde se lee hoy cada dato compartido** en `buildMoveSummary`, `deriveStepStates`, `recommendedStep` y las herramientas 07b/07c del asistente.
5. **Persistencia y migraciones:** convención de nombres de migraciones y de columnas de `Move`. Comprueba que añadirle columnas opcionales es viable: que `Move` no tenga restricciones que lo desaconsejen y que ningún otro módulo escriba en esa tabla. Si hay una razón de peso para una tabla aparte, para y propónla antes de implementar.
6. **Frontend:** cómo cargan hoy `MoveFlowProvider` y `useMoveSummary`, y qué componentes reutilizar (`Field`, `Alert`, `LiveStatus`, `MunicipalityCombobox`, `StepNotice`, `useUnsavedGuard`).

Si algo del diseño no encaja con el código real, **parar y preguntar** antes de implementar, proponiendo la alternativa más pequeña.

## Decisiones durante la implementación

- **D6 revisada (cinco pasos).** «Datos de la mudanza» pasa a ser el paso 1 del stepper (antes de Habitaciones). Consecuencias: `STEP_ORDER` tiene 5 pasos y el stepper móvil dice «Paso N de 5»; «Anterior» de Habitaciones lleva a Datos y «Siguiente» de Datos a Habitaciones; el desplegable de la cabecera lo lista como primer paso (ya no hay entrada aparte); `/moves/[id]` redirige a Datos mientras falten fecha, origen o destino y, con el perfil sin cargar, no recomienda ese paso; crear una mudanza aterriza en `/moves/[id]/details`; «Continuar: Datos de la mudanza» en Inicio. `deriveStepStates` y `recommendedStep` sí cambian con esto (regla del paso 1); el resto de reglas, no. El paso nunca bloquea.
- **`budget_inputs` es `NOT NULL`** en municipios, plantas y ascensores y el cálculo exige esa fila, así que el
  formulario reducido (ayudantes y distancia) no puede crearla sin esos datos. Decisión: **`PUT budget/inputs` hace
  doble escritura**: los datos compartidos van a las columnas nuevas de `Move` (fuente de verdad) y se dejan también
  en `budget_inputs` como respaldo; el formulario nuevo reenvía origen y destino leídos del perfil. No se toca el
  esquema de `budget_inputs`. Consecuencia (límite conocido): un campo borrado con `null` en el perfil puede volver a
  salir del respaldo antiguo; la limpieza llega con la spec que elimine las columnas antiguas.
- `PATCH /moves/{id}` ya aceptaba `move_date` en la API (no solo el nombre); lo que faltaba era la pantalla.
- El perfil se carga **una vez por mudanza** (no por cambio de ruta como el resto de datos del flujo); `reloadProfile`
  lo repite tras guardar algo que el servidor reenvía al perfil.
- «Revisar y regenerar» usa `PUT /planner` con `dry_run` y luego el `PUT` real con los datos del perfil: el endpoint
  de regenerar reutiliza la copia antigua del planificador y no aplicaría los datos nuevos.
- Los avisos de datos faltantes viven en el presupuesto y el planificador (el paso 1 no lleva aviso: es el primero).
- El `PUT planner` con `unknown` en los ascensores (valor por defecto del cuestionario) no pisa un dato conocido del
  perfil; el modo se deriva del escenario elegido y el cambio de municipio de origen ≠ destino.
- El perfil admite `mixed` solo al **leer** de un planificador antiguo; no se puede guardar.

## Riesgos OWASP

| Riesgo | Cómo se mitiga |
|---|---|
| A01 Control de acceso rota | `GET/PATCH …/profile` exigen sesión y filtran por propietario en la consulta; una mudanza ajena o inexistente es el mismo `404` (probado con dos usuarios, también en `PATCH`, que no modifica nada). Los esquemas son `extra="forbid"` y no tienen `owner_id` ni `move_id`. El frontend nunca muestra el perfil de otra mudanza ni con un 404. El `?next=` de «Datos de la mudanza» pasa por `safeNext` y solo vale dentro de la misma mudanza (sin *open redirect*) |
| A03 Inyección | Municipio con patrón `^[0-9]{5}$` y comprobado contra el catálogo; planta 0–30 estricta; ascensor, escenario y modo son enums; SQL solo con parámetros (SQLAlchemy). `CHECK` en la base de datos como segunda barrera. Todo texto se pinta como texto |
| A04 Diseño inseguro | Cambiar datos compartidos nunca regenera el planificador sin confirmación (D8); la copia del planificador permite detectar el cambio sin estado nuevo. Elegir un escenario no modifica importes (prueba de regresión) |
| A05 Configuración | Migración solo aditiva (columnas `NULL`); sin tabla nueva, así que la RLS de `moves` y el borrado en cascada no cambian |
| A07 Fallos de autenticación | Token solo en memoria; al perder la sesión el `MoveFlowProvider` descarta el perfil. No se guarda nada del perfil en el navegador |
| A08 Integridad | Cambio parcial validado en el dominio (claves desconocidas rechazadas); última escritura gana (D9) |
| A09 Registro | Los logs llevan ids y los **nombres** de los campos cambiados; nunca municipios, plantas ni fechas |
| Privacidad | Solo municipio, planta y ascensor (nunca direcciones); el perfil no sale del servidor salvo al propio usuario |
