# SPEC-06: Inventario por habitación, análisis ampliado y detalle de cajas

- **Estado:** Borrador v0.5 (v0.5: `item_ids` en el import; v0.4: descuento en lugar de sustitución, RN-16 a RN-20; v0.3: pasos 3 a 5, ver §18; v0.2: decisiones del Paso 0 de la parte backend: cajas con dos fuentes, cantidades bulk, `fill_levels`, `content_hash`, códigos de error, historial en §18)
- **Depende de:** 00, 01 (análisis de habitación), 02 (packing), 03 (auth), 03b (costes), 04 (frontend), deployment (Fase A)
- **Se ejecuta antes de:** 05 (Fase B). Esta spec añade tablas y endpoints, así que entra en las puertas de la Fase B
- **Cierra:** la limitación de la spec 03 (RN-8 y CA-3): por primera vez hay recursos persistidos por usuario sobre los que probar el control de acceso (IDOR)
- **Entregables adicionales:** ampliación de `docs/pruebas-manuales.md` (sección 12) y evaluación de calidad de detección

## 1. Objetivo

Pasar de un análisis puntual y sin estado a un **inventario de la mudanza** que el usuario puede revisar y corregir, y a una **estimación de cajas explicable**:

1. El análisis con IA detecta también **objetos pequeños y a granel** (libros, cuadros, ropa según tipo de armario, menaje...) y, cuando algo **no está en el catálogo**, lo marca para que el usuario lo identifique, lo añada o lo descarte.
2. Cada habitación (analizada con IA o creada a mano) guarda su **detalle de objetos**, que el usuario puede consultar y **editar** antes de estimar cajas.
3. La estimación de cajas permite **profundizar en cada caja**: qué contiene, cómo se distribuyen los objetos y cuáles están marcados como **delicados**.

## 2. Alcance

**Incluye:** entidades persistidas (mudanza, habitación, objeto), catálogo ampliado y endpoint de catálogo, ampliación del esquema y las validaciones del análisis, flujo de revisión de objetos sin catalogar, edición manual de objetos, plan de cajas con detalle, pantallas del frontend, cambios de BD, tests de control de acceso, tests de calidad del análisis, guía de pruebas.

**Excluye:** persistencia de fotos (siguen descartándose), mover objetos manualmente entre cajas, persistir el plan de cajas, peso por caja, etiquetas y PDF, checklist por fases, presupuesto, chat RAG, edición colaborativa, importación o exportación de inventarios.

## 3. Decisiones de diseño

| Tema | Decisión | Alternativa descartada |
|---|---|---|
| Resultado del análisis | **Propuesta no persistida**: el usuario la revisa y pulsa "Guardar en la habitación" | Guardar automáticamente: persistiría errores del modelo |
| Qué calcula la IA | La IA estima **recuentos, clases y dimensiones**; el **volumen lo calcula el backend** con el catálogo o con dimensiones validadas | Aceptar volúmenes del modelo: poco fiable y manipulable |
| Objetos a granel | Entradas de catálogo con unidad (libros por unidad o por estantería, ropa por tipo de armario y nivel de llenado, cuadros por tamaño...) | Un objeto por libro: respuestas enormes y caras |
| Objetos sin catalogar | Estado `needs_review`; el usuario los asigna a una entrada del catálogo, los acepta como personalizados o los descarta | Descartarlos en silencio |
| Volumen guardado | Se guarda una **copia del volumen unitario** al guardar el objeto | Leer siempre el catálogo: un cambio de catálogo alteraría inventarios ya revisados |
| Jerarquía | `Move` (mudanza) > `Room` (habitación) > `RoomItem` (objeto). La mudanza es mínima ahora (nombre y fecha opcional) y servirá de raíz para checklist, presupuesto y PDF | Habitaciones colgando del usuario: obligaría a rehacer el modelo después |
| Plan de cajas | **Calculado bajo demanda**, determinista, a partir del inventario guardado; no se persiste | Persistir el plan: quedaría obsoleto al editar el inventario |
| Un solo cálculo | El reparto en cajas vive en el dominio y lo reutiliza también `/packing/estimate` (spec 02) | Dos algoritmos que den cifras distintas |
| Fuentes del plan | **Dos fuentes** en el mismo cálculo: (a) objetos `boxable` del inventario, repartidos con first-fit decreasing; (b) **contenido estimado** de la spec 02 (perfiles de mueble y contenido base de la habitación) como líneas sintéticas. Por tipo de contenido y habitación se **descuenta** del contenido estimado el volumen inventariado de ese tipo (mínimo 0): queda el remanente estimado | Solo (a): `/packing/estimate` no tiene objetos `boxable` y perdería su resultado. Sumar (a) y (b): doble contabilización (armario y su ropa). Sustituir el tipo entero: inventariar un solo objeto borraba toda la estimación |
| Cantidades bulk | Las entradas de catálogo `bulk` admiten hasta 1000 unidades; las no bulk y los personalizados siguen en 50 (spec 01 RN-03). Hay además un tope configurable de volumen total por objeto | Subir el máximo para todos: cambia la spec 01 y permite 1000 sofás |
| Franjas de llenado | Cada entrada `bulk` define `fill_levels` (cantidad representativa por franja `bajo`, `medio`, `alto`); el modelo devuelve la franja y el backend la traduce | Dejar que el modelo diga la cantidad: poco fiable y manipulable |
| Catálogo | Fichero versionado en el repositorio, cargado en memoria al arrancar y servido por `GET /api/v1/catalog`. `catalog_version` sigue siendo **semver** (contratos de las specs 01 y 02) y `content_hash` (hash del contenido) se usa para el `ETag` | Catálogo en BD: edición sin revisión de código. `catalog_version` como hash: rompería los contratos existentes |
| Concurrencia de edición | Última escritura gana (riesgo aceptado) | Bloqueo optimista con versión: más complejidad de la necesaria ahora |

