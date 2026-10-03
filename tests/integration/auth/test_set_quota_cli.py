"""CLI `set-quota` (spec 03b, RN-8, RN-9, RN-10, CA-7) con Postgres real."""

import asyncio
import logging

import pytest
from pydantic import SecretStr

from moveeasy.application.errors import InvalidQuotaOverrideError, UserNotFoundError
from moveeasy.infrastructure.config import AdminSettings, ConfigurationError
from moveeasy.interfaces.cli import set_quota
from tests.integration.auth.conftest import bearer, register_and_login

pytestmark = pytest.mark.anyio
EMAIL = "ana@example.com"


def admin_settings(database_url) -> AdminSettings:
    return AdminSettings(_env_file=None, database_url=SecretStr(database_url))


async def run(settings, email, limit):
    # El comando usa su propio bucle (asyncio.run): se ejecuta fuera del bucle del test
    return await asyncio.to_thread(set_quota.set_quota, settings, email, limit)


async def override_of(sql, email=EMAIL):
    return (
        await sql("SELECT analysis_quota_override FROM moveeasy.users WHERE email = :e", e=email)
    )[0][0]


def security_lines(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "moveeasy.security"]


async def test_set_quota_cli_set_clear_validation_and_audit_event(database_url, env, sql, caplog):
    # `env` y no `make_env()` aquí: create_app reconfigura el logging y desengancha caplog
    caplog.set_level(logging.INFO)
    async with env.client() as c:
        await register_and_login(c)
    user_id = (await sql("SELECT id FROM moveeasy.users"))[0][0]
    settings = admin_settings(database_url)

    set_ = await run(settings, EMAIL, 25)
    assert (set_.user_id, set_.previous, set_.new) == (user_id, None, 25)
    assert await override_of(sql) == 25
    changed = await run(settings, EMAIL, 0)
    assert (changed.previous, changed.new) == (25, 0) and await override_of(sql) == 0
    cleared = await run(settings, EMAIL, None)
    assert (cleared.previous, cleared.new) == (0, None) and await override_of(sql) is None

    events = [line for line in security_lines(caplog) if "event=quota_override_changed" in line]
    assert len(events) == 3
    assert all(f"user_id={user_id}" in line for line in events)
    assert "previous=none" in events[0] and "new=25" in events[0]
    assert "previous=25" in events[1] and "new=0" in events[1]
    assert "previous=0" in events[2] and "new=none" in events[2]
    assert "ana" not in "".join(events) and "@" not in "".join(events)  # nunca el email

    for bad in (-1, 1001):
        with pytest.raises(InvalidQuotaOverrideError):
            await run(settings, EMAIL, bad)
    with pytest.raises(UserNotFoundError):
        await run(settings, "nadie@example.com", 5)
    assert await override_of(sql) is None
    assert len([x for x in security_lines(caplog) if "quota_override_changed" in x]) == 3


async def test_override_set_by_the_cli_is_what_the_running_app_uses(database_url, make_env, sql):
    """RN-1 de extremo a extremo: el CLI escribe por user_id y la API lo aplica sin reiniciar."""
    env = make_env(analysis_daily_quota_per_user=1, analysis_global_daily_cap=100)
    async with env.client() as c:
        token = await register_and_login(c)
        before = (await c.get("/api/v1/users/me", headers=bearer(token))).json()
        await run(admin_settings(database_url), EMAIL, 8)
        after = (await c.get("/api/v1/users/me", headers=bearer(token))).json()
    assert before["analysis_quota"]["limit"] == 1 and after["analysis_quota"]["limit"] == 8


async def test_concurrent_set_quota_last_one_wins_and_both_are_audited(
    database_url, env, sql, caplog
):
    caplog.set_level(logging.INFO)
    async with env.client() as c:
        await register_and_login(c)
    settings = admin_settings(database_url)
    await asyncio.gather(run(settings, EMAIL, 10), run(settings, EMAIL, 20))
    assert await override_of(sql) in (10, 20)
    events = [x for x in security_lines(caplog) if "quota_override_changed" in x]
    assert len(events) == 2
    # los valores anteriores son coherentes: una escritura partió de none y la otra de la primera
    assert sum("previous=none" in x for x in events) == 1


