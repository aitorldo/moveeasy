from moveeasy.domain.enums import WeakPasswordReason
from moveeasy.domain.exceptions import WeakPasswordError
from moveeasy.domain.user import Email

__all__ = ["PasswordPolicy", "WeakPasswordReason"]

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

# Lista pequeña a propósito (RN-1): solo contraseñas comunes que ya cumplen la longitud mínima.
_COMMON = frozenset(
    {
        "password1234",
        "password12345",
        "123456789012",
        "1234567890123",
        "12345678901234",
        "qwertyuiop12",
        "qwertyuiopas",
        "qwerty123456",
        "abcdefghijkl",
        "iloveyou1234",
        "letmein12345",
        "welcome12345",
        "administrator",
        "contraseña123",
        "contrasena123",
        "contraseña1234",
        "contrasena1234",
        "000000000000",
        "111111111111",
        "aaaaaaaaaaaa",
        "changeme1234",
        "passwordpassword",
        "mudanza12345",
        "moveeasy1234",
    }
)


class PasswordPolicy:
    """Longitud 12-128 (en caracteres), sin reglas de composición; rechaza solo espacios, una
    lista pequeña de contraseñas comunes y la que coincide con el email (RN-1)."""

    def validate(self, password: str, email: Email) -> None:
        if len(password) > MAX_PASSWORD_LENGTH:
            raise WeakPasswordError(WeakPasswordReason.TOO_LONG)
        if not password.strip():
            raise WeakPasswordError(WeakPasswordReason.BLANK)
        if len(password) < MIN_PASSWORD_LENGTH:
            raise WeakPasswordError(WeakPasswordReason.TOO_SHORT)
        folded = password.strip().lower()
        if folded == email.value:
            raise WeakPasswordError(WeakPasswordReason.EQUALS_EMAIL)
        if folded in _COMMON:
            raise WeakPasswordError(WeakPasswordReason.COMMON)
