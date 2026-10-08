"""CLI `create_user` con Postgres real (spec 03c §7, AC-11): funciona con el registro cerrado."""

import pytest
from pydantic import SecretStr

from moveeasy.application.errors import EmailAlreadyRegisteredError, InvalidQuotaOverrideError
from moveeasy.infrastructure.config import CreateUserSettings
from moveeasy.interfaces.cli import create_user
from tests.integration.auth.conftest import BASE, PASSWORD, login, register

pytestmark = pytest.mark.anyio
EMAIL = "operador@example.com"


def cli_settings(database_url) -> CreateUserSettings:
    return CreateUserSettings(
        _env_file=None,
        database_url=SecretStr(database_url),
        argon2_time_cost=1,
        argon2_memory_cost_kib=8,
        argon2_parallelism=1,
    )


async def test_user_created_by_the_cli_logs_in_even_with_registration_closed(
    database_url, make_env, sql
):
    env = make_env(registration_mode="closed")
    created = await create_user._run(cli_settings(database_url), EMAIL, PASSWORD, 7)
    assert created.daily_quota == 7
    row = (
        await sql(
            "SELECT password_hash, analysis_quota_override FROM moveeasy.users WHERE email = :e",
            e=EMAIL,
        )
    )[0]
    assert row[0].startswith("$argon2id$") and PASSWORD not in row[0] and row[1] == 7
    async with env.client() as c:
        assert (await register(c, "otro@example.com")).status_code == 403  # AC-01
        response = await login(c, EMAIL)
        assert response.status_code == 200, response.text
        me = await c.get(
            f"{BASE}/users/me",
            headers={"Authorization": f"Bearer {response.json()['access_token']}"},
        )
        assert me.status_code == 200 and me.json()["analysis_quota"]["limit"] == 7


async def test_without_quota_there_is_no_override(database_url, env, sql):
    await create_user._run(cli_settings(database_url), EMAIL, PASSWORD, None)
    rows = await sql("SELECT analysis_quota_override FROM moveeasy.users")
    assert rows[0][0] is None


async def test_duplicate_and_bad_quota_leave_the_database_untouched(database_url, env, sql):
    settings = cli_settings(database_url)
    await create_user._run(settings, EMAIL, PASSWORD, None)
    with pytest.raises(EmailAlreadyRegisteredError):
        await create_user._run(settings, EMAIL.upper(), PASSWORD, 3)
    with pytest.raises(InvalidQuotaOverrideError):
        await create_user._run(settings, "nuevo@example.com", PASSWORD, 5000)
    assert len(await sql("SELECT id FROM moveeasy.users")) == 1
