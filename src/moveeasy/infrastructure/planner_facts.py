"""Spec 09 §4 y §7: `PlanFactsProvider` sobre el caso de uso del plan de cajas existente.

No duplica el cálculo: reutiliza `BuildPackingPlan` (3 lecturas y el reparto completo en cajas,
sin caché). Por eso solo se invoca al crear el planificador, al cambiar fecha o perfil y al
regenerar. De él solo se leen HECHOS; nunca se guardan cifras en los textos de las tareas (D5).
"""

from uuid import UUID

from moveeasy.application.build_packing_plan import BuildPackingPlan
from moveeasy.application.errors import ResourceNotFoundError
from moveeasy.application.planner.ports import PlanFactsProvider
from moveeasy.domain.enums import ContentLevel
from moveeasy.domain.exceptions import InvalidInventoryError
from moveeasy.domain.planner import PlanFacts


class PackingPlanFactsProvider(PlanFactsProvider):
    def __init__(self, build_plan: BuildPackingPlan) -> None:
        self._build_plan = build_plan

    async def get_facts(self, owner_id: UUID, move_id: UUID) -> PlanFacts:
        """`has_fragile_items`: hay cajas delicadas (incluye el contenido delicado estimado);
        `total_boxes`: cajas del plan con nivel de contenido `normal`. Sin plan calculable
        (mudanza sin objetos, plan demasiado grande o inventario inválido) devuelve `PlanFacts()`:
        el checklist genérico sigue funcionando y las tareas que dependen de hechos no aparecen."""
        try:
            view = await self._build_plan.execute(owner_id, move_id, None, ContentLevel.NORMAL)
        except (ResourceNotFoundError, InvalidInventoryError):  # PlanTooLargeError es subclase
            return PlanFacts()
        total = sum(len(room.boxes) for room in view.plan.rooms)
        if total == 0:
            return PlanFacts()
        return PlanFacts(has_fragile_items=view.plan.fragile_boxes > 0, total_boxes=total)
