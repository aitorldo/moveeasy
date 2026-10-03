from typing import Annotated, Any

from fastapi import APIRouter, Depends

from moveeasy.application.get_current_user import GetCurrentUser
from moveeasy.interfaces.api.auth_schemas import UserResponse
from moveeasy.interfaces.api.dependencies import CurrentUserId, get_get_current_user
from moveeasy.interfaces.api.schemas import ErrorResponse

router = APIRouter(prefix="/api/v1/users", tags=["users"])

_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse, "description": "UNAUTHORIZED"},
}


@router.get("/me", response_model=UserResponse, responses=_ERRORS)
async def me(
    user_id: CurrentUserId, use_case: Annotated[GetCurrentUser, Depends(get_get_current_user)]
) -> UserResponse:
    # Siempre el `sub` del token: no hay ninguna ruta que reciba un id de usuario (RN-8)
    return UserResponse.from_user(await use_case.execute(user_id))
