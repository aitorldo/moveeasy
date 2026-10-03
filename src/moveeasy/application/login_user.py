from moveeasy.application.authenticate_user import AuthenticateUser
from moveeasy.application.dto import SessionTokens
from moveeasy.application.session_service import SessionIssuer


class LoginUser:
    def __init__(self, authenticate: AuthenticateUser, issuer: SessionIssuer) -> None:
        self._authenticate = authenticate
        self._issuer = issuer

    async def execute(self, email: str, password: str) -> SessionTokens:
        """`InvalidCredentialsError` o una sesión nueva (familia de refresh nueva)."""
        user = await self._authenticate.execute(email, password)
        return await self._issuer.start(user.id)
