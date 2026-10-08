"""Spec 08: `GET /moves/{id}/box-labels.pdf`. Calcula el plan COMPLETO de la mudanza (así la
numeración no depende del filtro), selecciona las cajas pedidas y delega el dibujo en el puerto
`LabelRenderer`. El PDF vive solo en memoria: no se guarda en ningún sitio."""

import asyncio
import logging
import time
from dataclasses import dataclass
from uuid import UUID

from moveeasy.application.build_packing_plan import BuildPackingPlan
from moveeasy.application.errors import LabelRenderError, ResourceNotFoundError
from moveeasy.application.ports import LabelRenderer, MoveReader
from moveeasy.domain.enums import ContentLevel
from moveeasy.domain.exceptions import NoBoxesMatchError, TooManyBoxesError
from moveeasy.domain.labels import (
    BoxLabel,
    LabelContentPolicy,
    LabelLayout,
    NumberedBox,
    number_plan_boxes,
)

# Solo metadatos (ids, recuentos, layout, duración): jamás nombres ni contenido (spec 08 §5.6)
logger = logging.getLogger("moveeasy.labels")


@dataclass(frozen=True)
class LabelFilters:
    room_id: UUID | None = None
    box_ids: tuple[str, ...] = ()


class GenerateBoxLabels:
    def __init__(
        self,
        moves: MoveReader,
        plan_builder: BuildPackingPlan,
        renderer: LabelRenderer,
        *,
        max_boxes: int,
        render_timeout_s: float,
        max_pdf_bytes: int,
        policy: LabelContentPolicy | None = None,
    ) -> None:
        self._moves, self._plan, self._renderer = moves, plan_builder, renderer
        self._max_boxes = max_boxes
        self._timeout, self._max_bytes = render_timeout_s, max_pdf_bytes
        self._policy = policy or LabelContentPolicy()

    async def execute(
        self,
        owner_id: UUID,
        move_id: UUID,
        filters: LabelFilters | None = None,
        layout: LabelLayout = LabelLayout.SHEET_A4,
        content_level: ContentLevel = ContentLevel.NORMAL,
    ) -> bytes:
        filters = filters or LabelFilters()
        # La propiedad se comprueba AQUÍ, no solo en la API (spec 08 §7). Mudanza, habitación o
        # caja ajenas o inexistentes dan el mismo `ResourceNotFoundError` (404 uniforme).
        move = await self._moves.get(owner_id, move_id)
        if move is None:
            raise ResourceNotFoundError
        if len(filters.box_ids) > self._max_boxes:
            raise TooManyBoxesError("demasiados ids de caja")

        # Plan completo (nunca filtrado) y con el MISMO nivel de contenido que ve el usuario
        view = await self._plan.execute(owner_id, move_id, None, content_level)
        every_box = number_plan_boxes(view.plan.rooms)
        if filters.room_id is not None:
            known = {r.room_key for r in view.plan.rooms} | {str(r.id) for r in view.omitted_rooms}
            if str(filters.room_id) not in known:
                raise ResourceNotFoundError
        selected = self._select(every_box, filters)
        if not selected:
            raise NoBoxesMatchError("no hay cajas que etiquetar")
        if len(selected) > self._max_boxes:
            raise TooManyBoxesError("demasiadas cajas para un PDF")

        names = {r.room_key: r.label for r in view.plan.rooms}
        labels = [
            self._policy.build(
                box,
                total=len(every_box),
                room_name=names[box.room_key],
                move_id=move.id,
                move_name=move.name,
                move_date=move.move_date,
            )
            for box in selected
        ]
        started = time.monotonic()
        pdf = await self._render(labels, layout)
        logger.info(
            "box_labels_generated move_id=%s labels=%d layout=%s bytes=%d ms=%d",
            move.id,
            len(labels),
            layout.value,
            len(pdf),
            (time.monotonic() - started) * 1000,
        )
        return pdf

    @staticmethod
    def _select(every_box: tuple[NumberedBox, ...], filters: LabelFilters) -> list[NumberedBox]:
        selected = list(every_box)
        if filters.box_ids:
            wanted = set(filters.box_ids)  # duplicados fuera (caso 11)
            if not wanted <= {n.box.id for n in every_box}:
                raise ResourceNotFoundError  # sin PDF parcial (caso 10)
            selected = [n for n in selected if n.box.id in wanted]
        if filters.room_id is not None:
            selected = [n for n in selected if n.room_key == str(filters.room_id)]
        return selected  # ya viene en orden de número

    async def _render(self, labels: list[BoxLabel], layout: LabelLayout) -> bytes:
        try:
            pdf = await asyncio.wait_for(
                asyncio.to_thread(self._renderer.render, labels, layout), self._timeout
            )
        except Exception as error:  # motor, tiempo o memoria: nada interno sale al cliente
            logger.error("box_labels_failed labels=%d error=%s", len(labels), type(error).__name__)
            raise LabelRenderError from error
        if len(pdf) > self._max_bytes:
            logger.error("box_labels_failed labels=%d error=too_large", len(labels))
            raise LabelRenderError
        return pdf
