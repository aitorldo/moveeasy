import re
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from moveeasy.domain.exceptions import InvalidEmailError

MAX_EMAIL_LENGTH = 254
MAX_EMAIL_LOCAL_LENGTH = 64

# Conservadora a propósito (solo ASCII, sin comillas ni literales de IP): en el borde de la API
# `EmailStr` (email-validator) hace la validación completa; esto es la última línea de defensa.
_LABEL = r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?"
_EMAIL = re.compile(rf"[a-z0-9._%+-]+@{_LABEL}(?:\.{_LABEL})+")


@dataclass(frozen=True)
class Email:
    """Email normalizado (minúsculas, sin espacios extremos) y validado (RN-2)."""

    value: str

    def __post_init__(self) -> None:
        normalized = self.value.strip().lower()
        local, _, _domain = normalized.partition("@")
        if (
            len(normalized) > MAX_EMAIL_LENGTH
            or len(local) > MAX_EMAIL_LOCAL_LENGTH
            or not _EMAIL.fullmatch(normalized)
        ):
            raise InvalidEmailError("Email inválido")
        object.__setattr__(self, "value", normalized)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class User:
    id: UUID
    email: Email
    password_hash: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    def __repr__(self) -> str:  # el hash de la contraseña nunca sale en logs ni en trazas
        return f"User(id={self.id}, is_active={self.is_active})"
