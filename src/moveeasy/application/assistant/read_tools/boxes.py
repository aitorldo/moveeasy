"""`list_boxes`, `get_box_contents` y `list_fragile_items` (spec 07b §6): solo lectura.

Las cajas se derivan con `BuildPackingPlan` (D-B2); aquí solo se presentan.
"""

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from moveeasy.application.assistant.read_tools.plan import (
    LEVEL_ARG,
    MOVE_ARG,
    ROOM_FILTER_ARG,
    LoadedPlan,
    box_label,
    box_sort_key,
    load_plan,
)
from moveeasy.application.assistant.read_tools.support import (
    Arg,
    ToolLimits,
    clean_text,
    input_schema,
    m3_2dp,
    not_found,
    parse_args,
    success_with_list,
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
from moveeasy.application.ports import ItemReader, MoveReader, RoomReader
from moveeasy.domain.box_allocation import PlanBox
from moveeasy.domain.enums import ContentLevel

BOX_ARG = Arg(
    "box_id",
    "box_id",
    "Identificador de la caja (el que devuelve list_boxes). Puede dejar de existir si el usuario "
    "edita su inventario.",
    required=True,
)
MAX_EMPTY_ROOMS = 10


def _level(parsed: Mapping[str, Any]) -> ContentLevel:
    return ContentLevel(parsed.get("content_level", ContentLevel.NORMAL.value))


def _scope_fields(loaded: LoadedPlan) -> dict[str, Any]:
    return {
        "move_name": clean_text(loaded.scope.move.name),
        "other_moves_exist": loaded.scope.other_moves_exist,
        "content_level": loaded.level.value,
    }


def _empty() -> ToolSuccess:
    return ToolSuccess({"move_name": None, "other_moves_exist": False, "boxes": []}, total=0)


def packing_notes(box: PlanBox) -> list[str]:
    """Notas de distribución DETERMINISTAS (D-B4) generadas solo con los datos de la caja."""
    notes: list[str] = []
    if box.fragile:
        notes.append("Caja delicada: solo lleva objetos frágiles y no se mezclan con otros.")
    fill = str(box.fill_percent).replace(".", ",")
    notes.append(
        f"Llenado: {fill} % de la capacidad útil ({m3_2dp(box.used_volume)} de "
        f"{m3_2dp(box.capacity)} m³)."
    )
    if box.has_provisional:
        notes.append("Contiene objetos pendientes de revisar: su volumen es provisional.")
    estimated = sum(1 for line in box.lines if line.estimated)
    if estimated == 0:
        notes.append("Todo el contenido está inventariado.")
    elif estimated == len(box.lines):
        notes.append("Todo el contenido es estimado (no está inventariado).")
    else:
        notes.append(
            f"Parte del contenido es estimado: {estimated} de {len(box.lines)} líneas no están "
            "inventariadas."
        )
    return notes


class ListBoxes(AssistantTool):
    def __init__(
        self, moves: MoveReader, rooms: RoomReader, build_plan: BuildPackingPlan, limits: ToolLimits
    ) -> None:
        self._moves, self._rooms, self._plan, self._limits = moves, rooms, build_plan, limits

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            "list_boxes",
            "Lista las cajas del plan de la mudanza (tamaño, habitación, nº de líneas de contenido "
            "y si es una caja delicada), opcionalmente de una sola habitación. Las cajas se "
            "calculan a partir del inventario del usuario.",
            input_schema(MOVE_ARG, ROOM_FILTER_ARG, LEVEL_ARG),
        )

    async def execute(self, context: ToolContext, args: Mapping[str, Any]) -> ToolResult:
        parsed = parse_args(args, MOVE_ARG, ROOM_FILTER_ARG, LEVEL_ARG)
        if isinstance(parsed, ToolFailure):
            return parsed
        loaded = await load_plan(
            self._moves,
            self._rooms,
            self._plan,
            context,
            move_id=parsed.get("move_id"),
            room_id=parsed.get("room_id"),
            level=_level(parsed),
        )
        if loaded is None:
            return _empty()
        if isinstance(loaded, ToolFailure):
            return loaded
        rows = []
        for room_plan in loaded.view.plan.rooms:
            name = loaded.room_names.get(room_plan.room_key, "")
            for box in room_plan.boxes:
                rows.append(
                    (
                        box_sort_key(box, name),
                        {
                            "box_id": box.id,
                            "label": box_label(box),
                            "size": box.size.value,
                            "room_name": name,
                            "item_count": len(box.lines),
                            "has_fragile": box.fragile,
                        },
                    )
                )
        ordered = [row for _, row in sorted(rows, key=lambda pair: pair[0])]
        empty_rooms = sorted(clean_text(r.name) for r in loaded.view.omitted_rooms)
        return success_with_list(
            lambda shown: {
                **_scope_fields(loaded),
                "boxes": shown,
                "rooms_without_objects": empty_rooms[:MAX_EMPTY_ROOMS],
            },
            ordered,
            self._limits,
        )


