"""Límite de tamaño y rate limiting (CL-04, CL-14, R-01, R-03)."""

import asyncio
import json

import pytest

from moveeasy.interfaces.api.limits import RequestGuardMiddleware
from tests.unit.application.fakes import FakeVisionAnalyzer

from .conftest import URL, jpeg_bytes, make_client, post

BOUNDARY = "xBOUNDARYx"
MB = 1024 * 1024


def multipart(data: bytes, room="salon") -> bytes:
    head = (
        f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="room_type"\r\n\r\n{room}\r\n'
        f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="file"; filename="a.jpg"\r\n'
        "Content-Type: image/jpeg\r\n\r\n"
    ).encode()
    return head + data + f"\r\n--{BOUNDARY}--\r\n".encode()


def chunks(body: bytes, size=64 * 1024):
    for i in range(0, len(body), size):
        yield body[i : i + size]


# --- CL-14 -------------------------------------------------------------------------------------


def test_cl14_eleventh_request_in_a_minute_is_429_with_retry_after():
    client = make_client(FakeVisionAnalyzer())
    codes = [post(client, jpeg_bytes()).status_code for _ in range(10)]
    assert codes == [200] * 10

    r = post(client, jpeg_bytes())
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "RATE_LIMITED"
    assert set(r.json()["error"]) == {"code", "message"}
    assert 1 <= int(r.headers["retry-after"]) <= 60
    assert r.headers["x-content-type-options"] == "nosniff"


def test_cl14_failed_requests_also_count():
    client = make_client(FakeVisionAnalyzer())
    for _ in range(10):
        assert post(client, b"").status_code == 400
    assert post(client, jpeg_bytes()).status_code == 429


def test_rate_limit_is_configurable():
    client = make_client(FakeVisionAnalyzer(), rate_limit_analyze="2/minute")
    assert [post(client, jpeg_bytes()).status_code for _ in range(3)] == [200, 200, 429]


def test_rate_limit_is_per_ip_and_per_app():
    from fastapi.testclient import TestClient

    from moveeasy.interfaces.api.dependencies import get_vision_analyzer
    from tests.integration.api.conftest import make_app

    app = make_app(FakeVisionAnalyzer(), rate_limit_analyze="1/minute")
    a = TestClient(app, client=("10.0.0.1", 1))
    b = TestClient(app, client=("10.0.0.2", 1))
    assert post(a, jpeg_bytes()).status_code == 200
    assert post(a, jpeg_bytes()).status_code == 429
    assert post(b, jpeg_bytes()).status_code == 200
    assert get_vision_analyzer in app.dependency_overrides
    # otra app tiene su propio contador
    assert (
        post(
            make_client(FakeVisionAnalyzer(), rate_limit_analyze="1/minute"), jpeg_bytes()
        ).status_code
        == 200
    )


def test_rate_limit_only_applies_to_the_analyze_endpoint():
    client = make_client(FakeVisionAnalyzer(), rate_limit_analyze="1/minute")
    assert all(client.get("/health").status_code == 200 for _ in range(20))


def test_invalid_rate_limit_setting_fails_startup():
    with pytest.raises(ValueError):
        make_client(rate_limit_analyze="muchas")


# --- CL-04: tamaño -----------------------------------------------------------------------------


def test_cl04_oversized_chunked_body_without_content_length_is_413():
    client = make_client(FakeVisionAnalyzer())
    body = multipart(b"\xff\xd8\xff" + b"\x00" * (12 * MB))
    r = client.post(
        URL,
        content=chunks(body),
        headers={"content-type": f"multipart/form-data; boundary={BOUNDARY}"},
    )
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "IMAGE_TOO_LARGE"


def test_max_body_bytes_is_configurable():
    client = make_client(FakeVisionAnalyzer(), max_body_bytes=2048)
    assert post(client, b"\xff\xd8\xff" + b"\x00" * 4096).status_code == 413


def test_chunked_body_within_limit_is_processed():
    client = make_client(FakeVisionAnalyzer())
    r = client.post(
        URL,
        content=chunks(multipart(jpeg_bytes())),
        headers={"content-type": f"multipart/form-data; boundary={BOUNDARY}"},
    )
    assert r.status_code == 200


# --- Middleware ASGI directo: no se lee el cuerpo antes de decidir -----------------------------


