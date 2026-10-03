"""Cuota diaria de análisis (spec 03, RN-17, CA-14, CA-15) con fakes."""

import asyncio
from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID

import pytest

from moveeasy.application.analyze_room import AnalyzeRoom
from moveeasy.application.dto import AnalyzeRoomCommand, QuotaStatus
from moveeasy.application.errors import (
    InvalidVisionResponseError,
    QuotaExceededError,
    UserNotFoundError,
    VisionProviderTimeoutError,
    VisionProviderUnavailableError,
)
from moveeasy.application.quota import (
    ANALYSIS_KIND,
    GetAnalysisQuota,
    QuotaMeteredVisionAnalyzer,
)
from moveeasy.domain.analysis import RawDetection
from moveeasy.domain.enums import InvalidImageReason, RoomType
from moveeasy.domain.exceptions import InvalidImageError
from tests.unit.application.auth_fakes import FixedClock, InMemoryUsageQuotaRepository
from tests.unit.application.fakes import (
    FakeCatalogRepository,
    FakeImageSanitizer,
    FakeVisionAnalyzer,
)

pytestmark = pytest.mark.anyio
USER = UUID(int=1)
OTHER = UUID(int=2)
DAY = datetime(2026, 10, 5, 12, 0, tzinfo=UTC)
IMAGE = type("Img", (), {})()  # el decorador no mira la imagen


@pytest.fixture
def anyio_backend():
    return "asyncio"


class Parts:
    def __init__(self, limit=3, error=None, user=USER, clock=None, quota=None, inner=None):
        self.clock = clock or FixedClock(DAY)
        self.quota = quota or InMemoryUsageQuotaRepository()
        self.inner = inner or FakeVisionAnalyzer([RawDetection("silla", 1, 0.9, None)], error=error)
        self.analyzer = QuotaMeteredVisionAnalyzer(
            self.inner, self.quota, self.clock, user_id=user, limit=limit
        )

    async def call(self):
        return await self.analyzer.analyze(IMAGE, RoomType.SALON, ["silla"])

    async def used(self, user=USER, day=None):
        return await self.quota.used(user, ANALYSIS_KIND, day or self.clock.now().date())


async def test_reserve_before_calling_the_provider_and_count_the_use():
    p = Parts()
    await p.call()
    await p.call()
    assert await p.used() == 2 and len(p.inner.calls) == 2


async def test_quota_exhausted_raises_with_status_and_skips_provider():
    p = Parts(limit=2)
    await p.call()
    await p.call()
    with pytest.raises(QuotaExceededError) as info:
        await p.call()
    assert len(p.inner.calls) == 2  # Gemini no se llamó la 3.ª vez
    assert info.value.status == QuotaStatus(
        limit=2, used=2, resets_at=datetime(2026, 10, 6, 0, 0, tzinfo=UTC)
    )
    assert await p.used() == 2  # el rechazo no consume


async def test_quota_refunded_only_when_provider_unavailable():
    p = Parts(error=VisionProviderUnavailableError())
    with pytest.raises(VisionProviderUnavailableError):
        await p.call()
    assert await p.used() == 0  # devuelta: el proveedor ni llegó a procesar


@pytest.mark.parametrize("error", [VisionProviderTimeoutError(), InvalidVisionResponseError()])
async def test_quota_not_refunded_on_timeout_or_bad_response(error):
    p = Parts(error=error)
    with pytest.raises(type(error)):
        await p.call()
    assert await p.used() == 1  # pudo costar: no se devuelve


@pytest.mark.parametrize("error", [RuntimeError("boom"), asyncio.CancelledError()])
async def test_quota_not_refunded_on_unexpected_errors_or_cancellation(error):
    p = Parts(error=error)
    with pytest.raises(type(error)):
        await p.call()
    assert await p.used() == 1  # ante la duda, cuenta: la cuota acota el coste


async def test_validation_error_does_not_consume_quota(catalog):
    """El saneado/validación ocurre ANTES de llamar al analizador: no llega a reservar."""
    p = Parts()
    sanitizer = FakeImageSanitizer(error=InvalidImageError(InvalidImageReason.CORRUPTED))
    use_case = AnalyzeRoom(sanitizer, p.analyzer, FakeCatalogRepository(catalog))
    with pytest.raises(InvalidImageError):
        await use_case.execute(
            AnalyzeRoomCommand(b"\xff\xd8\xff" + b"0" * 32, "image/jpeg", RoomType.SALON)
        )
    assert await p.used() == 0 and p.inner.calls == []


async def test_quota_resets_on_new_utc_day():
    p = Parts(limit=1)
    await p.call()
    with pytest.raises(QuotaExceededError):
        await p.call()
    p.clock.current = datetime(2026, 10, 6, 0, 0, 1, tzinfo=UTC)  # medianoche UTC
    await p.call()  # contador nuevo, sin tarea programada
    assert await p.used() == 1 and await p.used(day=DAY.date()) == 1


async def test_the_day_is_utc_whatever_the_clock_timezone():
    madrid = timezone(timedelta(hours=2))
    # 01:30 del 6 en Madrid = 23:30 del 5 en UTC
    p = Parts(limit=1, clock=FixedClock(datetime(2026, 10, 6, 1, 30, tzinfo=madrid)))
    await p.call()
    with pytest.raises(QuotaExceededError) as info:
        await p.call()
    assert info.value.status.resets_at == datetime(2026, 10, 6, 0, 0, tzinfo=UTC)
    assert await p.quota.used(USER, ANALYSIS_KIND, DAY.date()) == 1


async def test_quota_is_per_user():
    quota = InMemoryUsageQuotaRepository()
    a, b = Parts(limit=1, quota=quota), Parts(limit=1, quota=quota, user=OTHER)
    await a.call()
    with pytest.raises(QuotaExceededError):
        await a.call()
    await b.call()  # el cupo de otro usuario no se ve afectado
    assert await b.used(OTHER) == 1


async def test_concurrent_calls_cannot_exceed_the_limit():
    p = Parts(limit=3)
    results = await asyncio.gather(*(p.call() for _ in range(10)), return_exceptions=True)
    assert sum(isinstance(r, QuotaExceededError) for r in results) == 7
    assert len(p.inner.calls) == 3


async def test_unknown_user_propagates_user_not_found():
    quota = InMemoryUsageQuotaRepository()
    quota.known_users = set()
    with pytest.raises(UserNotFoundError):
        await Parts(quota=quota).call()


async def test_get_analysis_quota_reports_limit_used_and_reset():
    p = Parts(limit=5)
    await p.call()
    status = await GetAnalysisQuota(p.quota, p.clock, limit=5).execute(USER)
    assert status == QuotaStatus(limit=5, used=1, resets_at=datetime(2026, 10, 6, tzinfo=UTC))
    other = await GetAnalysisQuota(p.quota, p.clock, limit=5).execute(OTHER)
    assert other.used == 0  # CA-15: no afecta a otro usuario
