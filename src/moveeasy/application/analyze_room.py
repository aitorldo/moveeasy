from moveeasy.application.dto import AnalyzeRoomCommand, RoomAnalysisResult
from moveeasy.application.ports import CatalogRepository, ImageSanitizer, VisionAnalyzer
from moveeasy.domain.services import RoomAnalysisBuilder
from moveeasy.domain.value_objects import ImageInput


class AnalyzeRoom:
    """Spec 01 §6.2. No guarda la imagen ni la pasa a ningún puerto salvo saneador y analizador."""

    def __init__(
        self,
        sanitizer: ImageSanitizer,
        analyzer: VisionAnalyzer,
        catalog_repository: CatalogRepository,
        builder: RoomAnalysisBuilder | None = None,
    ) -> None:
        self._sanitizer = sanitizer
        self._analyzer = analyzer
        self._catalog_repository = catalog_repository
        self._builder = builder or RoomAnalysisBuilder()

    async def execute(self, command: AnalyzeRoomCommand) -> RoomAnalysisResult:
        image = ImageInput(command.image_bytes, command.declared_mime)  # 1: valida
        sanitized = await self._sanitizer.sanitize(image)  # 2
        catalog = self._catalog_repository.get_catalog()  # 3
        detections = await self._analyzer.analyze(  # 4
            sanitized, command.room_type, catalog.keys
        )
        analysis = self._builder.build(command.room_type, detections, catalog)  # 5
        return RoomAnalysisResult.from_analysis(analysis)  # 6
