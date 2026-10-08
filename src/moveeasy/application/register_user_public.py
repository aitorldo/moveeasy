"""Registro público con modo y captcha (spec 03c §5). No modifica `RegisterUser`."""

import re

from moveeasy.application.dto import CaptchaOutcome, PublicConfig
from moveeasy.application.ports import CaptchaVerifier, RegistrationSettings
from moveeasy.application.register_user import RegisterUser
from moveeasy.domain.exceptions import (
    CaptchaFailedError,
    CaptchaRequiredError,
    CaptchaUnavailableError,
    RegistrationClosedError,
)
from moveeasy.domain.password import PasswordPolicy
from moveeasy.domain.registration import registration_allowed
from moveeasy.domain.user import Email, User

REGISTER_CAPTCHA_ACTION = "register"
MAX_CAPTCHA_TOKEN_LENGTH = 2048
_TOKEN_CHARS = re.compile(r"[\x21-\x7e]+")  # ASCII imprimible sin espacios


class RegisterUserPublic:
    def __init__(
        self,
        settings: RegistrationSettings,
        captcha: CaptchaVerifier,
        register: RegisterUser,
        policy: PasswordPolicy | None = None,
    ) -> None:
        self._settings = settings
        self._captcha = captcha
        self._register = register
        self._policy = policy or PasswordPolicy()

    async def execute(self, email: str, password: str, captcha_token: str | None) -> User:
        """Modo → validación local → captcha → registro (el rate limit va antes, en la API).

        `RegistrationClosedError`, `InvalidEmailError`, `WeakPasswordError`,
        `CaptchaRequiredError`, `CaptchaFailedError`, `CaptchaUnavailableError` y los de
        `RegisterUser`. Con `closed` no se mira el cuerpo ni se consulta nada.
        """
        if not registration_allowed(self._settings.mode):
            raise RegistrationClosedError("Registro cerrado")
        # Validar antes del captcha: un token es de un solo uso y no debe gastarse en una
        # petición que iba a fallar.
        self._policy.validate(password, Email(email))
        token = self._local_token_check(captcha_token)
        if token is not None:
            outcome = await self._captcha.verify(token, REGISTER_CAPTCHA_ACTION)
            if outcome is CaptchaOutcome.UNAVAILABLE:
                raise CaptchaUnavailableError("Captcha no disponible")
            if outcome is not CaptchaOutcome.PASSED:
                raise CaptchaFailedError("Captcha no válido")
        return await self._register.execute(email, password)

    def _local_token_check(self, token: str | None) -> str | None:
        """`None` si no hay captcha activo (dev); si lo hay, el token ya comprobado."""
        if self._settings.captcha_provider is None:
            return None
        if token is None or not token.strip():
            raise CaptchaRequiredError("Falta el token de captcha")
        if len(token) > MAX_CAPTCHA_TOKEN_LENGTH or not _TOKEN_CHARS.fullmatch(token):
            raise CaptchaFailedError("Token de captcha mal formado")
        return token


class GetPublicConfig:
    def __init__(self, settings: RegistrationSettings) -> None:
        self._settings = settings

    def execute(self) -> PublicConfig:
        if not registration_allowed(self._settings.mode):
            return PublicConfig(open=False, captcha_provider=None, captcha_site_key=None)
        return PublicConfig(
            open=True,
            captcha_provider=self._settings.captcha_provider,
            captcha_site_key=self._settings.captcha_site_key,
        )
