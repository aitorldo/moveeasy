"""JwtTokenService (spec 03, RN-4, CA-5)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest

from moveeasy.application.errors import InvalidAccessTokenError
from moveeasy.infrastructure.security.jwt_service import JwtTokenService

SECRET = "s" * 80
NOW = datetime(2026, 10, 5, 12, 0, tzinfo=UTC)
ISS, AUD = "moveeasy", "moveeasy-api"
USER = UUID("12345678-1234-5678-1234-567812345678")


def service(**kwargs) -> JwtTokenService:
    base = {"secret": SECRET, "issuer": ISS, "audience": AUD, "access_ttl_minutes": 15}
    return JwtTokenService(**{**base, **kwargs})


def claims(**overrides) -> dict:
    base = {
        "sub": str(USER),
        "iat": int(NOW.timestamp()),
        "exp": int((NOW + timedelta(minutes=15)).timestamp()),
        "iss": ISS,
        "aud": AUD,
        "type": "access",
    }
    base.update(overrides)
    return {k: v for k, v in base.items() if v is not None}


def forge(payload: dict, key: str | None = SECRET, algorithm: str = "HS256") -> str:
    return jwt.encode(payload, key, algorithm=algorithm)


def test_issue_and_verify_roundtrip():
    token = service().issue_access_token(USER, NOW)
    assert token.expires_in == 15 * 60
    assert service().verify_access_token(token.token, NOW + timedelta(minutes=1)) == USER


def test_issued_token_carries_the_spec_claims_and_the_fixed_algorithm():
    token = service().issue_access_token(USER, NOW).token
    assert jwt.get_unverified_header(token)["alg"] == "HS256"
    payload = jwt.decode(
        token,
        SECRET,
        algorithms=["HS256"],
        audience=AUD,
        options={"verify_exp": False, "verify_iat": False},
    )
    assert payload["sub"] == str(USER) and payload["type"] == "access"
    assert payload["iss"] == ISS and payload["aud"] == AUD
    assert payload["iat"] == int(NOW.timestamp())
    assert payload["exp"] == int((NOW + timedelta(minutes=15)).timestamp())


def test_jwt_rejects_none_alg_wrong_alg_aud_iss_expired():
    svc = service()
    bad = {
        "alg none": forge(claims(), key=None, algorithm="none"),
        "alg HS384 (distinto al fijado)": forge(claims(), algorithm="HS384"),
        "alg HS512": forge(claims(), algorithm="HS512"),
        "firma de otro secreto": forge(claims(), key="x" * 80),
        "aud erróneo": forge(claims(aud="otra-api")),
        "aud ausente": forge(claims(aud=None)),
        "iss erróneo": forge(claims(iss="otro-emisor")),
        "iss ausente": forge(claims(iss=None)),
        "caducado": forge(claims(exp=int((NOW - timedelta(seconds=1)).timestamp()))),
        "exp ausente": forge(claims(exp=None)),
        "sub ausente": forge(claims(sub=None)),
        "sub no es UUID": forge(claims(sub="admin")),
        "type refresh": forge(claims(type="refresh")),
        "type ausente": forge(claims(type=None)),
        "iat en el futuro": forge(claims(iat=int((NOW + timedelta(hours=1)).timestamp()))),
        "iat ausente": forge(claims(iat=None)),
    }
    for name, token in bad.items():
        with pytest.raises(InvalidAccessTokenError):
            svc.verify_access_token(token, NOW + timedelta(seconds=30))
            pytest.fail(f"aceptó un token inválido: {name}")


def test_token_expires_exactly_at_exp():
    svc = service()
    token = svc.issue_access_token(USER, NOW).token
    svc.verify_access_token(token, NOW + timedelta(minutes=15) - timedelta(seconds=1))
    with pytest.raises(InvalidAccessTokenError):
        svc.verify_access_token(token, NOW + timedelta(minutes=15))


@pytest.mark.parametrize("garbage", ["", "abc", "a.b.c", "Bearer x", "x" * 5000, "..", "é.é.é"])
def test_garbage_is_rejected_without_other_exceptions(garbage):
    with pytest.raises(InvalidAccessTokenError):
        service().verify_access_token(garbage, NOW)


def test_tampered_payload_is_rejected():
    token = service().issue_access_token(USER, NOW).token
    header, _payload, sig = token.split(".")
    other = forge(claims(sub=str(uuid4()))).split(".")[1]
    with pytest.raises(InvalidAccessTokenError):
        service().verify_access_token(f"{header}.{other}.{sig}", NOW)


def test_error_message_does_not_leak_token_or_secret():
    token = forge(claims(aud="otra-api"))
    with pytest.raises(InvalidAccessTokenError) as info:
        service().verify_access_token(token, NOW)
    assert token not in str(info.value) and SECRET not in str(info.value)


def test_refresh_tokens_are_opaque_random_and_unique():
    svc = service()
    tokens = {svc.new_refresh_token() for _ in range(200)}
    assert len(tokens) == 200
    assert all(len(t) >= 43 and "." not in t for t in tokens)  # >= 256 bits en base64url


def test_secret_is_not_in_repr():
    assert SECRET not in repr(service())
