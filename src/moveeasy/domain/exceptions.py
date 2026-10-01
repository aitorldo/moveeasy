from moveeasy.domain.enums import InvalidImageReason


class DomainError(Exception):
    """Base de los errores de dominio."""


class InvalidImageError(DomainError):
    def __init__(self, reason: InvalidImageReason) -> None:
        self.reason = reason
        super().__init__(f"Imagen inválida: {reason.name}")


class InvalidCatalogError(DomainError, ValueError):
    """El catálogo incumple sus invariantes."""
