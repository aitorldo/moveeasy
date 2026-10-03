"""SecurityLog en el Job de administración (spec 03b, RN-9): sin clave y sin emails en claro."""

import logging
from uuid import UUID

import pytest

from moveeasy.interfaces.api.security_log import MissingHashKeyError, SecurityLog

USER = UUID(int=7)


def lines(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "moveeasy.security"]


def test_quota_override_changed_logs_user_id_previous_and_new(caplog):
    caplog.set_level(logging.INFO)
    SecurityLog().quota_override_changed(USER, None, 5)
    SecurityLog().quota_override_changed(USER, 5, 0)
    SecurityLog().quota_override_changed(USER, 0, None)
    first, second, third = lines(caplog)
    assert "event=quota_override_changed" in first
    assert f"user_id={USER}" in first and "previous=none" in first and "new=5" in first
    assert "previous=5" in second and "new=0" in second
    assert "previous=0" in third and "new=none" in third
    assert "@" not in "".join(lines(caplog))


def test_the_hash_key_is_optional_but_email_hash_fails_without_it():
    """El Job de administración no recibe JWT_SECRET: puede registrar el evento, pero nunca
    derivar un hash de email con una clave inventada."""
    log = SecurityLog()  # sin clave
    with pytest.raises(MissingHashKeyError):
        log.email_hash("ana@example.com")
    with pytest.raises(MissingHashKeyError):
        log.login_failed("ana@example.com", "203.0.113.9")
    assert (
        len(SecurityLog("clave").email_hash("ana@example.com")) == 16
    )  # con clave, igual que antes


def test_repr_never_shows_the_key():
    assert (
        "clave" not in repr(SecurityLog("clave-secreta")) and repr(SecurityLog()) == "SecurityLog()"
    )
