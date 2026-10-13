from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from datetime import date, datetime
from uuid import UUID

from moveeasy.application.dto import (
    AccessToken,
    CaptchaOutcome,
    ImportOutcome,
    ReservationOutcome,
    RoomSummary,
    SanitizedImage,
)
from moveeasy.domain.analysis import RawDetection
from moveeasy.domain.catalog import Catalog
from moveeasy.domain.enums import ImportMode, RoomType
from moveeasy.domain.inventory import Move, Room, RoomItem
from moveeasy.domain.labels import BoxLabel, LabelLayout
from moveeasy.domain.packing import PackingRules
from moveeasy.domain.planner import TaskCatalog
from moveeasy.domain.registration import RegistrationMode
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
    async def get_quota_override(self, user_id: UUID, kind: str = "analysis") -> int | None:
        """Cuota diaria personalizada del usuario (spec 03b, RN-1) para `kind` (`analysis` o
        `assistant`, spec 07a RN-18). None = usa la de por defecto (o el usuario no existe)."""

    @abstractmethod
    async def set_quota_override(
        self, user_id: UUID, value: int | None, kind: str = "analysis"
    ) -> int | None:
        """Fija (o con None elimina) el override de `kind` y devuelve el valor ANTERIOR, de forma
        atómica (el valor anterior y el nuevo se leen y escriben bajo el mismo bloqueo de fila).
        `UserNotFoundError` si el usuario no existe."""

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
    async def used(self, user_id: UUID, kind: str, day: date) -> int: ...

    @abstractmethod
    async def reserve_with_global_cap(
        self, user_id: UUID, kind: str, day: date, user_limit: int, global_cap: int | None
    ) -> ReservationOutcome:
        """Reserva una unidad del usuario y, si `global_cap` no es None, otra del contador global,
        en UNA transacción: si cualquiera falla no queda nada reservado (spec 03b, RN-3).

        Orden: global primero, usuario después. `global_cap=None` = usuario con override: solo su
        contador. Un límite o un tope <= 0 se rechaza sin tocar la BD. `UserNotFoundError` si el
        usuario ya no existe (y entonces tampoco se consume el global).
        """

    @abstractmethod
    async def release_with_global_cap(
        self, user_id: UUID, kind: str, day: date, *, release_global: bool
    ) -> None:
        """Devuelve la unidad del usuario y, si `release_global`, la global, en el `day` de la
        reserva (no el actual). Nunca baja de 0 ni falla si el usuario ya no existe."""

    @abstractmethod
    async def global_used(self, kind: str, day: date) -> int: ...


class QuotaAuditLog(ABC):
    @abstractmethod
    def quota_override_changed(
        self, user_id: UUID, previous: int | None, new: int | None, kind: str = "analysis"
    ) -> None:
        """Evento de seguridad por cada cambio de override (spec 03b, RN-9): solo `user_id`, el
        tipo de cuota y los valores, nunca el email ni datos de la cuenta."""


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


# --- Spec 06 (inventario). TODAS las operaciones reciben `owner_id` y filtran por él: un recurso
# de otro usuario es indistinguible de uno inexistente (None / False), RN-11. ---------------------


class MoveReader(ABC):
    """Lectura de mudanzas (spec 07b §4, D-B8): el único puerto de mudanzas que ven las herramientas
    del asistente. Todo método recibe el propietario y filtra por él en la consulta."""

    @abstractmethod
    async def list_by_owner(self, owner_id: UUID) -> list[Move]: ...

    @abstractmethod
    async def get(self, owner_id: UUID, move_id: UUID) -> Move | None: ...


class MoveRepository(MoveReader, ABC):
    @abstractmethod
    async def add_with_limit(self, move: Move, max_moves: int) -> None:
        """Comprueba el límite y guarda en UNA transacción, serializada por usuario.
        `ResourceLimitReachedError` si ya tiene `max_moves`."""

    @abstractmethod
    async def save(self, move: Move) -> bool:
        """Actualiza nombre y fecha de la mudanza de `move.owner_id`. False si no existe."""

    @abstractmethod
    async def save_profile(self, move: Move) -> bool:
        """Actualiza fecha y datos compartidos (spec 13) de la mudanza de `move.owner_id`, sin
        tocar el nombre. False si no existe."""

    @abstractmethod
    async def delete(self, owner_id: UUID, move_id: UUID) -> bool:
        """Borra la mudanza y, en cascada, sus habitaciones y objetos."""


