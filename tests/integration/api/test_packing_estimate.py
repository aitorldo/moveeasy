"""POST /api/v1/packing/estimate (spec 02 §8): CA-22..CA-24 y casos límite CL-01..CL-15."""

import json
import logging

import pytest
from fastapi.testclient import TestClient

from moveeasy.interfaces.api.dependencies import get_estimate_packing

from .conftest import make_app, make_client

URL = "/api/v1/packing/estimate"
KB = 1024


def item(key, quantity=1, **extra):
    return {"catalog_key": key, "quantity": quantity, **extra}


def room(label, room_type, *items):
    return {"label": label, "room_type": room_type, "items": list(items)}


def request(*rooms, level="normal"):
    return {"content_level": level, "rooms": list(rooms)}


def dormitorio(label="Dormitorio principal"):  # ejemplo A de §5.6
    return room(
        label,
        "dormitorio",
        item("armario_2_puertas"),
        item("mesita_noche", 2),
        item("cama_doble"),
    )


def cocina(label="Cocina"):  # ejemplo B de §5.6
    return room(label, "cocina", item("frigorifico"), item("lavavajillas"), item("microondas"))


@pytest.fixture
def client() -> TestClient:
    return make_client()


def estimate(client, payload, **kwargs):
    return client.post(URL, json=payload, **kwargs)


def raw(client, content, content_type="application/json"):
    return client.post(URL, content=content, headers={"content-type": content_type})


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == code
    assert response.headers["content-type"].startswith("application/json")
    assert response.headers["x-content-type-options"] == "nosniff"


# --- CA-22: respuesta válida -------------------------------------------------------------------


def test_ca22_example_a_matches_the_spec_response_exactly(client):
    r = estimate(client, request(dormitorio()))
    assert r.status_code == 200
    assert r.json() == {
        "content_level": "normal",
        "rules_version": "1.1.0",
        "catalog_version": "2.0.0",  # semver del catálogo ampliado (spec 06); el campo no cambia
        "rooms": [
            {
                "label": "Dormitorio principal",
                "room_type": "dormitorio",
                "boxes": {"pequena": 0, "mediana": 2, "grande": 5},
                "fragile_boxes": 0,
                "content_volume_m3": "0.46",
                "furniture_volume_m3": "3.80",
            }
        ],
        "boxes_to_buy": {"pequena": 0, "mediana": 3, "grande": 6},
        "fragile_boxes": 0,
        "materials": [
            {"material": "cinta_adhesiva", "quantity": 1, "unit": "rollo"},
            {"material": "rotulador", "quantity": 1, "unit": "unidad"},
            {"material": "etiqueta", "quantity": 9, "unit": "unidad"},
            {"material": "film_estirable", "quantity": 1, "unit": "rollo"},
            {"material": "manta_proteccion", "quantity": 2, "unit": "unidad"},
        ],
        "furniture_volume_m3": "3.80",
        "boxed_volume_m3": "0.60",
        "total_volume_m3": "4.40",
        "warnings": [],
    }


def test_ca22_example_b_matches_the_spec(client):
    body = estimate(client, request(cocina())).json()
    assert body["rooms"][0]["boxes"] == {"pequena": 0, "mediana": 10, "grande": 0}
    assert body["rooms"][0]["fragile_boxes"] == 8 and body["fragile_boxes"] == 8
    assert body["boxes_to_buy"] == {"pequena": 0, "mediana": 11, "grande": 0}
    assert (body["furniture_volume_m3"], body["boxed_volume_m3"], body["total_volume_m3"]) == (
        "1.46",
        "0.61",
        "2.07",
    )
    assert [(m["material"], m["quantity"], m["unit"]) for m in body["materials"]] == [
        ("cinta_adhesiva", 1, "rollo"),
        ("rotulador", 1, "unidad"),
        ("etiqueta", 11, "unidad"),
        ("plastico_burbuja", 3, "rollo"),
        ("papel_embalar", 8, "kg"),
        ("manta_proteccion", 1, "unidad"),
        ("cantonera", 4, "unidad"),
    ]


