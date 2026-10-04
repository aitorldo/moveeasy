# Spec 02 — Box Calculation (cálculo de cajas y materiales)

| Campo | Valor |
|---|---|
| ID | 02-box-calculation |
| Versión | 1.1 (cálculo compartido con la spec 06 y reglas 1.1.0; ver §15) |
| Estado | Lista para revisión |
| Depende de | 00-platform (v1.0), 01-room-analysis (v1.1) |
| La usan | 04-moves, 05-budget, 08-pdf-export (previstas) |
| Proveedor externo | Ninguno (cálculo determinista, sin LLM) |

---

## 1. Objetivo

A partir del inventario de cada habitación (objetos detectados en la spec 01 y revisados por el usuario) y de un **nivel de contenido** global, calcular:

- El **número de cajas** necesarias por tamaño (pequeña, mediana y grande), por habitación y en total, distinguiendo las cajas de contenido frágil.
- Los **materiales de embalaje** a comprar (cinta, plástico de burbuja, film, mantas, etc.).
- El **volumen total de la mudanza** (muebles + cajas), que usará la spec 05 para el presupuesto.

El cálculo es **determinista**: mismas entradas y mismas reglas producen siempre el mismo resultado. Todos los coeficientes viven en un fichero de reglas versionado en el repo.

## 2. Alcance

**Dentro del alcance**

- Estimación del volumen de "contenido suelto" (ropa, libros, menaje…) a partir de los muebles contenedores y del tipo de habitación.
- Conversión de ese volumen a cajas por tamaño.
- Margen de seguridad en las cajas a comprar.
- Cálculo de materiales de embalaje.
- Volumen total de la mudanza.
- Endpoint REST sin estado `POST /api/v1/packing/estimate`.

**Fuera del alcance (otras specs)**

- Persistencia del plan asociado a una mudanza → spec 04.
- Presupuesto económico → spec 05.
- Etiquetas imprimibles de cajas → spec 08 (usará los recuentos por habitación de esta spec).
- Recomendación de tienda o precio de materiales → futura versión.
- Tamaños de caja personalizados por el usuario → futura versión.

## 3. Glosario

| Término | Definición |
|---|---|
| Inventario | Lista de objetos de una habitación (`catalog_key` + cantidad), procedente de la spec 01 y editable por el usuario. |
| Contenido suelto | Lo que se embala en cajas: lo que hay dentro de armarios, estanterías, cocina, etc. |
| Tipo de contenido | Clase de contenido suelto (`libros`, `ropa`, `menaje`…), que determina tamaño de caja y fragilidad. |
| Perfil de contenido | Volumen de contenido suelto que aporta un mueble contenedor (p. ej. un armario de 2 puertas aporta 0,30 m³ de ropa). |
| Contenido base | Volumen de contenido suelto que aporta una habitación por su tipo, independientemente de los muebles. |
| Factor de llenado | Fracción útil de una caja (no se llenan al 100 %). |
| Cajas por habitación | Cajas calculadas para cada habitación, **sin** margen. Son las que se etiquetarán. |
| Cajas a comprar | Total de cajas por tamaño **con** margen de seguridad. |
| Reglas de embalaje | Fichero JSON versionado con todos los coeficientes de esta spec. |

## 4. Modelo de dominio

Todo en Python puro (`dataclasses` frozen, `enum`, `decimal`). Sin imports de FastAPI, Pydantic ni librerías externas. Reutiliza `RoomType`, `ItemCategory`, `Volume` y `Catalog` de la spec 01.

### 4.1 Enumerados

**`BoxSize`**: `pequena`, `mediana`, `grande`.

**`ContentKind`**: `libros`, `ropa`, `textil`, `varios`, `menaje`, `electronica`.

**`ContentLevel`**: `minimalista`, `normal`, `abundante`. Lo elige el usuario para toda la mudanza.

**`Material`**: `cinta_adhesiva`, `rotulador`, `etiqueta`, `plastico_burbuja`, `papel_embalar`, `film_estirable`, `manta_proteccion`, `cantonera`.

**`MaterialUnit`**: `rollo`, `unidad`, `kg`.

**`PackingWarning`**:

| Código | Cuándo |
|---|---|
| `EMPTY_PLAN` | El resultado tiene 0 cajas y 0 muebles. |
| `ESTIMATED_ITEMS_INCLUDED` | Algún objeto del inventario es `otro` con volumen estimado. |
| `ROOM_WITHOUT_BOXES` | Alguna habitación resulta con 0 cajas (p. ej. tipo con contenido base 0 y sin contenedores). |

### 4.2 Value objects

**`BoxSpec`**: `size: BoxSize`, `volume_m3: Decimal` (> 0).