class RoomReader(ABC):
    """Lectura de habitaciones (spec 07b §4, D-B8). Todo método filtra por propietario."""

    @abstractmethod
    async def list_by_move(self, owner_id: UUID, move_id: UUID) -> list[Room]: ...

    @abstractmethod
    async def get(self, owner_id: UUID, room_id: UUID) -> Room | None: ...

    @abstractmethod
    async def summaries(self, owner_id: UUID, move_id: UUID) -> list[RoomSummary]:
        """Una entrada por habitación de la mudanza (también las vacías)."""


class RoomRepository(RoomReader, ABC):
    @abstractmethod
    async def add_with_limit(self, room: Room, max_rooms: int) -> Room | None:
        """None si la mudanza no existe o no es del propietario. `ResourceLimitReachedError` si la
        mudanza ya tiene `max_rooms`. Asigna la posición (última + 1) y devuelve la habitación."""

    @abstractmethod
    async def save(self, room: Room) -> bool:
        """Actualiza nombre y tipo. False si no existe."""

    @abstractmethod
    async def delete(self, owner_id: UUID, room_id: UUID) -> bool: ...


class ItemReader(ABC):
    """Lectura de objetos (spec 07b §4, D-B8). Todo método filtra por propietario."""

    @abstractmethod
    async def get(self, owner_id: UUID, item_id: UUID) -> RoomItem | None: ...

    @abstractmethod
    async def list_by_room(self, owner_id: UUID, room_id: UUID) -> list[RoomItem]: ...

    @abstractmethod
    async def list_by_move(self, owner_id: UUID, move_id: UUID) -> list[RoomItem]:
        """Todos los objetos de la mudanza (para el plan de cajas)."""


class ItemRepository(ItemReader, ABC):
    @abstractmethod
    async def add_with_limit(self, item: RoomItem, max_items: int) -> bool:
        """False si la habitación no existe o no es del propietario. `ResourceLimitReachedError`
        si ya tiene `max_items` objetos."""

    @abstractmethod
    async def import_items(
        self,
        owner_id: UUID,
        room_id: UUID,
        items: Sequence[RoomItem],
        mode: ImportMode,
        max_items: int,
    ) -> ImportOutcome | None:
        """Guarda una propuesta de forma ATÓMICA: todo o nada. En `replace_ai` sustituye los
        objetos `source = ai` no editados. None si la habitación no existe.
        `ResourceLimitReachedError` (sin guardar nada) si el resultado superaría `max_items`."""

    @abstractmethod
    async def save(self, item: RoomItem) -> bool:
        """Sustituye los campos editables del objeto de `item.owner_id`. False si no existe."""

    @abstractmethod
    async def delete(self, owner_id: UUID, item_id: UUID) -> bool: ...


class LabelRenderer(ABC):
    """Dibuja las etiquetas de cajas en un PDF (spec 08 §7). Síncrono y con mucha CPU: el caso de
    uso lo ejecuta en un hilo. Los textos de `BoxLabel` ya vienen saneados, pero el adaptador
    sigue tratándolos como no confiables (escape propio)."""

    @abstractmethod
    def render(self, labels: Sequence[BoxLabel], layout: LabelLayout) -> bytes: ...


class TaskCatalogRepository(ABC):
    """Catálogo versionado de tareas del planificador (spec 09 §7), validado al arrancar."""

    @abstractmethod
    def get_catalog(self) -> TaskCatalog:
        """Síncrono: el catálogo vive en memoria."""


class RegistrationSettings(ABC):
    """Lectura del modo de registro y del captcha activo (spec 03c)."""

    @property
    @abstractmethod
    def mode(self) -> RegistrationMode: ...

    @property
    @abstractmethod
    def captcha_provider(self) -> str | None:
        """`None` = sin captcha (solo posible en dev)."""

    @property
    @abstractmethod
    def captcha_site_key(self) -> str | None: ...


class CaptchaVerifier(ABC):
    @abstractmethod
    async def verify(self, token: str, expected_action: str) -> CaptchaOutcome:
        """Nunca lanza por fallos del servicio: los devuelve como `UNAVAILABLE`."""
