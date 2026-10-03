import hashlib
from datetime import timedelta
from uuid import UUID

from moveeasy.application.dto import SessionTokens
from moveeasy.application.ports import Clock, IdGenerator, RefreshTokenRepository, TokenService
from moveeasy.domain.session import RefreshToken


def hash_refresh_token(raw: str) -> str:
    """SHA-256 en hex. Basta un hash rápido: el token tiene 256 bits de entropía (no es una
    contraseña elegida por una persona)."""
    return hashlib.sha256(raw.encode()).hexdigest()


class SessionIssuer:
    """Crea access + refresh. Compartido por el login y la rotación."""

    def __init__(
        self,
        tokens: RefreshTokenRepository,
        token_service: TokenService,
        clock: Clock,
        ids: IdGenerator,
        refresh_ttl: timedelta,
    ) -> None:
        self._tokens = tokens
        self._service = token_service
        self._clock = clock
        self._ids = ids
        self._ttl = refresh_ttl

    def build(
        self, user_id: UUID, family_id: UUID | None = None
    ) -> tuple[SessionTokens, RefreshToken]:
        now = self._clock.now()
        raw = self._service.new_refresh_token()
        record = RefreshToken(
            id=self._ids.new_id(),
            user_id=user_id,
            family_id=family_id or self._ids.new_id(),
            token_hash=hash_refresh_token(raw),
            expires_at=now + self._ttl,
            used_at=None,
            revoked_at=None,
            created_at=now,
        )
        session = SessionTokens(
            user_id=user_id,
            access_token=self._service.issue_access_token(user_id, now),
            refresh_token=raw,
            refresh_expires_at=record.expires_at,
        )
        return session, record

    async def start(self, user_id: UUID) -> SessionTokens:
        """Sesión nueva: familia nueva."""
        session, record = self.build(user_id)
        await self._tokens.add(record)
        return session
