class ApplicationError(Exception):
    """Base de los errores de la capa de aplicación."""


class VisionProviderUnavailableError(ApplicationError):
    """El proveedor de visión no está disponible (5xx, 429 o red)."""


class VisionProviderTimeoutError(ApplicationError):
    """El proveedor de visión no respondió a tiempo."""


class InvalidVisionResponseError(ApplicationError):
    """La respuesta del proveedor no es parseable o no cumple el esquema."""
