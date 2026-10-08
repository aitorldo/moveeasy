"""GET /moves/{id}/box-labels.pdf (spec 08 §6, CA-1..CA-9 y casos límite). App real + Postgres."""

import io
import logging

import pytest
from pypdf import PdfReader

from moveeasy.application.ports import LabelRenderer
from tests.integration.auth.conftest import BASE

pytestmark = pytest.mark.anyio


def pdf_of(response) -> PdfReader:
    assert response.status_code == 200, response.text
    return PdfReader(io.BytesIO(response.content))


def all_text(reader: PdfReader) -> str:
    return "\n".join(page.extract_text() for page in reader.pages)


async def labels(user, move, **params):
    return await user.get(f"/moves/{move}/box-labels.pdf", params=params)


async def build_inventory(user, kitchen_name="Cocina"):
    move = await user.make_move("Piso nuevo", move_date="2026-11-01")
    kitchen = await user.make_room(move, kitchen_name, "cocina")
    await user.make_item(kitchen, "vaso_copa", 12)  # frágil y embalable
    study = await user.make_room(move, "Despacho", "despacho")
    await user.make_item(study, "libro", 400)  # varias cajas
    return move, kitchen, study


async def box_ids(user, move) -> dict[str, list[str]]:
    body = (await user.get(f"/moves/{move}/packing-plan")).json()
    return {room["room_id"]: [b["id"] for b in room["boxes"]] for room in body["rooms"]}


# --- CA-1, CA-2, CA-3 y cabeceras (§5.6) ---------------------------------------------------------


