"""Utilidades de test del planificador: catálogo pequeño, items y "aplicar" un `ReconcileResult`."""

from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from moveeasy.domain.planner import (
    AllOf,
    AppLink,
    Category,
    ChecklistItem,
    ItemStatus,
    Leaf,
    Phase,
    Priority,
    TaskCatalog,
    TaskTemplate,
)
from moveeasy.domain.planner_rules import ItemDraft, ReconcileResult

OWNER = UUID("00000000-0000-0000-0000-0000000000a1")
MOVE = UUID("00000000-0000-0000-0000-0000000000b1")
NOW = datetime(2026, 10, 8, 12, 0, tzinfo=UTC)


def tpl(
    id_, phase=Phase.ONE_MONTH, offset=-20, cond=None, bd=False, pri=Priority.NORMAL, order=10, **kw
):
    return TaskTemplate(
        id=id_,
        title=f"T {id_}",
        description=f"D {id_}",
        phase=phase,
        offset_days=offset,
        category=Category.LOGISTICA,
        priority=pri,
        business_day=bd,
        sort_order=order,
        condition=cond,
        guide_topic=kw.get("guide"),
        assistant_prompt=kw.get("prompt"),
        app_link=kw.get("link"),
        est_minutes=None,
    )


def catalog(*tasks, version=1) -> TaskCatalog:
    return TaskCatalog(version, tuple(tasks))


def pets():
    return Leaf("has_pets", "is_true")


def fragile():
    return Leaf("facts.has_fragile_items", "is_true")


def big():
    return AllOf((Leaf("facts.total_boxes", "gte", 60),))


def item(
    template_id="a",
    status=ItemStatus.PENDING,
    due=date(2026, 11, 1),
    phase=Phase.ONE_MONTH,
    priority=Priority.NORMAL,
    order=10,
    overridden=False,
    custom=False,
    id_=None,
    **kw,
) -> ChecklistItem:
    return ChecklistItem(
        id=id_ or uuid4(),
        owner_id=OWNER,
        move_id=MOVE,
        template_id=None if custom else template_id,
        title=kw.get("title", f"T {template_id}"),
        description=kw.get("description", f"D {template_id}"),
        phase=phase,
        due_date=due,
        status=status,
        priority=priority,
        category=Category.LOGISTICA,
        is_custom=custom,
        compressed=kw.get("compressed", False),
        due_date_overridden=overridden,
        note=kw.get("note", ""),
        guide_topic=None,
        assistant_prompt=None,
        app_link=None,
        completed_at=NOW if status is ItemStatus.DONE else None,
        sort_order=order,
        created_at=kw.get("created", NOW),
        updated_at=NOW,
    )


def materialize(draft: ItemDraft, id_=None) -> ChecklistItem:
    return ChecklistItem(
        id=id_ or uuid4(),
        owner_id=OWNER,
        move_id=MOVE,
        template_id=draft.template_id,
        title=draft.title,
        description=draft.description,
        phase=draft.phase,
        due_date=draft.due_date,
        status=ItemStatus.PENDING,
        priority=draft.priority,
        category=draft.category,
        is_custom=False,
        compressed=draft.compressed,
        due_date_overridden=False,
        note="",
        guide_topic=draft.guide_topic,
        assistant_prompt=draft.assistant_prompt,
        app_link=draft.app_link,
        completed_at=None,
        sort_order=draft.sort_order,
        created_at=NOW,
        updated_at=NOW,
    )


def apply_result(items: list[ChecklistItem], result: ReconcileResult) -> list[ChecklistItem]:
    """Lo que hará la capa de aplicación al persistir el resultado (para probar idempotencia)."""
    removed = set(result.removes)
    updates = {u.item_id: u.draft for u in result.updates}
    out = []
    for current in items:
        if current.id in removed:
            continue
        d = updates.get(current.id)
        if d is not None:
            current = replace(
                current,
                title=d.title,
                description=d.description,
                phase=d.phase,
                due_date=d.due_date,
                priority=d.priority,
                category=d.category,
                guide_topic=d.guide_topic,
                assistant_prompt=d.assistant_prompt,
                app_link=d.app_link,
                compressed=d.compressed,
                sort_order=d.sort_order,
            )
        out.append(current)
    return out + [materialize(d) for d in result.creates]


__all__ = ["AppLink"]
