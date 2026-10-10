# Spec 11 — Presupuesto orientativo de mudanza

| | |
|---|---|
| **Versión** | 1.2 (decisiones de la Fase 0 incorporadas; lista para implementar) |
| **Depende de** | 02/06 (volumen y plan de cajas), 03/03b (auth, cuotas), 04 (frontend), 07a (ayudas de campo), 09 (modelo por mudanza, planificador y catálogo de tareas), 10 (fotos) |
| **Habilita** | Herramienta de lectura del asistente `get_budget_summary` (spec posterior), PDF del presupuesto, futuras integraciones comerciales |
| **Fuera de alcance** | Geocodificación de direcciones, rutas reales, peajes y tráfico, precios en tiempo real o scraping, reservas y pagos, seguros, mudanzas desde/hacia islas, Ceuta, Melilla o el extranjero, exportación a PDF, herramienta del asistente, derivar `change_municipality` del planificador a partir de los municipios |
| **Metodología** | SDD: esta spec manda. Código y tests se derivan de ella. |

### Changelog

#### v1.3 (catálogo del TFM)

- **Catálogo en fichero plano:** `data/geo/municipalities.csv` (selección de municipios para el TFM) genera `municipalities.v1.json` con `scripts/build_municipality_catalog.py`; el JSON incluye `attribution`, que la respuesta del presupuesto devuelve como `geo_attribution`. Sin referencias a datos «Demo».
- **Lista desplegable:** `GET /api/v1/geo/municipalities` admite `q` vacío y devuelve los municipios catalogados (`limit` ≤ 50); el combobox los muestra al enfocar.

- **Pruebas en pro con datos ficticios:** `data/budget/tariff.v1.json` (ficticio, pendiente de revisión) es el tarifario por defecto; `BUDGET_ALLOW_SYNTHETIC=true` permite en pro usar datos `synthetic` (la pantalla avisa «Datos de prueba»). Con datos reales, `synthetic:false` y sin la variable.

#### v1.2 (hallazgos de la implementación)

- **Datos sintéticos en pro (D14):** en lugar de impedir el arranque, el presupuesto queda no disponible (503 `BUDGET_UNAVAILABLE`); así el código puede desplegarse antes de tener datos reales. Un fichero **inválido** sí impide arrancar.
- **`NO_INVENTORY` (5.3):** se produce cuando el plan no tiene **volumen**. Una mudanza solo con muebles (0 cajas) tiene volumen que cotizar y sí tiene presupuesto.
- **Buscador (8):** orden por prefijo del nombre o denominación; después, por texto que empieza en una palabra («la coruña» en «La Coruña»); en cada grupo, población descendente y alfabético.

- **Escenario C, paso 5 (5.6): coste de la furgoneta monótono.** Los tests de propiedades hallaron que la fórmula literal `días × tarifa + km_extra × precio_km_extra` puede **bajar** al subir el volumen o la distancia: con 402 km y 200 km incluidos por día, 1 día cuesta 90 + 202 × 0,90 = 271,80 € y 2 días cuestan 180 + 2 × 0,90 = 181,80 €. Refinamiento: el coste de la furgoneta es el **mínimo** entre alquilar los `días` calculados y alquilar más días hasta cubrir los km (suelo y techo de `km_total / km_incluidos`). Nunca supera al de la fórmula literal, coincide con ella cuando los km extra son baratos y garantiza la monotonía de C sin imponer reglas al tarifario.
- **Zona de precio (5.9):** el multiplicador se aplica a cada partida de transporte de A y B (`base`, `packing`, `assembly`), no al total; las plantas no se multiplican. Así las partidas conservan `min ≤ typical ≤ max` con multiplicadores que cruzan 1,0.

#### v1.1 (decisiones sobre la Fase 0)

- **Materiales: una única fuente de verdad (5.7, Anexo A).** Las **cantidades** salen del plan de cajas (cajas por tamaño, rollos de cinta, rollos de burbuja, kg de papel, film, mantas, cantoneras...). El tarifario solo contiene **precios por unidad de referencia**, con su producto de referencia. Se eliminan `boxes_per_tape_roll` y `bubble_m_per_fragile_box` (y su validación). Fórmula: `materiales = Σ cantidad_del_plan(material) × precio(material)`.
- **Materiales con categoría (5.7).** Cada código de material del plan tiene en el tarifario un precio y una categoría: `packing_materials` (cajas, papel, cinta, burbuja) o `furniture_protection` (film, mantas, cantoneras). **B** incluye solo `packing_materials`; **C** ambas; **A** ninguna (van en `packing_per_m3`). Rotulador y etiquetas no se valoran. Los códigos del plan **sin precio** no se ignoran en silencio: salen en `unpriced_materials` y en un supuesto visible.
- **`LOW_INVENTORY_CONFIDENCE` (5.11)** se activa con `provisional_count > 0` o `ESTIMATED_ITEMS_INCLUDED` del plan. **Limitación conocida:** los objetos añadidos a mano no se distinguen del resto en el plan (06 no se modifica).
- **Volumen y contenido del plan (5.3).** `ContentLevel.NORMAL`, como el planificador. El volumen es `total_volume` del plan (volumen de las cajas más el mobiliario), no la suma de los objetos: es el volumen de carga que cotizan las empresas.
- **Monotonía con la distancia (5.4, 9).** El validador del tarifario exige que `min_job`, `fixed` y `per_m3` no decrezcan entre bandas, en `min`, `typical` y `max`, y que `local_km_default ≤ local_max_km`.
- **Escenario C: monotonía con el volumen (5.4, 5.6, AC-05).** `min`, `typical` y `max` de **cada serie** se calculan como el **mínimo entre furgonetas**, con sus propios parámetros y su propio volumen (`V_min`, `V_typ`, `V_max`). El **desglose de C muestra solo la columna típica** (furgoneta elegida por el caso típico, con su id en los supuestos). La invariante `min ≤ typical ≤ max` se exige **por partida solo en A y B**; en C, en los **totales**. La UI avisa de que la furgoneta puede cambiar según el caso.
- **Tareas del planificador (11, AC-15).** `pedir-presupuestos-empresas` y `reservar-furgoneta` pasan a `app_link: budget`; `comprar-material-embalaje` **conserva `box_estimate`** (ahí están las cantidades). Cambio **aditivo** del contrato de 09: nuevo valor `budget` del enum `AppLink`, `catalog_version` 2, mapa `app_link → ruta` en el frontend y robustez ante un `app_link` desconocido.
- **Datos sintéticos (D14, nuevo).** El catálogo de municipios y el tarifario admiten `"synthetic": true`: en pro el presupuesto queda **no disponible** (sin romper el arranque; v1.2) y en dev avisa (`TARIFF_SYNTHETIC` en el presupuesto). Así se puede probar la pantalla sin datos reales ni precios reales. Hasta que el autor confirme la licencia del NGMEP y aporte el tarifario, el repositorio lleva un catálogo de municipios **sintético** y no lleva tarifario real.
- **Elegibilidad de furgonetas en C (5.6).** Una furgoneta es elegible si `cargas(V_max) ≤ max_loads`; si ninguna lo es, `DIY_NOT_REASONABLE`. El conjunto de elegibles es el mismo para las tres series.
- **Ajustes (4.1 nuevo).** `RATE_LIMIT_BUDGET`, `RATE_LIMIT_MUNICIPALITIES`, `TARIFF_MAX_AGE_DAYS`, `BUDGET_TARIFF_PATH` y `MUNICIPALITIES_PATH`, con la convención de `Settings`.

