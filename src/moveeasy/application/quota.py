"""Cuota diaria de análisis por usuario (spec 03, RN-17).

La cuota es un decorador del puerto `VisionAnalyzer`: el saneado y la validación de la imagen
ocurren antes de llegar aquí, así que una petición inválida no consume nada, y `AnalyzeRoom`
(spec 01) no cambia.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from uuid import UUID

from moveeasy.application.dto import QuotaStatus, ReservationOutcome, SanitizedImage
from moveeasy.application.errors import (
    AnalysisCapacityReachedError,
    AnalysisNotEnabledError,
    QuotaExceededError,
    VisionProviderUnavailableError,
)
from moveeasy.application.ports import Clock, UsageQuotaRepository, UserRepository, VisionAnalyzer
from moveeasy.domain.analysis import RawDetection
from moveeasy.domain.enums import RoomType

ANALYSIS_KIND = "analysis"
ASSISTANT_KIND = "assistant"  # spec 07a: mensajes del asistente (mismos contadores, otro `kind`)


def _utc_day(now: datetime) -> tuple[datetime, datetime]:
    """(fecha UTC de `now`, próxima medianoche UTC)."""
    utc = now.astimezone(UTC)
    next_midnight = datetime.combine(utc.date(), time.min, tzinfo=UTC) + timedelta(days=1)
    return utc, next_midnight


@dataclass(frozen=True)
class EffectiveQuota:
    limit: int
    has_override: bool  # uso interno: nunca se expone en la API (spec 03b, RN-11)


async def resolve_effective_quota(
    users: UserRepository, user_id: UUID, default_limit: int
) -> EffectiveQuota:
    """RN-1: el override del usuario (por `user_id`, nunca por email) o el valor por defecto."""
    override = await users.get_quota_override(user_id)
    if override is None:
        return EffectiveQuota(default_limit, False)
    return EffectiveQuota(override, True)


class QuotaMeteredVisionAnalyzer(VisionAnalyzer):
    """Cuota efectiva del usuario (override o valor por defecto) y tope global (spec 03b).

    Los usuarios con override quedan fuera del tope global: no lo consumen ni les afecta.
    """

    def __init__(
        self,
        inner: VisionAnalyzer,
        quota: UsageQuotaRepository,
        users: UserRepository,
        clock: Clock,
        *,
        user_id: UUID,
        default_limit: int,
        global_cap: int,
    ) -> None:
        self._inner = inner
        self._quota = quota
        self._users = users
        self._clock = clock
        self._user_id = user_id
        self._default_limit = default_limit
        self._global_cap = global_cap

    async def analyze(
        self, image: SanitizedImage, room_type: RoomType, allowed_keys: list[str]
    ) -> list[RawDetection]:
        now, resets_at = _utc_day(self._clock.now())
        day = now.date()
        effective = await resolve_effective_quota(self._users, self._user_id, self._default_limit)
        if effective.limit == 0:  # RN-2: sin tocar contadores ni llamar a Gemini
            raise AnalysisNotEnabledError
        global_cap = None if effective.has_override else self._global_cap
        # Reserva atómica (usuario + global en una transacción) ANTES de llamar a Gemini
        outcome = await self._quota.reserve_with_global_cap(
            self._user_id, ANALYSIS_KIND, day, effective.limit, global_cap
        )
        if outcome is ReservationOutcome.GLOBAL_EXHAUSTED:
            raise AnalysisCapacityReachedError(resets_at)
        if outcome is ReservationOutcome.USER_EXHAUSTED:
            used = await self._quota.used(self._user_id, ANALYSIS_KIND, day)
            raise QuotaExceededError(QuotaStatus(effective.limit, used, resets_at))
        try:
            return await self._inner.analyze(image, room_type, allowed_keys)
        except VisionProviderUnavailableError:
            # Solo aquí se devuelve (las dos unidades, en el día de la reserva): el proveedor no
            # llegó a procesar nada. Un timeout, una respuesta inválida, un error inesperado o una
            # cancelación pudieron costar dinero y NO se devuelven.
            await self._quota.release_with_global_cap(
                self._user_id, ANALYSIS_KIND, day, release_global=global_cap is not None
            )
            raise


class GetAnalysisQuota:
    """Estado de la cuota efectiva del usuario (RN-11). No expone el tope global ni el override."""

    def __init__(
        self,
        quota: UsageQuotaRepository,
        users: UserRepository,
        clock: Clock,
        *,
        default_limit: int,
    ) -> None:
        self._quota = quota
        self._users = users
        self._clock = clock
        self._default_limit = default_limit

    async def execute(self, user_id: UUID) -> QuotaStatus:
        now, resets_at = _utc_day(self._clock.now())
        effective = await resolve_effective_quota(self._users, user_id, self._default_limit)
        used = await self._quota.used(user_id, ANALYSIS_KIND, now.date())
        return QuotaStatus(effective.limit, used, resets_at)
