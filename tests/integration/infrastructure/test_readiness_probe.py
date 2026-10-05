"""Sonda de readiness de Postgres (spec deployment RN-6) sin necesitar un Postgres real."""

import asyncio
import logging

import asyncpg
import pytest

from moveeasy.infrastructure.readiness import FakeReadinessProbe, PostgresReadinessProbe

pytestmark = pytest.mark.anyio

DSN = "postgresql://moveeasy:probe-secret-pw@db.example.invalid:5432/moveeasy"


class FakeConnection:
    def __init__(self, value=1, fetch_error=None, hang=False):
        self.value, self.fetch_error, self.hang = value, fetch_error, hang
        self.queries: list[str] = []
        self.closed = self.terminated = False

    async def fetchval(self, query):
        self.queries.append(query)
        if self.hang:
            await asyncio.sleep(10)
        if self.fetch_error:
            raise self.fetch_error
        return self.value

    async def close(self, *, timeout=None):
        self.closed = True

    def terminate(self):
        self.terminated = True


def patch_connect(monkeypatch, connection=None, error=None):
    calls: list[tuple] = []

    async def fake_connect(dsn, **kwargs):
        calls.append((dsn, kwargs))
        if error:
            raise error
        return connection

    monkeypatch.setattr(asyncpg, "connect", fake_connect)
    return calls


async def test_ready_when_select_1_succeeds(monkeypatch):
    conn = FakeConnection()
    calls = patch_connect(monkeypatch, conn)
    assert await PostgresReadinessProbe(DSN).check() is True
    assert conn.queries == ["SELECT 1"]
    assert conn.closed and not conn.terminated
    assert calls[0][0] == DSN


async def test_disables_the_prepared_statement_cache_for_supabase_pooler(monkeypatch):
    # asyncpg + pgbouncer en modo transacción falla con sentencias preparadas en caché
    calls = patch_connect(monkeypatch, FakeConnection())
    await PostgresReadinessProbe(DSN).check()
    assert calls[0][1]["statement_cache_size"] == 0


async def test_connect_has_a_timeout(monkeypatch):
    calls = patch_connect(monkeypatch, FakeConnection())
    await PostgresReadinessProbe(DSN, timeout_s=1.5).check()
    assert calls[0][1]["timeout"] == 1.5


@pytest.mark.parametrize(
    "error",
    [
        ConnectionRefusedError("no hay nadie"),
        OSError("red caída"),
        TimeoutError(),
        asyncpg.InvalidPasswordError("password authentication failed"),
        asyncpg.CannotConnectNowError("starting up"),
        asyncpg.InterfaceError("cerrada"),
        ValueError("dsn mal formado"),
        RuntimeError("cualquier otra cosa"),
    ],
)
async def test_not_ready_when_connecting_fails(monkeypatch, error):
    patch_connect(monkeypatch, error=error)
    assert await PostgresReadinessProbe(DSN).check() is False


async def test_not_ready_when_the_query_fails_and_the_connection_is_terminated(monkeypatch):
    conn = FakeConnection(fetch_error=asyncpg.PostgresError("boom"))
    patch_connect(monkeypatch, conn)
    assert await PostgresReadinessProbe(DSN).check() is False
    assert conn.terminated and not conn.closed


@pytest.mark.parametrize("value", [0, 2, None, "1"])
async def test_not_ready_when_the_answer_is_not_1(monkeypatch, value):
    patch_connect(monkeypatch, FakeConnection(value=value))
    assert await PostgresReadinessProbe(DSN).check() is False


async def test_not_ready_when_the_query_hangs_and_it_returns_within_the_timeout(monkeypatch):
    conn = FakeConnection(hang=True)
    patch_connect(monkeypatch, conn)
    loop = asyncio.get_running_loop()
    started = loop.time()
    assert await PostgresReadinessProbe(DSN, timeout_s=0.05).check() is False
    assert loop.time() - started < 2
    assert conn.terminated


async def test_the_probe_never_raises_and_does_not_swallow_cancellation(monkeypatch):
    async def hang(dsn, **kwargs):
        await asyncio.sleep(10)

    monkeypatch.setattr(asyncpg, "connect", hang)
    task = asyncio.create_task(PostgresReadinessProbe(DSN, timeout_s=30).check())
    await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_real_connection_refused_is_not_ready_and_fast():
    probe = PostgresReadinessProbe("postgresql://u:p@127.0.0.1:1/db", timeout_s=2)
    loop = asyncio.get_running_loop()
    started = loop.time()
    assert await probe.check() is False
    assert loop.time() - started < 3


async def test_failure_log_has_the_error_type_but_never_the_dsn_or_message(monkeypatch, caplog):
    patch_connect(monkeypatch, error=asyncpg.InvalidPasswordError("password probe-secret-pw"))
    caplog.set_level(logging.DEBUG)
    await PostgresReadinessProbe(DSN).check()
    logged = "\n".join(r.getMessage() + str(r.args) + str(r.exc_info) for r in caplog.records)
    assert "InvalidPasswordError" in logged
    for forbidden in ("probe-secret-pw", "moveeasy:", "db.example.invalid", DSN):
        assert forbidden not in logged


def test_repr_does_not_expose_the_dsn():
    shown = repr(PostgresReadinessProbe(DSN)) + str(PostgresReadinessProbe(DSN))
    assert "probe-secret-pw" not in shown and "db.example.invalid" not in shown


async def test_fake_probe_is_always_ready():
    assert await FakeReadinessProbe().check() is True


async def test_readiness_logs_only_classification(monkeypatch, caplog):
    """Spec 05a RN-5: el log lleva tipo y clasificación, nunca el mensaje ni el DSN."""
    import socket

    patch_connect(monkeypatch, error=socket.gaierror(-2, "db.probe-secret-host.example"))
    with caplog.at_level(logging.WARNING, logger="moveeasy.readiness"):
        assert await PostgresReadinessProbe(DSN).check() is False
    text = caplog.text
    assert "reason=gaierror hint=DNS" in text
    assert "probe-secret-pw" not in text and "probe-secret-host" not in text
