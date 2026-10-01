from enum import StrEnum


class RoomType(StrEnum):
    SALON = "salon"
    DORMITORIO = "dormitorio"
    COCINA = "cocina"
    BANO = "bano"
    COMEDOR = "comedor"
    DESPACHO = "despacho"
    INFANTIL = "infantil"
    TRASTERO = "trastero"
    TERRAZA = "terraza"
    OTRO = "otro"


class ItemCategory(StrEnum):
    MUEBLE = "mueble"
    ELECTRODOMESTICO = "electrodomestico"
    VOLUMINOSO = "voluminoso"
    OTRO = "otro"


class ConfidenceLevel(StrEnum):
    ALTA = "alta"
    MEDIA = "media"


class AnalysisWarning(StrEnum):
    NO_ITEMS_DETECTED = "NO_ITEMS_DETECTED"
    LOW_CONFIDENCE_DISCARDED = "LOW_CONFIDENCE_DISCARDED"
    UNKNOWN_KEY_RECLASSIFIED = "UNKNOWN_KEY_RECLASSIFIED"
    ESTIMATED_ITEM_DISCARDED = "ESTIMATED_ITEM_DISCARDED"
    QUANTITY_CLAMPED = "QUANTITY_CLAMPED"
    TOO_MANY_ITEMS = "TOO_MANY_ITEMS"
    UNUSUAL_VOLUME = "UNUSUAL_VOLUME"


class InvalidImageReason(StrEnum):
    EMPTY = "EMPTY"
    TOO_LARGE = "TOO_LARGE"
    UNSUPPORTED_TYPE = "UNSUPPORTED_TYPE"
    SIGNATURE_MISMATCH = "SIGNATURE_MISMATCH"
    CORRUPTED = "CORRUPTED"  # la detecta el saneador (infra), pero el error es único
