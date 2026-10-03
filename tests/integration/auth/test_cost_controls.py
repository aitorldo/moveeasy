"""Controles de coste de extremo a extremo (spec 03b): RN-1..RN-7, RN-11, CA-1..CA-5, CA-8."""

import asyncio
from datetime import UTC, datetime

import pytest

from moveeasy.application.errors import VisionProviderUnavailableError
from moveeasy.interfaces.api.dependencies import get_vision_analyzer
from tests.integration.auth.conftest import BASE, bearer, register_and_login
from tests.integration.auth.test_route_protection import PROTECTED_CALLS
from tests.unit.application.fakes import FakeVisionAnalyzer

pytestmark = pytest.mark.anyio
ANALYZE = PROTECTED_CALLS["analyze"]
LOOSE = {"rate_limit_analyze": "1000/minute", "rate_limit_analyze_user": "1000/minute"}
CAP_VALUE = 4321  # valor reconocible: no debe aparecer jamás en una respuesta


def spy(make_env, quota=3, cap=1000, error=None, **extra):
    env = make_env(
        analysis_daily_quota_per_user=quota, analysis_global_daily_cap=cap, **LOOSE, **extra
    )
    analyzer = FakeVisionAnalyzer([], error=error)
    env.app.dependency_overrides[get_vision_analyzer] = lambda: analyzer
    return env, analyzer


async def set_override(sql, email: str, value: int | None) -> None:
    """Solo en tests: en runtime ninguna decisión usa el email (el CLI resuelve el id)."""
    await sql(
        "UPDATE moveeasy.users SET analysis_quota_override = :v WHERE email = :e",
        v=value,
        e=email,
    )


async def counters(sql) -> tuple[int, int]:
    user = await sql("SELECT coalesce(sum(count), 0) FROM moveeasy.usage_counters")
    glob = await sql("SELECT coalesce(sum(count), 0) FROM moveeasy.global_usage_counters")
    return int(user[0][0]), int(glob[0][0])


async def me(client, token):
    return (await client.get(f"{BASE}/users/me", headers=bearer(token))).json()


async def test_override_replaces_the_default_quota(make_env, sql):
    """CA-1: un usuario con override usa el suyo y otro sin override, el valor por defecto."""
    env, _ = spy(make_env, quota=1)
    async with env.client() as c:
        plain = await register_and_login(c, "plain@example.com")
        trusted = await register_and_login(c, "trusted@example.com")
        await set_override(sql, "trusted@example.com", 3)
        assert [(await ANALYZE(c, bearer(plain))).status_code for _ in range(2)] == [200, 429]
        assert [(await ANALYZE(c, bearer(trusted))).status_code for _ in range(4)] == [
            200,
            200,
            200,
            429,
        ]
        assert (await me(c, plain))["analysis_quota"]["limit"] == 1
        assert (await me(c, trusted))["analysis_quota"]["limit"] == 3


@pytest.mark.parametrize("default, override", [(0, None), (5, 0)])
async def test_zero_effective_quota_returns_403_not_enabled_without_touching_counters(
    make_env, sql, default, override
):
    """RN-2, CA-2, caso límite 'override 0': 403, sin contadores ni llamada a Gemini."""
    env, analyzer = spy(make_env, quota=default)
    async with env.client() as c:
        token = await register_and_login(c)
        if override is not None:
            await set_override(sql, "ana@example.com", override)
        r = await ANALYZE(c, bearer(token))
        quota = (await me(c, token))["analysis_quota"]
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "ANALYSIS_NOT_ENABLED"
    assert "details" not in r.json()["error"] and "retry-after" not in r.headers
    assert analyzer.calls == [] and await counters(sql) == (0, 0)
    assert quota["limit"] == 0 and quota["used"] == 0  # el frontend muestra "no habilitado"


async def test_capacity_reached_returns_429_with_retry_after_and_hides_cap(make_env, sql):
    """RN-4: 429 con Retry-After hasta medianoche UTC; la respuesta no revela el tope."""
    env, analyzer = spy(make_env, quota=5, cap=CAP_VALUE)
    today = datetime.now(UTC).date()
    async with env.client() as c:
        token = await register_and_login(c)
        await sql(
            "INSERT INTO moveeasy.global_usage_counters VALUES (:d, 'analysis', :n)",
            d=today,
            n=CAP_VALUE,
        )
        r = await ANALYZE(c, bearer(token))
        quota = await me(c, token)
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "ANALYSIS_CAPACITY_REACHED"
    assert "details" not in r.json()["error"]
    assert 1 <= int(r.headers["retry-after"]) <= 24 * 3600
    assert str(CAP_VALUE) not in r.text and str(CAP_VALUE) not in str(quota)
    assert analyzer.calls == []
    assert (await counters(sql))[0] == 0  # el rechazo no consumió cuota del usuario


