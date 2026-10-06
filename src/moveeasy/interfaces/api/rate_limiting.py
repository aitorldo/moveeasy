"""Límites en memoria por instancia (riesgo aceptado, spec 03 §10) sobre la librería `limits`."""

import math
import time
from collections.abc import Callable

from limits import parse as parse_rate_limit
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter


class RateLimitExceededError(Exception):
    def __init__(self, retry_after: int) -> None:
        self.retry_after = max(1, retry_after)
        super().__init__("Rate limit exceeded")


def _retry_after(reset_time: float) -> int:
    return max(1, math.ceil(reset_time - time.time()))


class AssistantRateLimitExceededError(RateLimitExceededError):
    """Rate limit del chat: código propio (`ASSISTANT_RATE_LIMITED`) para que el frontend distinga
    «espera un momento» de «cuota diaria agotada»."""


class HitLimiter:
    """Cada comprobación consume una unidad (ventana móvil)."""

    def __init__(self, rate: str) -> None:
        self._rate = parse_rate_limit(rate)
        self._limiter = MovingWindowRateLimiter(MemoryStorage())

    def check(self, key: str) -> None:
        if not self._limiter.hit(self._rate, key):
            stats = self._limiter.get_window_stats(self._rate, key)
            raise RateLimitExceededError(_retry_after(stats.reset_time))


class Attempt:
    """Un intento en curso. Termina con `failure`, `success` o `release`; solo cuenta la primera."""

    def __init__(
        self,
        on_failure: Callable[[], None],
        on_success: Callable[[], None],
        on_release: Callable[[], None],
    ) -> None:
        self._handlers = {"failure": on_failure, "success": on_success, "release": on_release}
        self._done = False

    def _finish(self, outcome: str) -> None:
        if not self._done:
            self._done = True
            self._handlers[outcome]()

    def failure(self) -> None:
        self._finish("failure")

    def success(self) -> None:
        self._finish("success")

    def release(self) -> None:
        self._finish("release")


class FailureThrottle:
    """Cuenta solo los FALLOS (login). `begin` reserva un hueco antes de comprobar la contraseña:
    hasta que el intento termina, ocupa un hueco, así una ráfaga de N intentos simultáneos nunca
    deja pasar más de `limit` aunque ninguno haya fallado todavía. Un acierto vacía el cubo.

    Todo el código de aquí es síncrono (sin `await`), por lo que es atómico en el bucle de eventos.
    """

    def __init__(self, rate: str) -> None:
        self._rate = parse_rate_limit(rate)
        self._limiter = MovingWindowRateLimiter(MemoryStorage())
        self._in_flight: dict[str, int] = {}

    def begin(self, key: str) -> Attempt:
        stats = self._limiter.get_window_stats(self._rate, key)
        if stats.remaining - self._in_flight.get(key, 0) <= 0:
            raise RateLimitExceededError(
                _retry_after(stats.reset_time) if stats.remaining <= 0 else 1
            )
        self._in_flight[key] = self._in_flight.get(key, 0) + 1
        return Attempt(
            on_failure=lambda: self._end(key, hit=True),
            on_success=lambda: self._end(key, clear=True),
            on_release=lambda: self._end(key),
        )

    def _end(self, key: str, *, hit: bool = False, clear: bool = False) -> None:
        remaining = self._in_flight.get(key, 1) - 1
        if remaining > 0:
            self._in_flight[key] = remaining
        else:
            self._in_flight.pop(key, None)
        if hit:
            self._limiter.hit(self._rate, key)
        if clear:
            self._limiter.clear(self._rate, key)