def run_asgi(middleware, scope, messages):
    sent, received = [], []

    async def receive():
        received.append("read")
        return messages.pop(0) if messages else {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    asyncio.run(middleware(scope, receive, send))
    return sent, received


def scope(headers=(), client=("1.2.3.4", 1), method="POST", path=URL):
    return {
        "type": "http",
        "method": method,
        "path": path,
        "headers": list(headers),
        "client": client,
    }


async def _never_called(scope, receive, send):  # pragma: no cover
    raise AssertionError("la app no debería ejecutarse")


def test_ca_429_is_decided_without_reading_the_body():
    mw = RequestGuardMiddleware(_ok_app, path=URL, max_body_bytes=MB, rate_limit="1/minute")
    run_asgi(mw, scope(), [{"type": "http.request", "body": b"x"}])  # consume el cupo
    sent, received = run_asgi(mw, scope(), [{"type": "http.request", "body": b"x"}])
    assert sent[0]["status"] == 429
    assert received == []  # nunca se llamó a receive()


def test_cl04_declared_oversize_is_decided_without_reading_the_body():
    mw = RequestGuardMiddleware(_never_called, path=URL, max_body_bytes=100, rate_limit="5/minute")
    sent, received = run_asgi(mw, scope([(b"content-length", b"101")]), [])
    assert sent[0]["status"] == 413
    assert received == []


def test_oversized_declared_length_does_not_consume_rate_limit():
    mw = RequestGuardMiddleware(_ok_app, path=URL, max_body_bytes=100, rate_limit="1/minute")
    for _ in range(3):
        sent, _ = run_asgi(mw, scope([(b"content-length", b"999")]), [])
        assert sent[0]["status"] == 413
    sent, _ = run_asgi(
        mw, scope([(b"content-length", b"5")]), [{"type": "http.request", "body": b"x"}]
    )
    assert sent[0]["status"] == 200


def test_malformed_content_length_is_ignored_and_stream_is_still_limited():
    mw = RequestGuardMiddleware(_reading_app, path=URL, max_body_bytes=10, rate_limit="5/minute")
    messages = [{"type": "http.request", "body": b"x" * 20, "more_body": False}]
    sent, _ = run_asgi(mw, scope([(b"content-length", b"abc")]), messages)
    assert sent[0]["status"] == 413


def test_other_paths_methods_and_scopes_pass_through():
    mw = RequestGuardMiddleware(_ok_app, path=URL, max_body_bytes=1, rate_limit="1/minute")
    for _ in range(3):
        for sc in (scope(path="/health", method="GET"), scope(method="GET")):
            sent, _ = run_asgi(mw, sc, [])
            assert sent[0]["status"] == 200
    lifespan = []

    async def app(scope, receive, send):
        lifespan.append(scope["type"])

    asyncio.run(
        RequestGuardMiddleware(app, path=URL, max_body_bytes=1, rate_limit="1/minute")(
            {"type": "lifespan"}, None, None
        )
    )
    assert lifespan == ["lifespan"]


def test_missing_client_is_grouped_under_unknown():
    mw = RequestGuardMiddleware(_ok_app, path=URL, max_body_bytes=MB, rate_limit="1/minute")
    sc = scope(client=None)
    run_asgi(mw, sc, [{"type": "http.request", "body": b"x"}])
    sent, _ = run_asgi(mw, sc, [{"type": "http.request", "body": b"x"}])
    assert sent[0]["status"] == 429


async def _reading_app(scope, receive, send):
    while (await receive()).get("more_body"):
        pass
    await _ok_app(scope, receive, send)


async def _ok_app(scope, receive, send):
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})


# --- IP del cliente detrás de proxies (R-01) ---------------------------------------------------


def xff(value: str):
    return [(b"x-forwarded-for", value.encode())]


def status_of(mw, sc):
    sent, _ = run_asgi(mw, sc, [{"type": "http.request", "body": b"x"}])
    return sent[0]["status"]


def guard(hops: int, limit="1/minute"):
    return RequestGuardMiddleware(
        _ok_app, path=URL, max_body_bytes=MB, rate_limit=limit, trusted_proxy_hops=hops
    )


def test_r01_default_ignores_x_forwarded_for_so_it_cannot_be_spoofed():
    mw = guard(hops=0)
    assert status_of(mw, scope(headers=xff("1.1.1.1"))) == 200
    assert status_of(mw, scope(headers=xff("2.2.2.2"))) == 429  # misma IP real: mismo cupo


