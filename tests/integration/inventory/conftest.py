"""Fixtures de la API del inventario: app real + Postgres real, con dos usuarios registrados."""

from collections.abc import Callable
from dataclasses import dataclass

import httpx
import pytest

from tests.integration.auth import conftest as auth_conftest
from tests.integration.auth.conftest import BASE, bearer, register_and_login

# Reutiliza las fixtures de auth (mismo arranque real de la app y de Postgres). Se enlazan por
# nombre para que pytest las encuentre también aquí.
anyio_backend = auth_conftest.anyio_backend
env = auth_conftest.env
make_env = auth_conftest.make_env
client = auth_conftest.client
sql = auth_conftest.sql

pytestmark = pytest.mark.anyio


@dataclass
class User:
    client: httpx.AsyncClient
    token: str

    @property
    def headers(self) -> dict[str, str]:
        return bearer(self.token)

    async def get(self, path, **kw):
        return await self.client.get(f"{BASE}{path}", headers=self.headers, **kw)

    async def post(self, path, json=None, **kw):
        return await self.client.post(f"{BASE}{path}", headers=self.headers, json=json, **kw)

    async def put(self, path, json=None, **kw):
        return await self.client.put(f"{BASE}{path}", headers=self.headers, json=json, **kw)

    async def patch(self, path, json=None, **kw):
        return await self.client.patch(f"{BASE}{path}", headers=self.headers, json=json, **kw)

    async def delete(self, path, **kw):
        return await self.client.delete(f"{BASE}{path}", headers=self.headers, **kw)

    async def make_move(self, name="Mudanza", **kw) -> str:
        r = await self.post("/moves", {"name": name, **kw})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    async def make_room(self, move_id, name="Salón", room_type="salon") -> str:
        r = await self.post(f"/moves/{move_id}/rooms", {"name": name, "room_type": room_type})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    async def make_item(self, room_id, catalog_key="silla", quantity=2, **kw) -> dict:
        r = await self.post(
            f"/rooms/{room_id}/items", {"catalog_key": catalog_key, "quantity": quantity, **kw}
        )
        assert r.status_code == 201, r.text
        return r.json()

    async def tree(self) -> tuple[str, str, str]:
        move = await self.make_move()
        room = await self.make_room(move)
        item = (await self.make_item(room))["id"]
        return move, room, item


@pytest.fixture
async def alice(client) -> User:
    return User(client, await register_and_login(client, "alice@example.com"))


@pytest.fixture
async def bob(env) -> User:
    other = env.client()  # su propio cliente: su propia cookie de refresh
    async with other as c:
        yield User(c, await register_and_login(c, "bob@example.com"))


@pytest.fixture
def make_user(make_env: Callable[..., object]):
    """Para tests con otra configuración: `await make_user(env)` -> User."""

    async def _make(env_, email: str) -> User:
        c = env_.client()
        await c.__aenter__()
        return User(c, await register_and_login(c, email))

    return _make
