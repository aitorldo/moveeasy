"""Spec 13 §4: objeto de valor `MoveProfile` y resolución con fuentes antiguas.

AC (§12): 1 = fecha, origen y destino se piden una sola vez y se pueden editar; 2 = elegir y quitar
un escenario y modo derivado; 4 = ningún importe cambia; 5 = los contratos antiguos siguen.
"""

from datetime import date
from itertools import product

import pytest

from moveeasy.domain.budget import BudgetInputs, Elevator, ScenarioId
from moveeasy.domain.exceptions import InvalidMoveProfileError, InvalidScenarioError
from moveeasy.domain.move_profile import (
    LegacySources,
    MoveProfile,
    Place,
    ProfileFields,
    apply_changes,
    apply_to_budget_inputs,
    resolve_profile,
)
from moveeasy.domain.planner import MovingMode, Tri

MADRID, BCN = "28079", "08019"
D1, D2 = date(2027, 1, 10), date(2027, 2, 1)


def budget(**kw: object) -> BudgetInputs:
    base = {"origin_municipality": MADRID, "destination_municipality": BCN}
    return BudgetInputs(**{**base, **kw})  # type: ignore[arg-type]


# --- AC-1: resolución §4.2 -------------------------------------------------------------------


def test_ac1_sin_nada_el_perfil_esta_vacio() -> None:
    assert resolve_profile(None, ProfileFields(), LegacySources()) == MoveProfile()


def test_ac1_gana_la_fecha_de_la_mudanza_sobre_la_del_planificador() -> None:
    p = resolve_profile(D1, ProfileFields(), LegacySources(planner_date=D2))
    assert p.move_date == D1


def test_ac1_sin_fecha_en_la_mudanza_se_usa_la_del_planificador() -> None:
    assert resolve_profile(None, ProfileFields(), LegacySources(planner_date=D2)).move_date == D2


@pytest.mark.parametrize("has_stored", [True, False])
@pytest.mark.parametrize("has_budget", [True, False])
def test_ac1_municipio_columnas_de_move_antes_que_presupuesto(
    has_stored: bool, has_budget: bool
) -> None:
    stored = ProfileFields(origin=Place(municipality="46250" if has_stored else None))
    legacy = LegacySources(budget=budget() if has_budget else None)
    expected = "46250" if has_stored else (MADRID if has_budget else None)
    assert resolve_profile(None, stored, legacy).origin.municipality == expected


def test_ac1_planta_cero_guardada_no_se_confunde_con_ausente() -> None:
    stored = ProfileFields(origin=Place(floor=0))
    legacy = LegacySources(budget=budget(origin_floor=5))
    assert resolve_profile(None, stored, legacy).origin.floor == 0


@pytest.mark.parametrize(
    ("stored", "budget_value", "planner", "expected"),
    [
        (Elevator.NO, Elevator.YES, Tri.YES, Elevator.NO),  # Move manda, incluso con `no`
        (Elevator.UNKNOWN, Elevator.YES, Tri.YES, Elevator.UNKNOWN),  # elección explícita
        (None, Elevator.YES, Tri.NO, Elevator.YES),  # presupuesto antes que planificador
        (None, Elevator.UNKNOWN, Tri.NO, Elevator.NO),  # `unknown` del presupuesto cede
        (None, None, Tri.YES, Elevator.YES),  # sin presupuesto, el del planificador
        (None, Elevator.UNKNOWN, Tri.UNKNOWN, Elevator.UNKNOWN),
        (None, None, None, None),
    ],
)
def test_ac1_ascensor_orden_de_resolucion(
    stored: Elevator | None, budget_value: Elevator | None, planner: Tri | None, expected: object
) -> None:
    legacy = LegacySources(
        budget=budget(origin_elevator=budget_value) if budget_value else None,
        planner_elevator_origin=planner,
    )
    profile = resolve_profile(None, ProfileFields(origin=Place(elevator=stored)), legacy)
    assert profile.origin.elevator == expected


