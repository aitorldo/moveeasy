"""Repositorios para dev sin DATABASE_URL (p. ej. tests de la API que no usan la BD): toda
operación falla como una BD caída, así los endpoints de auth responden 503 en vez de romperse."""

from datetime import date, datetime
from typing import Any
from uuid import UUID

from moveeasy.application.assistant.ports import (
    FeedbackRepository,
    KnowledgeStore,
    StoredDocument,
)
from moveeasy.application.budget.ports import BudgetInputsRepository
from moveeasy.application.dto import ReservationOutcome
from moveeasy.application.errors import StorageUnavailableError
from moveeasy.application.planner.ports import (
    ChecklistRepository,
    PlannerRepository,
)
from moveeasy.application.ports import (
    ItemRepository,
    MoveRepository,
    RefreshTokenRepository,
    RoomRepository,
    UsageQuotaRepository,
    UserRepository,
)
from moveeasy.domain.assistant import KnowledgeChunk
from moveeasy.domain.budget import StoredBudgetInputs


async def _down(*args: Any, **kwargs: Any) -> Any:
    raise StorageUnavailableError


class UnavailableUserRepository(UserRepository):
    async def add(self, user: Any) -> None:
        await _down()

    async def get_by_id(self, user_id: UUID) -> Any:
        await _down()

    async def get_by_email(self, email: Any) -> Any:
        await _down()

    async def get_quota_override(self, user_id: UUID, kind: str = "analysis") -> int | None:
        await _down()
        return None

    async def set_quota_override(
        self, user_id: UUID, value: int | None, kind: str = "analysis"
    ) -> int | None:
        await _down()
        return None

    async def delete(self, user_id: UUID) -> bool:
        await _down()
        return False


class UnavailableRefreshTokenRepository(RefreshTokenRepository):
    async def add(self, token: Any) -> None:
        await _down()

    async def get_by_hash(self, token_hash: str) -> Any:
        await _down()

    async def consume(self, token_hash: str, now: datetime) -> Any:
        await _down()

    async def rotate(self, token_hash: str, now: datetime, successor: Any) -> Any:
        await _down()

    async def revoke_family(self, family_id: UUID, now: datetime) -> None:
        await _down()

    async def revoke_all_for_user(self, user_id: UUID, now: datetime) -> None:
        await _down()


class UnavailableUsageQuotaRepository(UsageQuotaRepository):
    async def used(self, user_id: UUID, kind: str, day: date) -> int:
        await _down()
        return 0

    async def reserve_with_global_cap(
        self, user_id: UUID, kind: str, day: date, user_limit: int, global_cap: int | None
    ) -> ReservationOutcome:
        await _down()
        return ReservationOutcome.GRANTED

    async def release_with_global_cap(
        self, user_id: UUID, kind: str, day: date, *, release_global: bool
    ) -> None:
        await _down()

    async def global_used(self, kind: str, day: date) -> int:
        await _down()
        return 0


class UnavailableMoveRepository(MoveRepository):
    async def add_with_limit(self, move: Any, max_moves: int) -> None:
        await _down()

    async def list_by_owner(self, owner_id: UUID) -> Any:
        await _down()

    async def get(self, owner_id: UUID, move_id: UUID) -> Any:
        await _down()

    async def save(self, move: Any) -> bool:
        await _down()
        return False

    async def save_profile(self, move: Any) -> bool:
        await _down()
        return False

    async def delete(self, owner_id: UUID, move_id: UUID) -> bool:
        await _down()
        return False


class UnavailableRoomRepository(RoomRepository):
    async def add_with_limit(self, room: Any, max_rooms: int) -> Any:
        await _down()

    async def list_by_move(self, owner_id: UUID, move_id: UUID) -> Any:
        await _down()

    async def get(self, owner_id: UUID, room_id: UUID) -> Any:
        await _down()

    async def save(self, room: Any) -> bool:
        await _down()
        return False

    async def delete(self, owner_id: UUID, room_id: UUID) -> bool:
        await _down()
        return False

    async def summaries(self, owner_id: UUID, move_id: UUID) -> Any:
        await _down()


class UnavailableItemRepository(ItemRepository):
    async def add_with_limit(self, item: Any, max_items: int) -> bool:
        await _down()
        return False

    async def import_items(
        self, owner_id: UUID, room_id: UUID, items: Any, mode: Any, max_items: int
    ) -> Any:
        await _down()

    async def get(self, owner_id: UUID, item_id: UUID) -> Any:
        await _down()

    async def list_by_room(self, owner_id: UUID, room_id: UUID) -> Any:
        await _down()

    async def list_by_move(self, owner_id: UUID, move_id: UUID) -> Any:
        await _down()

    async def save(self, item: Any) -> bool:
        await _down()
        return False

    async def delete(self, owner_id: UUID, item_id: UUID) -> bool:
        await _down()
        return False


class UnavailableKnowledgeStore(KnowledgeStore):
    """Sin BD (dev de los tests de la API): el asistente responde 503 en vez de romperse."""

    async def list_documents(self) -> dict[str, StoredDocument]:
        return await _down()

    async def replace_document(self, *args: Any, **kwargs: Any) -> None:
        await _down()

    async def delete_document(self, document_id: str) -> bool:
        return await _down()

    async def search(self, *args: Any, **kwargs: Any) -> list[KnowledgeChunk]:
        return await _down()

    async def verify(self, *args: Any, **kwargs: Any) -> None:
        await _down()

    async def verify_dimension(self, *args: Any, **kwargs: Any) -> None:
        await _down()


class UnavailableFeedbackRepository(FeedbackRepository):
    async def add(self, feedback: Any) -> None:
        await _down()


class UnavailablePlannerRepository(PlannerRepository):
    async def get(self, owner_id: UUID, move_id: UUID) -> Any:
        await _down()

    async def create(self, planner: Any, items: Any) -> None:
        await _down()

    async def update(self, planner: Any, expected_version: int, changes: Any) -> None:
        await _down()

    async def delete(self, owner_id: UUID, move_id: UUID) -> bool:
        await _down()
        return False


class UnavailableChecklistRepository(ChecklistRepository):
    async def get_item(self, owner_id: UUID, move_id: UUID, item_id: UUID) -> Any:
        await _down()

    async def list_items(self, owner_id: UUID, move_id: UUID) -> list[Any]:
        await _down()
        return []

    async def add_custom(self, item: Any, max_custom: int, max_total: int) -> None:
        await _down()

    async def save_item(self, item: Any) -> bool:
        await _down()
        return False

    async def delete_custom(self, owner_id: UUID, move_id: UUID, item_id: UUID) -> bool:
        await _down()
        return False


class UnavailableBudgetInputsRepository(BudgetInputsRepository):
    async def get(self, owner_id: UUID, move_id: UUID) -> StoredBudgetInputs | None:
        await _down()
        return None

    async def upsert(self, stored: StoredBudgetInputs) -> tuple[StoredBudgetInputs, bool]:
        await _down()
        return stored, False

    async def delete(self, owner_id: UUID, move_id: UUID) -> bool:
        await _down()
        return False
