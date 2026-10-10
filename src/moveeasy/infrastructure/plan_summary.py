"""Spec 11 D10: `PlanSummaryProvider` sobre el caso de uso del plan de cajas existente.

No duplica el cálculo: reutiliza `BuildPackingPlan` (lecturas y reparto completo en cajas, sin
caché) con el nivel de contenido `normal`, como el planificador. De él solo se LEEN el volumen
(cajas más mobiliario: el volumen de carga que cotizan las empresas) y las cantidades de cajas y
materiales por código.
"""

from decimal import Decimal
from uuid import UUID

from moveeasy.application.budget.ports import PlanSummaryProvider
from moveeasy.application.build_packing_plan import BuildPackingPlan
from moveeasy.domain.budget import PlanSummary
from moveeasy.domain.enums import BoxSize, ContentLevel, PackingWarning
from moveeasy.domain.exceptions import NoInventoryError

BOX_CODES = {
    BoxSize.PEQUENA: "caja_pequena",
    BoxSize.MEDIANA: "caja_mediana",
    BoxSize.GRANDE: "caja_grande",
}


class PackingPlanSummaryProvider(PlanSummaryProvider):
    def __init__(self, build_plan: BuildPackingPlan) -> None:
        self._build_plan = build_plan

    async def get_summary(self, owner_id: UUID, move_id: UUID) -> PlanSummary:
        """`ResourceNotFoundError` si la mudanza no es del usuario; `NoInventoryError` si el plan
        está vacío (sin volumen); `PlanTooLargeError` si el plan supera el máximo de cajas."""
        view = await self._build_plan.execute(owner_id, move_id, None, ContentLevel.NORMAL)
        plan = view.plan
        if plan.total_volume <= 0 or PackingWarning.EMPTY_PLAN in plan.warnings:
            raise NoInventoryError("Sin inventario")
        quantities = {BOX_CODES[size]: n for size, n in plan.boxes_to_buy.items() if n > 0}
        quantities.update({line.material.value: line.quantity for line in plan.materials})
        return PlanSummary(
            volume_m3=Decimal(plan.total_volume),
            quantities=quantities,
            total_boxes=sum(plan.boxes_to_buy.values()),
            fragile_boxes=plan.fragile_boxes,
            provisional_count=plan.provisional_count,
            has_estimated_items=PackingWarning.ESTIMATED_ITEMS_INCLUDED in plan.warnings,
        )