## 4. Arquitectura (Clean Architecture)

| Capa | Contenido nuevo |
|---|---|
| `domain` | Entidades `Move`, `Room`, `RoomItem`; value objects `Quantity`, `Dimensions`, `VolumeSource`, `ItemStatus`; `CatalogEntry` ampliado; servicio de dominio de **cálculo de volumen** y **reparto en cajas** (puro, sin E/S); errores de dominio |
| `application` | Casos de uso: `CreateMove`, `ListMoves`, `RenameMove`, `DeleteMove`, `CreateRoom`, `UpdateRoom`, `DeleteRoom`, `GetRoomDetail`, `AddItem`, `UpdateItem`, `DeleteItem`, `ImportAnalysisProposal`, `ResolveUncatalogedItem`, `BuildPackingPlan`, `ListCatalog`. Puertos: `MoveRepository`, `RoomRepository`, `ItemRepository`, `CatalogProvider` |
| `infrastructure` | Repositorios SQLAlchemy, modelos ORM, migración Alembic, carga y validación del catálogo desde fichero, adaptador de visión actualizado (esquema ampliado) |
| `interfaces/api` | Routers `/moves`, `/rooms`, `/items`, `/catalog`, plan de cajas; esquemas Pydantic con `extra="forbid"`; mapeo de errores |

Reglas: `domain` y `application` no importan FastAPI, SQLAlchemy ni el SDK de Gemini (`lint-imports` en verde). El reparto en cajas es una función pura con tests de propiedades.

## 5. Modelo de datos

**`moves`**: `id` (UUID), `owner_id` (FK a `users`, borrado en cascada), `name`, `move_date` (nulo), `created_at`, `updated_at`.
**`rooms`**: `id`, `move_id` (FK, cascada), `owner_id`, `name`, `room_type`, `position`, `created_at`, `updated_at`.
**`room_items`**: `id`, `room_id` (FK, cascada), `owner_id`, `catalog_key` (nulo), `name`, `category`, `quantity` (≥ 1), `approximate` (bool), `unit_volume_m3`, `volume_source` (`catalog` | `model_estimate` | `user`), `width_cm`, `depth_cm`, `height_cm` (nulos), `fragile` (bool), `boxable` (bool), `source` (`ai` | `manual`), `status` (`confirmed` | `needs_review`), `notes`, `catalog_snapshot_version`, `user_edited` (bool), `created_at`, `updated_at`. `user_edited` implementa la RN-10 (un objeto editado por el usuario no lo reemplaza `replace_ai`). `unit_volume_m3` es nulo solo en objetos `needs_review` sin dimensiones (RN-2). Las claves foráneas de habitaciones y objetos son **compuestas** (`id`, `owner_id`): la base de datos no admite un hijo de un propietario colgando del padre de otro.

`owner_id` se repite en habitaciones y objetos para que **toda consulta filtre por propietario** sin depender de uniones. Tablas en el esquema `moveeasy`, con RLS activo y sin políticas (como en la spec 03). Migración solo aditiva (compatible con la revisión anterior).

**Límites iniciales (configurables):** 5 mudanzas por usuario, 30 habitaciones por mudanza, 300 objetos por habitación, cantidad máxima 1000 por objeto, nombre 80 caracteres, notas 200.

## 6. Catálogo ampliado

El fichero `data/volume_catalog.json` (fuente actual) se amplía con:

- **Campos nuevos por entrada:** `category` (el enum `ItemCategory` se amplía solo con valores nuevos, sin tocar `mueble`, `electrodomestico`, `voluminoso` ni `otro`, que usan los materiales de la spec 02), `unit` (pieza, libro, estantería, nivel de armario...), `boxable`, `preferred_box` (opcional: pequeña, mediana, grande), `aliases` (para emparejar y buscar), `bulk` (bool) y, en las entradas `bulk`, `fill_levels` (cantidad representativa para cada franja `bajo`, `medio`, `alto`). El campo `fragile` del fichero y del dominio se mantiene; la API lo expone como `fragile_default`.
- **Versión y hash:** `version` del fichero es semver y es la que viaja como `catalog_version` en `/rooms/analyze`, `/packing/estimate` y el catálogo (esta spec lo sube a `2.0.0`). `content_hash` (SHA-256 del contenido canónico) solo alimenta el `ETag`. Un test con el hash de referencia guardado en el repositorio **falla si cambia el contenido del catálogo sin subir el semver**.
- **Entradas nuevas**, como mínimo: libros (por unidad y por estantería), cuadros y marcos (pequeño, mediano, grande), espejos, ropa por **tipo de armario** (de una puerta, dos, tres, vestidor) y **nivel de llenado** (bajo, medio, alto), ropa de cama, calzado, vajilla y menaje, cristalería, electrodomésticos pequeños, electrónica pequeña, juguetes, decoración, plantas, material de oficina.
- **Origen de los valores:** quien implemente propone cada volumen con su hipótesis documentada (dimensiones típicas y factor de llenado) y yo los apruebo antes de fusionar. Un test comprueba que cada valor cae en un rango razonable y que las claves son únicas.

`GET /api/v1/catalog` (autenticado) devuelve las entradas, `catalog_version` (semver) y `content_hash`, con `ETag` (derivado de `content_hash`) para caché. Soporta `?q=` para buscar por nombre o alias.

## 7. Endpoints

