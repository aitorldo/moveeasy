"""Catálogo de municipios, buscador y haversine (spec 11 §8; AC-02, AC-03; casos 5, 20 y 21)."""

import copy

import pytest

from moveeasy.domain.exceptions import (
    InvalidMunicipalityCatalogError,
    InvalidSearchQueryError,
    UnknownMunicipalityError,
)
from moveeasy.domain.geo import (
    Municipality,
    MunicipalityIndex,
    haversine_km,
    normalize,
    validate_municipality_catalog,
)


def entry(code="28001", name="Villa Uno", variants=(), pop=1000, **over):
    base = {
        "ine_code": code, "name": name, "name_variants": list(variants),
        "province_code": code[:2], "province_name": "Madrid",
        "autonomous_community": "Comunidad de Madrid", "lat": 40.4, "lon": -3.7, "population": pop,
    }  # fmt: skip
    return {**base, **over}


def catalog(*entries, **over):
    base = {
        "catalog_version": 1,
        "synthetic": True,
        "source": "prueba",
        "attribution": "atribución",
        "municipalities": list(entries),
    }
    return {**base, **over}


def index(*entries) -> MunicipalityIndex:
    return MunicipalityIndex(validate_municipality_catalog(catalog(*entries)).municipalities)


# --- validación (caso 21, AC-09) -----------------------------------------------------------------


def test_a_valid_catalog_parses():
    data = validate_municipality_catalog(catalog(entry(), entry("08001", "Villa Dos")))
    assert [m.ine_code for m in data.municipalities] == ["28001", "08001"] and data.synthetic


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda c: c["municipalities"].append(entry()), "duplicado"),
        (lambda c: c["municipalities"][0].update(ine_code="2800"), "5 dígitos"),
        (lambda c: c["municipalities"][0].update(ine_code="2800a"), "5 dígitos"),
        (lambda c: c["municipalities"][0].update(province_code="29"), "province_code"),
        (
            lambda c: c["municipalities"][0].update(ine_code="99001", province_code="99"),
            "province_code",
        ),
        (lambda c: c["municipalities"][0].update(lat=60.0), "lat"),
        (lambda c: c["municipalities"][0].update(lon=40.0), "lon"),
        (lambda c: c["municipalities"][0].update(lat=float("nan")), "lat"),
        (lambda c: c["municipalities"][0].update(lat="40.4"), "lat"),
        (lambda c: c["municipalities"][0].update(name="  "), "name"),
        (lambda c: c["municipalities"][0].update(name="a\nb"), "control"),
        (lambda c: c["municipalities"][0].update(population=-1), "population"),
        (lambda c: c["municipalities"][0].update(population=True), "population"),
        (lambda c: c["municipalities"][0].update(name_variants=["x"] * 6), "name_variants"),
        (lambda c: c["municipalities"][0].pop("lat"), "campos exactos"),
        (lambda c: c["municipalities"][0].update(extra=1), "campos exactos"),
        (lambda c: c.update(municipalities=[]), "no vacía"),
        (lambda c: c.update(catalog_version=0), "catalog_version"),
        (lambda c: c.update(synthetic="si"), "synthetic"),
        (lambda c: c.pop("source"), "solo"),
        (lambda c: c.pop("attribution"), "solo"),
    ],
)
def test_an_invalid_catalog_fails_naming_the_field(mutate, message):  # caso 21
    raw = copy.deepcopy(catalog(entry()))
    mutate(raw)
    with pytest.raises(InvalidMunicipalityCatalogError, match=message):
        validate_municipality_catalog(raw)


def test_the_canary_islands_and_ceuta_are_inside_the_bounds():
    ok = catalog(
        entry("35001", "Las Palmas", lat=28.1, lon=-15.4),
        entry("38001", "Tenerife", lat=28.4, lon=-16.3),
        entry("51001", "Ceuta", lat=35.9, lon=-5.3),
        entry("07001", "Palma", lat=39.6, lon=2.6),
    )
    assert len(validate_municipality_catalog(ok).municipalities) == 4


# --- normalización y búsqueda (caso 20, AC-02) ----------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("Ávila", "avila"), ("  SAN  Sebastián ", "san sebastian"), ("A-Coruña", "a coruna"),
     ("L'Hospitalet", "l hospitalet"), ("Peñíscola", "peniscola"), ("ÑANDÚ", "nandu")],
)  # fmt: skip
def test_normalize_removes_diacritics_case_and_punctuation(raw, expected):
    assert normalize(raw) == expected


SAMPLE = [
    entry("15001", "A Coruña", ["La Coruña"], pop=245000, province_code="15"),
    entry("15002", "Coristanco", pop=6000, province_code="15"),
    entry("28002", "Alcalá de Henares", pop=195000),
    entry("28003", "Alcobendas", pop=117000),
    entry("28004", "Alcorcón", pop=170000),
    entry("05001", "Ávila", pop=57000, province_code="05"),
    entry("03001", "Alicante/Alacant", ["Alacant"], pop=337000, province_code="03"),
]


