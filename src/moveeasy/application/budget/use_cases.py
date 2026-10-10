"""Spec 11 §10: entradas del presupuesto, cálculo bajo demanda y buscador de municipios.

La propiedad de la mudanza se verifica AQUÍ: una mudanza ajena o inexistente es un 404 uniforme. Los
logs llevan solo ids, escenarios, versión del tarifario y duración: nunca municipios, plantas ni
importes (A09, AC-17).
"""

import logging
import time
from dataclasses import dataclass, replace
from uuid import UUID

from moveeasy.application.budget.ports import (
    BudgetInputsRepository,
    MunicipalityCatalog,
    PlanSummaryProvider,
    TariffProvider,
)
from moveeasy.application.errors import BudgetInputsNotFoundError, ResourceNotFoundError
from moveeasy.application.ports import Clock, MoveReader
from moveeasy.domain.budget import (
    BudgetInputs,
    BudgetResult,
    StoredBudgetInputs,
    compute_budget,
    present,
)
from moveeasy.domain.geo import Municipality

logger = logging.getLogger("moveeasy.budget")


@dataclass(frozen=True)
class UpsertOutcome:
    stored: StoredBudgetInputs
    created: bool


class _OwnedMove:
    def __init__(self, moves: MoveReader) -> None:
        self._moves = moves

    async def check(self, owner_id: UUID, move_id: UUID) -> None:
        if await self._moves.get(owner_id, move_id) is None:
            raise ResourceNotFoundError


class UpsertBudgetInputs(_OwnedMove):
    def __init__(
        self,
        moves: MoveReader,
        inputs: BudgetInputsRepository,
        municipalities: MunicipalityCatalog,
        clock: Clock,
    ) -> None:
        super().__init__(moves)
        self._inputs, self._municipalities, self._clock = inputs, municipalities, clock

    async def execute(self, owner_id: UUID, move_id: UUID, entries: BudgetInputs) -> UpsertOutcome:
        """`ResourceNotFoundError` (mudanza ajena o inexistente) y `UnknownMunicipalityError`."""
        await self.check(owner_id, move_id)
        self._municipalities.get(entries.origin_municipality)
        self._municipalities.get(entries.destination_municipality)
        now = self._clock.now()
        stored = StoredBudgetInputs(move_id, owner_id, entries, now, now)
        saved, created = await self._inputs.upsert(stored)
        logger.info(
            "budget_inputs_saved move_id=%s owner_id=%s created=%s", move_id, owner_id, created
        )
        return UpsertOutcome(saved, created)


class GetBudgetInputs(_OwnedMove):
    def __init__(self, moves: MoveReader, inputs: BudgetInputsRepository) -> None:
        super().__init__(moves)
        self._inputs = inputs

    async def execute(self, owner_id: UUID, move_id: UUID) -> StoredBudgetInputs:
        await self.check(owner_id, move_id)
        stored = await self._inputs.get(owner_id, move_id)
        if stored is None:
            raise BudgetInputsNotFoundError
        return stored


class DeleteBudgetInputs(_OwnedMove):
    def __init__(self, moves: MoveReader, inputs: BudgetInputsRepository) -> None:
        super().__init__(moves)
        self._inputs = inputs

    async def execute(self, owner_id: UUID, move_id: UUID) -> None:
        await self.check(owner_id, move_id)
        if not await self._inputs.delete(owner_id, move_id):
            raise BudgetInputsNotFoundError


class ComputeBudget(_OwnedMove):
    """`GET /moves/{id}/budget`: lee las entradas, el plan de cajas y el tarifario y calcula. No
    cachea ni persiste el resultado (D3): cambiar el inventario cambia la siguiente respuesta."""

    def __init__(
        self,
        moves: MoveReader,
        inputs: BudgetInputsRepository,
        plan: PlanSummaryProvider,
        tariffs: TariffProvider,
        municipalities: MunicipalityCatalog,
        clock: Clock,
        *,
        tariff_max_age_days: int,
    ) -> None:
        super().__init__(moves)
        self._inputs, self._plan, self._tariffs = inputs, plan, tariffs
        self._municipalities, self._clock, self._max_age = (
            municipalities,
            clock,
            tariff_max_age_days,
        )

    async def execute(self, owner_id: UUID, move_id: UUID) -> BudgetResult:
        """`ResourceNotFoundError`, `BudgetInputsNotFoundError`, `NoInventoryError`,
        `EstimateNotSupportedError`, `UnknownMunicipalityError` y `BudgetUnavailableError`."""
        started = time.monotonic()
        await self.check(owner_id, move_id)
        stored = await self._inputs.get(owner_id, move_id)
        if stored is None:
            raise BudgetInputsNotFoundError
        tariff = self._tariffs.get_tariff()
        origin: Municipality = self._municipalities.get(stored.inputs.origin_municipality)
        destination = self._municipalities.get(stored.inputs.destination_municipality)
        summary = await self._plan.get_summary(owner_id, move_id)
        today = self._clock.now().date()
        result = present(
            compute_budget(
                stored.inputs, summary, tariff, origin, destination, today, self._max_age
            )
        )
        result = replace(result, geo_attribution=self._municipalities.attribution)
        logger.info(
            "budget_computed move_id=%s owner_id=%s scenarios=%s tariff_version=%d ms=%d",
            move_id,
            owner_id,
            ",".join(s.id.value for s in result.scenarios if s.available),
            result.tariff_version,
            int((time.monotonic() - started) * 1000),
        )
        return result


class SearchMunicipalities:
    def __init__(self, municipalities: MunicipalityCatalog) -> None:
        self._municipalities = municipalities

    def execute(self, query: str, limit: int) -> list[Municipality]:
        """Sin texto, la lista desplegable de municipios (hasta 50, los más poblados primero); con
        texto, la búsqueda. `InvalidSearchQueryError` si el texto (2–60 caracteres normalizados)
        o el límite (1–10 al buscar) no son válidos."""
        if query.strip() == "":
            return self._municipalities.browse(limit)
        return self._municipalities.search(query, limit)