def test_ca22_all_volumes_are_strings_with_two_decimals(client):
    body = estimate(client, request(dormitorio(), cocina())).json()
    volumes = [body["furniture_volume_m3"], body["boxed_volume_m3"], body["total_volume_m3"]]
    volumes += [r[k] for r in body["rooms"] for k in ("content_volume_m3", "furniture_volume_m3")]
    for value in volumes:
        assert isinstance(value, str)
        assert len(value.split(".")[1]) == 2, value


def test_ca22_boxes_always_has_the_three_sizes_even_when_zero(client):
    body = estimate(client, request(room("Baño", "bano"))).json()
    assert set(body["rooms"][0]["boxes"]) == {"pequena", "mediana", "grande"}
    assert set(body["boxes_to_buy"]) == {"pequena", "mediana", "grande"}
    assert body["rooms"][0]["boxes"]["grande"] == 0


def test_ca22_multi_room_keeps_order_and_aggregates(client):
    body = estimate(client, request(cocina("B"), dormitorio("A"))).json()
    assert [r["label"] for r in body["rooms"]] == ["B", "A"]
    assert body["boxes_to_buy"] == {"pequena": 0, "mediana": 14, "grande": 6}
    assert body["fragile_boxes"] == 8


def test_cl01_room_without_items_gets_boxes_from_base_content(client):
    r = estimate(client, request(room("Trastero", "trastero")))
    assert r.status_code == 200
    assert r.json()["rooms"][0]["boxes"]["mediana"] == 6
    assert r.json()["warnings"] == []


@pytest.mark.parametrize("estimated", ["0.40", 0.4, "3", 3])
def test_ca22_otro_accepts_string_or_number_volume_and_warns(client, estimated):
    r = estimate(
        client,
        request(room("Salón", "salon", item("otro", 2, estimated_volume_m3=estimated))),
    )
    assert r.status_code == 200
    assert r.json()["warnings"] == ["ESTIMATED_ITEMS_INCLUDED"]
    assert r.json()["rooms"][0]["furniture_volume_m3"] == f"{2 * float(estimated):.2f}"


def test_ca22_levels_are_accepted(client):
    for level in ("minimalista", "normal", "abundante"):
        assert estimate(client, request(dormitorio(), level=level)).json()["content_level"] == level


def test_ca22_maximum_legitimate_payload_is_accepted(client):
    big = request(
        *[
            room(f"H{i}", "salon", *[item("otro", 1, estimated_volume_m3="0.4")] * 100)
            for i in range(30)
        ]
    )
    size = len(json.dumps(big))
    assert size < 256 * KB, size
    assert estimate(client, big).status_code == 200


# --- CL-02 .. CL-08 ----------------------------------------------------------------------------


def test_cl02_empty_rooms_is_422(client):
    assert_error(estimate(client, request()), 422, "VALIDATION_ERROR")


def test_cl03_31_rooms_is_422_and_30_is_ok(client):
    rooms = [room(f"H{i}", "salon") for i in range(31)]
    assert_error(estimate(client, request(*rooms)), 422, "VALIDATION_ERROR")
    assert estimate(client, request(*rooms[:30])).status_code == 200


def test_ca22_101_items_in_a_room_is_422_and_100_is_ok(client):
    many = [item("otro", 1, estimated_volume_m3="0.1")] * 101
    assert_error(estimate(client, request(room("A", "salon", *many))), 422, "VALIDATION_ERROR")
    assert estimate(client, request(room("A", "salon", *many[:100]))).status_code == 200


def test_cl04_unknown_catalog_key_is_422_unknown_catalog_key(client):
    r = estimate(client, request(room("Salón", "salon", item("SECRET-KEY-XYZ"))))
    assert_error(r, 422, "UNKNOWN_CATALOG_KEY")
    assert "SECRET-KEY-XYZ" not in r.text


@pytest.mark.parametrize(
    "extra",
    [
        {},
        {"estimated_volume_m3": None},
        {"estimated_volume_m3": "5.00"},
        {"estimated_volume_m3": "0"},
        {"estimated_volume_m3": "0.009"},
        {"estimated_volume_m3": "-1"},
    ],
)
def test_cl05_otro_without_or_with_invalid_volume_is_422(client, extra):
    r = estimate(client, request(room("Salón", "salon", item("otro", 1, **extra))))
    assert_error(r, 422, "VALIDATION_ERROR")


