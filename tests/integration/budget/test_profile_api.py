"""API del perfil de la mudanza (spec 13 §5, §10). App real + Postgres real.

AC (§12): 1 = fecha, origen y destino una sola vez y editables; 2 = elegir/quitar escenario y modo
derivado; 3 = datos cambiados sin regeneración automática; 4 = ningún importe cambia; 5 = contratos
antiguos intactos.
"""

from datetime import UTC, datetime, timedelta

import pytest

from tests.integration.auth.conftest import BASE, register_and_login
from tests.integration.budget.conftest import *  # noqa: F403
from tests.integration.inventory.conftest import User
from tests.unit.domain.budget_fakes import FICTITIOUS_PATH

pytestmark = pytest.mark.anyio

MADRID, BARCELONA, VALENCIA = "28079", "08019", "46250"
TODAY = datetime.now(UTC).date()
FAR = (TODAY + timedelta(days=70)).isoformat()
INPUTS = {"origin_municipality": MADRID, "destination_municipality": BARCELONA}


@pytest.fixture
async def with_tariff(make_env):
    return make_env(budget_tariff_path=FICTITIOUS_PATH)


@pytest.fixture
async def alice_b(with_tariff):
    async with with_tariff.client() as c:
        yield User(c, await register_and_login(c, "alice@example.com"))


@pytest.fixture
async def bob_b(with_tariff):
    async with with_tariff.client() as c:
        yield User(c, await register_and_login(c, "bob@example.com"))


async def stocked_move(user):
    move = await user.make_move()
    room = await user.make_room(move)
    await user.make_item(room, "libro", 120)
    await user.make_item(room, "sofa_3_plazas", 1)
    return move


async def profile(user, move):
    r = await user.get(f"/moves/{move}/profile")
    assert r.status_code == 200, r.text
    return r.json()


# --- autenticación y propiedad ---------------------------------------------------------------


@pytest.mark.parametrize(("method", "body"), [("GET", None), ("PATCH", {"move_date": FAR})])
async def test_ac1_profile_requires_authentication(client, alice, method, body):
    move = await alice.make_move()
    r = await client.request(method, f"{BASE}/moves/{move}/profile", json=body)
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHORIZED"


async def test_ac1_foreign_moves_are_404_and_untouched(alice_b, bob_b):
    move = await alice_b.make_move()
    assert (await bob_b.get(f"/moves/{move}/profile")).status_code == 404
    r = await bob_b.patch(f"/moves/{move}/profile", {"origin": {"floor": 3}})
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
    assert (await profile(alice_b, move))["origin"]["floor"] is None


# --- lectura y cambio parcial -----------------------------------------------------------------


async def test_ac1_a_new_move_has_an_empty_profile(alice_b):
    move = await alice_b.make_move()
    body = await profile(alice_b, move)
    assert body["move_date"] is None and body["chosen_scenario"] is None
    assert body["origin"] == {"municipality": None, "floor": None, "elevator": None}
    assert body["municipality_changed"] is None and body["effective_moving_mode"] is None


async def test_ac1_patch_is_partial_and_writes_the_date_in_the_move(alice_b):
    move = await alice_b.make_move()
    r = await alice_b.patch(
        f"/moves/{move}/profile",
        {"move_date": FAR, "origin": {"municipality": MADRID, "floor": 3, "elevator": "yes"}},
    )
    assert r.status_code == 200, r.text
    r = await alice_b.patch(f"/moves/{move}/profile", {"destination": {"municipality": BARCELONA}})
    body = r.json()
    assert body["move_date"] == FAR and body["origin"]["floor"] == 3
    assert body["origin"]["municipality"]["name"] == "Madrid"
    assert body["municipality_changed"] is True
    assert (await alice_b.get(f"/moves/{move}")).json()["move_date"] == FAR  # única fecha


async def test_ac1_null_clears_a_field_and_the_move_date(alice_b):
    move = await alice_b.make_move(move_date=FAR)
    await alice_b.patch(f"/moves/{move}/profile", {"origin": {"floor": 4}})
    body = (
        await alice_b.patch(
            f"/moves/{move}/profile", {"move_date": None, "origin": {"floor": None}}
        )
    ).json()
    assert body["move_date"] is None and body["origin"]["floor"] is None


async def test_ac2_choose_and_remove_a_scenario_derives_the_mode(alice_b):
    move = await alice_b.make_move()
    body = (await alice_b.patch(f"/moves/{move}/profile", {"chosen_scenario": "diy"})).json()
    assert body["chosen_scenario"] == "diy" and body["effective_moving_mode"] == "self"
    body = (
        await alice_b.patch(f"/moves/{move}/profile", {"chosen_scenario": "company_transport"})
    ).json()
    assert body["effective_moving_mode"] == "company"
    body = (await alice_b.patch(f"/moves/{move}/profile", {"chosen_scenario": None})).json()
    assert body["chosen_scenario"] is None and body["effective_moving_mode"] is None


