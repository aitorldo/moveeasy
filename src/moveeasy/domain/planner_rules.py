"""Spec 09 §5: reglas puras del planificador. Sin IO: reciben "hoy" y los hechos ya resueltos."""

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from uuid import UUID

from moveeasy.domain.exceptions import (
    InvalidDueDateError,
    InvalidMoveDateError,
    InvalidPlannerTextError,
)
from moveeasy.domain.planner import (
    PHASE_ORDER,
    PRIORITY_RANK,
    AllOf,
    AppLink,
    Category,
    ChecklistItem,
    Condition,
    ItemStatus,
    Leaf,
    Phase,
    PlanFacts,
    Priority,
    Profile,
    TaskCatalog,
    TaskTemplate,
    Urgency,
)

MAX_MOVE_DAYS_AHEAD = 730  # §5.1
MAX_DAYS_AFTER_MOVE = 60  # tope de una fecha límite: fecha de mudanza + 60
DUE_SOON_DAYS = 7  # §5.6
NEXT_ITEMS = 5  # §5.8
MAX_TITLE_CHARS, MAX_NOTE_CHARS = 120, 280  # §5.7
SATURDAY = 5
_SPACE = " "


# --- Condiciones (§5.3) ---------------------------------------------------------------------


def _value_of(field: str, profile: Profile, facts: PlanFacts) -> str | bool | int | None:
    if field.startswith("facts."):
        return getattr(facts, field.removeprefix("facts."))
    value = getattr(profile, field)
    return value.value if hasattr(value, "value") else value


def _leaf(leaf: Leaf, profile: Profile, facts: PlanFacts) -> bool:
    actual = _value_of(leaf.field, profile, facts)
    if leaf.op == "is_true":
        return actual is True
    if leaf.op == "gte":  # un hecho desconocido (None) NO sobre-incluye (§5.3)
        threshold = leaf.value
        return (
            isinstance(actual, int)
            and not isinstance(actual, bool)
            and isinstance(threshold, int)
            and actual >= threshold
        )
    if actual == "unknown":  # un enum desconocido satisface cualquier eq / in (sobre-inclusión)
        return True
    if leaf.op == "eq":
        return actual == leaf.value
    return actual in leaf.value  # type: ignore[operator]  # op == "in": tupla de valores


class ConditionEvaluator:
    """Evalúa el árbol de condiciones del catálogo. Sin condición = tarea para todos."""

    def evaluate(self, condition: Condition | None, profile: Profile, facts: PlanFacts) -> bool:
        if condition is None:
            return True
        if isinstance(condition, Leaf):
            return _leaf(condition, profile, facts)
        results = (self.evaluate(child, profile, facts) for child in condition.children)
        return all(results) if isinstance(condition, AllOf) else any(results)


@dataclass(frozen=True)
class ProfileReason:
    """Una hoja de perfil que explica por qué aplica una tarea (spec 07c §5.4)."""

    leaf: Leaf
    actual: str | bool  # valor del perfil que la cumple
    assumed: bool  # True si solo se cumple porque el dato es `unknown` (sobreinclusión)


def _holds(condition: Condition, profile: Profile) -> bool:
    """¿Se cumple la rama? Las hojas de HECHOS no se evalúan aquí: se dan por cumplidas (la tarea
    existe, así que en su día lo estaban) y se señalan aparte con `depends_on_facts`."""
    if isinstance(condition, Leaf):
        if condition.field.startswith("facts."):
            return True
        return _leaf(condition, profile, PlanFacts())
    results = (_holds(child, profile) for child in condition.children)
    return all(results) if isinstance(condition, AllOf) else any(results)


def profile_reasons(condition: Condition | None, profile: Profile) -> tuple[ProfileReason, ...]:
    """Hojas de PERFIL que cumplen las ramas satisfechas de la condición, sin evaluar el plan de
    cajas (spec 07c D9). Pura: no altera `ConditionEvaluator`."""
    if condition is None or not _holds(condition, profile):
        return ()
    if isinstance(condition, Leaf):
        if condition.field.startswith("facts."):
            return ()
        actual = _value_of(condition.field, profile, PlanFacts())
        return (ProfileReason(condition, actual, assumed=actual == "unknown"),)  # type: ignore[arg-type]
    reasons: list[ProfileReason] = []
    for child in condition.children:
        reasons.extend(profile_reasons(child, profile))
    return tuple(reasons)


def depends_on_facts(condition: Condition | None) -> bool:
    """¿Alguna hoja de la condición depende del plan de cajas (`facts.*`)?"""
    if condition is None:
        return False
    if isinstance(condition, Leaf):
        return condition.field.startswith("facts.")
    return any(depends_on_facts(child) for child in condition.children)


