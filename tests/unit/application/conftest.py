import pytest

from moveeasy.domain.catalog import Catalog
from moveeasy.domain.enums import ItemCategory
from tests.unit.domain.conftest import item


@pytest.fixture
def catalog() -> Catalog:
    return Catalog(
        version="1.0.0",
        items=[
            item("sofa_3_plazas", "2.00", name="Sofá 3 plazas"),
            item("silla", "0.20", name="Silla"),
            item("mesa_comedor", "0.80", name="Mesa de comedor"),
            item("otro", "0.10", ItemCategory.OTRO, name="Otro objeto"),
        ],
    )
