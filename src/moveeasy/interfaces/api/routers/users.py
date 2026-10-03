from typing import Annotated, Any

from fastapi import APIRouter, Depends

from moveeasy.application.get_current_user import GetCurrentUser
from moveeasy.application.quota import GetAnalysisQuota
from moveeasy.interfaces.api.auth_schemas import UserResponse
from moveeasy.interfaces.api.dependencies import (
    CurrentUserId,
    get_analysis_quota,
    get_get_current_user,
)
from moveeasy.interfaces.api.schemas import ErrorResponse

router = APIRouter(prefix="/api/v1/users", tags=["users"])

_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse, "description": "UNAUTHORIZED"},
}


@router.get("/me", response_model=UserResponse, responses=_ERRORS)
async def me(
    user_id: CurrentUserId,
    use_case: Annotated[GetCurrentUser, Depends(get_get_current_user)],
    quota_use_case: Annotated[GetAnalysisQuota, Depends(get_analysis_quota)],
) -> UserResponse:
    # Siempre el `sub` del token: no hay ninguna ruta que reciba un id de usuario (RN-8)
    user = await use_case.execute(user_id)
    return UserResponse.from_user(user, await quota_use_case.execute(user.id))