#### v1.0
Versión inicial.

> Escrita **sin conocer los nombres reales del código**. Los marcados *(orientativo)* se mapean en la sección 17 antes de codificar.

---

## 0. Instrucciones para el implementador (Claude Code)

1. Verifica que 02/06, 03b, 07a, 09 y 10 están implementadas. Analiza el repo y completa la **sección 17 (Mapeo)** antes de escribir código.
2. **Reutiliza**: el caso de uso que calcula el plan de cajas (no lo recalcules ni lo dupliques), `resolve_move`, el modelo por mudanza de 09, `Clock`, rate limiting, settings, composition root, catálogo de ayudas de campo de 07a, convención de errores y de tests.
3. Si algo contradice el código existente, **no improvises**: documenta la divergencia y propón la alternativa mínima.
4. Commits pequeños según la sección 15. Tests junto al código.
5. Capas (innegociables): `domain` y `application` no importan FastAPI, SQLAlchemy ni librerías externas de cálculo geográfico. **No se llama a ninguna API externa** (mapas, geocodificación, precios).
6. **Los precios son datos, no código.** Ningún importe real se escribe en el código ni en los tests; los tests usan un tarifario ficticio y claramente marcado como tal.

## 1. Objetivo

Dar al usuario una **estimación orientativa del coste de su mudanza** comparando tres escenarios, a partir de lo que la app ya sabe (volumen y cajas) y de unos pocos datos adicionales (municipios, plantas, ascensor), con **rangos** (mínimo, típico, máximo), desglose y supuestos visibles.

No es una oferta ni un precio vinculante: ayuda a decidir y a pedir presupuestos reales con criterio.

## 2. Alcance

### Dentro
- Entradas del presupuesto por mudanza (municipio origen y destino, plantas, ascensor, desmontaje/montaje, ayudantes).
- Catálogo estático de **municipios de España** con coordenadas, y buscador con autocompletado.
- Estimación de distancia **sin geocodificar direcciones**.
- Tres escenarios: **A** empresa con embalaje, **B** empresa solo transporte, **C** por tu cuenta.
- Tarifario JSON versionado con fuente y fecha por precio, validado al arrancar.
- Pantalla accesible de presupuesto y ayudas de campo en el asistente.
- Enlaces desde tres tareas del planificador.

### Fuera
Ver cabecera.

## 3. Decisiones cerradas

| # | Decisión |
|---|----------|
| D1 | Tres escenarios fijos: `company_full` (empresa con embalaje), `company_transport` (empresa solo transporte), `diy` (por tu cuenta). Se calculan siempre los tres que sean viables. |
| D2 | Cálculo **determinista** en dominio puro con un **tarifario JSON versionado**. **Sin LLM** para calcular nada. |
| D3 | Se **persisten las entradas** (por mudanza) para retomarlas y para futuras herramientas; el **resultado no se persiste**: se calcula bajo demanda desde el plan actual y el tarifario, como las cajas. |
| D4 | La única información de ubicación es el **municipio** de origen y destino (código INE). Sin direcciones, sin geocodificación, sin APIs externas. Distancia = línea recta entre centroides × factor de carretera calibrado, con **corrección manual de km** opcional. |
| D5 | Todo precio del tarifario lleva `min`, `typical`, `max`, **fuente y fecha**; los supuestos se muestran al usuario. |
| D6 | **Incertidumbre de volumen** ± `volume_uncertainty_pct` (por defecto 10 %) ensancha el rango. |
| D7 | Mudanzas con origen o destino en provincias insulares o ciudades autónomas (07, 35, 38, 51, 52) **salvo mismo municipio**, o fuera de España, no se estiman: error controlado con mensaje accionable (pedir presupuestos reales). |
| D8 | Se trabaja sobre la **mudanza resuelta** (`resolve_move`), igual que 07c y 09. |
| D9 | Multiplicador de zona de precio **por provincia** (opcional; por defecto 1,0). |
| D10 | Las cantidades de materiales se **leen del plan de cajas existente** (única fuente de verdad); el presupuesto no recalcula cajas ni materiales. El tarifario solo aporta **precios por unidad de referencia**. |
| D11 | Importes **en euros con IVA incluido** (cliente particular). Se indica explícitamente en la UI. |
| D12 | Los presupuestos reales de empresas usados para calibrar **no se publican con nombres**; en el repositorio solo van valores agregados y la fuente genérica. |
| D13 | Aritmética **en céntimos (enteros)**: toda partida se redondea a céntimo (medio hacia arriba) y se suma como entero; las tarifas unitarias se guardan en euros con hasta 4 decimales. Redondeo de presentación en 5.8. |
| D14 | Catálogo de municipios y tarifario admiten `"synthetic": true` (datos de prueba): en **pro** el presupuesto queda **no disponible** (503 `BUDGET_UNAVAILABLE`, la app arranca) y en dev se avisa (`TARIFF_SYNTHETIC`). |

## 4. Entradas del presupuesto

| Campo *(orientativo)* | Tipo / rango | Defecto | Notas |
|-----------------------|--------------|---------|-------|
| `origin_municipality` | código INE (5 dígitos) del catálogo | — (obligatorio) | Validado contra el catálogo |
| `destination_municipality` | ídem | — (obligatorio) | |
| `origin_floor`, `destination_floor` | entero 0–30 (0 = planta baja) | 0 | |
| `origin_elevator`, `destination_elevator` | `yes` \| `no` \| `unknown` | `unknown` | |
| `distance_km_override` | entero 1–3000 o vacío | vacío | Si se informa, sustituye la estimación |
| `needs_disassembly_assembly` | bool | `false` | Desmontaje y montaje de muebles |
| `diy_helpers` | entero 0–6 | 0 | Personas que ayudan además de ti (escenario C) |
| `diy_helpers_paid` | bool | `false` | Si los ayudantes son contratados (con coste) |

El **volumen** y las **cajas y materiales** no son entradas: salen del plan actual (D10).

### 4.1 Ajustes *(convención de `Settings`)*

