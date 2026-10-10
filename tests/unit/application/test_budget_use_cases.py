"""Casos de uso del presupuesto (spec 11; AC-01, AC-02, AC-07, AC-16, AC-17; casos 22, 23 y 24)."""

import logging
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from moveeasy.application.budget.ports import BudgetInputsReader, BudgetInputsRepository
from moveeasy.application.budget.use_cases import (
    ComputeBudget,
    DeleteBudgetInputs,
    GetBudgetInputs,
    SearchMunicipalities,
    UpsertBudgetInputs,
)
from moveeasy.application.errors import BudgetInputsNotFoundError, ResourceNotFoundError
from moveeasy.domain.budget import BudgetInputs, Elevator, PlanSummary, ScenarioId
from moveeasy.domain.exceptions import (
    BudgetUnavailableError,
    EstimateNotSupportedError,
    InvalidSearchQueryError,
    NoInventoryError,
    UnknownMunicipalityError,
)
from moveeasy.domain.geo import Municipality, MunicipalityIndex
from tests.unit.application.budget_fakes import (
    FakePlanSummaryProvider,
    FakeTariffProvider,
    InMemoryBudgetInputs,
)
from tests.unit.application.inventory_fakes import InMemoryInventory, InMemoryMoveRepository
from tests.unit.application.planner_fakes import MutableClock
from tests.unit.domain.budget_fakes import flat_tariff, ranged_tariff

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def mun(code, name, lat, lon):
    return Municipality(code, name, (), code[:2], "P", "CA", lat, lon, 1000)


class IndexCatalog:
    synthetic = False
    attribution = "Municipios de prueba (atribución de ejemplo)"

    def __init__(self, *municipalities):
        self.index = MunicipalityIndex(municipalities)

    def browse(self, limit):
        return self.index.browse(limit)

    def get(self, code):
        return self.index.get(code)

    def search(self, query, limit):
        return self.index.search(query, limit)


MUNICIPALITIES = (
    mun("28079", "Madrid", 40.4168, -3.7038),
    mun("08019", "Barcelona", 41.3874, 2.1686),
    mun("07040", "Palma", 39.5696, 2.6502),
)
SUMMARY = PlanSummary(
    volume_m3=Decimal(20),
    quantities={"caja_pequena": 10, "caja_mediana": 25, "caja_grande": 12, "papel_embalar": 8},
    total_boxes=47,
    fragile_boxes=6,
    provisional_count=0,
    has_estimated_items=False,
)
ENTRIES = BudgetInputs("28079", "08019", origin_floor=3, origin_elevator=Elevator.NO)


class Env:
    def __init__(self, summary=SUMMARY, tariff=None, max_age=180):
        self.db = InMemoryInventory()
        self.moves = InMemoryMoveRepository(self.db)
        self.inputs = InMemoryBudgetInputs()
        self.plan = FakePlanSummaryProvider(summary)
        self.tariffs = FakeTariffProvider(tariff if tariff is not None else flat_tariff())
        self.catalog = IndexCatalog(*MUNICIPALITIES)
        self.clock = MutableClock(datetime(2026, 10, 12, 10, 0, tzinfo=UTC))
        self.owner, self.stranger = uuid4(), uuid4()
        self.max_age = max_age

    async def new_move(self, owner=None):
        from moveeasy.domain.inventory import Move

        move = Move(
            uuid4(), owner or self.owner, "Mudanza", None, self.clock.now(), self.clock.now()
        )
        await self.moves.add_with_limit(move, 10)
        return move

    def upsert(self):
        return UpsertBudgetInputs(self.moves, self.inputs, self.catalog, self.clock)

    def get(self):
        return GetBudgetInputs(self.moves, self.inputs)

    def delete(self):
        return DeleteBudgetInputs(self.moves, self.inputs)

    def compute(self):
        return ComputeBudget(
            self.moves, self.inputs, self.plan, self.tariffs, self.catalog, self.clock,
            tariff_max_age_days=self.max_age,
        )  # fmt: skip


@pytest.fixture
def env():
    return Env()


# --- AC-01: entradas, aisladas por usuario (caso 22) ---


async def test_ac01_upsert_creates_then_updates_keeping_created_at(env):
    move = await env.new_move()
    first = await env.upsert().execute(env.owner, move.id, ENTRIES)
    env.clock.current += timedelta(hours=1)
    second = await env.upsert().execute(env.owner, move.id, replace(ENTRIES, origin_floor=5))
    assert (first.created, second.created) == (True, False)
    assert second.stored.created_at == first.stored.created_at
    stored = await env.get().execute(env.owner, move.id)
    assert stored.inputs.origin_floor == 5 and stored.updated_at > stored.created_at


async def test_case22_another_users_move_is_a_uniform_not_found_on_every_operation(env):
    move = await env.new_move(owner=env.stranger)
    for call in (
        env.upsert().execute(env.owner, move.id, ENTRIES),
        env.get().execute(env.owner, move.id),
        env.delete().execute(env.owner, move.id),
        env.compute().execute(env.owner, move.id),
    ):
        with pytest.raises(ResourceNotFoundError):
            await call
    assert env.inputs.rows == {}  # nada se guardó


async def test_case22_a_missing_move_looks_the_same_as_a_foreign_one(env):
    with pytest.raises(ResourceNotFoundError):
        await env.get().execute(env.owner, uuid4())


async def test_case22_missing_inputs_are_budget_inputs_not_found(env):
    move = await env.new_move()
    for call in (env.get().execute(env.owner, move.id), env.delete().execute(env.owner, move.id),
                 env.compute().execute(env.owner, move.id)):  # fmt: skip
        with pytest.raises(BudgetInputsNotFoundError):
            await call


