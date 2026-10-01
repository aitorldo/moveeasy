"""Guardia previa al parseo del cuerpo de un endpoint POST (R-01, R-03).

Es ASGI puro para decidir (413/429) *antes* de que FastAPI lea el multipart: una petición
rechazada no llega a subir el fichero a memoria.
"""

import math
import time
from typing import Any

from limits import parse as parse_rate_limit
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from moveeasy.interfaces.api.errors import IMAGE_TOO_LARGE, RATE_LIMITED, error_response


def _content_length(scope: Scope) -> int | None:
    for name, value in scope["headers"]:
        if name == b"content-length":
            try:
                return int(value)
            except ValueError:
                return None
    return None


def _client_ip(scope: Scope, trusted_proxy_hops: int) -> str:
    """IP para el rate limit.

    Cada proxy de confianza añade la IP que ve al final de X-Forwarded-For, así que con N
    proxies la del cliente es la N-ésima empezando por la derecha. Lo que hay a la izquierda
    lo escribe el cliente y nunca se usa. Sin cabecera suficiente se usa la IP del socket.
    """
    peer = (scope.get("client") or ("unknown", 0))[0]
    if trusted_proxy_hops <= 0:
        return str(peer)
    values = [v.decode("latin1") for n, v in scope["headers"] if n == b"x-forwarded-for"]
    hosts = [h.strip() for h in ",".join(values).split(",") if h.strip()]
    if len(hosts) < trusted_proxy_hops:
        return str(peer)
    return hosts[-trusted_proxy_hops]


async def _respond(
    scope: Scope, send: Send, status: int, error: tuple[str, str], **kw: Any
) -> None:
    response = error_response(status, *error, **kw)
    await response(scope, _no_receive, send)


async def _no_receive() -> Message:  # pragma: no cover - la respuesta no lee el cuerpo
    return {"type": "http.disconnect"}


class RequestGuardMiddleware:
    """Límite de tamaño del cuerpo y rate limit por IP (ventana móvil, en memoria por instancia).

    Se añade una instancia por endpoint: cada una tiene su propio contador.
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        path: str,
        max_body_bytes: int,
        rate_limit: str,
        trusted_proxy_hops: int = 0,
        too_large_error: tuple[str, str] = IMAGE_TOO_LARGE,
    ) -> None:
        self.app = app
        self.too_large_error = too_large_error
        self.trusted_proxy_hops = trusted_proxy_hops
        self.path = path
        self.max_body_bytes = max_body_bytes
        self._rate = parse_rate_limit(rate_limit)
        self._limiter = MovingWindowRateLimiter(MemoryStorage())

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"] != self.path:
            await self.app(scope, receive, send)
            return

        declared = _content_length(scope)
        if declared is not None and declared > self.max_body_bytes:
            await _respond(scope, send, 413, self.too_large_error)
            return

        client = _client_ip(scope, self.trusted_proxy_hops)
        if not self._limiter.hit(self._rate, self.path, client):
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
