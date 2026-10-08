"""Spec 08 §6: parámetros de query de `GET /moves/{id}/box-labels.pdf` y cabeceras de descarga."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from moveeasy.domain.enums import ContentLevel
from moveeasy.domain.labels import LabelLayout

# `{uuid de la habitación}-{tamaño}-{n}`: el id estable de `PlanBox`. Se valida el FORMATO aquí;
# que la caja exista y sea del usuario lo decide el caso de uso (404 uniforme).
BoxId = Annotated[
    str,
    StringConstraints(
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
        r"-(pequena|mediana|grande)-[0-9]{1,6}$",
        max_length=80,
    ),
]

# Tope duro del esquema; el máximo configurable (MAX_BOXES_PER_PDF) lo aplica el caso de uso
_HARD_MAX_BOX_IDS = 2000


class BoxLabelsQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")  # un parámetro desconocido es un 422, no se ignora

    layout: LabelLayout = LabelLayout.SHEET_A4
    # El mismo nivel que el plan de cajas en pantalla: sin él, las etiquetas podrían no coincidir
    content_level: ContentLevel = ContentLevel.NORMAL
    room_id: UUID | None = None
    box_ids: list[BoxId] = Field(default_factory=list, max_length=_HARD_MAX_BOX_IDS)


# El nombre del fichero NO lleva texto del usuario: solo el layout, en `[a-z0-9-]` (A03)
FILENAME_SLUGS: dict[LabelLayout, str] = {
    LabelLayout.SHEET_A4: "hoja-a4",
    LabelLayout.SINGLE_A6: "una-a6",
}


def download_headers(layout: LabelLayout) -> dict[str, str]:
    filename = f"moveeasy-etiquetas-{FILENAME_SLUGS[layout]}.pdf"
    return {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    }
