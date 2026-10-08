"""Control de registro por la API (spec 03c): modo, orden de comprobaciones, captcha y config.

Sin BD ni red: usuarios en memoria y un verificador de captcha espía. AC-01, 03, 04, 06, 07, 13, 14.
"""

import logging

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from moveeasy.application.dto import CaptchaOutcome
from moveeasy.infrastructure.config import Settings
from moveeasy.main import create_app
from tests.unit.application.auth_fakes import FakePasswordHasher, InMemoryUserRepository
from tests.unit.application.registration_fakes import FakeCaptchaVerifier

REGISTER = "/api/v1/auth/register"
CONFIG = "/api/v1/config/public"
GOOD = "contraseña-larga-123"
TOKEN = "token-de-prueba.abc"
JWT = "integration-jwt-secret-0123456789-abcdefghijklmnop"  # noqa: S105
SECRET = "SECRETO-CAPTCHA-NO-REAL"  # noqa: S105


def make(mode="open", captcha=True, outcome=CaptchaOutcome.PASSED, peer="203.0.113.9", **extra):
    settings = {
        "app_env": "dev",
        "jwt_secret": SecretStr(JWT),
        "registration_mode": mode,
        **extra,
    }
    if captcha:
        settings.update(
            captcha_provider="turnstile",
            captcha_site_key="site-key-publica",
            captcha_secret_key=SecretStr(SECRET),
        )
    app = create_app(Settings(_env_file=None, **settings))
    app.state.user_repository = InMemoryUserRepository()
    app.state.password_hasher = FakePasswordHasher()
    verifier = FakeCaptchaVerifier(outcome)
    app.state.captcha_verifier = verifier
    client = TestClient(app, raise_server_exceptions=False, client=(peer, 50000))
    return client, app, verifier


def body(email="ana@example.com", password=GOOD, token=TOKEN):
    data = {"email": email, "password": password}
    if token is not None:
        data["captcha_token"] = token
    return data


# --- closed ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kwargs",
    [
        {"json": body()},
        {"json": {"email": "no-es-email", "password": "x"}},
        {"json": {}},
        {"content": b"{no es json", "headers": {"content-type": "application/json"}},
        {},
    ],
)
def test_ac01_closed_is_always_the_same_403_whatever_the_body(kwargs):
    client, app, verifier = make(mode="closed")
    r = client.post(REGISTER, **kwargs)
    assert r.status_code == 403
    assert r.json() == {
        "error": {"code": "REGISTRATION_CLOSED", "message": "El registro está cerrado por ahora."}
    }
    assert verifier.calls == [] and app.state.password_hasher.hash_calls == 0


def test_ac01_default_mode_is_closed():
    app = create_app(Settings(_env_file=None, app_env="dev", jwt_secret=SecretStr(JWT)))
    r = TestClient(app, raise_server_exceptions=False).post(REGISTER, json=body())
    assert r.status_code == 403 and r.json()["error"]["code"] == "REGISTRATION_CLOSED"


def test_ac01_closed_does_not_reveal_whether_the_email_exists():
    client, app, _ = make(mode="closed")
    import asyncio

    from moveeasy.domain.user import Email, User
    from tests.unit.application.auth_fakes import T0

    user = User(
        id=__import__("uuid").uuid4(),
        email=Email("ana@example.com"),
        password_hash="h",
        is_active=True,
        created_at=T0,
        updated_at=T0,
    )
    asyncio.run(app.state.user_repository.add(user))
    existing = client.post(REGISTER, json=body("ana@example.com"))
    other = client.post(REGISTER, json=body("otra@example.com"))
    assert existing.status_code == other.status_code == 403 and existing.json() == other.json()


def test_closed_is_checked_before_the_rate_limit():
    client, _, _ = make(mode="closed", rate_limit_register="1/hour")
    codes = [client.post(REGISTER, json=body()).status_code for _ in range(3)]
    assert codes == [403, 403, 403]