| Variable | Defecto | Notas |
|----------|---------|-------|
| `BUDGET_TARIFF_PATH` | `data/budget/tariff.v1.json` | Tarifario. Si el fichero no existe, el presupuesto queda **no disponible** (503 `BUDGET_UNAVAILABLE`) y la app arranca; si existe y es inválido, **no arranca** |
| `MUNICIPALITIES_PATH` | `data/geo/municipalities.v1.json` | Catálogo de municipios (mismo criterio) |
| `TARIFF_MAX_AGE_DAYS` | `180` | Antigüedad a partir de la cual el tarifario se considera antiguo |
| `RATE_LIMIT_BUDGET` | `20/minute` | Por usuario: cálculo del presupuesto (lee el plan de cajas) |
| `RATE_LIMIT_MUNICIPALITIES` | `120/minute` | Por usuario: autocompletado |

## 5. Reglas de negocio

### 5.1 Municipios y distancia
- El catálogo de municipios es la única fuente de ubicación. Un código no existente → error de validación.
- `distance_km_estimated = haversine(centroide_origen, centroide_destino) × road_factor`; `road_factor` es un parámetro del tarifario con su fuente. Mismo municipio → distancia 0.
- `distance_km_used` = `distance_km_override` si existe; si no, la estimada. Se informa `distance_source ∈ {estimated, override}`.
- **Banda de distancia**: se asigna a partir de `distance_km_used` con los tramos del tarifario (p. ej. `local`, `b50`, `b150`, `b400`, `b800`, `b_over`). La banda `local` aplica si mismo municipio o `distance_km_used ≤ local_max_km`.
- Para el escenario C con banda `local`, los kilómetros por trayecto son `local_km_default` (no 0).
- La UI muestra la distancia como **aproximada** y permite corregirla.

### 5.2 Mudanzas no soportadas (D7)
Si origen o destino pertenecen a las provincias 07, 35, 38, 51 o 52 y **no** son el mismo municipio → `ESTIMATE_NOT_SUPPORTED` con `reason: OUTSIDE_PENINSULA`. Misma regla para códigos fuera del catálogo. El mensaje remite a pedir presupuestos a empresas.

### 5.3 Volumen y cajas (de solo lectura)
- Se obtiene un `PlanSummary` del caso de uso existente (`BuildPackingPlan`, con `ContentLevel.NORMAL`, como el planificador): **volumen total** en m³ (`total_volume` del plan = volumen de las cajas + mobiliario; **no** la suma de los objetos, porque es el volumen de carga que cotizan las empresas), **cantidades** de cajas por tamaño (`boxes_to_buy`, con el margen del plan), cajas frágiles y las **líneas de materiales** del plan por código.
- Si no hay inventario (volumen 0 o sin cajas) → `NO_INVENTORY` (409) con mensaje que lleva a analizar habitaciones.
- Con incertidumbre `u = volume_uncertainty_pct`: `V_min = V × (1 − u)`, `V_typ = V`, `V_max = V × (1 + u)`. La incertidumbre afecta al volumen de transporte, no a las cantidades de materiales, que son las del plan.

### 5.4 Convención de rangos
Cada importe se calcula tres veces con `min`, `typical` y `max` de los parámetros y el volumen correspondiente. Invariantes:
- **A y B:** para cada partida y para el total, `min ≤ typical ≤ max`.
- **C:** `min ≤ typical ≤ max` en los **totales** (el desglose de C muestra solo la columna típica).
- En los tres escenarios, el coste total **no decrece** al aumentar el volumen, las plantas sin ascensor o la distancia (para la distancia, el validador del tarifario lo garantiza exigiendo parámetros no decrecientes entre bandas, sección 9).

### 5.5 Ascensor y plantas
- Recargo por plantas **solo si no hay ascensor** en ese extremo y la planta es ≥ 1: `plantas_sin_ascensor = Σ floors` de los extremos sin ascensor.
- `unknown` en un extremo: el **mínimo** asume ascensor, el **máximo** asume sin ascensor y el **típico** usa la media de ambos recargos.

### 5.6 Escenarios
Cada escenario devuelve `total` (`min/typical/max`), `breakdown` (partidas), `assumptions` y `main_driver` (la partida que más pesa en el total típico).

**A. `company_full`** (empresa con embalaje y materiales incluidos)
```
base      = max(min_job[banda], fixed[banda] + per_m3[banda] × V)
packing   = packing_per_m3 × V
stairs    = plantas_sin_ascensor × stairs_per_floor_per_m3 × V
assembly  = needs_disassembly_assembly ? assembly_per_m3 × V : 0
total     = (base + packing + assembly) × zone_multiplier + stairs
```
No suma materiales: van dentro de `packing_per_m3` (la UI lo indica).

**B. `company_transport`** (empresa solo carga, transporte y descarga; el usuario aporta los materiales de embalaje)
```
total = (base + assembly) × zone_multiplier + stairs + materiales[packing_materials]
```
Supuesto visible: la empresa aporta la protección de los muebles (film, mantas, cantoneras).

**C. `diy`** (alquiler de furgoneta, combustible, materiales y, opcionalmente, ayudantes de pago)
Cada **serie** `s ∈ {min, typical, max}` usa sus propios parámetros del tarifario y su volumen `V_s`:
1. Para cada furgoneta `v`: `cargas = ceil(V_s / (capacidad_m3 × fill_factor))`.
2. Horas: `carga_descarga = 2 × V_s / (productivity_m3_per_person_hour × (1 + diy_helpers))`; `trayectos = 2 × cargas` (ida y vuelta por carga); `conduccion = trayectos × km_por_trayecto / avg_speed_kmh`; `horas_total = carga_descarga + conduccion`.
3. `dias = ceil(horas_total / hours_per_day)`.
4. `km_total = trayectos × km_por_trayecto`; `km_extra = max(0, km_total − dias × km_included_per_day)`.
5. `furgoneta = coste de alquiler de los días y km_extra × extra_km` (con el refinamiento de v1.2: mínimo entre `dias × daily_rate + km_extra × extra_km` y alquilar más días hasta cubrir los km); `combustible = km_total × consumption_l100 / 100 × fuel_price_l`; `ayudantes = diy_helpers_paid ? diy_helpers × max(helper_min_hours, horas_total) × helper_hourly_rate : 0`; `materiales = materiales[packing_materials] + materiales[furniture_protection]` (5.7).
6. `coste_serie(v) = furgoneta + combustible + ayudantes + materiales`.
7. **Elegibilidad:** la furgoneta `v` es elegible si `cargas(V_max) ≤ max_loads`. El conjunto de elegibles es el mismo para las tres series. Si no hay ninguna elegible → escenario `available: false` con `reason: DIY_NOT_REASONABLE`.
8. **Totales:** `total_s = min_{v elegible} coste_serie(v)`, calculado **por separado en cada serie**. Esto asegura `min ≤ typical ≤ max` y que cada serie sea monótona con el volumen aunque la furgoneta óptima cambie.
9. **Desglose (solo columna típica):** el de la furgoneta elegida por el caso típico (menor `coste_typical`; empate → menor capacidad), con su id en los supuestos. En C el desglose siempre suma el total típico y no lleva `min`/`max` por partida.
10. Supuestos visibles de C: no incluye peajes, multas ni seguros adicionales; **la furgoneta elegida puede cambiar según el caso; el desglose corresponde al caso típico**; las mantas y cantoneras se valoran a precio de compra de la unidad estándar.

