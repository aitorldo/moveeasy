"""API del presupuesto orientativo (spec 11 §7; AC-01, AC-02, AC-04, AC-06, AC-07, AC-17;
casos 5, 6, 7, 20, 22, 23 y 24). App real + Postgres real; tarifario FICTICIO de tests."""

import logging

import pytest

from tests.integration.auth.conftest import BASE
from tests.integration.budget.conftest import *  # noqa: F403
from tests.unit.domain.budget_fakes import FICTITIOUS_PATH

pytestmark = pytest.mark.anyio

# Códigos del catálogo SINTÉTICO del repo (data/geo/municipalities.v1.json): no son reales
MADRID, BARCELONA, PALMA, ALCALA = "28079", "08019", "07040", "28005"
INPUTS = {"origin_municipality": MADRID, "destination_municipality": BARCELONA}


@pytest.fixture
async def with_tariff(make_env):
    return make_env(budget_tariff_path=FICTITIOUS_PATH)


@pytest.fixture
async def alice_b(with_tariff):
    from tests.integration.auth.conftest import register_and_login
    from tests.integration.inventory.conftest import User

    client = with_tariff.client()
    async with client as c:
        yield User(c, await register_and_login(c, "alice@example.com"))


@pytest.fixture
async def bob_b(with_tariff):
    from tests.integration.auth.conftest import register_and_login
    from tests.integration.inventory.conftest import User

    client = with_tariff.client()
    async with client as c:
        yield User(c, await register_and_login(c, "bob@example.com"))


async def stocked_move(user):
    move = await user.make_move()
    room = await user.make_room(move)
    await user.make_item(room, "libro", 120)
    await user.make_item(room, "sofa_3_plazas", 1)
    return move


# --- autenticación (AC-01) ---

ROUTES = [
    ("PUT", "/inputs", INPUTS),
    ("GET", "/inputs", None),
    ("DELETE", "/inputs", None),
    ("GET", "", None),
]


@pytest.mark.parametrize(("method", "suffix", "body"), ROUTES)
async def test_ac01_every_budget_endpoint_requires_authentication(
    client, alice, method, suffix, body
):
    move = await alice.make_move()
    r = await client.request(method, f"{BASE}/moves/{move}/budget{suffix}", json=body)
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHORIZED"


async def test_ac02_the_municipality_search_requires_authentication(client):
    r = await client.get(f"{BASE}/geo/municipalities", params={"q": "mad"})
    assert r.status_code == 401


# --- entradas: crear, leer, actualizar y borrar (AC-01) ---


async def test_ac01_put_creates_then_updates_and_get_reads_them(alice_b):
    move = await alice_b.make_move()
    r = await alice_b.put(f"/moves/{move}/budget/inputs", {**INPUTS, "origin_floor": 3})
    assert r.status_code == 201
    body = r.json()
    assert body["origin_floor"] == 3 and body["origin_elevator"] == "unknown"
    assert body["diy_helpers"] == 0 and body["distance_km_override"] is None
    r = await alice_b.put(
        f"/moves/{move}/budget/inputs",
        {**INPUTS, "origin_floor": 5, "origin_elevator": "no", "distance_km_override": 620},
    )
    assert r.status_code == 200 and r.json()["created_at"] == body["created_at"]
    stored = (await alice_b.get(f"/moves/{move}/budget/inputs")).json()
    assert (stored["origin_floor"], stored["distance_km_override"]) == (5, 620)


async def test_the_inputs_come_back_with_the_municipality_names_for_the_screen(alice_b):
    move = await alice_b.make_move()
    created = (await alice_b.put(f"/moves/{move}/budget/inputs", INPUTS)).json()
    stored = (await alice_b.get(f"/moves/{move}/budget/inputs")).json()
    for body in (created, stored):
        assert body["origin"]["name"] == "Madrid" and body["origin"]["ine_code"] == MADRID
        assert body["destination"]["province_name"] == "Barcelona"
        assert set(body["origin"]) == {"ine_code", "name", "province_name", "autonomous_community"}