def test_cl06_catalog_item_with_client_volume_uses_the_catalog_volume(client):
    r = estimate(
        client, request(room("Salón", "salon", item("silla", 2, estimated_volume_m3="99")))
    )
    assert r.status_code == 200
    assert r.json()["rooms"][0]["furniture_volume_m3"] == "0.40"  # 2 × 0,20 del catálogo
    assert r.json()["warnings"] == []


def test_cl07_duplicate_labels_ignoring_case_and_outer_spaces(client):
    r = estimate(client, request(room("Dormitorio", "dormitorio"), room(" dormitorio ", "salon")))
    assert_error(r, 422, "DUPLICATE_ROOM_LABEL")
    assert "ormitorio" not in r.text


@pytest.mark.parametrize("label", ["", "   ", "\t", "con\u0000nulo", "\u0000", "a\nb", "x" * 61])
def test_cl08_invalid_label_is_422(client, label):
    assert_error(estimate(client, request(room(label, "salon"))), 422, "VALIDATION_ERROR")


def test_cl08_label_of_exactly_60_chars_is_ok(client):
    assert estimate(client, request(room("a" * 60, "salon"))).status_code == 200


def test_cl09_script_label_is_returned_literally_as_text(client):
    label = "<script>alert(1)</script>"
    r = estimate(client, request(room(label, "salon")))
    assert r.status_code == 200
    assert r.json()["rooms"][0]["label"] == label  # literal, sin escapar ni alterar
    assert r.headers["content-type"].startswith("application/json")  # nunca text/html
    assert r.headers["x-content-type-options"] == "nosniff"


def test_label_is_returned_stripped_and_with_unicode_intact(client):
    r = estimate(client, request(room("  Habitación ñ ✓  ", "salon")))
    assert r.json()["rooms"][0]["label"] == "Habitación ñ ✓"


# --- CL-10 .. CL-14 ----------------------------------------------------------------------------


def test_cl10_same_key_30_plus_30_is_422(client):
    r = estimate(client, request(room("Salón", "salon", item("silla", 30), item("silla", 30))))
    assert_error(r, 422, "VALIDATION_ERROR")


def test_cl10_same_key_merges_when_within_limit(client):
    r = estimate(client, request(room("Salón", "salon", item("silla", 20), item("silla", 30))))
    assert r.status_code == 200
    assert r.json()["rooms"][0]["furniture_volume_m3"] == "10.00"


@pytest.mark.parametrize("quantity", [1.5, "2", True, None, 0, -1, 51, [1], {"a": 1}])
def test_cl11_non_strict_or_out_of_range_quantity_is_422(client, quantity):
    r = estimate(client, request(room("Salón", "salon", item("silla", quantity))))
    assert_error(r, 422, "VALIDATION_ERROR")


@pytest.mark.parametrize(
    "value", ['"NaN"', '"Infinity"', '"-Infinity"', "NaN", "Infinity", "-Infinity"]
)
def test_cl12_nan_and_infinity_are_422(client, value):
    body = (
        '{"content_level": "normal", "rooms": [{"label": "A", "room_type": "salon", "items": '
        f'[{{"catalog_key": "otro", "quantity": 1, "estimated_volume_m3": {value}}}]}}]}}'
    )
    assert_error(raw(client, body), 422, "VALIDATION_ERROR")


@pytest.mark.parametrize("value", ['"abc"', "true", "[]", "{}", '"1,5"'])
def test_cl12_non_numeric_estimated_volume_is_422(client, value):
    body = (
        '{"content_level": "normal", "rooms": [{"label": "A", "room_type": "salon", "items": '
        f'[{{"catalog_key": "otro", "quantity": 1, "estimated_volume_m3": {value}}}]}}]}}'
    )
    assert_error(raw(client, body), 422, "VALIDATION_ERROR")


def test_cl12_huge_exponent_decimal_is_rejected_without_crashing(client):
    r = estimate(
        client, request(room("A", "salon", item("otro", 1, estimated_volume_m3="1E+999999")))
    )
    assert_error(r, 422, "VALIDATION_ERROR")


