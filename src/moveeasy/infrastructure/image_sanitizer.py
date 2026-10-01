import asyncio
import io

from PIL import Image, ImageOps

from moveeasy.application.dto import SanitizedImage
from moveeasy.application.ports import ImageSanitizer
from moveeasy.domain.enums import InvalidImageReason
from moveeasy.domain.exceptions import InvalidImageError
from moveeasy.domain.value_objects import ImageInput

MAX_IMAGE_PIXELS = 40_000_000  # R-03: protección frente a decompression bombs
MAX_SIDE_PX = 2048
JPEG_QUALITY = 85

Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


class PillowImageSanitizer(ImageSanitizer):
    """Re-codifica a JPEG sin metadatos y con el lado mayor <= 2048 px (spec 01 §7.2)."""

    async def sanitize(self, image: ImageInput) -> SanitizedImage:
        return await asyncio.to_thread(self._sanitize, image.data)

    @staticmethod
    def _sanitize(data: bytes) -> SanitizedImage:
        try:
            with Image.open(io.BytesIO(data)) as source:
                if source.width * source.height > MAX_IMAGE_PIXELS:
                    raise ValueError("demasiados píxeles")
                oriented = ImageOps.exif_transpose(source)  # carga los píxeles (falla si truncada)
                oriented.load()
                # JPEG no admite alfa: se aplana sobre blanco. Al volcar los píxeles a una imagen
                # nueva no se arrastra ningún metadato (EXIF, GPS, XMP, ICC).
                rgba = oriented.convert("RGBA")
                clean = Image.new("RGB", rgba.size, "white")
                clean.paste(rgba, mask=rgba.getchannel("A"))
            clean.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))  # solo reduce, nunca amplía
            out = io.BytesIO()
            clean.save(out, "JPEG", quality=JPEG_QUALITY)
        except Exception as exc:  # Pillow: OSError, SyntaxError, ValueError, bombas...
            raise InvalidImageError(InvalidImageReason.CORRUPTED) from exc
        return SanitizedImage(data=out.getvalue(), width=clean.width, height=clean.height)