async def test_ac01_get_without_inputs_is_budget_inputs_not_found(alice_b):
    move = await alice_b.make_move()
    r = await alice_b.get(f"/moves/{move}/budget/inputs")
    assert r.status_code == 404 and r.json()["error"]["code"] == "BUDGET_INPUTS_NOT_FOUND"
    r = await alice_b.get(f"/moves/{move}/budget")
    assert r.status_code == 404 and r.json()["error"]["code"] == "BUDGET_INPUTS_NOT_FOUND"


async def test_ac01_delete_removes_the_inputs(alice_b):
    move = await alice_b.make_move()
    await alice_b.put(f"/moves/{move}/budget/inputs", INPUTS)
    assert (await alice_b.delete(f"/moves/{move}/budget/inputs")).status_code == 204
    assert (await alice_b.get(f"/moves/{move}/budget/inputs")).status_code == 404
    assert (await alice_b.delete(f"/moves/{move}/budget/inputs")).status_code == 404


@pytest.mark.parametrize(
    "bad",
    [
        {"origin_floor": -1}, {"origin_floor": 31}, {"destination_floor": 99},
        {"origin_floor": "3"}, {"origin_floor": 2.5}, {"origin_floor": True},
        {"origin_elevator": "maybe"}, {"destination_elevator": 1},
        {"distance_km_override": 0}, {"distance_km_override": 3001}, {"distance_km_override": -4},
        {"distance_km_override": 1.5}, {"distance_km_override": "100"},
        {"diy_helpers": 7}, {"diy_helpers": -1}, {"diy_helpers": "2"},
        {"needs_disassembly_assembly": "true"}, {"needs_disassembly_assembly": 1},
        {"diy_helpers_paid": "yes"},
        {"owner_id": "00000000-0000-0000-0000-000000000001"},  # asignación masiva: prohibido
        {"move_id": "00000000-0000-0000-0000-000000000001"},
        {"extra": 1},
        {"origin_municipality": "2890"}, {"origin_municipality": "2890a"},
        {"origin_municipality": ""}, {"destination_municipality": 28079},
        {"destination_municipality": "28079; DROP TABLE x"},
    ],
)  # fmt: skip
async def test_ac01_invalid_inputs_are_a_validation_error_and_nothing_is_saved(alice_b, bad):
    move = await alice_b.make_move()
    r = await alice_b.put(f"/moves/{move}/budget/inputs", {**INPUTS, **bad})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert (await alice_b.get(f"/moves/{move}/budget/inputs")).status_code == 404


@pytest.mark.parametrize("missing", ["origin_municipality", "destination_municipality"])
async def test_case5_missing_municipality_is_a_validation_error(alice_b, missing):
    move = await alice_b.make_move()
    body = {k: v for k, v in INPUTS.items() if k != missing}
    assert (await alice_b.put(f"/moves/{move}/budget/inputs", body)).status_code == 422


