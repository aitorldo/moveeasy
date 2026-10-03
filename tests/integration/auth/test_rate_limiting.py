"""Rate limiting de auth y análisis (spec 03, RN-9, RN-10, CA-7)."""

import asyncio

import pytest

from tests.integration.auth.conftest import (
    BASE,
    PASSWORD,
    bearer,
    login,
    register,
    register_and_login,
)

pytestmark = pytest.mark.anyio


def assert_rate_limited(response) -> int:
    assert response.status_code == 429, response.text
    assert response.json()["error"]["code"] == "RATE_LIMITED"
    retry_after = int(response.headers["retry-after"])
    assert retry_after >= 1
    if "/auth/" in str(response.request.url):
        assert response.headers["cache-control"] == "no-store"
    return retry_after


async def test_login_rate_limit_returns_429_with_retry_after(client):
    """CA-7: el 6.º login fallido seguido da 429, aunque la contraseña sea correcta."""
    await register(client)
    for _ in range(5):
        assert (await login(client, password="mala-contraseña-123")).status_code == 401
    sixth = await login(client, password="mala-contraseña-123")
    assert_rate_limited(sixth)
    # La contraseña correcta tampoco entra mientras dure el bloqueo (no es un oráculo)
    assert_rate_limited(await login(client, password=PASSWORD))


async def test_login_limit_is_per_email_and_ip(client):
    await register(client)
    await register(client, "otra@example.com")
    for _ in range(5):
        await login(client, password="mala-contraseña-123")
    assert (await login(client, "otra@example.com")).status_code == 200  # otro email: libre


async def test_a_successful_login_resets_the_failure_counter(client):
    await register(client)
    for _ in range(4):
        await login(client, password="mala-contraseña-123")
    assert (await login(client)).status_code == 200
    for _ in range(5):  # otra vez 5 fallos permitidos
        assert (await login(client, password="mala-contraseña-123")).status_code == 401
    assert_rate_limited(await login(client))


async def test_email_comparison_ignores_case_and_spaces(client):
    await register(client)
    for variant in (
        "ANA@example.com",
        " ana@example.com",
        "Ana@Example.com",
        "ana@EXAMPLE.com",
        "aNa@example.com",
    ):
        assert (await login(client, variant, "mala-contraseña-123")).status_code == 401
    assert_rate_limited(await login(client, "ana@example.com"))  # misma cuenta: mismo cupo


async def test_concurrent_burst_cannot_exceed_the_failure_limit(client):
    await register(client)
    results = await asyncio.gather(
        *(login(client, password="mala-contraseña-123") for _ in range(30))
    )
    codes = [r.status_code for r in results]
    assert codes.count(401) == 5 and codes.count(429) == 25


async def test_login_ip_aggregate_limit_blocks_rotating_emails(make_env):
    env = make_env(rate_limit_login_ip="4/15 minutes")
    async with env.client() as c:
        for i in range(4):
            assert (await login(c, f"victima{i}@example.com", "x" * 14)).status_code == 401
        assert_rate_limited(await login(c, "otra-victima@example.com", "x" * 14))
    async with env.client(peer=("203.0.113.77", 1)) as other_ip:  # otra IP: no afectada
        assert (await login(other_ip, "victima0@example.com", "x" * 14)).status_code == 401


async def test_untrusted_x_forwarded_for_is_ignored(make_env):
    env = make_env(rate_limit_register="1/hour")  # TRUSTED_PROXY_HOPS = 0 por defecto
    async with env.client() as c:
        first = await c.post(
            f"{BASE}/auth/register",
            json={"email": "a1@example.com", "password": PASSWORD},
            headers={"X-Forwarded-For": "6.6.6.1"},
        )
        second = await c.post(
            f"{BASE}/auth/register",
            json={"email": "a2@example.com", "password": PASSWORD},
            headers={"X-Forwarded-For": "6.6.6.2"},  # cambiar la cabecera no evade el límite
        )
    assert first.status_code == 201
    assert_rate_limited(second)


async def test_trusted_x_forwarded_for_separates_clients(make_env):
    env = make_env(rate_limit_register="1/hour", trusted_proxy_hops=1)
    async with env.client() as c:
        statuses = []
        for i, client_ip in enumerate(("203.0.113.1", "203.0.113.2", "203.0.113.1")):
            r = await c.post(
                f"{BASE}/auth/register",
                json={"email": f"u{i}@example.com", "password": PASSWORD},
                # lo de la izquierda lo escribe el cliente y se ignora; manda el último (el proxy)
                headers={"X-Forwarded-For": f"9.9.9.{i}, {client_ip}"},
            )
            statuses.append(r.status_code)
    assert statuses == [201, 201, 429]


async def test_register_rate_limit_per_ip(make_env):
    env = make_env(rate_limit_register="2/hour")
    async with env.client() as c:
        codes = [(await register(c, f"u{i}@example.com")).status_code for i in range(3)]
        assert codes == [201, 201, 429]
        assert_rate_limited(await register(c, "u9@example.com"))


async def test_register_limit_counts_invalid_requests_too(make_env):
    env = make_env(rate_limit_register="2/hour")
    async with env.client() as c:
        for _ in range(2):
            assert (await c.post(f"{BASE}/auth/register", json={})).status_code == 422
        assert_rate_limited(await register(c))  # el cupo ya se gastó antes de validar


async def test_refresh_rate_limit_per_ip(make_env):
    env = make_env(rate_limit_refresh="2/minute")
    async with env.client() as c:
        await register(c)
        await login(c)
        codes = [(await c.post(f"{BASE}/auth/refresh")).status_code for _ in range(3)]
    assert codes[:2] == [200, 200] and codes[2] == 429


async def test_auth_bodies_are_size_limited(client):
    big = {"email": "a@example.com", "password": "x" * 40_000}
    for path in ("register", "login"):
        r = await client.post(f"{BASE}/auth/{path}", json=big)
        assert r.status_code == 413 and r.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


async def test_analyze_limit_is_per_user_not_per_ip(make_env):
    from tests.integration.auth.test_route_protection import PROTECTED_CALLS

    env = make_env(rate_limit_analyze_user="2/minute", rate_limit_analyze="1000/minute")
    async with env.client() as a, env.client() as b:  # misma IP, dos usuarios
        ta = await register_and_login(a, "a@example.com")
        tb = await register_and_login(b, "b@example.com")
        call = PROTECTED_CALLS["analyze"]
        assert [(await call(a, bearer(ta))).status_code for _ in range(2)] == [200, 200]
        assert_rate_limited(await call(a, bearer(ta)))
        assert (await call(b, bearer(tb))).status_code == 200  # el otro usuario no se ve afectado
