"""Registro de seguridad (RN-12) y ausencia de secretos en logs (RN-12, CA-6)."""

import logging

import pytest

from moveeasy.infrastructure.logging import JsonFormatter, PlainFormatter
from tests.integration.auth.conftest import (
    BASE,
    FAKE_JWT_SECRET,
    PASSWORD,
    bearer,
    login,
    register,
)

pytestmark = pytest.mark.anyio


def security_lines(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "moveeasy.security"]


async def test_logs_never_contain_password_or_tokens(env, caplog):
    """CA-6: ningún secreto en los logs de un recorrido completo, con errores incluidos."""
    caplog.set_level(logging.DEBUG)
    wrong = "contraseña-equivocada-999"
    async with env.client() as c:
        await register(c)
        r = await login(c)
        access = r.json()["access_token"]
        refresh = r.headers["set-cookie"].split(";")[0].split("=", 1)[1]
        await c.get(f"{BASE}/users/me", headers=bearer(access))
        await login(c, password=wrong)
        await c.post(f"{BASE}/auth/register", json={"email": "no-es-email", "password": wrong})
        await c.get(f"{BASE}/users/me", headers=bearer("token-basura-xyz"))
        await c.post(f"{BASE}/auth/refresh")  # rota
        await c.post(
            f"{BASE}/auth/refresh", headers={"Cookie": f"refresh_token={refresh}"}
        )  # reuso
        await c.post(f"{BASE}/auth/logout")
        # Un fallo inesperado con el secreto dentro del mensaje: tampoco debe salir
        env.app.state.password_hasher.verify = _explode(wrong)
        with pytest.raises(RuntimeError):  # httpx propaga la excepción tras el 500 de la app
            await login(c, "ana@example.com", wrong)

    names = {r.name for r in caplog.records}
    assert {"moveeasy.security", "moveeasy.api"} <= names  # el recorrido sí deja rastro
    stored_hash = (await _password_hash(env)) or "no-hash"
    # Lo que de verdad sale por stdout: los formateadores de la app (JSON en pro, texto en dev)
    everything = "\n".join(
        JsonFormatter().format(r) + "\n" + PlainFormatter().format(r) for r in caplog.records
    )
    for secret in (
        PASSWORD,
        wrong,
        access,
        refresh,
        "token-basura-xyz",
        FAKE_JWT_SECRET,
        "$argon2id$",
        stored_hash,
    ):
        assert secret not in everything, f"secreto en logs: {secret[:12]}"
    assert "Bearer " not in everything  # nunca la cabecera Authorization


def _explode(secret: str):
    async def boom(*args, **kwargs):
        raise RuntimeError(f"fallo con {secret}")

    return boom


async def _password_hash(env) -> str | None:
    from sqlalchemy import text

    from moveeasy.infrastructure.persistence.engine import create_engine

    engine = create_engine(env.database_url)
    try:
        async with engine.connect() as conn:
            row = (
                await conn.execute(text("SELECT password_hash FROM moveeasy.users LIMIT 1"))
            ).first()
            return row[0] if row else None
    finally:
        await engine.dispose()


async def test_security_events_are_logged_with_hashed_email_and_ip(env, caplog):
    caplog.set_level(logging.INFO)
    async with env.client() as c:
        await register(c, "Ana@Example.com")
        await login(c, "ana@example.com", "mala-contraseña-123")
        ok = await login(c)
        await c.post(f"{BASE}/auth/refresh")
        first = ok.headers["set-cookie"].split(";")[0]
        await c.post(f"{BASE}/auth/refresh", headers={"Cookie": first})  # reutilización
        await c.post(f"{BASE}/auth/logout")
    lines = security_lines(caplog)
    text = "\n".join(lines)
    for event in ("register", "login_success", "login_failed", "refresh_reuse_detected", "logout"):
        assert any(f"event={event}" in line for line in lines), (event, lines)
    assert "ana@example.com" not in text.lower()  # el email nunca en claro
    assert "email_hash=" in text and "ip=203.0.113.9" in text and "user_id=" in text
    failed = next(line for line in lines if "event=login_failed" in line)
    assert "user_id=" not in failed  # en un fallo no se afirma quién era
    # Mismo email (distinta capitalización) = mismo hash: permite correlacionar sin guardarlo
    hashes = {part for line in lines for part in line.split() if part.startswith("email_hash=")}
    assert len(hashes) == 1


async def test_rate_limited_login_is_logged(env, caplog):
    caplog.set_level(logging.INFO)
    async with env.client() as c:
        for _ in range(6):
            await login(c, "x@example.com", "mala-contraseña-123")
    assert any("event=login_throttled" in line for line in security_lines(caplog))
