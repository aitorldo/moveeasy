from uuid import UUID

from moveeasy.application.errors import UserNotFoundError
from moveeasy.application.ports import UserRepository
from moveeasy.domain.user import User


class GetCurrentUser:
    def __init__(self, users: UserRepository) -> None:
        self._users = users

    async def execute(self, user_id: UUID) -> User:
        """El usuario del access token. `UserNotFoundError` si ya no existe o está inactivo
        (el token sigue firmado hasta 15 min, pero la cuenta ya no vale)."""
        user = await self._users.get_by_id(user_id)
        if user is None or not user.is_active:
            raise UserNotFoundError("Usuario inexistente o inactivo")
        return user