**`InventoryItem`**: `catalog_key`, `name`, `quantity: int` (1–50), `unit_volume: Volume`, `category: ItemCategory`, `fragile: bool`, `is_estimated: bool`. Propiedad derivada `total_volume`.

Se construye a partir del catálogo (ver §6.2), nunca a partir de volúmenes enviados por el cliente salvo en `otro`.

**`RoomInventory`**: `label: str`, `room_type: RoomType`, `items: tuple[InventoryItem, ...]`. Invariantes:

- `label` tras `strip()`: entre 1 y 60 caracteres, sin caracteres de control (categoría Unicode `Cc`).
- Máximo 100 objetos distintos por habitación.
- Sin `catalog_key` repetidas, excepto `otro` (la fusión ocurre antes, en aplicación).

**`ContentRule`**: `kind: ContentKind`, `volume_m3: Decimal` (≥ 0).

**`MaterialLine`**: `material: Material`, `quantity: int` (> 0), `unit: MaterialUnit`.

### 4.3 Entidades

**`PackingRules`**: reglas versionadas cargadas desde infraestructura.

| Campo | Tipo | Invariante |
|---|---|---|
| `version` | str | semver |
| `boxes` | mapa `BoxSize → BoxSpec` | contiene los 3 tamaños |
| `fill_factor` | Decimal | en [0,50, 1,00] |
| `safety_margin` | Decimal | en [0,00, 0,50] |
| `level_multipliers` | mapa `ContentLevel → Decimal` | los 3 niveles, cada uno > 0 |
| `kind_packing` | mapa `ContentKind → (BoxSize, fragile: bool)` | los 6 tipos |
| `item_contents` | mapa `catalog_key → tuple[ContentRule]` | claves con formato válido |
| `room_base_contents` | mapa `RoomType → tuple[ContentRule]` | todos los `RoomType` presentes (pueden tener tupla vacía) |
| `material_rules` | coeficientes de §5.4 | todos > 0 |

**`RoomPacking`**: `label`, `room_type`, `boxes: mapa BoxSize → int`, `fragile_boxes: int`, `content_volume: Volume`, `furniture_volume: Volume`.

**`PackingPlan`** (agregado):

| Campo | Contenido |
|---|---|
| `rooms` | `tuple[RoomPacking, ...]` en el mismo orden de entrada |
| `boxes_to_buy` | mapa `BoxSize → int` (con margen) |
| `fragile_boxes` | int (sin margen) |
| `materials` | `tuple[MaterialLine, ...]` en el orden del enum `Material`, omitiendo cantidades 0 |
| `furniture_volume` | `Volume` |
| `boxed_volume` | `Volume` |
| `total_volume` | `Volume` |
| `content_level` | `ContentLevel` |
| `rules_version` | str |
| `catalog_version` | str |
| `warnings` | `frozenset[PackingWarning]` |

### 4.4 Servicio de dominio: `PackingCalculator`

`calculate(rooms, content_level, rules, catalog_version) -> PackingPlan`. Aplica las reglas de §5 en este orden: contenido por habitación → agrupación por (tamaño, fragilidad) → cajas por habitación → totales con margen → materiales → volúmenes → warnings.

## 5. Reglas de negocio

### 5.1 Contenido suelto

| ID | Regla |
|---|---|
| RN-01 | El contenido de una habitación es la suma de: (a) para cada objeto con perfil en `item_contents`, el volumen de cada `ContentRule` × `quantity`; y (b) las `ContentRule` de `room_base_contents` de su `room_type`. |
| RN-02 | El volumen de contenido de cada tipo se multiplica por `level_multipliers[content_level]`. El multiplicador **no** afecta al volumen de los muebles. |
| RN-03 | Los objetos sin perfil (camas, sillas, electrodomésticos, `otro`…) no aportan contenido suelto. |

### 5.2 Cajas

| ID | Regla |
|---|---|
| RN-04 | Cada tipo de contenido se asigna a un tamaño de caja y a una fragilidad según `kind_packing`. Dentro de una habitación, los volúmenes se agrupan por par (tamaño, fragilidad). |
| RN-05 | Para cada grupo con volumen > 0: `cajas = ⌈ volumen / (volumen_caja × fill_factor) ⌉`. Volumen 0 → 0 cajas. |
| RN-06 | Las cajas frágiles de una habitación son las de los grupos con fragilidad `true`. Se cuentan también dentro del total de su tamaño. |
| RN-07 | Las cajas por habitación **no** llevan margen (son las que se etiquetan). |
| RN-08 | Cajas a comprar por tamaño: `⌈ suma_habitaciones × (1 + safety_margin) ⌉` si la suma es > 0; 0 si la suma es 0. |