### 5.7 Materiales (escenarios B y C)
Las **cantidades** son las del plan de cajas; el tarifario solo da **precios por unidad de referencia**. Cada material del plan se identifica por su código (cajas: `caja_pequena`, `caja_mediana`, `caja_grande`; el resto, el código `Material` del plan: `cinta_adhesiva`, `plastico_burbuja`, `papel_embalar`, `film_estirable`, `manta_proteccion`, `cantonera`, `rotulador`, `etiqueta`). El tarifario asocia a cada código un precio (`min/typical/max`), una unidad, un **producto de referencia** y una **categoría**:
```
materiales[categoría] = Σ cantidad_del_plan(código) × precio(código)    para los códigos de esa categoría con precio
```
- `packing_materials`: cajas, papel, cinta, burbuja (y rotulador/etiquetas si se valoraran). `furniture_protection`: film, mantas, cantoneras.
- Un código del plan **sin precio** en el tarifario no se ignora en silencio: aparece en `unpriced_materials` y en un supuesto visible («no incluye…»). Hoy se valoran 9 códigos; **rotulador y etiquetas no** (quedan como supuesto visible).
- Las mantas y cantoneras del plan (1 por mueble o electrodoméstico ≥ 0,5 m³; 4 por objeto frágil fuera de caja) se valoran a **precio de compra de la unidad estándar** (supuesto visible); una empresa o un alquiler pueden prestarlas.
- En A los materiales están incluidos en `packing`; en la UI se indica.

### 5.8 Redondeo y presentación
- Todo se calcula en **céntimos enteros** (D13).
- Totales de escenario: se muestran redondeados al **múltiplo de 10 € más cercano** (evita falsa precisión). Partidas del desglose: al euro. Si la suma de partidas redondeadas difiere del total redondeado, se muestra una nota ("las cifras están redondeadas").

### 5.9 Zona de precio (D9)
`zone_multiplier` se obtiene del tarifario por **provincia del municipio de origen** (la mudanza se presupuesta en la zona donde se contrata la carga); si la provincia no está definida, el multiplicador por defecto (1,0). Cada multiplicador tiene `min/typical/max`.

### 5.10 Actualidad del tarifario
- Se calcula la antigüedad del dato más antiguo usado. Si supera `TARIFF_MAX_AGE_DAYS` (por defecto 180) → `stale: true` y aviso `TARIFF_STALE` visible en la pantalla.
- La respuesta incluye `tariff_version` y el rango de fechas de recogida.

### 5.11 Avisos (`warnings`, códigos estables)
`TARIFF_STALE`, `DISTANCE_ESTIMATED` (no hay override), `ELEVATOR_UNKNOWN`, `MANY_TRIPS` (C con más de 3 cargas), `LOW_INVENTORY_CONFIDENCE` (el plan incluye objetos provisionales o estimados: `provisional_count > 0` o `ESTIMATED_ITEMS_INCLUDED`; **limitación conocida:** los objetos añadidos a mano no se distinguen en el plan), `ZONE_DEFAULT_APPLIED`, `TARIFF_SYNTHETIC` (tarifario de prueba, solo dev).

### 5.12 Aviso legal incorporado
Texto fijo en español: estimación **orientativa y no vinculante**; precios con IVA; basada en datos recogidos en una fecha; los precios reales dependen de cada empresa, temporada y condiciones de acceso.

## 6. Salida del cálculo *(forma orientativa)*

```json
{
  "tariff_version": 1,
  "tariff_collected_from": "2026-10-12", "tariff_collected_to": "2026-10-20", "stale": false,
  "context": {
    "volume_m3": {"min": 18.0, "typical": 20.0, "max": 22.0},
    "boxes": {"small": 10, "medium": 25, "large": 12, "fragile": 6, "paper_kg": 8.5},
    "distance": {"km_used": 412, "source": "estimated", "band": "b800"},
    "price_zone": "28"
  },
  "unpriced_materials": ["etiqueta", "rotulador"],
  "scenarios": [
    {"id": "company_full", "available": true,
     "total": {"min": 0, "typical": 0, "max": 0},
     "breakdown": [{"key": "base", "label": "Transporte y mano de obra", "min": 0, "typical": 0, "max": 0}],
     "assumptions": [{"key": "insurance", "text": "…"}],
     "main_driver": "base"}
  ],
  "warnings": ["DISTANCE_ESTIMATED"],
  "disclaimer": "…"
}
```
Importes en céntimos en la API; el frontend los formatea (es-ES, euros). En `company_*` cada partida lleva `min/typical/max`; en `diy` el desglose lleva solo `typical` (`min` y `max` a `null`). `unpriced_materials` lista los códigos del plan sin precio en el tarifario.

## 7. API *(rutas orientativas; seguir la convención de 09)*

| Método y ruta | Descripción | Respuestas |
|---------------|-------------|------------|
| `PUT /moves/{id}/budget/inputs` | Crea o actualiza las entradas | 200/201, 401, 404, 422 |
| `GET /moves/{id}/budget/inputs` | Lee las entradas | 200, 404 `BUDGET_INPUTS_NOT_FOUND` |
| `DELETE /moves/{id}/budget/inputs` | Borra las entradas | 204, 404 |
| `GET /moves/{id}/budget` | Calcula y devuelve el presupuesto | 200, 404 `BUDGET_INPUTS_NOT_FOUND`, 409 `NO_INVENTORY`, 422 `ESTIMATE_NOT_SUPPORTED`, 429 |
| `GET /geo/municipalities?q=&limit=` | Autocompletado de municipios (autenticado) | 200, 401, 422, 429 |

- Mudanza ajena o inexistente → **404 uniforme**.
- Códigos HTTP y formato de error alineados con la convención de 03b/09.
- `q`: 2–60 caracteres tras normalizar; `limit` 1–10.

## 8. Catálogo de municipios

- Fichero estático versionado (p. ej. `data/geo/municipalities.v1.json`) generado de forma **reproducible** por un script de desarrollo (`scripts/build_municipality_catalog.py` *orientativo*) a partir del **Nomenclátor Geográfico de Municipios y Entidades de Población** del CNIG/IGN, que publica el centroide de cada municipio con su código INE.
- Campos: `ine_code` (5 dígitos), `name`, `name_variants[]` (denominaciones cooficiales), `province_code` (2), `province_name`, `autonomous_community`, `lat`, `lon`, `population` (para ordenar sugerencias). Orden de magnitud: unos 8 100 municipios.
- **Licencia y atribución:** antes de commitear el fichero generado, el implementador **verifica las condiciones de uso de la descarga** y las cumple (atribución a IGN/CNIG en el README y en la UI). Si las condiciones no permiten redistribuirlo en el repositorio, se commitea solo el script y las instrucciones de generación, y el fichero se produce en el build.
- Validación al arrancar (fail-fast) y en CI: códigos únicos de 5 dígitos, `province_code` = primeros 2 dígitos del código, latitud y longitud dentro de los límites de España (incluidas Canarias), nombres no vacíos.
- Índice **en memoria** al arrancar; búsqueda normalizada (NFKD, minúsculas, sin diacríticos) sobre `name` y `name_variants`; orden: coincidencia por prefijo primero, luego por población descendente, luego alfabético (estable). Sin SQL y sin servicios externos.

