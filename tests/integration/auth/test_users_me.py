"""GET /users/me y el control de acceso por token (spec 03, RN-4, CA-5)."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from tests.integration.auth.conftest import (
    BASE,
    FAKE_JWT_SECRET,
    bearer,
    register_and_login,
)

pytestmark = pytest.mark.anyio
URL = f"{BASE}/users/me"


def forge(sub: str, **overrides) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": sub,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=15)).timestamp()),
        "iss": "moveeasy",
        "aud": "moveeasy-api",
        "type": "access",
    }
    claims.update(overrides)
    return jwt.encode(claims, FAKE_JWT_SECRET, algorithm="HS256")


async def test_me_returns_the_authenticated_user_without_secrets(client):
    token = await register_and_login(client)
    r = await client.get(URL, headers=bearer(token))
    assert r.status_code == 200
    body = r.json()
    assert {"id", "email", "created_at"} <= set(body)
    assert body["email"] == "ana@example.com"
    assert "password" not in r.text.lower() and "argon2" not in r.text


async def test_me_without_token_is_401_with_www_authenticate(client):
    r = await client.get(URL)
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"
    assert r.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.parametrize(
    "header",
    ["Bearer", "Bearer ", "Bearer basura", "Basic YTpi", "bearer", "Token abc", "Bearer a b"],
)
async def test_me_with_malformed_authorization_is_401(client, header):
    r = await client.get(URL, headers={"Authorization": header})
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"


async def test_me_rejects_forged_expired_and_wrong_claims_tokens(client):
    token = await register_and_login(client)
    sub = (await client.get(URL, headers=bearer(token))).json()["id"]
    bad = [
        jwt.encode({"sub": sub, "type": "access"}, None, algorithm="none"),  # alg=none
        forge(sub, aud="otra"),
        forge(sub, iss="otro"),
        forge(sub, exp=int((datetime.now(UTC) - timedelta(minutes=1)).timestamp())),
        forge(sub, type="refresh"),
        token[:-3] + ("AAA" if not token.endswith("AAA") else "BBB"),  # firma alterada
        jwt.encode({"sub": sub}, "otro-secreto-" * 6, algorithm="HS256"),  # firmado con otra clave
    ]
    for t in bad:
        r = await client.get(URL, headers=bearer(t))
        assert r.status_code == 401, t


async def test_deleted_user_token_gets_401_not_500(client, sql):
    token = await register_and_login(client)
    await sql("DELETE FROM moveeasy.users")
    r = await client.get(URL, headers=bearer(token))
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHORIZED"


async def test_inactive_user_token_gets_401(client, sql):
    token = await register_and_login(client)
    await sql("UPDATE moveeasy.users SET is_active = false")
    assert (await client.get(URL, headers=bearer(token))).status_code == 401


async def test_user_data_is_isolated_between_users(env):
    async with env.client() as a, env.client() as b:
        ta = await register_and_login(a, "a@example.com")
        tb = await register_and_login(b, "b@example.com")
        assert (await a.get(URL, headers=bearer(ta))).json()["email"] == "a@example.com"
        assert (await b.get(URL, headers=bearer(tb))).json()["email"] == "b@example.com"
