from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from moveeasy.application.build_packing_plan import BuildPackingPlan
from moveeasy.application.generate_box_labels import GenerateBoxLabels, LabelFilters
from moveeasy.application.inventory import (
    CreateMove,
    CreateRoom,
    DeleteMove,
    GetMove,
    ListMoves,
    UpdateMove,
)
from moveeasy.domain.enums import ContentLevel
from moveeasy.interfaces.api.dependencies import (
    CurrentUserId,
    enforce_box_labels_limit,
    enforce_write_user_limit,
    get_build_packing_plan,
    get_create_move,
    get_create_room,
    get_current_user_id,
    get_delete_move,
    get_generate_box_labels,
    get_get_move,
    get_list_moves,
    get_update_move,
)
from moveeasy.interfaces.api.inventory_schemas import (
    CreateMoveRequest,
    CreateRoomRequest,
    MoveDetailResponse,
    MoveResponse,
    RoomResponse,
    UpdateMoveRequest,
)
from moveeasy.interfaces.api.label_schemas import BoxLabelsQuery, download_headers
from moveeasy.interfaces.api.plan_schemas import PackingPlanResponse
from moveeasy.interfaces.api.schemas import ErrorResponse

# Privado por defecto (spec 03, RN-7): la autenticación se resuelve ANTES que el cuerpo
router = APIRouter(
    prefix="/api/v1/moves", tags=["moves"], dependencies=[Depends(get_current_user_id)]
)
_WRITE = [Depends(enforce_write_user_limit)]  # RN-13: 60/min por usuario en las escrituras

_ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse, "description": text}
    for code, text in {
        401: "UNAUTHORIZED",
        404: "NOT_FOUND (también los recursos de otro usuario)",
        409: "RESOURCE_LIMIT_REACHED",
        422: "VALIDATION_ERROR",
        429: "RATE_LIMITED",
    }.items()
}


@router.get("", response_model=list[MoveResponse], responses=_ERRORS)
async def list_moves(
    user_id: CurrentUserId, use_case: Annotated[ListMoves, Depends(get_list_moves)]
) -> list[MoveResponse]:
    return [MoveResponse.from_move(m) for m in await use_case.execute(user_id)]


@router.post(
    "", status_code=201, response_model=MoveResponse, responses=_ERRORS, dependencies=_WRITE
)
async def create_move(
    body: CreateMoveRequest,
    user_id: CurrentUserId,
    use_case: Annotated[CreateMove, Depends(get_create_move)],
) -> MoveResponse:
    return MoveResponse.from_move(await use_case.execute(user_id, body.name, body.move_date))


@router.get("/{move_id:uuid}", response_model=MoveDetailResponse, responses=_ERRORS)
async def get_move(
    move_id: UUID, user_id: CurrentUserId, use_case: Annotated[GetMove, Depends(get_get_move)]
) -> MoveDetailResponse:
    return MoveDetailResponse.from_detail(await use_case.execute(user_id, move_id))


@router.patch(
    "/{move_id:uuid}", response_model=MoveResponse, responses=_ERRORS, dependencies=_WRITE
)
async def update_move(
    move_id: UUID,
    body: UpdateMoveRequest,
    user_id: CurrentUserId,
    use_case: Annotated[UpdateMove, Depends(get_update_move)],
) -> MoveResponse:
    return MoveResponse.from_move(await use_case.execute(user_id, move_id, body.changes()))


@router.delete("/{move_id:uuid}", status_code=204, responses=_ERRORS, dependencies=_WRITE)
async def delete_move(
    move_id: UUID, user_id: CurrentUserId, use_case: Annotated[DeleteMove, Depends(get_delete_move)]
) -> Response:
    await use_case.execute(user_id, move_id)
    return Response(status_code=204)


@router.post(
    "/{move_id:uuid}/rooms",
    status_code=201,
    response_model=RoomResponse,
    responses=_ERRORS,
    dependencies=_WRITE,
)
async def create_room(
    move_id: UUID,
    body: CreateRoomRequest,
    user_id: CurrentUserId,
    use_case: Annotated[CreateRoom, Depends(get_create_room)],
) -> RoomResponse:
    room = await use_case.execute(user_id, move_id, body.name, body.room_type)
    return RoomResponse.from_room(room)


@router.get("/{move_id:uuid}/packing-plan", response_model=PackingPlanResponse, responses=_ERRORS)
async def packing_plan(
    move_id: UUID,
    user_id: CurrentUserId,
    use_case: Annotated[BuildPackingPlan, Depends(get_build_packing_plan)],
    room_id: Annotated[UUID | None, Query()] = None,
    content_level: Annotated[ContentLevel, Query()] = ContentLevel.NORMAL,
) -> PackingPlanResponse:
    """Plan de cajas con detalle. Se calcula bajo demanda (no se guarda); `room_id` lo acota a una
    habitación y `content_level` ajusta el contenido ESTIMADO (no los objetos inventariados)."""
    return PackingPlanResponse.from_view(
        await use_case.execute(user_id, move_id, room_id, content_level)
    )


_LABEL_ERRORS: dict[int | str, dict[str, Any]] = {
    **_ERRORS,
    200: {"content": {"application/pdf": {}}, "description": "PDF con una etiqueta por caja"},
    422: {
        "model": ErrorResponse,
        "description": "VALIDATION_ERROR, NO_BOXES_MATCH, TOO_MANY_BOXES",
    },
    500: {"model": ErrorResponse, "description": "LABEL_RENDER_FAILED"},
}


@router.get(
    "/{move_id:uuid}/box-labels.pdf",
    response_class=Response,
    responses=_LABEL_ERRORS,
    dependencies=[Depends(enforce_box_labels_limit)],  # tras autenticar (dependencia del router)
)
async def box_labels(
    move_id: UUID,
    user_id: CurrentUserId,
    query: Annotated[BoxLabelsQuery, Query()],
    use_case: Annotated[GenerateBoxLabels, Depends(get_generate_box_labels)],
) -> Response:
    """Etiquetas imprimibles de las cajas (spec 08). El PDF se genera en memoria y no se guarda;
    se calcula siempre con el inventario actual y conserva la numeración global al filtrar."""
    pdf = await use_case.execute(
        user_id,
        move_id,
        LabelFilters(query.room_id, tuple(query.box_ids)),
        query.layout,
        query.content_level,
    )
    return Response(
        content=pdf, media_type="application/pdf", headers=download_headers(query.layout)
    )
