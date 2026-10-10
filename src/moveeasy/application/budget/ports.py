"""Puertos del presupuesto orientativo (spec 11 §10); las implementaciones, en `infrastructure`."""

from abc import ABC, abstractmethod

from moveeasy.domain.budget_tariff import Tariff
from moveeasy.domain.geo import Municipality


class MunicipalityCatalog(ABC):
    """Catálogo de municipios en memoria: la única fuente de ubicación (D4)."""

    @property
    @abstractmethod
    def synthetic(self) -> bool:
        """Datos de prueba: se rechazan en producción."""

    @abstractmethod
    def get(self, ine_code: str) -> Municipality:
        """`UnknownMunicipalityError` si el código no existe (mal formado, vacío o inexistente)."""

    @abstractmethod
    def search(self, query: str, limit: int) -> list[Municipality]:
        """`InvalidSearchQueryError` si el texto o el límite no son válidos."""


class TariffProvider(ABC):
    """Tarifario cargado y validado al arrancar. Solo lectura."""

    @abstractmethod
    def get_tariff(self) -> Tariff:
        """`BudgetUnavailableError` si no hay tarifario (la app arranca sin presupuesto)."""
