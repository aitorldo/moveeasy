"""PasswordPolicy (spec 03, RN-1)."""

import pytest

from moveeasy.domain.exceptions import WeakPasswordError
from moveeasy.domain.password import PasswordPolicy, WeakPasswordReason
from moveeasy.domain.user import Email

EMAIL = Email("ana@example.com")
policy = PasswordPolicy()


def reason_of(password: str, email: Email = EMAIL) -> WeakPasswordReason:
    with pytest.raises(WeakPasswordError) as info:
        policy.validate(password, email)
    return info.value.reason


def test_password_policy_rejects_short_common_or_email_equal():
    assert reason_of("corta-11-ch") == WeakPasswordReason.TOO_SHORT
    assert reason_of("password1234") == WeakPasswordReason.COMMON
    assert reason_of("PASSWORD1234") == WeakPasswordReason.COMMON  # sin distinguir mayúsculas
    assert reason_of("ana@example.com") == WeakPasswordReason.EQUALS_EMAIL
    assert reason_of("  ANA@example.com  ") == WeakPasswordReason.EQUALS_EMAIL


def test_password_accepts_boundaries_without_composition_rules():
    policy.validate("pqrstuvwxyzk", EMAIL)  # mínimo: solo minúsculas, sin reglas de composición
    policy.validate("ñ" * 128, EMAIL)  # máximo: se cuentan caracteres, no bytes


def test_password_rejects_129_characters():
    assert reason_of("a" * 129) == WeakPasswordReason.TOO_LONG


@pytest.mark.parametrize("blank", [" " * 20, "\t" * 15, " \n " * 6])
def test_password_rejects_only_whitespace(blank):
    assert reason_of(blank) == WeakPasswordReason.BLANK


def test_password_error_message_never_contains_the_password():
    with pytest.raises(WeakPasswordError) as info:
        policy.validate("password1234", EMAIL)
    assert "password1234" not in str(info.value) and "password1234" not in repr(info.value)