def test_cl13_extra_fields_are_422_at_every_level(client):
    base = request(room("A", "salon", item("silla")))
    for mutate in (
        lambda b: b.update({"price": 0}),
        lambda b: b["rooms"][0].update({"price": 0}),
        lambda b: b["rooms"][0]["items"][0].update({"price": 0}),
        lambda b: b["rooms"][0]["items"][0].update({"unit_volume": 0.001}),
    ):
        payload = json.loads(json.dumps(base))
        mutate(payload)
        assert_error(estimate(client, payload), 422, "VALIDATION_ERROR")


def test_cl14_minimalista_gives_fewer_boxes_and_same_furniture(client):
    normal = estimate(client, request(dormitorio())).json()
    minimal = estimate(client, request(dormitorio(), level="minimalista")).json()
    assert normal["rooms"][0]["boxes"]["grande"] == 5
    assert minimal["rooms"][0]["boxes"]["grande"] == 3
    assert minimal["furniture_volume_m3"] == normal["furniture_volume_m3"] == "3.80"
    assert sum(minimal["boxes_to_buy"].values()) < sum(normal["boxes_to_buy"].values())


# --- Enums y estructura (CA-23) ----------------------------------------------------------------


@pytest.mark.parametrize(
    "payload",
    [
        request(room("A", "garaje")),  # room_type inválido
        request(room("A", "salon"), level="extremo"),  # content_level inválido
        request(room("A", "SALON")),  # los enums distinguen mayúsculas
        {"rooms": [room("A", "salon")]},  # falta content_level
        {"content_level": "normal"},  # falta rooms
        request({"room_type": "salon", "items": []}),  # falta label
        request({"label": "A", "items": []}),  # falta room_type
        request({"label": "A", "room_type": "salon"}),  # falta items
        request(room("A", "salon", {"quantity": 1})),  # falta catalog_key
        request(room("A", "salon", {"catalog_key": "silla"})),  # falta quantity
        {"content_level": "normal", "rooms": "salon"},
        {"content_level": "normal", "rooms": {"label": "A"}},
        {"content_level": 3, "rooms": [room("A", "salon")]},
        request(room(5, "salon")),  # label no string
        request(room(None, "salon")),
        request(room("A", "salon", item(7))),  # catalog_key no string
        [],
        "texto",
        None,
    ],
)
def test_ca23_wrong_structure_or_enum_is_422_in_common_format(client, payload):
    assert_error(estimate(client, payload), 422, "VALIDATION_ERROR")


def test_ca23_malformed_json_is_422(client):
    assert_error(raw(client, "{no es json"), 422, "VALIDATION_ERROR")
    assert_error(raw(client, ""), 422, "VALIDATION_ERROR")


def test_ca23_non_json_content_type_is_422(client):
    body = json.dumps(request(dormitorio()))
    assert_error(raw(client, body, "text/plain"), 422, "VALIDATION_ERROR")


def test_ca23_get_is_405_in_common_format(client):
    assert_error(client.get(URL), 405, "METHOD_NOT_ALLOWED")


# --- CL-15: tamaño del cuerpo ------------------------------------------------------------------


def test_cl15_300kb_body_is_413_payload_too_large(client):
    body = json.dumps({"pad": "x" * (300 * KB)})
    assert_error(raw(client, body), 413, "PAYLOAD_TOO_LARGE")


def test_cl15_oversized_chunked_body_is_413(client):
    def chunks():
        for _ in range(40):
            yield b"x" * (8 * KB)

    r = client.post(URL, content=chunks(), headers={"content-type": "application/json"})
    assert_error(r, 413, "PAYLOAD_TOO_LARGE")


def test_cl15_413_does_not_use_the_image_error_code(client):
    r = raw(client, "x" * (300 * KB))
    assert r.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_cl15_limit_is_configurable():
    small = make_client(max_body_bytes_packing=100)
    assert_error(estimate(small, request(dormitorio())), 413, "PAYLOAD_TOO_LARGE")


def test_cl15_body_just_under_the_limit_is_processed():
    payload = request(dormitorio())
    size = len(json.dumps(payload).encode())
    assert estimate(make_client(max_body_bytes_packing=size + 100), payload).status_code == 200


