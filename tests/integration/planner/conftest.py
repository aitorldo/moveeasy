"""Fixtures de la API del planificador: app real + Postgres real, con dos usuarios registrados."""

import pytest

from tests.integration.auth import conftest as auth_conftest
from tests.integration.inventory import conftest as inventory_conftest

# Mismo arranque real de la app y de Postgres que el inventario; se enlazan por nombre
anyio_backend = auth_conftest.anyio_backend
env = auth_conftest.env
make_env = auth_conftest.make_env
client = auth_conftest.client
sql = auth_conftest.sql
alice = inventory_conftest.alice
bob = inventory_conftest.bob
make_user = inventory_conftest.make_user


@pytest.fixture(autouse=True)
def _marker() -> None:  # asegura que el módulo se trate como conftest de tests asíncronos
    return None