def codes(found: list[Municipality]) -> list[str]:
    return [m.ine_code for m in found]


def test_ac02_search_ignores_accents_and_case():
    idx = index(*SAMPLE)
    assert codes(idx.search("AVILA", 5)) == ["05001"]
    assert codes(idx.search("ávila", 5)) == ["05001"]
    assert codes(idx.search("alcala", 5)) == ["28002"]


def test_ac02_cooficial_names_are_searchable():
    idx = index(*SAMPLE)
    assert "15001" in codes(idx.search("la coruña", 5))
    assert "15001" in codes(idx.search("A Coruña", 5))
    assert "03001" in codes(idx.search("alacant", 5))


def test_ac02_order_is_prefix_first_then_population_then_alphabetical():
    idx = index(*SAMPLE)
    # «alc»: tres por prefijo, por población descendente; «Alicante/Alacant» no empieza por «alc»
    assert codes(idx.search("alc", 10)) == ["28002", "28004", "28003"]
    # «cor»: «Coristanco» por prefijo; «A Coruña» y «La Coruña» por palabra (después)
    assert codes(idx.search("cor", 10)) == ["15002", "15001"]


def test_search_is_stable_for_ties():
    idx = index(entry("28010", "Villa B", pop=10), entry("28011", "Villa A", pop=10))
    assert codes(idx.search("villa", 5)) == ["28011", "28010"]  # población igual: alfabético
    assert codes(idx.search("villa", 5)) == codes(idx.search("villa", 5))


def test_search_respects_the_limit():
    idx = index(*SAMPLE)
    assert len(idx.search("al", 2)) == 2


@pytest.mark.parametrize("query", ["", "a", " a ", "a" * 61, "..", " - ", "x" * 201])
def test_search_rejects_queries_outside_2_to_60_chars_after_normalizing(query):
    with pytest.raises(InvalidSearchQueryError):
        index(*SAMPLE).search(query, 5)


def test_search_accepts_exactly_2_and_60_chars():
    idx = index(*SAMPLE)
    assert idx.search("al", 5)
    assert idx.search("a" * 60, 5) == []


@pytest.mark.parametrize("limit", [0, 11, -1, True, "5", 2.5])
def test_search_rejects_limits_outside_1_to_10(limit):
    with pytest.raises(InvalidSearchQueryError):
        index(*SAMPLE).search("alc", limit)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "query", ["'; DROP TABLE x;--", "<script>alert(1)</script>", "alc\x00", "%00", "\\"]
)
def test_hostile_queries_are_inert(query):
    idx = index(*SAMPLE)
    try:
        assert idx.search(query, 5) == []
    except InvalidSearchQueryError:
        pass


def test_get_returns_the_municipality_or_fails():
    idx = index(*SAMPLE)
    assert idx.get("05001").name == "Ávila"
    for bad in ("", "5001", "0500a", "99999", None):
        with pytest.raises(UnknownMunicipalityError):
            idx.get(bad)  # type: ignore[arg-type]


# --- haversine (caso AC-03) ----------------------------------------------------------------------

MADRID = (40.4168, -3.7038)
BARCELONA = (41.3874, 2.1686)
SEVILLA = (37.3891, -5.9845)
LAS_PALMAS = (28.1235, -15.4363)


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [(MADRID, BARCELONA, 505), (MADRID, SEVILLA, 391), (MADRID, LAS_PALMAS, 1738)],
)
def test_haversine_known_city_pairs_within_3_km(a, b, expected):
    assert haversine_km(*a, *b) == pytest.approx(expected, abs=3)


def test_haversine_is_zero_symmetric_and_non_negative():
    assert haversine_km(*MADRID, *MADRID) == 0
    assert haversine_km(*MADRID, *BARCELONA) == pytest.approx(haversine_km(*BARCELONA, *MADRID))
    assert haversine_km(0, 0, 0, 180) == pytest.approx(20015.1, abs=1)  # media circunferencia


def test_hostile_but_short_queries_are_valid_and_return_nothing():
    assert index(*SAMPLE).search("!!", 5) == []


# --- lista desplegable sin texto (browse) ---------------------------------------------------------


def test_browse_lists_the_most_populated_first_then_alphabetical():
    idx = index(
        entry("28010", "Villa B", pop=10),
        entry("28011", "Villa A", pop=10),
        entry("08001", "Mayor", pop=500),
    )
    assert codes(idx.browse(10)) == ["08001", "28011", "28010"]
    assert codes(idx.browse(2)) == ["08001", "28011"]


@pytest.mark.parametrize("limit", [0, 51, -1, True, "5", 2.5])
def test_browse_rejects_limits_outside_1_to_50(limit):
    with pytest.raises(InvalidSearchQueryError):
        index(*SAMPLE).browse(limit)  # type: ignore[arg-type]


def test_browse_accepts_up_to_50_entries():
    many = [entry(f"28{n:03d}", f"Villa {n}", pop=n) for n in range(1, 61)]
    assert len(index(*many).browse(50)) == 50
