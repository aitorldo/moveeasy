from abc import ABC, abstractmethod

from moveeasy.application.dto import SanitizedImage
from moveeasy.domain.analysis import RawDetection
from moveeasy.domain.catalog import Catalog
from moveeasy.domain.enums import RoomType
from moveeasy.domain.packing import PackingRules
from moveeasy.domain.value_objects import ImageInput


class VisionAnalyzer(ABC):
    @abstractmethod
    async def analyze(
        self, image: SanitizedImage, room_type: RoomType, allowed_keys: list[str]
    ) -> list[RawDetection]:
        """Detecta objetos en la imagen. Puede lanzar los errores `Vision*` de application."""


class CatalogRepository(ABC):
    @abstractmethod
    def get_catalog(self) -> Catalog:
        """Síncrono: el catálogo vive en memoria."""


class ImageSanitizer(ABC):
    @abstractmethod
    async def sanitize(self, image: ImageInput) -> SanitizedImage:
        """Quita metadatos, redimensiona y re-codifica. `InvalidImageError(CORRUPTED)` si falla."""


class PackingRulesRepository(ABC):
    @abstractmethod
    def get_rules(self) -> PackingRules:
        """Síncrono: las reglas viven en memoria, cargadas al arrancar."""


class ReadinessProbe(ABC):
    @abstractmethod
    async def check(self) -> bool:
        """¿Están disponibles las dependencias externas (BD)? Nunca lanza: devuelve False."""
