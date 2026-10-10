"""Fakes del presupuesto (spec 11): replican el contrato de los puertos (filtran por `owner_id`)."""

from dataclasses import replace
from uuid import UUID

from moveeasy.application.budget.ports import (
    BudgetInputsRepository,
    PlanSummaryProvider,
    TariffProvider,
)
from moveeasy.domain.budget import PlanSummary, StoredBudgetInputs
from moveeasy.domain.budget_tariff import Tariff
from moveeasy.domain.exceptions import BudgetUnavailableError, NoInventoryError


class InMemoryBudgetInputs(BudgetInputsRepository):
    def __init__(self) -> None:
        self.rows: dict[UUID, StoredBudgetInputs] = {}  # por move_id

    async def get(self, owner_id: UUID, move_id: UUID) -> StoredBudgetInputs | None:
        row = self.rows.get(move_id)
        return row if row and row.owner_id == owner_id else None

    async def upsert(self, stored: StoredBudgetInputs) -> tuple[StoredBudgetInputs, bool]:
        current = self.rows.get(stored.move_id)
        if current is not None and current.owner_id != stored.owner_id:
            raise AssertionError("el propietario sale de la mudanza, nunca del cuerpo")
        saved = stored if current is None else replace(stored, created_at=current.created_at)
        self.rows[stored.move_id] = saved
        return saved, current is None

    async def delete(self, owner_id: UUID, move_id: UUID) -> bool:
        if await self.get(owner_id, move_id) is None:
            return False
        del self.rows[move_id]
        return True


class FakePlanSummaryProvider(PlanSummaryProvider):
    def __init__(self, summary: PlanSummary | None) -> None:
        self.summary = summary
        self.calls = 0

    async def get_summary(self, owner_id: UUID, move_id: UUID) -> PlanSummary:
        self.calls += 1
        if self.summary is None:
            raise NoInventoryError("Sin inventario")
        return self.summary


class FakeTariffProvider(TariffProvider):
    def __init__(self, tariff: Tariff | None) -> None:
        self.tariff = tariff

    def get_tariff(self) -> Tariff:
        if self.tariff is None:
            raise BudgetUnavailableError("sin tarifario")
        return self.tariff