## 9. Tarifario

- Fichero JSON versionado (p. ej. `data/budget/tariff.v1.json`), formato del Anexo A, **cargado y validado al arrancar** (fail-fast) y en CI.
- Cada parámetro de precio tiene `min ≤ typical ≤ max`, unidad, `source_ids[]` y marca `assumption` (true si no procede de una fuente medida). Las fuentes tienen `id`, tipo genérico, `collected_at` y nota; **sin nombres de empresas**.
- La **plantilla de recogida de datos** (documento aparte) indica qué precios recoger y cómo calibrar.
- Cambiar precios = nuevo `tariff_version`. Los tests usan un **tarifario ficticio** propio (nunca los precios reales).
- Reglas de validación: campos obligatorios presentes, importes ≥ 0 (hasta 4 decimales), `typical` entre `min` y `max`, bandas contiguas y crecientes, `source_ids` existentes, fechas válidas y no futuras, furgonetas con capacidad > 0, `fill_factor` en (0, 1], `volume_uncertainty_pct` en [0, 50], cada material con categoría válida, unidad y producto de referencia.
- **Monotonía con la distancia:** `min_job`, `fixed` y `per_m3` **no decrecen entre bandas**, en `min`, `typical` y `max`; `local_km_default ≤ local_max_km`.
- **Datos sintéticos:** `"synthetic": true` deja el presupuesto no disponible en pro (la app arranca); un tarifario o catálogo **inválido** impide el arranque.

## 10. Diseño por capas

**domain** (Python puro):
- Value objects: `Money` (céntimos), `PriceRange` (min/typical/max), `Municipality`, `BudgetInputs`, `PlanSummary`, `DistanceBand`, `Tariff` y sus parámetros, `Scenario`, `BudgetResult`.
- Servicios puros: `haversine_km`, `estimate_road_km`, `distance_band`, `plan_costs` (materiales), `company_scenario`, `diy_scenario`, `compute_budget`, `main_driver`, `rounding`.
- Errores: `EstimateNotSupportedError`, `NoInventoryError`, `UnknownMunicipalityError`, `InvalidBudgetInputsError`.

**application**:
- Casos de uso: `UpsertBudgetInputs`, `GetBudgetInputs`, `DeleteBudgetInputs`, `ComputeBudget`, `SearchMunicipalities`.
- Puertos: `BudgetInputsRepository` (escritura), **`BudgetInputsReader`** (solo lectura, filtrado por `user_id`; será el que use la herramienta del asistente), `TariffProvider`, `MunicipalityCatalog`, `PlanSummaryProvider` (adapta el caso de uso del plan de cajas a `PlanSummary`), `Clock`.
- La propiedad de la mudanza se verifica **en el caso de uso**.

**infrastructure**:
- `JsonTariffProvider` y `JsonMunicipalityCatalog` (validación al arrancar, índice en memoria).
- Repositorio SQL y **migración** (tabla de entradas por mudanza con índice por `user_id` y mudanza; borrado en cascada con la mudanza/cuenta).
- Adaptador concreto de `PlanSummaryProvider`.

**interfaces/api**: routers, esquemas Pydantic, mapeo de errores, dependencias de auth y rate limit; **composition root** como único sitio de cableado.

## 11. Frontend y accesibilidad (WCAG AA)

- **Pantalla "Presupuesto"** con formulario por secciones: ubicación (municipios), accesos (plantas y ascensor), servicios (desmontaje/montaje, ayudantes) y distancia (con corrección manual).
- **Autocompletado de municipios** con el patrón ARIA *combobox* + *listbox* (navegación con flechas, `Esc`, `aria-activedescendant`, anuncio del nº de resultados con `aria-live="polite"`), utilizable con teclado y en móvil.
- Resultado: **tabla comparativa** de los tres escenarios (rango y total típico), con `caption`, cabeceras con `scope` y valores en texto (no solo gráfico ni color); desglose desplegable por escenario; lista de **supuestos**; "lo que más influye" en cada escenario; aviso de tarifario antiguo; aviso legal; fecha de los datos.
- El resultado se **anuncia** al calcular (`aria-live`) y los estados de carga, vacío (sin inventario → enlace a analizar habitaciones), no soportado (mensaje accionable) y error son accesibles.
- Muestra de dónde sale el volumen ("X m³ a partir de tus N habitaciones") con enlace para revisarlo (06).
- Importes con formato `es-ES`; objetivos táctiles ≥ 44 px; contraste AA; foco visible; `prefers-reduced-motion`.
- **Ayudas de campo** de cada campo del formulario en el catálogo de 07a (D del patrón de 09/10); sin tocar el agente.
- **Planificador (09):** `pedir-presupuestos-empresas` y `reservar-furgoneta` pasan a `app_link: budget`; `comprar-material-embalaje` **conserva `box_estimate`**. `AppLink` es un enum cerrado: se añade `budget` (cambio aditivo), `catalog_version` pasa a 2, el frontend sustituye el enlace fijo por un mapa `app_link → ruta` y **ignora un `app_link` desconocido** (sin enlace, sin fallo). Se verifica que la reconciliación actualiza `app_link` en las tareas `pending` y no toca las `done` ni las `skipped`.
- En C, la pantalla muestra el aviso «la furgoneta elegida puede cambiar según el caso; el desglose corresponde al caso típico», y la lista de materiales no incluidos (`unpriced_materials`).
- Atribución a IGN/CNIG visible en la pantalla o en el pie.

## 12. Seguridad y privacidad (OWASP Top 10)

| Riesgo | Aplicación | Mitigación |
|--------|-----------|------------|
| **A01 Access Control / IDOR** | Entradas y presupuesto por mudanza | `user_id` de la sesión; verificación en el caso de uso; 404 uniforme; test con dos usuarios |
| **A03 Injection** | Búsqueda de municipios y campos numéricos | Código INE validado contra el catálogo; búsqueda en memoria (sin SQL); longitud y rangos estrictos; normalización y saneado de `q` |
| **A04 Consumo de recursos** | Cálculo bajo demanda que lee el plan; autocompletado frecuente | Rate limit en cálculo y búsqueda, límites de `limit`/`q`, tope `max_loads`, sin bucles dependientes de entrada sin acotar |
| **A05 / A08 Integridad de datos** | Tarifario y catálogo | Validación fail-fast al arrancar y en CI, versión, sin carga remota ni `eval`, fuentes obligatorias |
| **A09 Logging** | Entradas del usuario | Logs solo con ids, escenarios, `tariff_version` y duración; **nunca** municipios, plantas ni importes asociados a un usuario |
| **Privacidad / RGPD** | El municipio de origen/destino es un dato personal de la mudanza | Datos mínimos (sin direcciones); sin enviar a servicios externos (sin geocodificación); borrado con la mudanza/cuenta y por `DELETE`; no se envía al LLM |
| **Consumo / consumidores** | La estimación podría entenderse como oferta | Aviso de "orientativa y no vinculante" visible, fecha de datos y supuestos; sin nombres de empresas |
| **Propiedad intelectual** | Datos de terceros | Presupuestos reales solo como agregados anónimos (D12); atribución a IGN/CNIG; verificar condiciones de uso |
| **A06 Componentes** | Dependencias | Sin librerías geográficas nuevas (haversine propio); `pip-audit` en CI |

