"""Esquemas del perfil de la mudanza (spec 13 §5). Peticiones `extra="forbid"`: sin campo para
`owner_id` ni `move_id`; el propietario sale SIEMPRE del token. Los tipos de municipio, planta y
ascensor son los del presupuesto (spec 11)."""

from datetime import date, datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from moveeasy.domain.move_profile import MoveProfile, Place
from moveeasy.interfaces.api.budget_schemas import Floor, IneCode, MunicipalityResponse

ElevatorValue = Literal["yes", "no", "unknown"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlaceRequest(_Strict):
    municipality: IneCode | None = None
    floor: Floor | None = None
    elevator: ElevatorValue | None = None

    @model_validator(mode="after")
    def _some(self) -> "PlaceRequest":
        if not self.model_fields_set:
            raise ValueError("indica al menos un campo")
        return self


class ProfilePatchRequest(_Strict):
    """Cambio parcial: solo lo enviado se toca y un `null` explícito borra el campo."""

    move_date: date | None = None
    origin: PlaceRequest | None = None
    destination: PlaceRequest | None = None
    # Texto libre acotado: el dominio lo valida y responde INVALID_SCENARIO (no un 422 genérico)
    chosen_scenario: Annotated[str, Field(max_length=40)] | None = None
    moving_mode: Literal["company", "self"] | None = None

    @model_validator(mode="after")
    def _check(self) -> "ProfilePatchRequest":
        if not self.model_fields_set:
            raise ValueError("indica al menos un campo")
        for side in ("origin", "destination"):  # borrar un campo es `{"floor": null}`, no el bloque
            if side in self.model_fields_set and getattr(self, side) is None:
                raise ValueError(f"{side} no puede ser nulo")
        return self

    def changes(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for name in self.model_fields_set:
            value = getattr(self, name)
            if name in ("origin", "destination"):
                for key in value.model_fields_set:
                    out[f"{name}_{key}"] = getattr(value, key)
            else:
                out[name] = value
        return out


class PlaceResponse(BaseModel):
    municipality: MunicipalityResponse | None
    floor: int | None
    elevator: ElevatorValue | None

    @classmethod
    def from_domain(
        cls, place: Place, municipality: MunicipalityResponse | None
    ) -> "PlaceResponse":
        return cls(
            municipality=municipality,
            floor=place.floor,
            elevator=place.elevator.value if place.elevator else None,
        )


class ProfileResponse(BaseModel):
    move_id: UUID
    move_date: date | None
    origin: PlaceResponse
    destination: PlaceResponse
    chosen_scenario: Literal["company_full", "company_transport", "diy"] | None
    # Resuelto: `mixed` solo aparece si lo dejó un planificador antiguo
    moving_mode: Literal["company", "self", "mixed"] | None
    effective_moving_mode: Literal["company", "self", "mixed"] | None
    municipality_changed: bool | None
    updated_at: datetime | None

    @classmethod
    def from_domain(
        cls,
        move_id: UUID,
        profile: MoveProfile,
        origin: MunicipalityResponse | None,
        destination: MunicipalityResponse | None,
    ) -> "ProfileResponse":
        mode, effective = profile.moving_mode, profile.effective_moving_mode
        return cls(
            move_id=move_id,
            move_date=profile.move_date,
            origin=PlaceResponse.from_domain(profile.origin, origin),
            destination=PlaceResponse.from_domain(profile.destination, destination),
            chosen_scenario=profile.chosen_scenario.value if profile.chosen_scenario else None,
            moving_mode=mode.value if mode else None,  # type: ignore[arg-type]
            effective_moving_mode=effective.value if effective else None,  # type: ignore[arg-type]
            municipality_changed=profile.municipality_changed,
            updated_at=profile.updated_at,
        )