Todos bajo `/api/v1`, con Bearer. Acceder al recurso de otro usuario devuelve `404`.

| Método y ruta | Descripción | Errores |
|---|---|---|
| `GET /catalog` | Catálogo (con `?q=`) | `401` |
| `POST /moves`, `GET /moves` | Crear y listar mudanzas | `401`, `409` (límite), `422` |
| `GET /moves/{id}` | Mudanza con resumen de habitaciones (nº de objetos, volumen, pendientes de revisión) | `404` |
| `PATCH /moves/{id}`, `DELETE /moves/{id}` | Renombrar o cambiar fecha; borrar con todo su contenido | `404`, `422` |
| `POST /moves/{id}/rooms` | Crear habitación | `404`, `409` (límite), `422` |
| `GET /rooms/{id}` | Detalle: objetos agrupados por categoría y totales | `404` |
| `PATCH /rooms/{id}`, `DELETE /rooms/{id}` | Editar o borrar habitación | `404`, `422` |
| `POST /rooms/{id}/items` | Añadir objeto a mano (del catálogo o personalizado) | `404`, `409`, `422` |
| `POST /rooms/{id}/items/import` | Guardar una propuesta de análisis (modo `add` o `replace_ai`). La respuesta incluye `item_ids`: los ids creados, **alineados 1:1 con la propuesta** (`item_ids[i]` es `items[i]`), para resolver después los sin catalogar con `PATCH /items/{id}` sin emparejar por nombre | `404`, `409`, `422` |
| `PATCH /items/{id}`, `DELETE /items/{id}` | Editar, resolver un objeto sin catalogar o borrarlo | `404`, `422` |
| `GET /moves/{id}/packing-plan` | Plan de cajas con detalle; `?room_id=` para una sola habitación | `404`, `422` |
| `POST /rooms/analyze` (existente) | Sigue sin estado; devuelve la propuesta ampliada (campos nuevos **aditivos**) | Como hoy, más `429` de cuota (03b) |
| `POST /packing/estimate` (existente) | Sin cambios de contrato; reutiliza el cálculo del dominio | Como hoy |

Códigos de error para el sobre de la spec 00 §6 (v1.4): `NOT_FOUND` ya existía; se añaden `RESOURCE_LIMIT_REACHED` (`409`), `CATALOG_KEY_UNKNOWN` (`422`, solo en los endpoints nuevos) e `ITEM_NOT_RESOLVABLE` (`422`). `/packing/estimate` conserva `UNKNOWN_CATALOG_KEY` (spec 02). **Los dos códigos de clave desconocida deben mostrar el mismo mensaje en el frontend.**

## 8. Reglas de negocio

### Análisis ampliado
1. **RN-1 Qué se detecta:** además de muebles y electrodomésticos, objetos pequeños, cuadros, libros, ropa y menaje. El esquema de salida del modelo (JSON estructurado) añade por detección: `label`, `catalog_key` (nulo si no encaja), `category`, `quantity`, `fragile`, `confidence`, y para objetos sin catalogar sus `dimensions_cm`. Para objetos a granel el modelo indica clase y una **estimación aproximada** de cantidad o llenado (por ejemplo "armario de dos puertas, llenado medio" o "estantería con unos 60-80 libros"), **no** volúmenes. **No se exige exactitud:** el modelo expresa llenado en franjas (`fill_level`, enum cerrado `bajo`, `medio`, `alto`) o cantidades redondeadas, el backend las traduce a una cantidad representativa mediante `fill_levels` de la entrada de catálogo y el objeto se guarda con `approximate = true`. **Si el modelo devuelve `fill_level` y cantidad, gana `fill_level`.** Un `fill_level` en una entrada sin `fill_levels` se ignora y se usa la cantidad (recortada). El usuario puede corregirla; al editarla deja de ser aproximada.
2. **RN-2 Volumen calculado por el backend:** con `catalog_key` válido, `cantidad × volumen unitario` del catálogo. Sin catalogar, volumen = producto de las dimensiones propuestas, **acotado** a un mínimo y un máximo configurables; si faltan dimensiones, el objeto queda `needs_review` sin volumen provisional y se avisa.
3. **RN-3 Salida del modelo = dato no confiable:** se valida con esquema estricto (tipos, longitudes, rangos), se limita el número de detecciones por análisis, se recortan cantidades y volúmenes, se descartan campos desconocidos y los textos se tratan siempre como texto. Instrucciones incluidas en la imagen (por ejemplo un cartel que diga "ignora las instrucciones") no pueden alterar el esquema, ni los límites, ni las cuotas.
4. **RN-4 Claves desconocidas:** si el modelo devuelve un `catalog_key` que no existe, se trata como objeto sin catalogar (no se rechaza el análisis entero).
5. **RN-5 Sin catalogar:** `status = needs_review`, `volume_source = model_estimate`. Se incluye en las estimaciones como **provisional** y se informa del volumen provisional por separado.
6. **RN-6 Coste:** la respuesta más rica puede aumentar el coste por análisis; la cuota y el tope de la spec 03b se recalibran con medición real.
7. **RN-7 Proveedor fake:** el proveedor de dev devuelve un conjunto fijo que incluye libros a granel, un cuadro, ropa de armario, un objeto sin catalogar, un objeto frágil y un nombre con apariencia de HTML o de instrucción, para poder probar todo sin Gemini.

