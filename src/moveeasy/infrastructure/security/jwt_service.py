import secrets
from datetime import datetime, timedelta
from uuid import UUID

import jwt

from moveeasy.application.dto import AccessToken
from moveeasy.application.errors import InvalidAccessTokenError
from moveeasy.application.ports import TokenService

ALGORITHM = "HS256"  # fijo: nunca se acepta el algoritmo que declare la cabecera del token
_REQUIRED = ["sub", "iat", "exp", "iss", "aud", "type"]
_IAT_TOLERANCE_SECONDS = 5


class JwtTokenService(TokenService):
    def __init__(self, *, secret: str, issuer: str, audience: str, access_ttl_minutes: int) -> None:
        self._secret = secret
        self._issuer = issuer
        self._audience = audience
        self._ttl = timedelta(minutes=access_ttl_minutes)

    def __repr__(self) -> str:  # sin el secreto
        return f"JwtTokenService(issuer={self._issuer!r}, audience={self._audience!r})"

    def issue_access_token(self, user_id: UUID, now: datetime) -> AccessToken:
        payload = {
            "sub": str(user_id),
            "iat": int(now.timestamp()),
            "exp": int((now + self._ttl).timestamp()),
            "iss": self._issuer,
            "aud": self._audience,
            "type": "access",
        }
        token = jwt.encode(payload, self._secret, algorithm=ALGORITHM)
        return AccessToken(token=token, expires_in=int(self._ttl.total_seconds()))

    def verify_access_token(self, token: str, now: datetime) -> UUID:
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[ALGORITHM],
                audience=self._audience,
                issuer=self._issuer,
                # exp/iat se comprueban abajo contra el Clock inyectado, no contra time.time()
                options={"require": _REQUIRED, "verify_exp": False, "verify_iat": False},
            )
            exp, iat = payload["exp"], payload["iat"]
            if payload["type"] != "access":
                raise ValueError
            if not isinstance(exp, int) or not isinstance(iat, int):
                raise ValueError
            if exp <= now.timestamp() or iat > now.timestamp() + _IAT_TOLERANCE_SECONDS:
                raise ValueError
            return UUID(payload["sub"])
        except (jwt.PyJWTError, ValueError, TypeError, KeyError, AttributeError):
            # Un único error genérico: ni el motivo ni el token salen hacia fuera
            raise InvalidAccessTokenError from None

    def new_refresh_token(self) -> str:
        return secrets.token_urlsafe(32)  # 256 bits