# --- Rate limiting: 30/min por IP, configurable ------------------------------------------------


def test_rate_limit_31st_request_in_a_minute_is_429_with_retry_after(client):
    payload = request(room("A", "bano"))
    assert [estimate(client, payload).status_code for _ in range(30)] == [200] * 30
    r = estimate(client, payload)
    assert_error(r, 429, "RATE_LIMITED")
    assert 1 <= int(r.headers["retry-after"]) <= 60


def test_rate_limit_is_configurable():
    client = make_client(rate_limit_packing="2/minute")
    payload = request(room("A", "bano"))
    assert [estimate(client, payload).status_code for _ in range(3)] == [200, 200, 429]


def test_rate_limit_is_per_ip():
    app = make_app(rate_limit_packing="1/minute")
    a = TestClient(app, client=("10.0.0.1", 1))
    b = TestClient(app, client=("10.0.0.2", 1))
    payload = request(room("A", "bano"))
    assert estimate(a, payload).status_code == 200
    assert estimate(a, payload).status_code == 429
    assert estimate(b, payload).status_code == 200


def test_rate_limit_buckets_are_independent_per_endpoint():
    from tests.unit.application.fakes import FakeVisionAnalyzer

    from .conftest import jpeg_bytes, post

    client = make_client(
        FakeVisionAnalyzer(), rate_limit_packing="1/minute", rate_limit_analyze="1/minute"
    )
    payload = request(room("A", "bano"))
    assert estimate(client, payload).status_code == 200
    assert estimate(client, payload).status_code == 429  # packing agotado
    assert post(client, jpeg_bytes()).status_code == 200  # análisis intacto
    assert post(client, jpeg_bytes()).status_code == 429

    other = make_client(
        FakeVisionAnalyzer(), rate_limit_packing="1/minute", rate_limit_analyze="1/minute"
    )
    assert post(other, jpeg_bytes()).status_code == 200
    assert estimate(other, payload).status_code == 200  # el cupo de análisis no afecta a packing


def test_rate_limit_429_carries_security_headers(client):
    limited = make_client(rate_limit_packing="1/minute")
    estimate(limited, request(room("A", "bano")))
    assert_error(estimate(limited, request(room("A", "bano"))), 429, "RATE_LIMITED")


def test_rate_limit_does_not_apply_to_other_endpoints():
    client = make_client(rate_limit_packing="1/minute")
    assert all(client.get("/health").status_code == 200 for _ in range(5))


def test_invalid_packing_limits_fail_startup():
    with pytest.raises(ValueError):
        make_client(rate_limit_packing="muchas")
    with pytest.raises(ValueError):
        make_client(max_body_bytes_packing=0)


# --- CA-24: sin trazas ni nombres internos -----------------------------------------------------

FORBIDDEN = (
    "Traceback",
    'File "',
    "pydantic",
    "ValidationError",
    "UnknownCatalogKeyError",
    "InvalidEstimatedVolumeError",
    "DuplicateRoomLabelError",
    "InvalidInventoryError",
    "ApplicationError",
    "DomainError",
    "Exception",
    "extra_forbidden",
    "Field required",
    "input_value",
    "moveeasy.",
    '"detail"',
    '"loc"',
)


def error_cases():
    marker = "SECRETO-VISIBLE-XYZ"
    yield request()  # 422 rooms vacío
    yield request(room(marker, "garaje"))  # 422 enum, con dato del usuario
    yield request(room("A", "salon", item(marker)))  # 422 clave desconocida
    yield request(room(marker, "salon"), room(marker.lower(), "salon"))  # 422 duplicada
    yield request(room("A", "salon", item("otro", 1, estimated_volume_m3="9")))  # 422 volumen
    yield request(room("A", "salon", item("silla", 30), item("silla", 30)))  # 422 dominio
    yield request(room("A", "salon", item("silla", quantity=marker)))  # 422 tipo
    yield {"content_level": "normal", "rooms": [room("A", "salon")], marker: 1}  # 422 extra