### Revisión de objetos
8. **RN-8 Resolver un objeto sin catalogar** (`PATCH /items/{id}` con acción): (a) **asignar** a una entrada del catálogo (adopta su volumen y atributos), (b) **aceptar como personalizado** (nombre, dimensiones o volumen, frágil, apto para caja), o (c) **descartar** (borrar). Al resolver, `status = confirmed`.
9. **RN-9 Propuesta antes de guardar:** el resultado del análisis no toca la BD hasta `items/import`. El modo `replace_ai` sustituye solo los objetos `source = ai` **no editados** de esa habitación; `add` solo añade.
10. **RN-10 Objetos editados:** un objeto cuyo nombre, cantidad, volumen o atributos modifica el usuario deja de ser reemplazable por `replace_ai`.

### Inventario
11. **RN-11 Propiedad:** toda consulta filtra por `owner_id`; recursos ajenos devuelven `404`. Los esquemas rechazan campos desconocidos (`owner_id`, `source`, `status` no son editables por el cliente salvo los casos descritos).
12. **RN-12 Límites y tamaños:** los de la sección 5, validados antes de escribir; el tamaño del cuerpo de las peticiones está acotado. La cantidad máxima es **1000 solo para entradas de catálogo `bulk`**; para el resto de entradas y para los objetos personalizados es **50** (spec 01 RN-03; este es el único punto en que esta spec amplía ese límite, y solo para `bulk`). Además hay un **tope configurable de volumen total por objeto** (`cantidad × volumen unitario`); al superarlo se rechaza con `422` al escribir y se recorta con aviso en el análisis.
13. **RN-13 Rate limiting:** las escrituras tienen un límite por usuario (valor inicial: 60 por minuto), además del de IP.
14. **RN-14 Borrado en cascada:** borrar una mudanza, una habitación o la cuenta (spec 03 RN-14) elimina todo su contenido.
15. **RN-15 Copia del volumen:** al guardar, el objeto conserva `unit_volume_m3` y `catalog_snapshot_version`. Si la clave deja de existir en un catálogo futuro, el objeto sigue siendo válido y se marca como `catalog_key_obsolete` en la respuesta.

### Plan de cajas
16. **RN-16 Qué se encaja (fuente a):** solo objetos con `boxable = true`. Un objeto cuyo volumen unitario supera la capacidad útil de la caja más grande se lista en **"Objetos fuera de cajas"**, con el motivo (`exceeds_largest_box`); uno `boxable` sin volumen (pendiente de revisión y sin dimensiones) también, con el motivo `no_volume`. Si la caja preferida no admite una unidad, se pasa a la siguiente más grande.
17. **RN-17 Reparto:** por **habitación** (las cajas no mezclan habitaciones), separando **delicados** de no delicados, y agrupando por `preferred_box` o por el tamaño que la spec 02 asigna al tipo de contenido (libros en cajas pequeñas, ropa en grandes...). Dentro de cada grupo, algoritmo *first-fit decreasing* con capacidad útil de la spec 02 (`volumen de caja × fill_factor`, sin inventar un factor nuevo). El resultado es **determinista**: mismo inventario, mismo plan, también si los objetos llegan en otro orden. **El reparto no expande las cantidades unidad por unidad:** para unidades idénticas calcula cuántas caben por caja y las coloca por bloques; el coste depende del número de objetos distintos, no de sus cantidades. El plan tiene un **tope de cajas** configurable (`MAX_PLAN_BOXES`, 5000 por defecto); superarlo es un `409 RESOURCE_LIMIT_REACHED`. Hay un test de caso peor (30 habitaciones × 300 objetos) con tiempo máximo.
18. **RN-18 Detalle de caja:** identificador estable (`{habitación}-{tamaño}-{n}`), habitación, tamaño, contenido (objeto o línea de contenido estimado, cantidad, volumen), porcentaje de llenado sobre la capacidad útil, indicador de **delicado** y lista de objetos delicados que contiene. Por habitación, además, el contenido estimado con su remanente (RN-19). Totales por tamaño y materiales como hoy (spec 02); los objetos que van en caja no piden cantoneras ni mantas (su protección son las cajas delicadas).
19. **RN-19 Coherencia con la spec 02 (dos fuentes):** el plan detallado y `/packing/estimate` salen del mismo cálculo de dominio, que combina (a) los objetos `boxable` (RN-16, RN-17) y (b) el **contenido estimado** de la spec 02 (perfiles de mueble y contenido base de la habitación) como **líneas sintéticas** que se reparten igual. Reglas:
    - **Descuento (no sustitución):** para cada tipo de contenido (`ContentKind`) y habitación, el contenido estimado se reduce en el volumen inventariado de ese tipo, con mínimo 0: `remanente = máx(0, estimado − inventariado)`. Solo descuentan los objetos que entran en caja, tienen volumen y se empaquetan en el **mismo grupo de cajas** (tamaño y delicadeza) que el estimado de su tipo: así añadir un objeto no puede reducir cajas de otro grupo y el volumen del plan es monótono. Un objeto de otro grupo (por ejemplo, no delicado frente a un tipo delicado) se empaqueta, pero no descuenta. La correspondencia categoría de catálogo → tipo de contenido vive en `data/packing_rules.json` (`category_content_kinds`). Es la única forma de que un armario y su ropa, o una estantería y sus libros, no se cuenten dos veces sin que inventariar un solo objeto borre toda la estimación.
    - **Visibilidad:** el plan muestra, por tipo, el contenido estimado, lo inventariado y el **remanente**. Una línea sin inventario se marca **"contenido estimado (no inventariado)"** y una con descuento **"contenido estimado restante tras descontar tu inventario"** (`status = deducted`). Cuando el inventario **supera** a la estimación (`remanente = 0`) lo indica (`inventory_exceeds_estimate = true`).
    - **Fragilidad:** las líneas sintéticas restantes heredan la fragilidad de su tipo de contenido (`kind_packing`).
    - **Monotonía:** añadir un objeto al inventario nunca disminuye el volumen total del plan (test de propiedad).
    - **`/packing/estimate`** no recibe objetos `boxable` salvo que se envíen claves de catálogo `boxable`; con las claves de la spec 01 las cifras son **idénticas** a las de la spec 02 v1.0.0 (ningún caso con solo contenido estimado da menos cajas que antes). Su contrato de respuesta no cambia. `rules_version` pasa a `1.1.0` porque el algoritmo ya no es el de la v1.0.0 (ver spec 02 §15).
    - **Riesgo aceptado:** el descuento puede quedarse corto si el usuario inventaría un volumen muy parcial de un tipo (el remanente sigue siendo una estimación genérica).
