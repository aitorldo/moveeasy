"""GET /moves/{id}/packing-plan (spec 06 §7, CA-7, CA-8, CA-9, CA-13, RN-16..RN-21)."""

import pytest

from tests.integration.auth.conftest import BASE

pytestmark = pytest.mark.anyio


async def plan(user, move, **params):
    return await user.get(f"/moves/{move}/packing-plan", params=params)


async def build_inventory(user):
    move = await user.make_move()
    kitchen = await user.make_room(move, "Cocina", "cocina")
    await user.make_item(kitchen, "vaso_copa", 12)  # frágil, embalable
    await user.make_item(kitchen, "vajilla_juego", 1)
    await user.make_item(kitchen, "frigorifico", 1)  # no embalable
    study = await user.make_room(move, "Despacho", "despacho")
    await user.make_item(study, "libro", 200)
    await user.make_room(move, "Vacía", "trastero")
    return move, kitchen, study


async def test_plan_requires_authentication(client, alice):
    move, _, _ = await build_inventory(alice)
    r = await client.get(f"{BASE}/moves/{move}/packing-plan")
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHORIZED"


async def test_cross_user_plan_is_404_and_so_is_a_foreign_room_filter(alice, bob):
    move, kitchen, _ = await build_inventory(alice)
    assert (await plan(bob, move)).status_code == 404
    bob_move = await bob.make_move()
    await bob.make_item(await bob.make_room(bob_move), "libro", 5)
    assert (await plan(bob, bob_move, room_id=kitchen)).status_code == 404  # sala ajena
    assert (await plan(alice, move, room_id=kitchen)).status_code == 200


async def test_plan_has_boxes_with_contents_fill_and_stable_ids(alice):
    move, kitchen, study = await build_inventory(alice)
    r = await plan(alice, move)
    assert r.status_code == 200, r.text
    body = r.json()
    by_name = {room["name"]: room for room in body["rooms"]}
    assert set(by_name) == {"Cocina", "Despacho"}  # la habitación vacía se omite…
    empty_room = (await alice.get(f"/moves/{move}")).json()["rooms"][2]
    assert body["omitted_rooms"] == [{"room_id": empty_room["id"], "name": "Vacía"}]  # …y se indica
    study_plan = by_name["Despacho"]
    assert study_plan["room_id"] == study
    books = [c for b in study_plan["boxes"] for c in b["contents"] if c["name"] == "Libro"]
    assert sum(c["quantity"] for c in books) == 200
    box = study_plan["boxes"][0]
    assert box["id"].startswith(f"{study}-") and box["room_id"] == study
    assert 0 < float(box["fill_percent"]) <= 100
    assert float(box["used_volume_m3"]) <= float(box["capacity_m3"])
    assert body["rules_version"] == "1.1.0" and body["catalog_version"] == "2.0.0"


async def test_estimated_content_is_marked_and_the_remainder_is_shown(alice):
    move, _, _ = await build_inventory(alice)
    body = (await plan(alice, move)).json()
    study = next(r for r in body["rooms"] if r["name"] == "Despacho")
    lines = {line["kind"]: line for line in study["estimated_content"]}
    books = lines["libros"]  # 200 libros reales = 0,20 m³ frente a 0,10 m³ estimados
    assert books["status"] == "deducted"
    assert books["note"] == "contenido estimado restante tras descontar tu inventario"
    assert (books["estimated_volume_m3"], books["inventoried_volume_m3"]) == ("0.10", "0.20")
    assert (books["remaining_volume_m3"], books["inventory_exceeds_estimate"]) == ("0.00", True)
    untouched = lines["electronica"]
    assert untouched["status"] == "estimated" and untouched["inventory_exceeds_estimate"] is False
    assert untouched["note"] == "contenido estimado (no inventariado)"
    assert untouched["remaining_volume_m3"] == untouched["estimated_volume_m3"]
    estimated_in_boxes = [c for b in study["boxes"] for c in b["contents"] if c["estimated"]]
    assert estimated_in_boxes and all(c["item_id"] is None for c in estimated_in_boxes)
    assert not any(c["name"] == "libros" for c in estimated_in_boxes)  # remanente 0: no se reparte


async def test_delicate_boxes_list_their_fragile_objects(alice):
    move, kitchen, _ = await build_inventory(alice)
    body = (await plan(alice, move, room_id=kitchen)).json()
    (kitchen_plan,) = body["rooms"]
    fragile = [b for b in kitchen_plan["boxes"] if b["fragile"]]
    assert fragile and body["fragile_boxes"] == len(fragile)
    names = {i["name"] for b in fragile for i in b["fragile_items"]}
    assert "Vaso o copa" in names or "Juego de vajilla (12 servicios)" in names
    for b in kitchen_plan["boxes"]:
        assert all(c["fragile"] == b["fragile"] for c in b["contents"])  # nunca se mezclan


