"""Spec 09: planificador de mudanza. Tipos del dominio (puro: sin framework ni IO).

El planificador es 1:1 con una `Move` (decisión D1 + sección 17 de la spec). Toda la
personalización es determinista (reglas sobre un catálogo versionado), nunca un LLM (D3).
"""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from uuid import UUID


class Phase(StrEnum):
    TWO_MONTHS = "2_months"
    ONE_MONTH = "1_month"
    ONE_WEEK = "1_week"
    D_DAY = "d_day"
    AFTER = "after"


# Rango de días (relativos a la fecha de mudanza) de cada fase, ambos extremos incluidos (D2)
PHASE_RANGES: dict[Phase, tuple[int, int]] = {
    Phase.TWO_MONTHS: (-60, -31),
    Phase.ONE_MONTH: (-30, -8),
    Phase.ONE_WEEK: (-7, -1),
    Phase.D_DAY: (0, 0),
    Phase.AFTER: (1, 60),
}
PHASE_ORDER: tuple[Phase, ...] = tuple(PHASE_RANGES)


class ItemStatus(StrEnum):
    PENDING = "pending"
    DONE = "done"
    SKIPPED = "skipped"


class Urgency(StrEnum):
    OVERDUE = "overdue"
    DUE_SOON = "due_soon"
    UPCOMING = "upcoming"


class Priority(StrEnum):
    HIGH = "high"
    NORMAL = "normal"
    LOW = "low"


PRIORITY_RANK: dict[Priority, int] = {Priority.HIGH: 0, Priority.NORMAL: 1, Priority.LOW: 2}


class Category(StrEnum):
    LOGISTICA = "logistica"
    EMBALAJE = "embalaje"
    TRAMITES = "tramites"
    HOGAR = "hogar"
    FAMILIA = "familia"
    MASCOTAS = "mascotas"


class AppLink(StrEnum):
    """Pantallas de MoveEasy a las que una tarea puede enlazar (lista cerrada)."""

    BOX_LABELS = "box_labels"
    BOX_ESTIMATE = "box_estimate"
    BUDGET = "budget"  # spec 11: presupuesto orientativo


class MovingMode(StrEnum):
    COMPANY = "company"
    SELF = "self"
    MIXED = "mixed"
    UNKNOWN = "unknown"


class HousingOrigin(StrEnum):
    RENTED = "rented"
    OWNED = "owned"
    OTHER = "other"
    UNKNOWN = "unknown"


class Tri(StrEnum):
    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Profile:
    """Contexto de la mudanza: SOLO enums y booleanos (D4), sin texto libre ni datos de menores."""

    moving_mode: MovingMode = MovingMode.UNKNOWN
    housing_origin: HousingOrigin = HousingOrigin.UNKNOWN
    elevator_origin: Tri = Tri.UNKNOWN
    elevator_destination: Tri = Tri.UNKNOWN
    change_municipality: bool = False
    has_pets: bool = False
    has_school_children: bool = False
    needs_storage: bool = False


@dataclass(frozen=True)
class PlanFacts:
    """Hechos del plan de cajas (solo lectura). Sin plan: `False` y `None` (spec 09 §4)."""

    has_fragile_items: bool = False
    total_boxes: int | None = None


# --- Condiciones (spec 09 §5.3): árbol cerrado, nunca `eval` ------------------------------------


class FieldKind(StrEnum):
    ENUM = "enum"
    BOOL = "bool"
    INT = "int"


# Lista blanca de campos: nombre → (tipo, valores admitidos si es enum)
CONDITION_FIELDS: dict[str, tuple[FieldKind, frozenset[str]]] = {
    "moving_mode": (FieldKind.ENUM, frozenset(m.value for m in MovingMode)),
    "housing_origin": (FieldKind.ENUM, frozenset(h.value for h in HousingOrigin)),
    "elevator_origin": (FieldKind.ENUM, frozenset(t.value for t in Tri)),
    "elevator_destination": (FieldKind.ENUM, frozenset(t.value for t in Tri)),
    "change_municipality": (FieldKind.BOOL, frozenset()),
    "has_pets": (FieldKind.BOOL, frozenset()),
    "has_school_children": (FieldKind.BOOL, frozenset()),
    "needs_storage": (FieldKind.BOOL, frozenset()),
    "facts.has_fragile_items": (FieldKind.BOOL, frozenset()),
    "facts.total_boxes": (FieldKind.INT, frozenset()),
}
OPERATORS_BY_KIND: dict[FieldKind, frozenset[str]] = {
    FieldKind.ENUM: frozenset({"eq", "in"}),
    FieldKind.BOOL: frozenset({"is_true"}),
    FieldKind.INT: frozenset({"gte"}),
}


@dataclass(frozen=True)
class Leaf:
    field: str
    op: str
    value: str | int | tuple[str, ...] | None = None


@dataclass(frozen=True)
class AllOf:
    children: tuple["Condition", ...]


@dataclass(frozen=True)
class AnyOf:
    children: tuple["Condition", ...]


Condition = Leaf | AllOf | AnyOf


@dataclass(frozen=True)
class TaskTemplate:
    id: str
    title: str
    description: str
    phase: Phase
    offset_days: int
    category: Category
    priority: Priority
    business_day: bool
    sort_order: int
    condition: Condition | None
    guide_topic: str | None
    assistant_prompt: str | None
    app_link: AppLink | None
    est_minutes: int | None


@dataclass(frozen=True)
class TaskCatalog:
    version: int
    tasks: tuple[TaskTemplate, ...]


# --- Entidades persistidas ------------------------------------------------------------------


@dataclass(frozen=True)
class MovePlanner:
    move_id: UUID
    owner_id: UUID
    move_date: date
    profile: Profile
    version: int
    catalog_version: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class ChecklistItem:
    id: UUID
    owner_id: UUID
    move_id: UUID
    template_id: str | None  # None en las tareas personalizadas
    title: str
    description: str
    phase: Phase
    due_date: date
    status: ItemStatus
    priority: Priority
    category: Category | None
    is_custom: bool
    compressed: bool
    due_date_overridden: bool
    note: str
    guide_topic: str | None
    assistant_prompt: str | None
    app_link: AppLink | None
    completed_at: datetime | None
    sort_order: int
    created_at: datetime
    updated_at: datetime
