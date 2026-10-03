from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True)
class RefreshToken:
    """Registro de un refresh token opaco. Solo existe su hash (SHA-256), nunca el valor."""

    id: UUID
    user_id: UUID
    family_id: UUID
    token_hash: str
    expires_at: datetime
    used_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime

    def __repr__(self) -> str:
        return f"RefreshToken(id={self.id}, family_id={self.family_id})"
