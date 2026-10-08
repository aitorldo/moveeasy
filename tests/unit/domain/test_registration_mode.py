"""RegistrationMode (spec 03c D2, §11.1, AC-01, AC-02)."""

import pytest

from moveeasy.domain.registration import RegistrationMode, registration_allowed


def test_closed_forbids_and_open_allows():  # AC-01
    assert registration_allowed(RegistrationMode.CLOSED) is False
    assert registration_allowed(RegistrationMode.OPEN) is True


def test_missing_mode_is_closed():  # D2 fail-closed
    assert RegistrationMode.parse(None) is RegistrationMode.CLOSED
    assert RegistrationMode.parse("") is RegistrationMode.CLOSED
    assert RegistrationMode.parse("   ") is RegistrationMode.CLOSED


@pytest.mark.parametrize("raw", ["open", "Open", " OPEN ", "open\n"])
def test_parse_is_case_and_space_insensitive(raw):  # §11.1
    assert RegistrationMode.parse(raw) is RegistrationMode.OPEN


@pytest.mark.parametrize("raw", ["oppen", "true", "1", "opened", "closed2"])
def test_invalid_mode_is_rejected_with_a_clear_message(raw):  # AC-02
    with pytest.raises(ValueError, match="REGISTRATION_MODE"):
        RegistrationMode.parse(raw)
