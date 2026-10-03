"""Registro, login, refresh, logout y /users/me de extremo a extremo (spec 03, CA-1, CA-4)."""

import asyncio
import hashlib

import pytest

from tests.integration.auth.conftest import (
    BASE,
    PASSWORD,
    bearer,
    login,
    register,
)

pytestmark = pytest.mark.anyio


def refresh_cookie(response) -> str:
    (header,) = [
        h for h in response.headers.get_list("set-cookie") if h.startswith("refresh_token=")
    ]
    return header


async def test_login_refresh_logout_flow(client):
    """CA-1: registro, login, recurso protegido, refresh y logout contra Postgres real."""
    r = await register(client)
    assert r.status_code == 201
    assert set(r.json()) == {"id", "email"} and r.json()["email"] == "ana@example.com"

    r = await login(client)
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == 15 * 60
    assert "refresh" not in str(body).lower()  # el refresh solo viaja en la cookie
    access = body["access_token"]

    me = await client.get(f"{BASE}/users/me", headers=bearer(access))
    assert me.status_code == 200 and me.json()["email"] == "ana@example.com"

    r = await client.post(f"{BASE}/auth/refresh")
    assert r.status_code == 200
    assert (
        await client.get(f"{BASE}/users/me", headers=bearer(r.json()["access_token"]))
    ).status_code == 200

    r = await client.post(f"{BASE}/auth/logout")
    assert r.status_code == 204 and r.content == b""
    assert (await client.post(f"{BASE}/auth/refresh")).status_code == 401  # sesión revocada


async def test_refresh_cookie_attributes(env, client):
    await register(client)
    header = refresh_cookie(await login(client)).lower()
    assert "httponly" in header and "samesite=lax" in header
    assert "path=/api/v1/auth" in header
    assert f"max-age={7 * 24 * 3600}" in header
    assert "secure" not in header  # solo en pro (RN-13)


async def test_refresh_token_is_stored_only_hashed(client, sql):
    await register(client)
    cookie_value = refresh_cookie(await login(client)).split(";")[0].split("=", 1)[1]
    rows = await sql("SELECT token_hash FROM moveeasy.refresh_tokens")
    assert [r[0] for r in rows] == [hashlib.sha256(cookie_value.encode()).hexdigest()]
    assert cookie_value not in str(rows)


async def test_register_duplicate_email_case_insensitive_is_409(client):
    assert (await register(client, "Ana@Example.com")).status_code == 201
    r = await register(client, "ANA@example.COM")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"


async def test_register_concurrent_same_email_one_201_one_409(make_env):
    env = make_env(rate_limit_register="100/hour")  # que el límite por IP no interfiera
    async with env.client() as a, env.client() as b:
        results = await asyncio.gather(
            *(register(c, "carrera@example.com") for c in (a, b, a, b, a, b))
        )
    codes = sorted(r.status_code for r in results)
    assert codes == [201] + [409] * 5  # nunca un 500


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "no-es-email", "password": PASSWORD},
        {"email": "ana@example.com", "password": "corta"},
        {"email": "ana@example.com", "password": "x" * 129},
        {"email": "ana@example.com", "password": " " * 20},
        {"email": "ana@example.com", "password": "password1234"},
        {"email": "ana@example.com", "password": "ana@example.com"},
        {"email": "ana@example.com"},
        {},
        {"email": 5, "password": PASSWORD},
    ],
)
async def test_register_validation_errors_are_422_and_generic(client, payload):
    r = await client.post(f"{BASE}/auth/register", json=payload)
    assert r.status_code == 422
    assert r.json() == {
        "error": {"code": "VALIDATION_ERROR", "message": "La solicitud no es válida."}
    }


async def test_register_response_never_contains_password_or_hash(client):
    r = await register(client)
    assert PASSWORD not in r.text and "argon2" not in r.text and "password" not in r.text.lower()


async def test_login_failures_are_indistinguishable(client):
    await register(client)
    wrong_pw = await login(client, password="otra-contraseña-123")
    unknown = await login(client, email="nadie@example.com")
    malformed = await login(client, email="no-es-email")
    for r in (wrong_pw, unknown, malformed):
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "INVALID_CREDENTIALS"
        assert "set-cookie" not in r.headers
    assert wrong_pw.json() == unknown.json() == malformed.json()


async def test_inactive_user_cannot_login_nor_refresh(client, sql):
    await register(client)
    assert (await login(client)).status_code == 200
    await sql("UPDATE moveeasy.users SET is_active = false")
    assert (await login(client)).status_code == 401
    r = await client.post(f"{BASE}/auth/refresh")
    assert r.status_code == 401


async def test_refresh_without_or_with_garbage_cookie_is_401_and_clears_it(env):
    async with env.client() as c:
        r = await c.post(f"{BASE}/auth/refresh")
        assert r.status_code == 401 and r.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"
        r = await c.post(f"{BASE}/auth/refresh", headers={"Cookie": "refresh_token=basura"})
        assert r.status_code == 401
        assert "max-age=0" in refresh_cookie(r).lower()  # cookie borrada


async def test_refresh_rotates_the_cookie(client):
    await register(client)
    first = refresh_cookie(await login(client)).split(";")[0]
    second = refresh_cookie(await client.post(f"{BASE}/auth/refresh")).split(";")[0]
    assert first != second


async def test_refresh_reuse_revokes_family_and_requires_new_login(env):
    """CA-4."""
    async with env.client() as c:
        await register(c)
        first = refresh_cookie(await login(c)).split(";")[0]
        r = await c.post(f"{BASE}/auth/refresh")  # rota: `first` queda usado
        assert r.status_code == 200
        second = refresh_cookie(r).split(";")[0]

        stolen = await c.post(f"{BASE}/auth/refresh", headers={"Cookie": first})  # reutilización
        assert stolen.status_code == 401
        legit = await c.post(f"{BASE}/auth/refresh", headers={"Cookie": second})  # familia muerta
        assert legit.status_code == 401

        assert (await login(c)).status_code == 200  # nuevo login: sesión nueva


async def test_concurrent_refresh_with_same_token_revokes_family(env, sql):
    async with env.client() as c:
        await register(c)
        cookie = refresh_cookie(await login(c)).split(";")[0]
    async with env.client() as a, env.client() as b:
        results = await asyncio.gather(
            *(
                x.post(f"{BASE}/auth/refresh", headers={"Cookie": cookie})
                for x in (a, b, a, b, a, b)
            )
        )
    assert sorted(r.status_code for r in results) == [200] + [401] * 5
    alive = await sql(
        "SELECT count(*) FROM moveeasy.refresh_tokens WHERE used_at IS NULL AND revoked_at IS NULL"
    )
    assert alive[0][0] == 0  # RN-5/RN-18: ni el token del ganador sobrevive


async def test_logout_is_idempotent_and_clears_the_cookie(client):
    r = await client.post(f"{BASE}/auth/logout")  # sin cookie
    assert r.status_code == 204
    await register(client)
    await login(client)
    r = await client.post(f"{BASE}/auth/logout")
    assert r.status_code == 204 and "max-age=0" in refresh_cookie(r).lower()
    assert (await client.post(f"{BASE}/auth/logout")).status_code == 204


async def test_logout_with_garbage_cookie_is_204(client):
    r = await client.post(f"{BASE}/auth/logout", headers={"Cookie": "refresh_token=basura"})
    assert r.status_code == 204
