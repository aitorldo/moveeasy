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
    # Spec 06 §6: categorías del catálogo ampliado. Las cuatro anteriores no cambian (los
    # materiales de la spec 02 dependen de MUEBLE y ELECTRODOMESTICO).
    LIBROS = "libros"
    ROPA = "ropa"
    TEXTIL = "textil"
    CALZADO = "calzado"
    CUADROS = "cuadros"
    ESPEJOS = "espejos"
    MENAJE = "menaje"
    CRISTALERIA = "cristaleria"
    ELECTRODOMESTICO_PEQUENO = "electrodomestico_pequeno"
    ELECTRONICA = "electronica"
    JUGUETES = "juguetes"
    DECORACION = "decoracion"
    PLANTAS = "plantas"
    OFICINA = "oficina"


class FillLevel(StrEnum):
    """Franja de llenado de un contenedor a granel (spec 06 RN-1). Enum cerrado."""

    BAJO = "bajo"
    MEDIO = "medio"
    ALTO = "alto"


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
    # Spec 06 RN-2/RN-5: objetos sin catalogar que quedan pendientes de revisión
    UNCATALOGED_WITHOUT_VOLUME = "UNCATALOGED_WITHOUT_VOLUME"
    UNCATALOGED_VOLUME_CLAMPED = "UNCATALOGED_VOLUME_CLAMPED"


class InvalidImageReason(StrEnum):
    EMPTY = "EMPTY"
    TOO_LARGE = "TOO_LARGE"
    UNSUPPORTED_TYPE = "UNSUPPORTED_TYPE"
    SIGNATURE_MISMATCH = "SIGNATURE_MISMATCH"
    CORRUPTED = "CORRUPTED"  # la detecta el saneador (infra), pero el error es único


class BoxSize(StrEnum):
    PEQUENA = "pequena"
    MEDIANA = "mediana"
    GRANDE = "grande"


class ContentKind(StrEnum):
    LIBROS = "libros"
    ROPA = "ropa"
    TEXTIL = "textil"
    VARIOS = "varios"
    MENAJE = "menaje"
    ELECTRONICA = "electronica"


class ContentLevel(StrEnum):
    MINIMALISTA = "minimalista"
    NORMAL = "normal"
    ABUNDANTE = "abundante"


class Material(StrEnum):
    # El orden de declaración es el orden de las líneas de materiales del plan (CA-08).
    CINTA_ADHESIVA = "cinta_adhesiva"
    ROTULADOR = "rotulador"
    ETIQUETA = "etiqueta"
    PLASTICO_BURBUJA = "plastico_burbuja"
    PAPEL_EMBALAR = "papel_embalar"
    FILM_ESTIRABLE = "film_estirable"
    MANTA_PROTECCION = "manta_proteccion"
    CANTONERA = "cantonera"


class MaterialUnit(StrEnum):
    ROLLO = "rollo"
    UNIDAD = "unidad"
    KG = "kg"


class PackingWarning(StrEnum):
    EMPTY_PLAN = "EMPTY_PLAN"
    ESTIMATED_ITEMS_INCLUDED = "ESTIMATED_ITEMS_INCLUDED"
    ROOM_WITHOUT_BOXES = "ROOM_WITHOUT_BOXES"


class WeakPasswordReason(StrEnum):
    TOO_SHORT = "too_short"
    TOO_LONG = "too_long"
    BLANK = "blank"
    COMMON = "common"
    EQUALS_EMAIL = "equals_email"


class VolumeSource(StrEnum):
    """De dónde sale el volumen unitario de un objeto del inventario (spec 06 §5)."""

    CATALOG = "catalog"
    MODEL_ESTIMATE = "model_estimate"
    USER = "user"


class ItemStatus(StrEnum):
    CONFIRMED = "confirmed"
    NEEDS_REVIEW = "needs_review"  # sin catalogar: pendiente de que el usuario lo resuelva


class ItemSource(StrEnum):
    AI = "ai"
    MANUAL = "manual"


class ImportMode(StrEnum):
    """Cómo se guarda una propuesta de análisis en una habitación (spec 06 RN-9)."""

    ADD = "add"  # solo añade
    REPLACE_AI = "replace_ai"  # sustituye los objetos de la IA no editados por el usuario