class GetBoxContents(AssistantTool):
    def __init__(
        self, moves: MoveReader, rooms: RoomReader, build_plan: BuildPackingPlan, limits: ToolLimits
    ) -> None:
        self._moves, self._rooms, self._plan, self._limits = moves, rooms, build_plan, limits

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            "get_box_contents",
            "Devuelve el contenido de UNA caja (objetos y cantidades, llenado) y notas de "
            "distribución. Necesita el box_id de list_boxes y el mismo content_level con el que se "
            "listó.",
            input_schema(BOX_ARG, MOVE_ARG, LEVEL_ARG),
        )

    async def execute(self, context: ToolContext, args: Mapping[str, Any]) -> ToolResult:
        parsed = parse_args(args, BOX_ARG, MOVE_ARG, LEVEL_ARG)
        if isinstance(parsed, ToolFailure):
            return parsed
        box_id: str = parsed["box_id"]
        room_id = UUID(box_id[:36])  # el id de la caja empieza por el de su habitación
        loaded = await load_plan(
            self._moves,
            self._rooms,
            self._plan,
            context,
            move_id=parsed.get("move_id"),
            room_id=room_id,
            level=_level(parsed),
        )
        if loaded is None:
            return not_found
        if isinstance(loaded, ToolFailure):
            return loaded
        box = next((b for rp in loaded.view.plan.rooms for b in rp.boxes if b.id == box_id), None)
        if box is None:  # la caja ya no existe (se cambió el inventario) o nunca existió
            return not_found
        lines = sorted(box.lines, key=lambda ln: (ln.estimated, ln.label.casefold()))
        items = [
            {
                "name": clean_text(line.label),
                "quantity": line.quantity,
                "is_fragile": line.fragile,
                "is_estimated": line.estimated,
                "is_provisional": line.provisional,
            }
            for line in lines
        ]
        return success_with_list(
            lambda shown: {
                **_scope_fields(loaded),
                "box": {
                    "box_id": box.id,
                    "label": box_label(box),
                    "size": box.size.value,
                    "room_name": loaded.room_names.get(box.room_key, ""),
                    "fill_percent": str(box.fill_percent),
                    "used_volume_m3": m3_2dp(box.used_volume),
                    "capacity_m3": m3_2dp(box.capacity),
                },
                "items": shown,
                "packing_notes": packing_notes(box),
            },
            items,
            self._limits,
        )


class ListFragileItems(AssistantTool):
    def __init__(
        self,
        moves: MoveReader,
        rooms: RoomReader,
        items: ItemReader,
        build_plan: BuildPackingPlan,
        limits: ToolLimits,
    ) -> None:
        self._moves, self._rooms, self._items = moves, rooms, items
        self._plan, self._limits = build_plan, limits

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            "list_fragile_items",
            "Lista los objetos delicados (frágiles) del usuario, la habitación donde están y la "
            "caja en la que van si ya está asignada.",
            input_schema(MOVE_ARG, ROOM_FILTER_ARG, LEVEL_ARG),
        )

    async def execute(self, context: ToolContext, args: Mapping[str, Any]) -> ToolResult:
        parsed = parse_args(args, MOVE_ARG, ROOM_FILTER_ARG, LEVEL_ARG)
        if isinstance(parsed, ToolFailure):
            return parsed
        loaded = await load_plan(
            self._moves,
            self._rooms,
            self._plan,
            context,
            move_id=parsed.get("move_id"),
            room_id=parsed.get("room_id"),
            level=_level(parsed),
        )
        if loaded is None:
            return ToolSuccess(
                {"move_name": None, "other_moves_exist": False, "items": []}, total=0
            )
        if isinstance(loaded, ToolFailure):
            return loaded
        owner, move = context.user_id, loaded.scope.move
        stored = (
            await self._items.list_by_room(owner, loaded.room.id)
            if loaded.room is not None
            else await self._items.list_by_move(owner, move.id)
        )
        labels: dict[str, list[str]] = {}
        for room_plan in loaded.view.plan.rooms:
            for box in room_plan.boxes:
                for line in box.lines:
                    if line.item_id is not None and box_label(box) not in labels.get(
                        line.item_id, []
                    ):
                        labels.setdefault(line.item_id, []).append(box_label(box))
        rows = [
            (
                (
                    loaded.room_names.get(str(item.room_id), "").casefold(),
                    item.name.casefold(),
                    str(item.id),
                ),
                {
                    "name": clean_text(item.name),
                    "quantity": item.quantity.value,
                    "room_name": loaded.room_names.get(str(item.room_id), ""),
                    "box_label": ", ".join(labels[str(item.id)])
                    if str(item.id) in labels
                    else None,
                },
            )
            for item in stored
            if item.fragile
        ]
        ordered = [row for _, row in sorted(rows, key=lambda pair: pair[0])]
        return success_with_list(
            lambda shown: {**_scope_fields(loaded), "items": shown}, ordered, self._limits
        )
