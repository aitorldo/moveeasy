from uuid import UUID

from moveeasy.application.errors import UserNotFoundError, WrongPasswordError
from moveeasy.application.ports import Clock, PasswordHasher, RefreshTokenRepository, UserRepository


class DeleteAccount:
    def __init__(
        self,
        users: UserRepository,
        tokens: RefreshTokenRepository,
        hasher: PasswordHasher,
        clock: Clock,
    ) -> None:
        self._users = users
        self._tokens = tokens
        self._hasher = hasher
        self._clock = clock

    async def execute(self, user_id: UUID, password: str) -> None:
        """Borra al usuario y, en cascada, sus refresh tokens y contadores (RN-14).

        Exige la contraseña actual: un access token robado no basta para borrar la cuenta.
        `UserNotFoundError` si ya no existe (o está inactivo), `WrongPasswordError` si no coincide.
        """
        user = await self._users.get_by_id(user_id)
        if user is None or not user.is_active:
            raise UserNotFoundError("Usuario inexistente o inactivo")
        if not await self._hasher.verify(password, user.password_hash):
            raise WrongPasswordError
        await self._tokens.revoke_all_for_user(user.id, self._clock.now())
        await self._users.delete(user.id)