async def test_ac01_delete_removes_the_inputs(env):
    move = await env.new_move()
    await env.upsert().execute(env.owner, move.id, ENTRIES)
    await env.delete().execute(env.owner, move.id)
    with pytest.raises(BudgetInputsNotFoundError):
        await env.get().execute(env.owner, move.id)


@pytest.mark.parametrize(
    "entries",
    [BudgetInputs("99999", "08019"), BudgetInputs("28079", ""), BudgetInputs("28079", "0890x")],
)
async def test_case5_unknown_malformed_or_empty_municipality_codes_are_rejected(env, entries):
    move = await env.new_move()
    with pytest.raises(UnknownMunicipalityError):
        await env.upsert().execute(env.owner, move.id, entries)
    assert env.inputs.rows == {}


# --- AC-16: el lector es de solo lectura ---


def test_ac16_the_reader_port_has_no_write_methods():
    abstract = {name for name in dir(BudgetInputsReader) if not name.startswith("_")}
    assert abstract == {"get"}
    assert {"upsert", "delete"} <= set(dir(BudgetInputsRepository))


async def test_ac16_the_reader_filters_by_user(env):
    move = await env.new_move()
    await env.upsert().execute(env.owner, move.id, ENTRIES)
    reader: BudgetInputsReader = env.inputs
    assert await reader.get(env.owner, move.id) is not None
    assert await reader.get(env.stranger, move.id) is None


# --- cálculo bajo demanda (AC-04, AC-07, casos 7, 18 y 24) ---


async def test_compute_uses_the_plan_the_tariff_and_the_catalog(env):
    move = await env.new_move()
    await env.upsert().execute(env.owner, move.id, ENTRIES)
    result = await env.compute().execute(env.owner, move.id)
    assert [s.id for s in result.scenarios] == [
        ScenarioId.COMPANY_FULL, ScenarioId.COMPANY_TRANSPORT, ScenarioId.DIY,
    ]  # fmt: skip
    assert result.tariff_version == 1 and env.plan.calls == 1


async def test_ac07_without_inventory_it_is_no_inventory(env):
    env.plan.summary = None
    move = await env.new_move()
    await env.upsert().execute(env.owner, move.id, ENTRIES)
    with pytest.raises(NoInventoryError):
        await env.compute().execute(env.owner, move.id)


async def test_case24_changing_the_inventory_changes_the_next_answer_nothing_is_cached(env):
    move = await env.new_move()
    await env.upsert().execute(env.owner, move.id, ENTRIES)
    first = await env.compute().execute(env.owner, move.id)
    env.plan.summary = replace(SUMMARY, volume_m3=Decimal(40))
    second = await env.compute().execute(env.owner, move.id)
    assert second.scenarios[0].total.typical > first.scenarios[0].total.typical
    assert env.plan.calls == 2


async def test_ac06_islands_are_a_controlled_error(env):
    move = await env.new_move()
    await env.upsert().execute(env.owner, move.id, BudgetInputs("28079", "07040"))
    with pytest.raises(EstimateNotSupportedError):
        await env.compute().execute(env.owner, move.id)


async def test_without_a_tariff_the_budget_is_unavailable(env):
    env.tariffs.tariff = None
    move = await env.new_move()
    await env.upsert().execute(env.owner, move.id, ENTRIES)
    with pytest.raises(BudgetUnavailableError):
        await env.compute().execute(env.owner, move.id)


async def test_case18_staleness_uses_the_clock_and_the_configured_age():
    env = Env(tariff=ranged_tariff(), max_age=10)
    move = await env.new_move()
    await env.upsert().execute(env.owner, move.id, ENTRIES)
    assert (await env.compute().execute(env.owner, move.id)).stale is True  # 41 días > 10
    env.max_age = 365
    assert (await env.compute().execute(env.owner, move.id)).stale is False


async def test_a_catalog_that_lost_a_municipality_is_unknown_municipality_at_compute(env):
    move = await env.new_move()
    await env.upsert().execute(env.owner, move.id, ENTRIES)
    env.catalog = IndexCatalog(MUNICIPALITIES[0])  # Barcelona ya no está
    with pytest.raises(UnknownMunicipalityError):
        await env.compute().execute(env.owner, move.id)


# --- AC-17 / caso 23: logs sin datos del usuario ---


async def test_case23_logs_carry_ids_and_metrics_but_never_municipalities_floors_or_amounts(
    env, caplog
):
    caplog.set_level(logging.DEBUG, logger="moveeasy.budget")
    move = await env.new_move()
    await env.upsert().execute(env.owner, move.id, replace(ENTRIES, origin_floor=17))
    result = await env.compute().execute(env.owner, move.id)
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "budget_computed" in text and "tariff_version=1" in text
    for forbidden in (
        "28079",
        "08019",
        "Madrid",
        "Barcelona",
        "17",
        str(result.scenarios[0].total.typical),
    ):
        assert forbidden not in text.replace(str(move.id), "").replace(str(env.owner), ""), (
            forbidden
        )


# --- AC-02: buscador ---


def test_search_delegates_to_the_catalog_and_rejects_bad_input():
    use_case = SearchMunicipalities(IndexCatalog(*MUNICIPALITIES))
    assert [m.name for m in use_case.execute("mad", 5)] == ["Madrid"]
    with pytest.raises(InvalidSearchQueryError):
        use_case.execute("m", 5)
    with pytest.raises(InvalidSearchQueryError):
        use_case.execute("mad", 11)
