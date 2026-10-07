"""`explain_box_estimate` (spec 07b §6, RT-01, D4, D-B5): explica CÓMO se obtuvo el nº de cajas.

No recalcula nada: llama a `BuildPackingPlan` (el caso de uso de la pantalla del plan) y lee
`PackingRules` solo para citar los supuestos. Los textos del método son fijos; las cifras salen del
plan y de las reglas.
"""

from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from moveeasy.application.assistant.read_tools.plan import (
    LEVEL_ARG,
    MOVE_ARG,
    ROOM_FILTER_ARG,
    load_plan,
)
from moveeasy.application.assistant.read_tools.support import (
    ToolLimits,
    clean_text,
    input_schema,
    m3_2dp,
    parse_args,
)
from moveeasy.application.assistant.tools import (
    AssistantTool,
    ToolContext,
    ToolFailure,
    ToolResult,
    ToolSpec,
    ToolSuccess,
)
from moveeasy.application.build_packing_plan import BuildPackingPlan
from moveeasy.application.ports import MoveReader, PackingRulesRepository, RoomReader
from moveeasy.domain.box_allocation import BOX_ORDER
from moveeasy.domain.enums import ContentKind, ContentLevel
from moveeasy.domain.packing import PackingRules
from moveeasy.domain.plan_calculator import DetailedPlan, EstimateStatus

MAX_ROOMS_IN_BREAKDOWN = 30


def _percent(value: Decimal) -> str:
    return format((value * 100).normalize(), "f")


def _by_size(counts: Mapping[Any, int]) -> dict[str, int]:
    return {size.value: counts.get(size, 0) for size in BOX_ORDER}


def method_notes(rules: PackingRules, level: ContentLevel) -> list[str]:
    """Pasos del cálculo, en texto fijo con los supuestos reales interpolados."""
    return [
        "Cada habitación se reparte por separado: las cajas no mezclan habitaciones y las cajas "
        "delicadas no se mezclan con las demás.",
        f"Capacidad útil de una caja = volumen de la caja × factor de llenado "
        f"({_percent(rules.fill_factor)} %).",
        "El contenido que no está inventariado se estima según el tipo de habitación y los "
        f"muebles, con el nivel de contenido «{level.value}» "
        f"(×{rules.level_multipliers[level].normalize():f}); lo que el usuario inventaría "
        "sustituye a la parte estimada de su mismo tipo.",
        f"Cajas a comprar = cajas calculadas de todas las habitaciones + margen de seguridad "
        f"({_percent(rules.safety_margin)} %), redondeado hacia arriba por tamaño.",
        "Los muebles y objetos que no van en caja no cuentan como cajas.",
    ]


def _breakdown(plan: DetailedPlan) -> list[dict[str, Any]]:
    totals: dict[ContentKind, list[Decimal]] = {}
    deducted: set[ContentKind] = set()
    for room in plan.rooms:
        for line in room.estimated_lines:
            acc = totals.setdefault(line.kind, [Decimal(0), Decimal(0), Decimal(0)])
            acc[0] += line.estimated
            acc[1] += line.inventoried
            acc[2] += line.remaining
            if line.status is EstimateStatus.DEDUCTED:
                deducted.update([line.kind])
    return [
        {
            "content_kind": kind.value,
            "estimated_m3": m3_2dp(totals[kind][0]),
            "inventoried_m3": m3_2dp(totals[kind][1]),
            "remaining_estimated_m3": m3_2dp(totals[kind][2]),
            "status": "deducted" if kind in deducted else "estimated",
        }
        for kind in sorted(totals, key=lambda k: k.value)
    ]


