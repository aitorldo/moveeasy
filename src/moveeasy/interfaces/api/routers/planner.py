"""Planificador de mudanza (spec 09 §6): `/api/v1/moves/{move_id}/planner...`.

Todo es privado (dependencia del router) y el propietario sale SIEMPRE del token: ningún esquema
tiene `owner_id`. Una mudanza o tarea ajena es un 404 como cualquier otro.
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from moveeasy.application.planner.items import (
    CreateCustomItem,
    DeleteCustomItem,
    GetProgress,
    ListItems,
    UpdateItemCommand,
)
from moveeasy.application.planner.items import UpdateItem as UpdateChecklistItem
from moveeasy.application.planner.planner import (
    DeletePlanner,
    GetPlanner,
    RegenerateChecklist,
    UpsertPlanner,
)
from moveeasy.domain.planner import ItemStatus, Phase, Urgency
from moveeasy.interfaces.api.dependencies import (
    CurrentUserId,
    enforce_planner_regenerate_limit,
    enforce_planner_write_limit,
    get_create_custom_item,
    get_current_user_id,
    get_delete_custom_item,
    get_delete_planner,
    get_get_planner,
    get_list_checklist_items,
    get_planner_progress,
    get_regenerate_checklist,
    get_update_checklist_item,
    get_upsert_planner,
)
from moveeasy.interfaces.api.planner_schemas import (
    PlannerItemCreateRequest,
    PlannerItemResponse,
    PlannerItemUpdateRequest,
    PlannerProgressResponse,
    PlannerResponse,
    PlannerUpsertRequest,
    PlannerUpsertResponse,
)
from moveeasy.interfaces.api.schemas import ErrorResponse

router = APIRouter(
    prefix="/api/v1/moves/{move_id:uuid}/planner",
    tags=["planner"],
    dependencies=[Depends(get_current_user_id)],
)
_WRITE = [Depends(enforce_planner_write_limit)]
_HEAVY = [Depends(enforce_planner_regenerate_limit)]  # leen el plan de cajas

_ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse, "description": text}
    for code, text in {
        401: "UNAUTHORIZED",
        404: "NOT_FOUND (también mudanzas y tareas de otro usuario) o PLANNER_NOT_FOUND",
        409: "VERSION_CONFLICT o LIMIT_REACHED",
        422: "VALIDATION_ERROR, INVALID_MOVE_DATE, INVALID_DUE_DATE o TEMPLATE_ITEM_NOT_DELETABLE",
        429: "RATE_LIMITED",
    }.items()
}


@router.put(
    "",
    response_model=PlannerUpsertResponse,
    responses={
        **_ERRORS,
        201: {"model": PlannerUpsertResponse, "description": "Planificador creado"},
    },
    dependencies=_HEAVY,
)
async def upsert_planner(
    move_id: UUID,
    body: PlannerUpsertRequest,
    user_id: CurrentUserId,
    response: Response,
    use_case: Annotated[UpsertPlanner, Depends(get_upsert_planner)],
    dry_run: Annotated[bool, Query()] = False,
) -> PlannerUpsertResponse:
    """Crea o actualiza fecha y perfil y reconcilia el checklist. En una actualización exige
    `expected_version`. Con `dry_run=true` solo calcula el efecto (cuántas tareas se añaden, cambian
    o quitan) para el diálogo de confirmación; no guarda nada."""
    outcome = await use_case.execute(
        user_id, move_id, body.move_date, body.profile.to_domain(), body.expected_version,
        dry_run=dry_run,
    )  # fmt: skip
    response.status_code = 201 if outcome.created and outcome.applied else 200
    return PlannerUpsertResponse.from_outcome(outcome)


@router.get("", response_model=PlannerResponse, responses=_ERRORS)
async def get_planner(
    move_id: UUID, user_id: CurrentUserId, use_case: Annotated[GetPlanner, Depends(get_get_planner)]
) -> PlannerResponse:
    return PlannerResponse.from_planner(await use_case.execute(user_id, move_id))


@router.delete("", status_code=204, responses=_ERRORS, dependencies=_WRITE)
async def delete_planner(
    move_id: UUID,
    user_id: CurrentUserId,
    use_case: Annotated[DeletePlanner, Depends(get_delete_planner)],
) -> Response:
    await use_case.execute(user_id, move_id)
    return Response(status_code=204)


@router.get("/items", response_model=list[PlannerItemResponse], responses=_ERRORS)
async def list_items(
    move_id: UUID,
    user_id: CurrentUserId,
    use_case: Annotated[ListItems, Depends(get_list_checklist_items)],
    phase: Annotated[Phase | None, Query()] = None,
    status: Annotated[ItemStatus | None, Query()] = None,
    urgency: Annotated[Urgency | None, Query()] = None,
) -> list[PlannerItemResponse]:
    views = await use_case.execute(user_id, move_id, phase=phase, status=status, urgency=urgency)
    return [PlannerItemResponse.from_view(v) for v in views]


@router.patch(
    "/items/{item_id:uuid}",
    response_model=PlannerItemResponse,
    responses=_ERRORS,
    dependencies=_WRITE,
)
async def update_item(
    move_id: UUID,
    item_id: UUID,
    body: PlannerItemUpdateRequest,
    user_id: CurrentUserId,
    use_case: Annotated[UpdateChecklistItem, Depends(get_update_checklist_item)],
) -> PlannerItemResponse:
    command = UpdateItemCommand(body.status, body.note, body.due_date, body.reset_due_date)
    return PlannerItemResponse.from_view(await use_case.execute(user_id, move_id, item_id, command))


@router.post(
    "/items",
    status_code=201,
    response_model=PlannerItemResponse,
    responses=_ERRORS,
    dependencies=_WRITE,
)
async def create_item(
    move_id: UUID,
    body: PlannerItemCreateRequest,
    user_id: CurrentUserId,
    use_case: Annotated[CreateCustomItem, Depends(get_create_custom_item)],
) -> PlannerItemResponse:
    view = await use_case.execute(user_id, move_id, body.title, body.due_date, body.note)
    return PlannerItemResponse.from_view(view)


@router.delete("/items/{item_id:uuid}", status_code=204, responses=_ERRORS, dependencies=_WRITE)
async def delete_item(
    move_id: UUID,
    item_id: UUID,
    user_id: CurrentUserId,
    use_case: Annotated[DeleteCustomItem, Depends(get_delete_custom_item)],
) -> Response:
    await use_case.execute(user_id, move_id, item_id)
    return Response(status_code=204)


@router.post(
    "/regenerate", response_model=PlannerUpsertResponse, responses=_ERRORS, dependencies=_HEAVY
)
async def regenerate(
    move_id: UUID,
    user_id: CurrentUserId,
    use_case: Annotated[RegenerateChecklist, Depends(get_regenerate_checklist)],
) -> PlannerUpsertResponse:
    """Reconcilia con el catálogo y los hechos actuales del plan de cajas."""
    return PlannerUpsertResponse.from_outcome(await use_case.execute(user_id, move_id))


@router.get("/progress", response_model=PlannerProgressResponse, responses=_ERRORS)
async def progress(
    move_id: UUID,
    user_id: CurrentUserId,
    use_case: Annotated[GetProgress, Depends(get_planner_progress)],
) -> PlannerProgressResponse:
    view = await use_case.execute(user_id, move_id)
    return PlannerProgressResponse.from_progress(view.progress, view.next_pending)
