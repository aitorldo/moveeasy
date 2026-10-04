"""Spec 06 §7 (CA-9, CA-12): GET /api/v1/catalog."""

import pytest

from moveeasy.infrastructure.catalog import DEFAULT_CATALOG_PATH, JsonCatalogRepository

from .conftest import make_client

URL = "/api/v1/catalog"


@pytest.fixture(scope="module")
def reference():
    return JsonCatalogRepository(DEFAULT_CATALOG_PATH).get_catalog()


@pytest.fixture
def client():
    return make_client()


def test_requires_authentication():  # CA-9: sin token, 401 (spec 03 RN-7)
    response = make_client(authenticated=False).get(URL)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_returns_entries_semver_and_content_hash(client, reference):
    response = client.get(URL)
    assert response.status_code == 200
    body = response.json()
    assert body["catalog_version"] == reference.version == "2.0.0"
    assert body["content_hash"] == reference.content_hash
    assert len(body["items"]) == 71
    assert body["items"][0]["key"] == "sofa_3_plazas"


def test_item_shape_exposes_fragile_as_fragile_default_and_volume_as_string(client):
    items = {i["key"]: i for i in client.get(URL).json()["items"]}
    estanteria = items["libros_estanteria"]
    assert estanteria == {
        "key": "libros_estanteria",
        "name": "Libros en estantería",
        "category": "libros",
        "unit": "libro",
        "volume_m3": "0.001",
        "fragile_default": False,
        "boxable": True,
        "preferred_box": "pequena",
        "aliases": estanteria["aliases"],
        "bulk": True,
        "container": "estantería",
        "fill_levels": {"bajo": 40, "medio": 90, "alto": 140},
    }
    assert items["cuadro_pequeno"]["fragile_default"] is True
    assert items["sofa_3_plazas"]["fill_levels"] is None
    assert "fragile" not in items["sofa_3_plazas"]


def test_search_ignores_case_and_accents_and_matches_aliases(client):
    by_name = client.get(URL, params={"q": "ESTANTERIA"}).json()["items"]
    assert "libros_estanteria" in {i["key"] for i in by_name}
    by_alias = client.get(URL, params={"q": "tostadora"}).json()["items"]
    assert [i["key"] for i in by_alias] == ["tostadora"]
    assert client.get(URL, params={"q": "jacuzzi"}).json()["items"] == []


def test_search_keeps_the_whole_catalog_version_and_hash(client, reference):
    body = client.get(URL, params={"q": "silla"}).json()
    assert body["content_hash"] == reference.content_hash
    assert 0 < len(body["items"]) < 71


@pytest.mark.parametrize("q", ["x" * 81])
def test_query_longer_than_80_chars_is_rejected(client, q):
    response = client.get(URL, params={"q": q})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_query_is_treated_as_text(client):
    response = client.get(URL, params={"q": "<script>alert(1)</script>"})
    assert response.status_code == 200 and response.json()["items"] == []


def test_etag_cache_headers_and_conditional_request(client, reference):
    first = client.get(URL)
    etag = first.headers["etag"]
    assert etag.startswith('"') and reference.content_hash[:16] in etag
    assert first.headers["cache-control"] == "private, no-cache"
    again = client.get(URL, headers={"If-None-Match": etag})
    assert again.status_code == 304 and again.content == b""
    assert again.headers["etag"] == etag
    assert client.get(URL, headers={"If-None-Match": 'W/"otro", ' + etag}).status_code == 304
    assert client.get(URL, headers={"If-None-Match": "*"}).status_code == 304
    assert client.get(URL, headers={"If-None-Match": '"distinto"'}).status_code == 200


def test_etag_differs_per_query(client):
    full = client.get(URL).headers["etag"]
    filtered = client.get(URL, params={"q": "silla"}).headers["etag"]
    assert full != filtered
    # el ETag de la consulta filtrada no vale para el catálogo completo
    assert client.get(URL, headers={"If-None-Match": filtered}).status_code == 200


def test_security_headers_are_present_on_304(client):
    etag = client.get(URL).headers["etag"]
    response = client.get(URL, headers={"If-None-Match": etag})
    assert response.headers["x-content-type-options"] == "nosniff"
