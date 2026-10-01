import logging

from fastapi import Request
from fastapi.responses import JSONResponse

from moveeasy.interfaces.api.security import SECURITY_HEADERS

logger = logging.getLogger("moveeasy.api")


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    # Este handler corre fuera de los middlewares de usuario, por eso añade las cabeceras él mismo.
    logger.error("unhandled_exception", exc_info=(type(exc), exc, None))
    return JSONResponse(
        {"detail": "Internal Server Error"}, status_code=500, headers=SECURITY_HEADERS
    )