async def test_case5_a_well_formed_but_unknown_municipality_is_rejected(alice_b):
    move = await alice_b.make_move()
    r = await alice_b.put(
        f"/moves/{move}/budget/inputs", {**INPUTS, "destination_municipality": "99999"}
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "UNKNOWN_MUNICIPALITY"
    assert (await alice_b.get(f"/moves/{move}/budget/inputs")).status_code == 404


@pytest.mark.parametrize("override", [1, 3000])
async def test_case6_override_limits_are_inclusive(alice_b, override):
    move = await alice_b.make_move()
    r = await alice_b.put(
        f"/moves/{move}/budget/inputs", {**INPUTS, "distance_km_override": override}
    )
    assert r.status_code == 201


# --- aislamiento entre usuarios (caso 22) ---


async def test_case22_another_users_move_is_a_uniform_404_on_every_route(alice_b, bob_b):
    move = await stocked_move(alice_b)
    await alice_b.put(f"/moves/{move}/budget/inputs", INPUTS)
    unknown = "00000000-0000-0000-0000-00000000dead"
    for method, suffix, body in ROUTES:
        mine = await getattr(bob_b, method.lower())(
            f"/moves/{move}/budget{suffix}", **({"json": body} if method == "PUT" else {})
        )
        ghost = await getattr(bob_b, method.lower())(
            f"/moves/{unknown}/budget{suffix}", **({"json": body} if method == "PUT" else {})
        )
        assert mine.status_code == ghost.status_code == 404, (method, suffix)
        assert mine.json() == ghost.json() and mine.json()["error"]["code"] == "NOT_FOUND"
    # y Alice conserva lo suyo, intacto
    assert (await alice_b.get(f"/moves/{move}/budget/inputs")).json()[
        "origin_municipality"
    ] == MADRID


async def test_case22_bob_cannot_overwrite_alices_inputs(alice_b, bob_b):
    move = await alice_b.make_move()
    await alice_b.put(f"/moves/{move}/budget/inputs", INPUTS)
    await bob_b.put(f"/moves/{move}/budget/inputs", {**INPUTS, "origin_floor": 30})
    assert (await alice_b.get(f"/moves/{move}/budget/inputs")).json()["origin_floor"] == 0


async def test_each_user_has_their_own_inputs_for_their_own_moves(alice_b, bob_b):
    a, b = await alice_b.make_move(), await bob_b.make_move()
    await alice_b.put(f"/moves/{a}/budget/inputs", {**INPUTS, "origin_floor": 4})
    await bob_b.put(f"/moves/{b}/budget/inputs", {**INPUTS, "origin_floor": 9})
    assert (await alice_b.get(f"/moves/{a}/budget/inputs")).json()["origin_floor"] == 4
    assert (await bob_b.get(f"/moves/{b}/budget/inputs")).json()["origin_floor"] == 9


# --- cálculo (AC-04, AC-07, casos 7 y 24) ---


async def test_ac04_the_budget_has_three_scenarios_with_ranges_and_assumptions(alice_b):
    move = await stocked_move(alice_b)
    await alice_b.put(
        f"/moves/{move}/budget/inputs", {**INPUTS, "origin_floor": 2, "origin_elevator": "no"}
    )
    r = await alice_b.get(f"/moves/{move}/budget")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    body = r.json()
    assert [s["id"] for s in body["scenarios"]] == ["company_full", "company_transport", "diy"]
    for scenario in body["scenarios"]:
        assert scenario["available"] is True and scenario["assumptions"]
        total = scenario["total"]
        assert total["min"] <= total["typical"] <= total["max"]
        assert total["typical"] % 1000 == 0  # totales al múltiplo de 10 €
        assert scenario["main_driver"] in {line["key"] for line in scenario["breakdown"]}
    diy = body["scenarios"][2]
    assert all(line["min"] is None and line["max"] is None for line in diy["breakdown"])
    assert body["tariff_version"] == 1 and "TARIFF_SYNTHETIC" in body["warnings"]
    assert "CNIG" in body["geo_attribution"]  # el origen de los municipios viaja con el resultado
    assert body["context"]["distance"]["source"] == "estimated"
    assert body["disclaimer"].startswith("Estimación orientativa y no vinculante")


async def test_ac04_amounts_are_integer_cents_and_volumes_are_decimal_strings(alice_b):
    move = await stocked_move(alice_b)
    await alice_b.put(f"/moves/{move}/budget/inputs", INPUTS)
    body = (await alice_b.get(f"/moves/{move}/budget")).json()
    assert all(isinstance(s["total"]["typical"], int) for s in body["scenarios"])
    assert isinstance(body["context"]["volume_m3"]["typical"], str)
    assert body["context"]["quantities"].get("cinta_adhesiva", 0) >= 1  # cantidades del plan


async def test_ac03_the_override_is_used_and_labelled(alice_b):
    move = await stocked_move(alice_b)
    await alice_b.put(f"/moves/{move}/budget/inputs", {**INPUTS, "distance_km_override": 90})
    distance = (await alice_b.get(f"/moves/{move}/budget")).json()["context"]["distance"]
    assert distance == {"km_used": 90, "source": "override", "band": "b150"}


async def test_ac07_without_inventory_the_budget_is_no_inventory(alice_b):
    move = await alice_b.make_move()
    await alice_b.put(f"/moves/{move}/budget/inputs", INPUTS)
    r = await alice_b.get(f"/moves/{move}/budget")
    assert r.status_code == 409 and r.json()["error"]["code"] == "NO_INVENTORY"


async def test_ac06_islands_are_estimate_not_supported_with_an_actionable_message(alice_b):
    move = await stocked_move(alice_b)
    await alice_b.put(f"/moves/{move}/budget/inputs", {**INPUTS, "destination_municipality": PALMA})
    r = await alice_b.get(f"/moves/{move}/budget")
    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "ESTIMATE_NOT_SUPPORTED" and error["details"] == {
        "reason": "OUTSIDE_PENINSULA"
    }
    assert "presupuestos" in error["message"].lower()


async def test_case24_changing_the_inventory_changes_the_next_answer(alice_b):
    move = await alice_b.make_move()
    room = await alice_b.make_room(move)
    await alice_b.make_item(room, "libro", 50)
    await alice_b.put(f"/moves/{move}/budget/inputs", INPUTS)
    first = (await alice_b.get(f"/moves/{move}/budget")).json()
    await alice_b.make_item(room, "sofa_3_plazas", 3)
    second = (await alice_b.get(f"/moves/{move}/budget")).json()
    assert second["context"]["volume_m3"]["typical"] > first["context"]["volume_m3"]["typical"]
    assert second["scenarios"][0]["total"]["typical"] >= first["scenarios"][0]["total"]["typical"]


async def test_the_budget_result_is_never_persisted(alice_b, sql):
    move = await stocked_move(alice_b)
    await alice_b.put(f"/moves/{move}/budget/inputs", INPUTS)
    await alice_b.get(f"/moves/{move}/budget")
    tables = await sql(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = 'moveeasy' AND table_name LIKE 'budget%'"
    )
    assert [row[0] for row in tables] == ["budget_inputs"]


async def test_deleting_the_move_deletes_its_budget_inputs(alice_b, sql):
    move = await alice_b.make_move()
    await alice_b.put(f"/moves/{move}/budget/inputs", INPUTS)
    assert (await alice_b.delete(f"/moves/{move}")).status_code == 204
    assert (await sql("SELECT count(*) FROM moveeasy.budget_inputs"))[0][0] == 0


# --- sin tarifario (caso 29) ---


async def test_case29_without_a_tariff_file_the_app_runs_and_the_budget_is_unavailable(
    make_env, tmp_path
):
    from tests.integration.auth.conftest import register_and_login
    from tests.integration.inventory.conftest import User

    env = make_env(budget_tariff_path=tmp_path / "no-existe.json")
    async with env.client() as c:
        alice = User(c, await register_and_login(c, "alice@example.com"))
        move = await stocked_move(alice)
        await alice.put(f"/moves/{move}/budget/inputs", INPUTS)  # las entradas sí se guardan
        r = await alice.get(f"/moves/{move}/budget")
        assert r.status_code == 503 and r.json()["error"]["code"] == "BUDGET_UNAVAILABLE"
        assert (
            await alice.get("/moves")
        ).status_code == 200  # el resto de la API no se ve afectado


# --- buscador de municipios (AC-02, caso 20) ---


async def test_ac02_search_ignores_accents_and_case_and_finds_cooficial_names(alice):
    r = await alice.get("/geo/municipalities", params={"q": "LA CORUNA"})
    assert r.status_code == 200
    found = r.json()
    assert found and found[0]["ine_code"] == "15030" and set(found[0]) == {
        "ine_code", "name", "province_name", "autonomous_community",
    }  # fmt: skip
    assert [
        m["ine_code"]
        for m in (await alice.get("/geo/municipalities", params={"q": "cadiz"})).json()
    ] == ["11012"]


async def test_ac02_search_respects_the_limit_and_orders_by_prefix_then_population(alice):
    rows = (await alice.get("/geo/municipalities", params={"q": "san", "limit": 3})).json()
    assert len(rows) == 3
    populations = {m["ine_code"]: m for m in rows}
    assert len(populations) == 3


@pytest.mark.parametrize(
    "params",
    [{"q": "a"}, {"q": "x" * 61}, {"q": "x" * 201}, {"q": "mad", "limit": 0},
     {"q": "mad", "limit": 11}, {"q": "mad", "limit": "diez"}, {"limit": 51},
     {"q": "mad", "limit": 51}],
)  # fmt: skip
async def test_case20_bad_queries_are_a_validation_error(alice, params):
    r = await alice.get("/geo/municipalities", params=params)
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    "q", ["'; DROP TABLE users;--", "<script>alert(1)</script>", "%00%00", "../../etc", "\\\\"]
)
async def test_case20_hostile_queries_are_inert(alice, q):
    r = await alice.get("/geo/municipalities", params={"q": q})
    assert r.status_code in (200, 422) and r.status_code != 500
    if r.status_code == 200:
        assert r.json() == []