def test_r01_one_hop_uses_the_rightmost_entry_not_the_client_supplied_one():
    mw = guard(hops=1)
    assert status_of(mw, scope(headers=xff("6.6.6.6, 203.0.113.7"))) == 200
    # el cliente cambia lo que ÉL envía (izquierda), pero la IP añadida por el proxy es la misma
    assert status_of(mw, scope(headers=xff("7.7.7.7, 203.0.113.7"))) == 429
    assert status_of(mw, scope(headers=xff("7.7.7.7, 198.51.100.9"))) == 200


def test_r01_two_hops_uses_the_second_rightmost_entry():
    mw = guard(hops=2)
    assert status_of(mw, scope(headers=xff("x, 203.0.113.7, 10.0.0.1"))) == 200
    assert status_of(mw, scope(headers=xff("y, 203.0.113.7, 10.0.0.2"))) == 429


def test_r01_fewer_entries_than_hops_falls_back_to_the_socket_peer():
    mw = guard(hops=2)
    assert status_of(mw, scope(headers=xff("203.0.113.7"))) == 200
    assert status_of(mw, scope(headers=xff("198.51.100.9"))) == 429  # mismo peer 1.2.3.4


def test_r01_missing_header_falls_back_to_the_socket_peer():
    mw = guard(hops=1)
    assert status_of(mw, scope()) == 200
    assert status_of(mw, scope()) == 429


def test_r01_repeated_headers_are_joined_in_order():
    mw = guard(hops=1)
    headers = [(b"x-forwarded-for", b"6.6.6.6"), (b"x-forwarded-for", b"203.0.113.7")]
    assert status_of(mw, scope(headers=headers)) == 200
    assert status_of(mw, scope(headers=xff("9.9.9.9, 203.0.113.7"))) == 429


def test_trusted_proxy_hops_setting_reaches_the_app():
    from fastapi.testclient import TestClient

    from moveeasy.interfaces.api.dependencies import get_vision_analyzer  # noqa: F401
    from tests.integration.api.conftest import make_app

    app = make_app(FakeVisionAnalyzer(), rate_limit_analyze="1/minute", trusted_proxy_hops=1)
    client = TestClient(app)
    first = post(client, jpeg_bytes(), headers={"x-forwarded-for": "6.6.6.6, 203.0.113.7"})
    second = post(client, jpeg_bytes(), headers={"x-forwarded-for": "7.7.7.7, 203.0.113.7"})
    other = post(client, jpeg_bytes(), headers={"x-forwarded-for": "7.7.7.7, 198.51.100.9"})
    assert [first.status_code, second.status_code, other.status_code] == [200, 429, 200]


# --- Reutilización por otros endpoints (spec 02) -----------------------------------------------


def test_too_large_error_is_configurable_per_instance():
    mw = RequestGuardMiddleware(
        _never_called,
        path=URL,
        max_body_bytes=10,
        rate_limit="5/minute",
        too_large_error=("PAYLOAD_TOO_LARGE", "Cuerpo demasiado grande."),
    )
    sent, _ = run_asgi(mw, scope([(b"content-length", b"11")]), [])
    body = json.loads(sent[1]["body"])
    assert sent[0]["status"] == 413
    assert body["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_too_large_error_defaults_to_the_image_code():
    mw = RequestGuardMiddleware(_never_called, path=URL, max_body_bytes=10, rate_limit="5/minute")
    sent, _ = run_asgi(mw, scope([(b"content-length", b"11")]), [])
    assert json.loads(sent[1]["body"])["error"]["code"] == "IMAGE_TOO_LARGE"


def test_two_instances_with_different_paths_do_not_share_counters():
    outer = RequestGuardMiddleware(_ok_app, path="/b", max_body_bytes=MB, rate_limit="1/minute")
    inner = RequestGuardMiddleware(outer, path="/a", max_body_bytes=MB, rate_limit="1/minute")
    body = [{"type": "http.request", "body": b"x"}]
    a, b = scope(path="/a"), scope(path="/b")
    assert run_asgi(inner, a, list(body))[0][0]["status"] == 200
    assert run_asgi(inner, a, list(body))[0][0]["status"] == 429
    assert run_asgi(inner, b, list(body))[0][0]["status"] == 200  # contador propio
    assert run_asgi(inner, b, list(body))[0][0]["status"] == 429