async def test_override_user_is_not_affected_by_the_global_cap(make_env, sql):
    """CA-4: con el tope agotado, el usuario con override sigue y no consume el global."""
    env, _ = spy(make_env, quota=5, cap=CAP_VALUE)
    today = datetime.now(UTC).date()
    async with env.client() as c:
        plain = await register_and_login(c, "plain@example.com")
        trusted = await register_and_login(c, "trusted@example.com")
        await set_override(sql, "trusted@example.com", 2)
        await sql(
            "INSERT INTO moveeasy.global_usage_counters VALUES (:d, 'analysis', :n)",
            d=today,
            n=CAP_VALUE,
        )
        assert (await ANALYZE(c, bearer(plain))).status_code == 429
        assert [(await ANALYZE(c, bearer(trusted))).status_code for _ in range(3)] == [
            200,
            200,
            429,
        ]
    assert (await counters(sql))[1] == CAP_VALUE  # el global no se movió


async def test_emergency_mode_only_override_users_can_analyze(make_env, sql):
    """CA-5: ambas variables a 0: sin override, 403; con override, analiza."""
    env, analyzer = spy(make_env, quota=0, cap=0)
    async with env.client() as c:
        plain = await register_and_login(c, "plain@example.com")
        trusted = await register_and_login(c, "trusted@example.com")
        await set_override(sql, "trusted@example.com", 2)
        denied = await ANALYZE(c, bearer(plain))
        ok = await ANALYZE(c, bearer(trusted))
    assert denied.status_code == 403 and denied.json()["error"]["code"] == "ANALYSIS_NOT_ENABLED"
    assert ok.status_code == 200 and len(analyzer.calls) == 1


async def test_global_cap_zero_with_positive_default_is_capacity_reached(make_env, sql):
    env, analyzer = spy(make_env, quota=3, cap=0)
    async with env.client() as c:
        token = await register_and_login(c)
        r = await ANALYZE(c, bearer(token))
    assert r.status_code == 429 and r.json()["error"]["code"] == "ANALYSIS_CAPACITY_REACHED"
    assert analyzer.calls == [] and await counters(sql) == (0, 0)


async def test_global_cap_is_enforced_under_concurrency_over_http(make_env, sql):
    """CA-3: ni con peticiones concurrentes de varios usuarios se supera el tope."""
    env, analyzer = spy(make_env, quota=10, cap=3)
    async with env.client() as c:
        tokens = [await register_and_login(c, f"u{i}@example.com") for i in range(4)]
    clients = [env.client() for _ in range(4)]
    try:
        results = await asyncio.wait_for(
            asyncio.gather(*(ANALYZE(clients[i % 4], bearer(tokens[i % 4])) for i in range(12))),
            timeout=60,
        )
    finally:
        await asyncio.gather(*(x.aclose() for x in clients))
    assert sorted(r.status_code for r in results) == [200] * 3 + [429] * 9
    assert {r.json()["error"]["code"] for r in results if r.status_code == 429} == {
        "ANALYSIS_CAPACITY_REACHED"
    }
    assert len(analyzer.calls) == 3 and await counters(sql) == (3, 3)


async def test_provider_unavailable_refunds_both_counters_over_http(make_env, sql):
    """RN-5: VISION_UNAVAILABLE devuelve ambas unidades; TIMEOUT sigue consumiendo (spec 03)."""
    env, _ = spy(make_env, quota=3, cap=10, error=VisionProviderUnavailableError())
    async with env.client() as c:
        token = await register_and_login(c)
        r = await ANALYZE(c, bearer(token))
    assert r.status_code == 503 and await counters(sql) == (0, 0)


async def test_lowering_limit_below_usage_rejects_without_negative_counters(make_env, sql):
    """RN-7: se baja el límite (otro arranque de la app) por debajo de lo ya consumido."""
    first, _ = spy(make_env, quota=5, cap=1000)
    async with first.client() as c:
        token = await register_and_login(c)
        assert [(await ANALYZE(c, bearer(token))).status_code for _ in range(3)] == [200] * 3
    second, _ = spy(make_env, quota=2, cap=1000)
    async with second.client() as c:
        r = await ANALYZE(c, bearer(token))
        quota = (await me(c, token))["analysis_quota"]
    assert r.status_code == 429 and r.json()["error"]["code"] == "QUOTA_EXCEEDED"
    assert quota["limit"] == 2 and quota["used"] == 3
    assert await counters(sql) == (3, 3)


async def test_users_me_reports_effective_limit_and_hides_cap_and_override(make_env, sql):
    """RN-11, CA-8: límite efectivo; ni el tope global ni la existencia de override se exponen."""
    env, _ = spy(make_env, quota=5, cap=CAP_VALUE)
    async with env.client() as c:
        token = await register_and_login(c)
        before = await me(c, token)
        await set_override(sql, "ana@example.com", 9)
        after = await me(c, token)
    assert before["analysis_quota"]["limit"] == 5 and after["analysis_quota"]["limit"] == 9
    assert set(after) == set(before) == {"id", "email", "created_at", "analysis_quota"}
    assert set(after["analysis_quota"]) == {"limit", "used", "resets_at"}
    assert str(CAP_VALUE) not in str(before) + str(after) and "override" not in str(after).lower()
