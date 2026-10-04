"""Fakes escritos a mano de los puertos de aplicación. Registran cada llamada."""

from moveeasy.application.dto import SanitizedImage
from moveeasy.application.ports import CatalogRepository, ImageSanitizer, VisionAnalyzer
from moveeasy.domain.analysis import RawDetection
from moveeasy.domain.catalog import Catalog
from moveeasy.domain.enums import RoomType
from moveeasy.domain.value_objects import ImageInput


class FakeImageSanitizer(ImageSanitizer):
    def __init__(self, result: SanitizedImage | None = None, error: Exception | None = None):
        self.result = result or SanitizedImage(data=b"\xff\xd8\xffsanitized", width=640, height=480)
        self.error = error
        self.calls: list[ImageInput] = []

    async def sanitize(self, image: ImageInput) -> SanitizedImage:
        self.calls.append(image)
        if self.error is not None:
            raise self.error
        return self.result


class FakeVisionAnalyzer(VisionAnalyzer):
    def __init__(
        self, detections: list[RawDetection] | None = None, error: Exception | None = None
    ):
        self.detections = detections or []
        self.error = error
        self.calls: list[tuple[SanitizedImage, RoomType, list[str]]] = []

    async def analyze(
        self, image: SanitizedImage, room_type: RoomType, allowed_keys: list[str]
    ) -> list[RawDetection]:
        self.calls.append((image, room_type, allowed_keys))
        if self.error is not None:
            raise self.error
        return list(self.detections)


class FakeCatalogRepository(CatalogRepository):
    def __init__(self, catalog: Catalog):
        self.catalog = catalog
        self.calls = 0

    def get_catalog(self) -> Catalog:
        self.calls += 1
        return self.catalog


# --- Spec 02 -----------------------------------------------------------------------------------

from moveeasy.application.ports import PackingRulesRepository  # noqa: E402
from moveeasy.domain.packing import PackingRules  # noqa: E402
from moveeasy.domain.services import PackingCalculator  # noqa: E402


class FakePackingRulesRepository(PackingRulesRepository):
    def __init__(self, rules: PackingRules):
        self.rules = rules
        self.calls = 0

    def get_rules(self) -> PackingRules:
        self.calls += 1
        return self.rules


class SpyPackingCalculator(PackingCalculator):
    """Calculador real que registra con qué se le llamó."""

    def __init__(self):
        super().__init__()
        self.calls: list[tuple] = []

    def calculate(self, rooms, content_level, rules, catalog_version):
        self.calls.append((list(rooms), content_level, rules, catalog_version))
        return super().calculate(rooms, content_level, rules, catalog_version)
