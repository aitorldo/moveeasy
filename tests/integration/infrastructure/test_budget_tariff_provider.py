"""Carga del tarifario (spec 11 §9; AC-09, AC-11; casos 17 y 29): fail-fast y sin datos reales."""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from moveeasy.domain.exceptions import BudgetUnavailableError
from moveeasy.infrastructure.budget_tariff import (
    DEFAULT_TARIFF_PATH,
    JsonTariffProvider,
    TariffLoadError,
)
from tests.unit.domain.budget_fakes import FICTITIOUS_PATH, TODAY

ROOT = Path(__file__).resolve().parents[3]


def test_the_fictitious_tariff_loads_through_the_provider():
    provider = JsonTariffProvider(FICTITIOUS_PATH, today=TODAY)
    assert provider.available and provider.get_tariff().synthetic is True


def test_case29_without_a_tariff_file_the_budget_is_unavailable_but_the_app_starts(tmp_path):
    provider = JsonTariffProvider(tmp_path / "no-existe.json", today=TODAY)
    assert provider.available is False
    with pytest.raises(BudgetUnavailableError):
        provider.get_tariff()


def test_the_committed_default_tariff_is_fictitious_until_the_real_one_replaces_it():
    """AC-11: el tarifario del repo es FICTICIO (synthetic) hasta que el autor aporte el real."""
    provider = JsonTariffProvider(DEFAULT_TARIFF_PATH, today=TODAY)
    assert provider.synthetic is True
    assert (ROOT / "data" / "budget" / "tariff.template.json").exists()


def test_case17_an_invalid_existing_file_does_not_start(tmp_path):
    raw = json.loads(FICTITIOUS_PATH.read_text("utf-8"))
    raw["params"]["materials"]["caja_pequena"]["min"] = 99
    path = tmp_path / "tariff.v1.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(TariffLoadError, match=r"tariff.v1.json: .*caja_pequena"):
        JsonTariffProvider(path, today=TODAY)


def test_broken_json_and_the_empty_template_do_not_start(tmp_path):
    broken = tmp_path / "roto.json"
    broken.write_text("{no es json", encoding="utf-8")
    with pytest.raises(TariffLoadError, match="no se pudo leer"):
        JsonTariffProvider(broken, today=TODAY)
    with pytest.raises(TariffLoadError):
        JsonTariffProvider(ROOT / "data" / "budget" / "tariff.template.json", today=TODAY)


def test_a_future_date_relative_to_the_clock_does_not_start():
    from datetime import date

    with pytest.raises(TariffLoadError, match="futura"):
        JsonTariffProvider(FICTITIOUS_PATH, today=date(2026, 8, 1))


def test_numbers_are_read_as_decimals_not_floats():
    tariff = JsonTariffProvider(FICTITIOUS_PATH, today=TODAY).get_tariff()
    assert tariff.diy.fuel_price_l.price.typical == Decimal("1.5")


def test_error_messages_do_not_leak_file_contents(tmp_path):
    path = tmp_path / "secreto.json"
    path.write_text('{"clave": "SECRETO-NO-FILTRAR"}', encoding="utf-8")
    with pytest.raises(TariffLoadError) as error:
        JsonTariffProvider(path, today=TODAY)
    assert "SECRETO" not in str(error.value)


def test_oversized_files_are_refused(tmp_path):
    path = tmp_path / "grande.json"
    path.write_text(" " * (300 * 1024), encoding="utf-8")
    with pytest.raises(TariffLoadError, match="supera"):
        JsonTariffProvider(path, today=TODAY)