@pytest.mark.parametrize(
    ("scenario", "explicit", "planner", "expected_mode", "expected_effective"),
    [
        (ScenarioId.DIY, MovingMode.COMPANY, MovingMode.MIXED, MovingMode.COMPANY, MovingMode.SELF),
        (ScenarioId.COMPANY_FULL, None, None, None, MovingMode.COMPANY),
        (ScenarioId.COMPANY_TRANSPORT, None, None, None, MovingMode.COMPANY),
        (None, MovingMode.SELF, MovingMode.COMPANY, MovingMode.SELF, MovingMode.SELF),
        (None, None, MovingMode.MIXED, MovingMode.MIXED, MovingMode.MIXED),
        (None, None, MovingMode.UNKNOWN, None, None),
        (None, None, None, None, None),
    ],
)
def test_ac2_modo_efectivo_escenario_luego_explicito_luego_planificador(
    scenario: ScenarioId | None,
    explicit: MovingMode | None,
    planner: MovingMode | None,
    expected_mode: MovingMode | None,
    expected_effective: MovingMode | None,
) -> None:
    stored = ProfileFields(chosen_scenario=scenario, moving_mode=explicit)
    profile = resolve_profile(None, stored, LegacySources(planner_mode=planner))
    assert profile.moving_mode == expected_mode
    assert profile.effective_moving_mode == expected_effective


@pytest.mark.parametrize("o, d", list(product([MADRID, BCN, None], repeat=2)))
def test_ac2_cambio_de_municipio_se_deriva_solo_si_hay_ambos(o: str | None, d: str | None) -> None:
    profile = MoveProfile(origin=Place(municipality=o), destination=Place(municipality=d))
    expected = None if o is None or d is None else o != d
    assert profile.municipality_changed is expected


# --- AC-1: cambios parciales ------------------------------------------------------------------


def test_ac1_cambio_parcial_solo_toca_lo_enviado() -> None:
    current = ProfileFields(origin=Place(MADRID, 3, Elevator.YES))
    updated = apply_changes(current, {"origin_floor": 7, "destination_municipality": BCN})
    assert updated.origin == Place(MADRID, 7, Elevator.YES)
    assert updated.destination == Place(municipality=BCN)


def test_ac1_null_borra_el_campo() -> None:
    current = ProfileFields(origin=Place(MADRID, 3, Elevator.YES), chosen_scenario=ScenarioId.DIY)
    updated = apply_changes(current, {"origin_floor": None, "chosen_scenario": None})
    assert updated.origin == Place(MADRID, None, Elevator.YES)
    assert updated.chosen_scenario is None


def test_ac2_elegir_escenario_por_su_identificador() -> None:
    assert apply_changes(ProfileFields(), {"chosen_scenario": "diy"}).chosen_scenario is (
        ScenarioId.DIY
    )


@pytest.mark.parametrize("value", ["premium", "", 3])
def test_ac2_escenario_no_valido(value: object) -> None:
    with pytest.raises(InvalidScenarioError):
        apply_changes(ProfileFields(), {"chosen_scenario": value})


@pytest.mark.parametrize(
    "changes",
    [
        {"origin_floor": 31},
        {"origin_floor": -1},
        {"origin_floor": True},
        {"destination_floor": "2"},
        {"origin_municipality": "2807"},
        {"destination_municipality": "abcde"},
        {"origin_elevator": "maybe"},
        {"moving_mode": "mixed"},  # `mixed` solo llega de un planificador antiguo
        {"moving_mode": "unknown"},
        {"owner_id": "x"},
    ],
)
def test_ac1_valores_no_validos_se_rechazan(changes: dict[str, object]) -> None:
    with pytest.raises(InvalidMoveProfileError):
        apply_changes(ProfileFields(), changes)


# --- AC-4 / AC-5: el presupuesto antiguo sigue igual ----------------------------------------


def test_ac4_perfil_vacio_no_cambia_las_entradas_del_presupuesto() -> None:
    inputs = budget(origin_floor=4, destination_elevator=Elevator.YES, diy_helpers=2)
    assert apply_to_budget_inputs(inputs, MoveProfile()) == inputs


def test_ac4_resolver_desde_presupuesto_y_volver_a_aplicar_es_identidad() -> None:
    inputs = budget(origin_floor=4, destination_floor=2, origin_elevator=Elevator.NO)
    profile = resolve_profile(None, ProfileFields(), LegacySources(budget=inputs))
    assert apply_to_budget_inputs(inputs, profile) == inputs


def test_ac1_el_perfil_sustituye_solo_los_datos_compartidos() -> None:
    inputs = budget(diy_helpers=2, distance_km_override=300, needs_disassembly_assembly=True)
    profile = MoveProfile(
        origin=Place("46250", 9, Elevator.NO), destination=Place(floor=1, elevator=Elevator.YES)
    )
    result = apply_to_budget_inputs(inputs, profile)
    assert (result.origin_municipality, result.origin_floor) == ("46250", 9)
    assert result.destination_municipality == BCN  # el perfil no lo tiene: se conserva
    assert (result.destination_floor, result.destination_elevator) == (1, Elevator.YES)
    assert (result.diy_helpers, result.distance_km_override) == (2, 300)
    assert result.needs_disassembly_assembly is True
