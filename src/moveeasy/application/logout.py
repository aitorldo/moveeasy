from moveeasy.application.ports import Clock, RefreshTokenRepository
from moveeasy.application.session_service import hash_refresh_token


class Logout:
    def __init__(self, tokens: RefreshTokenRepository, clock: Clock) -> None:
        self._tokens = tokens
        self._clock = clock

    async def execute(self, raw_refresh_token: str | None) -> None:
        """Revoca la familia del token. Idempotente: nunca falla, exista o no el token."""
        if not raw_refresh_token:
            return
        token = await self._tokens.get_by_hash(hash_refresh_token(raw_refresh_token))
        if token is not None:
            await self._tokens.revoke_family(token.family_id, self._clock.now())
