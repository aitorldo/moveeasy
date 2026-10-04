from decimal import Decimal

import pytest

from moveeasy.domain.catalog import Catalog, CatalogItem
from moveeasy.domain.enums import ItemCategory


def item(key, volume, category=ItemCategory.MUEBLE, fragile=False, name=None):
    return CatalogItem(
        key=key,
        name=name or key.capitalize(),
        volume_m3=Decimal(str(volume)),
        category=category,
        fragile=fragile,
    )


@pytest.fixture
def catalog() -> Catalog:
    return Catalog(
        version="1.0.0",
        items=[
            item("sofa_3_plazas", "2.00", name="Sofá 3 plazas"),
            item("silla", "0.20", name="Silla"),
            item("mesa_comedor", "0.80", name="Mesa de comedor"),
            item("televisor", "0.20", ItemCategory.ELECTRODOMESTICO, fragile=True),
            item("otro", "0.10", ItemCategory.OTRO, name="Otro objeto"),
        ],
    )


# --- Spec 02: reglas de embalaje v1.0.0 (§7.2) construidas en código, sin leer JSON ------------

from dataclasses import replace  # noqa: E402

from moveeasy.domain.enums import BoxSize, ContentKind, ContentLevel, RoomType  # noqa: E402
from moveeasy.domain.packing import (  # noqa: E402
    BoxSpec,
    ContentRule,
    InventoryItem,
    KindPacking,
    MaterialRules,
    PackingRules,
    RoomInventory,
)
from moveeasy.domain.value_objects import Volume  # noqa: E402

D = Decimal
K = ContentKind


def rule(kind: ContentKind, volume) -> ContentRule:
    return ContentRule(kind, D(str(volume)))


def v100_material_rules() -> MaterialRules:
    return MaterialRules(
        cinta_boxes_per_roll=D("15"),
        rotulador_boxes_per_unit=D("40"),
        etiquetas_per_box=D("1"),
        burbuja_units_per_roll=D("3"),
        papel_kg_per_fragile_box=D("1"),
        film_furniture_units_per_roll=D("5"),
        manta_min_unit_volume_m3=D("0.50"),
        mantas_per_item=D("1"),
        cantoneras_per_fragile_item=D("4"),
    )


def build_rules(**overrides) -> PackingRules:
    fields = {
        "version": "1.0.0",
        "boxes": {
            BoxSize.PEQUENA: BoxSpec(BoxSize.PEQUENA, D("0.036")),
            BoxSize.MEDIANA: BoxSpec(BoxSize.MEDIANA, D("0.061")),
            BoxSize.GRANDE: BoxSpec(BoxSize.GRANDE, D("0.096")),
        },
        "fill_factor": D("0.85"),
        "safety_margin": D("0.10"),
        "level_multipliers": {
            ContentLevel.MINIMALISTA: D("0.6"),
            ContentLevel.NORMAL: D("1.0"),
            ContentLevel.ABUNDANTE: D("1.5"),
        },
        "kind_packing": {
            K.LIBROS: KindPacking(BoxSize.PEQUENA, False),
            K.ROPA: KindPacking(BoxSize.GRANDE, False),
            K.TEXTIL: KindPacking(BoxSize.GRANDE, False),
            K.VARIOS: KindPacking(BoxSize.MEDIANA, False),
            K.MENAJE: KindPacking(BoxSize.MEDIANA, True),
            K.ELECTRONICA: KindPacking(BoxSize.MEDIANA, True),
        },
        "item_contents": {
            "armario_2_puertas": (rule(K.ROPA, "0.30"),),
            "armario_3_puertas": (rule(K.ROPA, "0.45"),),
            "comoda": (rule(K.ROPA, "0.15"),),
            "mesita_noche": (rule(K.VARIOS, "0.03"),),
            "estanteria": (rule(K.LIBROS, "0.20"),),
            "aparador": (rule(K.MENAJE, "0.15"),),
            "mueble_tv": (rule(K.VARIOS, "0.08"), rule(K.ELECTRONICA, "0.04")),
            "escritorio": (rule(K.LIBROS, "0.06"),),
        },
        "room_base_contents": {
            RoomType.SALON: (rule(K.VARIOS, "0.10"), rule(K.TEXTIL, "0.05")),
            RoomType.DORMITORIO: (rule(K.TEXTIL, "0.10"),),
            RoomType.COCINA: (rule(K.MENAJE, "0.40"), rule(K.VARIOS, "0.10")),
            RoomType.BANO: (rule(K.VARIOS, "0.05"),),
            RoomType.COMEDOR: (rule(K.MENAJE, "0.05"),),
            RoomType.DESPACHO: (rule(K.LIBROS, "0.10"), rule(K.ELECTRONICA, "0.04")),
            RoomType.INFANTIL: (rule(K.VARIOS, "0.20"), rule(K.ROPA, "0.10")),
            RoomType.TRASTERO: (rule(K.VARIOS, "0.30"),),
            RoomType.TERRAZA: (rule(K.VARIOS, "0.05"),),
            RoomType.OTRO: (rule(K.VARIOS, "0.05"),),
        },
        "material_rules": v100_material_rules(),
        # Spec 06 RN-19: lo que sustituyen los objetos reales (en el JSON, `category_content_kinds`)
        "category_content_kinds": {
            ItemCategory.LIBROS: K.LIBROS,
            ItemCategory.ROPA: K.ROPA,
            ItemCategory.TEXTIL: K.TEXTIL,
            ItemCategory.MENAJE: K.MENAJE,
            ItemCategory.CRISTALERIA: K.MENAJE,
            ItemCategory.ELECTRONICA: K.ELECTRONICA,
        },
    }
    fields.update(overrides)
    return PackingRules(**fields)


