import re

from moveeasy.infrastructure.config import Settings

# En dev, además de ALLOWED_ORIGINS, se admite localhost en cualquier puerto (y nada más).
DEV_ORIGIN_REGEX = r"https?://(localhost|127\.0\.0\.1)(:\d{1,5})?"
_DEV_ORIGIN = re.compile(DEV_ORIGIN_REGEX)


def is_origin_allowed(origin: str, settings: Settings) -> bool:
    if origin in settings.allowed_origins:
        return True
    return settings.allow_dev_origins and _DEV_ORIGIN.fullmatch(origin) is not None
