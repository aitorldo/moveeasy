"""Repositorio SQL de las entradas del presupuesto (spec 11 §10). Toda consulta filtra por
`owner_id` y `move_id`; el propietario sale SIEMPRE de la mudanza, nunca del cuerpo."""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from moveeasy.application.budget.ports import BudgetInputsRepository
from moveeasy.application.errors import ResourceNotFoundError
from moveeasy.domain.budget import BudgetInputs, Elevator, StoredBudgetInputs
from moveeasy.infrastructure.persistence.models import BudgetInputsModel
from moveeasy.infrastructure.persistence.repositories import (
    SessionFactory,
    _sqlstate,
    _translate_db_errors,
)

_FOREIGN_KEY_VIOLATION = "23503"


def _to_stored(row: BudgetInputsModel) -> StoredBudgetInputs:
    return StoredBudgetInputs(
        move_id=row.move_id,
        owner_id=row.owner_id,
        inputs=BudgetInputs(
            origin_municipality=row.origin_municipality,
            destination_municipality=row.destination_municipality,
            origin_floor=row.origin_floor,
            destination_floor=row.destination_floor,
            origin_elevator=Elevator(row.origin_elevator),
            destination_elevator=Elevator(row.destination_elevator),
            distance_km_override=row.distance_km_override,
            needs_disassembly_assembly=row.needs_disassembly_assembly,
            diy_helpers=row.diy_helpers,
            diy_helpers_paid=row.diy_helpers_paid,
        ),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _values(stored: StoredBudgetInputs) -> dict[str, Any]:
    i = stored.inputs
    return {
        "origin_municipality": i.origin_municipality,
        "destination_municipality": i.destination_municipality,
        "origin_floor": i.origin_floor,
        "destination_floor": i.destination_floor,
        "origin_elevator": i.origin_elevator.value,
        "destination_elevator": i.destination_elevator.value,
        "distance_km_override": i.distance_km_override,
        "needs_disassembly_assembly": i.needs_disassembly_assembly,
        "diy_helpers": i.diy_helpers,
        "diy_helpers_paid": i.diy_helpers_paid,
    }


@_translate_db_errors
class SqlBudgetInputsRepository(BudgetInputsRepository):
    def __init__(self, session_factory: SessionFactory) -> None:
        self._sessions = session_factory

    async def get(self, owner_id: UUID, move_id: UUID) -> StoredBudgetInputs | None:
        async with self._sessions() as session:
            row = (
                await session.execute(
                    select(BudgetInputsModel).where(
                        BudgetInputsModel.move_id == move_id, BudgetInputsModel.owner_id == owner_id
                    )
                )
            ).scalar_one_or_none()
            return _to_stored(row) if row else None

    async def upsert(self, stored: StoredBudgetInputs) -> tuple[StoredBudgetInputs, bool]:
        """Una transacción corta. La FK compuesta `(move_id, owner_id)` impide escribir sobre la
        mudanza de otro usuario: ese caso es `ResourceNotFoundError`, como si no existiera."""
        values = _values(stored)
        base = insert(BudgetInputsModel).values(
            move_id=stored.move_id,
            owner_id=stored.owner_id,
            created_at=stored.created_at,
            updated_at=stored.updated_at,
            **values,
        )
        statement = base.on_conflict_do_update(
            index_elements=[BudgetInputsModel.move_id],
            set_={**values, "updated_at": stored.updated_at},  # created_at se conserva
            where=BudgetInputsModel.owner_id == stored.owner_id,
        ).returning(BudgetInputsModel)
        try:
            async with self._sessions() as session, session.begin():
                existing = (
                    await session.execute(
                        select(BudgetInputsModel.created_at).where(
                            BudgetInputsModel.move_id == stored.move_id,
                            BudgetInputsModel.owner_id == stored.owner_id,
                        )
                    )
                ).scalar_one_or_none()
                row = (await session.execute(statement)).first()
        except IntegrityError as exc:
            if _sqlstate(exc) == _FOREIGN_KEY_VIOLATION:
                raise ResourceNotFoundError from None
            raise
        if row is None:  # el conflicto era de otro propietario: no se tocó nada
            raise ResourceNotFoundError
        return _to_stored(row[0]), existing is None

    async def delete(self, owner_id: UUID, move_id: UUID) -> bool:
        async with self._sessions() as session, session.begin():
            result = await session.execute(
                delete(BudgetInputsModel)
                .where(BudgetInputsModel.move_id == move_id, BudgetInputsModel.owner_id == owner_id)
                .returning(BudgetInputsModel.move_id)
            )
            return result.scalar_one_or_none() is not None
