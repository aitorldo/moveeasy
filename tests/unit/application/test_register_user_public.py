"""RegisterUserPublic y GetPublicConfig (spec 03c §5, AC-01, AC-03, AC-04, AC-06, AC-07)."""

import pytest

from moveeasy.application.dto import CaptchaOutcome
from moveeasy.application.errors import EmailAlreadyRegisteredError
from moveeasy.application.register_user import RegisterUser
from moveeasy.application.register_user_public import (
    REGISTER_CAPTCHA_ACTION,
    GetPublicConfig,
    RegisterUserPublic,
)
from moveeasy.domain.exceptions import (
    CaptchaFailedError,
    CaptchaRequiredError,
    CaptchaUnavailableError,
    InvalidEmailError,
    RegistrationClosedError,
    WeakPasswordError,
)
from moveeasy.domain.registration import RegistrationMode
from tests.unit.application.auth_fakes import (
    FakePasswordHasher,
    FixedClock,
    InMemoryUserRepository,
    SequentialIds,
)
from tests.unit.application.registration_fakes import FakeCaptchaVerifier, FakeRegistrationSettings

pytestmark = pytest.mark.anyio
GOOD = "contraseña-larga-123"
TOKEN = "0.AbC-d_E.token"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def build(settings=None, verifier=None):
    users, hasher = InMemoryUserRepository(), FakePasswordHasher()
    events: list[str] = []
    verifier = verifier or FakeCaptchaVerifier()
    verifier.events = events
    register = RegisterUser(users, hasher, FixedClock(), SequentialIds())
    use_case = RegisterUserPublic(settings or FakeRegistrationSettings(), verifier, register)
    users.lookups = 0
    original_get = users.get_by_email

    async def counting_get(email):
        users.lookups += 1
        return await original_get(email)

    users.get_by_email = counting_get
    return use_case, users, hasher, verifier


async def test_open_with_valid_token_registers_and_checks_the_fixed_action():  # AC-03
    use_case, users, _, verifier = build()
    user = await use_case.execute("ana@example.com", GOOD, TOKEN)
    assert user.id in users.users
    assert (
        verifier.calls == [(TOKEN, REGISTER_CAPTCHA_ACTION)]
        and REGISTER_CAPTCHA_ACTION == "register"
    )


@pytest.mark.parametrize("body", [("ana@example.com", GOOD), ("no-es-email", "x"), ("", "")])
async def test_closed_always_403_without_touching_anything(body):  # AC-01
    use_case, users, hasher, verifier = build(FakeRegistrationSettings(RegistrationMode.CLOSED))
    with pytest.raises(RegistrationClosedError):
        await use_case.execute(*body, TOKEN)
    assert verifier.calls == [] and hasher.hash_calls == 0 and not users.users
    assert users.lookups == 0  # no se consulta si el email existe


@pytest.mark.parametrize("token", [None, "", "   "])
async def test_missing_token_is_captcha_required_without_calling_verifier(token):  # AC-03
    use_case, _, _, verifier = build()
    with pytest.raises(CaptchaRequiredError):
        await use_case.execute("ana@example.com", GOOD, token)
    assert verifier.calls == []


@pytest.mark.parametrize("token", ["a" * 2049, "con espacios", "tab\there", "ñandú", "x\ny"])
async def test_malformed_or_oversized_token_fails_without_calling_verifier(token):  # §11.4
    use_case, _, _, verifier = build()
    with pytest.raises(CaptchaFailedError):
        await use_case.execute("ana@example.com", GOOD, token)
    assert verifier.calls == []


async def test_token_of_exactly_2048_chars_is_sent_to_the_verifier():
    use_case, _, _, verifier = build()
    await use_case.execute("ana@example.com", GOOD, "a" * 2048)
    assert len(verifier.calls) == 1


@pytest.mark.parametrize(
    ("email", "password", "error"),
    [("no-es-email", GOOD, InvalidEmailError), ("ana@example.com", "corta", WeakPasswordError)],
)
async def test_invalid_body_does_not_consume_the_token(email, password, error):  # AC-06, §11.10
    use_case, users, _, verifier = build()
    with pytest.raises(error):
        await use_case.execute(email, password, TOKEN)
    assert verifier.calls == [] and not users.users


async def test_rejected_captcha_is_failed_and_creates_no_user():  # AC-03
    use_case, users, hasher, _ = build(verifier=FakeCaptchaVerifier(CaptchaOutcome.REJECTED))
    with pytest.raises(CaptchaFailedError):
        await use_case.execute("ana@example.com", GOOD, TOKEN)
    assert not users.users and hasher.hash_calls == 0


async def test_unavailable_captcha_is_fail_closed():  # AC-04
    use_case, users, hasher, _ = build(verifier=FakeCaptchaVerifier(CaptchaOutcome.UNAVAILABLE))
    with pytest.raises(CaptchaUnavailableError):
        await use_case.execute("ana@example.com", GOOD, TOKEN)
    assert not users.users and hasher.hash_calls == 0


async def test_duplicate_email_is_checked_after_the_captcha():  # §5.2, enumeración
    use_case, _, _, verifier = build()
    await use_case.execute("ana@example.com", GOOD, TOKEN)
    verifier.outcome = CaptchaOutcome.REJECTED
    with pytest.raises(CaptchaFailedError):  # sin captcha válido no se revela nada
        await use_case.execute("ana@example.com", GOOD, TOKEN)
    verifier.outcome = CaptchaOutcome.PASSED
    with pytest.raises(EmailAlreadyRegisteredError):
        await use_case.execute("ana@example.com", GOOD, TOKEN)


async def test_order_is_mode_then_validation_then_captcha_then_register():  # AC-06
    use_case, users, _, verifier = build()
    original_add = users.add

    async def add(user):
        verifier.events.append("register")
        await original_add(user)

    users.add = add
    await use_case.execute("ana@example.com", GOOD, TOKEN)
    assert verifier.events == ["captcha", "register"]


async def test_open_with_captcha_disabled_skips_the_token_in_dev():  # §4.2.4
    settings = FakeRegistrationSettings(captcha_provider=None, site_key=None)
    use_case, users, _, verifier = build(settings)
    await use_case.execute("ana@example.com", GOOD, None)
    assert verifier.calls == [] and len(users.users) == 1


def test_public_config_closed_hides_captcha():  # AC-07
    config = GetPublicConfig(FakeRegistrationSettings(RegistrationMode.CLOSED)).execute()
    assert (config.open, config.captcha_provider, config.captcha_site_key) == (False, None, None)


def test_public_config_open_with_turnstile():  # AC-07
    config = GetPublicConfig(FakeRegistrationSettings()).execute()
    assert (config.open, config.captcha_provider, config.captcha_site_key) == (
        True,
        "turnstile",
        "site-key-publica",
    )


def test_public_config_open_without_captcha_has_none():
    settings = FakeRegistrationSettings(captcha_provider=None, site_key=None)
    config = GetPublicConfig(settings).execute()
    assert config.open is True and config.captcha_provider is None
