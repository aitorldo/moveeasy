#!/usr/bin/env python3
"""Calibración del presupuesto con presupuestos REALES de contraste (spec 11 AC-18). Dev.

    python scripts/calibrate_budget.py contraste.csv [--tariff data/budget/tariff.v1.json]
        [--catalog data/geo/municipalities.v1.json] [--min-hit-rate 0.7]

Cada fila del CSV es un presupuesto real de empresa, AGREGADO Y ANÓNIMO (sin nombre de empresa ni
dirección). Columnas: id, scenario (company_full | company_transport), volume_m3, origin,
destination (códigos INE de 5 dígitos), origin_floor, destination_floor, origin_elevator,
destination_elevator (yes|no|unknown), disassembly (0|1), price_eur (con IVA). Para
`company_transport` el importe real es el del transporte SIN materiales: se compara con el total
de la aplicación sin su línea de materiales.

Calcula con `compute_budget` (el mismo código que la aplicación) y comprueba si el importe real cae
dentro de `[min, max]` del escenario. Imprime una fila por contraste y la tasa de aciertos; sale
con código 1 si no llega al mínimo (por defecto el 70 %). La muestra es pequeña: declárala.
No hace ninguna llamada de red ni escribe el CSV en ningún sitio.
"""

import argparse
import csv
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from moveeasy.domain.budget import (  # noqa: E402
    BudgetInputs,
    Elevator,
    PlanSummary,
    ScenarioId,
    compute_budget,
)
from moveeasy.domain.budget_tariff import parse_tariff  # noqa: E402
from moveeasy.domain.geo import MunicipalityIndex, validate_municipality_catalog  # noqa: E402

COLUMNS = [
    "id", "scenario", "volume_m3", "origin", "destination", "origin_floor", "destination_floor",
    "origin_elevator", "destination_elevator", "disassembly", "price_eur",
]  # fmt: skip
SCENARIOS = (ScenarioId.COMPANY_FULL, ScenarioId.COMPANY_TRANSPORT)


def evaluate(
    rows: list[dict[str, str]], tariff, index: MunicipalityIndex, today: date
) -> list[dict]:
    """Una fila de resultado por contraste: rango calculado y si el importe real cae dentro."""
    results = []
    for row in rows:
        scenario = ScenarioId(row["scenario"])
        if scenario not in SCENARIOS:
            raise ValueError(f"{row['id']}: solo company_full o company_transport")
        inputs = BudgetInputs(
            origin_municipality=row["origin"],
            destination_municipality=row["destination"],
            origin_floor=int(row["origin_floor"]),
            destination_floor=int(row["destination_floor"]),
            origin_elevator=Elevator(row["origin_elevator"]),
            destination_elevator=Elevator(row["destination_elevator"]),
            needs_disassembly_assembly=row["disassembly"].strip() in ("1", "true", "sí", "si"),
        )
        plan = PlanSummary(Decimal(row["volume_m3"]), {}, 1, 0, 0, False)  # sin materiales
        result = compute_budget(
            inputs, plan, tariff, index.get(row["origin"]), index.get(row["destination"]),
            today, 10_000,
        )  # fmt: skip
        found = next(s for s in result.scenarios if s.id is scenario)
        if found.total is None:
            raise ValueError(f"{row['id']}: escenario no disponible")
        real = int((Decimal(row["price_eur"]) * 100).to_integral_value())
        low, typical, high = found.total.min, found.total.typical, found.total.max
        results.append(
            {"id": row["id"], "scenario": scenario.value, "real": real, "min": low,
             "typical": typical, "max": high, "hit": low <= real <= high}
        )  # fmt: skip
    return results


def hit_rate(results: list[dict]) -> float:
    return sum(1 for r in results if r["hit"]) / len(results) if results else 0.0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Contrasta el tarifario con presupuestos reales.")
    parser.add_argument("csv", type=Path)
    parser.add_argument("--tariff", type=Path, default=ROOT / "data" / "budget" / "tariff.v1.json")
    parser.add_argument(
        "--catalog", type=Path, default=ROOT / "data" / "geo" / "municipalities.v1.json"
    )
    parser.add_argument("--min-hit-rate", type=float, default=0.7)
    args = parser.parse_args(argv)
    today = date.today()
    tariff = parse_tariff(json.loads(args.tariff.read_text("utf-8"), parse_float=Decimal), today)
    catalog = validate_municipality_catalog(json.loads(args.catalog.read_text("utf-8")))
    with args.csv.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != COLUMNS:
            print(f"Cabecera esperada: {','.join(COLUMNS)}", file=sys.stderr)
            return 2
        rows = list(reader)
    results = evaluate(rows, tariff, MunicipalityIndex(catalog.municipalities), today)
    print(
        f"{'id':10} {'escenario':18} {'real':>9} {'mínimo':>9} {'típico':>9} {'máximo':>9} dentro"
    )
    for r in results:
        print(
            f"{r['id']:10} {r['scenario']:18} {r['real'] / 100:>9.0f} {r['min'] / 100:>9.0f} "
            f"{r['typical'] / 100:>9.0f} {r['max'] / 100:>9.0f} {'sí' if r['hit'] else 'NO'}"
        )
    rate = hit_rate(results)
    print(
        f"\nAciertos: {sum(r['hit'] for r in results)} de {len(results)} ({rate:.0%}). "
        "Muestra pequeña."
    )
    if tariff.synthetic or catalog.synthetic:
        print("AVISO: tarifario o catálogo sintéticos: este resultado NO es una calibración.")
    return 0 if rate >= args.min_hit_rate else 1


if __name__ == "__main__":
    raise SystemExit(main())
