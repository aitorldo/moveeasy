"""Spec 13 §5, §6: leer y cambiar los datos compartidos de la mudanza.

La propiedad de la mudanza se verifica AQUÍ (una ajena o inexistente es el mismo 404). Los logs
llevan solo ids y los NOMBRES de los campos cambiados, nunca municipios, plantas ni fechas (A09).
Concurrencia (D9): la última escritura gana.
"""

import logging
from collections.abc import Mapping
from dataclasses import replace
from typing import Any
from uuid import UUID

from moveeasy.application.budget.ports import BudgetInputsReader, MunicipalityCatalog
from moveeasy.application.errors import ResourceNotFoundError
from moveeasy.application.planner.calendar import LocalCalendar
from moveeasy.application.planner.ports import PlannerReader
from moveeasy.application.ports import Clock, MoveReader, MoveRepository
from moveeasy.application.profile.ports import ProfileReader
from moveeasy.domain.move_profile import (
    LegacySources,
    MoveProfile,
    apply_changes,
    resolve_profile,
)
from moveeasy.domain.planner_rules import validate_move_date

logger = logging.getLogger("moveeasy.profile")


class ResolveProfile(ProfileReader):
    """Combina lo guardado en `Move` con las fuentes antiguas (§4.2). Solo lee."""

    def __init__(
        self, moves: MoveReader, budget: BudgetInputsReader, planners: PlannerReader
    ) -> None:
        self._moves, self._budget, self._planners = moves, budget, planners

    async def get(self, owner_id: UUID, move_id: UUID) -> MoveProfile | None:
        move = await self._moves.get(owner_id, move_id)
        if move is None:
            return None
        stored = await self._budget.get(owner_id, move_id)
        planner = await self._planners.get(owner_id, move_id)
        legacy = LegacySources(
            budget=stored.inputs if stored else None,
            planner_date=planner.move_date if planner else None,
            planner_mode=planner.profile.moving_mode if planner else None,
            planner_elevator_origin=planner.profile.elevator_origin if planner else None,
            planner_elevator_destination=planner.profile.elevator_destination if planner else None,
        )
        resolved = resolve_profile(move.move_date, move.profile, legacy)
        return replace(resolved, updated_at=move.updated_at)


class GetMoveProfile:
    def __init__(self, profiles: ProfileReader) -> None:
        self._profiles = profiles

    async def execute(self, owner_id: UUID, move_id: UUID) -> MoveProfile:
        """Funciona aunque nunca se haya guardado nada. `ResourceNotFoundError` si no es del
        usuario."""
        profile = await self._profiles.get(owner_id, move_id)
        if profile is None:
            raise ResourceNotFoundError
        return profile


class UpdateMoveProfile:
    def __init__(
        self,
        moves: MoveRepository,
        profiles: ProfileReader,
        municipalities: MunicipalityCatalog,
        calendar: LocalCalendar,
        clock: Clock,
    ) -> None:
        self._moves, self._profiles, self._municipalities = moves, profiles, municipalities
        self._calendar, self._clock = calendar, clock

    async def execute(
        self, owner_id: UUID, move_id: UUID, changes: Mapping[str, Any]
    ) -> MoveProfile:
        """Cambio parcial: solo las claves presentes se tocan y `None` borra el campo. Devuelve el
        perfil resuelto. `ResourceNotFoundError`, `InvalidMoveDateError`,
        `UnknownMunicipalityError`, `InvalidScenarioError` e `InvalidMoveProfileError`."""
        move = await self._moves.get(owner_id, move_id)
        if move is None:
            raise ResourceNotFoundError
        move_date = move.move_date
        if "move_date" in changes:
            move_date = changes["move_date"]
            # Una fecha antigua ya guardada no impide cambiar otros datos: solo se valida si cambia
            if move_date is not None and move_date != move.move_date:
                validate_move_date(move_date, self._calendar.today())
        rest = {k: v for k, v in changes.items() if k != "move_date"}
        fields = apply_changes(move.profile, rest)
        for key in ("origin_municipality", "destination_municipality"):
            if rest.get(key) is not None:  # solo los que llegan: uno antiguo no bloquea el resto
                self._municipalities.get(rest[key])
        updated = replace(move, move_date=move_date, profile=fields, updated_at=self._clock.now())
        if not await self._moves.save_profile(updated):
            raise ResourceNotFoundError
        logger.info(
            "profile_saved move_id=%s owner_id=%s fields=%s",
            move_id,
            owner_id,
            ",".join(sorted(changes)),
        )
        profile = await self._profiles.get(owner_id, move_id)
        if profile is None:  # borrada entre medias
            raise ResourceNotFoundError
        return profile
