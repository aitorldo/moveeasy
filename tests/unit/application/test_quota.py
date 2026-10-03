"""Cuota diaria de análisis (spec 03 RN-17; spec 03b RN-1..RN-7, CA-1..CA-5) con fakes."""

import asyncio
from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID

import pytest

from moveeasy.application.analyze_room import AnalyzeRoom
from moveeasy.application.dto import AnalyzeRoomCommand, QuotaStatus
from moveeasy.application.errors import (
    AnalysisCapacityReachedError,
    AnalysisNotEnabledError,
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
from tests.unit.application.auth_fakes import (
    FixedClock,
    InMemoryUsageQuotaRepository,
    InMemoryUserRepository,
)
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
    def __init__(
        self,
        limit=3,
        error=None,
        user=USER,
        clock=None,
        quota=None,
        inner=None,
        override=None,
        cap=1000,
        users=None,
    ):
        self.clock = clock or FixedClock(DAY)
        self.quota = quota or InMemoryUsageQuotaRepository()
        self.users = users or InMemoryUserRepository()
        if override is not None:
            self.users.overrides[user] = override
        self.inner = inner or FakeVisionAnalyzer([RawDetection("silla", 1, 0.9, None)], error=error)
        self.analyzer = QuotaMeteredVisionAnalyzer(
            self.inner,
            self.quota,
            self.users,
            self.clock,
            user_id=user,
            default_limit=limit,
            global_cap=cap,
        )

    async def call(self):
        return await self.analyzer.analyze(IMAGE, RoomType.SALON, ["silla"])

    async def used(self, user=USER, day=None):
        return await self.quota.used(user, ANALYSIS_KIND, day or self.clock.now().date())

    async def global_used(self, day=None):
        return await self.quota.global_used(ANALYSIS_KIND, day or self.clock.now().date())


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
    status = await GetAnalysisQuota(p.quota, p.users, p.clock, default_limit=5).execute(USER)
    assert status == QuotaStatus(limit=5, used=1, resets_at=datetime(2026, 10, 6, tzinfo=UTC))
    other = await GetAnalysisQuota(p.quota, p.users, p.clock, default_limit=5).execute(OTHER)
    assert other.used == 0  # CA-15: no afecta a otro usuario


# --- Spec 03b: cuota efectiva, tope global y devolución de ambas unidades ---


async def test_effective_quota_uses_override_else_default():
    """RN-1, CA-1: sin override manda el valor por defecto; con override, el suyo."""
    default = Parts(limit=1)
    await default.call()
    with pytest.raises(QuotaExceededError) as info:
        await default.call()
    assert info.value.status.limit == 1
    trusted = Parts(limit=1, override=4)
    for _ in range(4):
        await trusted.call()
    with pytest.raises(QuotaExceededError) as info:
        await trusted.call()
    assert info.value.status.limit == 4


@pytest.mark.parametrize("limit, override", [(0, None), (5, 0)])
async def test_zero_effective_quota_returns_not_enabled_without_touching_counters(limit, override):
    """RN-2, CA-2: cuota efectiva 0 (por defecto o por override 0): sin contadores ni Gemini."""
    p = Parts(limit=limit, override=override)
    with pytest.raises(AnalysisNotEnabledError):
        await p.call()
    assert p.quota.calls == [] and p.inner.calls == []
    assert p.quota.counts == {} and p.quota.global_counts == {}


async def test_reservation_user_without_override_takes_global_and_user():
    """RN-3: sin override se reservan las dos unidades."""
    p = Parts(limit=3, cap=10)
    await p.call()
    assert await p.used() == 1 and await p.global_used() == 1


async def test_reservation_user_with_override_skips_global():
    """RN-3, CA-4: con override solo cuenta el usuario, aunque el tope global sea 0."""
    p = Parts(limit=3, override=2, cap=0)
    await p.call()
    assert await p.used() == 1 and await p.global_used() == 0


async def test_global_cap_reached_raises_capacity_error_without_touching_the_provider():
    """RN-4: tope agotado; el error no lleva el valor del tope y sí la próxima medianoche UTC."""
    quota = InMemoryUsageQuotaRepository()
    first = Parts(limit=5, cap=2, quota=quota)
    other = Parts(limit=5, cap=2, quota=quota, user=OTHER)
    await first.call()
    await other.call()
    with pytest.raises(AnalysisCapacityReachedError) as info:
        await first.call()
    assert info.value.resets_at == datetime(2026, 10, 6, 0, 0, tzinfo=UTC)
    assert "2" not in str(info.value) and not hasattr(info.value, "cap")
    assert len(first.inner.calls) == 1  # Gemini no se llamó
    assert await first.used() == 1  # el rechazo no consume nada del usuario


async def test_user_quota_failure_is_quota_exceeded_and_leaves_global_untouched():
    """RN-3, RN-6: si falla el contador del usuario no queda reservada la unidad global."""
    p = Parts(limit=1, cap=10)
    await p.call()
    with pytest.raises(QuotaExceededError):
        await p.call()
    assert await p.global_used() == 1


async def test_override_user_keeps_analyzing_when_the_global_cap_is_exhausted():
    """CA-4 / caso límite: tope agotado y usuario con override: sigue hasta su cuota."""
    quota = InMemoryUsageQuotaRepository()
    normal = Parts(limit=5, cap=1, quota=quota)
    trusted = Parts(limit=5, cap=1, quota=quota, user=OTHER, override=2)
    await normal.call()
    with pytest.raises(AnalysisCapacityReachedError):
        await normal.call()
    await trusted.call()
    await trusted.call()
    with pytest.raises(QuotaExceededError):
        await trusted.call()


async def test_emergency_mode_only_override_users_can_analyze():
    """CA-5: por defecto 0 y tope 0: sin override, 403; con override, analiza."""
    quota = InMemoryUsageQuotaRepository()
    plain = Parts(limit=0, cap=0, quota=quota)
    trusted = Parts(limit=0, cap=0, quota=quota, user=OTHER, override=3)
    with pytest.raises(AnalysisNotEnabledError):
        await plain.call()
    await trusted.call()
    assert await trusted.used(OTHER) == 1


async def test_global_cap_zero_with_positive_default_means_capacity_reached():
    p = Parts(limit=3, cap=0)
    with pytest.raises(AnalysisCapacityReachedError):
        await p.call()
    assert p.inner.calls == [] and p.quota.counts == {}


async def test_refund_returns_both_counters_on_provider_unavailable():
    """RN-5: VISION_UNAVAILABLE devuelve la unidad del usuario y la global."""
    p = Parts(limit=3, cap=10, error=VisionProviderUnavailableError())
    with pytest.raises(VisionProviderUnavailableError):
        await p.call()
    assert await p.used() == 0 and await p.global_used() == 0


async def test_refund_for_override_user_leaves_the_global_counter_alone():
    quota = InMemoryUsageQuotaRepository()
    ok = Parts(limit=3, cap=10, quota=quota, user=OTHER)
    await ok.call()  # una unidad global de otro usuario
    p = Parts(limit=3, cap=10, quota=quota, override=2, error=VisionProviderUnavailableError())
    with pytest.raises(VisionProviderUnavailableError):
        await p.call()
    assert await p.used() == 0 and await p.global_used() == 1


@pytest.mark.parametrize("error", [VisionProviderTimeoutError(), InvalidVisionResponseError()])
async def test_timeout_and_bad_response_keep_consuming_both_counters(error):
    """RN-5: lo que pudo costar no se devuelve, ni en el usuario ni en el global."""
    p = Parts(limit=3, cap=10, error=error)
    with pytest.raises(type(error)):
        await p.call()
    assert await p.used() == 1 and await p.global_used() == 1


async def test_refund_uses_the_day_of_the_reservation_not_the_current_one():
    """Reserva a las 23:59:59 UTC y fallo tras medianoche: se devuelve en el día de la reserva."""
    clock = FixedClock(datetime(2026, 10, 5, 23, 59, 59, tzinfo=UTC))

    class CrossesMidnight(FakeVisionAnalyzer):
        async def analyze(self, image, room_type, allowed_keys):
            clock.current = datetime(2026, 10, 6, 0, 0, 2, tzinfo=UTC)
            raise VisionProviderUnavailableError

    p = Parts(limit=3, cap=10, clock=clock, inner=CrossesMidnight([]))
    tomorrow = datetime(2026, 10, 6, tzinfo=UTC).date()
    await p.quota.reserve_with_global_cap(
        USER, ANALYSIS_KIND, tomorrow, 3, 10
    )  # contador de mañana
    with pytest.raises(VisionProviderUnavailableError):
        await p.call()
    assert await p.used(day=DAY.date()) == 0 and await p.global_used(day=DAY.date()) == 0
    assert await p.used(day=tomorrow) == 1 and await p.global_used(day=tomorrow) == 1


async def test_lowering_limit_below_usage_rejects_without_negative_counters():
    """RN-7: el límite baja por debajo del consumo del día: se rechaza, sin negativos."""
    quota = InMemoryUsageQuotaRepository()
    users = InMemoryUserRepository()
    p = Parts(limit=5, cap=10, quota=quota, users=users)
    for _ in range(3):
        await p.call()
    low = Parts(limit=2, cap=10, quota=quota, users=users)
    with pytest.raises(QuotaExceededError) as info:
        await low.call()
    assert info.value.status.used == 3 and info.value.status.limit == 2
    tight = Parts(limit=5, cap=2, quota=quota, users=users)
    with pytest.raises(AnalysisCapacityReachedError):
        await tight.call()
    assert min(quota.counts.values()) >= 0 and min(quota.global_counts.values()) >= 0


async def test_concurrent_calls_cannot_exceed_the_global_cap():
    quota = InMemoryUsageQuotaRepository()
    parts = [Parts(limit=50, cap=4, quota=quota, user=UUID(int=100 + i)) for i in range(10)]
    results = await asyncio.gather(*(p.call() for p in parts), return_exceptions=True)
    assert sum(isinstance(r, AnalysisCapacityReachedError) for r in results) == 6
    assert sum(len(p.inner.calls) for p in parts) == 4


async def test_get_analysis_quota_reports_the_effective_limit():
    """RN-11: override si existe, si no el valor por defecto; el override 0 se informa como 0."""
    p = Parts(limit=5, override=9)
    use_case = GetAnalysisQuota(p.quota, p.users, p.clock, default_limit=5)
    assert (await use_case.execute(USER)).limit == 9
    assert (await use_case.execute(OTHER)).limit == 5
    p.users.overrides[OTHER] = 0
    assert (await use_case.execute(OTHER)).limit == 0


async def test_when_both_global_and_user_are_exhausted_the_global_cap_wins():
    """Orden de la reserva (global y luego usuario): con ambos agotados se informa del tope."""
    p = Parts(limit=1, cap=1)
    await p.call()
    with pytest.raises(AnalysisCapacityReachedError):
        await p.call()
