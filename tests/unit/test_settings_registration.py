"""Ajustes de registro y captcha (spec 03c §4.1 y §4.2, AC-02, AC-14)."""

import pytest

from moveeasy.domain.registration import RegistrationMode
from moveeasy.infrastructure.config import Settings
from tests.unit.test_settings import set_pro_env

SECRET = "secreto-de-prueba-no-real"


def turnstile(monkeypatch, **extra):
    monkeypatch.setenv("CAPTCHA_PROVIDER", "turnstile")
    monkeypatch.setenv("CAPTCHA_SITE_KEY", "site-publica")
    monkeypatch.setenv("CAPTCHA_SECRET_KEY", SECRET)
    for k, v in extra.items():
        monkeypatch.setenv(k, v)


def test_defaults_are_closed_and_disabled():  # D2
    s = Settings()
    assert s.registration_mode is RegistrationMode.CLOSED
    assert s.captcha_provider == "disabled" and s.captcha_timeout_seconds == 3
    assert s.captcha_allowed_hostnames == []


@pytest.mark.parametrize(
    ("raw", "mode"), [("open", "open"), (" Open ", "open"), ("CLOSED", "closed")]
)
def test_mode_is_normalized(monkeypatch, raw, mode):  # §11.1
    monkeypatch.setenv("REGISTRATION_MODE", raw)
    assert Settings().registration_mode.value == mode


def test_invalid_mode_does_not_start_with_a_clear_message(monkeypatch):  # AC-02
    monkeypatch.setenv("REGISTRATION_MODE", "oppen")
    with pytest.raises(ValueError, match="REGISTRATION_MODE"):
        Settings()


def test_empty_mode_is_closed(monkeypatch):
    monkeypatch.setenv("REGISTRATION_MODE", "")
    assert Settings().registration_mode is RegistrationMode.CLOSED


def test_open_in_pro_without_captcha_does_not_start(monkeypatch):  # AC-02
    set_pro_env(monkeypatch, REGISTRATION_MODE="open")
    with pytest.raises(ValueError, match="CAPTCHA_PROVIDER"):
        Settings()


@pytest.mark.parametrize("missing", ["CAPTCHA_SITE_KEY", "CAPTCHA_SECRET_KEY"])
def test_open_in_pro_needs_both_keys(monkeypatch, missing):  # §4.2.2
    set_pro_env(monkeypatch, REGISTRATION_MODE="open")
    turnstile(monkeypatch)
    monkeypatch.delenv(missing)
    with pytest.raises(ValueError, match=missing):
        Settings()


def test_open_in_pro_with_turnstile_starts(monkeypatch):
    set_pro_env(monkeypatch, REGISTRATION_MODE="open")
    turnstile(monkeypatch, CAPTCHA_ALLOWED_HOSTNAMES="a.example.com, b.example.com")
    s = Settings()
    assert s.registration_mode is RegistrationMode.OPEN
    assert s.captcha_allowed_hostnames == ["a.example.com", "b.example.com"]


def test_closed_in_pro_needs_no_captcha(monkeypatch):
    set_pro_env(monkeypatch)
    assert Settings().registration_mode is RegistrationMode.CLOSED


@pytest.mark.parametrize("missing", ["CAPTCHA_SITE_KEY", "CAPTCHA_SECRET_KEY"])
def test_turnstile_always_needs_both_keys(monkeypatch, missing):  # §4.2.3
    turnstile(monkeypatch)
    monkeypatch.delenv(missing)
    with pytest.raises(ValueError, match=missing):
        Settings()


def test_open_in_dev_without_captcha_starts_with_a_warning_flag(monkeypatch):  # §4.2.4
    monkeypatch.setenv("REGISTRATION_MODE", "open")
    s = Settings()
    assert s.registration_without_captcha is True


def test_unknown_provider_is_rejected(monkeypatch):
    monkeypatch.setenv("CAPTCHA_PROVIDER", "recaptcha")
    with pytest.raises(ValueError, match="(?i)captcha_provider"):
        Settings()


@pytest.mark.parametrize("value", ["0", "-1", "100"])
def test_timeout_must_be_sensible(monkeypatch, value):
    monkeypatch.setenv("CAPTCHA_TIMEOUT_SECONDS", value)
    with pytest.raises(ValueError, match="(?i)captcha_timeout_seconds"):
        Settings()


def test_secret_key_never_appears_in_repr_or_errors(monkeypatch):  # AC-14
    turnstile(monkeypatch)
    s = Settings()
    assert SECRET not in repr(s) and SECRET not in str(s)
    monkeypatch.delenv("CAPTCHA_SITE_KEY")
    with pytest.raises(ValueError) as err:
        Settings()
    assert SECRET not in str(err.value)


def test_registration_settings_adapter_exposes_only_public_data(monkeypatch):
    from moveeasy.infrastructure.registration_settings import SettingsRegistrationSettings

    turnstile(monkeypatch, REGISTRATION_MODE="open")
    adapter = SettingsRegistrationSettings(Settings())
    assert adapter.mode is RegistrationMode.OPEN
    assert (adapter.captcha_provider, adapter.captcha_site_key) == ("turnstile", "site-publica")
    monkeypatch.setenv("CAPTCHA_PROVIDER", "disabled")
    disabled = SettingsRegistrationSettings(Settings())
    assert disabled.captcha_provider is None and disabled.captcha_site_key is None