async def test_plan_is_deterministic_and_follows_edits(alice):
    """CA-8: recalcular da lo mismo; marcar delicado o editar cambia el plan de forma coherente."""
    move = await alice.make_move()
    room = await alice.make_room(move, "Juguetes", "infantil")
    toy = await alice.make_item(room, "juguetes_caja", 3)
    await alice.make_item(room, "juego_mesa", 4)
    first, second = (await plan(alice, move)).json(), (await plan(alice, move)).json()
    assert first == second
    assert first["fragile_boxes"] == 0
    await alice.patch(f"/items/{toy['id']}", {"fragile": True})
    after = (await plan(alice, move)).json()
    assert after != first and after["fragile_boxes"] >= 1
    assert any(m["material"] == "papel_embalar" for m in after["materials"])
    await alice.patch(f"/items/{toy['id']}", {"fragile": False})
    assert (await plan(alice, move)).json() == first  # vuelve al plan anterior


async def test_provisional_and_outside_objects_are_reported(alice):
    move = await alice.make_move()
    room = await alice.make_room(move, "Salón", "salon")
    measured = {"width_cm": 30, "depth_cm": 30, "height_cm": 30}
    await alice.post(
        f"/rooms/{room}/items/import",
        {
            "mode": "add",
            "items": [
                {"name": "Rara", "quantity": 2},
                {"name": "Con medidas", "quantity": 1, "dimensions_cm": measured},
            ],
        },
    )
    body = (await plan(alice, move)).json()
    assert body["provisional"]["count"] == 2  # los dos sin catalogar siguen pendientes
    outside = body["rooms"][0]["outside_boxes"]
    # solo hay objetos NO embalables (`boxable` es falso), así que nada va en caja;
    # el que no tiene volumen tampoco figura entre los de «fuera de cajas»
    assert outside == [] and body["rooms"][0]["boxes"] != []
    assert body["furniture_volume_m3"] == "0.03"  # solo cuenta el que tiene medidas (0,027)


async def test_a_boxable_object_without_volume_is_listed_outside_boxes(alice):
    move = await alice.make_move()
    room = await alice.make_room(move)
    await alice.post(
        f"/rooms/{room}/items/import", {"mode": "add", "items": [{"name": "Rara", "quantity": 2}]}
    )
    rare = (await alice.get(f"/rooms/{room}")).json()["groups"][0]["items"][0]
    assert (await alice.patch(f"/items/{rare['id']}", {"boxable": True})).status_code == 200
    body = (await plan(alice, move)).json()
    outside = body["rooms"][0]["outside_boxes"]
    assert [(o["name"], o["reason"], o["provisional"]) for o in outside] == [
        ("Rara", "no_volume", True)
    ]


async def test_oversized_boxable_object_goes_outside_boxes(alice):
    move = await alice.make_move()
    room = await alice.make_room(move)
    r = await alice.post(
        f"/rooms/{room}/items",
        {"name": "Maxi impresora", "quantity": 1, "unit_volume_m3": "0.2", "boxable": True},
    )
    assert r.status_code == 201
    body = (await plan(alice, move)).json()
    outside = body["rooms"][0]["outside_boxes"]
    assert [(o["name"], o["reason"]) for o in outside] == [
        ("Maxi impresora", "exceeds_largest_box")
    ]
    assert body["furniture_volume_m3"] == "0.20"


async def test_content_level_and_filters_are_validated(alice):
    move, _, _ = await build_inventory(alice)
    assert (await plan(alice, move, content_level="mucho")).status_code == 422
    assert (await plan(alice, move, room_id="no-uuid")).status_code == 422
    low = (await plan(alice, move, content_level="minimalista")).json()
    high = (await plan(alice, move, content_level="abundante")).json()
    assert low["content_level"] == "minimalista" and high["content_level"] == "abundante"


async def test_a_plan_over_the_box_limit_is_a_resource_limit_error(make_env, make_user):
    env = make_env(max_plan_boxes=5)
    user = await make_user(env, "grande@example.com")
    move = await user.make_move()
    room = await user.make_room(move)
    await user.make_item(room, "libro", 1000)
    r = await plan(user, move)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "RESOURCE_LIMIT_REACHED")
    await user.client.__aexit__(None, None, None)


async def test_a_move_without_objects_has_an_empty_plan(alice):
    move = await alice.make_move()
    await alice.make_room(move)
    body = (await plan(alice, move)).json()
    assert body["rooms"] == [] and body["warnings"] == ["EMPTY_PLAN"]
    assert len(body["omitted_rooms"]) == 1 and body["total_volume_m3"] == "0.00"
