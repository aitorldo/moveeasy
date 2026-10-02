"""GET /health/live y /health/ready (spec deployment RN-6, casos límite de BD)."""

import logging

import pytest
from fastapi.testclient import TestClient

from moveeasy.infrastructure.config import Settings
from moveeasy.interfaces.api.dependencies import get_readiness_probe
from moveeasy.main import create_app


class SpyProbe:
    def __init__(self, ready=True, error=None):
        self.ready, self.error, self.calls = ready, error, 0

    async def check(self):
        self.calls += 1
        if self.error:
            raise self.error
        return self.ready


def client_with(probe=None, **settings) -> tuple[TestClient, SpyProbe | None]:
    app = create_app(Settings(app_env="dev", **settings))
    if probe is not None:
        app.dependency_overrides[get_readiness_probe] = lambda: probe
    return TestClient(app, raise_server_exceptions=False), probe


def test_health_live_returns_200():
    client, _ = client_with()
    r = client.get("/health/live")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "version": "0.1.0", "environment": "dev"}


def test_legacy_health_is_an_alias_of_live_spec_00_a1():
    client, _ = client_with()
    assert client.get("/health").json() == client.get("/health/live").json()
    assert client.get("/health").status_code == 200


def test_live_does_not_touch_the_database():
    probe = SpyProbe(ready=False)
    client, _ = client_with(probe)
    assert client.get("/health/live").status_code == 200
    assert client.get("/health").status_code == 200
    assert probe.calls == 0  # el proceso vivo no depende de la BD


def test_health_ready_returns_200_when_the_probe_is_ready():
    client, probe = client_with(SpyProbe(ready=True))
    r = client.get("/health/ready")
    assert r.status_code == 200
    assert r.json() == {"status": "ready"}
    assert probe.calls == 1


def test_health_ready_503_when_db_down():
    client, _ = client_with(SpyProbe(ready=False))
    r = client.get("/health/ready")
    assert r.status_code == 503
    assert r.json() == {
        "error": {"code": "NOT_READY", "message": "La base de datos no está disponible."}
    }


def test_ready_recovers_when_the_db_comes_back():
    probe = SpyProbe(ready=False)
    client, _ = client_with(probe)
    assert client.get("/health/ready").status_code == 503
    probe.ready = True
    assert client.get("/health/ready").status_code == 200


def test_a_probe_that_raises_is_a_503_not_a_500_and_leaks_nothing(caplog):
    probe = SpyProbe(error=RuntimeError("secreto de conexión"))
    client, _ = client_with(probe)
    r = client.get("/health/ready")
    assert r.status_code == 503
    assert "secreto" not in r.text and "RuntimeError" not in r.text
    assert r.json()["error"]["code"] == "NOT_READY"


def test_ready_errors_are_not_logged_with_details(caplog):
    probe = SpyProbe(error=RuntimeError("secreto de conexión"))
    app = create_app(Settings(app_env="dev"))
    logging.getLogger().addHandler(caplog.handler)  # create_app reconfigura el root logger
    caplog.set_level(logging.DEBUG)
    app.dependency_overrides[get_readiness_probe] = lambda: probe
    TestClient(app, raise_server_exceptions=False).get("/health/ready")
    logged = "\n".join(r.getMessage() + str(r.args) for r in caplog.records)
    assert "RuntimeError" in logged and "secreto" not in logged


def test_ready_response_has_security_headers_and_needs_no_authentication():
    client, _ = client_with(SpyProbe(ready=False))
    for path in ("/health/ready", "/health/live"):
        r = client.get(path)
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["x-frame-options"] == "DENY"
        assert r.headers["referrer-policy"] == "no-referrer"


def test_dev_without_database_url_uses_the_fake_probe_and_is_ready():
    client, _ = client_with()
    assert client.get("/health/ready").status_code == 200


def test_with_a_database_url_the_real_probe_reports_503_when_nothing_listens():
    client, _ = client_with(database_url="postgresql://u:p@127.0.0.1:1/db")
    r = client.get("/health/ready")
    assert r.status_code == 503
    assert "127.0.0.1" not in r.text and "u:p" not in r.text


@pytest.mark.parametrize("method", ["post", "put", "delete"])
def test_health_endpoints_only_accept_get(method):
    client, _ = client_with()
    for path in ("/health/live", "/health/ready", "/health"):
        assert getattr(client, method)(path).status_code == 405


def test_openapi_documents_live_and_ready_but_not_the_legacy_alias():
    client, _ = client_with()
    paths = client.get("/openapi.json").json()["paths"]
    assert "/health/live" in paths and "/health/ready" in paths
    assert "/health" not in paths
    assert "503" in paths["/health/ready"]["get"]["responses"]
