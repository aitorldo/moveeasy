from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

if TYPE_CHECKING:
    from moveeasy.application.dto import QuotaStatus


class ApplicationError(Exception):
    """Base de los errores de la capa de aplicación."""


class VisionProviderUnavailableError(ApplicationError):
    """El proveedor de visión no está disponible (5xx, 429 o red)."""


class VisionProviderTimeoutError(ApplicationError):
    """El proveedor de visión no respondió a tiempo."""


class InvalidVisionResponseError(ApplicationError):
    """La respuesta del proveedor no es parseable o no cumple el esquema."""


class UnknownCatalogKeyError(ApplicationError):
    """La entrada del usuario usa una `catalog_key` que no existe (no se reclasifica)."""

    def __init__(self, catalog_key: str) -> None:
        self.catalog_key = catalog_key  # disponible para quien capture, pero no en el mensaje
        super().__init__("Clave de catálogo desconocida")


class InvalidEstimatedVolumeError(ApplicationError):
    """`otro` sin volumen estimado válido en [0,01, 3,00]."""


class DuplicateRoomLabelError(ApplicationError):
    """Dos habitaciones con la misma etiqueta (sin distinguir mayúsculas ni espacios extremos)."""


class EmailAlreadyRegisteredError(ApplicationError):
    """Ya existe un usuario con ese email (el índice único decide, también con concurrencia)."""


class UserNotFoundError(ApplicationError):
    """El usuario no existe (p. ej. borrado mientras su access token seguía vivo)."""


class InvalidCredentialsError(ApplicationError):
    """Email o contraseña incorrectos (o cuenta inactiva). Mensaje único: no revela cuál falló."""

    def __init__(self) -> None:
        super().__init__("Credenciales inválidas")


class InvalidAccessTokenError(ApplicationError):
    """El access token no es válido (firma, algoritmo, claims o caducidad). Mensaje genérico."""

    def __init__(self) -> None:
        super().__init__("Access token inválido")


class InvalidRefreshTokenError(ApplicationError):
    """Refresh token inexistente, caducado, revocado o reutilizado. Mensaje genérico.

    `reused` y `user_id` son para el registro de seguridad (RN-12); no salen en la respuesta.
    """

    def __init__(self, *, reused: bool = False, user_id: UUID | None = None) -> None:
        self.reused = reused
        self.user_id = user_id
        super().__init__("Refresh token inválido")


class StorageUnavailableError(ApplicationError):
    """La base de datos no está disponible. Sin detalles (host, usuario, mensaje del servidor)."""

    def __init__(self) -> None:
        super().__init__("Almacenamiento no disponible")


class QuotaExceededError(ApplicationError):
    """Se agotó la cuota diaria de análisis. Lleva el estado de la cuota para la respuesta."""

    def __init__(self, status: "QuotaStatus") -> None:
        self.status = status
        super().__init__("Cuota diaria agotada")


class AnalysisNotEnabledError(ApplicationError):
    """La cuota efectiva del usuario es 0: el análisis no está habilitado para su cuenta."""

    def __init__(self) -> None:
        super().__init__("Análisis no habilitado")


class AnalysisCapacityReachedError(ApplicationError):
    """Se agotó el tope global diario. No lleva el valor del tope: nunca se revela (spec 03b)."""

    def __init__(self, resets_at: datetime) -> None:
        self.resets_at = resets_at  # próxima medianoche UTC
        super().__init__("Capacidad diaria de análisis agotada")


class InvalidQuotaOverrideError(ApplicationError):
    """El override de cuota está fuera del rango permitido (spec 03b, RN-8)."""


class WrongPasswordError(ApplicationError):
    """La contraseña actual no coincide (acciones sensibles como borrar la cuenta)."""

    def __init__(self) -> None:
        super().__init__("Contraseña incorrecta")


class ResourceNotFoundError(ApplicationError):
    """El recurso no existe o es de otro usuario (spec 06 RN-11: siempre `404`, nunca `403`)."""


class ResourceLimitReachedError(ApplicationError):
    """Se alcanzó un límite por usuario (mudanzas, habitaciones u objetos). Nada se guardó."""

    def __init__(self, resource: str) -> None:
        self.resource = resource  # "moves" | "rooms" | "items": no sale en el mensaje de la API
        super().__init__("Límite de recursos alcanzado")


class CatalogKeyUnknownError(ApplicationError):
    """Un endpoint de inventario recibió una `catalog_key` que no existe (spec 06 §7).

    Como `UnknownCatalogKeyError` (spec 02) pero para el inventario: el frontend muestra el mismo
    mensaje para ambos. La clave recibida no se incluye en el mensaje.
    """

    def __init__(self, catalog_key: str) -> None:
        self.catalog_key = catalog_key
        super().__init__("Clave de catálogo desconocida")


class ItemNotResolvableError(ApplicationError):
    """La acción pedida no se puede aplicar al objeto (no está pendiente de revisión o faltan
    los datos que la acción necesita)."""


class LabelRenderError(ApplicationError):
    """No se pudo generar el PDF de etiquetas (fallo del motor, tiempo o tamaño excedidos).
    Mensaje genérico: sin detalles internos (spec 08 §6)."""

    def __init__(self) -> None:
        super().__init__("No se pudieron generar las etiquetas")


class BudgetInputsNotFoundError(ApplicationError):
    """La mudanza existe pero aún no tiene entradas del presupuesto (spec 11)."""
