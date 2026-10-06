"""SqlUserRepository (spec 03 §7, RN-2, RN-14) contra Postgres real."""

import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import text

from moveeasy.application.errors import EmailAlreadyRegisteredError, UserNotFoundError
from moveeasy.domain.user import Email
from moveeasy.infrastructure.persistence.repositories import (
    SqlRefreshTokenRepository,
    SqlUsageQuotaRepository,
    SqlUserRepository,
)
from tests.integration.conftest import NOW
from tests.integration.persistence.test_refresh_token_repository import make_token

pytestmark = pytest.mark.anyio


@pytest.fixture
def users(session_factory):
    return SqlUserRepository(session_factory)


async def test_add_and_get_roundtrip(users, make_user):
    user = make_user("Ana@Example.com")
    await users.add(user)
    assert await users.get_by_id(user.id) == user
    assert await users.get_by_email(Email("ANA@example.com")) == user


async def test_get_unknown_returns_none(users):
    assert await users.get_by_id(uuid4()) is None
    assert await users.get_by_email(Email("nadie@example.com")) is None


async def test_register_duplicate_email_case_insensitive(users, make_user):
    await users.add(make_user("ana@example.com"))
    with pytest.raises(EmailAlreadyRegisteredError):
        await users.add(make_user("ANA@Example.com"))


async def test_register_concurrent_same_email_one_wins_others_conflict(users, make_user):
    results = await asyncio.gather(
        *(users.add(make_user("carrera@example.com")) for _ in range(8)),
        return_exceptions=True,
    )
    ok = [r for r in results if not isinstance(r, Exception)]
    conflicts = [r for r in results if isinstance(r, EmailAlreadyRegisteredError)]
    assert len(ok) == 1 and len(conflicts) == 7  # ningún error inesperado (p. ej. un 500)


async def test_delete_removes_user_and_cascades(session_factory, users, make_user):
    tokens = SqlRefreshTokenRepository(session_factory)
    quota = SqlUsageQuotaRepository(session_factory)
    user, other = make_user(), make_user()
    await users.add(user)
    await users.add(other)
    await tokens.add(make_token(user.id, "h-user"))
    await tokens.add(make_token(other.id, "h-other"))
    await quota.reserve_with_global_cap(user.id, "analysis", NOW.date(), 5, None)

    assert await users.delete(user.id) is True

    assert await users.get_by_id(user.id) is None
    assert await tokens.get_by_hash("h-user") is None
    assert await quota.used(user.id, "analysis", NOW.date()) == 0
    assert await tokens.get_by_hash("h-other") is not None  # el de otro usuario intacto
    assert await users.get_by_id(other.id) is not None


async def test_delete_unknown_returns_false(users):
    assert await users.delete(uuid4()) is False


# --- Override de cuota por user_id (spec 03b, RN-1, RN-8, RN-10) ---


async def test_quota_override_defaults_to_none_and_can_be_set_changed_and_cleared(
    session_factory, make_user
):
    repo = SqlUserRepository(session_factory)
    user = make_user()
    await repo.add(user)
    assert await repo.get_quota_override(user.id) is None
    assert await repo.set_quota_override(user.id, 50) is None  # valor anterior
    assert await repo.get_quota_override(user.id) == 50
    assert await repo.set_quota_override(user.id, 0) == 50  # 0 = bloqueado individualmente
    assert await repo.get_quota_override(user.id) == 0
    assert await repo.set_quota_override(user.id, None) == 0  # --clear
    assert await repo.get_quota_override(user.id) is None


async def test_quota_override_of_missing_user_raises_user_not_found(session_factory):
    repo = SqlUserRepository(session_factory)
    with pytest.raises(UserNotFoundError):
        await repo.set_quota_override(uuid4(), 5)
    assert await repo.get_quota_override(uuid4()) is None


async def test_quota_override_is_removed_with_the_account(session_factory, make_user, engine):
    """RN-10: el override vive en la fila del usuario, así que se va con ella."""
    repo = SqlUserRepository(session_factory)
    user = make_user()
    await repo.add(user)
    await repo.set_quota_override(user.id, 9)
    assert await repo.delete(user.id) is True
    async with engine.connect() as conn:
        left = (
            await conn.execute(
                text("SELECT count(*) FROM moveeasy.users WHERE id = :i"), {"i": user.id}
            )
        ).scalar_one()
    assert left == 0
    assert await repo.get_quota_override(user.id) is None


async def test_concurrent_override_changes_each_see_a_consistent_previous_value(
    session_factory, make_user
):
    """Caso límite: dos set-quota simultáneos, gana el último y ambos devuelven un anterior
    coherente (FOR UPDATE): la cadena de valores anteriores nunca repite el mismo par."""
    repo = SqlUserRepository(session_factory)
    user = make_user()
    await repo.add(user)
    previous = await asyncio.gather(*(repo.set_quota_override(user.id, n) for n in (1, 2, 3)))
    final = await repo.get_quota_override(user.id)
    assert final in (1, 2, 3)
    # cada valor aparece exactamente una vez como "anterior" salvo el final (y el None inicial)
    assert sorted(p for p in previous if p is not None) == sorted({1, 2, 3} - {final})
    assert previous.count(None) == 1


async def test_the_assistant_override_is_stored_apart_from_the_analysis_one(
    session_factory, make_user
):
    """Spec 07a RN-18: `assistant_quota_override` es independiente; NULL = por defecto; 0 = off."""
    repo = SqlUserRepository(session_factory)
    user = make_user()
    await repo.add(user)
    assert await repo.get_quota_override(user.id, "assistant") is None
    assert await repo.set_quota_override(user.id, 7) is None  # análisis
    assert await repo.set_quota_override(user.id, 0, "assistant") is None
    assert await repo.get_quota_override(user.id) == 7
    assert await repo.get_quota_override(user.id, "assistant") == 0
    assert await repo.set_quota_override(user.id, None, "assistant") == 0
    assert await repo.get_quota_override(user.id) == 7  # el de análisis no se toca
    assert await repo.get_quota_override(user.id, "assistant") is None


async def test_an_unknown_quota_kind_is_rejected_and_a_missing_user_raises(session_factory):
    repo = SqlUserRepository(session_factory)
    with pytest.raises(ValueError, match="tipo de cuota"):
        await repo.get_quota_override(uuid4(), "otro")
    with pytest.raises(UserNotFoundError):
        await repo.set_quota_override(uuid4(), 5, "assistant")
