from typing import Annotated, Any

from fastapi import APIRouter, Cookie, Depends, Response
from fastapi.responses import JSONResponse

from moveeasy.application.errors import InvalidRefreshTokenError
from moveeasy.application.login_user import LoginUser
from moveeasy.application.logout import Logout
from moveeasy.application.refresh_session import RefreshSession
from moveeasy.application.register_user import RegisterUser
from moveeasy.infrastructure.config import Settings, get_settings
from moveeasy.interfaces.api.auth_schemas import (
    LoginRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
)
from moveeasy.interfaces.api.cookies import (
    REFRESH_COOKIE_NAME,
    clear_refresh_cookie,
    set_refresh_cookie,
)
from moveeasy.interfaces.api.dependencies import (
    get_login_user,
    get_logout,
    get_refresh_session,
    get_register_user,
    require_allowed_origin,
)
from moveeasy.interfaces.api.errors import error_response
from moveeasy.interfaces.api.schemas import ErrorResponse

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

_ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse, "description": text}
    for code, text in {
        401: "INVALID_CREDENTIALS | INVALID_REFRESH_TOKEN",
        403: "FORBIDDEN (Origin no permitido)",
        409: "EMAIL_ALREADY_REGISTERED",
        422: "VALIDATION_ERROR",
        429: "RATE_LIMITED",
        503: "SERVICE_UNAVAILABLE",
    }.items()
}


@router.post("/register", status_code=201, response_model=RegisterResponse, responses=_ERRORS)
async def register(
    body: RegisterRequest, use_case: Annotated[RegisterUser, Depends(get_register_user)]
) -> RegisterResponse:
    user = await use_case.execute(body.email, body.password)
    return RegisterResponse.from_user(user)


@router.post("/login", response_model=TokenResponse, responses=_ERRORS)
async def login(
    body: LoginRequest,
    response: Response,
    use_case: Annotated[LoginUser, Depends(get_login_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    session = await use_case.execute(body.email, body.password)
    set_refresh_cookie(response, session.refresh_token, settings)
    return TokenResponse(
        access_token=session.access_token.token, expires_in=session.access_token.expires_in
    )


@router.post(
    "/refresh",
    response_model=TokenResponse,
    responses=_ERRORS,
    dependencies=[Depends(require_allowed_origin)],
)
async def refresh(
    response: Response,
    use_case: Annotated[RefreshSession, Depends(get_refresh_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)] = None,
) -> TokenResponse | JSONResponse:
    try:
        session = await use_case.execute(refresh_token or "")
    except InvalidRefreshTokenError:
        failure = error_response(
            401, "INVALID_REFRESH_TOKEN", "La sesión no es válida. Inicia sesión de nuevo."
        )
        clear_refresh_cookie(failure, settings)
        return failure
    set_refresh_cookie(response, session.refresh_token, settings)
    return TokenResponse(
        access_token=session.access_token.token, expires_in=session.access_token.expires_in
    )


@router.post(
    "/logout",
    status_code=204,
    responses=_ERRORS,
    dependencies=[Depends(require_allowed_origin)],
)
async def logout(
    use_case: Annotated[Logout, Depends(get_logout)],
    settings: Annotated[Settings, Depends(get_settings)],
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)] = None,
) -> Response:
    await use_case.execute(refresh_token)
    response = Response(status_code=204)
    clear_refresh_cookie(response, settings)
    return response