def test_ca24_no_error_response_leaks_internals_or_user_input(client):
    for payload in error_cases():
        r = estimate(client, payload)
        assert r.status_code == 422, r.text
        assert set(r.json()) == {"error"}
        for forbidden in (*FORBIDDEN, "SECRETO-VISIBLE", "secreto-visible"):
            assert forbidden not in r.text, (forbidden, r.text)


def test_ca24_413_and_429_do_not_leak_internals():
    big = raw(make_client(), "x" * (300 * KB))
    limited = make_client(rate_limit_packing="1/minute")
    estimate(limited, request(room("A", "bano")))
    for r in (big, estimate(limited, request(room("A", "bano")))):
        assert r.status_code in (413, 429)
        for forbidden in FORBIDDEN:
            assert forbidden not in r.text


def test_ca24_unexpected_exception_is_a_generic_500():
    app = make_app()

    def boom():
        raise RuntimeError("secreto interno del servidor")

    app.dependency_overrides[get_estimate_packing] = boom
    r = estimate(TestClient(app, raise_server_exceptions=False), request(dormitorio()))
    assert_error(r, 500, "INTERNAL_ERROR")
    assert "secreto interno" not in r.text and "RuntimeError" not in r.text


def test_ca24_security_headers_on_every_outcome():
    client = make_client()
    for response in (
        estimate(client, request(dormitorio())),
        estimate(client, request()),
        raw(client, "x" * (300 * KB)),
    ):
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["referrer-policy"] == "no-referrer"


# --- R-04: las etiquetas son datos del usuario: no se registran --------------------------------


def test_r04_labels_never_appear_in_logs(caplog):
    label = "ETIQUETA-PERSONAL-123"
    app = make_app(log_level="DEBUG")
    logging.getLogger().addHandler(caplog.handler)  # create_app reconfigura el root logger
    caplog.set_level(logging.DEBUG)
    client = TestClient(app, raise_server_exceptions=False)

    estimate(client, request(room(label, "salon")))  # 200
    estimate(client, request(room(label, "salon"), room(label.lower(), "salon")))  # duplicada
    estimate(client, request(room(label, "salon", item("desconocida"))))  # clave desconocida
    estimate(client, request(room(label, "salon", item("otro", 1, estimated_volume_m3="9"))))
    estimate(client, request(room(label, "garaje")))  # enum inválido

    logged = "\n".join(r.getMessage() + " " + str(r.args) for r in caplog.records)
    assert "ETIQUETA-PERSONAL" not in logged
    assert "desconocida" not in logged


# --- Documentación -----------------------------------------------------------------------------


def test_openapi_documents_the_endpoint_with_forbidden_extra_fields(client):
    spec = client.get("/openapi.json").json()
    assert "post" in spec["paths"][URL]
    schemas = spec["components"]["schemas"]
    assert schemas["EstimatePackingRequest"]["additionalProperties"] is False
    assert schemas["RoomRequest"]["additionalProperties"] is False
    assert schemas["ItemRequest"]["additionalProperties"] is False
    assert {"413", "422", "429"} <= set(spec["paths"][URL]["post"]["responses"])


# --- El schema corta ANTES del caso de uso (R-03, R-05) ----------------------------------------


def test_schema_declares_the_list_limits(client):
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    rooms = schemas["EstimatePackingRequest"]["properties"]["rooms"]
    items = schemas["RoomRequest"]["properties"]["items"]
    assert (rooms["minItems"], rooms["maxItems"]) == (1, 30)
    assert items["maxItems"] == 100
    assert "minItems" not in items  # una habitación sin objetos es válida (CL-01)


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity", float("nan"), float("inf")])
def test_schema_rejects_non_finite_decimals_itself(value):
    from pydantic import ValidationError

    from moveeasy.interfaces.api.packing_schemas import ItemRequest

    with pytest.raises(ValidationError):
        ItemRequest(catalog_key="otro", quantity=1, estimated_volume_m3=value)


@pytest.mark.parametrize("quantity", [1.5, "2", True])
def test_schema_rejects_loose_integers_itself(quantity):
    from pydantic import ValidationError

    from moveeasy.interfaces.api.packing_schemas import ItemRequest

    with pytest.raises(ValidationError):
        ItemRequest(catalog_key="silla", quantity=quantity)


