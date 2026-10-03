from moveeasy.domain.enums import InvalidImageReason


class DomainError(Exception):
    """Base de los errores de dominio."""


class InvalidImageError(DomainError):
    def __init__(self, reason: InvalidImageReason) -> None:
        self.reason = reason
        super().__init__(f"Imagen inválida: {reason.name}")


class InvalidCatalogError(DomainError, ValueError):
    """El catálogo incumple sus invariantes."""


class InvalidPackingRulesError(DomainError, ValueError):
    """Las reglas de embalaje incumplen sus invariantes."""


class InvalidInventoryError(DomainError, ValueError):
    """Un inventario (objeto, habitación o conjunto de habitaciones) incumple sus invariantes."""


class InvalidEmailError(DomainError, ValueError):
    """El email no cumple el formato (el mensaje no incluye el valor recibido)."""
