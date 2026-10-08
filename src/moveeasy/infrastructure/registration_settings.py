"""Adaptador de `RegistrationSettings` sobre `Settings` (spec 03c). Solo expone datos públicos."""

from moveeasy.application.ports import RegistrationSettings
from moveeasy.domain.registration import RegistrationMode
from moveeasy.infrastructure.config import Settings


class SettingsRegistrationSettings(RegistrationSettings):
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @property
    def mode(self) -> RegistrationMode:
        return self._settings.registration_mode

    @property
    def captcha_provider(self) -> str | None:
        provider = self._settings.captcha_provider
        return provider if provider != "disabled" else None

    @property
    def captcha_site_key(self) -> str | None:
        return self._settings.captcha_site_key if self.captcha_provider else None
