import pytest
from fastapi.testclient import TestClient

from moveeasy.infrastructure.config import Settings
from moveeasy.main import create_app


def client_for(**env) -> TestClient:
    return TestClient(create_app(Settings(_env_file=None, **env)), raise_server_exceptions=False)


@pytest.fixture
def client() -> TestClient:
    return client_for(app_env="test")


def test_a1_health_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "version": "0.1.0", "environment": "test"}


def test_health_reports_configured_version_and_env():
    r = client_for(app_env="production", app_version="9.9.9").get("/health")
    assert r.json() == {"status": "ok", "version": "9.9.9", "environment": "production"}


def test_unknown_route_is_json_404_without_trace(client):
    r = client.get("/nope")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/json")
    assert "Traceback" not in r.text


def test_method_not_allowed_on_health(client):
    r = client.post("/health")
    assert r.status_code == 405
    assert r.headers["content-type"].startswith("application/json")


def test_a4_security_headers_on_ok_and_error_responses(client):
    for r in (client.get("/health"), client.get("/nope"), client.post("/health")):
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["x-frame-options"] == "DENY"
        assert r.headers["referrer-policy"] == "no-referrer"


def test_a3_docs_disabled_in_production():
    c = client_for(app_env="production")
    assert c.get("/docs").status_code == 404
    assert c.get("/openapi.json").status_code == 404


def test_docs_enabled_outside_production(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_unhandled_error_returns_generic_500_without_trace():
    app = create_app(Settings(_env_file=None, app_env="test"))

    @app.get("/boom")
    def boom():
        raise RuntimeError("secret internal detail")

    r = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert r.status_code == 500
    assert r.json() == {
        "error": {"code": "INTERNAL_ERROR", "message": "Error interno del servidor."}
    }
    assert "secret internal detail" not in r.text
    assert r.headers["x-content-type-options"] == "nosniff"


def test_cors_only_for_explicit_origins():
    c = client_for(app_env="test", allowed_origins=["https://ok.example"])
    ok = c.get("/health", headers={"Origin": "https://ok.example"})
    bad = c.get("/health", headers={"Origin": "https://evil.example"})
    assert ok.headers["access-control-allow-origin"] == "https://ok.example"
    assert "access-control-allow-origin" not in bad.headers


def test_no_cors_by_default(client):
    r = client.get("/health", headers={"Origin": "https://x.example"})
    assert "access-control-allow-origin" not in r.headers


def test_unknown_route_uses_common_error_format(client):
    r = client.get("/nope")
    assert r.json() == {"error": {"code": "NOT_FOUND", "message": "Recurso no encontrado."}}


def test_method_not_allowed_uses_common_error_format_and_keeps_allow_header(client):
    r = client.post("/health")
    assert r.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert "GET" in r.headers["allow"]