### 5.3 Volúmenes

| ID | Regla |
|---|---|
| RN-09 | `furniture_volume` = suma de `total_volume` de todos los objetos de todas las habitaciones. |
| RN-10 | `boxed_volume` = suma, sobre las cajas por habitación (sin margen), de `cajas × volumen_caja`. |
| RN-11 | `total_volume` = `furniture_volume` + `boxed_volume`. |
| RN-12 | Todos los volúmenes se calculan con precisión completa y se redondean a 2 decimales (`ROUND_HALF_UP`) solo al presentar. |

### 5.4 Materiales

Todas las cantidades se redondean hacia arriba (`⌈ ⌉`). Las líneas con cantidad 0 se omiten.

| ID | Material | Unidad | Base de cálculo | Coeficiente v1.0.0 |
|---|---|---|---|---|
| RN-13 | `cinta_adhesiva` | rollo | cajas a comprar (total) | 1 cada 15 |
| RN-14 | `rotulador` | unidad | cajas a comprar (total) | 1 cada 40 |
| RN-15 | `etiqueta` | unidad | cajas a comprar (total) | 1 por caja |
| RN-16 | `plastico_burbuja` | rollo (1 × 10 m) | cajas frágiles + unidades de objetos frágiles | 1 cada 3 |
| RN-17 | `papel_embalar` | kg | cajas frágiles | 1 por caja |
| RN-18 | `film_estirable` | rollo | unidades de objetos de categoría `mueble` | 1 cada 5 |
| RN-19 | `manta_proteccion` | unidad | unidades de objetos `mueble` o `electrodomestico` con volumen unitario ≥ 0,50 m³ | 1 por objeto |
| RN-20 | `cantonera` | unidad | unidades de objetos frágiles | 4 por objeto |

"Unidades de objetos" significa la suma de `quantity`. Las cajas frágiles usadas en RN-16 y RN-17 son sin margen.

### 5.5 Warnings

| ID | Regla |
|---|---|
| RN-21 | `EMPTY_PLAN` si no hay ninguna caja y `furniture_volume` es 0. |
| RN-22 | `ESTIMATED_ITEMS_INCLUDED` si algún objeto tiene `is_estimated = true`. |
| RN-23 | `ROOM_WITHOUT_BOXES` si alguna habitación tiene 0 cajas. |
| RN-24 | El resultado incluye siempre `rules_version` y `catalog_version`, para que sea reproducible. |

### 5.6 Ejemplos de referencia (reglas v1.0.0, nivel `normal`)

**Ejemplo A — Dormitorio**: `armario_2_puertas` ×1, `mesita_noche` ×2, `cama_doble` ×1.

- Grande no frágil: ropa 0,30 + textil base 0,10 = 0,40 → 0,40 / (0,096 × 0,85) = 4,90 → **5 grandes**.
- Mediana no frágil: varios 0,03 × 2 = 0,06 → 0,06 / (0,061 × 0,85) = 1,16 → **2 medianas**.
- Cajas a comprar: grandes ⌈5 × 1,10⌉ = 6; medianas ⌈2 × 1,10⌉ = 3.
- Muebles: 1,50 + 0,30 + 2,00 = 3,80 m³. Cajas: 5 × 0,096 + 2 × 0,061 = 0,602 m³. **Total 4,40 m³**.
- Materiales: cinta 1, rotulador 1, etiquetas 9, film 1 (4 muebles), mantas 2 (armario y cama).

**Ejemplo B — Cocina**: `frigorifico` ×1, `lavavajillas` ×1, `microondas` ×1.

- Mediana frágil: menaje base 0,40 → 7,71 → **8 medianas frágiles**.
- Mediana no frágil: varios base 0,10 → 1,93 → **2 medianas**.
- Cajas a comprar: medianas ⌈10 × 1,10⌉ = 11.
- Muebles: 1,00 + 0,40 + 0,06 = 1,46 m³. Cajas: 10 × 0,061 = 0,61 m³. **Total 2,07 m³**.
- Materiales: cinta 1, rotulador 1, etiquetas 11, burbuja ⌈(8 + 1) / 3⌉ = 3, papel 8 kg, mantas 1 (frigorífico), cantoneras 4 (microondas).

Estos ejemplos son criterios de aceptación (CA-10 y CA-11).

## 6. Capa de aplicación

### 6.1 Puertos

| Puerto | Firma | Tipo | Implementación (infra) |
|---|---|---|---|
| `PackingRulesRepository` | `get_rules() -> PackingRules` | síncrono | `JsonPackingRulesRepository` |
| `CatalogRepository` | `get_catalog() -> Catalog` | síncrono | ya existe (spec 01) |

