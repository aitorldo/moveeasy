"""Soporte común de las herramientas de cajas (spec 07b §6, D-B2, D-B14, D-B15).

Las cajas NO están persistidas: se derivan del inventario con `BuildPackingPlan`, el mismo caso de
uso que la pantalla del plan, así que ninguna cifra se recalcula aquí (D4).
"""

from dataclasses import dataclass
from uuid import UUID

from moveeasy.application.assistant.read_tools.support import (
    Arg,
    MoveScope,
    clean_text,
    not_found,
    resolve_move,
)
from moveeasy.application.assistant.tools import (
    ToolContext,
    ToolFailure,
    ToolFailureCode,
)
from moveeasy.application.build_packing_plan import BuildPackingPlan, PackingPlanView
from moveeasy.application.errors import ResourceNotFoundError
from moveeasy.application.ports import MoveReader, RoomReader
from moveeasy.domain.box_allocation import BOX_ORDER, PlanBox
from moveeasy.domain.enums import BoxSize, ContentLevel
from moveeasy.domain.exceptions import PlanTooLargeError
from moveeasy.domain.inventory import Room

SIZE_LABELS = {BoxSize.PEQUENA: "Pequeña", BoxSize.MEDIANA: "Mediana", BoxSize.GRANDE: "Grande"}
PLAN_TOO_LARGE = ToolFailure(
    ToolFailureCode.UNAVAILABLE, "El plan de cajas es demasiado grande para consultarlo."
)

LEVEL_ARG = Arg(
    "content_level",
    "enum",
    "Nivel de contenido del plan de cajas. Opcional: por defecto «normal», el que muestra la "
    "pantalla del plan.",
    choices=tuple(level.value for level in ContentLevel),
)
MOVE_ARG = Arg(
    "move_id",
    "uuid",
    "Identificador de la mudanza. Opcional: por defecto la que el usuario está viendo o la última "
    "que modificó.",
)
ROOM_FILTER_ARG = Arg(
    "room_id", "uuid", "Identificador de la habitación (de list_rooms). Opcional: filtra por ella."
)


def box_label(box: PlanBox) -> str:
    """«Pequeña n.º 1» a partir del id estable `{habitación}-{tamaño}-{n}` (como la pantalla)."""
    number = box.id.rsplit("-", 1)[-1]
    return f"{SIZE_LABELS[box.size]} n.º {number}"


def box_sort_key(box: PlanBox, room_name: str) -> tuple[str, int, int]:
    return (room_name.casefold(), BOX_ORDER.index(box.size), int(box.id.rsplit("-", 1)[-1]))


@dataclass(frozen=True)
class LoadedPlan:
    scope: MoveScope
    view: PackingPlanView
    level: ContentLevel
    room_names: dict[str, str]  # room_key (UUID en texto) -> nombre limpio
    room: Room | None  # la habitación pedida, si se filtró por una


async def load_plan(
    moves: MoveReader,
    rooms: RoomReader,
    build_plan: BuildPackingPlan,
    context: ToolContext,
    *,
    move_id: UUID | None,
    room_id: UUID | None,
    level: ContentLevel,
) -> LoadedPlan | None | ToolFailure:
    """Resuelve mudanza y habitación SIEMPRE por propietario y calcula el plan con el caso de uso
    existente. `None`: el usuario no tiene mudanzas (lista vacía, RA-10). Inexistente y ajeno →
    `not_found` indistinguibles."""
    owner = context.user_id
    room: Room | None = None
    if room_id is not None:
        room = await rooms.get(owner, room_id)
        if room is None or (move_id is not None and move_id != room.move_id):
            return not_found
        move_id = room.move_id
    scope = await resolve_move(moves, context, move_id)
    if scope is None or isinstance(scope, ToolFailure):
        return scope
    try:
        view = await build_plan.execute(owner, scope.move.id, room_id, level)
    except ResourceNotFoundError:
        return not_found
    except PlanTooLargeError:
        return PLAN_TOO_LARGE
    names = {str(r.id): clean_text(r.name) for r in await rooms.list_by_move(owner, scope.move.id)}
    return LoadedPlan(scope, view, level, names, room)
