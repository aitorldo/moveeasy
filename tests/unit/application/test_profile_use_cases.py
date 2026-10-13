"""Casos de uso del perfil de la mudanza (spec 13 §5, §6).

AC (§12): 1 = datos una sola vez y editables; 2 = escenario y modo derivado; 3 = datos cambiados sin
regeneración automática; 4 = ningún importe cambia; 5 = contratos antiguos intactos.
"""

import logging
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from moveeasy.application.errors import ResourceNotFoundError
from moveeasy.application.planner.calendar import LocalCalendar
from moveeasy.application.profile.use_cases import GetMoveProfile, ResolveProfile, UpdateMoveProfile
from moveeasy.domain.budget import Elevator, ScenarioId, StoredBudgetInputs
from moveeasy.domain.exceptions import (
    InvalidMoveDateError,
    InvalidMoveProfileError,
    InvalidScenarioError,
    UnknownMunicipalityError,
)
from moveeasy.domain.move_profile import Place
from moveeasy.domain.planner import MovePlanner, MovingMode, Profile, Tri
from tests.unit.application.planner_fakes import FakePlannerRepository, PlannerStore
from tests.unit.application.test_budget_use_cases import ENTRIES, Env

pytestmark = pytest.mark.anyio

TODAY = date(2026, 10, 12)


@pytest.fixture
def anyio_backend():
    return "asyncio"


class World(Env):
    def __init__(self) -> None:
        super().__init__()
        self.store = PlannerStore()
        self.planners = FakePlannerRepository(self.store)
        self.reader = ResolveProfile(self.moves, self.inputs, self.planners)
        self.calendar = LocalCalendar(self.clock, ZoneInfo("UTC"))

    def update(self) -> UpdateMoveProfile:
        return UpdateMoveProfile(self.moves, self.reader, self.catalog, self.calendar, self.clock)

    async def with_budget(self, move) -> None:
        await self.inputs.upsert(
            StoredBudgetInputs(move.id, move.owner_id, ENTRIES, move.created_at, move.created_at)
        )

    async def with_planner(self, move, move_date: date, **profile) -> None:
        await self.planners.create(
            MovePlanner(
                move.id,
                move.owner_id,
                move_date,
                Profile(**profile),
                1,
                1,
                move.created_at,
                move.created_at,
            ),
            [],
        )


@pytest.fixture
def world() -> World:
    return World()


async def test_ac1_a_new_move_has_an_empty_profile(world):
    move = await world.new_move()
    profile = await GetMoveProfile(world.reader).execute(world.owner, move.id)
    assert (profile.move_date, profile.chosen_scenario, profile.origin, profile.destination) == (
        None,
        None,
        Place(),
        Place(),
    )
    assert profile.municipality_changed is None and profile.effective_moving_mode is None


async def test_ac5_old_sources_fill_the_gaps_and_the_stored_profile_wins(world):
    move = await world.new_move()
    await world.with_budget(move)  # origen Madrid planta 3 sin ascensor; destino Barcelona
    await world.with_planner(
        move, TODAY + timedelta(days=40), elevator_destination=Tri.YES, moving_mode=MovingMode.MIXED
    )
    profile = await GetMoveProfile(world.reader).execute(world.owner, move.id)
    assert profile.move_date == TODAY + timedelta(days=40)
    assert (profile.origin.municipality, profile.origin.floor, profile.origin.elevator) == (
        "28079",
        3,
        Elevator.NO,
    )
    # el «no lo sé» del presupuesto cede ante el «sí» del planificador (§4.2)
    assert profile.destination.elevator == Elevator.YES
    assert profile.moving_mode == MovingMode.MIXED
    await world.update().execute(
        world.owner, move.id, {"origin_floor": 9, "destination_elevator": Elevator.NO}
    )
    again = await GetMoveProfile(world.reader).execute(world.owner, move.id)
    assert (again.origin.floor, again.destination.elevator) == (9, Elevator.NO)


