# Calibración del presupuesto orientativo (spec 11, AC-18)

**Objetivo:** que el tarifario real salga de datos recogidos con `docs/plantilla-tarifario.md` y que **al menos
el 70 %** de los presupuestos reales de contraste caigan dentro del rango `[min, max]` del escenario
correspondiente (o se documente por qué no y qué se ajustó). **La muestra es pequeña y se declara como tal.**

> **Estado: plantilla por rellenar.** Hasta que el autor aporte el tarifario real y los presupuestos de contraste
> (paso 11 de la spec), el repositorio solo contiene un tarifario FICTICIO de tests y un catálogo de municipios
> SINTÉTICO. Con datos sintéticos el script avisa de que el resultado **no es una calibración**.

## Procedimiento

1. Recoge precios con `docs/plantilla-tarifario.md` y escribe `data/budget/tariff.v1.json`.
2. Verifícalo: `python scripts/validate_tariff.py data/budget/tariff.v1.json`.
3. Genera el catálogo real de municipios con `scripts/build_municipality_catalog.py` (solo con la licencia del
   CNIG/IGN confirmada) y prepara el CSV de contraste (anónimo, **no se versiona**).
4. Contrasta: `python scripts/calibrate_budget.py contraste.csv` (sale con código 1 si no llega al 70 %).
5. Si falla, ajusta **datos, no fórmulas**: `road_factor`, rangos `min/max`, multiplicadores de zona o
   `volume_uncertainty_pct`, sube `tariff_version` y repite. Anota cada ajuste y su motivo abajo.

## Resultados

- Fecha de la calibración: ______ · `tariff_version`: ______ · Tamaño de la muestra: ______ (pequeña)
- Fuentes: tiendas de embalaje (N = ___), presupuestos de empresas (N = ___), tarifas de alquiler (N = ___)

| Id | Escenario | Real (€) | Mínimo | Típico | Máximo | ¿Dentro? |
|---|---|---|---|---|---|---|
| | | | | | | |

- **Aciertos:** ___ de ___ (___ %) · Umbral: 70 %
- **Ajustes realizados y por qué:** ______
- **Sesgos observados** (¿el típico queda sistemáticamente por encima o por debajo?): ______
- **Limitaciones:** muestra pequeña; no se cubren islas, Ceuta, Melilla ni el extranjero; el escenario «por tu
  cuenta» no se contrasta con presupuestos de empresas; las mantas y cantoneras se valoran a precio de compra.
