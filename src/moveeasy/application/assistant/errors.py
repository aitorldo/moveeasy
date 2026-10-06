"""Errores del asistente (spec 07a §6). Ninguno lleva contenido de mensajes ni detalles del
proveedor: el mapa a HTTP está en `interfaces/api/errors.py` y el detalle solo va al log."""

from datetime import datetime
from enum import StrEnum

from moveeasy.application.dto import QuotaStatus
from moveeasy.application.errors import ApplicationError


class UnavailableReason(StrEnum):
    PROVIDER_LIMIT = "provider_limit"  # 429 del nivel gratuito (RN-23)
    PROVIDER_DOWN = "provider_down"  # 5xx, red, clave inválida...
    TIMEOUT = "timeout"
    INDEX_MISMATCH = "index_mismatch"  # modelo o dimensión de los chunks ≠ configuración
    STORAGE = "storage"  # BD vectorial inalcanzable


class AssistantUnavailableError(ApplicationError):
    """`503 ASSISTANT_UNAVAILABLE`. `refundable`: el proveedor no llegó a procesar nada, así que
    la unidad de cuota se devuelve (RN-21); un timeout pudo costar dinero y no se devuelve."""

    def __init__(self, reason: UnavailableReason) -> None:
        self.reason = reason
        super().__init__(f"Asistente no disponible: {reason.value}")

    @property
    def refundable(self) -> bool:
        return self.reason in (UnavailableReason.PROVIDER_LIMIT, UnavailableReason.PROVIDER_DOWN)


class AssistantNotEnabledError(ApplicationError):
    """Cuota efectiva 0 (override 0 o por defecto 0) o `ASSISTANT_ENABLED=false`: sin tocar
    contadores ni llamar al LLM (`403 ASSISTANT_NOT_ENABLED`)."""

    def __init__(self) -> None:
        super().__init__("Asistente no habilitado")


class AssistantQuotaExceededError(ApplicationError):
    """Cuota diaria de mensajes agotada (`429 QUOTA_EXCEEDED`, con `details`)."""

    def __init__(self, status: QuotaStatus) -> None:
        self.status = status
        super().__init__("Cuota diaria de mensajes agotada")


class AssistantCapacityReachedError(ApplicationError):
    """Tope global diario agotado (`429 ASSISTANT_CAPACITY_REACHED`). No lleva el valor del tope."""

    def __init__(self, resets_at: datetime) -> None:
        self.resets_at = resets_at
        super().__init__("Capacidad diaria del asistente agotada")


class KnowledgeIndexMismatchError(ApplicationError):
    """Los chunks guardados usan otro modelo o dimensión de embeddings que la configuración."""

    def __init__(self) -> None:
        super().__init__("El índice de conocimiento no coincide con el modelo de embeddings")


class KnowledgeValidationError(ApplicationError):
    """Documentos de conocimiento inválidos: la ingesta aborta sin cambios parciales. Lleva los
    problemas (rutas e ids, nunca contenido)."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("Documentos de conocimiento no válidos: " + "; ".join(problems))
