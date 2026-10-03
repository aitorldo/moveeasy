"""Cuota diaria de análisis de extremo a extremo (spec 03, RN-17, CA-14, CA-15)."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from moveeasy.application.errors import (
    InvalidVisionResponseError,
    VisionProviderTimeoutError,
    VisionProviderUnavailableError,
)
from moveeasy.interfaces.api.dependencies import get_vision_analyzer
from tests.integration.auth.conftest import BASE, bearer, register_and_login
from tests.integration.auth.test_route_protection import PROTECTED_CALLS
from tests.unit.application.auth_fakes import FixedClock
from tests.unit.application.fakes import FakeVisionAnalyzer

pytestmark = pytest.mark.anyio
ANALYZE = PROTECTED_CALLS["analyze"]
# Que los límites de ritmo no interfieran: aquí se prueba la cuota diaria
LOOSE = {"rate_limit_analyze": "1000/minute", "rate_limit_analyze_user": "1000/minute"}


def spy(make_env, quota=3, error=None, **extra):
    env = make_env(analysis_daily_quota_per_user=quota, **LOOSE, **extra)
    analyzer = FakeVisionAnalyzer([], error=error)
    env.app.dependency_overrides[get_vision_analyzer] = lambda: analyzer
    return env, analyzer


async def quota_of(client, token):
    return (await client.get(f"{BASE}/users/me", headers=bearer(token))).json()["analysis_quota"]


async def test_users_me_reports_quota(make_env):
    env, _ = spy(make_env, quota=5)
    async with env.client() as c:
        token = await register_and_login(c)
        q = await quota_of(c, token)
        assert (q["limit"], q["used"]) == (5, 0)
        reset = datetime.fromisoformat(q["resets_at"].replace("Z", "+00:00"))
        now = datetime.now(UTC)
        assert reset.utcoffset() == timedelta(0) and now < reset <= now + timedelta(days=1)
        assert (reset.hour, reset.minute, reset.second) == (0, 0, 0)  # medianoche UTC
        await ANALYZE(c, bearer(token))
        assert (await quota_of(c, token))["used"] == 1


async def test_quota_exhausted_returns_429_and_skips_provider(make_env):
    env, analyzer = spy(make_env, quota=2)
    async with env.client() as c:
        token = await register_and_login(c)
        assert [(await ANALYZE(c, bearer(token))).status_code for _ in range(2)] == [200, 200]
        r = await ANALYZE(c, bearer(token))
    assert r.status_code == 429
    error = r.json()["error"]
    assert error["code"] == "QUOTA_EXCEEDED"
    assert set(error["details"]) == {"limit", "used", "resets_at"}  # solo datos de cuota
    assert (error["details"]["limit"], error["details"]["used"]) == (2, 2)
    retry_after = int(r.headers["retry-after"])
    assert 1 <= retry_after <= 24 * 3600
    reset = datetime.fromisoformat(error["details"]["resets_at"].replace("Z", "+00:00"))
    assert abs((reset - datetime.now(UTC)).total_seconds() - retry_after) <= 2
    assert len(analyzer.calls) == 2  # Gemini no se llamó la 3.ª vez


async def test_quota_is_enforced_under_concurrency(make_env):
    """CA-14: ni con peticiones concurrentes se supera el límite."""
    env, analyzer = spy(make_env, quota=3)
    async with env.client() as c:
        token = await register_and_login(c)
    clients = [env.client() for _ in range(5)]
    try:
        results = await asyncio.gather(*(ANALYZE(clients[i % 5], bearer(token)) for i in range(15)))
    finally:
        await asyncio.gather(*(x.aclose() for x in clients))
    codes = sorted(r.status_code for r in results)
    assert codes == [200] * 3 + [429] * 12
    assert len(analyzer.calls) == 3


async def test_quota_is_per_user(make_env):
    env, _ = spy(make_env, quota=1)
    async with env.client() as a, env.client() as b:
        ta = await register_and_login(a, "a@example.com")
        tb = await register_and_login(b, "b@example.com")
        assert (await ANALYZE(a, bearer(ta))).status_code == 200
        assert (await ANALYZE(a, bearer(ta))).status_code == 429
        assert (await ANALYZE(b, bearer(tb))).status_code == 200  # CA-15
        assert (await quota_of(b, tb))["used"] == 1 and (await quota_of(a, ta))["used"] == 1


async def test_provider_unavailable_refunds_but_timeout_and_bad_response_do_not(make_env):
    expectations = [
        (VisionProviderUnavailableError(), 503, 0),
        (VisionProviderTimeoutError(), 504, 1),
        (InvalidVisionResponseError(), 502, 1),
    ]
    for error, status, used in expectations:
        env, _ = spy(make_env, quota=5, error=error)
        async with env.client() as c:
            token = await register_and_login(c, f"u{status}@example.com")
            assert (await ANALYZE(c, bearer(token))).status_code == status
            assert (await quota_of(c, token))["used"] == used, status


async def test_validation_error_does_not_consume_quota(make_env):
    env, analyzer = spy(make_env, quota=5)
    async with env.client() as c:
        token = await register_and_login(c)
        r = await c.post(
            "/api/v1/rooms/analyze",
            files={"file": ("x.txt", b"no soy una imagen", "text/plain")},
            data={"room_type": "salon"},
            headers=bearer(token),
        )
        assert r.status_code in (400, 415)
        r = await c.post(
            "/api/v1/rooms/analyze", data={"room_type": "salon"}, headers=bearer(token)
        )
        assert r.status_code == 422
        assert (await quota_of(c, token))["used"] == 0 and analyzer.calls == []


async def test_quota_resets_on_new_utc_day(make_env):
    env, analyzer = spy(make_env, quota=1)
    now = datetime.now(UTC)
    midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    clock = FixedClock(
        midnight - timedelta(seconds=90) if now < midnight - timedelta(seconds=90) else now
    )
    env.app.state.clock = clock  # el mismo reloj para emitir y verificar tokens y para la cuota
    env.app.state.session_issuer._clock = clock  # noqa: SLF001
    async with env.client() as c:
        token = await register_and_login(c)
        assert (await ANALYZE(c, bearer(token))).status_code == 200
        assert (await ANALYZE(c, bearer(token))).status_code == 429
        clock.current = midnight + timedelta(seconds=30)  # cruza la medianoche UTC
        assert (await ANALYZE(c, bearer(token))).status_code == 200
        assert (await quota_of(c, token))["used"] == 1
    assert len(analyzer.calls) == 2


async def test_deleted_user_with_live_token_gets_401_not_500_on_analysis(make_env, sql):
    env, analyzer = spy(make_env, quota=5)
    async with env.client() as c:
        token = await register_and_login(c)
        await sql("DELETE FROM moveeasy.users")
        r = await ANALYZE(c, bearer(token))
    assert r.status_code == 401 and analyzer.calls == []
