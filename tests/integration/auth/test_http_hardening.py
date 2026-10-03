"""Cabeceras, Origin, cookie path, CORS y errores de BD de los endpoints de auth."""

import httpx
import pytest

from tests.integration.auth.conftest import BASE, auth_settings, login, register

pytestmark = pytest.mark.anyio


async def test_auth_responses_have_no_store_cache_control(client):
    """RN-16: éxitos y errores de /auth/* y /users/*."""
    responses = [
        await register(client),
        await register(client),  # 409
        await client.post(f"{BASE}/auth/register", json={}),  # 422
        await login(client),
        await login(client, password="mala-contraseña-123"),  # 401
        await client.post(f"{BASE}/auth/refresh"),
        await client.post(f"{BASE}/auth/refresh", headers={"Cookie": "refresh_token=x"}),  # 401
        await client.post(f"{BASE}/auth/logout"),
        await client.get(f"{BASE}/users/me"),  # 401
    ]
    for r in responses:
        assert r.headers.get("cache-control") == "no-store", (r.request.url, r.status_code)


async def test_refresh_rejects_disallowed_origin(make_env):
    env = make_env(allowed_origins=["https://app.example.com"])
    async with env.client() as c:
        await register(c)
        cookie = (await login(c)).headers["set-cookie"].split(";")[0]
        evil = {"Cookie": cookie, "Origin": "https://evil.example"}

        r = await c.post(f"{BASE}/auth/refresh", headers=evil)
        assert r.status_code == 403 and r.json()["error"]["code"] == "FORBIDDEN"
        r = await c.post(f"{BASE}/auth/logout", headers=evil)
        assert r.status_code == 403
        # Un 403 no consume ni revoca nada: el token legítimo sigue funcionando
        ok = {"Cookie": cookie, "Origin": "https://app.example.com"}
        assert (await c.post(f"{BASE}/auth/refresh", headers=ok)).status_code == 200


async def test_refresh_without_origin_header_is_allowed(client):
    await register(client)
    await login(client)
    assert (await client.post(f"{BASE}/auth/refresh")).status_code == 200  # curl, tests


async def test_null_origin_is_rejected(client):
    r = await client.post(f"{BASE}/auth/refresh", headers={"Origin": "null"})
    assert r.status_code == 403


async def test_dev_allows_localhost_origins_only(client):
    ok = await client.post(f"{BASE}/auth/refresh", headers={"Origin": "http://localhost:3000"})
    assert ok.status_code == 401  # pasa el check de Origin; falla por no haber cookie
    bad = await client.post(f"{BASE}/auth/refresh", headers={"Origin": "http://localhost.evil.com"})
    assert bad.status_code == 403


async def test_refresh_cookie_path_is_configurable(make_env):
    env = make_env(refresh_cookie_path="/api/auth")
    async with env.client() as c:
        await register(c)
        header = (await login(c)).headers["set-cookie"].lower()
        assert "path=/api/auth" in header and "path=/api/v1/auth" not in header
        r = await c.post(f"{BASE}/auth/logout")
        assert "path=/api/auth" in r.headers["set-cookie"].lower()  # borra con el mismo Path


async def test_cors_allows_credentials_and_delete_for_listed_origins(make_env):
    env = make_env(allowed_origins=["https://app.example.com"])
    async with env.client() as c:
        r = await c.options(
            f"{BASE}/users/me",
            headers={
                "Origin": "https://app.example.com",
                "Access-Control-Request-Method": "DELETE",
                "Access-Control-Request-Headers": "authorization",
            },
        )
        assert r.status_code == 200
        assert "DELETE" in r.headers["access-control-allow-methods"]
        assert r.headers["access-control-allow-credentials"] == "true"
        assert r.headers["access-control-allow-origin"] == "https://app.example.com"
        r = await c.options(
            f"{BASE}/users/me",
            headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
        )
        assert "access-control-allow-origin" not in r.headers


async def test_database_unavailable_is_503_without_internal_details(database_url):
    from moveeasy.main import create_app

    dead = "postgresql://secretuser:secretpw@127.0.0.1:1/secretdb"
    app = create_app(auth_settings(dead))
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
            for call in (
                c.post(f"{BASE}/auth/login", json={"email": "a@example.com", "password": "x" * 12}),
                c.post(
                    f"{BASE}/auth/register",
                    json={"email": "a@example.com", "password": "contraseña-larga-123"},
                ),
                c.post(f"{BASE}/auth/refresh", headers={"Cookie": "refresh_token=abc"}),
            ):
                r = await call
                assert r.status_code == 503, r.text
                assert r.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
                for secret in ("secretuser", "secretpw", "secretdb", "127.0.0.1", "asyncpg"):
                    assert secret not in r.text
    finally:
        await app.state.dispose()


async def test_errors_use_the_common_envelope(client):
    r = await client.get(f"{BASE}/users/me")
    assert set(r.json()) == {"error"} and set(r.json()["error"]) == {"code", "message"}
