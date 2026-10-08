"""Fakes de la spec 03c: ajustes de registro y verificador de captcha con registro de llamadas."""

from moveeasy.application.dto import CaptchaOutcome
from moveeasy.application.ports import CaptchaVerifier, RegistrationSettings
from moveeasy.domain.registration import RegistrationMode


class FakeRegistrationSettings(RegistrationSettings):
    def __init__(
        self,
        mode: RegistrationMode = RegistrationMode.OPEN,
        captcha_provider: str | None = "turnstile",
        site_key: str | None = "site-key-publica",
    ) -> None:
        self._mode, self._provider, self._site_key = mode, captcha_provider, site_key

    @property
    def mode(self) -> RegistrationMode:
        return self._mode

    @property
    def captcha_provider(self) -> str | None:
        return self._provider

    @property
    def captcha_site_key(self) -> str | None:
        return self._site_key


class FakeCaptchaVerifier(CaptchaVerifier):
    def __init__(self, outcome: CaptchaOutcome = CaptchaOutcome.PASSED) -> None:
        self.outcome = outcome
        self.calls: list[tuple[str, str]] = []
        self.events: list[str] | None = None

    async def verify(self, token: str, expected_action: str) -> CaptchaOutcome:
        self.calls.append((token, expected_action))
        if self.events is not None:
            self.events.append("captcha")
        return self.outcome
