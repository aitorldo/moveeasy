from uuid import UUID

from moveeasy.application.ports import Clock, RefreshTokenRepository
from moveeasy.application.session_service import hash_refresh_token


class Logout:
    def __init__(self, tokens: RefreshTokenRepository, clock: Clock) -> None:
        self._tokens = tokens
        self._clock = clock

    async def execute(self, raw_refresh_token: str | None) -> UUID | None:
        """Revoca la familia del token. Idempotente: nunca falla, exista o no el token.

        Devuelve el usuario de la sesión cerrada (solo para el registro de seguridad)."""
        if not raw_refresh_token:
            return None
        token = await self._tokens.get_by_hash(hash_refresh_token(raw_refresh_token))
        if token is None:
            return None
        await self._tokens.revoke_family(token.family_id, self._clock.now())
        return token.user_id
