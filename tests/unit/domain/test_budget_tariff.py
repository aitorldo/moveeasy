"""Formato y validación del tarifario (spec 11 §9 y Anexo A; AC-09, AC-11; casos 17, 18 y 26)."""

import copy
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from moveeasy.domain.budget_tariff import REQUIRED_MATERIALS, parse_tariff
from moveeasy.domain.exceptions import InvalidTariffError
from tests.unit.domain.budget_fakes import TODAY, flat_raw, ranged_raw, ranged_tariff

ROOT = Path(__file__).resolve().parents[3]


def test_the_fictitious_tariff_is_valid_and_marked_as_not_real():
    tariff = ranged_tariff()
    assert tariff.synthetic is True and tariff.version == 1
    assert all("FICTICIO" in s.note for s in tariff.sources.values())  # AC-11
    assert set(REQUIRED_MATERIALS) <= set(tariff.materials)
    assert [b.id for b in tariff.bands] == ["local", "b50", "b150", "b400", "b800", "b_over"]


def test_the_flat_annex_c_tariff_is_valid_and_has_no_ranges():
    raw = flat_raw()
    tariff = parse_tariff(raw, TODAY)
    b150 = tariff.company.per_band["b150"]
    assert (b150.min_job.price.typical, b150.fixed.price.typical, b150.per_m3.price.typical) == (
        300,
        100,
        20,
    )
    assert b150.per_m3.price.min == b150.per_m3.price.max
    assert tariff.volume_uncertainty_pct == 0


def test_amounts_are_decimals_without_float_noise():
    tariff = ranged_tariff()
    assert isinstance(tariff.company.stairs_per_floor_per_m3.price.typical, Decimal)
    assert tariff.company.stairs_per_floor_per_m3.price.typical == Decimal("1.5")


def mutate(raw, path, value):
    node = raw
    for key in path[:-1]:
        node = node[key]
    if value is DELETE:
        del node[path[-1]]
    else:
        node[path[-1]] = value


