"""Value object `Email` (spec 03, RN-2): normalización y validación conservadora."""

import pytest

from moveeasy.domain.exceptions import InvalidEmailError
from moveeasy.domain.user import Email


def test_email_normalization_and_validation():
    assert Email("  Ana.Perez+Mudanza@Example.COM ").value == "ana.perez+mudanza@example.com"
    assert Email("A@b.co") == Email("a@B.CO")


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "sin-arroba",
        "dos@@example.com",
        "a@b",  # sin punto en el dominio
        "a b@example.com",
        "ñandú@example.com",  # solo ASCII (conservador)
        "a@-example.com",
        "a@example..com",
        "@example.com",
        "a@",
        ("x" * 65) + "@example.com",  # parte local > 64
        ("x" * 250) + "@e.co",  # total > 254
    ],
)
def test_email_rejects_invalid_values(raw):
    with pytest.raises(InvalidEmailError):
        Email(raw)


def test_email_accepts_maximum_length():
    local = "a" * 64
    domain = ("b" * 60 + ".") * 2 + "com"  # 61*2+3 = 125
    raw = f"{local}@{domain}"
    assert len(raw) <= 254
    assert Email(raw).value == raw


def test_email_repr_and_str_do_not_break():
    assert str(Email("a@b.co")) == "a@b.co"