async def test_ca1_ca2_returns_a_valid_pdf_with_one_label_per_box(alice):
    move, kitchen, study = await build_inventory(alice)
    ids = await box_ids(alice, move)
    total = sum(len(v) for v in ids.values())
    r = await labels(alice, move)
    reader = pdf_of(r)
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")
    assert len(reader.pages) == -(-total // 8)
    text = all_text(reader)
    for expected in ("Cocina", "Despacho", f"01 / {total}", f"{total:02d} / {total}", "ME-"):
        assert expected in text
    assert "Piso nuevo" in text and "01/11/2026" in text


async def test_ca3_fragile_boxes_are_marked_and_the_others_are_not(alice):
    move, kitchen, study = await build_inventory(alice)
    plan = (await alice.get(f"/moves/{move}/packing-plan")).json()
    boxes = [b for room in plan["rooms"] for b in room["boxes"]]
    fragile = next(b["id"] for b in boxes if b["fragile"])
    normal = next(b["id"] for b in boxes if not b["fragile"])
    marked = all_text(pdf_of(await labels(alice, move, box_ids=fragile)))
    assert "FRÁGIL" in marked and "ESTE LADO" in marked and "ARRIBA" in marked
    plain = all_text(pdf_of(await labels(alice, move, box_ids=normal)))
    assert "FRÁGIL" not in plain and "ESTE LADO" not in plain


async def test_download_headers_are_safe(alice):
    move, *_ = await build_inventory(alice)
    r = await labels(alice, move)
    assert r.headers["content-disposition"] == (
        'attachment; filename="moveeasy-etiquetas-hoja-a4.pdf"'
    )
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["x-content-type-options"] == "nosniff"
    single = await labels(alice, move, layout="single_a6")
    assert "una-a6.pdf" in single.headers["content-disposition"]


async def test_filename_never_contains_user_text(alice):
    move, *_ = await build_inventory(alice, kitchen_name='<b>"x"</b>; filename=evil.exe')
    r = await labels(alice, move)
    assert "evil" not in r.headers["content-disposition"] and "<b>" not in str(r.headers)


async def test_content_level_matches_the_packing_plan_the_user_is_looking_at(alice):
    move, *_ = await build_inventory(alice)
    for level in ("minimalista", "abundante"):
        plan = (
            await alice.get(f"/moves/{move}/packing-plan", params={"content_level": level})
        ).json()
        total = sum(len(room["boxes"]) for room in plan["rooms"])
        reader = pdf_of(await labels(alice, move, layout="single_a6", content_level=level))
        assert len(reader.pages) == total
        assert f"{total:02d} / {total}" in all_text(reader)
    assert (await labels(alice, move, content_level="enorme")).status_code == 422


# --- CA-4: layouts ------------------------------------------------------------------------------


async def test_ca4_single_a6_has_one_label_per_page(alice):
    move, *_ = await build_inventory(alice)
    total = sum(len(v) for v in (await box_ids(alice, move)).values())
    reader = pdf_of(await labels(alice, move, layout="single_a6"))
    assert len(reader.pages) == total and total > 1


async def test_case13_unknown_layout_is_422(alice):
    move, *_ = await build_inventory(alice)
    r = await labels(alice, move, layout="termica")
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


# --- CA-5: filtros y numeración global ----------------------------------------------------------


async def test_ca5_room_filter_keeps_the_global_numbering(alice):
    move, kitchen, study = await build_inventory(alice)
    ids = await box_ids(alice, move)
    total = sum(len(v) for v in ids.values())
    reader = pdf_of(await labels(alice, move, room_id=study))
    text = all_text(reader)
    first_study_number = len(ids[kitchen]) + 1
    assert f"{first_study_number:02d} / {total}" in text
    assert "Cocina" not in text and f"01 / {total}" not in text  # case 14


async def test_ca5_and_case11_box_ids_filter_and_duplicates_are_collapsed(alice):
    move, kitchen, study = await build_inventory(alice)
    ids = await box_ids(alice, move)
    wanted = ids[study][0]
    r = await alice.get(
        f"/moves/{move}/box-labels.pdf", params=[("box_ids", wanted), ("box_ids", wanted)]
    )
    reader = pdf_of(r)
    assert len(reader.pages) == 1 and all_text(reader).count("ME-") == 1


async def test_case17_malformed_box_id_is_422(alice):
    move, *_ = await build_inventory(alice)
    for bad in ("1", "../../etc/passwd", "x" * 500, "<b>"):
        r = await labels(alice, move, box_ids=bad)
        assert r.status_code == 422, bad


async def test_unknown_query_parameter_is_422(alice):
    move, *_ = await build_inventory(alice)
    assert (await labels(alice, move, foo="bar")).status_code == 422


# --- CA-6: acceso y aislamiento entre usuarios --------------------------------------------------


async def test_ca6_requires_authentication(client, alice):
    move, *_ = await build_inventory(alice)
    r = await client.get(f"{BASE}/moves/{move}/box-labels.pdf")
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHORIZED"


async def test_ca6_other_users_move_room_and_boxes_are_404(alice, bob):
    move, kitchen, study = await build_inventory(alice)
    ids = await box_ids(alice, move)
    assert (await labels(bob, move)).status_code == 404
    bob_move = await bob.make_move()
    await bob.make_item(await bob.make_room(bob_move), "libro", 5)
    assert (await labels(bob, bob_move, room_id=kitchen)).status_code == 404
    r = await labels(bob, bob_move, box_ids=ids[study][0])
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
    assert "%PDF" not in r.text  # case 10: ni PDF parcial


async def test_ca6_foreign_and_unknown_ids_look_the_same(alice, bob):
    move, kitchen, study = await build_inventory(alice)
    ids = await box_ids(alice, move)
    unknown_move = "00000000-0000-4000-8000-000000000000"
    foreign = await labels(bob, move)
    unknown = await labels(bob, unknown_move)
    assert foreign.status_code == unknown.status_code == 404
    assert foreign.json() == unknown.json()
    bob_move = await bob.make_move()
    await bob.make_item(await bob.make_room(bob_move), "libro", 5)
    ghost = f"{kitchen}-mediana-99"
    a = await labels(bob, bob_move, box_ids=ids[study][0])
    b = await labels(bob, bob_move, box_ids=ghost)
    assert a.status_code == b.status_code == 404 and a.json() == b.json()


async def test_case10_one_foreign_id_among_valid_ones_gives_404_and_no_pdf(alice, bob):
    move, kitchen, study = await build_inventory(alice)
    ids = await box_ids(alice, move)
    r = await alice.get(
        f"/moves/{move}/box-labels.pdf",
        params=[("box_ids", ids[study][0]), ("box_ids", f"{kitchen}-grande-9")],
    )
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")


# --- Estado: sin cajas y recálculo (CA-8, casos 1 y 2) -------------------------------------------


async def test_case1_ca8_move_without_boxes_is_422_no_boxes_match(alice):
    move = await alice.make_move()
    await alice.make_room(move)
    r = await labels(alice, move)
    assert r.status_code == 422 and r.json()["error"]["code"] == "NO_BOXES_MATCH"


async def test_case1_room_without_boxes_is_422_not_404(alice):
    move, *_ = await build_inventory(alice)
    empty = await alice.make_room(move, "Vacía", "trastero")
    r = await labels(alice, move, room_id=empty)
    assert r.status_code == 422 and r.json()["error"]["code"] == "NO_BOXES_MATCH"


async def test_case2_ca8_labels_always_follow_the_current_inventory(alice):
    move, kitchen, study = await build_inventory(alice)
    before = len(pdf_of(await labels(alice, move, layout="single_a6")).pages)
    await alice.make_item(study, "libro", 1000)
    after = len(pdf_of(await labels(alice, move, layout="single_a6")).pages)
    assert after > before  # sin 409: no existe un estado "desactualizado"


# --- Límites (§5.5) -----------------------------------------------------------------------------


async def test_case12_more_boxes_than_the_limit_is_422_too_many_boxes(make_env, make_user):
    env = make_env(max_boxes_per_pdf=1)
    alice = await make_user(env, "limit@example.com")
    move, *_ = await build_inventory(alice)
    r = await labels(alice, move)
    assert r.status_code == 422 and r.json()["error"]["code"] == "TOO_MANY_BOXES"
    only_one = await box_ids(alice, move)
    one = next(iter(only_one.values()))[0]
    assert (await labels(alice, move, box_ids=one)).status_code == 200  # con filtro sí cabe


async def test_case15_rate_limit_gives_429_with_retry_after(make_env, make_user):
    env = make_env(rate_limit_box_labels="2/minute")
    alice = await make_user(env, "rate@example.com")
    move, *_ = await build_inventory(alice)
    assert (await labels(alice, move)).status_code == 200
    assert (await labels(alice, move)).status_code == 200
    r = await labels(alice, move)
    assert r.status_code == 429 and r.json()["error"]["code"] == "RATE_LIMITED"
    assert int(r.headers["retry-after"]) >= 1


async def test_rate_limit_is_per_user_not_shared(make_env, make_user):
    env = make_env(rate_limit_box_labels="1/minute")
    alice = await make_user(env, "a@example.com")
    bob = await make_user(env, "b@example.com")
    a_move, *_ = await build_inventory(alice)
    b_move, *_ = await build_inventory(bob)
    assert (await labels(alice, a_move)).status_code == 200
    assert (await labels(alice, a_move)).status_code == 429
    assert (await labels(bob, b_move)).status_code == 200


async def test_unauthenticated_requests_do_not_consume_the_user_limit(client, alice):
    move, *_ = await build_inventory(alice)
    for _ in range(15):
        assert (await client.get(f"{BASE}/moves/{move}/box-labels.pdf")).status_code == 401
    assert (await labels(alice, move)).status_code == 200


# --- Errores de generación (500 genérico) -------------------------------------------------------


class ExplodingRenderer(LabelRenderer):
    def render(self, labels, layout):
        raise RuntimeError("secreto interno /srv/app/fuente.ttf")


async def test_render_failure_is_a_generic_500(env, alice):
    move, *_ = await build_inventory(alice)
    env.app.state.label_renderer = ExplodingRenderer()
    r = await labels(alice, move)
    assert r.status_code == 500 and r.json()["error"]["code"] == "LABEL_RENDER_FAILED"
    assert "secreto" not in r.text and "fuente" not in r.text and "Traceback" not in r.text


# --- CA-7 y CA-9: texto hostil, sin persistencia, logs sin contenido ----------------------------


async def test_ca7_hostile_room_name_comes_out_literal_in_the_pdf(alice):
    hostile = '<b>Cocina</b> & "x" %s'
    move, *_ = await build_inventory(alice, kitchen_name=hostile)
    r = await labels(alice, move)
    assert hostile in all_text(pdf_of(r)).replace("\n", " ")


async def test_ca9_no_file_is_written_and_logs_have_no_box_content(
    alice, tmp_path, monkeypatch, caplog
):
    monkeypatch.chdir(tmp_path)
    move, *_ = await build_inventory(alice, kitchen_name="Cocina secreta")
    with caplog.at_level(logging.DEBUG):
        r = await labels(alice, move)
    assert r.status_code == 200
    assert list(tmp_path.iterdir()) == []
    assert "box_labels_generated" in caplog.text
    for secret in ("Cocina secreta", "Despacho", "Piso nuevo", "Libro", "vaso"):
        assert secret not in caplog.text