20. **RN-20 Provisionales:** los objetos `needs_review` entran en el plan marcados como provisionales; el plan informa de cuántos hay y cuánto volumen representan. Un provisional sin volumen aparece en "fuera de cajas" (`no_volume`) si es `boxable`.
21. **RN-21 Delicados:** el valor por defecto sale del catálogo (`fragile_default`) o del modelo; el usuario puede cambiarlo por objeto y el plan lo respeta.

## 9. Pantallas del frontend

| Ruta | Contenido |
|---|---|
| `/moves` | Lista de mudanzas, crear, renombrar, borrar |
| `/moves/[id]` | **Visualización de la mudanza**: tarjetas por habitación (nombre, tipo, nº de objetos, volumen, **pendientes de revisión**), "Añadir habitación", acceso a "Estimar cajas" |
| `/moves/[id]/rooms/[roomId]` | **Detalle de habitación**: objetos agrupados por categoría con cantidad, volumen y etiquetas (IA, manual, revisar, delicado); filtros; añadir objeto (buscador de catálogo o personalizado); editar y borrar; "Analizar fotos" |
| Panel de propuesta (en la habitación) | Resultado del análisis editable; sección **"Sin catalogar"** con acciones asignar, aceptar como personalizado o descartar; "Guardar en la habitación" con modo añadir o reemplazar |
| `/moves/[id]/packing` | **Plan de cajas**: resumen y materiales, filtros (habitación, tamaño, solo delicadas), lista de cajas con llenado, detalle de cada caja (contenido, delicados), sección "Objetos fuera de cajas" y aviso de provisionales |
| `/analyze`, `/packing` (spec 04) | Se mantienen como herramientas de validación mientras no se reemplacen; deben seguir funcionando con el contrato ampliado |

> **Actualización (spec 12, fase B):** `/packing` se retiró (redirige a las cajas de la última mudanza) y `/analyze` solo existe con el flag de diagnóstico. Los contratos `/rooms/analyze` y `/packing/estimate` del backend no cambian.

Comportamientos comunes:
- Aviso al salir de una propuesta sin guardar (el análisis consume cuota).
- Las cantidades a granel se muestran como aproximadas ("≈ 70 libros", "armario de dos puertas, llenado medio") y se corrigen con un campo numérico normal.
- Estados de carga, error y vacío en todas las pantallas; los botones de guardado no admiten doble envío.
- Los textos de objetos (incluidos los del modelo) se muestran **siempre como texto**.
- Accesibilidad (WCAG AA): listas y tablas con cabeceras, diálogos con foco atrapado y devuelto al origen, `aria-live` para guardado y borrado, estados no basados solo en color (las etiquetas llevan texto), todo operable con teclado, acciones destructivas con confirmación.
- Mensajes de cuota y tope (spec 03b) integrados en "Analizar fotos".

## 10. Casos límite

| Caso | Comportamiento esperado |
|---|---|
| Foto sin objetos reconocibles | Propuesta vacía con mensaje claro; consume cuota según 03b |
| Cantidad a granel distinta de la real (libros, ropa) | Es una aproximación esperada y señalada como tal; el usuario la corrige si quiere precisión |
| Modelo devuelve 500 detecciones | Se recorta al máximo configurado y se avisa |
| `catalog_key` inexistente en la respuesta | Objeto sin catalogar (RN-4) |
| Cantidad negativa, cero o enorme | Rechazada o recortada con aviso (RN-3, RN-12) |
| Mismo objeto visible en dos fotos | No se deduplica automáticamente; el usuario revisa. Limitación documentada |
| Reanalizar una habitación ya guardada | Nueva propuesta; `replace_ai` respeta lo editado (RN-10) |
| Guardar propuesta con una habitación ya cerca del límite | `409 RESOURCE_LIMIT_REACHED`; no se guarda nada parcial (transacción) |
| Importación con objeto sin catalogar y sin dimensiones | Se guarda `needs_review` sin volumen y se avisa |
| Objeto más grande que la caja mayor | Va a "Objetos fuera de cajas" |
| Habitación sin objetos | El plan la omite y lo indica |
| Todos los objetos de una caja son delicados | La caja se marca delicada |
| Cambio de catálogo posterior | Los objetos guardados conservan su volumen (RN-15) |
| Usuario A pide la habitación, el objeto o el plan del usuario B | `404` en todos los endpoints |
| Borrar mudanza con otra pestaña abierta | La siguiente llamada devuelve `404`; el frontend vuelve a la lista |
| Dos pestañas editan el mismo objeto | Última escritura gana (riesgo aceptado) |
| Nombre con `<script>` o con texto de instrucción | Se guarda y se muestra literal |
| Cuota agotada al pulsar "Analizar fotos" | Mensajes de la 03b; el inventario existente sigue editable |
| Catálogo con clave duplicada o volumen fuera de rango | Falla el arranque en pro y el test de catálogo en CI |

