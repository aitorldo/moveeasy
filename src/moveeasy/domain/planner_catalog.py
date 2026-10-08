"""Spec 09 §15 (Anexo B): validación del catálogo de tareas. Pura: el JSON ya viene parseado.

Falla con un mensaje que nombra la tarea y el campo (fail-fast al arrancar y en CI, CA-12).
"""

import re
from collections.abc import Collection, Mapping
from enum import StrEnum
from typing import Any as AnyType

from moveeasy.domain.exceptions import InvalidTaskCatalogError
from moveeasy.domain.planner import (
    CONDITION_FIELDS,
    OPERATORS_BY_KIND,
    PHASE_RANGES,
    AllOf,
    AnyOf,
    AppLink,
    Category,
    Condition,
    FieldKind,
    Leaf,
    Phase,
    Priority,
    TaskCatalog,
    TaskTemplate,
)

_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
MAX_ID, MAX_TITLE, MAX_DESCRIPTION, MAX_PROMPT = 60, 120, 400, 200
MAX_MINUTES, MAX_CONDITION_DEPTH, MAX_IN_VALUES = 480, 4, 10
_KEYS = {
    "id", "title", "description", "phase", "offset_days", "category", "priority",
    "business_day", "sort_order", "condition", "guide_topic", "assistant_prompt",
    "app_link", "est_minutes",
}  # fmt: skip


