import pytest
from fastapi.testclient import TestClient

from moveeasy.infrastructure.config import Settings
from moveeasy.main import create_app
from tests.settings_helpers import FAKE_ORIGIN, pro_kwargs


def client_for(**env) -> TestClient:
    if env.get("app_env") == "pro":
        env = pro_kwargs(**env)  # pro exige DATABASE_URL, GEMINI_API_KEY y ALLOWED_ORIGINS
    return TestClient(create_app(Settings(**env)), raise_server_exceptions=False)


@pytest.fixture
def client() -> TestClient:
    return client_for(app_env="dev")


def test_a1_health_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "version": "0.1.0", "environment": "dev"}


def test_health_reports_configured_version_and_env():
    r = client_for(app_env="pro", app_version="9.9.9").get("/health")
    assert r.json() == {"status": "ok", "version": "9.9.9", "environment": "pro"}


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


def test_a3_docs_disabled_in_pro():
    c = client_for(app_env="pro")
    assert c.get("/docs").status_code == 404
    assert c.get("/openapi.json").status_code == 404


def test_docs_enabled_in_dev(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_unhandled_error_returns_generic_500_without_trace():
    app = create_app(Settings(_env_file=None, app_env="dev"))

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
    c = client_for(app_env="dev", allowed_origins=["https://ok.example"])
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


# --- CORS por entorno (spec deployment §3) -----------------------------------------------------


def preflight(client, origin):
    return client.options(
        "/health",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )


def test_dev_allows_localhost_on_any_port_and_nothing_else():
    c = client_for(app_env="dev")
    for origin in (
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:8080",
        "http://localhost",
    ):
        assert (
            c.get("/health", headers={"Origin": origin}).headers["access-control-allow-origin"]
            == origin
        )
    for origin in (
        "https://evil.example",
        "http://localhost.evil.example",
        "http://evil.example:3000",
        "null",
    ):
        assert (
            "access-control-allow-origin"
            not in c.get("/health", headers={"Origin": origin}).headers
        )


def test_dev_also_allows_the_explicit_origins():
    c = client_for(app_env="dev", allowed_origins=["https://staging.example"])
    r = c.get("/health", headers={"Origin": "https://staging.example"})
    assert r.headers["access-control-allow-origin"] == "https://staging.example"


def test_cors_rejects_unlisted_origin_in_pro():
    c = client_for(app_env="pro")
    assert (
        c.get("/health", headers={"Origin": FAKE_ORIGIN}).headers["access-control-allow-origin"]
        == FAKE_ORIGIN
    )
    for origin in ("https://evil.example", "http://localhost:3000", "http://127.0.0.1:3000"):
        assert (
            "access-control-allow-origin"
            not in c.get("/health", headers={"Origin": origin}).headers
        )
        assert "access-control-allow-origin" not in preflight(c, origin).headers


def test_pro_allows_localhost_only_when_it_is_listed_explicitly():
    c = client_for(app_env="pro", allowed_origins=["http://localhost:3000"])
    assert (
        c.get("/health", headers={"Origin": "http://localhost:3000"}).headers[
            "access-control-allow-origin"
        ]
        == "http://localhost:3000"
    )
    assert (
        "access-control-allow-origin"
        not in c.get("/health", headers={"Origin": "http://localhost:4000"}).headers
    )


def test_cors_never_answers_with_a_wildcard():
    for env in ("dev", "pro"):
        r = client_for(app_env=env).get("/health", headers={"Origin": "http://localhost:3000"})
        assert r.headers.get("access-control-allow-origin") != "*"
