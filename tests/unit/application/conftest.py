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


# --- Spec 02: catálogo v1.0.0 (§7.1, solo lo usado) y reglas de embalaje --------------------------

from moveeasy.domain.enums import ItemCategory as _Cat  # noqa: E402
from tests.unit.domain.conftest import build_rules  # noqa: E402


@pytest.fixture
def packing_catalog() -> Catalog:
    return Catalog(
        version="1.0.0",
        items=[
            item("armario_2_puertas", "1.50", name="Armario 2 puertas"),
            item("mesita_noche", "0.15", name="Mesita de noche"),
            item("cama_doble", "2.00", name="Cama doble (con colchón)"),
            item("silla", "0.20", name="Silla"),
            item("frigorifico", "1.00", _Cat.ELECTRODOMESTICO, name="Frigorífico"),
            item("lavavajillas", "0.40", _Cat.ELECTRODOMESTICO, name="Lavavajillas"),
            item("microondas", "0.06", _Cat.ELECTRODOMESTICO, fragile=True, name="Microondas"),
            item("otro", "0.10", _Cat.OTRO, name="Otro objeto"),
        ],
    )


@pytest.fixture
def packing_rules():
    return build_rules()
