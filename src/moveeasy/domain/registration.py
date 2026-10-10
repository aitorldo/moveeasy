"""Modo de registro público (spec 03c, D1, D2)."""

from enum import StrEnum


class RegistrationMode(StrEnum):
    CLOSED = "closed"
    OPEN = "open"

    @classmethod
    def parse(cls, raw: str | None) -> "RegistrationMode":
        """Ausente o vacío = `closed` (fail-closed). Insensible a mayúsculas y espacios; cualquier
        otro valor es un error de configuración (la aplicación no arranca)."""
        value = (raw or "").strip().lower()
        if not value:
            return cls.CLOSED
        try:
            return cls(value)
        except ValueError:
            raise ValueError(
                "REGISTRATION_MODE debe ser 'closed' u 'open' (valor no reconocido)"
            ) from None


def registration_allowed(mode: RegistrationMode) -> bool:
    return mode is RegistrationMode.OPEN