# --- open --------------------------------------------------------------------------------------


def test_open_with_valid_token_creates_the_user():
    client, app, verifier = make()
    r = client.post(REGISTER, json=body())
    assert r.status_code == 201 and r.json()["email"] == "ana@example.com"
    assert verifier.calls == [(TOKEN, "register")] and len(app.state.user_repository.users) == 1


def test_ac03_missing_token_is_captcha_required_without_calling_cloudflare():
    client, _, verifier = make()
    r = client.post(REGISTER, json=body(token=None))
    assert r.status_code == 422 and r.json()["error"]["code"] == "CAPTCHA_REQUIRED"
    assert verifier.calls == []


@pytest.mark.parametrize("token", ["", "a" * 2049, "con espacios"])
def test_bad_token_shapes_do_not_reach_the_verifier(token):
    client, _, verifier = make()
    r = client.post(REGISTER, json=body(token=token))
    assert r.status_code == 422
    assert r.json()["error"]["code"] in {"CAPTCHA_REQUIRED", "CAPTCHA_FAILED"}
    assert verifier.calls == []


def test_ac03_rejected_token_is_captcha_failed_and_creates_nothing():
    client, app, _ = make(outcome=CaptchaOutcome.REJECTED)
    r = client.post(REGISTER, json=body())
    assert r.status_code == 422 and r.json()["error"]["code"] == "CAPTCHA_FAILED"
    assert not app.state.user_repository.users


def test_ac04_unavailable_captcha_is_503_and_creates_nothing():
    client, app, _ = make(outcome=CaptchaOutcome.UNAVAILABLE)
    r = client.post(REGISTER, json=body())
    assert r.status_code == 503 and r.json()["error"]["code"] == "CAPTCHA_UNAVAILABLE"
    assert not app.state.user_repository.users and app.state.password_hasher.hash_calls == 0


