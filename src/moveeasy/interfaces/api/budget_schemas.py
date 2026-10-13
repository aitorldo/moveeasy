"""Esquemas del presupuesto orientativo (spec 11 §6, §7). Peticiones `extra="forbid"`: sin campo
para `owner_id` ni `move_id`; el propietario sale SIEMPRE del token. Importes en CÉNTIMOS
enteros; los volúmenes, como cadena decimal (convención del repo)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

from moveeasy.domain.budget import BudgetInputs, BudgetResult, Elevator, StoredBudgetInputs
from moveeasy.domain.geo import Municipality

IneCode = Annotated[str, Field(pattern=r"^[0-9]{5}$", max_length=5)]
Floor = Annotated[StrictInt, Field(ge=0, le=30)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


_OBSOLETE = Field(json_schema_extra={"deprecated": True})  # spec 13: ahora viven en /profile


class BudgetInputsRequest(_Strict):
    """Los datos compartidos (municipios, plantas, ascensores) siguen aceptándose pero están
    obsoletos: se reenvían a `PATCH /moves/{id}/profile`, que es donde deben editarse."""

    origin_municipality: Annotated[IneCode, _OBSOLETE]
    destination_municipality: Annotated[IneCode, _OBSOLETE]
    origin_floor: Annotated[Floor, _OBSOLETE] = 0
    destination_floor: Annotated[Floor, _OBSOLETE] = 0
    origin_elevator: Annotated[Literal["yes", "no", "unknown"], _OBSOLETE] = "unknown"
    destination_elevator: Annotated[Literal["yes", "no", "unknown"], _OBSOLETE] = "unknown"
    distance_km_override: Annotated[StrictInt, Field(ge=1, le=3000)] | None = None
    needs_disassembly_assembly: StrictBool = False
    diy_helpers: Annotated[StrictInt, Field(ge=0, le=6)] = 0
    diy_helpers_paid: StrictBool = False

    def to_domain(self) -> BudgetInputs:
        data = self.model_dump()
        data["origin_elevator"] = Elevator(data["origin_elevator"])
        data["destination_elevator"] = Elevator(data["destination_elevator"])
        return BudgetInputs(**data)


class MunicipalityResponse(BaseModel):
    ine_code: str
    name: str
    province_name: str
    autonomous_community: str

    @classmethod
    def from_domain(cls, m: Municipality) -> "MunicipalityResponse":
        return cls(
            ine_code=m.ine_code,
            name=m.name,
            province_name=m.province_name,
            autonomous_community=m.autonomous_community,
        )


class BudgetInputsResponse(BaseModel):
    origin_municipality: str
    destination_municipality: str
    # Nombres resueltos con el catálogo (null si el código ya no está): la pantalla los muestra
    origin: MunicipalityResponse | None = None
    destination: MunicipalityResponse | None = None
    origin_floor: int
    destination_floor: int
    origin_elevator: str
    destination_elevator: str
    distance_km_override: int | None
    needs_disassembly_assembly: bool
    diy_helpers: int
    diy_helpers_paid: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_stored(
        cls,
        stored: StoredBudgetInputs,
        origin: Municipality | None = None,
        destination: Municipality | None = None,
    ) -> "BudgetInputsResponse":
        i = stored.inputs
        return cls(
            origin=None if origin is None else MunicipalityResponse.from_domain(origin),
            destination=None
            if destination is None
            else MunicipalityResponse.from_domain(destination),
            origin_municipality=i.origin_municipality,
            destination_municipality=i.destination_municipality,
            origin_floor=i.origin_floor,
            destination_floor=i.destination_floor,
            origin_elevator=i.origin_elevator.value,
            destination_elevator=i.destination_elevator.value,
            distance_km_override=i.distance_km_override,
            needs_disassembly_assembly=i.needs_disassembly_assembly,
            diy_helpers=i.diy_helpers,
            diy_helpers_paid=i.diy_helpers_paid,
            created_at=stored.created_at,
            updated_at=stored.updated_at,
        )


class MoneyRange(BaseModel):
    min: int
    typical: int
    max: int


class BreakdownLineResponse(BaseModel):
    key: str
    label: str
    typical: int
    min: int | None  # null en el escenario `diy`: su desglose es la columna típica
    max: int | None


class AssumptionResponse(BaseModel):
    key: str
    text: str


class ScenarioResponse(BaseModel):
    id: str
    available: bool
    reason: str | None
    total: MoneyRange | None
    breakdown: list[BreakdownLineResponse]
    assumptions: list[AssumptionResponse]
    main_driver: str | None
    rounding_note: bool


class VolumeRangeResponse(BaseModel):
    min: str
    typical: str
    max: str


class DistanceResponse(BaseModel):
    km_used: int
    source: Literal["estimated", "override"]
    band: str


class BudgetContextResponse(BaseModel):
    volume_m3: VolumeRangeResponse
    quantities: dict[str, int]
    fragile_boxes: int
    distance: DistanceResponse
    price_zone: str


class BudgetResponse(BaseModel):
    tariff_version: int
    tariff_collected_from: date
    tariff_collected_to: date
    stale: bool
    context: BudgetContextResponse
    scenarios: list[ScenarioResponse]
    warnings: list[str]
    unpriced_materials: list[str]
    disclaimer: str
    geo_attribution: str

    @classmethod
    def from_result(cls, result: BudgetResult) -> "BudgetResponse":
        def volume(value: Decimal) -> str:
            return f"{value:.2f}"

        v = result.context.volume_m3
        return cls(
            tariff_version=result.tariff_version,
            tariff_collected_from=result.collected_from,
            tariff_collected_to=result.collected_to,
            stale=result.stale,
            context=BudgetContextResponse(
                volume_m3=VolumeRangeResponse(
                    min=volume(v.min), typical=volume(v.typical), max=volume(v.max)
                ),
                quantities=dict(result.context.quantities),
                fragile_boxes=result.context.fragile_boxes,
                distance=DistanceResponse(
                    km_used=result.context.distance.km_used,
                    source=result.context.distance.source,  # type: ignore[arg-type]
                    band=result.context.distance.band,
                ),
                price_zone=result.context.price_zone,
            ),
            scenarios=[
                ScenarioResponse(
                    id=s.id.value,
                    available=s.available,
                    reason=s.reason,
                    total=None if s.total is None else MoneyRange(**vars(s.total)),
                    breakdown=[BreakdownLineResponse(**vars(line)) for line in s.breakdown],
                    assumptions=[AssumptionResponse(**vars(a)) for a in s.assumptions],
                    main_driver=s.main_driver,
                    rounding_note=s.rounding_note,
                )
                for s in result.scenarios
            ],
            warnings=list(result.warnings),
            unpriced_materials=list(result.unpriced_materials),
            disclaimer=result.disclaimer,
            geo_attribution=result.geo_attribution,
        )
