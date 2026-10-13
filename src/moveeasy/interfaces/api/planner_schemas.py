"""Esquemas del planificador (spec 09 §6). Peticiones `extra="forbid"`: sin campos para `owner_id`,
`status` de plantilla, `template_id`, `phase` ni `completed_at` en la creación; el cliente no puede
asignarlos (asignación masiva imposible). Los textos de usuario solo llegan como texto plano."""

from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from moveeasy.application.planner.items import ItemView
from moveeasy.application.planner.planner import PlannerOutcome, ReconcileSummary
from moveeasy.domain.planner import (
    AppLink,
    Category,
    HousingOrigin,
    ItemStatus,
    MovePlanner,
    MovingMode,
    Phase,
    Priority,
    Profile,
    Tri,
    Urgency,
)
from moveeasy.domain.planner_rules import Progress

# Tope del esquema (cuerpos enormes); el límite real de cada texto lo aplica el dominio (422)
RawText = Annotated[str, Field(max_length=2000)]


_OBSOLETE = Field(json_schema_extra={"deprecated": True})


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlannerProfile(_Strict):
    """Solo enums y booleanos (D4): ni texto libre, ni nombres ni edades."""

    # Obsoletos (spec 13): modo, ascensores y cambio de municipio viven en `/profile`
    moving_mode: Annotated[MovingMode, _OBSOLETE] = MovingMode.UNKNOWN
    housing_origin: HousingOrigin = HousingOrigin.UNKNOWN
    elevator_origin: Annotated[Tri, _OBSOLETE] = Tri.UNKNOWN
    elevator_destination: Annotated[Tri, _OBSOLETE] = Tri.UNKNOWN
    change_municipality: Annotated[StrictBool, _OBSOLETE] = False
    has_pets: StrictBool = False
    has_school_children: StrictBool = False
    needs_storage: StrictBool = False

    def to_domain(self) -> Profile:
        return Profile(**self.model_dump())

    @classmethod
    def from_domain(cls, profile: Profile) -> "PlannerProfile":
        return cls(**profile.__dict__)


class PlannerUpsertRequest(_Strict):
    """`move_date` y, dentro de `profile`, `moving_mode`, `elevator_*` y `change_municipality`
    siguen aceptándose pero están obsoletos (spec 13): viven en `/profile` y se reenvían allí."""

    move_date: Annotated[date, Field(json_schema_extra={"deprecated": True})]
    profile: PlannerProfile = Field(default_factory=PlannerProfile)
    expected_version: Annotated[int, Field(ge=1, le=2_000_000_000)] | None = None


class PlannerItemUpdateRequest(_Strict):
    status: ItemStatus | None = None
    note: RawText | None = None
    due_date: date | None = None
    reset_due_date: StrictBool = False

    @model_validator(mode="after")
    def _check(self) -> "PlannerItemUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("indica al menos un campo")
        for name in ("status", "note", "due_date"):  # `null` explícito no significa «borrar»
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} no puede ser nulo")
        return self


class PlannerItemCreateRequest(_Strict):
    title: RawText
    due_date: date
    note: RawText = ""


class PlannerResponse(BaseModel):
    move_id: UUID
    move_date: date
    profile: PlannerProfile
    version: int
    catalog_version: int
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_planner(cls, planner: MovePlanner) -> "PlannerResponse":
        return cls(
            move_id=planner.move_id,
            move_date=planner.move_date,
            profile=PlannerProfile.from_domain(planner.profile),
            version=planner.version,
            catalog_version=planner.catalog_version,
            created_at=planner.created_at,
            updated_at=planner.updated_at,
        )


class PlannerSummary(BaseModel):
    created: int
    updated: int
    removed: int
    kept: int

    @classmethod
    def from_summary(cls, summary: ReconcileSummary) -> "PlannerSummary":
        return cls(**summary.__dict__)


class PlannerUpsertResponse(BaseModel):
    planner: PlannerResponse
    summary: PlannerSummary
    applied: bool  # False en la vista previa (`dry_run=true`): no se guardó nada

    @classmethod
    def from_outcome(cls, outcome: PlannerOutcome) -> "PlannerUpsertResponse":
        return cls(
            planner=PlannerResponse.from_planner(outcome.planner),
            summary=PlannerSummary.from_summary(outcome.summary),
            applied=outcome.applied,
        )


class PlannerItemResponse(BaseModel):
    id: UUID
    template_id: str | None
    title: str
    description: str
    phase: Phase
    due_date: date
    status: ItemStatus
    priority: Priority
    category: Category | None
    is_custom: bool
    compressed: bool  # «ajustada por poco margen»
    due_date_overridden: bool
    note: str
    guide_topic: str | None
    assistant_prompt: str | None
    app_link: AppLink | None
    completed_at: datetime | None
    sort_order: int
    urgency: Urgency | None  # derivada al leer; nunca se guarda

    @classmethod
    def from_view(cls, view: ItemView) -> "PlannerItemResponse":
        i = view.item
        return cls(
            id=i.id, template_id=i.template_id, title=i.title, description=i.description,
            phase=i.phase, due_date=i.due_date, status=i.status, priority=i.priority,
            category=i.category, is_custom=i.is_custom, compressed=i.compressed,
            due_date_overridden=i.due_date_overridden, note=i.note, guide_topic=i.guide_topic,
            assistant_prompt=i.assistant_prompt, app_link=i.app_link, completed_at=i.completed_at,
            sort_order=i.sort_order, urgency=view.urgency,
        )  # fmt: skip


class PlannerPhaseProgress(BaseModel):
    phase: Phase
    total: int
    done: int
    skipped: int


class PlannerProgressResponse(BaseModel):
    total: int
    done: int
    skipped: int
    percent_done: float
    overdue: int
    by_phase: list[PlannerPhaseProgress]
    next_pending: list[PlannerItemResponse]

    @classmethod
    def from_progress(
        cls, progress: Progress, next_views: list[ItemView]
    ) -> "PlannerProgressResponse":
        return cls(
            total=progress.total, done=progress.done, skipped=progress.skipped,
            percent_done=progress.percent_done, overdue=progress.overdue,
            by_phase=[PlannerPhaseProgress(**p.__dict__) for p in progress.by_phase],
            next_pending=[PlannerItemResponse.from_view(v) for v in next_views],
        )  # fmt: skip
