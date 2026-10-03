import asyncio
import secrets

from argon2 import PasswordHasher as _Argon2
from argon2.exceptions import InvalidHashError, VerificationError

from moveeasy.application.ports import PasswordHasher


class Argon2PasswordHasher(PasswordHasher):
    """Argon2id (OWASP). El coste va a un hilo: no bloquea el bucle de eventos."""

    def __init__(self, *, time_cost: int, memory_cost_kib: int, parallelism: int) -> None:
        self._ph = _Argon2(
            time_cost=time_cost, memory_cost=memory_cost_kib, parallelism=parallelism
        )
        # Hash ficticio con los mismos parámetros, para igualar tiempos en el login (RN-3)
        self._dummy_hash = self._ph.hash(secrets.token_urlsafe(24))

    def __repr__(self) -> str:
        return "Argon2PasswordHasher()"

    async def hash(self, password: str) -> str:
        return await asyncio.to_thread(self._ph.hash, password)

    async def verify(self, password: str, password_hash: str) -> bool:
        return await asyncio.to_thread(self._verify, password, password_hash)

    async def verify_dummy(self, password: str) -> None:
        await asyncio.to_thread(self._verify, password, self._dummy_hash)

    def _verify(self, password: str, password_hash: str) -> bool:
        try:
            return bool(self._ph.verify(password_hash, password))
        except (VerificationError, InvalidHashError):  # incluye mismatch y hash corrupto
            return False
