"""Spec 11 D14 y casos 17 y 29: arranque del presupuesto según el entorno (sin red ni BD)."""

import logging
from datetime import UTC, datetime

import pytest
from pydantic import SecretStr

from moveeasy.domain.exceptions import BudgetUnavailableError
from moveeasy.infrastructure.budget_tariff import TariffLoadError
from moveeasy.infrastructure.config import Settings
from moveeasy.infrastructure.municipality_catalog import MunicipalityCatalogLoadError
from moveeasy.interfaces.api.composition import _budget_data
from tests.settings_helpers import pro_settings
from tests.unit.application.planner_fakes import MutableClock
from tests.unit.domain.budget_fakes import FICTITIOUS_PATH

CLOCK = MutableClock(datetime(2026, 10, 12, 10, 0, tzinfo=UTC))


def dev(**over) -> Settings:
    return Settings(_env_file=None, app_env="dev", jwt_secret=SecretStr("x" * 40), **over)


def test_in_dev_a_synthetic_tariff_is_usable_and_warned(caplog):
    caplog.set_level(logging.INFO)
    logging.getLogger("moveeasy.startup").propagate = True
    tariff, municipalities = _budget_data(dev(budget_tariff_path=FICTITIOUS_PATH), CLOCK)
    assert tariff.get_tariff().synthetic is True and municipalities.synthetic is False
    assert any("PRUEBA" in r.getMessage() for r in caplog.records)


def test_in_pro_a_synthetic_tariff_makes_the_budget_unavailable_but_the_app_starts():
    tariff, municipalities = _budget_data(pro_settings(budget_tariff_path=FICTITIOUS_PATH), CLOCK)
    with pytest.raises(BudgetUnavailableError):
        tariff.get_tariff()
    assert municipalities.get("28079").name == "Madrid"  # el catálogo del TFM no es de prueba


def test_in_pro_the_explicit_allow_flag_keeps_a_synthetic_tariff_available():
    tariff, _ = _budget_data(
        pro_settings(budget_tariff_path=FICTITIOUS_PATH, budget_allow_synthetic=True), CLOCK
    )
    assert tariff.get_tariff().synthetic is True


def test_the_committed_default_tariff_is_valid_and_synthetic_until_replaced():
    tariff, _ = _budget_data(dev(), CLOCK)
    assert tariff.get_tariff().synthetic is True


def test_in_pro_a_synthetic_municipality_catalog_is_unavailable(tmp_path):
    import json

    from moveeasy.infrastructure.municipality_catalog import DEFAULT_MUNICIPALITIES_PATH

    raw = json.loads(DEFAULT_MUNICIPALITIES_PATH.read_text("utf-8"))
    raw["synthetic"] = True
    path = tmp_path / "municipalities.v1.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    _, municipalities = _budget_data(pro_settings(municipalities_path=path), CLOCK)
    for call in (
        lambda: municipalities.search("mad", 5),
        lambda: municipalities.get("28079"),
        lambda: municipalities.browse(5),
    ):
        with pytest.raises(BudgetUnavailableError):
            call()


def test_case29_without_a_tariff_file_the_budget_is_unavailable(tmp_path):
    tariff, _ = _budget_data(dev(budget_tariff_path=tmp_path / "no-existe.json"), CLOCK)
    with pytest.raises(BudgetUnavailableError):
        tariff.get_tariff()


def test_case17_an_invalid_tariff_stops_the_startup(tmp_path):
    bad = tmp_path / "tariff.v1.json"
    bad.write_text('{"tariff_version": 0}', encoding="utf-8")
    with pytest.raises(TariffLoadError):
        _budget_data(dev(budget_tariff_path=bad), CLOCK)


def test_case21_an_invalid_municipality_catalog_stops_the_startup(tmp_path):
    bad = tmp_path / "municipalities.v1.json"
    bad.write_text("{}", encoding="utf-8")
    with pytest.raises(MunicipalityCatalogLoadError):
        _budget_data(dev(municipalities_path=bad), CLOCK)


def test_the_budget_settings_have_safe_defaults():
    settings = dev()
    assert settings.tariff_max_age_days == 180
    assert (
        settings.rate_limit_budget == "20/minute"
        and settings.rate_limit_municipalities == "120/minute"
    )
    assert settings.budget_tariff_path is None and settings.municipalities_path is None
