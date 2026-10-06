"""SetQuotaOverride (spec 03b, RN-8, RN-9, CA-7) con fakes."""

import pytest

from moveeasy.application.errors import InvalidQuotaOverrideError, UserNotFoundError
from moveeasy.application.ports import QuotaAuditLog
from moveeasy.application.register_user import RegisterUser
from moveeasy.application.set_quota_override import SetQuotaOverride
from moveeasy.domain.exceptions import InvalidEmailError
from tests.unit.application.auth_fakes import (
    FakePasswordHasher,
    FixedClock,
    InMemoryUserRepository,
    SequentialIds,
)

pytestmark = pytest.mark.anyio
EMAIL = "ana@example.com"


@pytest.fixture
def anyio_backend():
    return "asyncio"


class RecordingAudit(QuotaAuditLog):
    def __init__(self) -> None:
        self.events: list[tuple] = []

    def quota_override_changed(self, user_id, previous, new, kind="analysis") -> None:
        self.events.append(
            (user_id, previous, new) if kind == "analysis" else (user_id, previous, new, kind)
        )


@pytest.fixture
async def parts():
    users = InMemoryUserRepository()
    user = await RegisterUser(users, FakePasswordHasher(), FixedClock(), SequentialIds()).execute(
        EMAIL, "contraseña-larga-123"
    )
    audit = RecordingAudit()
    return SetQuotaOverride(users, audit), users, audit, user


async def test_set_change_and_clear_resolve_the_email_to_user_id_and_audit_each_change(parts):
    use_case, users, audit, user = parts
    first = await use_case.execute(EMAIL, 50)
    second = await use_case.execute("  ANA@Example.com ", 0)  # el email se normaliza
    third = await use_case.execute(EMAIL, None)  # --clear
    assert (first.user_id, first.previous, first.new) == (user.id, None, 50)
    assert (second.previous, second.new) == (50, 0)
    assert (third.previous, third.new) == (0, None)
    assert users.overrides[user.id] is None
    assert audit.events == [(user.id, None, 50), (user.id, 50, 0), (user.id, 0, None)]


async def test_it_is_idempotent_the_same_value_leaves_the_same_state(parts):
    use_case, users, audit, user = parts
    await use_case.execute(EMAIL, 7)
    again = await use_case.execute(EMAIL, 7)
    assert users.overrides[user.id] == 7 and (again.previous, again.new) == (7, 7)
    assert len(audit.events) == 2  # cada ejecución que escribe queda auditada


@pytest.mark.parametrize("limit", [-1, 1001, 10**9])
async def test_out_of_range_values_are_rejected_without_changes_or_events(parts, limit):
    use_case, users, audit, user = parts
    with pytest.raises(InvalidQuotaOverrideError):
        await use_case.execute(EMAIL, limit)
    assert users.overrides == {} and audit.events == []


@pytest.mark.parametrize("limit", [0, 1000])
async def test_range_bounds_are_inclusive(parts, limit):
    use_case, users, _, user = parts
    await use_case.execute(EMAIL, limit)
    assert users.overrides[user.id] == limit


async def test_unknown_email_fails_without_changes_or_events(parts):
    use_case, users, audit, _ = parts
    with pytest.raises(UserNotFoundError):
        await use_case.execute("nadie@example.com", 5)
    assert users.overrides == {} and audit.events == []


async def test_invalid_email_fails_before_touching_anything(parts):
    use_case, users, audit, _ = parts
    with pytest.raises(InvalidEmailError):
        await use_case.execute("no-es-un-email", 5)
    assert users.overrides == {} and audit.events == []


async def test_the_assistant_override_is_independent_from_the_analysis_one(parts):
    """Spec 07a RN-18: columna propia; 0 = chat desactivado sin tocar el análisis."""
    use_case, users, audit, user = parts
    await use_case.execute(EMAIL, 50)  # análisis
    change = await use_case.execute(EMAIL, 0, kind="assistant")
    assert (change.previous, change.new, change.kind) == (None, 0, "assistant")
    assert users.overrides[user.id] == 50 and users.assistant_overrides[user.id] == 0
    cleared = await use_case.execute(EMAIL, None, kind="assistant")
    assert (cleared.previous, cleared.new) == (0, None)
    assert users.overrides[user.id] == 50  # el de análisis no se toca
    assert audit.events[-2:] == [(user.id, None, 0, "assistant"), (user.id, 0, None, "assistant")]
