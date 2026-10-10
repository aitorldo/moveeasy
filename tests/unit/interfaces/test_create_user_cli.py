"""CLI `create_user` (spec 03c §7, AC-11, AC-12). Sin BD: puertos en memoria."""

import logging

import pytest

from moveeasy.application.errors import EmailAlreadyRegisteredError, InvalidQuotaOverrideError
from moveeasy.domain.exceptions import InvalidEmailError, WeakPasswordError
from moveeasy.interfaces.api.security_log import SecurityLog
from moveeasy.interfaces.cli import create_user
from tests.unit.application.auth_fakes import FakePasswordHasher, InMemoryUserRepository

pytestmark = pytest.mark.anyio
GOOD = "contraseña-larga-123"


@pytest.fixture
def anyio_backend():
    return "asyncio"


# --- caso de uso -------------------------------------------------------------------------------


async def test_create_without_quota_registers_with_the_default_quota():  # AC-11
    users, hasher = InMemoryUserRepository(), FakePasswordHasher()
    created = await create_user.create(
        users, hasher, SecurityLog(), " Ana@Example.com ", GOOD, None
    )
    assert created.email == "ana@example.com" and created.daily_quota is None
    assert users.users[created.user_id].password_hash == f"h:{GOOD}" and users.overrides == {}


async def test_create_with_quota_sets_the_03b_override():  # AC-11
    users = InMemoryUserRepository()
    created = await create_user.create(
        users, FakePasswordHasher(), SecurityLog(), "ana@example.com", GOOD, 7
    )
    assert users.overrides == {created.user_id: 7}


@pytest.mark.parametrize("quota", [-1, 1001])
async def test_quota_out_of_range_creates_nothing(quota):
    users = InMemoryUserRepository()
    with pytest.raises(InvalidQuotaOverrideError):
        await create_user.create(
            users, FakePasswordHasher(), SecurityLog(), "ana@example.com", GOOD, quota
        )
    assert not users.users


@pytest.mark.parametrize(
    ("email", "password", "error"),
    [("no-es-email", GOOD, InvalidEmailError), ("ana@example.com", "corta", WeakPasswordError)],
)
async def test_validation_errors_use_the_03_policy(email, password, error):
    users = InMemoryUserRepository()
    with pytest.raises(error):
        await create_user.create(users, FakePasswordHasher(), SecurityLog(), email, password, None)
    assert not users.users


async def test_duplicate_email():
    users, hasher = InMemoryUserRepository(), FakePasswordHasher()
    await create_user.create(users, hasher, SecurityLog(), "ana@example.com", GOOD, None)
    with pytest.raises(EmailAlreadyRegisteredError):
        await create_user.create(users, hasher, SecurityLog(), "ANA@example.com", GOOD, None)


async def test_the_cli_does_not_depend_on_the_registration_mode_or_the_captcha():
    source = create_user.__file__
    text = open(source, encoding="utf-8").read()
    for forbidden in ("RegistrationMode", "captcha", "Captcha", "RegisterUserPublic"):
        assert forbidden not in text.replace("el captcha", "")  # solo el docstring lo menciona


# --- main(): contraseña, confirmación y salida -------------------------------------------------


class Recorder:
    def __init__(self, error: Exception | None = None):
        self.calls, self.error = [], error

    async def __call__(self, settings, email, password, quota):
        self.calls.append((email, password, quota))
        if self.error:
            raise self.error
        return create_user.CreatedUser(__import__("uuid").UUID(int=1), email.strip().lower(), quota)


@pytest.fixture
def run(monkeypatch):
    monkeypatch.setattr(create_user, "get_create_user_settings", lambda: object())
    monkeypatch.delenv(create_user.PASSWORD_ENV, raising=False)

    def _run(*argv, error=None, env_password=None, prompts=None, answer=None, tty=True):
        recorder = Recorder(error)
        monkeypatch.setattr(create_user, "_run", recorder)
        if env_password is not None:
            monkeypatch.setenv(create_user.PASSWORD_ENV, env_password)
        monkeypatch.setattr("sys.stdin.isatty", lambda: tty, raising=False)
        monkeypatch.setattr(create_user.getpass, "getpass", lambda _p="": next(prompts))
        monkeypatch.setattr("builtins.input", lambda _p="": answer)
        with pytest.raises(SystemExit) as exit_:
            create_user.main(list(argv))
        return exit_.value.code, recorder

    return _run


