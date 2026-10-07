"""Etiquetas FIJAS de `tool_status` (spec 07b §8, AC-09): salen de este mapa, nunca del LLM, y no
llevan argumentos ni resultados."""

from dataclasses import dataclass

from moveeasy.domain.assistant import ToolState


@dataclass(frozen=True)
class ToolLabels:
    running: str
    done: str
    failed: str

    def for_state(self, state: ToolState) -> str:
        return {
            ToolState.RUNNING: self.running,
            ToolState.DONE: self.done,
            ToolState.FAILED: self.failed,
        }[state]


TOOL_LABELS: dict[str, ToolLabels] = {
    "list_rooms": ToolLabels(
        "Consultando tus habitaciones…",
        "Habitaciones consultadas",
        "No se pudieron consultar tus habitaciones",
    ),
    "get_room_objects": ToolLabels(
        "Consultando los objetos de la habitación…",
        "Objetos de la habitación consultados",
        "No se pudieron consultar los objetos de la habitación",
    ),
    "list_boxes": ToolLabels(
        "Consultando tus cajas…", "Cajas consultadas", "No se pudieron consultar tus cajas"
    ),
    "get_box_contents": ToolLabels(
        "Consultando el contenido de la caja…",
        "Contenido de la caja consultado",
        "No se pudo consultar el contenido de la caja",
    ),
    "explain_box_estimate": ToolLabels(
        "Consultando cómo se calculó la estimación de cajas…",
        "Estimación de cajas consultada",
        "No se pudo consultar la estimación de cajas",
    ),
    "list_fragile_items": ToolLabels(
        "Buscando tus objetos frágiles…",
        "Objetos frágiles consultados",
        "No se pudieron consultar tus objetos frágiles",
    ),
}


def label_for(tool: str, state: ToolState) -> str | None:
    """`None` si la herramienta no está en el mapa (p. ej. un nombre inventado por el modelo): en
    ese caso no se emite ningún estado."""
    labels = TOOL_LABELS.get(tool)
    return None if labels is None else labels.for_state(state)
