from datetime import datetime

from moveeasy.application.dto import SessionTokens
from moveeasy.application.errors import InvalidRefreshTokenError
from moveeasy.application.ports import Clock, RefreshTokenRepository, UserRepository
from moveeasy.application.session_service import SessionIssuer, hash_refresh_token
from moveeasy.domain.session import RefreshToken


class RefreshSession:
    def __init__(
        self,
        users: UserRepository,
        tokens: RefreshTokenRepository,
        issuer: SessionIssuer,
        clock: Clock,
    ) -> None:
        self._users = users
        self._tokens = tokens
        self._issuer = issuer
        self._clock = clock

    async def execute(self, raw_refresh_token: str) -> SessionTokens:
        """Rota el refresh. `InvalidRefreshTokenError` en cualquier otro caso.

        Reutilización ESTRICTA, sin periodo de gracia (RN-5, RN-18): presentar un token ya usado
        revoca toda la familia, y un refresh concurrente con el mismo token también (el que
        pierde la carrera lo ve como usado y el sucesor del ganador ya está en la familia).
        """
        now = self._clock.now()
        token_hash = hash_refresh_token(raw_refresh_token)
        issued: list[SessionTokens] = []

        def successor(old: RefreshToken) -> RefreshToken:
            session, record = self._issuer.build(old.user_id, old.family_id)
            issued.append(session)
            return record

        consumed = await self._tokens.rotate(token_hash, now, successor)
        if consumed is None:
            await self._reject(token_hash, now)
            raise AssertionError("unreachable")  # pragma: no cover - _reject siempre lanza
        user = await self._users.get_by_id(consumed.user_id)
        if user is None or not user.is_active:
            await self._tokens.revoke_family(consumed.family_id, now)
            raise InvalidRefreshTokenError(user_id=consumed.user_id)
        return issued[0]

    async def _reject(self, token_hash: str, now: datetime) -> None:
        token = await self._tokens.get_by_hash(token_hash)
        if token is not None and token.used_at is not None:
            await self._tokens.revoke_family(token.family_id, now)
            raise InvalidRefreshTokenError(reused=True, user_id=token.user_id)
        raise InvalidRefreshTokenError(user_id=token.user_id if token else None)
