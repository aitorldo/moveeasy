# Plantilla de recogida de datos del tarifario (spec 11, Anexo A)

Esta plantilla indica **qué precios recoger, cómo y en qué formato** para rellenar `data/budget/tariff.v1.json`
(el formato exacto, con marcadores, está en `data/budget/tariff.template.json`). **Ningún importe de este
repositorio es real**: el tarifario real lo aportas tú. No se inventa ni se estima ningún precio por ti.

## Reglas generales

- **Importes en euros con IVA incluido** (cliente particular), hasta 4 decimales.
- Cada precio lleva **tres valores**: `min`, `typical` y `max` (`min ≤ typical ≤ max`). Recomendación: percentil 25,
  mediana y percentil 75 de lo recogido (o mínimo, mediana y máximo si hay pocos datos). Anota cuántos datos hay.
- Cada precio cita **fuentes** (`source_ids`) con **fecha de recogida** (`collected_at`, no futura) y una nota
  genérica («mediana de 6 tiendas»). **Sin nombres de empresas**: solo valores agregados.
- Si un valor no sale de datos medidos, márcalo `"assumption": true` y explica el supuesto.
- Recoge todo en una **ventana corta** (idealmente la misma semana): la antigüedad del dato más antiguo es la
  que se avisa al usuario (`TARIFF_MAX_AGE_DAYS`, 180 días por defecto).
- Cambiar precios = nuevo `tariff_version`. Verifica el fichero con `python scripts/validate_tariff.py <fichero>`.

## 1. Materiales a valorar (lista definitiva)

Las **cantidades** las calcula el plan de cajas (spec 02/06); aquí solo el **precio por unidad de referencia**.
Cajas: dimensiones de `data/packing_rules.json`. El resto de productos de referencia **no están definidos en
`packing_rules.json`** (solo cuenta rollos, kg y unidades): las que aparecen como «propuesta» las confirmas o
corriges tú antes de recoger precios.

| Código | Categoría | Unidad | Producto de referencia | Origen de la definición |
|---|---|---|---|---|
| `caja_pequena` | `packing_materials` | ud | Caja de cartón 40×30×30 cm (0,036 m³) | `packing_rules.json` |
| `caja_mediana` | `packing_materials` | ud | Caja de cartón 50×35×35 cm (0,061 m³) | `packing_rules.json` |
| `caja_grande` | `packing_materials` | ud | Caja de cartón 60×40×40 cm (0,096 m³) | `packing_rules.json` |
| `papel_embalar` | `packing_materials` | kg | Papel de embalar (kraft o seda), precio por kg | spec 02 RN-17 (kg) |
| `cinta_adhesiva` | `packing_materials` | rollo | Rollo de cinta de embalar *(propuesta: 48 mm × 66 m)* | propuesta |
| `plastico_burbuja` | `packing_materials` | rollo | Rollo de plástico de burbuja de **1 × 10 m** | spec 02 RN-16 |
| `film_estirable` | `furniture_protection` | rollo | Rollo de film estirable *(propuesta: 50 cm × 150 m)* | propuesta |
| `manta_proteccion` | `furniture_protection` | ud | Manta de protección para mudanzas, **precio de compra** | propuesta |
| `cantonera` | `furniture_protection` | ud | Cantonera de protección (pieza de esquina) | propuesta |

**No se valoran:** `rotulador` y `etiqueta` (aparecen en el presupuesto como «no incluye…»). Si quisieras
valorarlos, el validador los admite como materiales opcionales.

**Mantas y cantoneras.** El plan cuenta 1 manta por mueble o electrodoméstico fuera de caja de ≥ 0,5 m³ y 4
cantoneras por objeto frágil fuera de caja. Se valoran a **precio de compra de la unidad estándar** (supuesto
visible). Si en tu zona lo normal es **alquilarlas o que las ponga la empresa**, dímelo: encaja peor con este
modelo y habría que valorarlo como alquiler.

## 2. Empresa de mudanzas (escenarios A y B)

Pide presupuestos reales a empresas para **mudanzas tipo** (describe cada una por su volumen, distancia, plantas y
si incluye embalaje). Para cada una de las **6 bandas de distancia** (`local` ≤ 15 km, `b50`, `b150`, `b400`,
`b800`, `b_over`) obtén, con `min/typical/max`:

| Parámetro | Unidad | Significado |
|---|---|---|
| `min_job` | € | Importe mínimo de un servicio en esa banda |
| `fixed` | € | Parte fija (desplazamiento, equipo) |
| `per_m3` | €/m³ | Precio por m³ de carga |

Y, comunes a todas las bandas: `packing_per_m3` (€/m³ de embalaje y materiales incluidos), `assembly_per_m3`
(€/m³ de desmontaje y montaje) y `stairs_per_floor_per_m3` (€ por planta sin ascensor y por m³).

**El validador exige que `min_job`, `fixed` y `per_m3` no decrezcan de una banda a la siguiente** (en `min`,
`typical` y `max`): así el presupuesto nunca baja al aumentar la distancia.

## 3. Por tu cuenta (escenario C)

- **Furgonetas de alquiler** (al menos una; recomendado 2 o 3 tamaños): `id`, `capacity_m3`, `daily_rate`
  (€/día), `km_included_per_day` y `extra_km` (€/km). Fuente: tarifas publicadas.
- `fuel_price_l` (€/l), `consumption_l100` (l/100 km), `helper_hourly_rate` (€/h).
- Supuestos a confirmar (llevan `assumption: true` en la plantilla): `fill_factor` (0,75),
  `productivity_m3_per_person_hour`, `hours_per_day` (8), `avg_speed_kmh`, `local_km_default` (15, no mayor que
  `local_max_km`), `helper_min_hours` (4) y `max_loads` (5).

## 4. Distancia y zonas

- `road_factor` (≥ 1; la plantilla trae 1,25 como supuesto): relación entre la distancia por carretera y la línea
  recta. Se calibra con tus contrastes.
- `zones.by_province`: multiplicador opcional por **provincia de origen** (código de 2 dígitos) con
  `min/typical/max`; sin entrada se usa `zones.default` y se avisa (`ZONE_DEFAULT_APPLIED`).

## 5. Presupuestos reales de contraste (AC-18)

Aporta una **muestra pequeña** (declárala como tal) de presupuestos reales de empresas, **agregados y anónimos**,
en un CSV con las columnas de `scripts/calibrate_budget.py`:

`id, scenario, volume_m3, origin, destination, origin_floor, destination_floor, origin_elevator,
destination_elevator, disassembly, price_eur`

- `scenario`: `company_full` (con embalaje) o `company_transport` (solo transporte; **sin materiales**).
- `origin`/`destination`: código INE de 5 dígitos del catálogo de municipios (el catálogo real depende de la
  confirmación de la licencia del CNIG/IGN).
- Sin nombre de empresa, sin direcciones y sin datos personales. El CSV **no se versiona**.

## 6. Qué entregar

1. Los precios con sus `min/typical/max`, fuentes y fechas, en el formato del Anexo A (o este documento rellenado).
2. Qué productos de referencia propuestos confirmas o cambias (cinta, film, manta, cantonera).
3. Los contrastes del apartado 5.
4. El catálogo de municipios real (fichero plano exportado del NGMEP, según la licencia confirmada).
