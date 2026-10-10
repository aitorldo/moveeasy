"""Carga y validación del catálogo real del repo y fail-fast (spec 11 §8; AC-09; casos 21)."""

import json

import pytest

from moveeasy.domain.exceptions import UnknownMunicipalityError
from moveeasy.infrastructure.municipality_catalog import (
    DEFAULT_MUNICIPALITIES_PATH,
    JsonMunicipalityCatalog,
    MunicipalityCatalogLoadError,
)


def test_the_committed_catalog_is_the_tfm_flat_file_selection():
    catalog = JsonMunicipalityCatalog(DEFAULT_MUNICIPALITIES_PATH)
    assert len(catalog) >= 30 and catalog.synthetic is False and catalog.version == 1
    assert "CNIG" in catalog.attribution


def test_the_committed_catalog_covers_peninsula_islands_and_autonomous_cities():
    catalog = JsonMunicipalityCatalog(DEFAULT_MUNICIPALITIES_PATH)
    provinces = {
        catalog.get(code).province_code
        for code in ("28079", "07040", "35016", "38038", "51001", "52001")
    }
    assert provinces == {"28", "07", "35", "38", "51", "52"}


def test_search_and_lookup_work_on_the_loaded_catalog():
    catalog = JsonMunicipalityCatalog(DEFAULT_MUNICIPALITIES_PATH)
    assert catalog.search("la coruna", 5)[0].ine_code == "15030"
    with pytest.raises(UnknownMunicipalityError):
        catalog.get("00000")


def test_a_missing_file_fails_with_a_clear_message(tmp_path):
    with pytest.raises(MunicipalityCatalogLoadError, match="no se pudo leer"):
        JsonMunicipalityCatalog(tmp_path / "no-existe.json")


def test_broken_json_and_invalid_data_do_not_start(tmp_path):
    broken = tmp_path / "roto.json"
    broken.write_text("{no es json", encoding="utf-8")
    with pytest.raises(MunicipalityCatalogLoadError):
        JsonMunicipalityCatalog(broken)
    invalid = json.loads(DEFAULT_MUNICIPALITIES_PATH.read_text("utf-8"))
    invalid["municipalities"].append(invalid["municipalities"][0])  # código duplicado
    path = tmp_path / "duplicado.json"
    path.write_text(json.dumps(invalid), encoding="utf-8")
    with pytest.raises(MunicipalityCatalogLoadError, match="duplicado"):
        JsonMunicipalityCatalog(path)
    invalid["municipalities"][-1]["ine_code"] = "28999"
    invalid["municipalities"][-1]["province_code"] = "28"
    invalid["municipalities"][-1]["lat"] = 10.0  # fuera de España
    path.write_text(json.dumps(invalid), encoding="utf-8")
    with pytest.raises(MunicipalityCatalogLoadError, match="lat"):
        JsonMunicipalityCatalog(path)


def test_the_messages_never_leak_file_contents(tmp_path):
    path = tmp_path / "secreto.json"
    path.write_text('{"clave": "SECRETO-NO-FILTRAR"}', encoding="utf-8")
    with pytest.raises(MunicipalityCatalogLoadError) as error:
        JsonMunicipalityCatalog(path)
    assert "SECRETO" not in str(error.value)