DELETE = object()
P = ["params"]


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        # estructura
        (["tariff_version"], 0, "tariff_version"),
        (["currency"], "USD", "currency"),
        (["prices_include_vat"], False, "prices_include_vat"),
        (["synthetic"], "si", "synthetic"),
        (["extra"], 1, "campos esperados"),
        (["params"], DELETE, "campos esperados"),
        (P + ["company"], DELETE, "campos esperados"),
        # caso 17: orden de rangos, importes y decimales
        (P + ["materials", "caja_pequena", "min"], 5, "min ≤ typical ≤ max"),
        (P + ["materials", "caja_pequena", "typical"], 99, "min ≤ typical ≤ max"),
        (P + ["materials", "caja_pequena", "min"], -1, "al menos"),
        (P + ["materials", "caja_pequena", "typical"], "1,5", "número"),
        (P + ["materials", "caja_pequena", "typical"], True, "número"),
        (P + ["materials", "caja_pequena", "max"], Decimal("1.23456"), "decimales"),
        # caso 17: fuente inexistente
        (P + ["materials", "caja_pequena", "source_ids"], ["S9"], "fuente inexistente"),
        (P + ["materials", "caja_pequena", "source_ids"], [], "obligatorio"),
        # fechas
        (["sources", 0, "collected_at"], "2026-02-30", "fecha"),
        (["sources", 0, "collected_at"], "2026-10-13", "futura"),  # caso 17: fecha futura
        (["sources", 0, "collected_at"], "ayer", "fecha"),
        (["sources", 1, "id"], "S1", "duplicado"),
        (["sources"], [], "lista no vacía"),
        # bandas (caso 17: no contiguas)
        (P + ["distance", "bands", 2, "max_km"], 40, "contiguas y crecientes"),
        (P + ["distance", "bands", 2, "max_km"], 50, "contiguas y crecientes"),
        (P + ["distance", "bands", 5, "max_km"], 2000, "no tiene tope"),
        (P + ["distance", "bands", 0, "id"], "cerca", "primera banda"),
        (P + ["distance", "local_max_km"], 20, "primera banda"),
        (P + ["distance", "road_factor", "value"], Decimal("0.9"), "al menos"),
        # materiales
        (P + ["materials", "caja_pequena", "category"], "otros", "category"),
        (P + ["materials", "caja_pequena", "reference_product"], " ", "reference_product"),
        (P + ["materials", "caja_pequena", "unit"], "", "unit"),
        (P + ["materials", "caja_xxl"], {}, "desconocidos"),
        (P + ["materials", "cantonera"], DELETE, "faltan precios"),
        # incertidumbre, zonas, furgonetas, supuestos
        (P + ["volume_uncertainty_pct"], 51, "como máximo"),
        (P + ["volume_uncertainty_pct"], -1, "al menos"),
        (P + ["zones", "default", "min"], 0, "mayor que"),
        (P + ["zones", "by_province", "99"], {"min": 1, "typical": 1, "max": 1}, "provincia"),
        (P + ["zones", "by_province", "28", "typical"], 5, "min ≤ typical ≤ max"),
        (P + ["diy", "vans"], [], "al menos una"),
        (P + ["diy", "vans", 0, "capacity_m3"], 0, "mayor que"),
        (P + ["diy", "vans", 1, "id"], "van_small", "único"),
        (P + ["diy", "fill_factor", "value"], 0, "mayor que"),
        (P + ["diy", "fill_factor", "value"], Decimal("1.01"), "como máximo"),
        (P + ["diy", "hours_per_day", "value"], 25, "como máximo"),
        (P + ["diy", "avg_speed_kmh", "value"], 0, "mayor que"),
        (P + ["diy", "productivity_m3_per_person_hour", "value"], 0, "mayor que"),
        (P + ["diy", "max_loads", "value"], Decimal("2.5"), "entero"),
        (P + ["diy", "max_loads", "value"], 0, "al menos"),
        (P + ["diy", "helper_min_hours", "value"], -1, "al menos"),
        (P + ["diy", "consumption_l100", "min"], -1, "al menos"),
        # caso 26: monotonía con la distancia
        (P + ["diy", "local_km_default", "value"], 16, "local_max_km"),
        (P + ["diy", "local_km_default", "value"], Decimal("7.5"), "entero"),
    ],
)
def test_ac09_an_invalid_tariff_does_not_validate(path, value, message):  # caso 17
    raw = ranged_raw()
    mutate(raw, path, value)
    with pytest.raises(InvalidTariffError, match=message):
        parse_tariff(raw, TODAY)


@pytest.mark.parametrize("key", ["min_job", "fixed", "per_m3"])
@pytest.mark.parametrize("series", ["min", "typical", "max"])
def test_case26_each_series_of_each_parameter_must_not_decrease_between_bands(key, series):
    raw = ranged_raw()
    bands = raw["params"]["company"]["per_band"]
    previous = bands["b150"][key][series]
    # b400 por debajo de b150 SOLO en esta serie, manteniendo min ≤ typical ≤ max
    bands["b400"][key][series] = previous - Decimal("0.5")
    if series == "max":
        bands["b400"][key]["typical"] = min(
            bands["b400"][key]["typical"], bands["b400"][key]["max"]
        )
        bands["b400"][key]["min"] = min(bands["b400"][key]["min"], bands["b400"][key]["max"])
    if series == "typical":
        bands["b400"][key]["min"] = min(bands["b400"][key]["min"], bands["b400"][key]["typical"])
        bands["b400"][key]["max"] = max(bands["b400"][key]["max"], bands["b400"][key]["typical"])
    with pytest.raises(
        InvalidTariffError, match=rf"{key}: {series} no puede decrecer entre bandas"
    ):
        parse_tariff(raw, TODAY)


