from fastapi import Response

from moveeasy.infrastructure.config import Settings

REFRESH_COOKIE_NAME = "refresh_token"


def set_refresh_cookie(response: Response, token: str, settings: Settings) -> None:
    """Cookie HttpOnly (no accesible desde JS), Secure en pro, SameSite=Lax (RN-13)."""
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        token,
        max_age=settings.refresh_token_ttl_days * 24 * 3600,
        path=settings.refresh_cookie_path,
        secure=settings.secure_cookies,
        httponly=True,
        samesite="lax",
    )


def clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        REFRESH_COOKIE_NAME,
        path=settings.refresh_cookie_path,
        secure=settings.secure_cookies,
        httponly=True,
        samesite="lax",
    )