def test_password_from_environment_variable_and_it_is_removed_from_the_environment(
    run, capsys, monkeypatch
):
    code, rec = run("--email", "ana@example.com", env_password=GOOD)
    out = capsys.readouterr()
    assert code == 0 and rec.calls == [("ana@example.com", GOOD, None)]
    assert GOOD not in out.out + out.err and "ana@example.com" in out.out
    assert create_user.PASSWORD_ENV not in __import__("os").environ  # AC-11


def test_password_from_hidden_prompt_twice(run, capsys):
    code, rec = run("--email", "ana@example.com", "--daily-quota", "5", prompts=iter([GOOD, GOOD]))
    out = capsys.readouterr()
    assert code == 0 and rec.calls == [("ana@example.com", GOOD, 5)]
    assert GOOD not in out.out + out.err and "cuota diaria propia: 5" in out.out


def test_prompt_mismatch_creates_nothing(run, capsys):
    code, rec = run("--email", "ana@example.com", prompts=iter([GOOD, GOOD + "x"]))
    assert code == 1 and rec.calls == []
    assert GOOD not in capsys.readouterr().err


def test_without_terminal_and_without_variable_it_fails(run):
    code, rec = run("--email", "ana@example.com", tty=False, prompts=iter([]))
    assert code == 1 and rec.calls == []


def test_password_is_never_accepted_as_an_argument(run, capsys):
    with pytest.raises(SystemExit) as exit_:
        create_user.main(["--email", "a@b.co", "--password", GOOD])
    assert exit_.value.code == 2 and GOOD not in capsys.readouterr().out


def test_quota_out_of_range_fails_before_asking_for_the_password(run):
    code, rec = run("--email", "ana@example.com", "--daily-quota", "5000", prompts=iter([]))
    assert code == 1 and rec.calls == []


@pytest.mark.parametrize(
    ("error", "fragment"),
    [
        (EmailAlreadyRegisteredError("x"), "ya existe"),
        (InvalidEmailError("x"), "email no es válido"),
        (InvalidQuotaOverrideError("x"), "cuota debe estar"),
    ],
)
def test_errors_exit_with_a_clear_message_and_no_leaks(run, capsys, error, fragment):
    code, _ = run("--email", "ana@example.com", env_password=GOOD, error=error)
    err = capsys.readouterr().err
    assert code == 1 and fragment in err and GOOD not in err and "Traceback" not in err


def test_weak_password_message_does_not_echo_the_password(run, capsys):
    from moveeasy.domain.enums import WeakPasswordReason

    code, _ = run(
        "--email",
        "ana@example.com",
        env_password="corta",
        error=WeakPasswordError(WeakPasswordReason.TOO_SHORT),
    )
    err = capsys.readouterr().err
    assert (
        code == 1
        and "demasiado corta" in err
        and "corta\n" not in err.replace("demasiado corta", "")
    )


def test_dev_does_not_ask_for_confirmation(run):
    code, rec = run("--email", "ana@example.com", env_password=GOOD, answer=None)
    assert code == 0 and len(rec.calls) == 1


def test_ac12_pro_requires_the_typed_confirmation(run):
    code, rec = run(
        "--email", "ana@example.com", "--environment", "pro", env_password=GOOD, answer="no"
    )
    assert code == 1 and rec.calls == []
    code, rec = run(
        "--email", "ana@example.com", "--environment", "pro", env_password=GOOD, answer="pro"
    )
    assert code == 0 and len(rec.calls) == 1


def test_ac12_pro_with_yes_skips_the_prompt(run):
    code, rec = run(
        "--email",
        "ana@example.com",
        "--environment",
        "pro",
        "--yes",
        env_password=GOOD,
        answer="no",
    )
    assert code == 0 and len(rec.calls) == 1


def test_logs_have_no_password_or_email(run, caplog):
    caplog.set_level(logging.DEBUG)
    run("--email", "persona.real@example.com", env_password=GOOD)
    text = "\n".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert GOOD not in text and "persona.real" not in text


async def test_audit_events_have_no_password_or_email(caplog):
    caplog.set_level(logging.INFO)
    users = InMemoryUserRepository()
    await create_user.create(
        users, FakePasswordHasher(), SecurityLog(), "persona.real@example.com", GOOD, 4
    )
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "event=register " in text and "event=quota_override_changed" in text
    assert GOOD not in text and "persona.real" not in text and "@" not in text