@pytest.mark.parametrize(
    ("bad", "code"),
    [
        ({"chosen_scenario": "premium"}, "INVALID_SCENARIO"),
        ({"move_date": (TODAY - timedelta(days=1)).isoformat()}, "INVALID_MOVE_DATE"),
        ({"move_date": (TODAY + timedelta(days=731)).isoformat()}, "INVALID_MOVE_DATE"),
        ({"origin": {"municipality": "99999"}}, "UNKNOWN_MUNICIPALITY"),
        ({"origin": {"floor": 31}}, "VALIDATION_ERROR"),
        ({"origin": {"floor": True}}, "VALIDATION_ERROR"),
        ({"origin": {"elevator": "maybe"}}, "VALIDATION_ERROR"),
        ({"origin": {"municipality": "28079; DROP TABLE moves"}}, "VALIDATION_ERROR"),
        ({"origin": {}}, "VALIDATION_ERROR"),
        ({"origin": None}, "VALIDATION_ERROR"),
        ({"moving_mode": "mixed"}, "VALIDATION_ERROR"),
        ({"move_date": "mañana"}, "VALIDATION_ERROR"),
        ({}, "VALIDATION_ERROR"),
        ({"owner_id": "00000000-0000-0000-0000-000000000001"}, "VALIDATION_ERROR"),
        ({"updated_at": "2026-01-01T00:00:00Z"}, "VALIDATION_ERROR"),
    ],
)
async def test_ac1_invalid_changes_are_422_and_nothing_is_saved(alice_b, bad, code):
    move = await alice_b.make_move()
    r = await alice_b.patch(f"/moves/{move}/profile", bad)
    assert r.status_code == 422 and r.json()["error"]["code"] == code
    assert (await profile(alice_b, move))["move_date"] is None


# --- resolución con fuentes antiguas (§4.2) y compatibilidad (AC-5) ---------------------------


async def test_ac5_old_budget_data_shows_up_in_the_profile_without_losing_anything(alice_b):
    move = await alice_b.make_move()
    r = await alice_b.put(
        f"/moves/{move}/budget/inputs",
        {**INPUTS, "origin_floor": 3, "origin_elevator": "no", "destination_floor": 1},
    )
    assert r.status_code == 201
    body = await profile(alice_b, move)
    assert (body["origin"]["municipality"]["ine_code"], body["origin"]["floor"]) == (MADRID, 3)
    assert body["origin"]["elevator"] == "no" and body["destination"]["floor"] == 1


async def test_ac5_old_planner_data_shows_up_in_the_profile(alice_b):
    move = await alice_b.make_move()
    r = await alice_b.put(
        f"/moves/{move}/planner",
        {"move_date": FAR, "profile": {"moving_mode": "mixed", "elevator_origin": "yes"}},
    )
    assert r.status_code == 201
    body = await profile(alice_b, move)
    assert body["move_date"] == FAR and body["origin"]["elevator"] == "yes"
    assert body["moving_mode"] == "mixed" and body["effective_moving_mode"] == "mixed"


async def test_ac1_the_move_date_wins_over_the_planner_date(alice_b):
    move = await alice_b.make_move()
    await alice_b.put(f"/moves/{move}/planner", {"move_date": FAR, "profile": {}})
    other = (TODAY + timedelta(days=100)).isoformat()
    await alice_b.patch(f"/moves/{move}/profile", {"move_date": other})
    assert (await profile(alice_b, move))["move_date"] == other
    # el planificador conserva su copia: así se detecta «datos cambiados» sin estado nuevo
    assert (await alice_b.get(f"/moves/{move}/planner")).json()["move_date"] == FAR


async def test_ac5_put_budget_inputs_forwards_the_shared_data_to_the_profile(alice_b):
    move = await alice_b.make_move()
    await alice_b.put(f"/moves/{move}/budget/inputs", {**INPUTS, "origin_floor": 7})
    # el perfil lo conserva aunque luego se borren las entradas antiguas del presupuesto
    await alice_b.delete(f"/moves/{move}/budget/inputs")
    body = await profile(alice_b, move)
    assert body["origin"]["floor"] == 7 and body["destination"]["municipality"]["ine_code"] == (
        BARCELONA
    )


async def test_ac1_budget_inputs_read_the_shared_data_from_the_profile(alice_b):
    move = await alice_b.make_move()
    await alice_b.put(f"/moves/{move}/budget/inputs", {**INPUTS, "diy_helpers": 2})
    await alice_b.patch(
        f"/moves/{move}/profile", {"origin": {"municipality": VALENCIA, "floor": 9}}
    )
    stored = (await alice_b.get(f"/moves/{move}/budget/inputs")).json()
    assert stored["origin_municipality"] == VALENCIA and stored["origin_floor"] == 9
    assert stored["origin"]["ine_code"] == VALENCIA and stored["diy_helpers"] == 2


