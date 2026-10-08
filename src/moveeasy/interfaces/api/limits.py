"""Guardia previa al parseo del cuerpo de un endpoint POST (R-01, R-03).

Es ASGI puro para decidir (413/429) *antes* de que FastAPI lea el multipart: una petición
rechazada no llega a subir el fichero a memoria.
"""

import math
import re
import time
from collections.abc import Sequence
from typing import Any

from limits import parse as parse_rate_limit
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from moveeasy.interfaces.api.client_ip import resolve_client_ip
from moveeasy.interfaces.api.errors import (
    IMAGE_TOO_LARGE,
    RATE_LIMITED,
    REGISTRATION_CLOSED,
    error_response,
)


def _content_length(scope: Scope) -> int | None:
    for name, value in scope["headers"]:
        if name == b"content-length":
            try:
                return int(value)
            except ValueError:
                return None
    return None


def _client_ip(scope: Scope, trusted_proxy_hops: int) -> str:
    """IP para el rate limit (RN-10): ver `resolve_client_ip`."""
    peer = (scope.get("client") or (None, 0))[0]
    return resolve_client_ip(peer, scope["headers"], trusted_proxy_hops)


async def _respond(
    scope: Scope, send: Send, status: int, error: tuple[str, str], **kw: Any
) -> None:
    response = error_response(status, *error, **kw)
    await response(scope, _no_receive, send)


async def _no_receive() -> Message:  # pragma: no cover - la respuesta no lee el cuerpo
    return {"type": "http.disconnect"}


class RequestGuardMiddleware:
    """Límite de tamaño del cuerpo y rate limit por IP (ventana móvil, en memoria por instancia).
    `rate_limit=None` = solo límite de tamaño.

    Se añade una instancia por endpoint: cada una tiene su propio contador.
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        path: str,
        method: str = "POST",
        methods: Sequence[str] | None = None,
        path_pattern: str | None = None,
        max_body_bytes: int,
        rate_limit: str | None,
        trusted_proxy_hops: int = 0,
        too_large_error: tuple[str, str] = IMAGE_TOO_LARGE,
    ) -> None:
        self.app = app
        self.too_large_error = too_large_error
        self.trusted_proxy_hops = trusted_proxy_hops
        self.path = path
        self.method = method
        # Varios métodos y/o una expresión regular de ruta (inventario: /moves/{id}/rooms...). Todas
        # las rutas que casan comparten el contador por IP.
        self.methods = tuple(methods) if methods else (method,)
        self._pattern = re.compile(path_pattern) if path_pattern else None
        self.max_body_bytes = max_body_bytes
        self._rate = parse_rate_limit(rate_limit) if rate_limit else None
        self._limiter = MovingWindowRateLimiter(MemoryStorage())

    def _matches(self, scope: Scope) -> bool:
        if self._pattern:
            return self._pattern.fullmatch(scope["path"]) is not None
        return bool(scope["path"] == self.path)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] not in self.methods
            or not self._matches(scope)
        ):
            await self.app(scope, receive, send)
            return

        declared = _content_length(scope)
        if declared is not None and declared > self.max_body_bytes:
            await _respond(scope, send, 413, self.too_large_error)
            return

        client = _client_ip(scope, self.trusted_proxy_hops)
        if self._rate is not None and not self._limiter.hit(self._rate, self.path, client):
            stats = self._limiter.get_window_stats(self._rate, self.path, client)
            retry_after = max(1, math.ceil(stats.reset_time - time.time()))
            await _respond(
                scope, send, 429, RATE_LIMITED, headers={"Retry-After": str(retry_after)}
            )
            return

        await self._run_with_stream_limit(scope, receive, send)

    async def _run_with_stream_limit(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Cubre cuerpos sin Content-Length (chunked) o con una longitud falsa.
        received = 0
        overflow = False
        started = False
        replaced = False

        async def limited_receive() -> Message:
            nonlocal received, overflow
            if overflow:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_body_bytes:
                    overflow = True
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal started, replaced
            if replaced:
                return
            if overflow and not started:
                replaced = True
                await _respond(scope, send, 413, self.too_large_error)
                return
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except Exception:
            if not (overflow and not started and not replaced):
                raise
        if overflow and not started and not replaced:
            await _respond(scope, send, 413, self.too_large_error)


class RegistrationModeGuard:
    """Con el registro `closed`, `POST <path>` responde 403 uniforme ANTES de leer el cuerpo, de
    limitar por IP o de validar nada (spec 03c §5.1): el 403 prevalece sobre cualquier 422 y no
    se revela nada del cuerpo. El modo es configuración de arranque (D1)."""

    def __init__(self, app: ASGIApp, *, path: str, is_open: bool) -> None:
        self.app = app
        self.path = path
        self.is_open = is_open

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            self.is_open
            or scope["type"] != "http"
            or scope["method"] != "POST"
            or scope["path"] != self.path
        ):
            await self.app(scope, receive, send)
            return
        await _respond(scope, send, 403, REGISTRATION_CLOSED)
