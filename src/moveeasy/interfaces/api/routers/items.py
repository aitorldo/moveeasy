from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from moveeasy.application.inventory import DeleteItem, UpdateItem, UpdateItemCommand, obsolete_keys
from moveeasy.application.ports import CatalogRepository
from moveeasy.interfaces.api.dependencies import (
    CurrentUserId,
    enforce_write_user_limit,
    get_catalog_repository,
    get_current_user_id,
    get_delete_item,
    get_update_item,
)
from moveeasy.interfaces.api.inventory_schemas import ItemResponse, UpdateItemRequest
from moveeasy.interfaces.api.schemas import ErrorResponse

router = APIRouter(
    prefix="/api/v1/items", tags=["inventory"], dependencies=[Depends(get_current_user_id)]
)
_WRITE = [Depends(enforce_write_user_limit)]

_ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse, "description": text}
    for code, text in {
        401: "UNAUTHORIZED",
        404: "NOT_FOUND (también los recursos de otro usuario)",
        422: "VALIDATION_ERROR, CATALOG_KEY_UNKNOWN o ITEM_NOT_RESOLVABLE",
        429: "RATE_LIMITED",
    }.items()
}


@router.patch(
    "/{item_id:uuid}",
    response_model=ItemResponse,
    responses={**_ERRORS, 204: {"description": "Acción `discard`: el objeto se borró"}},
    dependencies=_WRITE,
)
async def update_item(
    item_id: UUID,
    body: UpdateItemRequest,
    user_id: CurrentUserId,
    use_case: Annotated[UpdateItem, Depends(get_update_item)],
    catalog: Annotated[CatalogRepository, Depends(get_catalog_repository)],
) -> Response | ItemResponse:
    """Edita un objeto o lo resuelve (`action`): `assign_catalog`, `accept_custom` o `discard`."""
    item = await use_case.execute(
        UpdateItemCommand(
            owner_id=user_id,
            item_id=item_id,
            changes=body.changes(),
            action=body.action,
            catalog_key=body.catalog_key,
        )
    )
    if item is None:  # `discard`
        return Response(status_code=204)
    return ItemResponse.from_item(item, bool(obsolete_keys([item], catalog.get_catalog())))


@router.delete("/{item_id:uuid}", status_code=204, responses=_ERRORS, dependencies=_WRITE)
async def delete_item(
    item_id: UUID, user_id: CurrentUserId, use_case: Annotated[DeleteItem, Depends(get_delete_item)]
) -> Response:
    await use_case.execute(user_id, item_id)
    return Response(status_code=204)
