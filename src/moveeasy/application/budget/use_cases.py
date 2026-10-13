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
from moveeasy.application.profile.ports import ProfileReader
from moveeasy.application.profile.use_cases import UpdateMoveProfile
from moveeasy.domain.budget import (
    BudgetInputs,
    BudgetResult,
    StoredBudgetInputs,
    compute_budget,
    present,
)
from moveeasy.domain.geo import Municipality
from moveeasy.domain.move_profile import apply_to_budget_inputs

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


def shared_changes(entries: BudgetInputs) -> dict[str, object]:
    """Los datos que el presupuesto comparte con el resto de la mudanza (spec 13 D3)."""
    return {
        "origin_municipality": entries.origin_municipality,
        "destination_municipality": entries.destination_municipality,
        "origin_floor": entries.origin_floor,
        "destination_floor": entries.destination_floor,
        "origin_elevator": entries.origin_elevator,
        "destination_elevator": entries.destination_elevator,
    }


class UpsertBudgetInputs(_OwnedMove):
    def __init__(
        self,
        moves: MoveReader,
        inputs: BudgetInputsRepository,
        municipalities: MunicipalityCatalog,
        clock: Clock,
        profile: UpdateMoveProfile | None = None,
    ) -> None:
        super().__init__(moves)
        self._inputs, self._municipalities, self._clock = inputs, municipalities, clock
        self._profile = profile

    async def execute(self, owner_id: UUID, move_id: UUID, entries: BudgetInputs) -> UpsertOutcome:
        """`ResourceNotFoundError` (mudanza ajena o inexistente) y `UnknownMunicipalityError`."""
        await self.check(owner_id, move_id)
        self._municipalities.get(entries.origin_municipality)
        self._municipalities.get(entries.destination_municipality)
        now = self._clock.now()
        stored = StoredBudgetInputs(move_id, owner_id, entries, now, now)
        saved, created = await self._inputs.upsert(stored)
        if self._profile is not None:  # spec 13 §5: los datos compartidos se reenvían al perfil
            await self._profile.execute(owner_id, move_id, shared_changes(entries))
        logger.info(
            "budget_inputs_saved move_id=%s owner_id=%s created=%s", move_id, owner_id, created
        )
        return UpsertOutcome(saved, created)


async def overlay(profiles: ProfileReader | None, stored: StoredBudgetInputs) -> StoredBudgetInputs:
    """Entradas guardadas con los datos compartidos del perfil resuelto (spec 13 §5)."""
    if profiles is None:
        return stored
    profile = await profiles.get(stored.owner_id, stored.move_id)
    if profile is None:
        return stored
    return replace(stored, inputs=apply_to_budget_inputs(stored.inputs, profile))


class GetBudgetInputs(_OwnedMove):
    def __init__(
        self,
        moves: MoveReader,
        inputs: BudgetInputsRepository,
        profiles: ProfileReader | None = None,
    ) -> None:
        super().__init__(moves)
        self._inputs, self._profiles = inputs, profiles

    async def execute(self, owner_id: UUID, move_id: UUID) -> StoredBudgetInputs:
        await self.check(owner_id, move_id)
        stored = await self._inputs.get(owner_id, move_id)
        if stored is None:
            raise BudgetInputsNotFoundError
        return await overlay(self._profiles, stored)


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
        profiles: ProfileReader | None = None,
    ) -> None:
        super().__init__(moves)
        self._profiles = profiles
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
        stored = await overlay(self._profiles, stored)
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
