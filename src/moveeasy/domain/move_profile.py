"""Spec 13: datos compartidos de la mudanza (`MoveProfile`). Dominio puro: sin framework ni IO.

`MoveProfile` es un OBJETO DE VALOR, no una tabla: la fecha vive en `Move.move_date` y el resto de
campos en columnas opcionales de `moves` (`ProfileFields`). El perfil «resuelto» se obtiene con
`resolve_profile` (§4.2): primero lo guardado en la mudanza y, si falta un campo, las fuentes
antiguas (entradas del presupuesto y planificador). Los tipos reutilizan los del presupuesto
(`Elevator`, `ScenarioId`, plantas 0-30) y del planificador (`MovingMode`).
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Any

from moveeasy.domain.budget import MAX_FLOOR, BudgetInputs, Elevator, ScenarioId
from moveeasy.domain.exceptions import InvalidMoveProfileError, InvalidScenarioError
from moveeasy.domain.planner import MovingMode, Tri

_INE = re.compile(r"^[0-9]{5}$")

# Modo de mudanza que implica cada escenario elegido (D5)
SCENARIO_MODE: dict[ScenarioId, MovingMode] = {
    ScenarioId.COMPANY_FULL: MovingMode.COMPANY,
    ScenarioId.COMPANY_TRANSPORT: MovingMode.COMPANY,
    ScenarioId.DIY: MovingMode.SELF,
}
# Solo estos dos se pueden indicar de forma explícita; `mixed` solo llega de un planificador antiguo
EXPLICIT_MODES = frozenset({MovingMode.COMPANY, MovingMode.SELF})


@dataclass(frozen=True)
class Place:
    municipality: str | None = None  # código INE de 5 dígitos
    floor: int | None = None
    elevator: Elevator | None = None

    def __post_init__(self) -> None:
        if self.municipality is not None and (
            not isinstance(self.municipality, str) or not _INE.fullmatch(self.municipality)
        ):
            raise InvalidMoveProfileError("municipality: código INE de 5 dígitos")
        if self.floor is not None and (
            isinstance(self.floor, bool)
            or not isinstance(self.floor, int)
            or not 0 <= self.floor <= MAX_FLOOR
        ):
            raise InvalidMoveProfileError(f"floor: entero entre 0 y {MAX_FLOOR}")
        if self.elevator is not None and not isinstance(self.elevator, Elevator):
            raise InvalidMoveProfileError("elevator: yes, no o unknown")


@dataclass(frozen=True)
class ProfileFields:
    """Lo que guardan las columnas nuevas de `moves` (todo opcional; la fecha va en `Move`)."""

    origin: Place = Place()
    destination: Place = Place()
    chosen_scenario: ScenarioId | None = None
    moving_mode: MovingMode | None = None  # solo company o self

    def __post_init__(self) -> None:
        if self.chosen_scenario is not None and not isinstance(self.chosen_scenario, ScenarioId):
            raise InvalidScenarioError("escenario no válido")
        if self.moving_mode is not None and self.moving_mode not in EXPLICIT_MODES:
            raise InvalidMoveProfileError("moving_mode: company o self")


@dataclass(frozen=True)
class MoveProfile:
    """Perfil (resuelto o guardado) de una mudanza. Los derivados no se guardan."""

    move_date: date | None = None
    origin: Place = Place()
    destination: Place = Place()
    chosen_scenario: ScenarioId | None = None
    moving_mode: MovingMode | None = None  # resuelto: puede ser `mixed` si viene de un planificador
    updated_at: datetime | None = None  # el de `Move`; no cuenta como dato

    @property
    def effective_moving_mode(self) -> MovingMode | None:
        """Modo del escenario elegido; si no hay, el indicado de forma explícita (D5)."""
        if self.chosen_scenario is not None:
            return SCENARIO_MODE[self.chosen_scenario]
        return self.moving_mode

    @property
    def municipality_changed(self) -> bool | None:
        """Origen distinto de destino; `None` si falta alguno de los dos municipios (D4)."""
        if self.origin.municipality is None or self.destination.municipality is None:
            return None
        return self.origin.municipality != self.destination.municipality


# Campos que admite un cambio parcial (PATCH). La clave es el nombre de la columna.
PLACE_KEYS = ("municipality", "floor", "elevator")
PATCH_KEYS = frozenset(
    {"move_date", "chosen_scenario", "moving_mode"}
    | {f"{side}_{key}" for side in ("origin", "destination") for key in PLACE_KEYS}
)


def parse_scenario(value: object) -> ScenarioId | None:
    if value is None or isinstance(value, ScenarioId):
        return value
    try:
        return ScenarioId(value)  # type: ignore[arg-type]
    except ValueError:
        raise InvalidScenarioError("escenario no válido") from None


def _parse_enum(enum: type[Any], name: str, value: object) -> Any:
    if value is None or isinstance(value, enum):
        return value
    try:
        return enum(value)
    except ValueError:
        raise InvalidMoveProfileError(f"{name}: valor no válido") from None


def apply_changes(current: ProfileFields, changes: Mapping[str, Any]) -> ProfileFields:
    """Aplica un cambio parcial: solo las claves presentes se tocan y `None` borra el campo.
    `InvalidMoveProfileError` / `InvalidScenarioError` si algún valor no vale. La fecha no pasa
    por aquí (vive en `Move.move_date`)."""
    if set(changes) - PATCH_KEYS:
        raise InvalidMoveProfileError("campo desconocido")
    places: dict[str, Place] = {}
    for side in ("origin", "destination"):
        place: Place = getattr(current, side)
        for key in PLACE_KEYS:
            name = f"{side}_{key}"
            if name in changes:
                value = changes[name]
                if key == "elevator":
                    value = _parse_enum(Elevator, name, value)
                place = replace(place, **{key: value})
        places[side] = place
    scenario = (
        parse_scenario(changes["chosen_scenario"])
        if "chosen_scenario" in changes
        else current.chosen_scenario
    )
    mode = (
        _parse_enum(MovingMode, "moving_mode", changes["moving_mode"])
        if "moving_mode" in changes
        else current.moving_mode
    )
    return ProfileFields(places["origin"], places["destination"], scenario, mode)


# --- Resolución con fuentes antiguas (§4.2) ----------------------------------------------------


@dataclass(frozen=True)
class LegacySources:
    """Lo que guardan los módulos antiguos, solo de lectura. Todo opcional."""

    budget: BudgetInputs | None = None
    planner_date: date | None = None
    planner_mode: MovingMode | None = None
    planner_elevator_origin: Tri | None = None
    planner_elevator_destination: Tri | None = None


def _first_elevator(*candidates: Elevator | None) -> Elevator | None:
    """Primer valor decidido; `unknown` solo cuenta si ninguna fuente sabe más."""
    known = [c for c in candidates if c is not None]
    for value in known:
        if value is not Elevator.UNKNOWN:
            return value
    return known[0] if known else None


def _place(stored: Place, budget: tuple[str, int, Elevator] | None, planner: Tri | None) -> Place:
    planner_elevator = None if planner is None else Elevator(planner.value)
    return Place(
        municipality=stored.municipality or (budget[0] if budget else None),
        floor=stored.floor if stored.floor is not None else (budget[1] if budget else None),
        elevator=stored.elevator
        if stored.elevator is not None
        else _first_elevator(budget[2] if budget else None, planner_elevator),
    )


def resolve_profile(
    move_date: date | None, stored: ProfileFields, legacy: LegacySources
) -> MoveProfile:
    """Valor efectivo de cada campo: el primero que exista (§4.2). Si `Move.move_date` y la fecha
    del planificador difieren, gana la de la mudanza."""
    b = legacy.budget
    origin_budget = (b.origin_municipality, b.origin_floor, b.origin_elevator) if b else None
    destination_budget = (
        (b.destination_municipality, b.destination_floor, b.destination_elevator) if b else None
    )
    planner_mode = (
        legacy.planner_mode if legacy.planner_mode not in (None, MovingMode.UNKNOWN) else None
    )
    return MoveProfile(
        move_date=move_date if move_date is not None else legacy.planner_date,
        origin=_place(stored.origin, origin_budget, legacy.planner_elevator_origin),
        destination=_place(
            stored.destination, destination_budget, legacy.planner_elevator_destination
        ),
        chosen_scenario=stored.chosen_scenario,
        moving_mode=stored.moving_mode if stored.moving_mode is not None else planner_mode,
    )


def apply_to_budget_inputs(inputs: BudgetInputs, profile: MoveProfile) -> BudgetInputs:
    """Entradas del presupuesto con los datos compartidos del perfil resuelto. Lo que el perfil no
    tiene se queda como estaba; ayudantes, distancia y montaje no se tocan."""
    o, d = profile.origin, profile.destination
    return replace(
        inputs,
        origin_municipality=o.municipality or inputs.origin_municipality,
        destination_municipality=d.municipality or inputs.destination_municipality,
        origin_floor=o.floor if o.floor is not None else inputs.origin_floor,
        destination_floor=d.floor if d.floor is not None else inputs.destination_floor,
        origin_elevator=o.elevator or inputs.origin_elevator,
        destination_elevator=d.elevator or inputs.destination_elevator,
    )
