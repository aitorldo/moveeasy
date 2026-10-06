"""Cuota y tope global del asistente (spec 07a RN-18, RN-20, RN-21), sobre el módulo 03b.

Como `QuotaMeteredVisionAnalyzer`, es un DECORADOR del puerto del proveedor (`LLMClient`):
`AskAssistant` y el agente no cambian. Una instancia por mensaje de usuario: la unidad se reserva
en la PRIMERA llamada al LLM (aunque el agente de la 07b itere varias veces, sigue siendo UNA
unidad) y solo se devuelve si el proveedor no llegó a procesar nada.
"""

from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

from moveeasy.application.assistant.errors import (
    AssistantCapacityReachedError,
    AssistantNotEnabledError,
    AssistantQuotaExceededError,
    AssistantUnavailableError,
)
from moveeasy.application.assistant.llm import LLMChunk, LLMClient, LLMRequest
from moveeasy.application.dto import QuotaStatus, ReservationOutcome
from moveeasy.application.ports import Clock, UsageQuotaRepository, UserRepository
from moveeasy.application.quota import ASSISTANT_KIND, EffectiveQuota


def _utc_day(now: datetime) -> tuple[datetime, datetime]:
    utc = now.astimezone(UTC)
    return utc, datetime.combine(utc.date(), time.min, tzinfo=UTC) + timedelta(days=1)


async def resolve_assistant_quota(
    users: UserRepository, user_id: UUID, default_limit: int
) -> EffectiveQuota:
    """El override propio del chat (por `user_id`, nunca por email) o el valor por defecto."""
    override = await users.get_quota_override(user_id, ASSISTANT_KIND)
    return (
        EffectiveQuota(default_limit, False) if override is None else EffectiveQuota(override, True)
    )


class QuotaMeteredLLMClient(LLMClient):
    def __init__(
        self,
        inner: LLMClient,
        quota: UsageQuotaRepository,
        users: UserRepository,
        clock: Clock,
        *,
        user_id: UUID,
        default_limit: int,
        global_cap: int,
    ) -> None:
        self._inner, self._quota, self._users, self._clock = inner, quota, users, clock
        self._user_id, self._default_limit, self._global_cap = user_id, default_limit, global_cap
        self._reservation: tuple[date, bool] | None = None  # (día, release_global)
        self._provider_responded = False

    async def _reserve_once(self) -> None:
        if self._reservation is not None:
            return
        now, resets_at = _utc_day(self._clock.now())
        day = now.date()
        effective = await resolve_assistant_quota(self._users, self._user_id, self._default_limit)
        if effective.limit == 0:  # sin tocar contadores ni llamar al LLM
            raise AssistantNotEnabledError
        global_cap = None if effective.has_override else self._global_cap
        outcome = await self._quota.reserve_with_global_cap(
            self._user_id, ASSISTANT_KIND, day, effective.limit, global_cap
        )
        if outcome is ReservationOutcome.GLOBAL_EXHAUSTED:
            raise AssistantCapacityReachedError(resets_at)
        if outcome is ReservationOutcome.USER_EXHAUSTED:
            used = await self._quota.used(self._user_id, ASSISTANT_KIND, day)
            raise AssistantQuotaExceededError(QuotaStatus(effective.limit, used, resets_at))
        self._reservation = (day, global_cap is not None)

    async def stream(self, request: LLMRequest) -> AsyncIterator[LLMChunk]:
        await self._reserve_once()
        try:
            async for chunk in self._inner.stream(request):
                self._provider_responded = True
                yield chunk
        except AssistantUnavailableError as exc:
            # RN-21: solo si el proveedor no procesó nada en TODO el mensaje; si ya había
            # respondido (iteración previa o texto emitido) el mensaje costó y no se devuelve.
            if exc.refundable and not self._provider_responded and self._reservation is not None:
                day, release_global = self._reservation
                await self._quota.release_with_global_cap(
                    self._user_id,
                    ASSISTANT_KIND,
                    day,
                    release_global=release_global,
                )
                self._reservation = None
            raise