async def test_ac5_put_planner_forwards_date_and_known_elevators_but_not_unknown(alice_b):
    move = await alice_b.make_move()
    await alice_b.patch(f"/moves/{move}/profile", {"origin": {"elevator": "yes"}})
    r = await alice_b.put(
        f"/moves/{move}/planner",
        {"move_date": FAR, "profile": {"elevator_destination": "no"}},  # origen: unknown (defecto)
    )
    assert r.status_code == 201
    body = await profile(alice_b, move)
    assert body["move_date"] == FAR and body["destination"]["elevator"] == "no"
    assert body["origin"]["elevator"] == "yes"  # el valor por defecto no lo pisó


async def test_ac3_dry_run_does_not_touch_the_profile(alice_b):
    move = await alice_b.make_move()
    r = await alice_b.put(
        f"/moves/{move}/planner?dry_run=true",
        {"move_date": FAR, "profile": {"elevator_origin": "yes"}},
    )
    assert r.status_code == 200
    body = await profile(alice_b, move)
    assert body["move_date"] is None and body["origin"]["elevator"] is None


async def test_ac2_the_planner_derives_mode_and_municipality_change_from_the_profile(alice_b):
    move = await alice_b.make_move()
    await alice_b.patch(
        f"/moves/{move}/profile",
        {
            "chosen_scenario": "diy",
            "origin": {"municipality": MADRID},
            "destination": {"municipality": BARCELONA},
        },
    )
    r = await alice_b.put(
        f"/moves/{move}/planner", {"move_date": FAR, "profile": {"moving_mode": "company"}}
    )
    assert r.status_code == 201
    saved = (await alice_b.get(f"/moves/{move}/planner")).json()["profile"]
    assert saved["moving_mode"] == "self" and saved["change_municipality"] is True


async def test_ac3_changing_the_profile_never_regenerates_the_planner(alice_b):
    move = await alice_b.make_move()
    await alice_b.put(f"/moves/{move}/planner", {"move_date": FAR, "profile": {}})
    before = (await alice_b.get(f"/moves/{move}/planner")).json()
    await alice_b.patch(
        f"/moves/{move}/profile",
        {"move_date": (TODAY + timedelta(days=100)).isoformat(), "chosen_scenario": "diy"},
    )
    after = (await alice_b.get(f"/moves/{move}/planner")).json()
    assert after == before  # misma versión, misma fecha, mismo perfil


# --- AC-4: ningún importe cambia --------------------------------------------------------------


async def test_ac4_the_same_data_gives_the_same_amounts_with_or_without_the_profile(alice_b):
    shared = {"origin_floor": 4, "destination_floor": 2, "origin_elevator": "no"}
    old_way = await stocked_move(alice_b)  # contrato antiguo: todo en el PUT
    await alice_b.put(f"/moves/{old_way}/budget/inputs", {**INPUTS, **shared})
    new_way = await stocked_move(alice_b)  # perfil nuevo; el respaldo antiguo tiene otros valores
    await alice_b.put(f"/moves/{new_way}/budget/inputs", INPUTS)
    r = await alice_b.patch(
        f"/moves/{new_way}/profile",
        {"origin": {"floor": 4, "elevator": "no"}, "destination": {"floor": 2}},
    )
    assert r.status_code == 200
    expected = (await alice_b.get(f"/moves/{old_way}/budget")).json()
    actual = (await alice_b.get(f"/moves/{new_way}/budget")).json()
    assert actual["scenarios"] == expected["scenarios"]
    assert actual["warnings"] == expected["warnings"]


async def test_ac4_choosing_a_scenario_does_not_change_any_amount(alice_b):
    move = await stocked_move(alice_b)
    await alice_b.put(f"/moves/{move}/budget/inputs", INPUTS)
    before = (await alice_b.get(f"/moves/{move}/budget")).json()
    for scenario in ("company_full", "company_transport", "diy", None):
        await alice_b.patch(f"/moves/{move}/profile", {"chosen_scenario": scenario})
        assert (await alice_b.get(f"/moves/{move}/budget")).json() == before


async def test_ac1_budget_uses_the_edited_shared_data(alice_b):
    move = await stocked_move(alice_b)
    await alice_b.put(f"/moves/{move}/budget/inputs", INPUTS)
    before = (await alice_b.get(f"/moves/{move}/budget")).json()
    await alice_b.patch(f"/moves/{move}/profile", {"origin": {"floor": 20, "elevator": "no"}})
    after = (await alice_b.get(f"/moves/{move}/budget")).json()
    assert after != before


# --- OpenAPI ----------------------------------------------------------------------------------


async def test_ac5_old_shared_fields_are_marked_obsolete_in_openapi(client):
    schema = (await client.get("/openapi.json")).json()["components"]["schemas"]
    assert schema["BudgetInputsRequest"]["properties"]["origin_floor"]["deprecated"] is True
    assert schema["PlannerUpsertRequest"]["properties"]["move_date"]["deprecated"] is True
    assert schema["PlannerProfile"]["properties"]["elevator_origin"]["deprecated"] is True
    assert "deprecated" not in schema["BudgetInputsRequest"]["properties"]["diy_helpers"]
    assert "/api/v1/moves/{move_id}/profile" in (await client.get("/openapi.json")).json()["paths"]
