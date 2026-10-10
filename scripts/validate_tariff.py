#!/usr/bin/env python3
"""Verifica un tarifario del presupuesto con las MISMAS reglas que usa la aplicación (spec 11 §9).

    python scripts/validate_tariff.py data/budget/tariff.v1.json [--today AAAA-MM-DD]

Sale con código 0 si es válido y 1 si no, nombrando el parámetro. Imprime un resumen sin importes
asociados a ningún usuario. No hace ninguna llamada de red. Úsalo antes de colocar el fichero real
en `data/budget/tariff.v1.json` (paso 11) y en cada cambio de precios (nuevo `tariff_version`).
"""

import argparse
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from moveeasy.domain.budget_tariff import parse_tariff  # noqa: E402
from moveeasy.domain.exceptions import InvalidTariffError  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Valida un tarifario del presupuesto.")
    parser.add_argument("path", type=Path)
    parser.add_argument("--today", type=date.fromisoformat, default=None, help="por defecto, hoy")
    args = parser.parse_args(argv)
    today = args.today or date.today()
    try:
        raw = json.loads(args.path.read_text("utf-8"), parse_float=Decimal)
        tariff = parse_tariff(raw, today)
    except (OSError, ValueError) as error:
        message = str(error) if isinstance(error, InvalidTariffError) else type(error).__name__
        print(f"INVÁLIDO: {message}", file=sys.stderr)
        return 1
    age = (today - tariff.oldest_used()).days
    print(f"OK · tariff_version={tariff.version} · synthetic={tariff.synthetic}")
    print(f"fuentes: {len(tariff.sources)} · usadas: {len(tariff.used_source_ids)}")
    print(
        f"datos recogidos: {tariff.collected_from} a {tariff.collected_to} "
        f"(el más antiguo, hace {age} días)"
    )
    print(f"bandas: {', '.join(b.id for b in tariff.bands)} · furgonetas: {len(tariff.diy.vans)}")
    print(f"materiales valorados: {', '.join(sorted(tariff.materials))}")
    print(f"zonas con multiplicador: {', '.join(sorted(tariff.zones_by_province)) or 'ninguna'}")
    if tariff.synthetic:
        print("AVISO: marcado como synthetic: en pro el presupuesto quedará no disponible.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
