"""Spec 13: columnas opcionales de `moves` contra Postgres real (AC-1, AC-2, AC-5)."""

from dataclasses import replace
from datetime import date

import pytest
from sqlalchemy import text

from moveeasy.domain.budget import Elevator, ScenarioId
from moveeasy.domain.move_profile import Place, ProfileFields
from moveeasy.domain.planner import MovingMode
from moveeasy.infrastructure.persistence.repositories import SqlMoveRepository, SqlUserRepository
from tests.integration.persistence.inventory_helpers import NOW, make_move

pytestmark = pytest.mark.anyio

FIELDS = ProfileFields(
    origin=Place("28079", 3, Elevator.YES),
    destination=Place("08019", 0, Elevator.UNKNOWN),
    chosen_scenario=ScenarioId.COMPANY_TRANSPORT,
    moving_mode=MovingMode.COMPANY,
)


@pytest.fixture
async def alice(session_factory, make_user):
    user = make_user("alice@example.com")
    await SqlUserRepository(session_factory).add(user)
    return user.id


@pytest.fixture
async def bob(session_factory, make_user):
    user = make_user("bob@example.com")
    await SqlUserRepository(session_factory).add(user)
    return user.id


@pytest.fixture
def moves(session_factory):
    return SqlMoveRepository(session_factory)


async def test_ac5_una_mudanza_nueva_nace_con_el_perfil_vacio(moves, alice):
    move = make_move(alice)
    await moves.add_with_limit(move, 5)
    assert (await moves.get(alice, move.id)).profile == ProfileFields()


async def test_ac1_save_profile_guarda_fecha_y_campos_sin_tocar_el_nombre(moves, alice):
    move = make_move(alice)
    await moves.add_with_limit(move, 5)
    changed = replace(
        move, name="NO SE GUARDA", move_date=date(2027, 3, 1), profile=FIELDS, updated_at=NOW
    )
    assert await moves.save_profile(changed) is True
    stored = await moves.get(alice, move.id)
    assert (stored.name, stored.move_date, stored.profile) == ("Mudanza", date(2027, 3, 1), FIELDS)


async def test_ac5_save_antiguo_no_borra_el_perfil(moves, alice):
    move = replace(make_move(alice), profile=FIELDS)
    await moves.add_with_limit(move, 5)
    assert await moves.save(replace(move, name="Renombrada", profile=ProfileFields())) is True
    assert (await moves.get(alice, move.id)).profile == FIELDS


async def test_ac1_null_borra_un_campo(moves, alice):
    move = replace(make_move(alice), profile=FIELDS)
    await moves.add_with_limit(move, 5)
    cleared = replace(move, profile=replace(FIELDS, chosen_scenario=None))
    assert await moves.save_profile(cleared) is True
    assert (await moves.get(alice, move.id)).profile.chosen_scenario is None


async def test_ac1_otro_usuario_no_puede_escribir_el_perfil(moves, alice, bob):
    move = make_move(alice)
    await moves.add_with_limit(move, 5)
    assert await moves.save_profile(replace(move, owner_id=bob, profile=FIELDS)) is False
    assert (await moves.get(alice, move.id)).profile == ProfileFields()


@pytest.mark.parametrize(
    "column, value",
    [
        ("origin_municipality", "2807"),
        ("origin_floor", 31),
        ("destination_elevator", "maybe"),
        ("chosen_scenario", "premium"),
        ("moving_mode", "mixed"),
    ],
)
async def test_la_base_de_datos_rechaza_valores_fuera_de_rango(
    moves, alice, session_factory, column, value
):
    move = make_move(alice)
    await moves.add_with_limit(move, 5)
    async with session_factory() as session:
        with pytest.raises(Exception, match="check"):
            await session.execute(
                text(f"UPDATE moveeasy.moves SET {column} = :v WHERE id = :id"),  # noqa: S608
                {"v": value, "id": move.id},
            )
