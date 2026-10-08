"""Umbrales del dominio (spec 01 §5). Único lugar donde se definen."""

import re
from decimal import Decimal

MIN_CONFIDENCE = 0.40  # por debajo se descarta (RN-04)
HIGH_CONFIDENCE = 0.70  # a partir de aquí, nivel "alta"

MIN_QUANTITY = 1  # RN-03
MAX_QUANTITY = 50

MAX_ITEMS = 100  # RN-08: objetos distintos tras la fusión

UNUSUAL_VOLUME_M3 = Decimal("60")  # RN-09: se avisa si el total lo supera

ESTIMATED_MIN_M3 = Decimal("0.01")  # RN-06
ESTIMATED_MAX_M3 = Decimal("3.00")

MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_MIME_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})

OTHER_KEY = "otro"
CATALOG_KEY_PATTERN = re.compile(r"[a-z][a-z0-9_]{1,49}")
SEMVER_PATTERN = re.compile(r"\d+\.\d+\.\d+")
VOLUME_PLACES = Decimal("0.01")  # RN-02: 2 decimales

# Spec 02 (cajas y materiales)
MIN_LABEL_LENGTH = 1  # §4.2: longitud de la etiqueta tras strip()
MAX_LABEL_LENGTH = 60
MIN_ROOMS = 1  # §6.2: habitaciones por petición
MAX_ROOMS = 30
FILL_FACTOR_MIN = Decimal("0.50")  # §4.3
FILL_FACTOR_MAX = Decimal("1.00")
SAFETY_MARGIN_MIN = Decimal("0.00")
SAFETY_MARGIN_MAX = Decimal("0.50")

# Override de cuota diaria de análisis por usuario (spec 03b, RN-8): rango permitido
MIN_QUOTA_OVERRIDE = 0
MAX_QUOTA_OVERRIDE = 1000

# Spec 06 (inventario y catálogo ampliado)
# Rango del volumen UNITARIO de una entrada de catálogo (se valida al cargar el fichero). El suelo
# admite un libro de bolsillo (~0,0004 m³). El techo deja margen a un armario grande medido como
# paralelepípedo envolvente (puede pasar de 3 m³; hoy el máximo del catálogo es 2,8 m³).
CATALOG_VOLUME_MIN_M3 = Decimal("0.0001")
CATALOG_VOLUME_MAX_M3 = Decimal("5")
# RN-12: cantidad máxima de las entradas `bulk` (el resto de objetos, MAX_QUANTITY)
MAX_BULK_QUANTITY = 1000
MAX_UNIT_LENGTH = 30  # texto de la unidad ("pieza", "libro", "fardo"...)
MAX_ALIAS_LENGTH = 40

# Valores por defecto de los límites del inventario (spec 06 §5). Los de recuento son
# configurables (Settings) y los valida la capa de aplicación; estos son los de serie.
MAX_NAME_LENGTH = 80  # mudanza, habitación y objeto
MAX_NOTES_LENGTH = 200
MAX_DIMENSION_CM = Decimal("1000")  # 10 m: más es un error de entrada
DEFAULT_MAX_MOVES_PER_USER = 5
DEFAULT_MAX_ROOMS_PER_MOVE = 30
DEFAULT_MAX_ITEMS_PER_ROOM = 300
# RN-12: tope del volumen TOTAL de una línea (cantidad × volumen unitario). Es configurable y no
# puede bajar de CATALOG_VOLUME_MAX_M3, para que siempre quepa al menos una unidad de catálogo.
DEFAULT_MAX_OBJECT_VOLUME_M3 = Decimal("25")
# Máximo de cajas de un plan: acota el trabajo y el tamaño de la respuesta (una casa real ronda
# las cientos de cajas). Configurable; se rechaza con un error de límite de recursos.
DEFAULT_MAX_PLAN_BOXES = 5000

# Spec 08 (etiquetas de cajas)
MAX_ITEMS_PER_LABEL = 8  # líneas de contenido por etiqueta; el resto se resume
DEFAULT_MAX_BOXES_PER_PDF = 200
LABEL_NAME_MAX_CHARS = 60  # nombre de objeto: 2 líneas de ~30 caracteres
LABEL_ROOM_MAX_CHARS = 30
LABEL_MOVE_MAX_CHARS = 40
