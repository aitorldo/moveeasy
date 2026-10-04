"""Composición: la app no arranca con datos inválidos y lo dice en el log (CA-20, CA-21)."""

import json

import pytest
from pydantic import SecretStr

from moveeasy.infrastructure.catalog import DEFAULT_CATALOG_PATH, CatalogLoadError
from moveeasy.infrastructure.config import Settings
from moveeasy.infrastructure.packing_rules import (
    DEFAULT_PACKING_RULES_PATH,
    PackingRulesLoadError,
    RulesCatalogMismatchError,
)
from moveeasy.main import create_app
from tests.settings_helpers import FAKE_DATABASE_URL, pro_settings

API_KEY = "AIza-startup-secret-key"


def settings():
    # pro: logs en JSON (los parsea `critical_logs`) y con sus secretos presentes
    return pro_settings(gemini_api_key=SecretStr(API_KEY))


def critical_logs(capsys):
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    return [json.loads(line) for line in lines if json.loads(line)["level"] == "CRITICAL"]


def rules_copy(tmp_path, mutate):
    data = json.loads(DEFAULT_PACKING_RULES_PATH.read_text("utf-8"))
    mutate(data)
    path = tmp_path / "packing_rules.json"
    path.write_text(json.dumps(data), "utf-8")
    return path


def test_app_starts_with_the_real_data_and_exposes_both_repositories():
    app = create_app(settings())
    assert app.state.packing_rules_repository.get_rules().version == "1.1.0"
    assert app.state.catalog_repository.get_catalog().version == "2.0.0"


def test_ca21_app_does_not_start_when_rules_reference_an_unknown_catalog_key(tmp_path, capsys):
    path = rules_copy(tmp_path, lambda d: d["item_contents"].update({"jacuzzi": []}))
    with pytest.raises(RulesCatalogMismatchError):
        create_app(settings(), packing_rules_path=path)

    (record,) = critical_logs(capsys)
    assert "jacuzzi" in record["message"]  # mensaje claro: qué clave sobra
    assert "item_contents" in record["message"]
    assert "catálogo" in record["message"]


def test_ca20_app_does_not_start_with_invalid_rules_and_logs_why(tmp_path, capsys):
    path = rules_copy(tmp_path, lambda d: d.update({"fill_factor": 7}))
    with pytest.raises(PackingRulesLoadError):
        create_app(settings(), packing_rules_path=path)

    (record,) = critical_logs(capsys)
    assert "fill_factor" in record["message"]
    assert "7" not in record["message"].split("fill_factor")[1][:3]  # no vuelca el valor


def test_ca20_app_does_not_start_when_the_rules_file_is_missing(tmp_path, capsys):
    with pytest.raises(PackingRulesLoadError):
        create_app(settings(), packing_rules_path=tmp_path / "no_existe.json")
    assert len(critical_logs(capsys)) == 1


def test_app_does_not_start_with_an_invalid_catalog_and_logs_why(tmp_path, capsys):
    bad = tmp_path / "volume_catalog.json"
    bad.write_text("{no es json", "utf-8")
    with pytest.raises(CatalogLoadError):
        create_app(settings(), catalog_path=bad)
    (record,) = critical_logs(capsys)
    assert "volume_catalog.json" in record["message"]


def test_startup_logs_never_contain_secrets_or_file_contents(tmp_path, capsys):
    path = rules_copy(tmp_path, lambda d: d["item_contents"].update({"jacuzzi": []}))
    with pytest.raises(RulesCatalogMismatchError):
        create_app(settings(), packing_rules_path=path)
    out = capsys.readouterr().out
    assert API_KEY not in out
    assert FAKE_DATABASE_URL not in out and "fake-db-password-123" not in out
    assert "volume_m3" not in out  # no se vuelca el contenido del fichero


def test_a_catalog_missing_a_rules_key_blocks_startup(tmp_path, capsys):
    catalog = json.loads(DEFAULT_CATALOG_PATH.read_text("utf-8"))
    catalog["items"] = [i for i in catalog["items"] if i["key"] != "estanteria"]
    reduced = tmp_path / "volume_catalog.json"
    reduced.write_text(json.dumps(catalog), "utf-8")
    with pytest.raises(RulesCatalogMismatchError):
        create_app(settings(), catalog_path=reduced)
    (record,) = critical_logs(capsys)
    assert "estanteria" in record["message"]


def test_default_paths_are_used_when_none_given():
    app = create_app(settings(), catalog_path=None, packing_rules_path=None)
    assert app.state.packing_rules_repository is not None


def test_dev_startup_failure_is_logged_in_plain_text_with_the_reason(tmp_path, capsys):
    path = rules_copy(tmp_path, lambda d: d["item_contents"].update({"jacuzzi": []}))
    with pytest.raises(RulesCatalogMismatchError):
        create_app(Settings(app_env="dev"), packing_rules_path=path)
    out = capsys.readouterr().out
    assert "CRITICAL" in out and "jacuzzi" in out and not out.lstrip().startswith("{")