async def test_ac1_patch_is_partial_validated_and_returns_the_resolved_profile(world):
    move = await world.new_move()
    later = TODAY + timedelta(days=30)
    profile = await world.update().execute(
        world.owner,
        move.id,
        {"move_date": later, "origin_municipality": "28079", "destination_municipality": "08019"},
    )
    assert profile.move_date == later and profile.municipality_changed is True
    assert (await world.moves.get(world.owner, move.id)).move_date == later  # la fecha vive en Move
    cleared = await world.update().execute(
        world.owner, move.id, {"move_date": None, "origin_municipality": None}
    )
    assert cleared.move_date is None and cleared.origin.municipality is None


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"chosen_scenario": "premium"}, InvalidScenarioError),
        ({"move_date": TODAY - timedelta(days=1)}, InvalidMoveDateError),
        ({"move_date": TODAY + timedelta(days=731)}, InvalidMoveDateError),
        ({"origin_municipality": "99999"}, UnknownMunicipalityError),
        ({"origin_floor": 31}, InvalidMoveProfileError),
        ({"moving_mode": "mixed"}, InvalidMoveProfileError),
        ({"unexpected": 1}, InvalidMoveProfileError),
    ],
)
async def test_ac1_invalid_changes_are_rejected_and_nothing_is_saved(world, changes, error):
    move = await world.new_move()
    with pytest.raises(error):
        await world.update().execute(world.owner, move.id, changes)
    assert (await world.moves.get(world.owner, move.id)).profile == move.profile
    assert (await world.moves.get(world.owner, move.id)).move_date is None


async def test_ac1_an_old_stored_date_does_not_block_other_changes(world):
    move = await world.new_move()
    await world.moves.save_profile(replace(move, move_date=TODAY - timedelta(days=90)))
    profile = await world.update().execute(world.owner, move.id, {"origin_floor": 2})
    assert profile.origin.floor == 2 and profile.move_date == TODAY - timedelta(days=90)


async def test_ac2_choosing_and_removing_a_scenario_derives_the_mode(world):
    move = await world.new_move()
    chosen = await world.update().execute(world.owner, move.id, {"chosen_scenario": "diy"})
    assert (
        chosen.chosen_scenario == ScenarioId.DIY and chosen.effective_moving_mode == MovingMode.SELF
    )
    other = await world.update().execute(
        world.owner, move.id, {"chosen_scenario": ScenarioId.COMPANY_TRANSPORT}
    )
    assert other.effective_moving_mode == MovingMode.COMPANY
    removed = await world.update().execute(world.owner, move.id, {"chosen_scenario": None})
    assert removed.effective_moving_mode is None


async def test_ac1_a_foreign_or_missing_move_is_the_same_not_found_and_is_not_touched(world):
    move = await world.new_move()
    for owner, move_id in ((world.stranger, move.id), (world.owner, uuid4())):
        with pytest.raises(ResourceNotFoundError):
            await GetMoveProfile(world.reader).execute(owner, move_id)
        with pytest.raises(ResourceNotFoundError):
            await world.update().execute(owner, move_id, {"origin_floor": 5})
    assert (await world.moves.get(world.owner, move.id)).profile == move.profile


async def test_a09_the_log_carries_ids_and_field_names_never_the_data(world, caplog):
    move = await world.new_move()
    with caplog.at_level(logging.INFO, logger="moveeasy.profile"):
        await world.update().execute(
            world.owner, move.id, {"origin_municipality": "28079", "origin_floor": 7}
        )
    text = caplog.text
    assert "profile_saved" in text and "origin_floor" in text and "origin_municipality" in text
    # Los ids son UUID aleatorios (pueden contener cualquier cifra): se quitan antes de buscar
    without_ids = text.replace(str(move.id), "").replace(str(world.owner), "")
    assert "28079" not in without_ids and "=7" not in without_ids


async def test_the_updated_at_of_the_move_reflects_the_change(world):
    move = await world.new_move()
    world.clock.current = datetime(2026, 10, 13, 9, 0, tzinfo=UTC)
    profile = await world.update().execute(world.owner, move.id, {"origin_floor": 1})
    assert profile.updated_at == world.clock.current
