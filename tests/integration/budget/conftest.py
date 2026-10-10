"""Fixtures de la API del presupuesto: app real + Postgres real, con dos usuarios registrados."""

import pytest

from tests.integration.auth import conftest as auth_conftest
from tests.integration.inventory import conftest as inventory_conftest

anyio_backend = auth_conftest.anyio_backend
env = auth_conftest.env
make_env = auth_conftest.make_env
client = auth_conftest.client
sql = auth_conftest.sql
alice = inventory_conftest.alice
bob = inventory_conftest.bob
make_user = inventory_conftest.make_user


@pytest.fixture(autouse=True)
def _marker() -> None:
    return None
