"""Composition root: la selección de adaptadores por entorno ocurre solo ahí (RN-3)."""

import socket

import pytest
from pydantic import SecretStr

from moveeasy.infrastructure.catalog import JsonCatalogRepository
from moveeasy.infrastructure.config import Settings
from moveeasy.infrastructure.fake_vision import FakeVisionAnalyzer
from moveeasy.infrastructure.gemini_vision import GeminiVisionAnalyzer
from moveeasy.infrastructure.image_sanitizer import PillowImageSanitizer
from moveeasy.infrastructure.packing_rules import JsonPackingRulesRepository
from moveeasy.infrastructure.readiness import (
    CachedReadinessProbe,
    FakeReadinessProbe,
    PostgresReadinessProbe,
)
from moveeasy.interfaces.api.composition import Adapters, build_adapters
from tests.settings_helpers import FAKE_DATABASE_URL, FAKE_GEMINI_KEY, pro_settings


def dev_settings(**overrides) -> Settings:
    return Settings(app_env="dev", **overrides)


def test_composition_root_selects_fake_provider_in_dev():
    adapters = build_adapters(dev_settings())
    assert isinstance(adapters, Adapters)
    assert isinstance(adapters.vision_analyzer, FakeVisionAnalyzer)


def test_composition_root_selects_real_provider_in_pro():
    adapters = build_adapters(pro_settings())
    assert isinstance(adapters.vision_analyzer, GeminiVisionAnalyzer)
    assert not isinstance(adapters.vision_analyzer, FakeVisionAnalyzer)


def test_dev_uses_the_fake_even_if_a_gemini_key_is_set():
    adapters = build_adapters(dev_settings(gemini_api_key=SecretStr(FAKE_GEMINI_KEY)))
    assert isinstance(adapters.vision_analyzer, FakeVisionAnalyzer)


def test_pro_uses_the_configured_gemini_model():
    adapters = build_adapters(pro_settings(gemini_vision_model="modelo-de-prueba"))
    assert adapters.vision_analyzer._model == "modelo-de-prueba"  # type: ignore[attr-defined]


def test_pro_passes_the_thinking_level_to_gemini():
    adapters = build_adapters(pro_settings(gemini_thinking_level="low"))
    assert adapters.vision_analyzer._thinking_level == "low"  # type: ignore[attr-defined]
    default = build_adapters(pro_settings())
    assert default.vision_analyzer._thinking_level is None  # type: ignore[attr-defined]


@pytest.mark.parametrize("settings", [dev_settings(), pro_settings()], ids=["dev", "pro"])
def test_data_repositories_and_sanitizer_are_the_same_in_both_envs(settings):
    adapters = build_adapters(settings)
    assert isinstance(adapters.catalog_repository, JsonCatalogRepository)
    assert isinstance(adapters.packing_rules_repository, JsonPackingRulesRepository)
    assert isinstance(adapters.image_sanitizer, PillowImageSanitizer)


@pytest.mark.parametrize("settings", [dev_settings(), pro_settings()], ids=["dev", "pro"])
def test_building_the_adapters_never_touches_the_network(monkeypatch, settings):
    def no_network(*args, **kwargs):
        raise AssertionError("construir los adaptadores no debe abrir conexiones")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    build_adapters(settings)


def test_adapters_are_immutable():
    from dataclasses import FrozenInstanceError

    adapters = build_adapters(dev_settings())
    with pytest.raises(FrozenInstanceError):
        adapters.vision_analyzer = None  # type: ignore[misc]


def test_dev_without_database_url_uses_the_fake_readiness_probe():
    assert isinstance(build_adapters(dev_settings()).readiness_probe, FakeReadinessProbe)


def test_dev_with_database_url_uses_the_real_postgres_probe():
    settings = dev_settings(database_url=SecretStr(FAKE_DATABASE_URL))
    probe = build_adapters(settings).readiness_probe
    assert isinstance(probe, CachedReadinessProbe)  # con caché (RN-14)
    assert isinstance(probe._inner, PostgresReadinessProbe)


def test_pro_always_uses_the_real_postgres_probe():
    probe = build_adapters(pro_settings()).readiness_probe
    assert isinstance(probe, CachedReadinessProbe)
    assert isinstance(probe._inner, PostgresReadinessProbe)
    assert "fake-db-password-123" not in repr(probe)


def test_the_database_pool_is_bounded_by_the_settings(monkeypatch):
    """Spec 07a §8.1 (D13): máx. 5 conexiones por proceso con los valores por defecto."""
    captured: dict = {}
    real = build_adapters.__globals__["create_engine"]

    def spy(url, **kwargs):
        captured.update(kwargs)
        return real(url, **kwargs)

    monkeypatch.setitem(build_adapters.__globals__, "create_engine", spy)
    build_adapters(pro_settings())
    assert captured == {"pool_size": 3, "max_overflow": 2}
    build_adapters(pro_settings(db_pool_size=2, db_max_overflow=1))
    assert captured == {"pool_size": 2, "max_overflow": 1}


def test_the_real_pool_never_exceeds_pool_size_plus_overflow():
    from moveeasy.infrastructure.persistence.engine import create_engine

    engine = create_engine(FAKE_DATABASE_URL, pool_size=3, max_overflow=2)
    assert engine.pool.size() == 3 and engine.pool._max_overflow == 2  # noqa: SLF001
