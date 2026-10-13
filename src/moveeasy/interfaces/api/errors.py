import logging
import math
from datetime import UTC, datetime
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from moveeasy.application.assistant.errors import (
    AssistantCapacityReachedError,
    AssistantNotEnabledError,
    AssistantQuotaExceededError,
    AssistantUnavailableError,
)
from moveeasy.application.dto import QuotaStatus
from moveeasy.application.errors import (
    AnalysisCapacityReachedError,
    AnalysisNotEnabledError,
    BudgetInputsNotFoundError,
    CatalogKeyUnknownError,
    DuplicateRoomLabelError,
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    InvalidEstimatedVolumeError,
    InvalidVisionResponseError,
    ItemNotResolvableError,
    LabelRenderError,
    QuotaExceededError,
    ResourceLimitReachedError,
    ResourceNotFoundError,
    StorageUnavailableError,
    UnknownCatalogKeyError,
    UserNotFoundError,
    VisionProviderTimeoutError,
    VisionProviderUnavailableError,
    WrongPasswordError,
)
from moveeasy.domain.assistant import InvalidAssistantInputError
from moveeasy.domain.enums import InvalidImageReason
from moveeasy.domain.exceptions import (
    BudgetUnavailableError,
    CaptchaFailedError,
    CaptchaRequiredError,
    CaptchaUnavailableError,
    EstimateNotSupportedError,
    ExpectedVersionRequiredError,
    InvalidBudgetInputsError,
    InvalidDueDateError,
    InvalidEmailError,
    InvalidImageError,
    InvalidInventoryError,
    InvalidMoveDateError,
    InvalidMoveProfileError,
    InvalidPlannerTextError,
    InvalidScenarioError,
    InvalidSearchQueryError,
    ItemNotFoundError,
    LimitReachedError,
    NoBoxesMatchError,
    NoInventoryError,
    PlannerNotFoundError,
    PlanTooLargeError,
    RegistrationClosedError,
    TemplateItemNotDeletableError,
    TooManyBoxesError,
    UnknownMunicipalityError,
    VersionConflictError,
    WeakPasswordError,
)
from moveeasy.interfaces.api.rate_limiting import (
    AssistantRateLimitExceededError,
    RateLimitExceededError,
)
from moveeasy.interfaces.api.security import SECURITY_HEADERS

logger = logging.getLogger("moveeasy.api")

# Formato común de errores: {"error": {"code": "...", "message": "..."}}.
# Mensajes genéricos: nunca trazas, clases internas ni texto del proveedor (R-08).
IMAGE_TOO_LARGE = ("IMAGE_TOO_LARGE", "La imagen supera el tamaño máximo permitido.")
ASSISTANT_UNAVAILABLE = (
    "ASSISTANT_UNAVAILABLE",
    "El asistente no está disponible ahora mismo. Inténtalo de nuevo en unos minutos.",
)
ASSISTANT_NOT_ENABLED = (
    "ASSISTANT_NOT_ENABLED",
    "El asistente no está habilitado para tu cuenta.",
)
PAYLOAD_TOO_LARGE = ("PAYLOAD_TOO_LARGE", "El cuerpo de la petición supera el tamaño máximo.")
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
    401: ("UNAUTHORIZED", "Autenticación requerida."),
    403: ("FORBIDDEN", "Acceso denegado."),
    404: ("NOT_FOUND", "Recurso no encontrado."),
    405: ("METHOD_NOT_ALLOWED", "Método no permitido."),
    413: IMAGE_TOO_LARGE,
}


