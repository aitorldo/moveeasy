"""Scripts del tarifario (spec 11 AC-09, AC-18): verificador y calibración, con datos FICTICIOS."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
FICTITIOUS = ROOT / "tests" / "data" / "budget" / "tariff.fictitious.json"
CATALOG = ROOT / "data" / "geo" / "municipalities.v1.json"


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


validate = load("validate_tariff")
calibrate = load("calibrate_budget")
HEADER = ",".join(calibrate.COLUMNS) + "\n"


def test_the_validator_accepts_the_fictitious_tariff_and_summarizes_it(capsys):
    assert validate.main([str(FICTITIOUS), "--today", "2026-10-12"]) == 0
    out = capsys.readouterr().out
    assert "OK" in out and "synthetic=True" in out and "AVISO" in out and "cantonera" in out


def test_the_validator_rejects_the_empty_template_naming_the_problem(capsys):
    template = ROOT / "data" / "budget" / "tariff.template.json"
    assert validate.main([str(template), "--today", "2026-10-12"]) == 1
    assert "INVÁLIDO" in capsys.readouterr().err


def test_the_validator_rejects_a_future_date_and_broken_json(tmp_path, capsys):
    assert validate.main([str(FICTITIOUS), "--today", "2026-08-01"]) == 1
    assert "futura" in capsys.readouterr().err
    broken = tmp_path / "roto.json"
    broken.write_text("{no es json", encoding="utf-8")
    assert validate.main([str(broken)]) == 1
    assert validate.main([str(tmp_path / "no-existe.json")]) == 1


def test_the_validator_does_not_leak_file_contents(tmp_path, capsys):
    path = tmp_path / "secreto.json"
    path.write_text('{"clave": "SECRETO-NO-FILTRAR"}', encoding="utf-8")
    validate.main([str(path)])
    assert "SECRETO" not in capsys.readouterr().err


def csv_for(tmp_path, *rows: str) -> Path:
    path = tmp_path / "contraste.csv"
    path.write_text(HEADER + "\n".join(rows) + "\n", encoding="utf-8")
    return path


def run(csv_path, *extra):
    return calibrate.main(
        [str(csv_path), "--tariff", str(FICTITIOUS), "--catalog", str(CATALOG), *extra]
    )


def test_calibration_counts_a_real_price_inside_the_range_as_a_hit(tmp_path, capsys):
    # El rango calculado se obtiene primero para elegir un importe dentro de él
    import datetime
    from decimal import Decimal

    from moveeasy.domain.budget_tariff import parse_tariff
    from moveeasy.domain.geo import MunicipalityIndex, validate_municipality_catalog

    tariff = parse_tariff(
        json.loads(FICTITIOUS.read_text("utf-8"), parse_float=Decimal), datetime.date.today()
    )
    index = MunicipalityIndex(
        validate_municipality_catalog(json.loads(CATALOG.read_text("utf-8"))).municipalities
    )
    row = dict(
        id="x", scenario="company_full", volume_m3="20", origin="28901", destination="08901",
        origin_floor="0", destination_floor="0", origin_elevator="yes", destination_elevator="yes",
        disassembly="0", price_eur="0",
    )  # fmt: skip
    (result,) = calibrate.evaluate([row], tariff, index, datetime.date.today())
    inside = result["typical"] / 100
    path = csv_for(
        tmp_path,
        f"a,company_full,20,28901,08901,0,0,yes,yes,0,{inside}",
        f"b,company_full,20,28901,08901,0,0,yes,yes,0,{inside * 10}",
    )
    assert run(path, "--min-hit-rate", "0.5") == 0
    out = capsys.readouterr().out
    assert (
        "Aciertos: 1 de 2 (50%)" in out
        and "Muestra pequeña" in out
        and "NO es una calibración" in out
    )
    assert run(path, "--min-hit-rate", "0.9") == 1  # no llega al umbral


def test_calibration_compares_transport_only_without_materials(tmp_path):
    path = csv_for(tmp_path, "t,company_transport,10,28901,08901,0,0,yes,yes,0,1")
    assert (
        run(path) == 1
    )  # 1 € real no está en el rango; lo importante: calcula sin plan de materiales


def test_calibration_rejects_other_scenarios_and_bad_headers(tmp_path, capsys):
    with pytest.raises(ValueError, match="solo company_full"):
        run(csv_for(tmp_path, "d,diy,10,28901,08901,0,0,yes,yes,0,100"))
    bad = tmp_path / "mal.csv"
    bad.write_text("a,b,c\n1,2,3\n", encoding="utf-8")
    assert run(bad) == 2
    assert "Cabecera esperada" in capsys.readouterr().err
