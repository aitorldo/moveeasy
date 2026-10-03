from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response

from moveeasy.application.delete_account import DeleteAccount
from moveeasy.application.errors import WrongPasswordError
from moveeasy.application.get_current_user import GetCurrentUser
from moveeasy.application.quota import GetAnalysisQuota
from moveeasy.infrastructure.config import Settings, get_settings
from moveeasy.interfaces.api.auth_schemas import DeleteAccountRequest, UserResponse
from moveeasy.interfaces.api.cookies import clear_refresh_cookie
from moveeasy.interfaces.api.dependencies import (
    ClientIp,
    CurrentUserId,
    get_analysis_quota,
    get_delete_account,
    get_get_current_user,
)
from moveeasy.interfaces.api.schemas import ErrorResponse

router = APIRouter(prefix="/api/v1/users", tags=["users"])

_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse, "description": "UNAUTHORIZED"},
    403: {"model": ErrorResponse, "description": "FORBIDDEN (contraseña incorrecta)"},
    429: {"model": ErrorResponse, "description": "RATE_LIMITED"},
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


@router.delete("/me", status_code=204, responses=_ERRORS)
async def delete_me(
    request: Request,
    body: DeleteAccountRequest,
    user_id: CurrentUserId,
    use_case: Annotated[DeleteAccount, Depends(get_delete_account)],
    settings: Annotated[Settings, Depends(get_settings)],
    ip: ClientIp,
) -> Response:
    """Borra la cuenta del usuario del token (RN-14). Pide la contraseña actual.

    Adivinar la contraseña con un access token robado se frena como el login: tras los fallos
    permitidos, 429 aunque la contraseña sea correcta.
    """
    state = request.app.state
    attempt = state.delete_account_throttle.begin(str(user_id))
    try:
        await use_case.execute(user_id, body.password)
    except WrongPasswordError:
        attempt.failure()
        raise
    except BaseException:
        attempt.release()
        raise
    attempt.success()
    state.security_log.account_deleted(user_id, ip)
    response = Response(status_code=204)
    clear_refresh_cookie(response, settings)
    return response
