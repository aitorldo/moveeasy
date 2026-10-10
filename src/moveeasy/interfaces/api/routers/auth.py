from typing import Annotated, Any

from fastapi import APIRouter, Cookie, Depends, Request, Response
from fastapi.responses import JSONResponse

from moveeasy.application.errors import InvalidCredentialsError, InvalidRefreshTokenError
from moveeasy.application.login_user import LoginUser
from moveeasy.application.logout import Logout
from moveeasy.application.refresh_session import RefreshSession
from moveeasy.application.register_user_public import RegisterUserPublic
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
    ClientIp,
    get_login_user,
    get_logout,
    get_refresh_session,
    get_register_user_public,
    require_allowed_origin,
)
from moveeasy.interfaces.api.errors import error_response
from moveeasy.interfaces.api.rate_limiting import RateLimitExceededError
from moveeasy.interfaces.api.schemas import ErrorResponse

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

_ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse, "description": text}
    for code, text in {
        401: "INVALID_CREDENTIALS | INVALID_REFRESH_TOKEN",
        403: "FORBIDDEN (Origin no permitido) | REGISTRATION_CLOSED",
        409: "EMAIL_ALREADY_REGISTERED",
        422: "VALIDATION_ERROR | CAPTCHA_REQUIRED | CAPTCHA_FAILED",
        429: "RATE_LIMITED",
        503: "SERVICE_UNAVAILABLE | CAPTCHA_UNAVAILABLE",
    }.items()
}


@router.post("/register", status_code=201, response_model=RegisterResponse, responses=_ERRORS)
async def register(
    request: Request,
    body: RegisterRequest,
    use_case: Annotated[RegisterUserPublic, Depends(get_register_user_public)],
    ip: ClientIp,
) -> RegisterResponse:
    # Orden (spec 03c §5.2): modo (guarda ASGI previa al cuerpo) → límite por IP (guarda ASGI) →
    # límite por email (aquí, ya con el email parseado) → validación local → captcha → registro.
    state = request.app.state
    state.register_email_limiter.check(state.security_log.email_hash(body.email))
    user = await use_case.execute(body.email, body.password, body.captcha_token)
    request.app.state.security_log.registered(user.id, ip)
    return RegisterResponse.from_user(user)


@router.post("/login", response_model=TokenResponse, responses=_ERRORS)
async def login(
    request: Request,
    body: LoginRequest,
    response: Response,
    use_case: Annotated[LoginUser, Depends(get_login_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    ip: ClientIp,
) -> TokenResponse:
    state = request.app.state
    log = state.security_log
    # Cupo ANTES de comprobar la contraseña (y de gastar un hash Argon2). La clave lleva el
    # email hasheado: mayúsculas y espacios no dan cupos distintos y no se guarda el email.
    email_attempt = ip_attempt = None
    try:
        email_attempt = state.login_email_throttle.begin(f"{log.email_hash(body.email)}|{ip}")
        ip_attempt = state.login_ip_throttle.begin(ip)
    except RateLimitExceededError:
        if email_attempt is not None:
            email_attempt.release()
        log.login_throttled(body.email, ip)
        raise
    try:
        session = await use_case.execute(body.email, body.password)
    except InvalidCredentialsError:
        email_attempt.failure()
        ip_attempt.failure()
        log.login_failed(body.email, ip)
        raise
    except BaseException:  # error interno o cancelación: ni acierto ni fallo
        email_attempt.release()
        ip_attempt.release()
        raise
    email_attempt.success()  # un acierto vacía el cubo de (email, IP)
    ip_attempt.release()  # el agregado por IP cuenta fallos, no aciertos
    log.login_success(session.user_id, ip)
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
    request: Request,
    response: Response,
    use_case: Annotated[RefreshSession, Depends(get_refresh_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    ip: ClientIp,
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)] = None,
) -> TokenResponse | JSONResponse:
    try:
        session = await use_case.execute(refresh_token or "")
    except InvalidRefreshTokenError as exc:
        if exc.reused:
            request.app.state.security_log.refresh_reuse_detected(exc.user_id, ip)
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
    request: Request,
    use_case: Annotated[Logout, Depends(get_logout)],
    settings: Annotated[Settings, Depends(get_settings)],
    ip: ClientIp,
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)] = None,
) -> Response:
    user_id = await use_case.execute(refresh_token)
    request.app.state.security_log.logout(user_id, ip)
    response = Response(status_code=204)
    clear_refresh_cookie(response, settings)
    return response