Ambos sirven datos cargados en memoria al arrancar, sin I/O por petición, así que son síncronos (criterio de la spec 01 v1.1: async solo donde hay I/O).

### 6.2 Caso de uso `EstimatePacking`

**Entrada** (`EstimatePackingCommand`, frozen dataclass):

- `content_level: ContentLevel`
- `rooms: tuple[RoomInput, ...]` (de 1 a 30), donde `RoomInput` = `label: str`, `room_type: RoomType`, `items: tuple[ItemInput, ...]`.
- `ItemInput` = `catalog_key: str`, `quantity: int`, `estimated_volume_m3: Decimal | None`.

**Flujo**

1. Obtener catálogo y reglas.
2. Para cada habitación, resolver los objetos contra el catálogo:
   - `catalog_key` inexistente → `UnknownCatalogKeyError` (aquí la entrada viene del usuario, no del modelo: no se reclasifica).
   - Objeto de catálogo distinto de `otro`: el volumen sale **siempre** del catálogo; `estimated_volume_m3` se ignora.
   - `otro`: requiere `estimated_volume_m3` en [0,01, 3,00]; si no → `InvalidEstimatedVolumeError`. Se marca `is_estimated = true`.
   - Claves repetidas (excepto `otro`) se fusionan sumando cantidades; la cantidad resultante debe seguir en [1, 50].
3. Construir `RoomInventory` (valida etiqueta y límites).
4. Comprobar que las etiquetas son únicas sin distinguir mayúsculas ni espacios extremos → si no, `DuplicateRoomLabelError`.
5. `PackingCalculator.calculate`.
6. Devolver `PackingPlanResult` (frozen dataclass que reutiliza las entidades del dominio, sin Pydantic; mismo criterio que `RoomAnalysisResult`).

El caso de uso es **síncrono**: es cálculo puro sobre datos en memoria, acotado por los límites de entrada.

**Errores**

| Error | HTTP (en la API) |
|---|---|
| `UnknownCatalogKeyError` | 422 `UNKNOWN_CATALOG_KEY` |
| `InvalidEstimatedVolumeError` | 422 `VALIDATION_ERROR` |
| `DuplicateRoomLabelError` | 422 `DUPLICATE_ROOM_LABEL` |
| `ValueError` de invariantes de dominio (cantidad, etiqueta, límites) | 422 `VALIDATION_ERROR` |

## 7. Capa de infraestructura

### 7.1 `JsonPackingRulesRepository`

- Fichero: `data/packing_rules.json`, versionado en el repo.
- Se carga y valida con Pydantic **en infraestructura** al arrancar y se mapea a `PackingRules` de dominio.
- **Validación cruzada al arrancar** (en el punto de composición): todas las claves de `item_contents` deben existir en el catálogo de la spec 01. Si falla, la aplicación no arranca.

Esquema (fragmento):

```json
{
  "version": "1.0.0",
  "fill_factor": 0.85,
  "safety_margin": 0.10,
  "boxes": {
    "pequena": { "volume_m3": 0.036, "dimensions_cm": [40, 30, 30] },
    "mediana": { "volume_m3": 0.061, "dimensions_cm": [50, 35, 35] },
    "grande":  { "volume_m3": 0.096, "dimensions_cm": [60, 40, 40] }
  },
  "level_multipliers": { "minimalista": 0.6, "normal": 1.0, "abundante": 1.5 },
  "kind_packing": {
    "libros": { "box": "pequena", "fragile": false }
  },
  "item_contents": {
    "armario_2_puertas": [ { "kind": "ropa", "volume_m3": 0.30 } ]
  },
  "room_base_contents": {
    "dormitorio": [ { "kind": "textil", "volume_m3": 0.10 } ]
  },
  "materials": {
    "cinta_adhesiva_boxes_per_roll": 15
  }
}
```

`dimensions_cm` es informativo (para la UI y el PDF); el cálculo usa `volume_m3`.

### 7.2 Reglas iniciales v1.0.0

**Tipos de contenido**

| Tipo | Caja | Frágil |
|---|---|---|
| libros | pequena | no |
| ropa | grande | no |
| textil | grande | no |
| varios | mediana | no |
| menaje | mediana | sí |
| electronica | mediana | sí |

**Perfiles de contenido por mueble** (m³ por unidad, nivel `normal`)

| catalog_key | Contenido |
|---|---|
| armario_2_puertas | ropa 0,30 |
| armario_3_puertas | ropa 0,45 |
| comoda | ropa 0,15 |
| mesita_noche | varios 0,03 |
| estanteria | libros 0,20 |
| aparador | menaje 0,15 |
| mueble_tv | varios 0,08 + electronica 0,04 |
| escritorio | libros 0,06 |

