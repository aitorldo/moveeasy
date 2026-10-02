import asyncio
import logging

import asyncpg

from moveeasy.application.ports import ReadinessProbe

logger = logging.getLogger("moveeasy.readiness")


class PostgresReadinessProbe(ReadinessProbe):
    """`SELECT 1` con una conexión nueva y un tiempo máximo. No mantiene pool (eso llegará con
    la spec de persistencia); es barata porque solo se llama desde /health/ready."""

    def __init__(self, dsn: str, timeout_s: float = 2.0) -> None:
        self._dsn = dsn
        self._timeout_s = timeout_s

    def __repr__(self) -> str:  # el DSN lleva la contraseña: nunca se muestra
        return f"PostgresReadinessProbe(timeout_s={self._timeout_s})"

    async def check(self) -> bool:
        try:
            return await asyncio.wait_for(self._ping(), timeout=self._timeout_s)
        except Exception as exc:  # una sonda nunca lanza; CancelledError sí se propaga
            # Solo el tipo del error: ni el DSN ni el mensaje del servidor (pueden llevar datos).
            logger.warning("readiness_failed reason=%s", type(exc).__name__)
            return False

    async def _ping(self) -> bool:
        connection = await asyncpg.connect(
            self._dsn,
            timeout=self._timeout_s,
            # Con el pooler de Supabase en modo transacción (pgbouncer), la caché de sentencias
            # preparadas de asyncpg falla: se desactiva.
            statement_cache_size=0,
        )
        try:
            ok = await connection.fetchval("SELECT 1") == 1
        except BaseException:
            connection.terminate()  # conexión en mal estado: cierre inmediato
            raise
        await connection.close()
        return bool(ok)


class FakeReadinessProbe(ReadinessProbe):
    """Para dev sin BD configurada (y tests): siempre lista."""

    async def check(self) -> bool:
        return True
