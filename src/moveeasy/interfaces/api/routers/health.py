import logging
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from moveeasy.application.ports import ReadinessProbe
from moveeasy.infrastructure.config import Settings, get_settings
from moveeasy.interfaces.api.dependencies import get_readiness_probe
from moveeasy.interfaces.api.errors import error_response
from moveeasy.interfaces.api.schemas import ErrorResponse

router = APIRouter()
logger = logging.getLogger("moveeasy.api")


class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str


class ReadyResponse(BaseModel):
    status: str


@router.get("/health/live", response_model=HealthResponse)
@router.get("/health", response_model=HealthResponse, include_in_schema=False)  # alias spec 00
def live(settings: Annotated[Settings, Depends(get_settings)]) -> HealthResponse:
    """Liveness: el proceso responde. No toca la BD."""
    return HealthResponse(status="ok", version=settings.app_version, environment=settings.app_env)


@router.get(
    "/health/ready",
    response_model=ReadyResponse,
    responses={503: {"model": ErrorResponse, "description": "NOT_READY: la BD no responde"}},
)
async def ready(
    probe: Annotated[ReadinessProbe, Depends(get_readiness_probe)],
) -> ReadyResponse | JSONResponse:
    """Readiness: las dependencias (BD) responden. 503 si no."""
    try:
        is_ready = await probe.check()
    except Exception as exc:  # defensa: la sonda no debería lanzar, pero un 500 no ayuda a nadie
        logger.warning("readiness_probe_raised reason=%s", type(exc).__name__)
        is_ready = False
    if not is_ready:
        return error_response(503, "NOT_READY", "La base de datos no está disponible.")
    return ReadyResponse(status="ready")