**Contenido base por tipo de habitación** (m³, nivel `normal`)

| room_type | Contenido |
|---|---|
| salon | varios 0,10 + textil 0,05 |
| dormitorio | textil 0,10 |
| cocina | menaje 0,40 + varios 0,10 |
| bano | varios 0,05 |
| comedor | menaje 0,05 |
| despacho | libros 0,10 + electronica 0,04 |
| infantil | varios 0,20 + ropa 0,10 |
| trastero | varios 0,30 |
| terraza | varios 0,05 |
| otro | varios 0,05 |

**Materiales**: coeficientes de la tabla de §5.4.

Son valores orientativos para la v1.0.0. Al estar versionados, ajustarlos es un cambio de datos con su propio PR y sin tocar código.

## 8. Interfaz API

### `POST /api/v1/packing/estimate`

**Request** (`application/json`, cuerpo ≤ 256 KB):

```json
{
  "content_level": "normal",
  "rooms": [
    {
      "label": "Dormitorio principal",
      "room_type": "dormitorio",
      "items": [
        { "catalog_key": "armario_2_puertas", "quantity": 1 },
        { "catalog_key": "otro", "quantity": 1, "estimated_volume_m3": "0.40" }
      ]
    }
  ]
}
```

Validación de schema en la API:

- Modelos Pydantic con `extra="forbid"` (campos desconocidos → 422).
- `estimated_volume_m3` como decimal; se rechazan `NaN` e `Infinity`.
- `quantity` entero estricto (no se acepta `"1"` ni `1.5`).
- Límites de longitud de listas (1–30 habitaciones, ≤ 100 objetos por habitación) también en el schema, para cortar antes de llegar al caso de uso.

**Response 200**

```json
{
  "content_level": "normal",
  "rules_version": "1.0.0",
  "catalog_version": "1.0.0",
  "rooms": [
    {
      "label": "Dormitorio principal",
      "room_type": "dormitorio",
      "boxes": { "pequena": 0, "mediana": 2, "grande": 5 },
      "fragile_boxes": 0,
      "content_volume_m3": "0.46",
      "furniture_volume_m3": "3.80"
    }
  ],
  "boxes_to_buy": { "pequena": 0, "mediana": 3, "grande": 6 },
  "fragile_boxes": 0,
  "materials": [
    { "material": "cinta_adhesiva", "quantity": 1, "unit": "rollo" }
  ],
  "furniture_volume_m3": "3.80",
  "boxed_volume_m3": "0.60",
  "total_volume_m3": "4.40",
  "warnings": []
}
```

Todos los volúmenes se serializan como string con 2 decimales (`ROUND_HALF_UP`). `boxes` incluye siempre los tres tamaños, aunque valgan 0.

**Errores**: formato común de la spec 00.

| HTTP | `code` |
|---|---|
| 413 | `PAYLOAD_TOO_LARGE` |
| 422 | `VALIDATION_ERROR`, `UNKNOWN_CATALOG_KEY`, `DUPLICATE_ROOM_LABEL` |
| 429 | `RATE_LIMITED` |

**Rate limiting**: 30 peticiones/minuto por IP (configurable). Es más permisivo que la spec 01 porque no consume cuota de LLM, pero sigue acotando el abuso.

## 9. Seguridad (OWASP)

| ID | Riesgo | Categoría | Mitigación |
|---|---|---|---|
| R-01 | Endpoint sin autenticación. | A01 Broken Access Control | Rate limiting. Coste bajo (sin LLM). **Pendiente**: autenticación con la spec 03. |
| R-02 | Manipulación de volúmenes por el cliente para falsear el total (y después el presupuesto). | A04 Insecure Design / A08 Integrity | El servidor recalcula los volúmenes desde el catálogo; solo `otro` admite volumen del cliente, y acotado a [0,01, 3,00]. |
| R-03 | Consumo excesivo de recursos con cargas grandes. | A04 / API4 Unrestricted Resource Consumption | Límite de cuerpo 256 KB, límites de listas en el schema y en el dominio, rate limiting. |
| R-04 | Inyección vía `label` (XSS en el frontend, inyección en el PDF de la spec 08). | A03 Injection | Validación de longitud y de caracteres de control. La etiqueta se trata siempre como texto: escape en el frontend y en la generación del PDF (requisito para specs 08 y 09). |
| R-05 | Valores numéricos anómalos (`NaN`, `Infinity`, floats). | A03 / A04 | Decimal en todo el cálculo, rechazo de `NaN`/`Infinity`, tipos estrictos. |
| R-06 | Mass assignment con campos inesperados. | A04 / API6 | `extra="forbid"` en los schemas. |
| R-07 | Alteración de las reglas de cálculo. | A08 Software and Data Integrity | Reglas versionadas en el repo, cambios solo por PR, validación al arrancar y versión incluida en cada resultado. |
| R-08 | Filtrado de detalles internos en errores. | A05 Security Misconfiguration | Mapeo de excepciones a códigos genéricos, sin trazas. |

