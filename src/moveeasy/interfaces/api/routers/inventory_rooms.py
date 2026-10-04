from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from moveeasy.application.inventory import (
    AddItem,
    AddItemCommand,
    DeleteRoom,
    GetRoomDetail,
    ImportAnalysisProposal,
    UpdateRoom,
    obsolete_keys,
)
from moveeasy.application.ports import CatalogRepository
from moveeasy.interfaces.api.dependencies import (
    CurrentUserId,
    enforce_write_user_limit,
    get_add_item,
    get_catalog_repository,
    get_current_user_id,
    get_delete_room,
    get_get_room_detail,
    get_import_proposal,
    get_update_room,
)
from moveeasy.interfaces.api.inventory_schemas import (
    AddItemRequest,
    ImportItemsRequest,
    ImportResponse,
    ItemResponse,
    RoomDetailResponse,
    RoomResponse,
    UpdateRoomRequest,
)
from moveeasy.interfaces.api.schemas import ErrorResponse

# Habitaciones del inventario (spec 06). El análisis sin estado sigue en `rooms.py`.
router = APIRouter(
    prefix="/api/v1/rooms", tags=["inventory"], dependencies=[Depends(get_current_user_id)]
)
_WRITE = [Depends(enforce_write_user_limit)]

_ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse, "description": text}
    for code, text in {
        401: "UNAUTHORIZED",
        404: "NOT_FOUND (también los recursos de otro usuario)",
        409: "RESOURCE_LIMIT_REACHED",
        422: "VALIDATION_ERROR o CATALOG_KEY_UNKNOWN",
        429: "RATE_LIMITED",
    }.items()
}


@router.get("/{room_id:uuid}", response_model=RoomDetailResponse, responses=_ERRORS)
async def get_room(
    room_id: UUID,
    user_id: CurrentUserId,
    use_case: Annotated[GetRoomDetail, Depends(get_get_room_detail)],
) -> RoomDetailResponse:
    return RoomDetailResponse.from_detail(await use_case.execute(user_id, room_id))


@router.patch(
    "/{room_id:uuid}", response_model=RoomResponse, responses=_ERRORS, dependencies=_WRITE
)
async def update_room(
    room_id: UUID,
    body: UpdateRoomRequest,
    user_id: CurrentUserId,
    use_case: Annotated[UpdateRoom, Depends(get_update_room)],
) -> RoomResponse:
    return RoomResponse.from_room(await use_case.execute(user_id, room_id, body.changes()))


@router.delete("/{room_id:uuid}", status_code=204, responses=_ERRORS, dependencies=_WRITE)
async def delete_room(
    room_id: UUID, user_id: CurrentUserId, use_case: Annotated[DeleteRoom, Depends(get_delete_room)]
) -> Response:
    await use_case.execute(user_id, room_id)
    return Response(status_code=204)


@router.post(
    "/{room_id:uuid}/items",
    status_code=201,
    response_model=ItemResponse,
    responses=_ERRORS,
    dependencies=_WRITE,
)
async def add_item(
    room_id: UUID,
    body: AddItemRequest,
    user_id: CurrentUserId,
    use_case: Annotated[AddItem, Depends(get_add_item)],
    catalog: Annotated[CatalogRepository, Depends(get_catalog_repository)],
) -> ItemResponse:
    item = await use_case.execute(
        AddItemCommand(
            owner_id=user_id,
            room_id=room_id,
            catalog_key=body.catalog_key,
            name=body.name,
            quantity=body.quantity,
            category=body.category,
            fragile=body.fragile,
            boxable=body.boxable,
            notes=body.notes,
            unit_volume_m3=body.unit_volume_m3,
            dimensions=body.dimensions_cm.to_domain() if body.dimensions_cm else None,
        )
    )
    return ItemResponse.from_item(item, bool(obsolete_keys([item], catalog.get_catalog())))


@router.post(
    "/{room_id:uuid}/items/import",
    response_model=ImportResponse,
    responses=_ERRORS,
    dependencies=_WRITE,
)
async def import_items(
    room_id: UUID,
    body: ImportItemsRequest,
    user_id: CurrentUserId,
    use_case: Annotated[ImportAnalysisProposal, Depends(get_import_proposal)],
) -> ImportResponse:
    result = await use_case.execute(
        user_id, room_id, body.mode, [i.to_domain() for i in body.items]
    )
    return ImportResponse.from_result(result)