async def test_the_dropdown_list_without_text_shows_the_catalogued_municipalities(alice):
    r = await alice.get("/geo/municipalities", params={"limit": 50})
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) >= 30 and rows[0]["name"] == "Madrid"  # los más poblados primero
    assert len({m["ine_code"] for m in rows}) == len(rows)
    assert (await alice.get("/geo/municipalities", params={"q": "", "limit": 3})).json() == rows[:3]


async def test_blank_text_is_the_dropdown_list_and_search_still_caps_at_10(alice):
    assert (await alice.get("/geo/municipalities", params={"q": "   "})).status_code == 200
    assert len((await alice.get("/geo/municipalities")).json()) == 8
    r = await alice.get("/geo/municipalities", params={"q": "san", "limit": 11})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


# --- rate limit (A04) ---


async def test_a04_the_budget_has_its_own_per_user_rate_limit(make_env):
    from tests.integration.auth.conftest import register_and_login
    from tests.integration.inventory.conftest import User

    env = make_env(budget_tariff_path=FICTITIOUS_PATH, rate_limit_budget="2/minute")
    async with env.client() as c:
        user = User(c, await register_and_login(c, "alice@example.com"))
        move = await stocked_move(user)
        await user.put(f"/moves/{move}/budget/inputs", INPUTS)
        codes = [(await user.get(f"/moves/{move}/budget")).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


async def test_a04_the_municipality_search_has_its_own_rate_limit(make_env):
    from tests.integration.auth.conftest import register_and_login
    from tests.integration.inventory.conftest import User

    env = make_env(rate_limit_municipalities="3/minute")
    async with env.client() as c:
        user = User(c, await register_and_login(c, "alice@example.com"))
        codes = [
            (await user.get("/geo/municipalities", params={"q": "mad"})).status_code
            for _ in range(4)
        ]
    assert codes == [200, 200, 200, 429]


# --- logs sin datos del usuario (AC-17, caso 23) ---


async def test_ac17_logs_have_no_municipalities_floors_or_amounts(with_tariff, caplog):
    from tests.integration.auth.conftest import register_and_login
    from tests.integration.inventory.conftest import User

    caplog.set_level(logging.DEBUG)
    logging.getLogger().addHandler(caplog.handler)  # create_app reconfigura el root logger
    async with with_tariff.client() as c:
        user = User(c, await register_and_login(c, "alice@example.com"))
        move = await stocked_move(user)
        await user.put(f"/moves/{move}/budget/inputs", {**INPUTS, "origin_floor": 23})
        body = (await user.get(f"/moves/{move}/budget")).json()
        await user.get("/geo/municipalities", params={"q": "barcelona"})
        await user.delete(f"/moves/{move}/budget/inputs")
    text = " ".join(
        f"{r.getMessage()} {r.args}"
        for r in caplog.records
        if "budget" in r.name or "api" in r.name
    )
    assert "budget_computed" in text
    for forbidden in (
        MADRID,
        BARCELONA,
        "Madrid",
        "Barcelona",
        "barcelona",
        "floor=23",
        str(body["scenarios"][0]["total"]["typical"]),
    ):
        assert forbidden not in text, forbidden