## 10. Casos límite

| ID | Caso | Resultado esperado |
|---|---|---|
| CL-01 | Habitación sin objetos y tipo con contenido base (p. ej. `trastero`) | Cajas solo por contenido base |
| CL-02 | Lista de habitaciones vacía | 422 `VALIDATION_ERROR` |
| CL-03 | 31 habitaciones | 422 `VALIDATION_ERROR` |
| CL-04 | `catalog_key` inexistente | 422 `UNKNOWN_CATALOG_KEY` |
| CL-05 | `otro` sin `estimated_volume_m3` o con 5,00 | 422 `VALIDATION_ERROR` |
| CL-06 | Objeto de catálogo con `estimated_volume_m3: "99"` | Se ignora; se usa el volumen del catálogo |
| CL-07 | Dos habitaciones "Dormitorio" y " dormitorio " | 422 `DUPLICATE_ROOM_LABEL` |
| CL-08 | `label` vacío, solo espacios o con `\u0000` | 422 `VALIDATION_ERROR` |
| CL-09 | `label` con `<script>` | Se acepta tal cual (no es un carácter de control) y se devuelve como texto; el escape es responsabilidad de quien lo pinte |
| CL-10 | Misma clave dos veces con 30 + 30 unidades | 422 (60 > 50 tras fusionar) |
| CL-11 | `quantity: 1.5` o `"2"` | 422 `VALIDATION_ERROR` |
| CL-12 | `estimated_volume_m3: NaN` | 422 `VALIDATION_ERROR` |
| CL-13 | Campo extra en el cuerpo (`"price": 0`) | 422 `VALIDATION_ERROR` |
| CL-14 | Todo con nivel `minimalista` | Menos cajas; muebles sin cambios |
| CL-15 | Cuerpo de 300 KB | 413 `PAYLOAD_TOO_LARGE` |

## 11. Criterios de aceptación

**Dominio**

- **CA-01**: Dado un grupo con volumen exactamente igual a la capacidad útil de N cajas, cuando se calculan las cajas, entonces salen N (sin caja extra por redondeo).
- **CA-02**: Dado un grupo con volumen ligeramente superior a esa capacidad, entonces salen N + 1.
- **CA-03**: Dado un grupo con volumen 0, entonces 0 cajas.
- **CA-04**: Dados menaje y electrónica en la misma habitación, cuando se calcula, entonces se agrupan en el mismo grupo (mediana, frágil) y cuentan como cajas frágiles.
- **CA-05**: Dado el nivel `minimalista`, cuando se calcula el ejemplo A, entonces salen 3 grandes (0,24 / 0,0816 = 2,94) y el volumen de muebles no cambia.
- **CA-06**: Dados objetos sin perfil de contenido (cama, silla), entonces no aportan contenido suelto.
- **CA-07**: El margen se aplica solo al total por tamaño: 5 → 6, 2 → 3, 0 → 0.
- **CA-08**: Las líneas de materiales con cantidad 0 no aparecen y el resto sigue el orden del enum.
- **CA-09**: Cada regla de material RN-13 a RN-20 tiene un test parametrizado con al menos un caso en el borde del redondeo (p. ej. 15 cajas → 1 rollo; 16 → 2).
- **CA-10**: El ejemplo A de §5.6 produce exactamente las cajas, volúmenes y materiales indicados.
- **CA-11**: El ejemplo B de §5.6 produce exactamente las cajas, volúmenes y materiales indicados.
- **CA-12**: Warnings: `EMPTY_PLAN`, `ESTIMATED_ITEMS_INCLUDED` y `ROOM_WITHOUT_BOXES` aparecen en sus casos y no en los demás.
- **CA-13**: `RoomInventory` rechaza etiquetas vacías, de más de 60 caracteres o con caracteres de control, y más de 100 objetos.
- **CA-14**: `PackingRules` rechaza `fill_factor` y `safety_margin` fuera de rango, tamaños o niveles o tipos ausentes, y `room_base_contents` sin todos los `RoomType`.

**Aplicación**