def error_payload(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    """`details` es opcional y solo lo usa QUOTA_EXCEEDED (limit, used, resets_at): nunca
    información interna (spec 00 §6)."""
    error: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return {"error": error}


_VALIDATION_ERROR = ("VALIDATION_ERROR", "La solicitud no es válida.")
REGISTRATION_CLOSED = ("REGISTRATION_CLOSED", "El registro está cerrado por ahora.")


def error_response(
    status_code: int,
    code: str,
    message: str,
    headers: dict[str, str] | None = None,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    return JSONResponse(
        error_payload(code, message, details), status_code=status_code, headers=headers
    )


async def invalid_image_handler(request: Request, exc: Exception) -> JSONResponse:
    reason = cast(InvalidImageError, exc).reason
    status, code, message = _IMAGE_REASON_TO_ERROR[reason]
    logger.info("request_rejected code=%s reason=%s", code, reason.name)
    return error_response(status, code, message)


def _vision_handler(status: int, code: str, message: str):
    async def handler(request: Request, exc: Exception) -> JSONResponse:
        return error_response(status, code, message)

    return handler


async def estimate_not_supported_handler(request: Request, exc: Exception) -> JSONResponse:
    reason = cast(EstimateNotSupportedError, exc).reason
    return error_response(
        422,
        "ESTIMATE_NOT_SUPPORTED",
        "No podemos estimar esta mudanza (islas, Ceuta, Melilla o fuera de la península). "
        "Pide presupuestos a empresas de mudanzas.",
        details={"reason": reason},
    )


async def validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    return error_response(422, "VALIDATION_ERROR", "La solicitud no es válida.")


async def rate_limit_handler(request: Request, exc: Exception) -> JSONResponse:
    retry_after = cast(RateLimitExceededError, exc).retry_after
    return error_response(429, *RATE_LIMITED, headers={"Retry-After": str(retry_after)})


async def assistant_rate_limit_handler(request: Request, exc: Exception) -> JSONResponse:
    retry_after = cast(AssistantRateLimitExceededError, exc).retry_after
    return error_response(
        429,
        "ASSISTANT_RATE_LIMITED",
        "Estás enviando mensajes muy rápido. Espera un momento y vuelve a intentarlo.",
        headers={"Retry-After": str(retry_after)},
    )


def _seconds_until(resets_at: datetime) -> int:
    return max(1, math.ceil((resets_at - datetime.now(UTC)).total_seconds()))


async def capacity_reached_handler(request: Request, exc: Exception) -> JSONResponse:
    """Tope global agotado (spec 03b, RN-4): sin `details`, para no revelar el valor del tope."""
    retry_after = _seconds_until(cast(AnalysisCapacityReachedError, exc).resets_at)
    return error_response(
        429,
        "ANALYSIS_CAPACITY_REACHED",
        "El servicio de análisis está al máximo por hoy. Vuelve mañana.",
        headers={"Retry-After": str(retry_after)},
    )


async def quota_exceeded_handler(request: Request, exc: Exception) -> JSONResponse:
    status = cast(QuotaExceededError, exc).status
    retry_after = _seconds_until(status.resets_at)
    return error_response(
        429,
        "QUOTA_EXCEEDED",
        "Has agotado tu cuota diaria de análisis. Se renueva a medianoche UTC.",
        headers={"Retry-After": str(retry_after)},
        details=quota_details(status),
    )


def quota_details(status: QuotaStatus) -> dict[str, Any]:
    return {
        "limit": status.limit,
        "used": status.used,
        "resets_at": status.resets_at.astimezone(UTC).isoformat().replace("+00:00", "Z"),
    }


async def assistant_capacity_handler(request: Request, exc: Exception) -> JSONResponse:
    """Tope global del chat (07a RN-18): misma forma que el del análisis, sin `details`."""
    retry_after = _seconds_until(cast(AssistantCapacityReachedError, exc).resets_at)
    return error_response(
        429,
        "ASSISTANT_CAPACITY_REACHED",
        "El asistente está al máximo por hoy. Vuelve mañana.",
        headers={"Retry-After": str(retry_after)},
    )


async def assistant_quota_handler(request: Request, exc: Exception) -> JSONResponse:
    status = cast(AssistantQuotaExceededError, exc).status
    return error_response(
        429,
        "QUOTA_EXCEEDED",
        "Has agotado tu cuota diaria de mensajes del asistente. Se renueva a medianoche UTC.",
        headers={"Retry-After": str(_seconds_until(status.resets_at))},
        details=quota_details(status),
    )


async def assistant_unavailable_handler(request: Request, exc: Exception) -> JSONResponse:
    # Solo la categoría al log (RN-23); el mensaje al usuario es siempre el mismo
    logger.warning("assistant_unavailable reason=%s", cast(AssistantUnavailableError, exc).reason)
    return error_response(503, *ASSISTANT_UNAVAILABLE)


async def user_not_found_handler(request: Request, exc: Exception) -> JSONResponse:
    """Token válido de un usuario que ya no existe (o inactivo): 401, nunca un 500 (spec 03)."""
    return error_response(401, *_HTTP_ERRORS[401], headers={"WWW-Authenticate": "Bearer"})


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
    # Spec 02 §6.2: errores de la entrada del usuario -> 422. Mensajes genéricos: ni la clave,
    # ni la etiqueta, ni el volumen enviados se devuelven (R-04, R-08).
    app.add_exception_handler(
        UnknownCatalogKeyError,
        _vision_handler(422, "UNKNOWN_CATALOG_KEY", "Hay un objeto con una clave desconocida."),
    )
    app.add_exception_handler(
        DuplicateRoomLabelError,
        _vision_handler(422, "DUPLICATE_ROOM_LABEL", "Hay habitaciones con la misma etiqueta."),
    )
    # Inventario (spec 06). `CATALOG_KEY_UNKNOWN` y `UNKNOWN_CATALOG_KEY` llevan EL MISMO mensaje:
    # el frontend los muestra igual. Un recurso de otro usuario es un 404 como cualquier otro.
    app.add_exception_handler(
        CatalogKeyUnknownError,
        _vision_handler(422, "CATALOG_KEY_UNKNOWN", "Hay un objeto con una clave desconocida."),
    )
    app.add_exception_handler(
        ItemNotResolvableError,
        _vision_handler(422, "ITEM_NOT_RESOLVABLE", "No se puede resolver el objeto así."),
    )
    app.add_exception_handler(ResourceNotFoundError, _vision_handler(404, *_HTTP_ERRORS[404]))
    app.add_exception_handler(
        ResourceLimitReachedError,
        _vision_handler(409, "RESOURCE_LIMIT_REACHED", "Has alcanzado el límite permitido."),
    )
    # El plan de cajas supera el máximo configurado: límite de recursos, no error de formato
    app.add_exception_handler(
        PlanTooLargeError,
        _vision_handler(409, "RESOURCE_LIMIT_REACHED", "Has alcanzado el límite permitido."),
    )
    # Etiquetas de cajas (spec 08 §6): errores de negocio -> 422; el fallo del motor -> 500 genérico
    app.add_exception_handler(
        NoBoxesMatchError,
        _vision_handler(422, "NO_BOXES_MATCH", "No hay cajas que etiquetar con ese filtro."),
    )
    app.add_exception_handler(
        TooManyBoxesError,
        _vision_handler(
            422, "TOO_MANY_BOXES", "Hay demasiadas cajas para un solo PDF. Filtra por habitación."
        ),
    )
    app.add_exception_handler(
        LabelRenderError,
        _vision_handler(
            500, "LABEL_RENDER_FAILED", "No se pudieron generar las etiquetas. Inténtalo de nuevo."
        ),
    )
    # Planificador (spec 09 §6). 404 uniforme para tareas ajenas; `PLANNER_NOT_FOUND` solo cuando la
    # mudanza es del usuario y aún no tiene planificador. Mensajes sin valores recibidos.
    app.add_exception_handler(
        PlannerNotFoundError,
        _vision_handler(404, "PLANNER_NOT_FOUND", "Esta mudanza todavía no tiene planificador."),
    )
    app.add_exception_handler(ItemNotFoundError, _vision_handler(404, *_HTTP_ERRORS[404]))
    app.add_exception_handler(
        VersionConflictError,
        _vision_handler(
            409, "VERSION_CONFLICT", "El planificador ha cambiado desde que lo abriste. Recárgalo."
        ),
    )
    app.add_exception_handler(
        LimitReachedError,
        _vision_handler(
            409, "LIMIT_REACHED", "Has alcanzado el máximo de tareas del planificador."
        ),
    )
    app.add_exception_handler(
        TemplateItemNotDeletableError,
        _vision_handler(
            422, "TEMPLATE_ITEM_NOT_DELETABLE", "Esta tarea no se puede borrar: puedes omitirla."
        ),
    )
    app.add_exception_handler(
        InvalidMoveDateError,
        _vision_handler(422, "INVALID_MOVE_DATE", "La fecha de mudanza no es válida."),
    )
    app.add_exception_handler(
        InvalidDueDateError,
        _vision_handler(422, "INVALID_DUE_DATE", "La fecha límite no es válida."),
    )
    # Control de registro y captcha (spec 03c §5.3). Los códigos de Cloudflare no llegan al cliente.
    app.add_exception_handler(RegistrationClosedError, _vision_handler(403, *REGISTRATION_CLOSED))
    app.add_exception_handler(
        CaptchaRequiredError,
        _vision_handler(422, "CAPTCHA_REQUIRED", "Completa la verificación para registrarte."),
    )
    app.add_exception_handler(
        CaptchaFailedError,
        _vision_handler(
            422, "CAPTCHA_FAILED", "No se pudo validar la verificación. Complétala de nuevo."
        ),
    )
    app.add_exception_handler(
        CaptchaUnavailableError,
        _vision_handler(
            503,
            "CAPTCHA_UNAVAILABLE",
            "El servicio de verificación no está disponible. Inténtalo más tarde.",
        ),
    )
    # Presupuesto orientativo (spec 11 §7). Mensajes accionables, sin valores recibidos.
    app.add_exception_handler(
        BudgetInputsNotFoundError,
        _vision_handler(
            404, "BUDGET_INPUTS_NOT_FOUND", "Todavía no has indicado los datos del presupuesto."
        ),
    )
    app.add_exception_handler(
        NoInventoryError,
        _vision_handler(
            409,
            "NO_INVENTORY",
            "Aún no hay inventario del que calcular el presupuesto. Analiza o añade habitaciones.",
        ),
    )
    app.add_exception_handler(EstimateNotSupportedError, estimate_not_supported_handler)
    app.add_exception_handler(
        UnknownMunicipalityError,
        _vision_handler(
            422, "UNKNOWN_MUNICIPALITY", "Elige un municipio de la lista de sugerencias."
        ),
    )
    app.add_exception_handler(
        InvalidSearchQueryError,
        _vision_handler(422, "VALIDATION_ERROR", "Escribe entre 2 y 60 caracteres para buscar."),
    )
    app.add_exception_handler(InvalidBudgetInputsError, _vision_handler(422, *_VALIDATION_ERROR))
    app.add_exception_handler(InvalidMoveProfileError, _vision_handler(422, *_VALIDATION_ERROR))
    app.add_exception_handler(
        InvalidScenarioError,
        _vision_handler(422, "INVALID_SCENARIO", "El escenario elegido no es válido."),
    )
    app.add_exception_handler(
        BudgetUnavailableError,
        _vision_handler(
            503, "BUDGET_UNAVAILABLE", "El presupuesto no está disponible ahora mismo."
        ),
    )
    # Autenticación (spec 03). Mensajes genéricos: no revelan si el email existe ni qué falló.
    app.add_exception_handler(
        EmailAlreadyRegisteredError,
        _vision_handler(409, "EMAIL_ALREADY_REGISTERED", "El email ya está registrado."),
    )
    app.add_exception_handler(
        InvalidCredentialsError,
        _vision_handler(401, "INVALID_CREDENTIALS", "Email o contraseña incorrectos."),
    )
    app.add_exception_handler(UserNotFoundError, user_not_found_handler)
    app.add_exception_handler(
        WrongPasswordError, _vision_handler(403, "FORBIDDEN", "Contraseña incorrecta.")
    )
    app.add_exception_handler(RateLimitExceededError, rate_limit_handler)
    # Asistente (spec 07a). El subtipo del rate limit gana al genérico por su posición en la MRO.
    app.add_exception_handler(AssistantRateLimitExceededError, assistant_rate_limit_handler)
    app.add_exception_handler(AssistantQuotaExceededError, assistant_quota_handler)
    app.add_exception_handler(AssistantCapacityReachedError, assistant_capacity_handler)
    app.add_exception_handler(AssistantUnavailableError, assistant_unavailable_handler)
    app.add_exception_handler(
        AssistantNotEnabledError, _vision_handler(403, *ASSISTANT_NOT_ENABLED)
    )
    app.add_exception_handler(QuotaExceededError, quota_exceeded_handler)
    app.add_exception_handler(AnalysisCapacityReachedError, capacity_reached_handler)
    app.add_exception_handler(
        AnalysisNotEnabledError,
        _vision_handler(
            403, "ANALYSIS_NOT_ENABLED", "El análisis no está habilitado para tu cuenta."
        ),
    )
    app.add_exception_handler(
        StorageUnavailableError,
        _vision_handler(503, "SERVICE_UNAVAILABLE", "Servicio no disponible. Inténtalo más tarde."),
    )
    for error_type in (
        InvalidEstimatedVolumeError,
        InvalidInventoryError,
        InvalidEmailError,
        WeakPasswordError,
        InvalidAssistantInputError,
        InvalidPlannerTextError,
        ExpectedVersionRequiredError,
    ):
        app.add_exception_handler(error_type, validation_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