## 13. Casos límite (con test)

1. Mismo municipio de origen y destino → banda `local`, km por trayecto `local_km_default` en C.
2. Municipios contiguos con distancia estimada ≤ `local_max_km` → banda `local`.
3. Distancias justo en el límite de cada banda (`max_km`, `max_km + 1`) y distancia 0.
4. Origen o destino en provincias 07/35/38/51/52 con municipios distintos → `ESTIMATE_NOT_SUPPORTED`; mismo municipio insular → se estima local.
5. Código de municipio inexistente, mal formado o vacío → error de validación.
6. `distance_km_override` fuera de rango (0, 3001, negativo, no entero) → validación; válido → `source: override`.
7. Sin inventario (volumen 0, sin cajas) → `NO_INVENTORY`.
8. Volumen muy pequeño → rige `min_job`; volumen muy grande → escenario C `DIY_NOT_REASONABLE` sin excepción.
9. Plantas 0, 1 y 30 con y sin ascensor; `unknown` en un extremo y en ambos (mínimo con ascensor, máximo sin ascensor, típico medio).
10. Ascensor `yes` con planta alta → sin recargo de plantas.
11. `needs_disassembly_assembly` verdadero/falso en A y B (en C no aplica).
12. `diy_helpers` 0 y 6; `diy_helpers_paid` con horas por debajo de `helper_min_hours`.
13. Selección de furgoneta: caso en el que una furgoneta pequeña con 2 cargas sale más cara que una grande con 1; empate → menor capacidad.
14. Invariantes: `min ≤ typical ≤ max` en cada partida y total; más volumen/plantas/distancia nunca baja el precio (tests de propiedades).
15. Determinismo: el mismo input y tarifario dan exactamente el mismo resultado.
16. Redondeo: totales al múltiplo de 10 €; suma de partidas vs total con nota de redondeo; sin errores de coma flotante (aritmética en céntimos).
17. Tarifario con parámetros inválidos (min > typical, fuente inexistente, banda no contigua, fecha futura, importes negativos) → la aplicación no arranca.
18. Tarifario antiguo (`collected_at` más antiguo que `TARIFF_MAX_AGE_DAYS`) → `stale:true` y aviso (con `Clock` falso).
19. Provincia sin multiplicador → defecto 1,0 y aviso `ZONE_DEFAULT_APPLIED`.
20. Búsqueda de municipios: acentos, mayúsculas, nombres cooficiales ("A Coruña" / "La Coruña"), `q` de 1 y 61 caracteres, caracteres especiales, `limit` fuera de rango, orden por prefijo y población.
21. Catálogo inválido (códigos duplicados, coordenadas fuera de España) → fallo de arranque y de CI.
22. Mudanza ajena → 404 uniforme; entradas inexistentes → `BUDGET_INPUTS_NOT_FOUND`.
23. Logs: ni municipios ni plantas ni importes por usuario (test que captura logs).
24. Cambiar el inventario (06) cambia el resultado en la siguiente petición (el presupuesto no está cacheado).
25. Materiales: código del plan sin precio → `unpriced_materials` y supuesto visible; B solo `packing_materials`; C ambas categorías; A ninguna.
26. Tarifario con parámetros que decrecen entre bandas o `local_km_default > local_max_km` → la aplicación no arranca.
27. C: volumen en el que cambia la furgoneta óptima → las tres series siguen siendo monótonas con el volumen y `min ≤ typical ≤ max` en los totales.
28. Datos sintéticos en pro → no arranca; en dev → aviso `TARIFF_SYNTHETIC`.
29. Tarifario ausente → `503 BUDGET_UNAVAILABLE`, la aplicación arranca.

## 14. Criterios de aceptación

- **AC-01** `PUT`/`GET`/`DELETE` de entradas funcionan, validan según la sección 4 y están aisladas por usuario (404 uniforme).
- **AC-02** El buscador de municipios es insensible a acentos y mayúsculas, incluye denominaciones cooficiales, ordena de forma estable y respeta límites.
- **AC-03** La distancia se estima sin APIs externas ni direcciones; el usuario puede corregirla y la fuente (`estimated`/`override`) se indica.
- **AC-04** El presupuesto devuelve los tres escenarios con `min/typical/max`, desglose, supuestos y `main_driver`, coherentes con las fórmulas de 5.6 y 5.7 (verificado con el tarifario ficticio y el ejemplo del Anexo C).
- **AC-05** Se cumplen las invariantes de 5.4 en tests de propiedades: orden de rangos por partida y total en A y B, y en los totales de C; monotonía con volumen, plantas y distancia, incluido un caso donde cambia la furgoneta óptima en C.
- **AC-06** Mudanzas fuera de la península (D7) y municipios inválidos devuelven error controlado y accionable.
- **AC-07** Sin inventario se devuelve `NO_INVENTORY`; con inventario, el volumen y las cajas proceden del plan existente **sin recalcularlo**.
- **AC-08** La aritmética es en céntimos; el redondeo de presentación cumple 5.8.
- **AC-09** El tarifario y el catálogo se validan al arrancar y en CI; un dato inválido impide el arranque.
- **AC-10** Se muestran `tariff_version`, fechas de los datos y el aviso de tarifario antiguo cuando procede.
- **AC-11** Ningún importe real aparece en el código ni en los tests; los tests usan un tarifario ficticio.
- **AC-12** La pantalla es accesible: combobox con teclado y ARIA, tabla con `caption` y `scope`, resultado anunciado, sin depender del color, contraste AA, textos en español.
- **AC-13** El aviso legal ("orientativa y no vinculante", con IVA, fecha de datos) y la atribución a IGN/CNIG son visibles.
- **AC-14** Las ayudas de campo del presupuesto están en el catálogo de 07a y su validación sigue en verde; el agente, los puertos y las herramientas de 07a/07b/07c no se modifican.
- **AC-15** `pedir-presupuestos-empresas` y `reservar-furgoneta` enlazan al presupuesto (`app_link: budget`), `comprar-material-embalaje` conserva `box_estimate`, un `app_link` desconocido no rompe el frontend y la reconciliación de 09 actualiza las tareas pendientes sin tocar las hechas ni las omitidas.
- **AC-16** Existe `BudgetInputsReader` de solo lectura filtrado por `user_id`, listo para la herramienta del asistente.
- **AC-17** Los logs no contienen municipios, plantas ni importes asociados a un usuario; ningún dato sale a servicios externos.
- **AC-18** Calibración documentada: el tarifario real procede de datos recogidos con la plantilla, y al menos el **70 %** de los presupuestos reales de contraste caen dentro del rango `[min, max]` del escenario correspondiente (o se documenta por qué no y qué se ajustó). La muestra es pequeña y se declara como tal.
- **AC-19** Cobertura ≥ 80 % en domain/application de la feature; lint, tests y CI en verde; sin llamadas externas en tests.

