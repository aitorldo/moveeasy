"""Cálculo del presupuesto (spec 11 §5, Anexo C; AC-03 a AC-08, AC-11; casos límite 1 a 19)."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from moveeasy.domain.budget import (
    BudgetInputs,
    Elevator,
    PlanSummary,
    ScenarioId,
    _van_cost,
    cents,
    compute_budget,
    distance_band,
    estimate_road_km,
    floors_without_elevator,
    present,
    round_to,
    sum_of_lines,
)
from moveeasy.domain.budget_tariff import parse_tariff
from moveeasy.domain.exceptions import (
    EstimateNotSupportedError,
    InvalidBudgetInputsError,
    NoInventoryError,
)
from moveeasy.domain.geo import Municipality
from tests.unit.domain.budget_fakes import TODAY, flat_raw, flat_tariff, ranged_raw, ranged_tariff


def mun(code, name, lat, lon, province=None):
    return Municipality(code, name, (), province or code[:2], "P", "CA", lat, lon, 1000)


MAD = mun("28079", "Madrid", 40.4168, -3.7038)
GET = mun("28065", "Getafe", 40.3080, -3.7320)  # contiguo: ~15 km con el factor de carretera
ALC = mun("28005", "Alcalá", 40.4820, -3.3640)
BCN = mun("08019", "Barcelona", 41.3874, 2.1686)
SEV = mun("41091", "Sevilla", 37.3891, -5.9845)
PMI = mun("07040", "Palma", 39.5696, 2.6502)
LPA = mun("35016", "Las Palmas", 28.1235, -15.4363)
CEU = mun("51001", "Ceuta", 35.8894, -5.3213)

# Cantidades del plan de cajas (ficticias): cajas y materiales por código
QTY = {
    "caja_pequena": 10, "caja_mediana": 25, "caja_grande": 12, "papel_embalar": 8,
    "cinta_adhesiva": 4, "plastico_burbuja": 3, "film_estirable": 1, "manta_proteccion": 2,
    "cantonera": 4, "rotulador": 2, "etiqueta": 47,
}  # fmt: skip


def plan(volume="20", quantities=None, **over):
    q = dict(QTY if quantities is None else quantities)
    base = {
        "volume_m3": Decimal(volume), "quantities": q, "total_boxes": 47, "fragile_boxes": 6,
        "provisional_count": 0, "has_estimated_items": False,
    }  # fmt: skip
    return PlanSummary(**{**base, **over})


def annex_inputs(**over):
    base = {
        "origin_municipality": "28079", "destination_municipality": "08019",
        "origin_floor": 3, "origin_elevator": Elevator.NO, "destination_floor": 0,
        "destination_elevator": Elevator.YES, "needs_disassembly_assembly": True,
        "distance_km_override": 100,
    }  # fmt: skip
    return BudgetInputs(**{**base, **over})


def run(inputs=None, plan_=None, tariff=None, origin=MAD, dest=BCN, today=TODAY, max_age=180):
    return compute_budget(
        inputs or annex_inputs(),
        plan_ or plan(),
        tariff or flat_tariff(),
        origin,
        dest,
        today,
        max_age,
    )


def scenario(result, scenario_id):
    return next(s for s in result.scenarios if s.id == scenario_id)


# --- Anexo C (AC-04) ---


def test_ac04_annex_c_company_full_is_990_euros():
    a = scenario(run(), ScenarioId.COMPANY_FULL)
    assert a.available
    assert (a.total.min, a.total.typical, a.total.max) == (99000, 99000, 99000)
    lines = {line.key: line.typical for line in a.breakdown}
    assert lines == {"base": 50000, "packing": 24000, "assembly": 16000, "stairs": 9000}
    assert sum_of_lines(a, "typical") == 99000 and a.main_driver == "base"


def test_ac04_annex_c_company_transport_is_750_euros_plus_materials():
    b = scenario(run(), ScenarioId.COMPANY_TRANSPORT)
    # cajas 10×1 + 25×1,5 + 12×2 = 71,50; papel 8×2 = 16; cinta 4×2 = 8; burbuja 3×10 = 30
    materials = 7150 + 1600 + 800 + 3000
    lines = {line.key: line.typical for line in b.breakdown}
    assert lines["materials"] == materials == 12550
    assert b.total.typical == 75000 + materials == 87550


def test_annex_c_small_volume_is_governed_by_the_minimum_job():
    a = scenario(run(plan_=plan("5")), ScenarioId.COMPANY_FULL)
    base = next(line for line in a.breakdown if line.key == "base")
    assert base.typical == 30000  # max(300, 100 + 20×5) = 300 €


def test_case8_a_tiny_volume_still_uses_the_minimum_job_and_never_fails():
    assert run(plan_=plan("0.5")).scenarios[0].total.typical > 0


# --- materiales: categorías y precios ausentes (AC-04, caso 25) ---


def test_case25_company_full_includes_no_materials_line():
    a = scenario(run(), ScenarioId.COMPANY_FULL)
    assert "materials" not in {line.key for line in a.breakdown}


def test_case25_b_prices_only_packing_materials_and_c_both_categories():
    result = run()
    b = {
        line.key: line.typical for line in scenario(result, ScenarioId.COMPANY_TRANSPORT).breakdown
    }
    c = {line.key: line.typical for line in scenario(result, ScenarioId.DIY).breakdown}
    assert "furniture_protection" not in b
    assert (
        c["materials"] == 12550 and c["furniture_protection"] == 800 + 2400 + 400
    )  # film, mantas, cantoneras


def test_case25_codes_without_a_price_are_listed_and_stated_as_an_assumption():
    result = run()
    assert result.unpriced_materials == ("etiqueta", "rotulador")
    for sid in (ScenarioId.COMPANY_TRANSPORT, ScenarioId.DIY):
        texts = {a.key: a.text for a in scenario(result, sid).assumptions}
        assert (
            "etiqueta" in texts["unpriced_materials"] and "rotulador" in texts["unpriced_materials"]
        )
    assert "unpriced_materials" not in {
        a.key for a in scenario(result, ScenarioId.COMPANY_FULL).assumptions
    }


def test_a_priced_optional_material_stops_being_unpriced():
    raw = flat_raw()
    raw["params"]["materials"]["etiqueta"] = {
        **raw["params"]["materials"]["cantonera"],
        "category": "packing_materials",
    }
    result = run(tariff=parse_tariff(raw, TODAY))
    assert result.unpriced_materials == ("rotulador",)


def test_d10_the_quantities_come_from_the_plan_not_from_the_tariff():
    more = dict(QTY, cinta_adhesiva=40)
    b = scenario(run(plan_=plan(quantities=more)), ScenarioId.COMPANY_TRANSPORT)
    assert (
        next(line for line in b.breakdown if line.key == "materials").typical == 12550 - 800 + 8000
    )


# --- distancia y bandas (AC-03, casos 1 a 3 y 6) ---


@pytest.mark.parametrize(
    ("km", "band"),
    [(0, "local"), (15, "local"), (16, "b50"), (50, "b50"), (51, "b150"), (150, "b150"),
     (151, "b400"), (400, "b400"), (401, "b800"), (800, "b800"), (801, "b_over"), (3000, "b_over")],
)  # fmt: skip
def test_case3_band_limits(km, band):
    assert distance_band(flat_tariff(), km, same_municipality=False) == band


def test_case1_same_municipality_is_local_with_zero_km():
    result = run(
        annex_inputs(
            origin_municipality="28079", destination_municipality="28079", distance_km_override=None
        ),
        dest=MAD,
    )
    assert (result.context.distance.km_used, result.context.distance.band) == (0, "local")
    assert result.context.distance.source == "estimated"


def test_case1_diy_in_local_uses_the_default_km_per_trip_not_zero():
    result = run(annex_inputs(distance_km_override=None), dest=MAD)
    fuel = next(b for b in scenario(result, ScenarioId.DIY).breakdown if b.key == "fuel")
    assert fuel.typical > 0  # 15 km por trayecto, no 0


def test_case2_contiguous_municipalities_are_local_when_the_estimate_is_within_local_max():
    km = estimate_road_km(MAD, GET, Decimal("1.25"))
    assert km <= 15 and distance_band(flat_tariff(), km, False) == "local"


def test_ac03_estimate_is_straight_line_times_road_factor_in_whole_km():
    km = estimate_road_km(MAD, BCN, Decimal("1.25"))
    assert km == 631  # 505 km en línea recta × 1,25, medio hacia arriba
    assert estimate_road_km(MAD, MAD, Decimal("1.25")) == 0


def test_ac03_override_replaces_the_estimate_and_says_so():
    result = run(annex_inputs(distance_km_override=250))
    assert (result.context.distance.km_used, result.context.distance.source) == (250, "override")
    assert result.context.distance.band == "b400" and "DISTANCE_ESTIMATED" not in result.warnings


def test_ac03_without_override_the_distance_is_estimated_and_flagged():
    result = run(annex_inputs(distance_km_override=None))
    assert result.context.distance.source == "estimated" and "DISTANCE_ESTIMATED" in result.warnings


@pytest.mark.parametrize("override", [0, 3001, -5, 1.5, True, "10"])
def test_case6_invalid_override_is_a_validation_error(override):
    with pytest.raises(InvalidBudgetInputsError):
        annex_inputs(distance_km_override=override)


@pytest.mark.parametrize("override", [1, 3000])
def test_case6_valid_override_limits(override):
    assert annex_inputs(distance_km_override=override).distance_km_override == override


# --- mudanzas no soportadas (AC-06, caso 4) ---


@pytest.mark.parametrize(
    ("origin", "destination"), [(MAD, PMI), (PMI, MAD), (LPA, BCN), (MAD, CEU)]
)
def test_ac06_islands_ceuta_and_melilla_are_not_estimated(origin, destination):
    with pytest.raises(EstimateNotSupportedError) as error:
        run(annex_inputs(distance_km_override=None), origin=origin, dest=destination)
    assert error.value.reason == "OUTSIDE_PENINSULA"


def test_case4_a_move_inside_the_same_island_municipality_is_estimated_as_local():
    result = run(annex_inputs(distance_km_override=None), origin=PMI, dest=PMI)
    assert result.context.distance.band == "local" and result.scenarios[0].available


# --- inventario (AC-07, caso 7) ---


@pytest.mark.parametrize("bad", [plan("0"), plan("-1")])
def test_ac07_no_inventory_is_a_controlled_error(bad):
    with pytest.raises(NoInventoryError):
        run(plan_=bad)


# --- ascensor y plantas (casos 9 y 10) ---


@pytest.mark.parametrize(
    ("floor", "elevator", "expected"),
    [(0, Elevator.NO, "0"), (1, Elevator.NO, "1"), (30, Elevator.NO, "30"), (30, Elevator.YES, "0"),
     (0, Elevator.UNKNOWN, "0")],
)  # fmt: skip
def test_case9_one_end_floors_without_a_lift(floor, elevator, expected):
    inputs = BudgetInputs(
        "28079",
        "08019",
        origin_floor=floor,
        origin_elevator=elevator,
        destination_elevator=Elevator.YES,
    )
    assert all(
        floors_without_elevator(inputs, s) == Decimal(expected) for s in ("min", "typical", "max")
    )


def test_case9_unknown_lift_minimum_assumes_a_lift_maximum_none_typical_the_average():
    one = BudgetInputs(
        "28079",
        "08019",
        origin_floor=3,
        origin_elevator=Elevator.UNKNOWN,
        destination_elevator=Elevator.YES,
    )
    assert [floors_without_elevator(one, s) for s in ("min", "typical", "max")] == [
        0,
        Decimal("1.5"),
        3,
    ]
    both = BudgetInputs(
        "28079",
        "08019",
        origin_floor=3,
        destination_floor=5,
        origin_elevator=Elevator.UNKNOWN,
        destination_elevator=Elevator.UNKNOWN,
    )
    assert [floors_without_elevator(both, s) for s in ("min", "typical", "max")] == [
        0,
        Decimal(4),
        8,
    ]


def test_case10_a_lift_with_a_high_floor_has_no_stairs_surcharge():
    a = scenario(
        run(annex_inputs(origin_floor=30, origin_elevator=Elevator.YES)), ScenarioId.COMPANY_FULL
    )
    assert "stairs" not in {line.key for line in a.breakdown} and a.total.typical == 90000


def test_unknown_lift_widens_the_company_range_and_warns():
    a = scenario(
        run(annex_inputs(origin_elevator=Elevator.UNKNOWN), tariff=ranged_tariff()),
        ScenarioId.COMPANY_FULL,
    )
    stairs = next(line for line in a.breakdown if line.key == "stairs")
    assert stairs.min == 0 < stairs.typical < stairs.max
    assert "ELEVATOR_UNKNOWN" in run(annex_inputs(origin_elevator=Elevator.UNKNOWN)).warnings


def test_elevator_unknown_does_not_warn_on_the_ground_floor():
    result = run(
        annex_inputs(
            origin_floor=0, origin_elevator=Elevator.UNKNOWN, destination_elevator=Elevator.YES
        )
    )
    assert "ELEVATOR_UNKNOWN" not in result.warnings


# --- montaje (caso 11) ---


def test_case11_assembly_applies_to_a_and_b_and_not_to_c():
    off = run(annex_inputs(needs_disassembly_assembly=False))
    on = run()
    for sid in (ScenarioId.COMPANY_FULL, ScenarioId.COMPANY_TRANSPORT):
        assert scenario(on, sid).total.typical - scenario(off, sid).total.typical == 16000
    assert scenario(on, ScenarioId.DIY).total == scenario(off, ScenarioId.DIY).total


# --- escenario C: ayudantes, furgonetas y series (casos 12 y 13, AC-05) ---


def test_case12_helpers_speed_up_the_handling_and_paid_ones_have_a_minimum_of_hours():
    free0 = scenario(run(annex_inputs(diy_helpers=0)), ScenarioId.DIY)
    free6 = scenario(run(annex_inputs(diy_helpers=6)), ScenarioId.DIY)
    assert free6.total.typical <= free0.total.typical
    paid = scenario(
        run(
            annex_inputs(diy_helpers=2, diy_helpers_paid=True, distance_km_override=10),
            plan_=plan("1"),
        ),
        ScenarioId.DIY,
    )
    helpers = next(line for line in paid.breakdown if line.key == "helpers")
    assert (
        helpers.typical == 2 * 4 * 1200
    )  # 2 ayudantes × helper_min_hours (4) × 12 €/h: horas reales < 4


def test_case12_unpaid_helpers_cost_nothing():
    c = scenario(run(annex_inputs(diy_helpers=3, diy_helpers_paid=False)), ScenarioId.DIY)
    assert "helpers" not in {line.key for line in c.breakdown}


def test_case12_helper_limits():
    for bad in (-1, 7, True, 1.5):
        with pytest.raises(InvalidBudgetInputsError):
            BudgetInputs("28079", "08019", diy_helpers=bad)
    BudgetInputs("28079", "08019", diy_helpers=0)
    BudgetInputs("28079", "08019", diy_helpers=6)


def test_case13_a_small_van_with_two_loads_can_cost_more_than_a_large_one_with_one():
    raw = flat_raw()
    small, _medium, large = raw["params"]["diy"]["vans"]
    small.update(capacity_m3=Decimal(16))  # 20 m³ / (16 × 0,75) -> 2 cargas, 8 días
    large.update(capacity_m3=Decimal(28))  # 20 m³ / (28 × 0,75) -> 1 carga, 7 días
    for van, rate in ((small, 60), (large, 70)):
        van["daily_rate"].update(min=rate, typical=rate, max=rate)
    raw["params"]["diy"]["vans"] = [small, large]
    c = scenario(
        run(annex_inputs(distance_km_override=100), tariff=parse_tariff(raw, TODAY)), ScenarioId.DIY
    )
    assert "van_large" in next(a.text for a in c.assumptions if a.key == "van")
    # las 2 cargas de la pequeña añaden km y combustible: 8 × 60 + 60 = 540 > 7 × 70 + 30 = 520
    parts = {line.key: line.typical for line in c.breakdown}
    assert parts["van"] == 7 * 7000 and parts["fuel"] == 3000


def test_case13_ties_choose_the_smaller_capacity():
    raw = flat_raw()
    vans = raw["params"]["diy"]["vans"]
    for van in vans:  # tres furgonetas idénticas salvo la capacidad
        van.update(
            daily_rate=dict(vans[0]["daily_rate"]),
            extra_km=dict(vans[0]["extra_km"]),
            km_included_per_day=100,
        )
    for van, capacity in zip(vans, (30, 40, 50), strict=True):
        van["capacity_m3"] = Decimal(capacity)
    result = run(tariff=parse_tariff(raw, TODAY))
    assert "van_small" in next(
        a.text for a in scenario(result, ScenarioId.DIY).assumptions if a.key == "van"
    )


def test_the_c_breakdown_is_the_typical_column_only_and_sums_to_the_typical_total():
    c = scenario(run(tariff=ranged_tariff()), ScenarioId.DIY)
    assert all(line.min is None and line.max is None for line in c.breakdown)
    assert sum(line.typical for line in c.breakdown) == c.total.typical
    assert "van_may_vary" in {a.key for a in c.assumptions}


def test_ac05_c_totals_are_ordered_and_each_series_is_the_minimum_over_vans():
    c = scenario(run(tariff=ranged_tariff()), ScenarioId.DIY)
    assert c.total.min <= c.total.typical <= c.total.max


def test_case27_when_the_best_van_changes_with_volume_every_series_stays_monotonic():
    totals = []
    switches = set()
    for tenth in range(10, 1500, 7):
        result = run(
            annex_inputs(distance_km_override=60),
            plan_=plan(str(Decimal(tenth) / 10)),
            tariff=ranged_tariff(),
        )
        c = scenario(result, ScenarioId.DIY)
        if c.available:
            totals.append((c.total.min, c.total.typical, c.total.max))
            switches.add(next(a.text for a in c.assumptions if a.key == "van"))
    assert len(switches) >= 2  # la furgoneta óptima sí cambia en el barrido
    for series in range(3):
        values = [t[series] for t in totals]
        assert values == sorted(values)


def test_a_huge_volume_makes_c_not_reasonable_without_raising():
    result = run(plan_=plan("500"))
    c = scenario(result, ScenarioId.DIY)
    assert (c.available, c.reason, c.total) == (False, "DIY_NOT_REASONABLE", None)
    assert (
        scenario(result, ScenarioId.COMPANY_FULL).available
        and scenario(result, ScenarioId.COMPANY_TRANSPORT).available
    )


def test_many_trips_warning_above_three_loads():
    assert "MANY_TRIPS" in run(plan_=plan("60")).warnings
    assert "MANY_TRIPS" not in run(plan_=plan("5")).warnings


# --- refinamiento del alquiler (v1.2) ---


def test_van_cost_is_the_literal_formula_when_extra_km_is_cheap():
    van = flat_tariff().diy.vans[0]  # 50 €/día, 100 km incluidos, 0,20 €/km
    assert _van_cost(van, 1, 150, "typical") == Decimal(60)  # 50 + 50 km × 0,20


def test_van_cost_rents_more_days_when_that_is_cheaper_than_extra_km_and_is_monotonic():
    raw = flat_raw()
    raw["params"]["diy"]["vans"][0]["extra_km"].update(
        min=Decimal("0.8"), typical=Decimal("0.8"), max=Decimal("0.8")
    )
    van = parse_tariff(raw, TODAY).diy.vans[0]  # 100 km incluidos × 0,80 = 80 > 50 €/día
    assert _van_cost(van, 1, 190, "typical") == Decimal(100)  # 2 días (100) < 50 + 90×0,80 = 122
    costs = [
        _van_cost(van, days, km, "typical") for days in (1, 2, 3) for km in (50, 120, 190, 260)
    ]
    assert _van_cost(van, 2, 190, "typical") >= _van_cost(van, 1, 190, "typical")
    assert all(c > 0 for c in costs)


# --- zona de precio y actualidad (casos 18 y 19) ---


def test_case19_a_province_without_multiplier_uses_the_default_and_warns():
    result = run(annex_inputs(), origin=SEV, dest=BCN, tariff=ranged_tariff())
    assert result.context.price_zone == "41" and "ZONE_DEFAULT_APPLIED" in result.warnings


def test_a_province_with_multiplier_applies_it_and_does_not_warn():
    plain = scenario(run(tariff=ranged_tariff(), origin=SEV, dest=BCN), ScenarioId.COMPANY_FULL)
    madrid = scenario(run(tariff=ranged_tariff()), ScenarioId.COMPANY_FULL)
    assert madrid.total.typical > plain.total.typical
    assert "ZONE_DEFAULT_APPLIED" not in run(tariff=ranged_tariff()).warnings


def test_case18_a_stale_tariff_is_flagged_with_a_fake_clock():
    oldest = ranged_tariff().oldest_used()
    fresh = run(tariff=ranged_tariff(), today=oldest + timedelta(days=180))
    stale = run(tariff=ranged_tariff(), today=oldest + timedelta(days=181))
    assert fresh.stale is False and "TARIFF_STALE" not in fresh.warnings
    assert stale.stale is True and "TARIFF_STALE" in stale.warnings


def test_ac10_the_result_carries_version_and_collection_dates():
    result = run(tariff=ranged_tariff())
    assert (result.tariff_version, result.collected_from, result.collected_to) == (
        1,
        date(2026, 9, 1),
        date(2026, 9, 20),
    )


def test_a_synthetic_tariff_is_flagged_in_the_result():
    assert "TARIFF_SYNTHETIC" in run().warnings


def test_low_inventory_confidence_comes_from_the_plan_flags():
    assert "LOW_INVENTORY_CONFIDENCE" not in run().warnings
    assert "LOW_INVENTORY_CONFIDENCE" in run(plan_=plan(provisional_count=2)).warnings
    assert "LOW_INVENTORY_CONFIDENCE" in run(plan_=plan(has_estimated_items=True)).warnings


# --- incertidumbre de volumen (D6) ---


def test_d6_volume_uncertainty_widens_the_range():
    result = run(tariff=ranged_tariff())
    volume = result.context.volume_m3
    assert (volume.min, volume.typical, volume.max) == (Decimal(18), Decimal(20), Decimal(22))
    a = scenario(result, ScenarioId.COMPANY_FULL)
    assert a.total.min < a.total.typical < a.total.max


# --- redondeo y céntimos (AC-08, caso 16) ---


def test_ac08_cents_rounds_half_up_without_float_errors():
    assert cents(Decimal("0.1") + Decimal("0.2")) == 30
    assert cents(Decimal("1.005")) == 101 and cents(Decimal("2.675")) == 268
    assert cents(Decimal("0.004")) == 0


@pytest.mark.parametrize(
    ("value", "step", "expected"),
    [
        (98999, 1000, 99000),
        (99499, 1000, 99000),
        (99500, 1000, 100000),
        (0, 1000, 0),
        (149, 100, 100),
        (150, 100, 200),
    ],
)
def test_case16_round_to_the_nearest_step_half_up(value, step, expected):
    assert round_to(value, step) == expected


def test_case16_presentation_rounds_totals_to_10_euros_and_lines_to_1_euro():
    shown = present(run(tariff=ranged_tariff(), plan_=plan("21.37")))
    for s in shown.scenarios:
        assert s.total.min % 1000 == s.total.typical % 1000 == s.total.max % 1000 == 0
        assert all(line.typical % 100 == 0 for line in s.breakdown)


def test_case16_rounding_note_when_rounded_lines_do_not_add_up_to_the_rounded_total():
    exact = run(tariff=ranged_tariff(), plan_=plan("21.37"))
    shown = present(exact)
    for s in shown.scenarios:
        assert s.rounding_note == (sum(line.typical for line in s.breakdown) != s.total.typical)
    assert present(run()).scenarios[0].rounding_note is False  # Anexo C: cifras redondas


def test_case16_presentation_keeps_unavailable_scenarios_untouched():
    shown = present(run(plan_=plan("500")))
    assert shown.scenarios[2].available is False


# --- determinismo (caso 15) y entradas (caso 5) ---


def test_case15_same_input_same_result():
    assert run(tariff=ranged_tariff()) == run(tariff=ranged_tariff())


def test_ac11_the_tariff_used_here_is_the_fictitious_one():
    assert all("FICTICIO" in s.note for s in ranged_tariff().sources.values())


@pytest.mark.parametrize(
    "kwargs",
    [{"origin_floor": -1}, {"origin_floor": 31}, {"destination_floor": 31}, {"origin_floor": 1.5},
     {"origin_floor": True}, {"origin_elevator": "yes"}, {"needs_disassembly_assembly": 1}],
)  # fmt: skip
def test_inputs_are_validated(kwargs):
    with pytest.raises(InvalidBudgetInputsError):
        BudgetInputs("28079", "08019", **kwargs)


def test_inputs_floor_limits_are_inclusive():
    BudgetInputs("28079", "08019", origin_floor=0, destination_floor=30)


# --- propiedades (AC-05, caso 14) ---

ELEVATORS = st.sampled_from(list(Elevator))
volumes = st.decimals(min_value="0.5", max_value="60", places=1)
property_settings = settings(
    max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow]
)


def inputs_strategy():
    return st.builds(
        BudgetInputs,
        origin_municipality=st.just("28079"),
        destination_municipality=st.just("08019"),
        origin_floor=st.integers(0, 30),
        destination_floor=st.integers(0, 30),
        origin_elevator=ELEVATORS,
        destination_elevator=ELEVATORS,
        distance_km_override=st.integers(1, 3000),
        needs_disassembly_assembly=st.booleans(),
        diy_helpers=st.integers(0, 6),
        diy_helpers_paid=st.booleans(),
    )


def totals(result):
    return {
        s.id: (s.total.min, s.total.typical, s.total.max) for s in result.scenarios if s.available
    }


@given(inputs_strategy(), volumes)
@property_settings
def test_ac05_ranges_are_ordered_per_line_in_a_and_b_and_in_every_total(inputs, volume):
    result = run(inputs, plan(str(volume)), ranged_tariff())
    for s in result.scenarios:
        if not s.available:
            continue
        assert s.total.min <= s.total.typical <= s.total.max
        if s.id is not ScenarioId.DIY:
            assert all(line.min <= line.typical <= line.max for line in s.breakdown)
            assert all(
                sum_of_lines(s, series) == getattr(s.total, series)
                for series in ("min", "typical", "max")
            )
        else:
            assert sum(line.typical for line in s.breakdown) == s.total.typical


@given(inputs_strategy(), volumes, volumes)
@property_settings
def test_ac05_more_volume_never_lowers_the_price(inputs, v1, v2):
    low, high = sorted((v1, v2))
    a, b = (
        totals(run(inputs, plan(str(low)), ranged_tariff())),
        totals(run(inputs, plan(str(high)), ranged_tariff())),
    )
    for sid, value in a.items():
        if sid in b:
            assert all(x <= y for x, y in zip(value, b[sid], strict=True)), sid


@given(inputs_strategy(), volumes, st.integers(1, 3000), st.integers(1, 3000))
@property_settings
def test_ac05_more_distance_never_lowers_the_price(inputs, volume, k1, k2):
    low, high = sorted((k1, k2))
    from dataclasses import replace

    a = totals(run(replace(inputs, distance_km_override=low), plan(str(volume)), ranged_tariff()))
    b = totals(run(replace(inputs, distance_km_override=high), plan(str(volume)), ranged_tariff()))
    for sid, value in a.items():
        if sid in b:
            assert all(x <= y for x, y in zip(value, b[sid], strict=True)), sid


@given(inputs_strategy(), volumes, st.integers(0, 29))
@property_settings
def test_ac05_more_floors_without_a_lift_never_lowers_the_price(inputs, volume, floor):
    from dataclasses import replace

    base = replace(inputs, origin_floor=floor, origin_elevator=Elevator.NO)
    more = replace(inputs, origin_floor=floor + 1, origin_elevator=Elevator.NO)
    a, b = (
        totals(run(base, plan(str(volume)), ranged_tariff())),
        totals(run(more, plan(str(volume)), ranged_tariff())),
    )
    for sid, value in a.items():
        if sid in b:
            assert all(x <= y for x, y in zip(value, b[sid], strict=True)), sid


@given(inputs_strategy(), volumes)
@property_settings
def test_case15_determinism(inputs, volume):
    assert run(inputs, plan(str(volume)), ranged_tariff()) == run(
        inputs, plan(str(volume)), ranged_tariff()
    )


def expensive_km_tariff():
    """Km extra caros (100 km incluidos × 0,90 € > 50 € de alquiler): la fórmula literal bajaría el
    coste al subir de días; el refinamiento v1.2 lo evita."""
    raw = ranged_raw()
    for van in raw["params"]["diy"]["vans"]:
        for series in ("min", "typical", "max"):
            van["extra_km"][series] = Decimal("0.9")
    return parse_tariff(raw, TODAY)


@given(inputs_strategy(), volumes, volumes)
@property_settings
def test_ac05_c_is_monotonic_with_volume_even_when_extra_km_are_expensive(inputs, v1, v2):
    low, high = sorted((v1, v2))
    tariff = expensive_km_tariff()
    a, b = totals(run(inputs, plan(str(low)), tariff)), totals(run(inputs, plan(str(high)), tariff))
    if ScenarioId.DIY in a and ScenarioId.DIY in b:
        assert all(x <= y for x, y in zip(a[ScenarioId.DIY], b[ScenarioId.DIY], strict=True))


@given(inputs_strategy(), volumes, st.integers(1, 3000), st.integers(1, 3000))
@property_settings
def test_ac05_c_is_monotonic_with_distance_even_when_extra_km_are_expensive(inputs, volume, k1, k2):
    from dataclasses import replace

    low, high = sorted((k1, k2))
    tariff = expensive_km_tariff()
    a = totals(run(replace(inputs, distance_km_override=low), plan(str(volume)), tariff))
    b = totals(run(replace(inputs, distance_km_override=high), plan(str(volume)), tariff))
    if ScenarioId.DIY in a and ScenarioId.DIY in b:
        assert all(x <= y for x, y in zip(a[ScenarioId.DIY], b[ScenarioId.DIY], strict=True))


def test_regression_van_cost_does_not_drop_when_a_second_day_covers_almost_all_the_km():
    """Contraejemplo hallado por los tests de propiedades: 402 km con 200 km incluidos por día.
    Con 1 día: 90 + 202 × 0,90 = 271,80 €; con 2 días: 180 + 2 × 0,90 = 181,80 € (¡más barato!);
    con 3 días: 270 €. El coste del primer día debe ser el del mejor caso (181,80 €)."""
    van = expensive_km_tariff().diy.vans[2]  # van_large: 200 km incluidos
    assert (van.km_included_per_day, van.daily_rate.price.typical) == (200, 90)
    assert _van_cost(van, 1, 402, "typical") == Decimal("181.8")
    assert _van_cost(van, 2, 402, "typical") == Decimal("181.8")
    assert _van_cost(van, 3, 402, "typical") == Decimal("270")


def test_a_move_with_only_furniture_and_no_boxes_still_has_a_budget():
    """Sin cajas pero con volumen (solo mobiliario) hay que cotizar la carga: no es NO_INVENTORY."""
    result = run(plan_=plan("12", quantities={}, total_boxes=0))
    assert result.scenarios[0].available and result.scenarios[0].total.typical > 0