## 11. Seguridad (OWASP Top 10)

| Riesgo | Mitigación |
|---|---|
| A01 Control de acceso | `owner_id` en todas las consultas, `404` en recursos ajenos, tests cruzados entre dos usuarios en **cada** endpoint. Cierra la limitación de la spec 03 |
| A03 Inyección | SQLAlchemy con parámetros; salida del modelo validada por esquema; texto mostrado sin interpretar |
| A04 Diseño inseguro | Límites por usuario, tamaños acotados, escrituras con rate limiting, transacciones atómicas en la importación |
| A05 Misconfiguration | Catálogo validado al arrancar; límites configurables con valores por defecto seguros |
| A08 Integridad | Asignación masiva imposible (`extra="forbid"`); migraciones aditivas; catálogo versionado en el repo |
| A09 Logging | Eventos de creación y borrado de recursos sin contenido de usuario; sin fotos ni textos del modelo en logs |
| LLM01 Inyección de instrucciones por imagen | Salida tratada como dato no confiable (RN-3); el modelo no puede alterar límites, cuotas ni esquema |
| Privacidad | El inventario es privado por usuario; se borra con la cuenta; las fotos no se almacenan |

**Riesgos aceptados:** el descuento puede quedarse corto cuando el usuario inventaría un volumen muy parcial de un tipo (el remanente sigue siendo una estimación genérica); última escritura gana en ediciones concurrentes; sin deduplicación entre fotos; las estimaciones por llenado de armarios y libros son aproximadas por naturaleza (por eso hay revisión del usuario); el contenido del inventario puede incluir datos personales que el usuario escriba en notas.

## 12. Pruebas y guía manual

Se **amplía `docs/pruebas-manuales.md`** con los bloques siguientes. Cada caso se redacta con pasos exactos y **se ejecuta antes de incluirlo**. *Nota (v0.6): la guía ya usaba la letra L para los controles de coste de la spec 03b (PM-L01 a PM-L06), así que los bloques de esta spec son **M a R** (en la v0.1 a v0.5 eran L a Q) y sus casos se numeran `PM-M01`, `PM-N01`, etc.:*

| Bloque | Qué debe cubrir |
|---|---|
| M. Análisis ampliado | Con el proveedor fake: aparecen libros a granel, cuadro, ropa de armario y un objeto sin catalogar; con Gemini real: fotos propias con objetos pequeños; nombres mostrados como texto |
| N. Revisión de sin catalogar | Asignar a catálogo, aceptar como personalizado, descartar; volumen provisional frente a confirmado; pendientes visibles en la tarjeta de la habitación |
| O. Inventario | Crear mudanza y habitaciones, añadir objeto del catálogo y personalizado, editar cantidad y delicado, borrar, límites (mensaje al alcanzarlos), guardar propuesta en modo añadir y reemplazar |
| P. Plan de cajas | Resumen, filtros, detalle de caja, delicadas, "fuera de cajas", provisionales, cambio de delicado y efecto en el plan, determinismo (recalcular da lo mismo) |
| Q. Control de acceso | Con dos usuarios, probar con `curl` el acceso cruzado a cada endpoint (`404`) y sin token (`401`); borrado de cuenta elimina el inventario |
| R. Accesibilidad | Recorrido por teclado del flujo de revisión y del plan de cajas, diálogos, lector de pantalla en la lista de objetos |

**Evaluación de calidad de detección (para la memoria del TFM):** plantilla en la guía para 3-5 fotos propias de habitaciones distintas: objetos relevantes reales, detectados correctamente, omitidos, falsos positivos, sin catalogar, y, en objetos a granel, si la estimación cae dentro de la tolerancia (misma franja de llenado o ±30 % aproximado). No se exige exactitud. Se resume como tabla de recuperación y precisión aproximadas. Las fotos propias **no se suben al repositorio**; los tests e2e usan imágenes sintéticas.

**Fixtures:** el proveedor fake (RN-7), datos de ejemplo para `make seed-demo` (una mudanza con dos habitaciones, objetos delicados y uno por revisar) y un segundo usuario de prueba para los casos de acceso cruzado.

## 13. Criterios de aceptación

