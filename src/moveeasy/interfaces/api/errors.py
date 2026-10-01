import logging
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from moveeasy.application.errors import (
    InvalidVisionResponseError,
    VisionProviderTimeoutError,
    VisionProviderUnavailableError,
)
from moveeasy.domain.enums import InvalidImageReason
from moveeasy.domain.exceptions import InvalidImageError
from moveeasy.interfaces.api.security import SECURITY_HEADERS

logger = logging.getLogger("moveeasy.api")

# Formato común de errores: {"error": {"code": "...", "message": "..."}}.
# Mensajes genéricos: nunca trazas, clases internas ni texto del proveedor (R-08).
IMAGE_TOO_LARGE = ("IMAGE_TOO_LARGE", "La imagen supera el tamaño máximo permitido.")
RATE_LIMITED = ("RATE_LIMITED", "Demasiadas peticiones. Inténtalo de nuevo más tarde.")
_INVALID_IMAGE = (400, "INVALID_IMAGE", "La imagen no es válida.")
_UNSUPPORTED = (
    415,
    "UNSUPPORTED_MEDIA_TYPE",
    "Formato de imagen no admitido. Usa JPEG, PNG o WEBP.",
)
_TOO_LARGE = (413, *IMAGE_TOO_LARGE)

_IMAGE_REASON_TO_ERROR = {
    InvalidImageReason.EMPTY: _INVALID_IMAGE,
    InvalidImageReason.SIGNATURE_MISMATCH: _INVALID_IMAGE,
    InvalidImageReason.CORRUPTED: _INVALID_IMAGE,
    InvalidImageReason.UNSUPPORTED_TYPE: _UNSUPPORTED,
    InvalidImageReason.TOO_LARGE: _TOO_LARGE,
}

_HTTP_ERRORS = {
    404: ("NOT_FOUND", "Recurso no encontrado."),
    405: ("METHOD_NOT_ALLOWED", "Método no permitido."),
    413: IMAGE_TOO_LARGE,
}


def error_payload(code: str, message: str) -> dict[str, Any]:
    return {"error": {"code": code, "message": message}}


def error_response(
    status_code: int, code: str, message: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(error_payload(code, message), status_code=status_code, headers=headers)


async def invalid_image_handler(request: Request, exc: Exception) -> JSONResponse:
    reason = cast(InvalidImageError, exc).reason
    status, code, message = _IMAGE_REASON_TO_ERROR[reason]
    logger.info("request_rejected code=%s reason=%s", code, reason.name)
    return error_response(status, code, message)


def _vision_handler(status: int, code: str, message: str):
    async def handler(request: Request, exc: Exception) -> JSONResponse:
        return error_response(status, code, message)

    return handler


async def validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    return error_response(422, "VALIDATION_ERROR", "La solicitud no es válida.")


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    http_exc = cast(StarletteHTTPException, exc)
    code, message = _HTTP_ERRORS.get(http_exc.status_code, ("HTTP_ERROR", "Error en la solicitud."))
    return error_response(http_exc.status_code, code, message, headers=dict(http_exc.headers or {}))


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    # Este handler corre fuera de los middlewares de usuario, por eso añade las cabeceras él mismo.
    logger.error("unhandled_exception", exc_info=(type(exc), exc, None))
    return error_response(
        500, "INTERNAL_ERROR", "Error interno del servidor.", headers=SECURITY_HEADERS
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(InvalidImageError, invalid_image_handler)
    app.add_exception_handler(
        VisionProviderUnavailableError,
        _vision_handler(503, "VISION_UNAVAILABLE", "El servicio de análisis no está disponible."),
    )
    app.add_exception_handler(
        VisionProviderTimeoutError,
        _vision_handler(504, "VISION_TIMEOUT", "El servicio de análisis tardó demasiado."),
    )
    app.add_exception_handler(
        InvalidVisionResponseError,
        _vision_handler(502, "VISION_BAD_RESPONSE", "El servicio de análisis respondió mal."),
    )
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
