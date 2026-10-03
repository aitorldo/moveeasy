"""Atributos de la cookie de refresh por entorno (spec 03, RN-13): Secure solo en pro."""

from fastapi import Response

from moveeasy.infrastructure.config import Settings
from moveeasy.interfaces.api.cookies import clear_refresh_cookie, set_refresh_cookie
from tests.settings_helpers import pro_settings


def header_of(settings: Settings, clear: bool = False) -> str:
    response = Response()
    (clear_refresh_cookie if clear else lambda r, s: set_refresh_cookie(r, "valor", s))(
        response, settings
    )
    return response.headers["set-cookie"].lower()


def test_cookie_is_secure_and_httponly_in_pro():
    for clear in (False, True):
        header = header_of(pro_settings(), clear)
        assert "secure" in header and "httponly" in header and "samesite=lax" in header
        assert "path=/api/v1/auth" in header


def test_cookie_is_httponly_but_not_secure_in_dev():
    header = header_of(Settings(app_env="dev"))
    assert "httponly" in header and "secure" not in header
