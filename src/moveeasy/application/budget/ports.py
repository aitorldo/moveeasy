"""Puertos del presupuesto orientativo (spec 11 §10); las implementaciones, en `infrastructure`."""

from abc import ABC, abstractmethod
from uuid import UUID

from moveeasy.domain.budget import PlanSummary, StoredBudgetInputs
from moveeasy.domain.budget_tariff import Tariff
from moveeasy.domain.geo import Municipality


class MunicipalityCatalog(ABC):
    """Catálogo de municipios en memoria: la única fuente de ubicación (D4)."""

    @property
    @abstractmethod
    def synthetic(self) -> bool:
        """Datos de prueba: se rechazan en producción."""

    @property
    @abstractmethod
    def attribution(self) -> str:
        """Texto de atribución del origen de los datos (se muestra junto al presupuesto)."""

    @abstractmethod
    def browse(self, limit: int) -> list[Municipality]:
        """Lista desplegable sin texto (los más poblados); `InvalidSearchQueryError` si no vale."""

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


class BudgetInputsReader(ABC):
    """Lectura de las entradas del presupuesto. SOLO LECTURA y filtrada por propietario en la
    consulta (AC-16): es el puerto que usará la herramienta del asistente. No hereda escrituras."""

    @abstractmethod
    async def get(self, owner_id: UUID, move_id: UUID) -> StoredBudgetInputs | None: ...


class BudgetInputsRepository(BudgetInputsReader, ABC):
    @abstractmethod
    async def upsert(self, stored: StoredBudgetInputs) -> tuple[StoredBudgetInputs, bool]:
        """Crea o actualiza las entradas de `stored.owner_id`/`stored.move_id`. Devuelve lo guardado
        (una actualización conserva `created_at`) y si se creó."""

    @abstractmethod
    async def delete(self, owner_id: UUID, move_id: UUID) -> bool:
        """False si no existían."""


class PlanSummaryProvider(ABC):
    """Adapta el plan de cajas existente a `PlanSummary` SIN recalcularlo (D10)."""

    @abstractmethod
    async def get_summary(self, owner_id: UUID, move_id: UUID) -> PlanSummary:
        """`NoInventoryError` sin inventario; `ResourceNotFoundError` si la mudanza no existe."""
