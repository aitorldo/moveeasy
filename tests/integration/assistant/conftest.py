"""Fixtures del asistente: app real y Postgres real (auth, cuota y feedback reales)."""

from dataclasses import dataclass

import httpx
import pytest

from tests.integration.auth import conftest as auth_conftest
from tests.integration.auth.conftest import BASE, bearer, register_and_login

anyio_backend = auth_conftest.anyio_backend
env = auth_conftest.env
make_env = auth_conftest.make_env
client = auth_conftest.client
sql = auth_conftest.sql

pytestmark = pytest.mark.anyio

CHAT = f"{BASE}/assistant/chat"
FEEDBACK = f"{BASE}/assistant/feedback"


@dataclass
class Person:
    client: httpx.AsyncClient
    token: str

    @property
    def headers(self) -> dict[str, str]:
        return bearer(self.token)

    async def chat(
        self, text="¿Qué es la fecha?", route="/moves", field_id="move_date", move_id=None, **kw
    ):
        payload = {
            "messages": [{"role": "user", "content": text}],
            "screen_context": {"route": route, "field_id": field_id, "move_id": move_id},
        }
        return await self.client.post(CHAT, headers=self.headers, json=payload, **kw)

    async def api(self, method: str, path: str, json=None) -> httpx.Response:
        return await self.client.request(method, f"{BASE}{path}", headers=self.headers, json=json)

    async def make_move(self, name="Mudanza") -> str:
        r = await self.api("POST", "/moves", {"name": name})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    async def make_room(self, move_id: str, name="Salón", room_type="salon") -> str:
        r = await self.api(
            "POST", f"/moves/{move_id}/rooms", {"name": name, "room_type": room_type}
        )
        assert r.status_code == 201, r.text
        return r.json()["id"]

    async def make_item(self, room_id: str, catalog_key="silla", quantity=2, **kw) -> dict:
        body = {"catalog_key": catalog_key, "quantity": quantity, **kw}
        r = await self.api("POST", f"/rooms/{room_id}/items", body)
        assert r.status_code == 201, r.text
        return r.json()

    async def rate(self, message_id, rating="up", route="/moves"):
        payload = {"message_id": message_id, "rating": rating, "route": route}
        return await self.client.post(FEEDBACK, headers=self.headers, json=payload)


@pytest.fixture
async def alice(client) -> Person:
    return Person(client, await register_and_login(client, "alice@example.com"))


@pytest.fixture
async def bob(env) -> Person:
    other = env.client()
    async with other as c:
        yield Person(c, await register_and_login(c, "bob@example.com"))
