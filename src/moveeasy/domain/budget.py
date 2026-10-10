"""Presupuesto orientativo de mudanza (spec 11 §5): cálculo determinista en dominio puro.

Sin LLM, sin red, sin librerías geográficas. Todo importe se calcula en CÉNTIMOS enteros (D13):
cada partida se redondea a céntimo (medio hacia arriba) y se suma como entero. Las tarifas son
datos del tarifario (`domain/budget_tariff.py`): aquí no hay ningún precio.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from enum import StrEnum
from uuid import UUID

from moveeasy.domain.budget_tariff import PriceRange, Tariff, Van
from moveeasy.domain.exceptions import (
    EstimateNotSupportedError,
    InvalidBudgetInputsError,
    NoInventoryError,
)
from moveeasy.domain.geo import Municipality, haversine_km

SERIES = ("min", "typical", "max")
UNSUPPORTED_PROVINCES = frozenset({"07", "35", "38", "51", "52"})  # D7
MAX_FLOOR, MIN_KM, MAX_KM, MAX_HELPERS = 30, 1, 3000, 6
DISCLAIMER = (
    "Estimación orientativa y no vinculante. Los importes incluyen IVA y se basan en datos "
    "recogidos en una fecha concreta; los precios reales dependen de cada empresa, de la "
    "temporada y de las condiciones de acceso. Pide siempre presupuestos reales."
)
LABELS = {
    "base": "Transporte y mano de obra",
    "packing": "Embalaje y materiales",
    "assembly": "Desmontaje y montaje de muebles",
    "stairs": "Plantas sin ascensor",
    "materials": "Materiales de embalaje",
    "furniture_protection": "Protección de muebles",
    "van": "Alquiler de furgoneta",
    "fuel": "Combustible",
    "helpers": "Ayudantes de pago",
}


class Elevator(StrEnum):
    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class ScenarioId(StrEnum):
    COMPANY_FULL = "company_full"
    COMPANY_TRANSPORT = "company_transport"
    DIY = "diy"


# --- entradas ---


def _bounded(name: str, value: object, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise InvalidBudgetInputsError(f"{name}: entero entre {low} y {high}")
    return value


@dataclass(frozen=True)
class BudgetInputs:
    origin_municipality: str
    destination_municipality: str
    origin_floor: int = 0
    destination_floor: int = 0
    origin_elevator: Elevator = Elevator.UNKNOWN
    destination_elevator: Elevator = Elevator.UNKNOWN
    distance_km_override: int | None = None
    needs_disassembly_assembly: bool = False
    diy_helpers: int = 0
    diy_helpers_paid: bool = False

    def __post_init__(self) -> None:
        _bounded("origin_floor", self.origin_floor, 0, MAX_FLOOR)
        _bounded("destination_floor", self.destination_floor, 0, MAX_FLOOR)
        _bounded("diy_helpers", self.diy_helpers, 0, MAX_HELPERS)
        if self.distance_km_override is not None:
            _bounded("distance_km_override", self.distance_km_override, MIN_KM, MAX_KM)
        for name in ("needs_disassembly_assembly", "diy_helpers_paid"):
            if not isinstance(getattr(self, name), bool):
                raise InvalidBudgetInputsError(f"{name}: booleano")
        for name in ("origin_elevator", "destination_elevator"):
            if not isinstance(getattr(self, name), Elevator):
                raise InvalidBudgetInputsError(f"{name}: yes, no o unknown")


@dataclass(frozen=True)
class StoredBudgetInputs:
    """Entradas guardadas por mudanza (D3). El resultado NO se guarda: se calcula bajo demanda."""

    move_id: UUID
    owner_id: UUID
    inputs: BudgetInputs
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class PlanSummary:
    """Lo que el presupuesto lee del plan de cajas (spec 02/06). Nada se recalcula aquí."""

    volume_m3: Decimal
    quantities: Mapping[str, int]  # cajas (caja_pequena...) y materiales del plan por código
    total_boxes: int
    fragile_boxes: int
    provisional_count: int
    has_estimated_items: bool


# --- salida ---


@dataclass(frozen=True)
class Range3:
    min: int
    typical: int
    max: int


@dataclass(frozen=True)
class BreakdownLine:
    key: str
    label: str
    typical: int
    min: int | None = None  # None en C: el desglose de C es solo la columna típica
    max: int | None = None


@dataclass(frozen=True)
class Assumption:
    key: str
    text: str


@dataclass(frozen=True)
class ScenarioResult:
    id: ScenarioId
    available: bool
    reason: str | None
    total: Range3 | None
    breakdown: tuple[BreakdownLine, ...]
    assumptions: tuple[Assumption, ...]
    main_driver: str | None
    rounding_note: bool = False


@dataclass(frozen=True)
class DistanceInfo:
    km_used: int
    source: str  # estimated | override
    band: str


@dataclass(frozen=True)
class VolumeRange:
    min: Decimal
    typical: Decimal
    max: Decimal


@dataclass(frozen=True)
class BudgetContext:
    volume_m3: VolumeRange
    quantities: Mapping[str, int]
    fragile_boxes: int
    distance: DistanceInfo
    price_zone: str


@dataclass(frozen=True)
class BudgetResult:
    tariff_version: int
    collected_from: date
    collected_to: date
    stale: bool
    context: BudgetContext
    scenarios: tuple[ScenarioResult, ...]
    warnings: tuple[str, ...]
    unpriced_materials: tuple[str, ...]
    disclaimer: str
    geo_attribution: str = ""  # origen de los municipios; lo pone el caso de uso desde el catálogo


# --- aritmética en céntimos ---


def cents(amount_eur: Decimal) -> int:
    """Euros (Decimal) -> céntimos enteros, medio hacia arriba."""
    return int((amount_eur * 100).to_integral_value(rounding=ROUND_HALF_UP))


def _ceil(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def round_to(value_cents: int, step_cents: int) -> int:
    """Múltiplo más cercano (medio hacia arriba) para mostrar: totales a 10 €, partidas al euro."""
    return ((value_cents + step_cents // 2) // step_cents) * step_cents


# --- distancia ---


def estimate_road_km(origin: Municipality, destination: Municipality, road_factor: Decimal) -> int:
    """Línea recta entre centroides × factor de carretera, en km enteros. Mismo municipio: 0."""
    if origin.ine_code == destination.ine_code:
        return 0
    straight = haversine_km(origin.lat, origin.lon, destination.lat, destination.lon)
    return int((Decimal(str(straight)) * road_factor).to_integral_value(rounding=ROUND_HALF_UP))


def distance_band(tariff: Tariff, km: int, same_municipality: bool) -> str:
    """Banda del tarifario. `local` si es el mismo municipio o `km ≤ local_max_km`."""
    if same_municipality or km <= tariff.local_max_km:
        return tariff.bands[0].id
    for band in tariff.bands:
        if band.max_km is None or km <= band.max_km:
            return band.id
    return tariff.bands[-1].id  # inalcanzable: la última banda no tiene tope


def check_supported(origin: Municipality, destination: Municipality) -> None:
    """D7: islas, Ceuta y Melilla no se estiman, salvo el mismo municipio."""
    if origin.ine_code == destination.ine_code:
        return
    if {origin.province_code, destination.province_code} & UNSUPPORTED_PROVINCES:
        raise EstimateNotSupportedError("OUTSIDE_PENINSULA")


# --- series (min / typical / max) ---


def volume_range(volume: Decimal, uncertainty_pct: Decimal) -> VolumeRange:
    u = uncertainty_pct / 100
    return VolumeRange(min=volume * (1 - u), typical=volume, max=volume * (1 + u))


def _vol(volumes: VolumeRange, series: str) -> Decimal:
    return {"min": volumes.min, "typical": volumes.typical, "max": volumes.max}[series]


def floors_without_elevator(inputs: BudgetInputs, series: str) -> Decimal:
    """5.5: solo cuenta la planta de un extremo sin ascensor. `unknown`: el mínimo supone ascensor,
    el máximo no y el típico usa la media de ambos recargos."""
    total = Decimal(0)
    for floor, elevator in (
        (inputs.origin_floor, inputs.origin_elevator),
        (inputs.destination_floor, inputs.destination_elevator),
    ):
        if floor < 1 or elevator is Elevator.YES:
            continue
        if elevator is Elevator.NO:
            total += floor
        elif series == "max":
            total += floor
        elif series == "typical":
            total += Decimal(floor) / 2
    return total


def plan_materials(
    plan: PlanSummary, tariff: Tariff, category: str, series: str
) -> tuple[int, tuple[str, ...]]:
    """5.7: Σ cantidad_del_plan × precio para los códigos CON precio de esa categoría.
    Devuelve (céntimos, códigos del plan con cantidad > 0 y sin precio en el tarifario)."""
    total, unpriced = 0, []
    for code, quantity in sorted(plan.quantities.items()):
        if quantity <= 0:
            continue
        priced = tariff.materials.get(code)
        if priced is None:
            unpriced.append(code)
        elif priced.category == category:
            total += cents(Decimal(quantity) * priced.price.series(series))
    return total, tuple(unpriced)


def unpriced_codes(plan: PlanSummary, tariff: Tariff) -> tuple[str, ...]:
    return tuple(
        c for c, q in sorted(plan.quantities.items()) if q > 0 and c not in tariff.materials
    )


def _p(price: PriceRange, series: str) -> Decimal:
    return price.series(series)


# --- escenarios A y B ---


@dataclass(frozen=True)
class _Company:
    base: int
    packing: int
    assembly: int
    stairs: int


def _company_series(
    inputs: BudgetInputs,
    tariff: Tariff,
    band: str,
    volumes: VolumeRange,
    zone: PriceRange,
    series: str,
) -> _Company:
    v = _vol(volumes, series)
    prices = tariff.company.per_band[band]
    z = _p(zone, series)
    base = max(
        cents(_p(prices.min_job.price, series)),
        cents(_p(prices.fixed.price, series) + _p(prices.per_m3.price, series) * v),
    )
    packing = cents(_p(tariff.company.packing_per_m3.price, series) * v)
    assembly = (
        cents(_p(tariff.company.assembly_per_m3.price, series) * v)
        if inputs.needs_disassembly_assembly
        else 0
    )
    stairs = cents(
        floors_without_elevator(inputs, series)
        * _p(tariff.company.stairs_per_floor_per_m3.price, series)
        * v
    )
    # La zona multiplica cada partida de transporte (no las plantas): partidas y total coherentes
    return _Company(
        base=cents(Decimal(base) / 100 * z),
        packing=cents(Decimal(packing) / 100 * z),
        assembly=cents(Decimal(assembly) / 100 * z),
        stairs=stairs,
    )


def _main_driver(lines: Sequence[BreakdownLine]) -> str | None:
    """La partida que más pesa en el total típico (empate: la primera)."""
    return max(lines, key=lambda line: line.typical).key if lines else None


def _line(key: str, values: Mapping[str, int]) -> BreakdownLine:
    return BreakdownLine(key, LABELS[key], values["typical"], values["min"], values["max"])


def company_full(
    inputs: BudgetInputs, tariff: Tariff, band: str, volumes: VolumeRange, zone: PriceRange
) -> ScenarioResult:
    """A: empresa con embalaje y materiales incluidos (en `packing_per_m3`)."""
    parts = {s: _company_series(inputs, tariff, band, volumes, zone, s) for s in SERIES}
    lines = [
        _line("base", {s: parts[s].base for s in SERIES}),
        _line("packing", {s: parts[s].packing for s in SERIES}),
    ]
    if inputs.needs_disassembly_assembly:
        lines.append(_line("assembly", {s: parts[s].assembly for s in SERIES}))
    if any(parts[s].stairs for s in SERIES):
        lines.append(_line("stairs", {s: parts[s].stairs for s in SERIES}))
    totals = {s: sum(line_value(line, s) for line in lines) for s in SERIES}
    assumptions = [
        Assumption(
            "materials_included", "Los materiales de embalaje están incluidos en el precio."
        ),
        Assumption("insurance", "No incluye seguro adicional de la mercancía."),
    ]
    return ScenarioResult(
        ScenarioId.COMPANY_FULL, True, None, Range3(**totals), tuple(lines), tuple(assumptions),
        _main_driver(lines),
    )  # fmt: skip


def company_transport(
    inputs: BudgetInputs,
    plan: PlanSummary,
    tariff: Tariff,
    band: str,
    volumes: VolumeRange,
    zone: PriceRange,
) -> ScenarioResult:
    """B: empresa solo carga, transporte y descarga; el usuario aporta los materiales."""
    parts = {s: _company_series(inputs, tariff, band, volumes, zone, s) for s in SERIES}
    materials = {s: plan_materials(plan, tariff, "packing_materials", s)[0] for s in SERIES}
    lines = [_line("base", {s: parts[s].base for s in SERIES})]
    if inputs.needs_disassembly_assembly:
        lines.append(_line("assembly", {s: parts[s].assembly for s in SERIES}))
    if any(parts[s].stairs for s in SERIES):
        lines.append(_line("stairs", {s: parts[s].stairs for s in SERIES}))
    if any(materials.values()):
        lines.append(_line("materials", materials))
    totals = {s: sum(line_value(line, s) for line in lines) for s in SERIES}
    assumptions = [
        Assumption(
            "furniture_protection",
            "La empresa aporta la protección de los muebles (film, mantas y cantoneras).",
        ),
        Assumption(
            "materials_by_user",
            "Compras tú los materiales de embalaje (cajas, papel, cinta y burbuja).",
        ),
    ]  # fmt: skip
    return ScenarioResult(
        ScenarioId.COMPANY_TRANSPORT, True, None, Range3(**totals), tuple(lines),
        tuple(assumptions), _main_driver(lines),
    )  # fmt: skip


def line_value(line: BreakdownLine, series: str) -> int:
    value = {"min": line.min, "typical": line.typical, "max": line.max}[series]
    return line.typical if value is None else value


# --- escenario C ---


@dataclass(frozen=True)
class _DiyCost:
    van: int
    fuel: int
    helpers: int
    materials: int
    protection: int
    loads: int

    @property
    def total(self) -> int:
        return self.van + self.fuel + self.helpers + self.materials + self.protection


def _loads(van: Van, volume: Decimal, fill: Decimal) -> int:
    return max(1, _ceil(volume / (van.capacity_m3 * fill)))


def _van_cost(van: Van, days: int, km_total: int, series: str) -> Decimal:
    """5.6 paso 5: `días × tarifa + km_extra × precio_km_extra`, con `km_extra = max(0, km_total −
    días × km_incluidos)`. Refinamiento v1.2: si alquilar más días sale más barato que pagar los km
    extra, se alquilan (el coste nunca supera al de la fórmula literal y deja de bajar al subir el
    volumen o la distancia)."""
    rate, per_km = _p(van.daily_rate.price, series), _p(van.extra_km.price, series)

    def cost(rented_days: int) -> Decimal:
        extra = max(0, km_total - rented_days * van.km_included_per_day)
        return Decimal(rented_days) * rate + Decimal(extra) * per_km

    options = [cost(days)]
    if van.km_included_per_day > 0:
        # El coste es convexo por tramos en los días: el mínimo está en `days` o junto al punto en
        # que los km incluidos cubren el trayecto (techo y suelo de km_total / km_incluidos)
        covering = km_total // van.km_included_per_day
        options += [cost(d) for d in (covering, covering + 1) if d >= days]
    return min(options)


def _diy_series(
    van: Van,
    inputs: BudgetInputs,
    plan: PlanSummary,
    tariff: Tariff,
    km_per_trip: int,
    volumes: VolumeRange,
    series: str,
) -> _DiyCost:
    d = tariff.diy
    v = _vol(volumes, series)
    loads = _loads(van, v, d.fill_factor.value)
    handling = 2 * v / (d.productivity_m3_per_person_hour.value * (1 + inputs.diy_helpers))
    trips = 2 * loads
    driving = Decimal(trips * km_per_trip) / d.avg_speed_kmh.value
    hours = handling + driving
    days = max(1, _ceil(hours / d.hours_per_day.value))
    km_total = trips * km_per_trip
    van_cost = cents(_van_cost(van, days, km_total, series))
    fuel = cents(
        Decimal(km_total)
        * _p(d.consumption_l100.price, series)
        / 100
        * _p(d.fuel_price_l.price, series)
    )
    helpers = (
        cents(
            Decimal(inputs.diy_helpers)
            * max(d.helper_min_hours.value, hours)
            * _p(d.helper_hourly_rate.price, series)
        )
        if inputs.diy_helpers_paid
        else 0
    )
    return _DiyCost(
        van_cost, fuel, helpers,
        plan_materials(plan, tariff, "packing_materials", series)[0],
        plan_materials(plan, tariff, "furniture_protection", series)[0],
        loads,
    )  # fmt: skip


def diy(
    inputs: BudgetInputs,
    plan: PlanSummary,
    tariff: Tariff,
    band: str,
    km_used: int,
    volumes: VolumeRange,
) -> tuple[ScenarioResult, int]:
    """C: por tu cuenta. Devuelve el escenario y las cargas de la furgoneta elegida (típico)."""
    d = tariff.diy
    km_per_trip = int(d.local_km_default.value) if band == tariff.bands[0].id else km_used
    max_loads = int(d.max_loads.value)
    eligible = [v for v in d.vans if _loads(v, volumes.max, d.fill_factor.value) <= max_loads]
    if not eligible:
        unavailable = ScenarioResult(
            ScenarioId.DIY, False, "DIY_NOT_REASONABLE", None, (), (), None
        )
        return unavailable, 0
    costs = {
        s: {v.id: _diy_series(v, inputs, plan, tariff, km_per_trip, volumes, s) for v in eligible}
        for s in SERIES
    }
    totals = {s: min(c.total for c in costs[s].values()) for s in SERIES}
    # Furgoneta del caso típico: menor coste típico; empate -> menor capacidad
    chosen = min(eligible, key=lambda v: (costs["typical"][v.id].total, v.capacity_m3))
    typical = costs["typical"][chosen.id]
    lines = [
        BreakdownLine("van", LABELS["van"], typical.van),
        BreakdownLine("fuel", LABELS["fuel"], typical.fuel),
    ]
    if typical.helpers:
        lines.append(BreakdownLine("helpers", LABELS["helpers"], typical.helpers))
    if typical.materials:
        lines.append(BreakdownLine("materials", LABELS["materials"], typical.materials))
    if typical.protection:
        lines.append(
            BreakdownLine(
                "furniture_protection", LABELS["furniture_protection"], typical.protection
            )
        )
    assumptions = [
        Assumption("van", f"Furgoneta elegida para el caso típico: {chosen.id}."),
        Assumption(
            "van_may_vary",
            "La furgoneta elegida puede cambiar según el caso; "
            "el desglose corresponde al caso típico.",
        ),
        Assumption("no_extras", "No incluye peajes, multas ni seguros adicionales."),
        Assumption(
            "purchase_prices",
            "Las mantas y cantoneras se valoran a precio de compra de la unidad estándar.",
        ),
    ]  # fmt: skip
    result = ScenarioResult(
        ScenarioId.DIY, True, None, Range3(**totals), tuple(lines), tuple(assumptions),
        _main_driver(lines),
    )  # fmt: skip
    return result, typical.loads


# --- presupuesto completo ---


def compute_budget(
    inputs: BudgetInputs,
    plan: PlanSummary,
    tariff: Tariff,
    origin: Municipality,
    destination: Municipality,
    today: date,
    max_age_days: int,
) -> BudgetResult:
    """Cálculo puro y determinista. Importes EXACTOS en céntimos (la presentación redondea aparte).

    `NoInventoryError` sin volumen; `EstimateNotSupportedError` fuera de la península.
    """
    if plan.volume_m3 <= 0:  # una mudanza solo con muebles (0 cajas) sí tiene volumen que cotizar
        raise NoInventoryError("Sin inventario")
    check_supported(origin, destination)
    same = origin.ine_code == destination.ine_code
    if inputs.distance_km_override is not None:
        km, source = inputs.distance_km_override, "override"
    else:
        km, source = estimate_road_km(origin, destination, tariff.road_factor.value), "estimated"
    band = distance_band(tariff, km, same)
    volumes = volume_range(plan.volume_m3, tariff.volume_uncertainty_pct)
    province = origin.province_code
    zone = tariff.zones_by_province.get(province, tariff.zone_default)

    scenario_a = company_full(inputs, tariff, band, volumes, zone)
    scenario_b = company_transport(inputs, plan, tariff, band, volumes, zone)
    scenario_c, loads = diy(inputs, plan, tariff, band, km, volumes)

    warnings: list[str] = []
    stale = (today - tariff.oldest_used()).days > max_age_days
    if stale:
        warnings.append("TARIFF_STALE")
    if tariff.synthetic:
        warnings.append("TARIFF_SYNTHETIC")
    if source == "estimated":
        warnings.append("DISTANCE_ESTIMATED")
    if any(
        e is Elevator.UNKNOWN and f >= 1
        for f, e in (
            (inputs.origin_floor, inputs.origin_elevator),
            (inputs.destination_floor, inputs.destination_elevator),
        )
    ):
        warnings.append("ELEVATOR_UNKNOWN")
    if scenario_c.available and loads > 3:
        warnings.append("MANY_TRIPS")
    if plan.provisional_count > 0 or plan.has_estimated_items:
        warnings.append("LOW_INVENTORY_CONFIDENCE")
    if province not in tariff.zones_by_province:
        warnings.append("ZONE_DEFAULT_APPLIED")

    unpriced = unpriced_codes(plan, tariff)
    if unpriced:
        note = Assumption("unpriced_materials", "No incluye: " + ", ".join(unpriced) + ".")
        scenario_b = replace(scenario_b, assumptions=(*scenario_b.assumptions, note))
        if scenario_c.available:
            scenario_c = replace(scenario_c, assumptions=(*scenario_c.assumptions, note))
    return BudgetResult(
        tariff_version=tariff.version,
        collected_from=tariff.collected_from,
        collected_to=tariff.collected_to,
        stale=stale,
        context=BudgetContext(
            volumes,
            dict(plan.quantities),
            plan.fragile_boxes,
            DistanceInfo(km, source, band),
            province,
        ),
        scenarios=(scenario_a, scenario_b, scenario_c),
        warnings=tuple(warnings),
        unpriced_materials=unpriced,
        disclaimer=DISCLAIMER,
    )  # fmt: skip


# --- presentación (5.8) ---


def present(result: BudgetResult) -> BudgetResult:
    """Totales al múltiplo de 10 € más cercano y partidas al euro. `rounding_note` si la suma de
    las partidas redondeadas no coincide con el total redondeado."""
    scenarios = []
    for scenario in result.scenarios:
        if not scenario.available or scenario.total is None:
            scenarios.append(scenario)
            continue

        def r(value: int | None, step: int) -> int | None:
            return None if value is None else round_to(value, step)

        lines = tuple(
            BreakdownLine(
                line.key,
                line.label,
                round_to(line.typical, 100),
                r(line.min, 100),
                r(line.max, 100),
            )
            for line in scenario.breakdown
        )
        total = Range3(*(round_to(getattr(scenario.total, s), 1000) for s in SERIES))
        note = sum(line.typical for line in lines) != total.typical
        scenarios.append(replace(scenario, total=total, breakdown=lines, rounding_note=note))
    return replace(result, scenarios=tuple(scenarios))


def sum_of_lines(scenario: ScenarioResult, series: str) -> int:
    return sum(line_value(line, series) for line in scenario.breakdown)
