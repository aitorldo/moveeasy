from typing import Annotated

from fastapi import APIRouter, Depends, Response

from moveeasy.application.register_user_public import GetPublicConfig
from moveeasy.interfaces.api.auth_schemas import (
    PublicConfigCaptcha,
    PublicConfigRegistration,
    PublicConfigResponse,
)
from moveeasy.interfaces.api.dependencies import get_public_config

router = APIRouter(prefix="/api/v1/config", tags=["config"])


@router.get("/public", response_model=PublicConfigResponse)
async def public_config(
    response: Response, use_case: Annotated[GetPublicConfig, Depends(get_public_config)]
) -> PublicConfigResponse:
    """Modo de registro y datos públicos del captcha (spec 03c §5.4). Sin autenticación y sin
    caché: solo `open`, `provider` y `site_key`; nunca secretos."""
    response.headers["Cache-Control"] = "no-store"
    config = use_case.execute()
    captcha = (
        PublicConfigCaptcha(provider=config.captcha_provider, site_key=config.captcha_site_key)
        if config.open and config.captcha_provider and config.captcha_site_key
        else None
    )
    return PublicConfigResponse(
        registration=PublicConfigRegistration(open=config.open, captcha=captcha)
    )
