from moveeasy.application.errors import InvalidCredentialsError
from moveeasy.application.ports import PasswordHasher, UserRepository
from moveeasy.domain.exceptions import InvalidEmailError
from moveeasy.domain.user import Email, User


class AuthenticateUser:
    def __init__(self, users: UserRepository, hasher: PasswordHasher) -> None:
        self._users = users
        self._hasher = hasher

    async def execute(self, email: str, password: str) -> User:
        """Devuelve el usuario o lanza `InvalidCredentialsError` (mismo error en todos los casos).

        Si el email es inválido, no existe o la cuenta está inactiva, se verifica igualmente
        contra un hash ficticio para igualar tiempos (RN-3).
        """
        user: User | None = None
        try:
            user = await self._users.get_by_email(Email(email))
        except InvalidEmailError:
            pass
        if user is None or not user.is_active:
            await self._hasher.verify_dummy(password)
            raise InvalidCredentialsError
        if not await self._hasher.verify(password, user.password_hash):
            raise InvalidCredentialsError
        return user
