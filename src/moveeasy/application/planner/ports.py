"""Puertos del planificador (spec 09 §7). Las implementaciones viven en `infrastructure`.

`ChecklistReader` es de SOLO LECTURA (CA-13): todos sus métodos reciben `owner_id` y filtran por él
en la consulta. Es el puerto que consumirá la spec 07c; no hereda ningún método de escritura.
"""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from moveeasy.domain.planner import ChecklistItem, MovePlanner, PlanFacts


@dataclass(frozen=True)
class ChecklistChanges:
    """Operaciones sobre los items de un planificador, ya materializadas (ids y fechas puestos)."""

    creates: tuple[ChecklistItem, ...] = ()
    updates: tuple[ChecklistItem, ...] = ()  # el item completo con sus nuevos valores
    removes: tuple[UUID, ...] = ()


class ChecklistReader(ABC):
    """Lectura del checklist. Nunca expone métodos de escritura."""

    @abstractmethod
    async def get_item(
        self, owner_id: UUID, move_id: UUID, item_id: UUID
    ) -> ChecklistItem | None: ...

    @abstractmethod
    async def list_items(self, owner_id: UUID, move_id: UUID) -> list[ChecklistItem]: ...


class ChecklistRepository(ChecklistReader, ABC):
    @abstractmethod
    async def add_custom(self, item: ChecklistItem, max_custom: int, max_total: int) -> None:
        """Guarda la tarea personalizada comprobando los límites en la MISMA transacción.
        `LimitReachedError` (sin guardar nada) si ya hay `max_custom` personalizadas o `max_total`
        tareas en total."""

    @abstractmethod
    async def save_item(self, item: ChecklistItem) -> bool:
        """Actualiza los campos editables del item de `item.owner_id`. False si no existe."""

    @abstractmethod
    async def delete_custom(self, owner_id: UUID, move_id: UUID, item_id: UUID) -> bool:
        """Borra una tarea PERSONALIZADA. False si no existe, es ajena o es de plantilla."""


class PlannerReader(ABC):
    """Lectura del planificador (spec 07c §4). Nunca expone métodos de escritura; filtra siempre por
    propietario y mudanza en la consulta."""

    @abstractmethod
    async def get(self, owner_id: UUID, move_id: UUID) -> MovePlanner | None: ...


class PlannerRepository(PlannerReader, ABC):
    @abstractmethod
    async def create(self, planner: MovePlanner, items: Sequence[ChecklistItem]) -> None:
        """Planificador y checklist inicial en UNA transacción. `VersionConflictError` si otra
        petición lo creó antes (restricción única por mudanza)."""

    @abstractmethod
    async def update(
        self, planner: MovePlanner, expected_version: int, changes: ChecklistChanges
    ) -> None:
        """Guarda `planner` (su `version` ya incrementada) y aplica `changes` en UNA transacción,
        solo si la versión guardada sigue siendo `expected_version`. `VersionConflictError`
        (sin cambios) si no coincide, o si un cambio rompe una restricción única."""

    @abstractmethod
    async def delete(self, owner_id: UUID, move_id: UUID) -> bool:
        """Borra el planificador y, en cascada, sus tareas. False si no existía."""


class PlanFactsProvider(ABC):
    """Hechos del plan de cajas (solo lectura). Potencialmente costoso: se llama solo al crear,
    cambiar fecha o perfil y regenerar. Sin plan calculable devuelve `PlanFacts()`."""

    @abstractmethod
    async def get_facts(self, owner_id: UUID, move_id: UUID) -> PlanFacts: ...