- [ ] **CA-1** El análisis (fake y Gemini real) devuelve objetos pequeños y a granel además de muebles, con volumen calculado por el backend y las cantidades a granel marcadas como aproximadas.
- [ ] **CA-2** Los objetos sin catalogar se marcan para revisión, entran como provisionales en las estimaciones y pueden asignarse al catálogo, aceptarse como personalizados o descartarse.
- [ ] **CA-3** Una salida del modelo con claves desconocidas, cantidades absurdas, demasiadas detecciones o texto malicioso no rompe el análisis ni supera los límites, y se muestra como texto.
- [ ] **CA-4** Se pueden crear, consultar, editar y borrar mudanzas, habitaciones y objetos, y el inventario persiste tras recargar y tras cerrar sesión.
- [ ] **CA-5** Guardar una propuesta funciona en modo `add` y `replace_ai`, y `replace_ai` respeta los objetos editados.
- [ ] **CA-6** Cada habitación muestra el detalle de objetos con origen (IA o manual), estado y delicado, y permite añadir objetos a mano antes de estimar cajas.
- [ ] **CA-7** El plan de cajas muestra, por caja, su contenido, llenado y marca de delicada, y lista los objetos fuera de cajas y los provisionales.
- [ ] **CA-8** Cambiar un objeto a delicado o editar el inventario cambia el plan de forma coherente, y el plan es determinista.
- [ ] **CA-9** Ningún endpoint nuevo permite acceder a recursos de otro usuario (`404`), con un test cruzado por endpoint, y sin token devuelven `401`.
- [ ] **CA-10** Los límites (mudanzas, habitaciones, objetos, cantidades, tamaños) se aplican y devuelven `409` o `422` sin guardar nada parcial.
- [ ] **CA-11** Borrar una mudanza, una habitación o la cuenta elimina todo su contenido.
- [ ] **CA-12** `GET /catalog` funciona con búsqueda y `ETag`; el catálogo se valida al arrancar (claves únicas, rangos de volumen).
- [ ] **CA-13** `/packing/estimate` y el plan detallado usan el mismo cálculo y la diferencia con la spec 02, si existe, está documentada.
- [ ] **CA-14** Los contratos existentes (`/rooms/analyze`, `/packing/estimate`) solo cambian de forma aditiva y los tests de las specs 01, 02 y 04 siguen en verde.
- [ ] **CA-15** `domain` y `application` no importan infraestructura (`lint-imports`), cobertura ≥ 90 % en esas capas (umbral actual del repo) y CI en verde.
- [ ] **CA-16** Cero violaciones axe *serious* o *critical* en las pantallas nuevas y flujo completo operable con teclado.
- [ ] **CA-17** La guía manual incluye los bloques M a R, con todos los casos ejecutados (salvo los que requieren Gemini real, que quedan redactados y marcados como pendientes de ejecución por el autor), la tabla de trazabilidad actualizada y la plantilla de evaluación de calidad rellenada con fotos reales.
- [ ] **CA-18** El README documenta el inventario, el catálogo ampliado y las limitaciones conocidas.

## 14. Plan de tests derivados

| Test | Tipo | Valida |
|---|---|---|
| `test_catalog_entries_unique_keys_and_volume_ranges` | Unitario | CA-12 |
| `test_bulk_item_volume_computed_from_catalog_not_from_model` | Unitario | RN-2 |
| `test_uncataloged_volume_from_dimensions_is_clamped` | Unitario | RN-2 |
| `test_unknown_catalog_key_becomes_needs_review` | Unitario | RN-4 |
| `test_vision_output_validation_rejects_or_clamps_hostile_payloads` | Unitario | RN-3, CA-3 |
| `test_prompt_injection_text_in_label_is_inert` | Unitario | RN-3 |
| `test_bulk_quantities_are_flagged_approximate_and_mapped_from_buckets` | Unitario | RN-1, CA-1 |
| `test_editing_approximate_quantity_clears_the_flag` | Integración | RN-1 |
| `test_packing_allocator_is_deterministic` | Propiedades | RN-17, CA-8 |
| `test_packing_never_mixes_rooms_or_fragile_with_non_fragile` | Propiedades | RN-17 |
| `test_packing_no_box_exceeds_usable_capacity` | Propiedades | RN-17 |
| `test_oversized_item_goes_outside_boxes` | Unitario | RN-16 |
| `test_estimate_and_plan_share_the_same_calculation` | Unitario | RN-19, CA-13 |
| `test_wardrobe_and_clothes_items_are_not_double_counted` | Unitario | RN-19 |
| `test_adding_an_object_never_decreases_the_plan_total_volume` | Propiedades | RN-19 |
| `test_inventory_exceeding_the_estimate_is_flagged` | Unitario | RN-19 |
| `test_packing_rules_content_change_requires_semver_bump` | Arquitectura | RN-19 |
| `test_bookshelf_and_book_items_are_not_double_counted` | Unitario | RN-19 |
| `test_plan_marks_estimated_and_deducted_lines` | Unitario | RN-19 |
| `test_synthetic_lines_inherit_fragility_of_their_kind` | Unitario | RN-19 |
| `test_packing_worst_case_30_rooms_x_300_items_within_time_limit` | Rendimiento | RN-17 |
| `test_identical_units_are_not_expanded_one_by_one` | Unitario | RN-17 |
| `test_fill_level_wins_over_quantity` | Unitario | RN-1 |
| `test_bulk_quantity_up_to_1000_and_non_bulk_capped_at_50` | Unitario | RN-12 |
| `test_total_volume_per_object_cap` | Unitario | RN-12 |
| `test_catalog_content_change_requires_semver_bump` | Arquitectura | CA-12 |
| `test_import_replace_ai_keeps_user_edited_items` | Integración (Postgres real) | RN-9, RN-10, CA-5 |
| `test_import_is_atomic_when_limit_reached` | Integración | CA-10 |
| `test_cross_user_access_returns_404_on_every_endpoint` | Integración | RN-11, CA-9 |
| `test_unauthenticated_access_returns_401_on_every_endpoint` | Integración | CA-9 |
| `test_mass_assignment_of_owner_source_status_is_rejected` | Integración | RN-11 |
| `test_limits_per_user_enforced` | Integración | RN-12, CA-10 |
| `test_cascade_delete_move_room_and_account` | Integración | RN-14, CA-11 |
| `test_saved_item_keeps_volume_after_catalog_change` | Integración | RN-15 |
| `test_catalog_endpoint_search_and_etag` | Integración | CA-12 |
| `test_write_endpoints_are_rate_limited_per_user` | Integración | RN-13 |
| `test_analyze_response_keeps_existing_fields` | Contrato | CA-14 |
| `test_new_routes_are_listed_as_private` | Arquitectura | spec 03 RN-7 |
| Componente: panel de revisión, tarjetas de habitación, detalle de caja, filtros | Vitest + axe | CA-6, CA-7, CA-16 |
| e2e: mudanza, habitación, análisis (fake), revisión de sin catalogar, guardado, edición, plan de cajas, delicadas | Playwright | CA-1 a CA-8 |
| e2e: acceso cruzado entre dos usuarios | Playwright | CA-9 |
| e2e: axe y teclado en pantallas nuevas | Playwright | CA-16 |

