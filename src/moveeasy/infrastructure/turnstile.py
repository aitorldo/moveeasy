"""Verificación de captcha con Cloudflare Turnstile (spec 03c §5.3, D4, D6, D8).

- URL constante: ningún dato del usuario forma parte de la dirección (SSRF).
- Sin `remoteip` (privacidad) y sin reintentos: un token solo vale una vez.
- Todo fallo del servicio (timeout, red, 5xx, JSON inválido, mala configuración) es
  `UNAVAILABLE`: nunca se omite la verificación.
- Solo se registra el resultado y la duración: ni token, ni secreto, ni la respuesta.
"""

import logging
import time
from collections.abc import Iterable

import httpx

from moveeasy.application.dto import CaptchaOutcome
from moveeasy.application.ports import CaptchaVerifier

SITEVERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"

_TOKEN_ERRORS = {"invalid-input-response", "timeout-or-duplicate", "missing-input-response"}
_log = logging.getLogger("moveeasy.captcha")


class DisabledCaptchaVerifier(CaptchaVerifier):
    """Solo dev (`CAPTCHA_PROVIDER=disabled`): el registro abierto omite el captcha."""

    async def verify(self, token: str, expected_action: str) -> CaptchaOutcome:
        return CaptchaOutcome.PASSED


class TurnstileCaptchaVerifier(CaptchaVerifier):
    def __init__(
        self,
        secret: str,
        allowed_hostnames: Iterable[str],
        timeout_seconds: float,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._secret = secret
        self._hostnames = frozenset(h.lower() for h in allowed_hostnames)
        self._timeout = timeout_seconds
        self._client = client

    def __repr__(self) -> str:  # el secreto no sale ni en repr
        return "TurnstileCaptchaVerifier()"

    async def verify(self, token: str, expected_action: str) -> CaptchaOutcome:
        started = time.monotonic()
        outcome = await self._call(token, expected_action)
        duration_ms = int((time.monotonic() - started) * 1000)
        level = logging.ERROR if outcome is CaptchaOutcome.UNAVAILABLE else logging.INFO
        _log.log(
            level,
            "captcha verificado: %s",
            outcome.value,
            extra={"result": outcome.value, "duration_ms": duration_ms},
        )
        return outcome

    async def _call(self, token: str, expected_action: str) -> CaptchaOutcome:
        try:
            body = await self._post(token)
        except (httpx.HTTPError, ValueError):  # red, timeout, estado != 200 o JSON inválido
            return CaptchaOutcome.UNAVAILABLE
        if not isinstance(body, dict) or not isinstance(body.get("success"), bool):
            return CaptchaOutcome.UNAVAILABLE
        if body["success"]:
            return self._check_claims(body, expected_action)
        codes = body.get("error-codes")
        codes = {c for c in codes if isinstance(c, str)} if isinstance(codes, list) else set()
        if codes & _TOKEN_ERRORS and not codes - _TOKEN_ERRORS:
            return CaptchaOutcome.REJECTED
        # Mala configuración (secreto), error interno o código desconocido: fail-closed
        return CaptchaOutcome.UNAVAILABLE

    async def _post(self, token: str) -> object:
        data = {"secret": self._secret, "response": token}
        if self._client is not None:
            response = await self._client.post(SITEVERIFY_URL, data=data, timeout=self._timeout)
        else:
            async with httpx.AsyncClient(follow_redirects=False) as client:
                response = await client.post(SITEVERIFY_URL, data=data, timeout=self._timeout)
        if response.status_code != 200:
            raise httpx.HTTPStatusError(
                "estado inesperado", request=response.request, response=response
            )
        return response.json()

    def _check_claims(self, body: dict[str, object], expected_action: str) -> CaptchaOutcome:
        if body.get("action") != expected_action:
            return CaptchaOutcome.REJECTED
        if self._hostnames:
            hostname = body.get("hostname")
            if not isinstance(hostname, str) or hostname.lower() not in self._hostnames:
                return CaptchaOutcome.REJECTED
        return CaptchaOutcome.PASSED