def test_schema_converts_strings_to_domain_enums():
    from moveeasy.domain.enums import ContentLevel, RoomType
    from moveeasy.interfaces.api.packing_schemas import EstimatePackingRequest

    request_model = EstimatePackingRequest.model_validate(
        {
            "content_level": "abundante",
            "rooms": [{"label": "A", "room_type": "cocina", "items": []}],
        }
    )
    command = request_model.to_command()
    assert command.content_level is ContentLevel.ABUNDANTE
    assert command.rooms[0].room_type is RoomType.COCINA
    assert isinstance(command.rooms, tuple) and isinstance(command.rooms[0].items, tuple)


# --- Spec 06 RN-19 / CA-13: mismo cálculo que el plan detallado --------------------------------


def despacho_con_libros():  # caso F de la comparativa de la spec 02 §15
    return room(
        "Despacho",
        "despacho",
        item("estanteria"),
        item("escritorio"),
        item("libro", 50),
    )


def test_estimate_boxes_the_new_boxable_objects_and_deducts_them_from_the_estimate(client):
    """50 libros reales (0,05 m³) se descuentan de los 0,36 m³ de libros que estima la spec 02:
    ni se cuentan dos veces ni se pierde contenido (caso F de la spec 02 §15)."""
    body = estimate(client, request(despacho_con_libros())).json()
    assert body["rooms"][0]["boxes"] == {"pequena": 12, "mediana": 1, "grande": 0}
    assert body["boxes_to_buy"] == {"pequena": 14, "mediana": 2, "grande": 0}
    assert body["rooms"][0]["content_volume_m3"] == "0.40"  # igual que sin inventariar los libros
    assert body["furniture_volume_m3"] == "1.40"  # los libros ya no cuentan además como mobiliario


def test_estimate_and_plan_share_the_same_calculation(client):
    """Mismas cifras que el plan detallado para el mismo inventario (CA-13)."""
    from decimal import Decimal

    from moveeasy.domain.enums import BoxSize, ContentLevel, ItemCategory, RoomType
    from moveeasy.domain.plan_calculator import PlanCalculator, PlanItem, PlanRoom
    from moveeasy.infrastructure.catalog import JsonCatalogRepository
    from moveeasy.infrastructure.packing_rules import JsonPackingRulesRepository

    catalog = JsonCatalogRepository().get_catalog()
    items = [("estanteria", 1), ("escritorio", 1), ("libro", 50)]
    plan_items = tuple(
        PlanItem(
            k,
            k,
            catalog.get(k).name,
            q,
            catalog.get(k).volume_m3,
            catalog.get(k).category,
            catalog.get(k).fragile,
            catalog.get(k).boxable,
            False,
            False,
            catalog.get(k).preferred_box,
        )  # fmt: skip
        for k, q in items
    )
    plan = PlanCalculator().calculate(
        [PlanRoom("r", "Despacho", RoomType.DESPACHO, plan_items)],
        ContentLevel.NORMAL,
        JsonPackingRulesRepository().get_rules(),
        catalog.version,
    )
    body = estimate(client, request(despacho_con_libros())).json()
    assert body["rooms"][0]["boxes"] == {s.value: plan.rooms[0].boxes_by_size[s] for s in BoxSize}
    assert body["boxes_to_buy"] == {s.value: plan.boxes_to_buy[s] for s in BoxSize}
    assert body["total_volume_m3"] == str(plan.total_volume.quantize(Decimal("0.01")))
    assert ItemCategory.LIBROS is not None


def test_estimate_with_spec_01_objects_is_unchanged_by_the_shared_calculation(client):
    body = estimate(client, request(cocina())).json()
    assert body["boxes_to_buy"] == {"pequena": 0, "mediana": 11, "grande": 0}  # ejemplo B de §5.6


def test_estimate_over_the_box_limit_is_a_resource_limit_error():
    client = make_client(max_plan_boxes=3)
    r = estimate(client, request(despacho_con_libros()))
    assert (r.status_code, r.json()["error"]["code"]) == (409, "RESOURCE_LIMIT_REACHED")
