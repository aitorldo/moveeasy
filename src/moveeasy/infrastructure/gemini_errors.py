"""Traducción de los errores del SDK de Gemini a los del asistente (spec 07a RN-23).

Nunca se propaga el mensaje del proveedor (puede llevar la clave, el modelo o contenido): solo la
categoría. El límite de peticiones del nivel gratuito (429) es `PROVIDER_LIMIT`.
"""

import httpx
from google.genai import errors

from moveeasy.application.assistant.errors import AssistantUnavailableError, UnavailableReason

_RETRYABLE_CODES = {408, 429, 500, 502, 503, 504}


def provider_status(exc: BaseException) -> int | None:
    return exc.code if isinstance(exc, errors.APIError) else None


def is_retryable(exc: BaseException) -> bool:
    code = provider_status(exc)
    if code is not None:
        return code in _RETRYABLE_CODES or code >= 500
    return isinstance(exc, httpx.TransportError | OSError) and not isinstance(exc, TimeoutError)


def translate_provider_error(exc: BaseException) -> AssistantUnavailableError:
    """Categoría para el usuario (503 amable) y para el log; el error original no se encadena."""
    if isinstance(exc, TimeoutError | httpx.TimeoutException):
        return AssistantUnavailableError(UnavailableReason.TIMEOUT)
    code = provider_status(exc)
    if code == 429:
        return AssistantUnavailableError(UnavailableReason.PROVIDER_LIMIT)
    return AssistantUnavailableError(UnavailableReason.PROVIDER_DOWN)