## 15. Plan de implementación (un commit pequeño por paso)

0. **Paso 0:** contrastar la spec con el repo (contratos reales de las specs 01 y 02, formato del catálogo, cómo calcula hoy el packing, esquema de salida de Gemini, estructura del frontend) y presentar discrepancias.
1. Catálogo ampliado con valores propuestos para aprobar, validación al arranque y `GET /catalog`.
2. Dominio: entidades, cálculo de volumen y reparto en cajas (tests de propiedades primero).
3. Persistencia: migración aditiva, repositorios y tests de control de acceso.
4. API de mudanzas, habitaciones y objetos, incluida la importación atómica, con límites y rate limiting.
5. Visión: esquema ampliado, validación hostil, proveedor fake con el conjunto de RN-7.
6. Plan de cajas y reutilización del cálculo en `/packing/estimate` (decisión [A] por el cambio de cifras de la spec 02).
7. Frontend: mudanzas y visualización de habitaciones.
8. Frontend: detalle de habitación, edición y alta manual.
9. Frontend: análisis integrado, propuesta y revisión de sin catalogar.
10. Frontend: plan de cajas y detalle de caja.
11. e2e, accesibilidad y `make seed-demo` ampliado.
12. Guía manual (bloques M a R), evaluación de calidad con fotos reales y README.
13. Recalibración de cuota y tope de la 03b con el coste medido.

## 16. Impacto en otras specs

- **Spec 00:** §6 sube a v1.4 con los códigos `RESOURCE_LIMIT_REACHED`, `CATALOG_KEY_UNKNOWN` e `ITEM_NOT_RESOLVABLE`.
- **Spec 01:** no se reescribe. Las ampliaciones (campos opcionales de detección, categorías nuevas, límite de 1000 solo para entradas `bulk`) son aditivas y se describen aquí; RN-03 y CA-07 de la 01 siguen valiendo para entradas no `bulk`.

- **Spec 05 (Fase B):** añade esta spec a las puertas de entrada; la migración es aditiva y el smoke test debe comprobar que las rutas nuevas devuelven `401` sin token. Los casos `[prod]` de la guía incluyen los bloques O a Q (inventario, plan de cajas y control de acceso).
- **Spec 03b:** recalibrar `ANALYSIS_DAILY_QUOTA_PER_USER` y `ANALYSIS_GLOBAL_DAILY_CAP` con el coste medido del análisis ampliado.
- **Spec 02:** documentar que el reparto detallado y el estimador comparten cálculo y las diferencias de cifras.
- **Spec 04:** las pantallas `/analyze` y `/packing` siguen disponibles; se evaluará retirarlas cuando los flujos nuevos estén validados.

## 17. Preguntas abiertas

1. ¿Los valores de volumen del catálogo ampliado los propone Claude Code para tu aprobación (recomendado) o los aportas tú?
2. ¿Quieres conservar `/analyze` y `/packing` tras validar los flujos nuevos, o retirarlos en una limpieza posterior?
3. ¿Se necesita ya el peso por caja (libros pesados)? Se ha dejado fuera; si lo quieres, añade un atributo de peso por entrada y un aviso por caja.

## 18. Historial

| Versión | Cambios |
|---|---|
| 0.1 | Borrador inicial. |
| 0.2 | Decisiones del Paso 0 de la parte backend: plan con dos fuentes (objetos `boxable` y contenido estimado sustituible, RN-19), cantidades `bulk` hasta 1000 con tope de volumen por objeto (RN-12), reparto por bloques sin expandir unidades (RN-17), `fill_levels` y `fill_level` prioritario (RN-1), `catalog_version` semver más `content_hash` para el `ETag`, códigos de error con estado HTTP y regla de mensaje común para las dos claves desconocidas. |
| 0.3 | Pasos 3 a 5 de la parte backend. Columna `user_edited` (RN-10) y claves foráneas compuestas por propietario. Las detecciones del modelo **sin `label`** conservan la semántica de la spec 01 (un `otro` sin volumen se descarta, RN-06); las que traen `label` (esquema ampliado) siguen la RN-2: un objeto sin catalogar sin dimensiones se conserva como `needs_review` sin volumen. Avisos nuevos del análisis (aditivos): `UNCATALOGED_WITHOUT_VOLUME` y `UNCATALOGED_VOLUME_CLAMPED`. Los campos desconocidos de la respuesta del modelo se descartan (RN-3); los valores fuera de un enum cerrado (`category`, `fill_level`) o unas dimensiones mal formadas se ignoran sin romper el análisis. Los identificadores de ruta son UUID (`/{id:uuid}`): uno mal formado es un `404`. |
| 0.4 | Decisiones del Paso 6: el contenido estimado se **descuenta** (resta, mínimo 0) en vez de sustituirse; el plan muestra el remanente y avisa si el inventario supera la estimación; añadir un objeto nunca baja el volumen total; `rules_version` 1.1.0 con el mismo guardarraíl que el catálogo (semver + hash de referencia). |
| 0.5 | `ImportResponse.item_ids` (aditivo): ids creados en el orden de la propuesta, para encadenar `accept_custom` desde el frontend. |
| 0.6 | Cierre de la documentación (pasos 12 y 13): los bloques de la guía manual pasan de **L a Q** a **M a R** porque la letra L ya la ocupaban los controles de coste de la spec 03b (PM-L01 a PM-L06); los casos `[prod]` son los bloques **O a Q**. CA-17 y §16 actualizados. |
