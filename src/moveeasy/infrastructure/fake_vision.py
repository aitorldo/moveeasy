from moveeasy.application.dto import SanitizedImage
from moveeasy.application.ports import VisionAnalyzer
from moveeasy.domain.analysis import RawDetection
from moveeasy.domain.enums import RoomType

# (catalog_key, cantidad, confianza) por tipo de habitación. Todas las claves existen en el
# catálogo v1.0.0 y todas las confianzas son "alta": no producen warnings.
_DETECTIONS: dict[RoomType, tuple[tuple[str, int, float], ...]] = {
    RoomType.SALON: (
        ("sofa_3_plazas", 1, 0.95),
        ("mesa_centro", 1, 0.90),
        ("mueble_tv", 1, 0.88),
        ("televisor", 1, 0.92),
        ("lampara_pie", 1, 0.80),
    ),
    RoomType.DORMITORIO: (
        ("cama_doble", 1, 0.96),
        ("mesita_noche", 2, 0.90),
        ("armario_3_puertas", 1, 0.90),
        ("comoda", 1, 0.85),
    ),
    RoomType.COCINA: (("frigorifico", 1, 0.97), ("lavavajillas", 1, 0.90), ("microondas", 1, 0.88)),
    RoomType.BANO: (("lavadora", 1, 0.90), ("espejo_grande", 1, 0.80)),
    RoomType.COMEDOR: (("mesa_comedor", 1, 0.95), ("silla", 4, 0.92), ("aparador", 1, 0.85)),
    RoomType.DESPACHO: (
        ("escritorio", 1, 0.95),
        ("silla_oficina", 1, 0.90),
        ("estanteria", 1, 0.88),
    ),
    RoomType.INFANTIL: (("cama_individual", 1, 0.93), ("escritorio", 1, 0.80), ("comoda", 1, 0.85)),
    RoomType.TRASTERO: (("bicicleta", 1, 0.90), ("estanteria", 2, 0.85)),
    RoomType.TERRAZA: (("mesa_terraza", 1, 0.90), ("silla", 4, 0.88), ("planta_grande", 2, 0.80)),
    RoomType.OTRO: (("silla", 2, 0.90), ("mesa_centro", 1, 0.80)),
}


class FakeVisionAnalyzer(VisionAnalyzer):
    """Respuestas fijas para dev: sin red, sin API key, sin mirar la imagen."""

    async def analyze(
        self, image: SanitizedImage, room_type: RoomType, allowed_keys: list[str]
    ) -> list[RawDetection]:
        return [
            RawDetection(key, quantity, confidence, None)
            for key, quantity, confidence in _DETECTIONS[room_type]
            if key in allowed_keys
        ]