def _int(value: AnyType) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _text(where: str, value: AnyType, limit: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise InvalidTaskCatalogError(f"{where}: texto no vacío de hasta {limit} caracteres")
    if any(ord(ch) < 32 for ch in value):
        raise InvalidTaskCatalogError(f"{where}: sin caracteres de control")
    return value


def _enum(where: str, enum_type: type[StrEnum], value: AnyType) -> AnyType:
    try:
        return enum_type(value)
    except ValueError:
        allowed = sorted(m.value for m in enum_type)
        raise InvalidTaskCatalogError(f"{where}: debe ser uno de {allowed}") from None


def parse_condition(where: str, raw: AnyType, depth: int = 0) -> Condition:
    """Árbol `all` / `any` / hoja `{field, op, value}`. Solo campos y operadores permitidos."""
    if depth >= MAX_CONDITION_DEPTH or not isinstance(raw, dict):
        raise InvalidTaskCatalogError(f"{where}: condición inválida o demasiado profunda")
    if set(raw) in ({"all"}, {"any"}):
        key = next(iter(raw))
        children = raw[key]
        if not isinstance(children, list) or not 1 <= len(children) <= 8:
            raise InvalidTaskCatalogError(f"{where}.{key}: lista de 1 a 8 condiciones")
        parsed = tuple(
            parse_condition(f"{where}.{key}[{i}]", c, depth + 1) for i, c in enumerate(children)
        )
        return AllOf(parsed) if key == "all" else AnyOf(parsed)
    if not set(raw) <= {"field", "op", "value"} or "field" not in raw or "op" not in raw:
        raise InvalidTaskCatalogError(f"{where}: una hoja lleva solo field, op y value")
    field, op, value = raw["field"], raw["op"], raw.get("value")
    spec = CONDITION_FIELDS.get(field) if isinstance(field, str) else None
    if spec is None:
        raise InvalidTaskCatalogError(f"{where}: campo no permitido {field!r}")
    kind, values = spec
    if op not in OPERATORS_BY_KIND[kind]:
        raise InvalidTaskCatalogError(f"{where}: operador {op!r} no permitido para {field}")
    return Leaf(field, op, _leaf_value(where, kind, values, op, value))


def _leaf_value(
    where: str, kind: FieldKind, values: frozenset[str], op: str, value: AnyType
) -> str | int | tuple[str, ...] | None:
    if op == "is_true":
        if value is not None:
            raise InvalidTaskCatalogError(f"{where}: is_true no lleva value")
        return None
    if op == "gte":
        if not _int(value) or value < 0:
            raise InvalidTaskCatalogError(f"{where}: gte exige un entero >= 0")
        return int(value)
    if op == "eq":
        if not isinstance(value, str) or value not in values:
            raise InvalidTaskCatalogError(f"{where}: valor {value!r} no válido")
        return str(value)
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_IN_VALUES:  # op == "in"
        raise InvalidTaskCatalogError(f"{where}: in exige una lista de 1 a {MAX_IN_VALUES} valores")
    if any(not isinstance(v, str) or v not in values for v in value):
        raise InvalidTaskCatalogError(f"{where}: valores no válidos {value!r}")
    return tuple(value)


def _task(raw: AnyType, index: int, known_topics: Collection[str]) -> TaskTemplate:
    if not isinstance(raw, dict):
        raise InvalidTaskCatalogError(f"tasks[{index}]: debe ser un objeto")
    task_id = raw.get("id")
    where = f"tarea {task_id!r}" if isinstance(task_id, str) else f"tasks[{index}]"
    if set(raw) != _KEYS:
        raise InvalidTaskCatalogError(
            f"{where}: claves distintas de las esperadas (faltan {sorted(_KEYS - set(raw))}, "
            f"sobran {sorted(set(raw) - _KEYS)})"
        )
    if not isinstance(task_id, str) or len(task_id) > MAX_ID or not _ID.fullmatch(task_id):
        raise InvalidTaskCatalogError(f"{where}: id en kebab-case de hasta {MAX_ID} caracteres")
    phase = _enum(f"{where}.phase", Phase, raw["phase"])
    offset = raw["offset_days"]
    low, high = PHASE_RANGES[phase]
    if not _int(offset) or not low <= offset <= high:
        raise InvalidTaskCatalogError(
            f"{where}.offset_days: {offset!r} fuera del rango de la fase "
            f"{phase.value} [{low}, {high}]"
        )
    if not isinstance(raw["business_day"], bool):
        raise InvalidTaskCatalogError(f"{where}.business_day: debe ser booleano")
    if not _int(raw["sort_order"]) or raw["sort_order"] < 0:
        raise InvalidTaskCatalogError(f"{where}.sort_order: entero >= 0")
    guide = raw["guide_topic"]
    if guide is not None and guide not in known_topics:
        raise InvalidTaskCatalogError(f"{where}.guide_topic: {guide!r} no existe en el corpus")
    prompt = raw["assistant_prompt"]
    minutes = raw["est_minutes"]
    if minutes is not None and (not _int(minutes) or not 1 <= minutes <= MAX_MINUTES):
        raise InvalidTaskCatalogError(f"{where}.est_minutes: entero entre 1 y {MAX_MINUTES} o null")
    link = raw["app_link"]
    return TaskTemplate(
        id=task_id,
        title=_text(f"{where}.title", raw["title"], MAX_TITLE),
        description=_text(f"{where}.description", raw["description"], MAX_DESCRIPTION),
        phase=phase,
        offset_days=offset,
        category=_enum(f"{where}.category", Category, raw["category"]),
        priority=_enum(f"{where}.priority", Priority, raw["priority"]),
        business_day=raw["business_day"],
        sort_order=raw["sort_order"],
        condition=None
        if raw["condition"] is None
        else parse_condition(f"{where}.condition", raw["condition"]),
        guide_topic=guide,
        assistant_prompt=None
        if prompt is None
        else _text(f"{where}.assistant_prompt", prompt, MAX_PROMPT),
        app_link=None if link is None else _enum(f"{where}.app_link", AppLink, link),
        est_minutes=minutes,
    )


def validate_task_catalog(
    raw: Mapping[str, AnyType], known_guide_topics: Collection[str]
) -> TaskCatalog:
    """Valida el JSON y lo convierte en `TaskCatalog` (`InvalidTaskCatalogError` si no cumple)."""
    if not isinstance(raw, dict) or set(raw) != {"catalog_version", "tasks"}:
        raise InvalidTaskCatalogError("el catálogo lleva solo catalog_version y tasks")
    version = raw["catalog_version"]
    if not _int(version) or version < 1:
        raise InvalidTaskCatalogError("catalog_version: entero >= 1")
    tasks_raw = raw["tasks"]
    if not isinstance(tasks_raw, list) or not tasks_raw:
        raise InvalidTaskCatalogError("tasks: lista no vacía")
    tasks = tuple(_task(t, i, known_guide_topics) for i, t in enumerate(tasks_raw))
    seen: set[str] = set()
    for task in tasks:
        if task.id in seen:
            raise InvalidTaskCatalogError(f"tarea {task.id!r}: id duplicado")
        seen.add(task.id)
    return TaskCatalog(version, tasks)
