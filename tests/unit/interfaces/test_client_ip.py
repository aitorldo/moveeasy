"""IP del cliente (spec 03, RN-10): X-Forwarded-For solo con TRUSTED_PROXY_HOPS > 0."""

import pytest

from moveeasy.interfaces.api.client_ip import resolve_client_ip

PEER = "198.51.100.9"


def headers(*values: str) -> list[tuple[bytes, bytes]]:
    return [(b"x-forwarded-for", v.encode()) for v in values]


def test_untrusted_x_forwarded_for_is_ignored():
    assert resolve_client_ip(PEER, headers("6.6.6.6"), hops=0) == PEER
    assert resolve_client_ip(PEER, headers("6.6.6.6, 7.7.7.7"), hops=0) == PEER


def test_trusted_hops_take_the_nth_address_from_the_right():
    h = headers("6.6.6.6, 203.0.113.7")  # lo de la izquierda lo escribe el cliente
    assert resolve_client_ip(PEER, h, hops=1) == "203.0.113.7"
    assert resolve_client_ip(PEER, h, hops=2) == "6.6.6.6"


def test_multiple_headers_are_joined_in_order():
    assert resolve_client_ip(PEER, headers("6.6.6.6", "203.0.113.7"), hops=1) == "203.0.113.7"


@pytest.mark.parametrize("value", ["", "no-es-ip", "1.2.3.4:80", "1.2.3.4\r\nX: y", "<script>"])
def test_garbage_in_the_trusted_position_falls_back_to_the_peer(value):
    assert resolve_client_ip(PEER, headers(f"6.6.6.6, {value}"), hops=1) == PEER


def test_missing_or_short_header_falls_back_to_the_peer():
    assert resolve_client_ip(PEER, [], hops=1) == PEER
    assert resolve_client_ip(PEER, headers("203.0.113.7"), hops=2) == PEER


def test_ipv6_is_normalized():
    assert resolve_client_ip(PEER, headers("2001:DB8::1"), hops=1) == "2001:db8::1"


def test_unknown_peer_is_labelled():
    assert resolve_client_ip(None, [], hops=0) == "unknown"
