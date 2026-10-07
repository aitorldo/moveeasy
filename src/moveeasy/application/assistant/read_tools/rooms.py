"""`list_rooms` y `get_room_objects` (spec 07b §6): solo lectura y siempre filtradas por usuario."""

from collections.abc import Mapping
from typing import Any

from moveeasy.application.assistant.read_tools.support import (
    Arg,
    ToolLimits,
    clean_text,
    input_schema,
    m3_2dp,
    m3_exact,
    not_found,
    parse_args,
    resolve_move,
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
from moveeasy.application.ports import ItemReader, MoveReader, RoomReader
from moveeasy.domain.enums import ItemSource
from moveeasy.domain.inventory import Move

MOVE_ARG = Arg(
    "move_id",
    "uuid",
    "Identificador de la mudanza. Opcional: si no se indica se usa la mudanza que el usuario está "
    "viendo o, si no hay, la última que modificó.",
)
ROOM_ARG = Arg(
    "room_id",
    "uuid",
    "Identificador de la habitación (el que devuelve list_rooms).",
    required=True,
)
SOURCES = {ItemSource.AI: "detected", ItemSource.MANUAL: "manual"}


def _scope_fields(move: Move, other_moves_exist: bool) -> dict[str, Any]:
    return {"move_name": clean_text(move.name), "other_moves_exist": other_moves_exist}


class ListRooms(AssistantTool):
    def __init__(self, moves: MoveReader, rooms: RoomReader, limits: ToolLimits) -> None:
        self._moves, self._rooms, self._limits = moves, rooms, limits

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            "list_rooms",
            "Lista las habitaciones de la mudanza del usuario con el número de objetos (líneas del "
            "inventario) y el volumen estimado en m³ de cada una. Úsala para preguntas sobre sus "
            "habitaciones.",
            input_schema(MOVE_ARG),
        )

    async def execute(self, context: ToolContext, args: Mapping[str, Any]) -> ToolResult:
        parsed = parse_args(args, MOVE_ARG)
        if isinstance(parsed, ToolFailure):
            return parsed
        scope = await resolve_move(self._moves, context, parsed.get("move_id"))
        if isinstance(scope, ToolFailure):
            return scope
        if scope is None:  # RA-10: sin mudanzas, lista vacía y sin error
            return ToolSuccess(
                {"move_name": None, "other_moves_exist": False, "rooms": []}, total=0
            )
        owner, move = context.user_id, scope.move
        rooms = await self._rooms.list_by_move(owner, move.id)
        summaries = {s.room_id: s for s in await self._rooms.summaries(owner, move.id)}
        rows = []
        for room in sorted(rooms, key=lambda r: (r.name.casefold(), str(r.id))):
            summary = summaries.get(room.id)
            rows.append(
                {
                    "room_id": str(room.id),
                    "name": clean_text(room.name),
                    "object_count": summary.item_count if summary else 0,
                    "estimated_volume_m3": m3_2dp(summary.total_volume) if summary else "0.00",
                    "pending_review": summary.pending_review if summary else 0,
                }
            )
        return success_with_list(
            lambda shown: {**_scope_fields(move, scope.other_moves_exist), "rooms": shown},
            rows,
            self._limits,
        )


class GetRoomObjects(AssistantTool):
    def __init__(
        self, moves: MoveReader, rooms: RoomReader, items: ItemReader, limits: ToolLimits
    ) -> None:
        self._moves, self._rooms, self._items, self._limits = moves, rooms, items, limits

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            "get_room_objects",
            "Devuelve los objetos de UNA habitación (nombre, categoría, cantidad, volumen en m³, "
            "si es delicado y si lo detectó la IA o lo añadió el usuario). Necesita el room_id "
            "de list_rooms.",
            input_schema(ROOM_ARG),
        )

    async def execute(self, context: ToolContext, args: Mapping[str, Any]) -> ToolResult:
        parsed = parse_args(args, ROOM_ARG)
        if isinstance(parsed, ToolFailure):
            return parsed
        owner = context.user_id
        room = await self._rooms.get(
            owner, parsed["room_id"]
        )  # filtrado por usuario en la consulta
        if room is None:  # inexistente y ajena: la misma respuesta
            return not_found
        scope = await resolve_move(self._moves, context, room.move_id)
        if scope is None or isinstance(scope, ToolFailure):
            return not_found
        items = await self._items.list_by_room(owner, room.id)
        rows = [
            {
                "name": clean_text(item.name),
                "category": item.category.value,
                "quantity": item.quantity.value,
                "unit_volume_m3": m3_exact(item.unit_volume_m3),
                "total_volume_m3": None
                if item.unit_volume_m3 is None
                else m3_2dp(item.total_volume),
                "is_fragile": item.fragile,
                "source": SOURCES[item.source],
                "needs_review": item.is_provisional,
            }
            for item in sorted(items, key=lambda i: (i.name.casefold(), str(i.id)))
        ]
        return success_with_list(
            lambda shown: {
                **_scope_fields(scope.move, scope.other_moves_exist),
                "room": {"room_id": str(room.id), "name": clean_text(room.name)},
                "objects": shown,
            },
            rows,
            self._limits,
        )
