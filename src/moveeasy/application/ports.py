from abc import ABC, abstractmethod
from collections.abc import Callable
from datetime import date, datetime
from uuid import UUID

from moveeasy.application.dto import AccessToken, SanitizedImage
from moveeasy.domain.analysis import RawDetection
from moveeasy.domain.catalog import Catalog
from moveeasy.domain.enums import RoomType
from moveeasy.domain.packing import PackingRules
from moveeasy.domain.session import RefreshToken
from moveeasy.domain.user import Email, User
from moveeasy.domain.value_objects import ImageInput


class VisionAnalyzer(ABC):
    @abstractmethod
    async def analyze(
        self, image: SanitizedImage, room_type: RoomType, allowed_keys: list[str]
    ) -> list[RawDetection]:
        """Detecta objetos en la imagen. Puede lanzar los errores `Vision*` de application."""


class CatalogRepository(ABC):
    @abstractmethod
    def get_catalog(self) -> Catalog:
        """Síncrono: el catálogo vive en memoria."""


class ImageSanitizer(ABC):
    @abstractmethod
    async def sanitize(self, image: ImageInput) -> SanitizedImage:
        """Quita metadatos, redimensiona y re-codifica. `InvalidImageError(CORRUPTED)` si falla."""


class PackingRulesRepository(ABC):
    @abstractmethod
    def get_rules(self) -> PackingRules:
        """Síncrono: las reglas viven en memoria, cargadas al arrancar."""


class ReadinessProbe(ABC):
    @abstractmethod
    async def check(self) -> bool:
        """¿Están disponibles las dependencias externas (BD)? Nunca lanza: devuelve False."""


class UserRepository(ABC):
    @abstractmethod
    async def add(self, user: User) -> None:
        """Guarda el usuario. `EmailAlreadyRegisteredError` si el email ya existe (índice único)."""

    @abstractmethod
    async def get_by_id(self, user_id: UUID) -> User | None: ...

    @abstractmethod
    async def get_by_email(self, email: Email) -> User | None: ...

    @abstractmethod
    async def delete(self, user_id: UUID) -> bool:
        """Borra el usuario y, en cascada, sus refresh tokens y contadores. False si no existía."""


class RefreshTokenRepository(ABC):
    @abstractmethod
    async def add(self, token: RefreshToken) -> None: ...

    @abstractmethod
    async def get_by_hash(self, token_hash: str) -> RefreshToken | None: ...

    @abstractmethod
    async def consume(self, token_hash: str, now: datetime) -> RefreshToken | None:
        """Marca como usado, de forma atómica, un token vigente (sin usar, revocar ni caducar).

        Devuelve el token, o None si no existe o no está vigente. Con N llamadas concurrentes
        sobre el mismo token, exactamente una recibe el token.
        """

    @abstractmethod
    async def rotate(
        self,
        token_hash: str,
        now: datetime,
        successor: Callable[[RefreshToken], RefreshToken],
    ) -> RefreshToken | None:
        """`consume` del token vigente y alta de `successor(consumido)` en UNA transacción.

        Devuelve el token consumido, o None (sin insertar nada) si no estaba vigente. Así un
        refresh concurrente que detecte la reutilización siempre ve el token nuevo y lo revoca
        con el resto de la familia.
        """

    @abstractmethod
    async def revoke_family(self, family_id: UUID, now: datetime) -> None:
        """Revoca todos los tokens de la familia (conserva la fecha de una revocación previa)."""

    @abstractmethod
    async def revoke_all_for_user(self, user_id: UUID, now: datetime) -> None: ...


class UsageQuotaRepository(ABC):
    @abstractmethod
    async def reserve(self, user_id: UUID, kind: str, day: date, limit: int) -> int | None:
        """Reserva una unidad de forma atómica. Devuelve el contador nuevo, o None si se agotó.

        `UserNotFoundError` si el usuario ya no existe.
        """

    @abstractmethod
    async def release(self, user_id: UUID, kind: str, day: date) -> None:
        """Devuelve una unidad (el contador nunca baja de 0)."""

    @abstractmethod
    async def used(self, user_id: UUID, kind: str, day: date) -> int: ...


class PasswordHasher(ABC):
    @abstractmethod
    async def hash(self, password: str) -> str: ...

    @abstractmethod
    async def verify(self, password: str, password_hash: str) -> bool: ...

    @abstractmethod
    async def verify_dummy(self, password: str) -> None:
        """Verifica contra un hash ficticio, con el mismo coste que `verify` (RN-3)."""


class Clock(ABC):
    @abstractmethod
    def now(self) -> datetime:
        """Instante actual en UTC (con zona horaria)."""


class IdGenerator(ABC):
    @abstractmethod
    def new_id(self) -> UUID: ...


class TokenService(ABC):
    @abstractmethod
    def issue_access_token(self, user_id: UUID, now: datetime) -> AccessToken: ...

    @abstractmethod
    def verify_access_token(self, token: str, now: datetime) -> UUID:
        """Devuelve el `sub`. `InvalidAccessTokenError` ante cualquier fallo (RN-4)."""

    @abstractmethod
    def new_refresh_token(self) -> str:
        """Refresh token opaco: aleatorio criptográfico de 256 bits, en base64url."""
