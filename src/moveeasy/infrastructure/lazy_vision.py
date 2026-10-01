from collections.abc import Callable

from moveeasy.application.dto import SanitizedImage
from moveeasy.application.ports import VisionAnalyzer
from moveeasy.domain.analysis import RawDetection
from moveeasy.domain.enums import RoomType


class LazyVisionAnalyzer(VisionAnalyzer):
    """Construye el analizador real en la primera llamada.

    Permite arrancar sin GEMINI_API_KEY (spec 00) y que una imagen inválida se rechace
    con 400/415 antes de que falte la configuración del proveedor.
    """

    def __init__(self, factory: Callable[[], VisionAnalyzer]) -> None:
        self._factory = factory
        self._analyzer: VisionAnalyzer | None = None

    async def analyze(
        self, image: SanitizedImage, room_type: RoomType, allowed_keys: list[str]
    ) -> list[RawDetection]:
        if self._analyzer is None:
            self._analyzer = self._factory()
        return await self._analyzer.analyze(image, room_type, allowed_keys)
