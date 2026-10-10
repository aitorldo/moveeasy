"""TurnstileCaptchaVerifier contra un servidor simulado (spec 03c §5.3, AC-03/04/05/14).

Nunca se llama a Cloudflare: `httpx.MockTransport` hace de servidor de `siteverify`.
"""

import logging
from urllib.parse import parse_qs

import httpx
import pytest

from moveeasy.application.dto import CaptchaOutcome
from moveeasy.infrastructure.turnstile import (
    SITEVERIFY_URL,
    DisabledCaptchaVerifier,
    TurnstileCaptchaVerifier,
)

pytestmark = pytest.mark.anyio
SECRET = "SECRETO-TURNSTILE-NO-REAL"
TOKEN = "TOKEN-DE-USUARIO.abc-123"


@pytest.fixture
def anyio_backend():
    return "asyncio"


class Server:
    def __init__(self, reply):
        self.reply, self.requests = reply, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def verifier(reply, hostnames=()):
    server = Server(reply)
    client = httpx.AsyncClient(transport=httpx.MockTransport(server))
    return TurnstileCaptchaVerifier(SECRET, hostnames, 3, client=client), server


def ok(**extra):
    return httpx.Response(
        200, json={"success": True, "action": "register", "hostname": "a.com", **extra}
    )


def failure(*codes):
    return httpx.Response(200, json={"success": False, "error-codes": list(codes)})


async def test_valid_token_passes_and_request_is_exactly_the_documented_one():
    v, server = verifier(ok())
    assert await v.verify(TOKEN, "register") is CaptchaOutcome.PASSED
    (request,) = server.requests
    assert (
        str(request.url)
        == SITEVERIFY_URL
        == "https://challenges.cloudflare.com/turnstile/v0/siteverify"
    )
    assert request.method == "POST"
    assert parse_qs(request.content.decode()) == {
        "secret": [SECRET],
        "response": [TOKEN],
    }  # D8: sin remoteip


@pytest.mark.parametrize(
    "code", ["invalid-input-response", "timeout-or-duplicate", "missing-input-response"]
)
async def test_token_errors_are_rejected(code):
    v, _ = verifier(failure(code))
    assert await v.verify(TOKEN, "register") is CaptchaOutcome.REJECTED


@pytest.mark.parametrize(
    "code", ["missing-input-secret", "invalid-input-secret", "bad-request", "internal-error"]
)
async def test_configuration_and_provider_errors_are_unavailable(code):
    v, _ = verifier(failure(code))
    assert await v.verify(TOKEN, "register") is CaptchaOutcome.UNAVAILABLE


async def test_unknown_or_missing_error_codes_are_unavailable_fail_closed():
    for reply in (failure("algo-nuevo"), failure(), httpx.Response(200, json={"success": False})):
        v, _ = verifier(reply)
        assert await v.verify(TOKEN, "register") is CaptchaOutcome.UNAVAILABLE


async def test_config_error_wins_over_token_error():
    v, _ = verifier(failure("invalid-input-response", "invalid-input-secret"))
    assert await v.verify(TOKEN, "register") is CaptchaOutcome.UNAVAILABLE


async def test_other_action_is_rejected():  # AC-05
    v, _ = verifier(
        httpx.Response(200, json={"success": True, "action": "login", "hostname": "a.com"})
    )
    assert await v.verify(TOKEN, "register") is CaptchaOutcome.REJECTED


async def test_missing_action_is_rejected():
    v, _ = verifier(httpx.Response(200, json={"success": True, "hostname": "a.com"}))
    assert await v.verify(TOKEN, "register") is CaptchaOutcome.REJECTED


async def test_hostname_must_be_in_allowlist_when_configured():  # AC-05
    v, _ = verifier(ok(), hostnames=("otra.com",))
    assert await v.verify(TOKEN, "register") is CaptchaOutcome.REJECTED
    v, _ = verifier(ok(), hostnames=("OTRA.com", "A.com"))
    assert await v.verify(TOKEN, "register") is CaptchaOutcome.PASSED


async def test_hostname_is_not_checked_without_allowlist():
    v, _ = verifier(httpx.Response(200, json={"success": True, "action": "register"}))
    assert await v.verify(TOKEN, "register") is CaptchaOutcome.PASSED


@pytest.mark.parametrize(
    "reply",
    [
        httpx.TimeoutException("lento"),
        httpx.ConnectError("sin red"),
        httpx.Response(500, text="boom"),
        httpx.Response(502, json={"success": True}),
        httpx.Response(200, text="<html>no json</html>"),
        httpx.Response(200, json=["no", "es", "un", "objeto"]),
        httpx.Response(200, json={"success": "true"}),
        httpx.Response(302, headers={"location": "https://evil.example/"}),
    ],
)
async def test_failures_of_the_service_are_unavailable(reply):  # AC-04
    v, _ = verifier(reply)
    assert await v.verify(TOKEN, "register") is CaptchaOutcome.UNAVAILABLE


async def test_no_retries():
    v, server = verifier(httpx.Response(503))
    await v.verify(TOKEN, "register")
    assert len(server.requests) == 1


@pytest.mark.parametrize(
    "reply",
    [
        ok(),
        failure("invalid-input-response"),
        failure("invalid-input-secret"),
        httpx.Response(500, text=f"{SECRET}{TOKEN}"),
        httpx.ConnectError(f"{SECRET} {TOKEN}"),
        httpx.Response(200, text=f"no json {SECRET} {TOKEN}"),
    ],
)
async def test_logs_never_contain_token_secret_or_response(reply, caplog):  # AC-14
    caplog.set_level(logging.DEBUG)
    v, _ = verifier(reply)
    await v.verify(TOKEN, "register")
    text = "\n".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert SECRET not in text and TOKEN not in text and "a.com" not in text
    assert any("captcha" in r.getMessage().lower() for r in caplog.records)


async def test_logs_have_result_and_duration_only(caplog):
    caplog.set_level(logging.INFO)
    v, _ = verifier(ok())
    await v.verify(TOKEN, "register")
    (record,) = [r for r in caplog.records if r.name == "moveeasy.captcha"]
    assert record.result == "passed" and isinstance(record.duration_ms, int)


async def test_configuration_error_is_logged_at_error_level(caplog):
    caplog.set_level(logging.INFO)
    v, _ = verifier(failure("invalid-input-secret"))
    await v.verify(TOKEN, "register")
    assert any(r.levelno >= logging.ERROR for r in caplog.records)


async def test_exceptions_do_not_leak_the_secret_through_the_cause():
    v, _ = verifier(httpx.ConnectError(f"fallo con {SECRET}"))
    outcome = await v.verify(TOKEN, "register")
    assert outcome is CaptchaOutcome.UNAVAILABLE and SECRET not in repr(v)


async def test_disabled_verifier_always_passes_without_network():
    assert await DisabledCaptchaVerifier().verify("", "register") is CaptchaOutcome.PASSED