# --- Fechas (§5.1, §5.2, §5.7) ----------------------------------------------------------------


def phase_for(days_from_move: int) -> Phase:
    """Fase según los días respecto a la mudanza (antes de −60 sigue siendo 2_months)."""
    if days_from_move <= -31:
        return Phase.TWO_MONTHS
    if days_from_move <= -8:
        return Phase.ONE_MONTH
    if days_from_move <= -1:
        return Phase.ONE_WEEK
    return Phase.D_DAY if days_from_move == 0 else Phase.AFTER


def validate_move_date(move_date: date, today: date) -> None:
    if not today <= move_date <= today + timedelta(days=MAX_MOVE_DAYS_AHEAD):
        raise InvalidMoveDateError(
            "la fecha de mudanza debe estar entre hoy y los próximos 730 días"
        )


def validate_due_date(due_date: date, move_date: date, today: date) -> None:
    if not today <= due_date <= move_date + timedelta(days=MAX_DAYS_AFTER_MOVE):
        raise InvalidDueDateError(
            "la fecha límite debe estar entre hoy y 60 días después de la mudanza"
        )


@dataclass(frozen=True)
class DueDate:
    due_date: date
    compressed: bool


class DueDateCalculator:
    def calculate(
        self, move_date: date, offset_days: int, business_day: bool, today: date
    ) -> DueDate:
        due = move_date + timedelta(days=offset_days)
        if business_day and due.weekday() >= SATURDAY:
            # Fin de semana: viernes anterior hasta el día D, lunes siguiente después
            weekend = due.weekday() - (SATURDAY - 1)  # sábado = 1, domingo = 2
            due = (
                due - timedelta(days=weekend)
                if offset_days <= 0
                else due + timedelta(days=3 - weekend)
            )
        if due < today:  # poco margen: se muestra hoy, sin cambiar de fase
            return DueDate(today, True)
        return DueDate(due, False)


# --- Texto de usuario (§5.7) -----------------------------------------------------------------


def sanitize_planner_text(value: object, max_chars: int, *, allow_empty: bool = False) -> str:
    """NFC, sin caracteres de control ni de formato, espacios colapsados y recortados. Se guarda
    como texto plano (nunca se interpreta como HTML). Lanza `InvalidPlannerTextError` si queda
    vacío (salvo `allow_empty`) o se pasa de `max_chars`; nunca recorta en silencio."""
    if not isinstance(value, str) or len(value) > max_chars * 8:  # corta antes de procesar basura
        raise InvalidPlannerTextError("texto no válido")
    out: list[str] = []
    for ch in unicodedata.normalize("NFC", value):
        if ch.isspace():
            ch = _SPACE
        elif unicodedata.category(ch)[0] == "C":
            continue
        if ch == _SPACE and (not out or out[-1] == _SPACE):
            continue
        out.append(ch)
    text = "".join(out).rstrip()
    if (not text and not allow_empty) or len(text) > max_chars:
        raise InvalidPlannerTextError(f"el texto debe tener entre 1 y {max_chars} caracteres")
    return text


# --- Orden, urgencia y progreso (§5.2, §5.6, §5.8) -----------------------------------------


def item_order_key(item: ChecklistItem) -> tuple[date, int, int, object, str]:
    """Orden total y estable: fecha, prioridad (alta primero), orden del catálogo, creación, id."""
    return (
        item.due_date,
        PRIORITY_RANK[item.priority],
        item.sort_order,
        item.created_at,
        str(item.id),
    )


def sort_items(items: Sequence[ChecklistItem]) -> list[ChecklistItem]:
    return sorted(items, key=item_order_key)


def compute_urgency(item: ChecklistItem, today: date) -> Urgency | None:
    if item.status is not ItemStatus.PENDING:
        return None
    if item.due_date < today:
        return Urgency.OVERDUE
    if item.due_date <= today + timedelta(days=DUE_SOON_DAYS):
        return Urgency.DUE_SOON
    return Urgency.UPCOMING


@dataclass(frozen=True)
class PhaseProgress:
    phase: Phase
    total: int
    done: int
    skipped: int


@dataclass(frozen=True)
class Progress:
    total: int
    done: int
    skipped: int
    percent_done: float  # done / (total − skipped), 0 si el denominador es 0
    by_phase: tuple[PhaseProgress, ...]
    overdue: int
    next_pending: tuple[ChecklistItem, ...]


def _percent(done: int, total: int, skipped: int) -> float:
    base = total - skipped
    return round(100 * done / base, 1) if base > 0 else 0.0