## 15. Plan de tests (junto al código)

- **Unitarios (domain):** haversine con pares de ciudades conocidos (tolerancia declarada), bandas, `company_scenario`, `diy_scenario` (con selección de furgoneta), materiales, rangos con incertidumbre, ascensor `unknown`, redondeo en céntimos, `main_driver`; **tests de propiedades** (monotonía, orden de rangos, determinismo) y el **ejemplo del Anexo C**.
- **Unitarios (application):** casos de uso con repositorios, plan, tarifario y catálogo falsos y `Clock` falso (propiedad por `user_id`, `NO_INVENTORY`, `ESTIMATE_NOT_SUPPORTED`, obsolescencia).
- **Integración (infrastructure/API):** repositorio SQL (restricciones, filtro por usuario, borrado en cascada), carga y validación del tarifario y del catálogo reales del repo, endpoints y códigos, aislamiento entre dos usuarios, rate limit, presupuesto frente al inventario cambiado.
- **Seguridad:** entradas fuera de rango, `q` maliciosa, IDOR, logs sin datos de usuario.
- **Arquitectura:** `domain`/`application` sin imports de FastAPI/SQLAlchemy; `BudgetInputsReader` sin métodos de escritura.
- **Frontend:** combobox (teclado, anuncios), formulario y errores, tabla de resultados, estados (sin inventario, no soportado, tarifario antiguo), formateo `es-ES`.
- **Manual:** calibración con presupuestos reales (sección 14, AC-18) y revisión de la pantalla en móvil.

## 16. Plan de commits (rama `feat/budget-estimate`)

1. Spec cerrada con mapeo (sección 17).
2. Script y catálogo de municipios + validación + atribución. **Hasta confirmar la licencia del NGMEP no se commitea ningún dato real**: el script lee un fichero plano (CSV) y el repositorio lleva un catálogo **sintético** (`"synthetic": true`).
3. domain: modelos, haversine, bandas, escenarios, materiales, rangos, redondeo + tests (incluye propiedades y Anexo C).
4. Tarifario: formato, `JsonTariffProvider` con validación, tarifario **ficticio** de tests y **plantilla** vacía del tarifario real.
5. application: casos de uso y puertos (`BudgetInputsReader`, `PlanSummaryProvider`, `Clock`) + tests con fakes.
6. infrastructure: migración, repositorio, adaptador del plan, índice de municipios + tests de integración.
7. interfaces/api: endpoints, errores, rate limit + tests de integración (dos usuarios).
8. frontend: formulario, combobox, tabla de resultados, estados y accesibilidad + tests.
9. Ayudas de campo (07a) y `app_link: budget` en dos tareas de 09 (con `catalog_version` 2) + tests.
10. Docs: README (atribución, tarifario, cómo recalibrar), `docs/pruebas-manuales.md`, `docs/calibracion-presupuesto.md`.
11. **Tarifario real y calibración (con el usuario)** a partir de la plantilla; validación con presupuestos de contraste.

## 17. Mapeo al código existente (completado en la Fase 0)

| Concepto de la spec | Nombre real en el repo | Notas / divergencias |
|---------------------|------------------------|----------------------|
| Caso de uso del plan de cajas y de volumen (`PlanSummary`) | `application/build_packing_plan.BuildPackingPlan.execute(owner_id, move_id, room_id, content_level)` → `DetailedPlan` (`domain/plan_calculator.py`): `total_volume`, `boxes_to_buy` por `BoxSize` (con el margen de seguridad), `fragile_boxes`, `materials` (`MaterialLine` por código `Material`), `provisional_count`, `warnings` | **Sí calcula materiales** (cinta, rotulador, etiquetas, burbuja, papel, film, mantas, cantoneras): D10 y 5.7 los leen, no los recalculan. Adaptador: `PackingPlanFactsProvider` (09) es el modelo a seguir |
| Entidad mudanza, `resolve_move` y convención de rutas de 09 | `Move` y `MoveReader.get(owner_id, move_id)`; rutas `/api/v1/moves/{move_id:uuid}/…`; `ResourceNotFoundError` → 404 uniforme | `resolve_move` es del asistente (07); 09 usa `MoveReader`. Se sigue el patrón de 09 |
| ¿Indicador de objetos a mano o no catalogados (06)? | El plan expone `provisional_count`, `is_estimated` y `ESTIMATED_ITEMS_INCLUDED`; `RoomItem.source` (manual/IA) **no llega al plan** | `LOW_INVENTORY_CONFIDENCE` usa lo que expone el plan; los objetos a mano son limitación conocida |
| Rate limiting, auth y errores | `HitLimiter` por usuario (`app.state.*_limiter`), dependencias `enforce_*_limit`; `{"error":{"code","message"}}`; handlers en `errors.py` | Ajustes nuevos: `rate_limit_budget`, `rate_limit_municipalities` |
| Migraciones | Alembic (`infrastructure/persistence/migrations/versions/`), última `0007`; `planners` es la plantilla (FK compuesta `(move_id, owner_id)` con `ON DELETE CASCADE`, índice por `owner_id`, RLS sin políticas) | Nueva `0008_budget_inputs` |
| Settings, `Clock` y composition root | `infrastructure/config/settings.py`, `Clock` en `application/ports.py`, `interfaces/api/composition.py` y `main.py` | Cada ajuste: `.env.example`, README, compose y `tests/conftest.py` |
| Catálogo de ayudas de campo (07a) | `data/field_help.json` (1.2.0); ruta nueva `/moves/[id]/budget`; ids regenerados con `scripts/gen-field-help.mjs`; `frontend/src/lib/assistant/route.ts` conoce las rutas | Test de `known_routes` y de sincronía con el frontend |
| Lista cerrada de `app_link` (09) | `AppLink(StrEnum)` en `domain/planner.py` (`box_labels`, `box_estimate`); catálogo `data/planner/task_catalog.v1.json` (`catalog_version: 1`); enlace fijo a `/packing` en `features/planner/planner-item-row.tsx` | **Contrato de 09 tocado (aditivo), aprobado:** `budget`, `catalog_version` 2, mapa `app_link → ruta`, `schema.d.ts` regenerado |
| Frontend | `app/(private)/moves/[id]/…`, `features/*`, `lib/*`, Vitest + Testing Library + MSW + axe | Nueva `app/(private)/moves/[id]/budget/page.tsx` |
| ¿Datos de provincias o geográficos? | Ninguno (solo `change_municipality` del perfil de 09) | |
| Condiciones de uso del NGMEP del CNIG/IGN | La ficha de datos.gob.es enlaza `Condiciones_licenciaUso_IGN.pdf` (CC BY 4.0, Orden FOM/2807/2015, atribución visible; obras derivadas con «Obra derivada de…»); fichero en formato MDB (2017). **No se pudo descargar** desde el entorno de desarrollo | **Parada acordada:** no se commitea ningún dato real hasta que el autor confirme la licencia. Mientras tanto, script sobre un fichero plano y catálogo sintético |

