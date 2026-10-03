from moveeasy.application.errors import EmailAlreadyRegisteredError
from moveeasy.application.ports import Clock, IdGenerator, PasswordHasher, UserRepository
from moveeasy.domain.password import PasswordPolicy
from moveeasy.domain.user import Email, User


class RegisterUser:
    def __init__(
        self,
        users: UserRepository,
        hasher: PasswordHasher,
        clock: Clock,
        ids: IdGenerator,
        policy: PasswordPolicy | None = None,
    ) -> None:
        self._users = users
        self._hasher = hasher
        self._clock = clock
        self._ids = ids
        self._policy = policy or PasswordPolicy()

    async def execute(self, email: str, password: str) -> User:
        """`InvalidEmailError`, `WeakPasswordError` o `EmailAlreadyRegisteredError`.

        Valida antes de hashear (Argon2 es caro) y comprueba el email antes de gastar el hash;
        el índice único sigue decidiendo si dos registros llegan a la vez.
        """
        address = Email(email)
        self._policy.validate(password, address)
        if await self._users.get_by_email(address) is not None:
            raise EmailAlreadyRegisteredError("Email ya registrado")
        now = self._clock.now()
        user = User(
            id=self._ids.new_id(),
            email=address,
            password_hash=await self._hasher.hash(password),
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        await self._users.add(user)
        return user
