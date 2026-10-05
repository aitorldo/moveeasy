import asyncio
import logging
import time
from collections.abc import Callable

import asyncpg

from moveeasy.application.ports import ReadinessProbe
from moveeasy.infrastructure.persistence.db_errors import classify_connection_error

logger = logging.getLogger("moveeasy.readiness")

# Spec deployment RN-14: como mucho 1 consulta a la BD cada TTL por instancia, sin importar el
# tráfico.
SUCCESS_TTL_SECONDS = 5.0
FAILURE_TTL_SECONDS = 1.5  # más corto: una BD caída no debe tardar en notarse al volver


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
            # Solo el tipo del error y su clasificación: ni el DSN ni el mensaje del servidor
            # (pueden llevar datos). La respuesta HTTP sigue siendo un 503 genérico.
            logger.warning(
                "readiness_failed reason=%s hint=%s",
                type(exc).__name__,
                classify_connection_error(exc),
            )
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


class CachedReadinessProbe(ReadinessProbe):
    """Cachea el resultado de otra sonda y comparte un único chequeo en vuelo.

    /health/ready es público y cada chequeo abre una conexión a Postgres: sin esto, cualquiera
    podría agotar las conexiones llamándolo en bucle (OWASP A04). Con esto, N llamadas
    concurrentes producen 1 sola consulta; el fallo también se cachea (TTL más corto) para que
    una BD caída no se convierta en una cola de timeouts. Solo devuelve un bool: ningún detalle.
    """

    def __init__(
        self,
        inner: ReadinessProbe,
        *,
        success_ttl: float = SUCCESS_TTL_SECONDS,
        failure_ttl: float = FAILURE_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if success_ttl <= 0 or failure_ttl <= 0 or failure_ttl > success_ttl:
            raise ValueError("TTL inválidos: deben ser > 0 y el de fallo no mayor que el de éxito")
        self._inner = inner
        self._success_ttl = success_ttl
        self._failure_ttl = failure_ttl
        self._clock = clock
        self._lock = asyncio.Lock()
        self._result: bool | None = None
        self._expires_at = 0.0

    def __repr__(self) -> str:
        return f"CachedReadinessProbe({self._inner!r})"

    def _fresh(self) -> bool | None:
        if self._result is not None and self._clock() < self._expires_at:
            return self._result
        return None

    async def check(self) -> bool:
        fresh = self._fresh()
        if fresh is not None:
            return fresh
        async with self._lock:
            fresh = self._fresh()  # quien tenía el lock pudo refrescarlo mientras esperábamos
            if fresh is not None:
                return fresh
            try:
                result = bool(await self._inner.check())
            except Exception as exc:  # CancelledError no se captura: libera el lock sin cachear
                logger.warning("readiness_probe_raised reason=%s", type(exc).__name__)
                result = False
            ttl = self._success_ttl if result else self._failure_ttl
            self._result, self._expires_at = result, self._clock() + ttl
            return result