def test_ac06_weak_password_is_422_without_spending_the_token():
    client, _, verifier = make()
    r = client.post(REGISTER, json=body(password="corta"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert verifier.calls == []


def test_ac06_invalid_email_is_422_without_spending_the_token():
    client, _, verifier = make()
    r = client.post(REGISTER, json=body(email="no-es-email"))
    assert r.status_code == 422 and verifier.calls == []


def test_ac06_ip_rate_limit_comes_before_the_captcha_call():
    client, _, verifier = make(rate_limit_register="2/hour")
    codes = [client.post(REGISTER, json=body(f"u{i}@example.com")).status_code for i in range(3)]
    assert codes == [201, 201, 429] and len(verifier.calls) == 2


def test_email_rate_limit_comes_before_the_captcha_call():
    client, app, verifier = make(rate_limit_register="2/hour")
    # La IP del socket cambia en cada petición; el email es el mismo
    for peer in ("203.0.113.1", "203.0.113.2"):
        c = TestClient(app, raise_server_exceptions=False, client=(peer, 1))
        c.post(REGISTER, json=body(password="corta"))
    c = TestClient(app, raise_server_exceptions=False, client=("203.0.113.3", 1))
    r = c.post(REGISTER, json=body())
    assert r.status_code == 429 and verifier.calls == []


def test_x_forwarded_for_cannot_be_used_to_dodge_the_ip_limit():
    client, _, verifier = make(rate_limit_register="2/hour")  # trusted_proxy_hops = 0
    codes = [
        client.post(
            REGISTER, json=body(f"u{i}@example.com"), headers={"X-Forwarded-For": f"198.51.100.{i}"}
        ).status_code
        for i in range(3)
    ]
    assert codes == [201, 201, 429] and len(verifier.calls) == 2


def test_duplicate_email_needs_a_valid_captcha_first():
    client, app, verifier = make()
    assert client.post(REGISTER, json=body()).status_code == 201
    verifier.outcome = CaptchaOutcome.REJECTED
    r = client.post(REGISTER, json=body())
    assert r.status_code == 422 and r.json()["error"]["code"] == "CAPTCHA_FAILED"
    verifier.outcome = CaptchaOutcome.PASSED
    assert client.post(REGISTER, json=body()).status_code == 409


def test_dev_open_without_captcha_does_not_ask_for_a_token():
    client, _, verifier = make(captcha=False)
    r = client.post(REGISTER, json=body(token=None))
    assert r.status_code == 201 and verifier.calls == []


# --- /config/public ----------------------------------------------------------------------------


def test_ac07_config_closed():
    client, _, _ = make(mode="closed")
    r = client.get(CONFIG)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert r.json() == {"registration": {"open": False, "captcha": None}}


def test_ac07_config_open_with_turnstile_exposes_only_the_site_key():
    client, _, _ = make()
    r = client.get(CONFIG)
    assert r.json() == {
        "registration": {
            "open": True,
            "captcha": {"provider": "turnstile", "site_key": "site-key-publica"},
        }
    }
    assert SECRET not in r.text and r.headers["cache-control"] == "no-store"


def test_ac07_config_open_without_captcha_in_dev():
    client, _, _ = make(captcha=False)
    assert client.get(CONFIG).json() == {"registration": {"open": True, "captcha": None}}


def test_config_is_public_and_closed_hides_the_site_key():
    client, _, _ = make(mode="closed")
    assert "site-key" not in client.get(CONFIG).text


# --- el resto de la API no cambia (AC-13) ------------------------------------------------------


@pytest.mark.parametrize("mode", ["closed", "open"])
def test_ac13_other_auth_endpoints_work_in_both_modes(mode):
    client, _, _ = make(mode=mode)
    assert client.post(
        "/api/v1/auth/login", json={"email": "a@b.co", "password": "x"}
    ).status_code in {
        401,
        503,
    }
    assert client.get("/health/live").status_code == 200
    assert client.get(REGISTER).status_code == 405  # solo se intercepta el POST


# --- logs (AC-14) ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "outcome", [CaptchaOutcome.PASSED, CaptchaOutcome.REJECTED, CaptchaOutcome.UNAVAILABLE]
)
def test_ac14_logs_contain_no_token_secret_password_or_full_email(outcome, caplog):
    caplog.set_level(logging.DEBUG)
    client, _, _ = make(outcome=outcome)
    logging.getLogger().addHandler(caplog.handler)  # create_app reemplaza los handlers del root
    client.post(REGISTER, json=body("persona.real@example.com"))
    client.post(REGISTER, json=body("persona.real@example.com", password="corta"))
    text = "\n".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert caplog.records, "el test no capturó ningún log"
    for forbidden in (TOKEN, SECRET, GOOD, "persona.real@example.com", "corta"):
        assert forbidden not in text


def startup_text(caplog, **kwargs):
    from moveeasy.main import _log_registration_mode

    client, app, _ = make(**kwargs)
    logging.getLogger().addHandler(caplog.handler)  # create_app reemplaza los handlers del root
    caplog.set_level(logging.INFO)
    caplog.clear()
    settings = app.dependency_overrides[__import__("moveeasy").infrastructure.config.get_settings]()
    _log_registration_mode(settings)
    return " ".join(r.getMessage() for r in caplog.records if r.name == "moveeasy.startup")


def test_startup_logs_the_mode_without_secrets(caplog):
    text = startup_text(caplog)
    assert "modo=open" in text and SECRET not in text and "site-key" not in text
    assert "CAPTCHA_ALLOWED_HOSTNAMES" in text  # sin allowlist: aviso


def test_startup_warns_when_open_without_captcha(caplog):
    assert "SIN captcha" in startup_text(caplog, captcha=False)


def test_startup_logs_closed_mode(caplog):
    assert "modo=closed" in startup_text(caplog, mode="closed", captcha=False)