def compute_progress(items: Sequence[ChecklistItem], today: date) -> Progress:
    by_phase = []
    for phase in PHASE_ORDER:
        subset = [i for i in items if i.phase is phase]
        by_phase.append(
            PhaseProgress(
                phase,
                len(subset),
                sum(1 for i in subset if i.status is ItemStatus.DONE),
                sum(1 for i in subset if i.status is ItemStatus.SKIPPED),
            )
        )
    done = sum(1 for i in items if i.status is ItemStatus.DONE)
    skipped = sum(1 for i in items if i.status is ItemStatus.SKIPPED)
    pending = sort_items([i for i in items if i.status is ItemStatus.PENDING])
    return Progress(
        total=len(items),
        done=done,
        skipped=skipped,
        percent_done=_percent(done, len(items), skipped),
        by_phase=tuple(by_phase),
        overdue=sum(1 for i in pending if compute_urgency(i, today) is Urgency.OVERDUE),
        next_pending=tuple(pending[:NEXT_ITEMS]),
    )


# --- Reconciliación (§5.4): pura e idempotente -------------------------------------------------


@dataclass(frozen=True)
class ItemDraft:
    """Instantánea de una plantilla para una mudanza concreta (título y descripción incluidos)."""

    template_id: str
    title: str
    description: str
    phase: Phase
    due_date: date
    priority: Priority
    category: Category
    guide_topic: str | None
    assistant_prompt: str | None
    app_link: AppLink | None
    compressed: bool
    sort_order: int


@dataclass(frozen=True)
class ItemUpdate:
    item_id: UUID
    draft: ItemDraft


@dataclass(frozen=True)
class ReconcileResult:
    creates: tuple[ItemDraft, ...]
    updates: tuple[ItemUpdate, ...]
    removes: tuple[UUID, ...]
    kept: int  # tareas de plantilla que se dejan tal cual (hechas, omitidas o sin cambios)


def _draft(task: TaskTemplate, move_date: date, today: date) -> ItemDraft:
    due = DueDateCalculator().calculate(move_date, task.offset_days, task.business_day, today)
    return ItemDraft(
        template_id=task.id,
        title=task.title,
        description=task.description,
        phase=task.phase,
        due_date=due.due_date,
        priority=task.priority,
        category=task.category,
        guide_topic=task.guide_topic,
        assistant_prompt=task.assistant_prompt,
        app_link=task.app_link,
        compressed=due.compressed,
        sort_order=task.sort_order,
    )


def _differs(item: ChecklistItem, draft: ItemDraft) -> bool:
    return (
        item.title != draft.title
        or item.description != draft.description
        or item.phase != draft.phase
        or item.priority != draft.priority
        or item.category != draft.category
        or item.guide_topic != draft.guide_topic
        or item.assistant_prompt != draft.assistant_prompt
        or item.app_link != draft.app_link
        or item.sort_order != draft.sort_order
        or item.due_date != draft.due_date
        or item.compressed != draft.compressed
    )


def reconcile(
    items: Sequence[ChecklistItem],
    catalog: TaskCatalog,
    profile: Profile,
    facts: PlanFacts,
    move_date: date,
    today: date,
) -> ReconcileResult:
    """Devuelve las operaciones que llevan el checklist al estado deseado (spec 09 §5.4).

    Las `done`/`skipped` y las personalizadas nunca se tocan; las `pending` se actualizan
    (respetando una fecha reprogramada) o se eliminan si ya no aplican. Ejecutarla dos veces
    seguidas con las mismas entradas da, la segunda vez, un resultado vacío (idempotencia).
    """
    evaluator = ConditionEvaluator()
    desired = [t for t in catalog.tasks if evaluator.evaluate(t.condition, profile, facts)]
    wanted_ids = {t.id for t in desired}
    existing = {i.template_id: i for i in items if i.template_id is not None}

    creates: list[ItemDraft] = []
    updates: list[ItemUpdate] = []
    for task in desired:
        draft = _draft(task, move_date, today)
        current = existing.get(task.id)
        if current is None:
            creates.append(draft)
        elif current.status is ItemStatus.PENDING:
            if current.due_date_overridden:  # la fecha reprogramada por el usuario manda
                draft = _with_dates(draft, current)
            if _differs(current, draft):
                updates.append(ItemUpdate(current.id, draft))
    removes = tuple(
        i.id
        for i in items
        if i.template_id is not None
        and i.template_id not in wanted_ids
        and i.status is ItemStatus.PENDING
    )
    touched = len(updates) + len(removes)
    return ReconcileResult(
        creates=tuple(creates),
        updates=tuple(updates),
        removes=removes,
        kept=len(existing) - touched,
    )


def _with_dates(draft: ItemDraft, current: ChecklistItem) -> ItemDraft:
    return ItemDraft(
        **{**draft.__dict__, "due_date": current.due_date, "compressed": current.compressed}
    )