async def test_deleting_the_account_removes_the_override(database_url, make_env, sql):
    """RN-10: el override vive en la fila del usuario."""
    from tests.integration.auth.conftest import PASSWORD

    env = make_env()
    async with env.client() as c:
        token = await register_and_login(c)
        await run(admin_settings(database_url), EMAIL, 5)
        r = await c.request(
            "DELETE", "/api/v1/users/me", headers=bearer(token), json={"password": PASSWORD}
        )
        assert r.status_code == 204
    assert await sql("SELECT analysis_quota_override FROM moveeasy.users") == []


# --- main(): argumentos, códigos de salida y mensajes sin emails ---------------------------------


def run_main(monkeypatch, capsys, database_url, *argv):
    if database_url is None:
        monkeypatch.delenv("DATABASE_URL", raising=False)
    else:
        monkeypatch.setenv("DATABASE_URL", database_url)
    with pytest.raises(SystemExit) as exit_info:
        set_quota.main(list(argv))
    out = capsys.readouterr()
    return exit_info.value.code, out.out + out.err


async def test_main_sets_and_clears_and_never_prints_the_email(
    database_url, make_env, sql, monkeypatch, capsys
):
    env = make_env()
    async with env.client() as c:
        await register_and_login(c)
    user_id = str((await sql("SELECT id FROM moveeasy.users"))[0][0])

    def call(*argv):
        return asyncio.to_thread(run_main, monkeypatch, capsys, database_url, *argv)

    code, output = await call("--email", EMAIL, "--limit", "12")
    assert code == 0 and user_id in output and "12" in output
    assert await override_of(sql) == 12
    code, output = await call("--email", EMAIL, "--clear")
    assert code == 0 and await override_of(sql) is None
    for bad in ("-3", "1001"):
        code, output = await call("--email", EMAIL, "--limit", bad)
        assert code != 0 and "0" in output and "1000" in output
    code, output = await call("--email", "nadie@example.com", "--limit", "5")
    assert code == 1 and "no existe" in output
    code, output = await call("--email", "no-es-email", "--limit", "5")
    assert code == 1
    assert "@" not in output and "nadie" not in output  # los logs de un Job son visibles


def test_main_requires_exactly_one_of_limit_or_clear(monkeypatch, capsys):
    for argv in (
        ["--email", EMAIL],
        ["--email", EMAIL, "--limit", "5", "--clear"],
        ["--limit", "5"],
        ["--email", EMAIL, "--limit", "cinco"],
    ):
        code, _ = run_main(monkeypatch, capsys, "postgresql://x:y@localhost/z", *argv)
        assert code == 2  # argparse: uso incorrecto, sin tocar la BD


def test_main_without_database_url_fails_naming_the_variable_and_needs_no_other_secret(
    monkeypatch, capsys
):
    for name in ("JWT_SECRET", "GEMINI_API_KEY", "APP_ENV"):
        monkeypatch.delenv(name, raising=False)
    code, output = run_main(monkeypatch, capsys, None, "--email", EMAIL, "--limit", "5")
    assert code == 1 and "DATABASE_URL" in output


def test_admin_settings_only_need_the_database_url(monkeypatch):
    """El Job de administración no recibe JWT_SECRET, GEMINI_API_KEY ni APP_ENV."""
    for name in ("JWT_SECRET", "GEMINI_API_KEY", "APP_ENV", "ALLOWED_ORIGINS"):
        monkeypatch.delenv(name, raising=False)
    settings = AdminSettings(_env_file=None, database_url=SecretStr("postgresql://u:p@h/db"))
    assert settings.url.get_secret_value().startswith("postgresql://")
    with pytest.raises(ConfigurationError, match="DATABASE_URL"):
        _ = AdminSettings(_env_file=None).url
    with pytest.raises(ValueError, match="postgresql"):
        AdminSettings(_env_file=None, database_url=SecretStr("mysql://x"))