## Anexo A — Formato del tarifario (v1.1)

```json
{
  "tariff_version": 1,
  "synthetic": false,
  "currency": "EUR",
  "prices_include_vat": true,
  "sources": [
    {"id": "S1", "kind": "tiendas_embalaje", "collected_at": "YYYY-MM-DD", "note": "mediana de N tiendas"},
    {"id": "S2", "kind": "presupuestos_empresas", "collected_at": "YYYY-MM-DD", "note": "N presupuestos reales, agregados"},
    {"id": "S3", "kind": "alquiler_furgonetas", "collected_at": "YYYY-MM-DD", "note": "tarifas publicadas"}
  ],
  "params": {
    "volume_uncertainty_pct": 10,
    "distance": {
      "road_factor": {"value": 1.25, "source_ids": ["S4"], "assumption": true},
      "local_max_km": 15,
      "bands": [
        {"id": "local", "max_km": 15}, {"id": "b50", "max_km": 50}, {"id": "b150", "max_km": 150},
        {"id": "b400", "max_km": 400}, {"id": "b800", "max_km": 800}, {"id": "b_over", "max_km": null}
      ]
    },
    "materials": {
      "caja_pequena":   {"category": "packing_materials", "unit": "ud", "reference_product": "Caja de cartón 40×30×30 cm (0,036 m³)", "min": 0, "typical": 0, "max": 0, "source_ids": ["S1"]},
      "caja_mediana":   {"category": "packing_materials", "unit": "ud", "reference_product": "Caja de cartón 50×35×35 cm (0,061 m³)", "min": 0, "typical": 0, "max": 0, "source_ids": ["S1"]},
      "caja_grande":    {"category": "packing_materials", "unit": "ud", "reference_product": "Caja de cartón 60×40×40 cm (0,096 m³)", "min": 0, "typical": 0, "max": 0, "source_ids": ["S1"]},
      "papel_embalar":  {"category": "packing_materials", "unit": "kg", "reference_product": "Papel de embalar, por kg", "min": 0, "typical": 0, "max": 0, "source_ids": ["S1"]},
      "cinta_adhesiva": {"category": "packing_materials", "unit": "rollo", "reference_product": "Rollo de cinta de embalar", "min": 0, "typical": 0, "max": 0, "source_ids": ["S1"]},
      "plastico_burbuja": {"category": "packing_materials", "unit": "rollo", "reference_product": "Rollo de plástico de burbuja de 1 × 10 m", "min": 0, "typical": 0, "max": 0, "source_ids": ["S1"]},
      "film_estirable": {"category": "furniture_protection", "unit": "rollo", "reference_product": "Rollo de film estirable", "min": 0, "typical": 0, "max": 0, "source_ids": ["S1"]},
      "manta_proteccion": {"category": "furniture_protection", "unit": "ud", "reference_product": "Manta de protección para mudanzas (compra)", "min": 0, "typical": 0, "max": 0, "source_ids": ["S1"]},
      "cantonera":      {"category": "furniture_protection", "unit": "ud", "reference_product": "Cantonera de protección (pieza de esquina)", "min": 0, "typical": 0, "max": 0, "source_ids": ["S1"]}
    },
    "company": {
      "per_band": {
        "local":  {"min_job": {"min": 0, "typical": 0, "max": 0}, "fixed": {"min": 0, "typical": 0, "max": 0}, "per_m3": {"min": 0, "typical": 0, "max": 0}},
        "b50": {}, "b150": {}, "b400": {}, "b800": {}, "b_over": {}
      },
      "packing_per_m3": {}, "assembly_per_m3": {}, "stairs_per_floor_per_m3": {}
    },
    "diy": {
      "vans": [{"id": "van_small", "capacity_m3": 0, "daily_rate": {}, "km_included_per_day": 0, "extra_km": {}}],
      "fill_factor": {"value": 0.75, "assumption": true},
      "productivity_m3_per_person_hour": {"value": 0, "assumption": true},
      "hours_per_day": {"value": 8, "assumption": true},
      "avg_speed_kmh": {"value": 0, "assumption": true},
      "local_km_default": {"value": 15, "assumption": true},
      "fuel_price_l": {}, "consumption_l100": {}, "helper_hourly_rate": {},
      "helper_min_hours": {"value": 4, "assumption": true},
      "max_loads": {"value": 5, "assumption": true}
    },
    "zones": {"default": {"min": 1, "typical": 1, "max": 1}, "by_province": {"28": {"min": 1, "typical": 1, "max": 1}}}
  }
}
```
Los valores `0` y `{}` son **marcadores de plantilla**; los importes reales los aporta el usuario con la plantilla de recogida de datos (`docs/plantilla-tarifario.md`) y **no** se escriben en tests. Cambios de v1.1: desaparecen `boxes_per_tape_roll` y `bubble_m_per_fragile_box`; cada material lleva `category`, `unit` y `reference_product`; `synthetic`. `rotulador` y `etiqueta` no se valoran (no aparecen).

## Anexo B — Reglas de validación del catálogo de municipios y del tarifario
Ver secciones 8 y 9. Ambos se validan al arrancar y en CI.

## Anexo C — Ejemplo resuelto (tarifario ficticio, solo para tests)

Tarifario ficticio con `min = typical = max` para simplificar: banda `b150`: `min_job = 300 €`, `fixed = 100 €`, `per_m3 = 20 €`; `packing_per_m3 = 12 €`; `assembly_per_m3 = 8 €`; `stairs_per_floor_per_m3 = 1,5 €`; multiplicador de zona 1,0; `volume_uncertainty_pct = 0`.
Entradas: V = 20 m³, banda `b150`, origen planta 3 **sin ascensor**, destino con ascensor, `needs_disassembly_assembly = true`.

```
base     = max(300, 100 + 20×20) = max(300, 500) = 500
packing  = 12 × 20 = 240
stairs   = 3 × 1,5 × 20 = 90
assembly = 8 × 20 = 160
A total  = (500 + 240 + 160) × 1,0 + 90 = 990 €
B total  = (500 + 160) × 1,0 + 90 + materiales[packing_materials] = 750 € + materiales
```
Un volumen de 5 m³ en la misma banda daría `base = max(300, 100 + 100) = 300` (rige el mínimo).
