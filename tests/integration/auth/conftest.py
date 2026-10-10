"""Fixtures de los tests de integración de auth: app real + Postgres real (`moveeasy_test`).

Se usa httpx con ASGITransport en un bucle de eventos (el del test): hay concurrencia real y el
motor async de SQLAlchemy vive en el mismo bucle. El cliente conserva las cookies como un
navegador (respeta `Path`), así que los tests de cookies son fieles.
"""

from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import text

from moveeasy.infrastructure.config import Settings

PASSWORD = "contraseña-larga-123"
BASE = "/api/v1"
FAKE_JWT_SECRET = "integration-jwt-secret-0123456789-abcdefghijklmnop"  # noqa: S105


@pytest.fixture(params=["asyncio"])
def anyio_backend(request):
    return request.param


def auth_settings(database_url: str, **overrides) -> Settings:
    base = {
        "app_env": "dev",
        "database_url": SecretStr(database_url),
        "jwt_secret": SecretStr(FAKE_JWT_SECRET),
        # Los tests de auth se registran por HTTP: registro abierto y sin captcha (solo dev, 03c)
        "registration_mode": "open",
        # Argon2 mínimo para que la suite sea rápida (spec 03 §8: ARGON2_* reducibles)
        "argon2_time_cost": 1,
        "argon2_memory_cost_kib": 8,
        "argon2_parallelism": 1,
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)


@dataclass
class Env:
    app: object
    settings: Settings
    database_url: str

    def client(self, **kwargs) -> httpx.AsyncClient:
        transport = httpx.ASGITransport(
            app=self.app, client=kwargs.pop("peer", ("203.0.113.9", 4000))
        )
        return httpx.AsyncClient(transport=transport, base_url="http://testserver", **kwargs)


@pytest.fixture
async def env(database_url, engine) -> AsyncIterator[Env]:
    """App lista con tablas vacías (`engine` las trunca)."""
    from moveeasy.main import create_app

    settings = auth_settings(database_url)
    app = create_app(settings)
    yield Env(app, settings, database_url)
    await app.state.dispose()


@pytest.fixture
async def make_env(database_url, engine) -> AsyncIterator[Callable[..., Env]]:
    """Fábrica para tests que necesitan otra configuración (cookie path, orígenes...)."""
    created = []

    def _make(**overrides) -> Env:
        from moveeasy.main import create_app

        settings = auth_settings(database_url, **overrides)
        app = create_app(settings)
        created.append(app)
        return Env(app, settings, database_url)

    yield _make
    for app in created:
        await app.state.dispose()


@pytest.fixture
async def client(env) -> AsyncIterator[httpx.AsyncClient]:
    async with env.client() as c:
        yield c


async def register(client: httpx.AsyncClient, email="ana@example.com", password=PASSWORD):
    return await client.post(f"{BASE}/auth/register", json={"email": email, "password": password})


async def login(client: httpx.AsyncClient, email="ana@example.com", password=PASSWORD):
    return await client.post(f"{BASE}/auth/login", json={"email": email, "password": password})


async def register_and_login(client: httpx.AsyncClient, email="ana@example.com") -> str:
    """Devuelve el access token (la cookie de refresh queda en el cliente)."""
    assert (await register(client, email)).status_code == 201
    response = await login(client, email)
    assert response.status_code == 200
    return response.json()["access_token"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def sql(engine):
    async def run(statement: str, **params):
        async with engine.begin() as conn:
            return (
                (await conn.execute(text(statement), params)).all()
                if statement.lstrip().upper().startswith("SELECT")
                else await conn.execute(text(statement), params)
            )

    return run
