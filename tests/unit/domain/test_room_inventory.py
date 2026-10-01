"""CA-13 y RN de inventario (spec 02 §4.2)."""

from decimal import Decimal

import pytest

from moveeasy.domain.enums import ItemCategory, RoomType
from moveeasy.domain.exceptions import DomainError, InvalidInventoryError
from moveeasy.domain.packing import InventoryItem, RoomInventory
from moveeasy.domain.value_objects import Volume

from .conftest import custom_item, inv


def make(label="Salón", items=(), room_type=RoomType.SALON):
    return RoomInventory(label, room_type, tuple(items))


def test_invalid_inventory_error_is_domain_and_value_error():
    assert issubclass(InvalidInventoryError, DomainError)
    assert issubclass(InvalidInventoryError, ValueError)


# --- CA-13: etiqueta ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "label",
    [
        "",
        " ",
        "   ",
        "\t\n",
        "a" * 61,
        " " + "a" * 61 + " ",
        "con\x00nulo",
        "\x00",
        "sal\nto",
        "a\tb",
        "x\x7f",
    ],
)
def test_ca13_invalid_labels_are_rejected(label):
    with pytest.raises(InvalidInventoryError):
        make(label)


@pytest.mark.parametrize(
    "label",
    [
        "a",
        "Dormitorio principal",
        "a" * 60,
        "  " + "a" * 60 + "  ",
        "Habitación ñ ✓",
        "<script>alert(1)</script>",
    ],
)
def test_ca13_valid_labels_are_accepted(label):
    assert make(label).label == label.strip()  # CL-09: <script> es texto válido


def test_label_is_stored_stripped():
    assert make("  Dormitorio  ").label == "Dormitorio"


def test_label_inner_content_is_not_modified():
    assert make("  A  B  ").label == "A  B"


# --- CA-13: límites de objetos -----------------------------------------------------------------


def distinct_items(n):
    return [custom_item(key=f"objeto_{i}") for i in range(n)]


def test_ca13_exactly_100_distinct_items_is_accepted():
    assert len(make(items=distinct_items(100)).items) == 100


def test_ca13_more_than_100_items_is_rejected():
    with pytest.raises(InvalidInventoryError):
        make(items=distinct_items(101))


def test_repeated_catalog_key_is_rejected():
    with pytest.raises(InvalidInventoryError):
        make(items=[inv("silla", 1), inv("silla", 2)])


def test_repeated_otro_is_allowed():
    items = [custom_item(key="otro", volume="0.4", category=ItemCategory.OTRO, estimated=True)] * 2
    assert len(make(items=items).items) == 2


def test_items_are_stored_as_tuple_detached_from_the_input():
    source = [inv("silla")]
    inventory = RoomInventory("Salón", RoomType.SALON, source)
    source.append(inv("cama_doble"))
    assert isinstance(inventory.items, tuple) and len(inventory.items) == 1


def test_empty_room_is_valid():
    assert make(items=[]).items == ()


# --- InventoryItem -----------------------------------------------------------------------------


@pytest.mark.parametrize("quantity", [1, 2, 50])
def test_inventory_item_quantity_in_range(quantity):
    assert inv("silla", quantity).quantity == quantity


@pytest.mark.parametrize("quantity", [0, -1, 51, 1000, True, 1.5])
def test_inventory_item_quantity_out_of_range_is_rejected(quantity):
    with pytest.raises(InvalidInventoryError):
        InventoryItem(
            "silla", "Silla", quantity, Volume(Decimal("0.2")), ItemCategory.MUEBLE, False, False
        )


def test_inventory_item_total_volume_is_unit_times_quantity():
    assert inv("mesita_noche", 3).total_volume.value == Decimal("0.45")
