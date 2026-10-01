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
