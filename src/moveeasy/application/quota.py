"""Cuota diaria de análisis por usuario (spec 03, RN-17).

La cuota es un decorador del puerto `VisionAnalyzer`: el saneado y la validación de la imagen
ocurren antes de llegar aquí, así que una petición inválida no consume nada, y `AnalyzeRoom`
(spec 01) no cambia.
"""

from datetime import UTC, datetime, time, timedelta
from uuid import UUID

from moveeasy.application.dto import QuotaStatus, SanitizedImage
from moveeasy.application.errors import QuotaExceededError, VisionProviderUnavailableError
from moveeasy.application.ports import Clock, UsageQuotaRepository, VisionAnalyzer
from moveeasy.domain.analysis import RawDetection
from moveeasy.domain.enums import RoomType

ANALYSIS_KIND = "analysis"


def _utc_day(now: datetime) -> tuple[datetime, datetime]:
    """(fecha UTC de `now`, próxima medianoche UTC)."""
    utc = now.astimezone(UTC)
    next_midnight = datetime.combine(utc.date(), time.min, tzinfo=UTC) + timedelta(days=1)
    return utc, next_midnight


class QuotaMeteredVisionAnalyzer(VisionAnalyzer):
    def __init__(
        self,
        inner: VisionAnalyzer,
        quota: UsageQuotaRepository,
        clock: Clock,
        *,
        user_id: UUID,
        limit: int,
    ) -> None:
        self._inner = inner
        self._quota = quota
        self._clock = clock
        self._user_id = user_id
        self._limit = limit

    async def analyze(
        self, image: SanitizedImage, room_type: RoomType, allowed_keys: list[str]
    ) -> list[RawDetection]:
        now, resets_at = _utc_day(self._clock.now())
        day = now.date()
        # Reserva atómica ANTES de llamar a Gemini: peticiones concurrentes no superan el límite
        if await self._quota.reserve(self._user_id, ANALYSIS_KIND, day, self._limit) is None:
            used = await self._quota.used(self._user_id, ANALYSIS_KIND, day)
            raise QuotaExceededError(QuotaStatus(self._limit, used, resets_at))
        try:
            return await self._inner.analyze(image, room_type, allowed_keys)
        except VisionProviderUnavailableError:
            # Solo aquí se devuelve: el proveedor no llegó a procesar nada. Un timeout, una
            # respuesta inválida, un error inesperado o una cancelación pudieron costar dinero y
            # NO se devuelven: la cuota existe para acotar el coste.
            await self._quota.release(self._user_id, ANALYSIS_KIND, day)
            raise


class GetAnalysisQuota:
    def __init__(self, quota: UsageQuotaRepository, clock: Clock, *, limit: int) -> None:
        self._quota = quota
        self._clock = clock
        self._limit = limit

    async def execute(self, user_id: UUID) -> QuotaStatus:
        now, resets_at = _utc_day(self._clock.now())
        used = await self._quota.used(user_id, ANALYSIS_KIND, now.date())
        return QuotaStatus(self._limit, used, resets_at)
