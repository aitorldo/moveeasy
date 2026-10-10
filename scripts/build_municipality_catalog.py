#!/usr/bin/env python3
"""Genera `data/geo/municipalities.v1.json` desde un FICHERO PLANO (spec 11 §8).

    python scripts/build_municipality_catalog.py entrada.csv [--out data/geo/municipalities.v1.json]
        [--source "texto del origen"] [--attribution "texto de atribución"] [--synthetic]

Entrada: CSV UTF-8 con las columnas `ine_code,name,name_variants,lat,lon,population`
(`name_variants` separadas por `|`: denominaciones cooficiales). La provincia y la comunidad
autónoma se derivan de los dos primeros dígitos del código INE. El CSV se obtiene exportando el
Nomenclátor del CNIG/IGN (distribuido en formato MDB; p. ej. con `mdb-export`) a ese formato.

El repositorio lleva `data/geo/municipalities.csv`: un FICHERO PLANO con una selección de municipios
del TFM (códigos INE y coordenadas aproximadas del núcleo principal; no es el Nomenclátor completo).
El catálogo completo del CNIG/IGN (Condiciones_licenciaUso_IGN.pdf, CC BY 4.0 con atribución) solo
se incluirá cuando se confirmen sus condiciones de uso: se generaría con este mismo script y su
`--attribution`. Con `--synthetic` el fichero se marca como datos de prueba: la aplicación los
rechaza en producción. El resultado se valida con las mismas reglas que usa la aplicación al
arrancar. Solo desarrollo; no hace ninguna llamada de red.
"""

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from moveeasy.domain.exceptions import InvalidMunicipalityCatalogError  # noqa: E402
from moveeasy.domain.geo import validate_municipality_catalog  # noqa: E402

PROVINCES = {
    "01": ("Araba/Álava", "País Vasco"), "02": ("Albacete", "Castilla-La Mancha"),
    "03": ("Alicante/Alacant", "Comunitat Valenciana"), "04": ("Almería", "Andalucía"),
    "05": ("Ávila", "Castilla y León"), "06": ("Badajoz", "Extremadura"),
    "07": ("Illes Balears", "Illes Balears"), "08": ("Barcelona", "Cataluña"),
    "09": ("Burgos", "Castilla y León"), "10": ("Cáceres", "Extremadura"),
    "11": ("Cádiz", "Andalucía"), "12": ("Castellón/Castelló", "Comunitat Valenciana"),
    "13": ("Ciudad Real", "Castilla-La Mancha"), "14": ("Córdoba", "Andalucía"),
    "15": ("A Coruña", "Galicia"), "16": ("Cuenca", "Castilla-La Mancha"),
    "17": ("Girona", "Cataluña"), "18": ("Granada", "Andalucía"),
    "19": ("Guadalajara", "Castilla-La Mancha"), "20": ("Gipuzkoa", "País Vasco"),
    "21": ("Huelva", "Andalucía"), "22": ("Huesca", "Aragón"), "23": ("Jaén", "Andalucía"),
    "24": ("León", "Castilla y León"), "25": ("Lleida", "Cataluña"), "26": ("La Rioja", "La Rioja"),
    "27": ("Lugo", "Galicia"), "28": ("Madrid", "Comunidad de Madrid"),
    "29": ("Málaga", "Andalucía"), "30": ("Murcia", "Región de Murcia"),
    "31": ("Navarra", "Comunidad Foral de Navarra"), "32": ("Ourense", "Galicia"),
    "33": ("Asturias", "Principado de Asturias"), "34": ("Palencia", "Castilla y León"),
    "35": ("Las Palmas", "Canarias"), "36": ("Pontevedra", "Galicia"),
    "37": ("Salamanca", "Castilla y León"), "38": ("Santa Cruz de Tenerife", "Canarias"),
    "39": ("Cantabria", "Cantabria"), "40": ("Segovia", "Castilla y León"),
    "41": ("Sevilla", "Andalucía"), "42": ("Soria", "Castilla y León"),
    "43": ("Tarragona", "Cataluña"), "44": ("Teruel", "Aragón"),
    "45": ("Toledo", "Castilla-La Mancha"), "46": ("Valencia/València", "Comunitat Valenciana"),
    "47": ("Valladolid", "Castilla y León"), "48": ("Bizkaia", "País Vasco"),
    "49": ("Zamora", "Castilla y León"), "50": ("Zaragoza", "Aragón"),
    "51": ("Ceuta", "Ceuta"), "52": ("Melilla", "Melilla"),
}  # fmt: skip
COLUMNS = ["ine_code", "name", "name_variants", "lat", "lon", "population"]


def read_rows(path: Path) -> list[dict[str, object]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != COLUMNS:
            raise SystemExit(f"Cabecera esperada: {','.join(COLUMNS)}")
        municipalities = []
        for line, row in enumerate(reader, start=2):
            code = (row["ine_code"] or "").strip()
            province = PROVINCES.get(code[:2])
            if province is None:
                raise SystemExit(f"Línea {line}: código INE {code!r} con provincia desconocida")
            try:
                lat, lon, population = float(row["lat"]), float(row["lon"]), int(row["population"])
            except ValueError:
                raise SystemExit(f"Línea {line}: lat, lon o population no numéricos") from None
            variants = [v.strip() for v in (row["name_variants"] or "").split("|") if v.strip()]
            municipalities.append(
                {
                    "ine_code": code,
                    "name": (row["name"] or "").strip(),
                    "name_variants": variants,
                    "province_code": code[:2],
                    "province_name": province[0],
                    "autonomous_community": province[1],
                    "lat": lat,
                    "lon": lon,
                    "population": population,
                }
            )
    return municipalities


def build(
    rows: list[dict[str, object]], source: str, attribution: str, synthetic: bool
) -> dict[str, object]:
    ordered = sorted(rows, key=lambda m: str(m["ine_code"]))
    return {
        "catalog_version": 1,
        "synthetic": synthetic,
        "source": source,
        "attribution": attribution,
        "municipalities": ordered,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Genera el catálogo de municipios desde un CSV.")
    parser.add_argument(
        "csv", type=Path, nargs="?", default=ROOT / "data" / "geo" / "municipalities.csv"
    )
    parser.add_argument(
        "--out", type=Path, default=ROOT / "data" / "geo" / "municipalities.v1.json"
    )
    parser.add_argument("--source", default="")
    parser.add_argument("--attribution", default="")
    parser.add_argument("--synthetic", action="store_true", help="marca los datos como de prueba")
    args = parser.parse_args(argv)
    source = args.source or ("DATOS SINTÉTICOS DE PRUEBA" if args.synthetic else "")
    if not source:
        parser.error("indica --source con el nombre, la fecha y la licencia del origen")
    attribution = args.attribution or source
    catalog = build(read_rows(args.csv), source, attribution, args.synthetic)
    try:
        validate_municipality_catalog(catalog)
    except InvalidMunicipalityCatalogError as error:
        print(f"Catálogo inválido: {error}", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(catalog, ensure_ascii=False, indent=2) + "\n"
    args.out.write_text(text, encoding="utf-8")
    print(f"{len(catalog['municipalities'])} municipios -> {args.out}")  # type: ignore[arg-type]
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