- **CA-15**: Dado un objeto de catálogo con volumen estimado enviado por el cliente, cuando se ejecuta el caso de uso, entonces se usa el volumen del catálogo (CL-06).
- **CA-16**: Dada una clave inexistente, entonces `UnknownCatalogKeyError` y no se llama al calculador.
- **CA-17**: Dado `otro` con volumen fuera de [0,01, 3,00] o ausente, entonces `InvalidEstimatedVolumeError`.
- **CA-18**: Dadas claves repetidas en una habitación, entonces se fusionan; si superan 50, error.
- **CA-19**: Dadas etiquetas duplicadas sin distinguir mayúsculas ni espacios extremos, entonces `DuplicateRoomLabelError`.

**Infraestructura**

- **CA-20**: `data/packing_rules.json` del repo carga sin errores; un JSON inválido impide arrancar.
- **CA-21**: Si `item_contents` incluye una clave que no está en el catálogo, la aplicación no arranca.

**API**

- **CA-22**: Una petición válida devuelve 200 con el esquema de §8, volúmenes como string y los tres tamaños en `boxes`.
- **CA-23**: Los casos CL-02 a CL-08 y CL-10 a CL-15 devuelven el código HTTP y el `code` indicados.
- **CA-24**: Ninguna respuesta de error contiene trazas ni nombres de clase internos.

## 12. Estrategia de tests

| Capa | Tipo | Herramientas | Cobertura objetivo |
|---|---|---|---|
| domain | unitarios | pytest, parametrize | ≥ 90 % |
| application | unitarios con fakes de los repositorios | pytest | ≥ 90 % |
| infrastructure | integración con el JSON real y con JSON inválidos en `tmp_path` | pytest | — |
| api | integración | `TestClient` | — |

- Los tests de dominio usan unas `PackingRules` construidas en un fixture, **no** el JSON real, para que cambiar coeficientes no rompa los tests de lógica. Los ejemplos de §5.6 (CA-10 y CA-11) sí se comprueban además contra el JSON real en un test de integración, como test de regresión de la v1.0.0 de las reglas.
- Opcional: tests de propiedades con `hypothesis` (p. ej. "más contenido nunca produce menos cajas", "el total de cajas a comprar ≥ suma de cajas por habitación").
- Los contratos de import-linter de la spec 01 ya cubren las nuevas carpetas.

## 13. Plan de implementación

1. Dominio: enums, value objects, `PackingRules`, `PackingCalculator` + tests (CA-01 a CA-14).
2. Aplicación: puerto de reglas, comando, resultado, errores, `EstimatePacking` + tests con fakes (CA-15 a CA-19).
3. Infraestructura: `data/packing_rules.json`, repositorio, validación cruzada con el catálogo + tests (CA-20, CA-21).
4. API: endpoint, schemas estrictos, mapeo de errores, límite de cuerpo, rate limiting + tests (CA-22 a CA-24).

Cada paso es una rama y un PR independiente con el CI en verde.

## 14. Historial

| Versión | Cambios |
|---|---|
| 1.0 | Versión inicial: contenido suelto por perfiles y contenido base, cajas por (tamaño, fragilidad), margen solo en compra, materiales, volumen total, contrato de API y OWASP. |

## 15. Extensión por la spec 06 (inventario y plan de cajas)

La spec 06 reutiliza este cálculo para el plan de cajas detallado de una mudanza, y `/packing/estimate` pasa a usar **el mismo cálculo de dominio** (spec 06 RN-19, CA-13). Cambios que afectan a esta spec:

