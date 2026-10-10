"""Presupuesto orientativo (spec 11 §7): `/api/v1/moves/{move_id}/budget...` y `/api/v1/geo/...`.

Todo es privado (dependencia del router) y el propietario sale SIEMPRE del token: ningún esquema
tiene `owner_id`. Una mudanza ajena o inexistente es un 404 como cualquier otro. Los logs no llevan
municipios, plantas ni importes (A09).
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from moveeasy.application.budget.ports import MunicipalityCatalog
from moveeasy.application.budget.use_cases import (
    ComputeBudget,
    DeleteBudgetInputs,
    GetBudgetInputs,
    SearchMunicipalities,
    UpsertBudgetInputs,
)
from moveeasy.domain.budget import StoredBudgetInputs
from moveeasy.domain.exceptions import BudgetUnavailableError, UnknownMunicipalityError
from moveeasy.domain.geo import Municipality
from moveeasy.interfaces.api.budget_schemas import (
    BudgetInputsRequest,
    BudgetInputsResponse,
    BudgetResponse,
    MunicipalityResponse,
)
from moveeasy.interfaces.api.dependencies import (
    CurrentUserId,
    enforce_budget_limit,
    enforce_budget_write_limit,
    enforce_municipalities_limit,
    get_compute_budget,
    get_current_user_id,
    get_delete_budget_inputs,
    get_get_budget_inputs,
    get_search_municipalities,
    get_upsert_budget_inputs,
)
from moveeasy.interfaces.api.schemas import ErrorResponse

router = APIRouter(
    prefix="/api/v1/moves/{move_id:uuid}/budget",
    tags=["budget"],
    dependencies=[Depends(get_current_user_id)],
)
geo_router = APIRouter(
    prefix="/api/v1/geo", tags=["geo"], dependencies=[Depends(get_current_user_id)]
)

_ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse, "description": text}
    for code, text in {
        401: "UNAUTHORIZED",
        404: "NOT_FOUND (también mudanzas de otro usuario) o BUDGET_INPUTS_NOT_FOUND",
        409: "NO_INVENTORY",
        422: "VALIDATION_ERROR, UNKNOWN_MUNICIPALITY o ESTIMATE_NOT_SUPPORTED",
        429: "RATE_LIMITED",
        503: "BUDGET_UNAVAILABLE",
    }.items()
}


def _inputs_response(request: Request, stored: StoredBudgetInputs) -> BudgetInputsResponse:
    """Añade los nombres de los municipios (si el catálogo aún los conoce)."""
    catalog: MunicipalityCatalog = request.app.state.municipality_catalog

    def find(code: str) -> Municipality | None:
        try:
            return catalog.get(code)
        except (UnknownMunicipalityError, BudgetUnavailableError):
            return None

    i = stored.inputs
    return BudgetInputsResponse.from_stored(
        stored, find(i.origin_municipality), find(i.destination_municipality)
    )


@router.put(
    "/inputs",
    response_model=BudgetInputsResponse,
    responses={
        **_ERRORS,
        201: {"model": BudgetInputsResponse, "description": "Entradas creadas"},
    },
    dependencies=[Depends(enforce_budget_write_limit)],
)
async def upsert_inputs(
    move_id: UUID,
    body: BudgetInputsRequest,
    request: Request,
    user_id: CurrentUserId,
    response: Response,
    use_case: Annotated[UpsertBudgetInputs, Depends(get_upsert_budget_inputs)],
) -> BudgetInputsResponse:
    outcome = await use_case.execute(user_id, move_id, body.to_domain())
    response.status_code = 201 if outcome.created else 200
    return _inputs_response(request, outcome.stored)


@router.get("/inputs", response_model=BudgetInputsResponse, responses=_ERRORS)
async def get_inputs(
    move_id: UUID,
    request: Request,
    user_id: CurrentUserId,
    use_case: Annotated[GetBudgetInputs, Depends(get_get_budget_inputs)],
) -> BudgetInputsResponse:
    return _inputs_response(request, await use_case.execute(user_id, move_id))


@router.delete(
    "/inputs",
    status_code=204,
    responses=_ERRORS,
    dependencies=[Depends(enforce_budget_write_limit)],
)
async def delete_inputs(
    move_id: UUID,
    user_id: CurrentUserId,
    use_case: Annotated[DeleteBudgetInputs, Depends(get_delete_budget_inputs)],
) -> Response:
    await use_case.execute(user_id, move_id)
    return Response(status_code=204)


@router.get(
    "",
    response_model=BudgetResponse,
    responses=_ERRORS,
    dependencies=[Depends(enforce_budget_limit)],
    summary="Calcula el presupuesto orientativo desde el plan actual (no se guarda ni se cachea)",
)
async def get_budget(
    move_id: UUID,
    user_id: CurrentUserId,
    use_case: Annotated[ComputeBudget, Depends(get_compute_budget)],
    response: Response,
) -> BudgetResponse:
    response.headers["Cache-Control"] = "no-store"
    return BudgetResponse.from_result(await use_case.execute(user_id, move_id))


@geo_router.get(
    "/municipalities",
    response_model=list[MunicipalityResponse],
    responses=_ERRORS,
    dependencies=[Depends(enforce_municipalities_limit)],
)
async def search_municipalities(
    use_case: Annotated[SearchMunicipalities, Depends(get_search_municipalities)],
    q: Annotated[str, Query(max_length=200)] = "",
    limit: Annotated[int, Query(ge=1, le=50)] = 8,
) -> list[MunicipalityResponse]:
    """Autocompletado (2 a 60 caracteres tras normalizar; hasta 10 resultados). Sin `q`, la lista
    desplegable de municipios del catálogo (hasta 50, los más poblados primero)."""
    return [MunicipalityResponse.from_domain(m) for m in use_case.execute(q, limit)]
