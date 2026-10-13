"""Datos compartidos de la mudanza (spec 13 §5): `/api/v1/moves/{move_id}/profile`.

Todo es privado (dependencia del router) y el propietario sale SIEMPRE del token: una mudanza ajena
o inexistente es un 404 como cualquier otra. Los logs no llevan municipios, plantas ni fechas (A09).
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from moveeasy.application.budget.ports import MunicipalityCatalog
from moveeasy.application.profile.use_cases import GetMoveProfile, UpdateMoveProfile
from moveeasy.domain.exceptions import BudgetUnavailableError, UnknownMunicipalityError
from moveeasy.domain.move_profile import MoveProfile
from moveeasy.interfaces.api.budget_schemas import MunicipalityResponse
from moveeasy.interfaces.api.dependencies import (
    CurrentUserId,
    enforce_write_user_limit,
    get_current_user_id,
    get_get_move_profile,
    get_update_move_profile,
)
from moveeasy.interfaces.api.profile_schemas import ProfilePatchRequest, ProfileResponse
from moveeasy.interfaces.api.schemas import ErrorResponse

router = APIRouter(
    prefix="/api/v1/moves/{move_id:uuid}/profile",
    tags=["profile"],
    dependencies=[Depends(get_current_user_id)],
)

_ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse, "description": text}
    for code, text in {
        401: "UNAUTHORIZED",
        404: "NOT_FOUND (también mudanzas de otro usuario)",
        422: "VALIDATION_ERROR, INVALID_MOVE_DATE, UNKNOWN_MUNICIPALITY o INVALID_SCENARIO",
        429: "RATE_LIMITED",
    }.items()
}


def _response(request: Request, move_id: UUID, profile: MoveProfile) -> ProfileResponse:
    """Añade los nombres de los municipios (si el catálogo aún los conoce)."""
    catalog: MunicipalityCatalog = request.app.state.municipality_catalog

    def find(code: str | None) -> MunicipalityResponse | None:
        if code is None:
            return None
        try:
            return MunicipalityResponse.from_domain(catalog.get(code))
        except (UnknownMunicipalityError, BudgetUnavailableError):
            return None

    return ProfileResponse.from_domain(
        move_id,
        profile,
        find(profile.origin.municipality),
        find(profile.destination.municipality),
    )


@router.get("", response_model=ProfileResponse, responses=_ERRORS)
async def get_profile(
    move_id: UUID,
    request: Request,
    user_id: CurrentUserId,
    use_case: Annotated[GetMoveProfile, Depends(get_get_move_profile)],
) -> ProfileResponse:
    """Perfil resuelto con las fuentes antiguas como respaldo. Funciona aunque nunca se haya
    guardado nada."""
    return _response(request, move_id, await use_case.execute(user_id, move_id))


@router.patch(
    "",
    response_model=ProfileResponse,
    responses=_ERRORS,
    dependencies=[Depends(enforce_write_user_limit)],
)
async def patch_profile(
    move_id: UUID,
    body: ProfilePatchRequest,
    request: Request,
    user_id: CurrentUserId,
    use_case: Annotated[UpdateMoveProfile, Depends(get_update_move_profile)],
) -> ProfileResponse:
    """Cambio parcial. `move_date` escribe en la mudanza y un `null` borra el campo. Ojo: si el
    campo borrado tiene un valor antiguo en el presupuesto o el planificador, vuelve a salir de
    ahí."""
    profile = await use_case.execute(user_id, move_id, body.changes())
    return _response(request, move_id, profile)
