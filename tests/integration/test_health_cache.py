"""/health/ready de punta a punta: la BD recibe como mucho 1 conexión por TTL (RN-14)."""

import asyncio

import asyncpg
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from moveeasy.infrastructure.config import Settings
from moveeasy.infrastructure.readiness import CachedReadinessProbe, PostgresReadinessProbe
from moveeasy.main import create_app
from tests.settings_helpers import FAKE_DATABASE_URL


class FakeConnection:
    async def fetchval(self, query):
        return 1

    async def close(self, *, timeout=None):
        return None

    def terminate(self):
        return None


def app_with_database(monkeypatch, connect):
    monkeypatch.setattr(asyncpg, "connect", connect)
    return create_app(Settings(app_env="dev", database_url=SecretStr(FAKE_DATABASE_URL)))


def test_the_probe_wired_for_a_real_database_is_cached_around_postgres(monkeypatch):
    app = app_with_database(monkeypatch, None)
    probe = app.state.readiness_probe
    assert isinstance(probe, CachedReadinessProbe)
    assert isinstance(probe._inner, PostgresReadinessProbe)


def test_a_hundred_ready_calls_open_a_single_connection(monkeypatch):
    connects = []

    async def connect(dsn, **kwargs):
        connects.append(dsn)
        return FakeConnection()

    client = TestClient(app_with_database(monkeypatch, connect))
    codes = {client.get("/health/ready").status_code for _ in range(100)}
    assert codes == {200}
    assert len(connects) == 1


def test_a_hundred_calls_with_the_db_down_open_a_single_connection_attempt(monkeypatch):
    connects = []

    async def connect(dsn, **kwargs):
        connects.append(dsn)
        raise ConnectionRefusedError("no hay nadie")

    client = TestClient(app_with_database(monkeypatch, connect), raise_server_exceptions=False)
    codes = {client.get("/health/ready").status_code for _ in range(100)}
    assert codes == {503}
    assert len(connects) == 1


def test_after_the_ttl_the_database_is_queried_again(monkeypatch):
    connects = []

    async def connect(dsn, **kwargs):
        connects.append(dsn)
        return FakeConnection()

    app = app_with_database(monkeypatch, connect)
    clock = {"now": 100.0}
    app.state.readiness_probe._clock = lambda: clock["now"]
    client = TestClient(app)
    client.get("/health/ready")
    client.get("/health/ready")
    assert len(connects) == 1
    clock["now"] += 5.01
    client.get("/health/ready")
    assert len(connects) == 2


def test_concurrent_requests_through_the_app_share_one_query(monkeypatch):
    import httpx

    connects = []

    async def connect(dsn, **kwargs):
        connects.append(dsn)
        await asyncio.sleep(0.05)
        return FakeConnection()

    app = app_with_database(monkeypatch, connect)

    async def hammer():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await asyncio.gather(*(client.get("/health/ready") for _ in range(50)))

    responses = asyncio.run(hammer())
    assert {r.status_code for r in responses} == {200}
    assert len(connects) == 1


def test_the_response_never_carries_error_details(monkeypatch):
    async def connect(dsn, **kwargs):
        raise asyncpg.InvalidPasswordError("password authentication failed for user moveeasy")

    client = TestClient(app_with_database(monkeypatch, connect), raise_server_exceptions=False)
    response = client.get("/health/ready")
    assert response.status_code == 503
    for forbidden in ("moveeasy", "password", "InvalidPassword", "db.example.invalid", "asyncpg"):
        assert forbidden not in response.text


def test_live_never_touches_the_database(monkeypatch):
    async def connect(dsn, **kwargs):
        raise AssertionError("/health/live no debe abrir conexiones")

    client = TestClient(app_with_database(monkeypatch, connect))
    for _ in range(20):
        assert client.get("/health/live").status_code == 200
        assert client.get("/health").status_code == 200


@pytest.mark.parametrize("path", ["/health/ready"])
def test_ready_has_no_authentication_and_security_headers(monkeypatch, path):
    async def connect(dsn, **kwargs):
        return FakeConnection()

    r = TestClient(app_with_database(monkeypatch, connect)).get(path)
    assert r.headers["x-content-type-options"] == "nosniff"