def test_case26_a_decreasing_band_with_consistent_ranges_names_the_parameter():
    raw = ranged_raw()
    for series in ("min", "typical", "max"):
        raw["params"]["company"]["per_band"]["b400"]["fixed"][series] = Decimal(1)
    with pytest.raises(InvalidTariffError, match=r"fixed: .* no puede decrecer entre bandas"):
        parse_tariff(raw, TODAY)


def test_equal_parameters_between_bands_are_allowed():
    raw = ranged_raw()
    bands = raw["params"]["company"]["per_band"]
    bands["b400"]["per_m3"] = copy.deepcopy(bands["b150"]["per_m3"])
    parse_tariff(raw, TODAY)


def test_bands_must_match_the_company_prices_exactly():
    raw = ranged_raw()
    del raw["params"]["company"]["per_band"]["b800"]
    with pytest.raises(InvalidTariffError, match="exactamente las bandas"):
        parse_tariff(raw, TODAY)


def test_assumptions_do_not_need_sources_but_measured_values_do():
    raw = ranged_raw()
    raw["params"]["materials"]["caja_pequena"]["assumption"] = True
    raw["params"]["materials"]["caja_pequena"]["source_ids"] = []
    parse_tariff(raw, TODAY)
    raw["params"]["materials"]["caja_pequena"]["assumption"] = False
    with pytest.raises(InvalidTariffError, match="obligatorio"):
        parse_tariff(raw, TODAY)


def test_optional_materials_rotulador_and_etiqueta_are_accepted():
    raw = ranged_raw()
    for code in ("rotulador", "etiqueta"):
        entry = copy.deepcopy(raw["params"]["materials"]["cantonera"])
        entry["category"] = "packing_materials"
        raw["params"]["materials"][code] = entry
    assert {"rotulador", "etiqueta"} <= set(parse_tariff(raw, TODAY).materials)


def test_the_error_names_the_parameter_but_not_unrelated_content():
    raw = ranged_raw()
    raw["params"]["materials"]["caja_pequena"]["min"] = 99
    with pytest.raises(InvalidTariffError) as error:
        parse_tariff(raw, TODAY)
    assert "materials.caja_pequena" in str(error.value)


# --- fechas y antigüedad (AC-10, caso 18) --------------------------------------------------------


def test_collected_range_and_oldest_used_source():
    tariff = ranged_tariff()
    assert tariff.collected_from == date(2026, 9, 1) and tariff.collected_to == date(2026, 9, 20)
    assert tariff.oldest_used() == date(2026, 9, 1)


def test_the_oldest_date_only_counts_sources_actually_used():
    raw = ranged_raw()
    raw["sources"].append(
        {"id": "S9", "kind": "otro", "collected_at": "2020-01-01", "note": "sin usar"}
    )
    assert parse_tariff(raw, TODAY).oldest_used() == date(2026, 9, 1)  # S9 no la usa ningún precio


# --- plantilla vacía del tarifario real (Anexo A) -------------------------------------------------


def test_the_empty_template_is_not_a_loadable_tariff():
    """La plantilla lleva marcadores `{}`: no puede cargarse por error (AC-11)."""
    template = json.loads((ROOT / "data" / "budget" / "tariff.template.json").read_text("utf-8"))
    assert "YYYY-MM-DD" in json.dumps(template)
    with pytest.raises(InvalidTariffError):
        parse_tariff(template, TODAY)


def test_the_template_keeps_the_annex_a_structure_without_removed_parameters():
    text = (ROOT / "data" / "budget" / "tariff.template.json").read_text("utf-8")
    assert "boxes_per_tape_roll" not in text and "bubble_m_per_fragile_box" not in text
    template = json.loads(text)
    assert set(template["params"]["materials"]) == set(REQUIRED_MATERIALS)
    assert all(
        m["min"] == m["typical"] == m["max"] == 0 for m in template["params"]["materials"].values()
    )
