"""Fija o elimina el override de cuota de un usuario (spec 03b, RN-8, RN-9).

Solo lo usa el comando de administración. El email se resuelve a `user_id` en el momento de
ejecutarse y el privilegio se guarda por id: en runtime ninguna decisión usa el email.
"""

from dataclasses import dataclass
from uuid import UUID

from moveeasy.application.errors import InvalidQuotaOverrideError, UserNotFoundError
from moveeasy.application.ports import QuotaAuditLog, UserRepository
from moveeasy.domain.constants import MAX_QUOTA_OVERRIDE, MIN_QUOTA_OVERRIDE
from moveeasy.domain.user import Email


@dataclass(frozen=True)
class QuotaOverrideChange:
    user_id: UUID
    previous: int | None
    new: int | None
    kind: str = "analysis"


class SetQuotaOverride:
    def __init__(self, users: UserRepository, audit: QuotaAuditLog) -> None:
        self._users = users
        self._audit = audit

    async def execute(
        self, email: str, limit: int | None, kind: str = "analysis"
    ) -> QuotaOverrideChange:
        """`limit=None` elimina el override. `InvalidQuotaOverrideError` fuera de 0..1000,
        `InvalidEmailError` si el email no es válido y `UserNotFoundError` si no existe."""
        if limit is not None and not MIN_QUOTA_OVERRIDE <= limit <= MAX_QUOTA_OVERRIDE:
            raise InvalidQuotaOverrideError(
                f"El límite debe estar entre {MIN_QUOTA_OVERRIDE} y {MAX_QUOTA_OVERRIDE}"
            )
        user = await self._users.get_by_email(Email(email))
        if user is None:
            raise UserNotFoundError("Usuario inexistente")
        previous = await self._users.set_quota_override(user.id, limit, kind)
        self._audit.quota_override_changed(user.id, previous, limit, kind)
        return QuotaOverrideChange(user.id, previous, limit, kind)