- **Un solo cálculo en el dominio.** El reparto en cajas lo hace una función pura que combina dos fuentes: (a) objetos `boxable` del inventario (first-fit decreasing, spec 06 RN-16 y RN-17) y (b) el contenido estimado de §5.1 (perfiles de mueble y contenido base) como líneas sintéticas. Para cada tipo de contenido y habitación, el volumen **inventariado** de ese tipo se **descuenta** del estimado (`máx(0, estimado − inventariado)`); solo descuentan los objetos que entran en caja, tienen volumen y se empaquetan en el mismo grupo (tamaño de caja y delicadeza) que el estimado de su tipo. Las líneas sintéticas restantes heredan la fragilidad de su tipo (`kind_packing`).
- **Con objetos de la spec 01 el resultado no cambia.** Ningún objeto de la spec 01 es `boxable`, así que todo el contenido sigue siendo estimado y las cifras (incluidos los ejemplos A y B de §5.6) son **idénticas** a las de la v1.0.0; lo comprueba un test con inventarios aleatorios frente al algoritmo original de la v1.0.0 conservado como oráculo en los tests. Ningún caso con solo contenido estimado da menos cajas que antes.
- **Los tests de esta spec no se relajan.** Los tests de dominio y de aplicación de §12 siguen pasando sin cambios sobre el cálculo compartido; solo cambian las comprobaciones de `rules_version` (1.0.0 → 1.1.0).
- **Contrato de `/packing/estimate`:** sin cambios de campos. El catálogo ampliado (spec 06 §6) incorpora claves `boxable` (libros, menaje, cuadros pequeños...): enviadas a este endpoint se empaquetan y se descuentan del estimado. Se añade un tope de cajas por petición (`MAX_PLAN_BOXES`): superarlo es `409 RESOURCE_LIMIT_REACHED`.
- **Cantidades:** `InventoryItem` y el contrato de `/packing/estimate` mantienen el máximo de 50 unidades por objeto. El máximo de 1000 de la spec 06 solo se aplica a las entradas `bulk` del inventario.
- **Materiales (§5.4):** los objetos que van en caja no piden cantoneras ni mantas (RN-16, RN-19 y RN-20 solo cuentan los objetos que quedan fuera de cajas); su protección es la caja delicada (burbuja y papel).
- **Versión de las reglas:** `data/packing_rules.json` pasa a **1.1.0** (añade `category_content_kinds`). Los resultados de la 1.0.0 y la 1.1.0 **pueden diferir** porque el algoritmo cambia cuando hay objetos `boxable`; con las claves de la spec 01 coinciden. Las reglas llevan el mismo guardarraíl que el catálogo: `data/packing_rules.lock.json` guarda el semver y el hash de contenido de la última versión publicada y un test falla si el contenido cambia sin subir el semver.

### Cifras de `/packing/estimate`: v1.0.0 frente a 1.1.0 (aprobadas en el Paso 6 de la spec 06)

"Antes" = algoritmo de la v1.0.0 tratando las claves nuevas como mobiliario. Cajas a comprar = pequeñas/medianas/grandes (total).

| Caso | Antes | Ahora | Diferencia |
|---|---|---|---|
| A. Ejemplo A de §5.6 | 0/3/6 (9) | 0/3/6 (9) | 0 % |
| B. Ejemplo B de §5.6 | 0/11/0 (11) | 0/11/0 (11) | 0 % |
| C. Salón con objetos de la spec 01 | 16/6/2 (24) | 16/6/2 (24) | 0 % |
| D. Piso de 4 habitaciones, nivel abundante | 20/21/15 (56) | 20/21/15 (56) | 0 % |
| E. Dormitorio con 30 fardos de ropa inventariados | 0/0/8 (8) | 0/0/8 (8) | 0 %; el volumen total baja de 5,32 a 4,87 m³ porque la ropa ya no cuenta además como mobiliario |
| F. Despacho con 50 libros inventariados | 14/2/0 (16) | 14/2/0 (16) | 0 %; el volumen total baja de 1,94 a 1,89 m³ por el mismo motivo |
| G. Cocina con vajilla, batería, 2 cajones de menaje y 12 copas inventariados | 0/11/0 (11) | 0/14/0 (14) | **+27 %**: los objetos inventariados son indivisibles y los no delicados (batería, cajones) ya no se mezclan con los delicados, así que quedan huecos sin rellenar; las cantoneras bajan de 52 a 0 porque los objetos embalados no las piden |
| H. Cocina con 6 copas inventariadas | 0/11/0 (11) | 0/11/0 (11) | 0 % |
| I. Salón con cuadros, espejo y 50 libros | 0/3/2 (5) | 4/3/2 (9) | **+80 %**: cuadros pequeños, espejo pequeño y libros pasan a ir en cajas (antes solo sumaban volumen de mobiliario); aparece una caja delicada |

**Origen de las diferencias (RN-19 de la spec 06).** Solo cambian los casos con objetos `boxable` (G e I): los objetos inventariados son indivisibles, no se mezclan delicados con no delicados y los que antes contaban como mobiliario ahora van en caja. Con objetos de la spec 01 (A a D) y con ropa o libros que se descuentan del estimado (E, F, H) las cajas no cambian. Los casos A a D los fija un test frente al algoritmo v1.0.0 conservado como oráculo; G, H e I se **reverificaron el 2026-10-04** con `POST /packing/estimate` (nivel normal: G → 0/14/0, H → 0/11/0, I → 4/3/2) y el caso del salón de cinco muebles se repite en la guía manual (`docs/pruebas-manuales.md`, PM-P08: plan detallado y estimador dan exactamente lo mismo).

## 16. Historial (ampliación)

| Versión | Cambios |
|---|---|
| 1.1 | Cálculo compartido con la spec 06 (§15) y reglas `1.1.0`. Con objetos de la spec 01 las cifras de §5.6 no cambian; con objetos `boxable` pueden diferir (tabla de §15). |