class ExplainBoxEstimate(AssistantTool):
    def __init__(
        self,
        moves: MoveReader,
        rooms: RoomReader,
        build_plan: BuildPackingPlan,
        rules: PackingRulesRepository,
        limits: ToolLimits,
    ) -> None:
        self._moves, self._rooms, self._plan = moves, rooms, build_plan
        self._rules, self._limits = rules, limits

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            "explain_box_estimate",
            "Explica cómo se obtuvo el número de cajas de la mudanza (o de una habitación): "
            "volumen total, cajas calculadas y a comprar por tamaño, desglose del contenido "
            "estimado frente al inventariado y los supuestos (factor de llenado, margen de "
            "seguridad, nivel de contenido, versiones). Usa solo estas cifras para explicarlo.",
            input_schema(MOVE_ARG, ROOM_FILTER_ARG, LEVEL_ARG),
        )

    async def execute(self, context: ToolContext, args: Mapping[str, Any]) -> ToolResult:
        parsed = parse_args(args, MOVE_ARG, ROOM_FILTER_ARG, LEVEL_ARG)
        if isinstance(parsed, ToolFailure):
            return parsed
        level = ContentLevel(parsed.get("content_level", ContentLevel.NORMAL.value))
        loaded = await load_plan(
            self._moves,
            self._rooms,
            self._plan,
            context,
            move_id=parsed.get("move_id"),
            room_id=parsed.get("room_id"),
            level=level,
        )
        if loaded is None:  # RA-10: sin mudanzas, nada que explicar
            return ToolSuccess({"move_name": None, "other_moves_exist": False, "scope": None})
        if isinstance(loaded, ToolFailure):
            return loaded
        plan, rules = loaded.view.plan, self._rules.get_rules()
        calculated = {
            size: sum(r.boxes_by_size.get(size, 0) for r in plan.rooms) for size in BOX_ORDER
        }
        rooms = [
            {
                "room_name": loaded.room_names.get(r.room_key, clean_text(r.label)),
                "boxes_by_size": _by_size(r.boxes_by_size),
                "boxes_total": sum(r.boxes_by_size.values()),
                "fragile_boxes": r.fragile_boxes,
                "boxed_volume_m3": m3_2dp(r.content_volume),
                "outside_boxes_volume_m3": m3_2dp(r.furniture_volume),
            }
            for r in sorted(plan.rooms, key=lambda r: r.label.casefold())
        ][:MAX_ROOMS_IN_BREAKDOWN]
        data: dict[str, Any] = {
            "move_name": clean_text(loaded.scope.move.name),
            "other_moves_exist": loaded.scope.other_moves_exist,
            "scope": "room" if loaded.room is not None else "move",
            "room_name": clean_text(loaded.room.name) if loaded.room is not None else None,
            "total_volume_m3": m3_2dp(plan.total_volume),
            "boxed_volume_m3": m3_2dp(plan.boxed_volume),
            "outside_boxes_volume_m3": m3_2dp(plan.furniture_volume),
            "boxes": {
                "calculated_by_size": _by_size(calculated),
                "calculated_total": sum(calculated.values()),
                "to_buy_by_size": _by_size(plan.boxes_to_buy),
                "to_buy_total": sum(plan.boxes_to_buy.values()),
                "fragile_boxes": plan.fragile_boxes,
            },
            "breakdown": _breakdown(plan),
            "rooms": rooms,
            "rooms_without_objects": sorted(clean_text(r.name) for r in loaded.view.omitted_rooms),
            "pending_review": {
                "count": plan.provisional_count,
                "volume_m3": m3_2dp(plan.provisional_volume),
            },
            "warnings": sorted(w.value for w in plan.warnings),
            "assumptions": {
                "content_level": plan.content_level.value,
                "level_multiplier": f"{rules.level_multipliers[plan.content_level].normalize():f}",
                "fill_factor": f"{rules.fill_factor.normalize():f}",
                "safety_margin": f"{rules.safety_margin.normalize():f}",
                "box_volume_m3": {s.value: m3_2dp(rules.boxes[s].volume_m3) for s in BOX_ORDER},
                "usable_capacity_m3": {
                    s.value: m3_2dp(rules.boxes[s].volume_m3 * rules.fill_factor) for s in BOX_ORDER
                },
                "rules_version": plan.rules_version,
                "catalog_version": plan.catalog_version,
            },
            "method": method_notes(rules, plan.content_level),
        }
        return ToolSuccess(data)
