"""DELETE /users/me (spec 03, RN-14)."""

import logging

import pytest

from tests.integration.auth.conftest import (
    BASE,
    PASSWORD,
    bearer,
    login,
    register,
    register_and_login,
)
from tests.integration.auth.test_route_protection import PROTECTED_CALLS

pytestmark = pytest.mark.anyio
URL = f"{BASE}/users/me"


def delete(client, token, password=PASSWORD):
    return client.request("DELETE", URL, json={"password": password}, headers=bearer(token))


async def count(sql, table):
    return (await sql(f"SELECT count(*) FROM moveeasy.{table}"))[0][0]  # noqa: S608 - tabla fija


async def test_delete_account_requires_password_and_cascades(make_env, sql):
    env = make_env(rate_limit_analyze="1000/minute", rate_limit_analyze_user="1000/minute")
    async with env.client() as a, env.client() as b:
        ta = await register_and_login(a, "a@example.com")
        tb = await register_and_login(b, "b@example.com")
        await PROTECTED_CALLS["analyze"](a, bearer(ta))  # deja una fila en usage_counters
        await PROTECTED_CALLS["analyze"](b, bearer(tb))
        assert await count(sql, "usage_counters") == 2 and await count(sql, "refresh_tokens") == 2

        # Sin contraseña / con contraseña incorrecta / sin token: no se borra nada
        assert (await a.request("DELETE", URL, headers=bearer(ta))).status_code == 422
        wrong = await delete(a, ta, "otra-contraseña-123")
        assert wrong.status_code == 403 and wrong.json()["error"]["code"] == "FORBIDDEN"
        assert "otra-contraseña" not in wrong.text
        assert (await a.request("DELETE", URL, json={"password": PASSWORD})).status_code == 401
        assert await count(sql, "users") == 2

        ok = await delete(a, ta)
        assert ok.status_code == 204 and ok.content == b""
        assert "max-age=0" in ok.headers["set-cookie"].lower()  # cookie de refresh borrada
        assert ok.headers["cache-control"] == "no-store"

        # Solo desaparece lo de A; lo de B queda intacto
        assert await count(sql, "users") == 1 and await count(sql, "refresh_tokens") == 1
        assert await count(sql, "usage_counters") == 1
        assert (await b.get(URL, headers=bearer(tb))).status_code == 200

        # A ya no puede hacer nada con lo que tenía
        assert (await login(a, "a@example.com")).status_code == 401
        assert (await a.post(f"{BASE}/auth/refresh")).status_code == 401
        assert (await a.get(URL, headers=bearer(ta))).status_code == 401  # token vivo, usuario no
        assert (await delete(a, ta)).status_code == 401


async def test_the_email_can_be_registered_again_after_deletion(client):
    token = await register_and_login(client)
    assert (await delete(client, token)).status_code == 204
    assert (await register(client)).status_code == 201


async def test_delete_password_guessing_is_rate_limited(client):
    token = await register_and_login(client)
    for _ in range(5):
        assert (await delete(client, token, "mala-contraseña-123")).status_code == 403
    blocked = await delete(client, token, PASSWORD)  # ni la correcta entra
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) >= 1


async def test_account_deletion_is_logged_without_secrets(env, caplog):
    caplog.set_level(logging.INFO)
    async with env.client() as c:
        token = await register_and_login(c)
        await delete(c, token)
    lines = [r.getMessage() for r in caplog.records if r.name == "moveeasy.security"]
    assert any("event=account_deleted" in line and "user_id=" in line for line in lines)
    assert PASSWORD not in "\n".join(lines)