def rules_with_base(base: dict[RoomType, tuple[ContentRule, ...]] | None = None, **overrides):
    """Reglas v1.0.0 pero con el contenido base vacío salvo el indicado (tests acotados)."""
    contents = {room: () for room in RoomType}
    contents.update(base or {})
    return build_rules(room_base_contents=contents, **overrides)


@pytest.fixture
def packing_rules() -> PackingRules:
    return build_rules()


def with_material(**changes) -> MaterialRules:
    return replace(v100_material_rules(), **changes)


# Datos del catálogo v1.0.0 (§7.1) de los objetos usados en los tests
_CATALOG_DATA = {
    "armario_2_puertas": ("Armario 2 puertas", "1.50", ItemCategory.MUEBLE, False),
    "mesita_noche": ("Mesita de noche", "0.15", ItemCategory.MUEBLE, False),
    "cama_doble": ("Cama doble (con colchón)", "2.00", ItemCategory.MUEBLE, False),
    "silla": ("Silla", "0.20", ItemCategory.MUEBLE, False),
    "frigorifico": ("Frigorífico", "1.00", ItemCategory.ELECTRODOMESTICO, False),
    "lavavajillas": ("Lavavajillas", "0.40", ItemCategory.ELECTRODOMESTICO, False),
    "microondas": ("Microondas", "0.06", ItemCategory.ELECTRODOMESTICO, True),
    "televisor": ("Televisor", "0.20", ItemCategory.ELECTRODOMESTICO, True),
    "espejo_grande": ("Espejo grande", "0.10", ItemCategory.VOLUMINOSO, True),
    "bicicleta": ("Bicicleta", "0.50", ItemCategory.VOLUMINOSO, False),
}


def inv(key: str, quantity: int = 1) -> InventoryItem:
    name, volume, category, fragile = _CATALOG_DATA[key]
    return InventoryItem(key, name, quantity, Volume(D(volume)), category, fragile, False)


def custom_item(
    key="objeto_test",
    volume="0.10",
    category=ItemCategory.MUEBLE,
    fragile=False,
    quantity=1,
    estimated=False,
) -> InventoryItem:
    return InventoryItem(key, key, quantity, Volume(D(str(volume))), category, fragile, estimated)


def room(room_type=RoomType.SALON, *items: InventoryItem, label="Habitación") -> RoomInventory:
    return RoomInventory(label, room_type, tuple(items))
