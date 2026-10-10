"""Script del catálogo de municipios (spec 11 §8): reproducible, validado y sintético."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "build_municipality_catalog", ROOT / "scripts" / "build_municipality_catalog.py"
)
assert spec and spec.loader
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)

HEADER = "ine_code,name,name_variants,lat,lon,population\n"


def write(tmp_path, body: str, header: str = HEADER) -> Path:
    path = tmp_path / "in.csv"
    path.write_text(header + body, encoding="utf-8")
    return path


def test_it_builds_a_valid_synthetic_catalog_from_a_flat_file(tmp_path, capsys):
    csv = write(
        tmp_path, "28079,Villa Uno,,40.4,-3.7,1000\n15030,A Ciudad,La Ciudad|Ciudad,43.3,-8.4,200\n"
    )
    out = tmp_path / "out.json"
    assert script.main([str(csv), "--out", str(out), "--synthetic"]) == 0
    data = json.loads(out.read_text("utf-8"))
    assert data["synthetic"] is True and "SINTÉTICOS" in data["source"]
    by_code = {m["ine_code"]: m for m in data["municipalities"]}
    assert by_code["15030"]["name_variants"] == ["La Ciudad", "Ciudad"]
    assert (
        by_code["15030"]["province_name"] == "A Coruña"
        and by_code["28079"]["autonomous_community"] == "Comunidad de Madrid"
    )
    assert [m["ine_code"] for m in data["municipalities"]] == ["15030", "28079"]  # orden estable


FLAT_FILE = ROOT / "data" / "geo" / "municipalities.csv"
COMMITTED = ROOT / "data" / "geo" / "municipalities.v1.json"


def regenerate(out):
    committed = json.loads(COMMITTED.read_text("utf-8"))
    args = [str(FLAT_FILE), "--out", str(out), "--source", committed["source"]]
    args += ["--attribution", committed["attribution"]]
    if committed["synthetic"]:
        args.append("--synthetic")
    assert script.main(args) == 0


def test_it_is_reproducible(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    regenerate(a)
    regenerate(b)
    assert a.read_bytes() == b.read_bytes()


def test_the_committed_catalog_is_the_one_the_script_generates_from_the_flat_file(tmp_path):
    out = tmp_path / "gen.json"
    regenerate(out)
    assert out.read_text("utf-8") == COMMITTED.read_text("utf-8")


def test_the_tfm_flat_file_is_a_selection_not_the_full_nomenclator():
    data = json.loads(COMMITTED.read_text("utf-8"))
    assert data["synthetic"] is False and "TFM" in data["source"]
    assert "Demo" not in COMMITTED.read_text("utf-8") and 30 <= len(data["municipalities"]) <= 200
    assert "CNIG" in data["attribution"]  # dice de dónde saldrá el catálogo completo


def test_real_data_needs_an_explicit_source(tmp_path):
    csv = write(tmp_path, "28079,Villa Uno,,40.4,-3.7,1000\n")
    with pytest.raises(SystemExit):
        script.main([str(csv), "--out", str(tmp_path / "o.json")])  # sin --source ni --synthetic


def test_real_data_with_a_source_is_not_marked_synthetic(tmp_path):
    csv = write(tmp_path, "28079,Villa Uno,,40.4,-3.7,1000\n")
    out = tmp_path / "o.json"
    assert script.main([str(csv), "--out", str(out), "--source", "NGMEP (prueba), CC BY 4.0"]) == 0
    assert json.loads(out.read_text("utf-8"))["synthetic"] is False


@pytest.mark.parametrize(
    "body",
    ["99901,Villa,,40.4,-3.7,1\n", "28079,Villa,,abc,-3.7,1\n", "28079,Villa,,40.4,-3.7,x\n"],
)
def test_bad_rows_stop_the_build(tmp_path, body):
    with pytest.raises(SystemExit):
        script.main([str(write(tmp_path, body)), "--out", str(tmp_path / "o.json"), "--synthetic"])
    assert not (tmp_path / "o.json").exists()


def test_out_of_range_coordinates_fail_the_same_validation_as_the_app(tmp_path, capsys):
    csv = write(tmp_path, "28079,Villa,,60.0,-3.7,1\n")
    assert script.main([str(csv), "--out", str(tmp_path / "o.json"), "--synthetic"]) == 1
    assert "lat" in capsys.readouterr().err and not (tmp_path / "o.json").exists()


def test_a_wrong_header_is_rejected(tmp_path):
    with pytest.raises(SystemExit):
        script.main([str(write(tmp_path, "", header="a,b,c\n")), "--synthetic"])


def test_all_52_provinces_are_defined():
    assert sorted(script.PROVINCES) == [f"{n:02d}" for n in range(1, 53)]
