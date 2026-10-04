"""Migración 0003 (spec 06 §5): tablas nuevas, aditiva, con RLS sin políticas y en cascada."""

import asyncio
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from moveeasy.infrastructure.persistence.migrate import MIGRATIONS_DIR, upgrade_to_head

pytestmark = pytest.mark.anyio

NEW_TABLES = {"moves", "rooms", "room_items"}


def _config(database_url: str) -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.attributes["database_url"] = database_url
    return config


async def _user(conn, email=None) -> str:
    user_id = str(uuid4())
    await conn.execute(
        text(
            "INSERT INTO moveeasy.users (id, email, password_hash, is_active, created_at, "
            "updated_at) VALUES (:id, :email, 'x', true, now(), now())"
        ),
        {"id": user_id, "email": email or f"{user_id}@example.com"},
    )
    return user_id


async def _move(conn, owner: str) -> str:
    move_id = str(uuid4())
    await conn.execute(
        text(
            "INSERT INTO moveeasy.moves (id, owner_id, name, created_at, updated_at) "
            "VALUES (:id, :o, 'M', now(), now())"
        ),
        {"id": move_id, "o": owner},
    )
    return move_id


async def _room(conn, owner: str, move: str) -> str:
    room_id = str(uuid4())
    await conn.execute(
        text(
            "INSERT INTO moveeasy.rooms (id, move_id, owner_id, name, room_type, position, "
            "created_at, updated_at) VALUES (:id, :m, :o, 'R', 'salon', 0, now(), now())"
        ),
        {"id": room_id, "m": move, "o": owner},
    )
    return room_id


ITEM_SQL = (
    "INSERT INTO moveeasy.room_items (id, room_id, owner_id, name, category, quantity, "
    "approximate, unit_volume_m3, volume_source, fragile, boxable, source, status, notes, "
    "user_edited, created_at, updated_at) VALUES (gen_random_uuid(), :r, :o, 'I', 'mueble', "
    ":q, false, :v, 'user', false, false, 'manual', :s, '', false, now(), now())"
)


async def _item(conn, owner: str, room: str, quantity=1, volume="0.2", status="confirmed"):
    await conn.execute(
        text(ITEM_SQL), {"r": room, "o": owner, "q": quantity, "v": volume, "s": status}
    )


async def test_tables_live_in_own_schema_with_rls_and_no_policies(engine):
    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT c.relname, c.relrowsecurity FROM pg_class c "
                    "JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'moveeasy' AND c.relkind = 'r'"
                )
            )
        ).all()
        policies = (
            await conn.execute(text("SELECT count(*) FROM pg_policies WHERE schemaname='moveeasy'"))
        ).scalar_one()
        in_public = (
            await conn.execute(
                text(
                    "SELECT count(*) FROM pg_tables "
                    "WHERE schemaname='public' AND tablename = ANY(:t)"
                ),
                {"t": list(NEW_TABLES)},
            )
        ).scalar_one()
    by_name = dict(rows)
    assert NEW_TABLES <= set(by_name)
    assert all(by_name[t] for t in NEW_TABLES)  # RLS activo en las tres
    assert policies == 0 and in_public == 0


async def test_0003_is_additive_the_previous_revision_code_keeps_working(engine):
    """Código de la revisión 0002: no conoce las tablas nuevas y sigue funcionando igual."""
    async with engine.begin() as conn:
        await _user(conn, "viejo@example.com")
        count = (
            await conn.execute(text("SELECT count(*) FROM moveeasy.usage_counters"))
        ).scalar_one()
    assert count == 0


async def test_downgrade_to_0002_drops_only_the_new_tables_and_upgrade_restores_them(
    engine, database_url
):
    async with engine.begin() as conn:
        user = await _user(conn, "queda@example.com")
    # Alembic arranca su propio bucle de eventos: se ejecuta en otro hilo
    await asyncio.to_thread(command.downgrade, _config(database_url), "0002")
    try:
        async with engine.connect() as conn:
            tables = {
                r[0]
                for r in await conn.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname='moveeasy'")
                )
            }
            survivor = (
                await conn.execute(
                    text("SELECT count(*) FROM moveeasy.users WHERE id = :i"), {"i": user}
                )
            ).scalar_one()
        assert not (NEW_TABLES & tables) and {"users", "refresh_tokens"} <= tables
        assert survivor == 1  # los datos anteriores no se tocan
    finally:
        await asyncio.to_thread(upgrade_to_head, database_url)
    async with engine.connect() as conn:
        restored = (
            await conn.execute(
                text(
                    "SELECT count(*) FROM pg_tables "
                    "WHERE schemaname='moveeasy' AND tablename = ANY(:t)"
                ),
                {"t": list(NEW_TABLES)},
            )
        ).scalar_one()
    assert restored == 3


# --- Integridad: claves compuestas (id, owner_id) -----------------------------------------------


async def test_a_room_cannot_hang_from_another_users_move_even_with_raw_sql(engine):
    async with engine.begin() as conn:
        alice, bob = await _user(conn), await _user(conn)
        move = await _move(conn, alice)
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await _room(conn, bob, move)  # owner de Bob, mudanza de Alice


async def test_an_item_cannot_hang_from_another_users_room_even_with_raw_sql(engine):
    async with engine.begin() as conn:
        alice, bob = await _user(conn), await _user(conn)
        room = await _room(conn, alice, await _move(conn, alice))
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await _item(conn, bob, room)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"quantity": 0},
        {"quantity": 1001},
        {"volume": "0"},
        {"volume": "-1"},
        {"volume": None, "status": "confirmed"},  # confirmado sin volumen
    ],
)
async def test_check_constraints_reject_invalid_items(engine, kwargs):
    async with engine.begin() as conn:
        owner = await _user(conn)
        room = await _room(conn, owner, await _move(conn, owner))
    params = {"quantity": 1, "volume": "0.2", "status": "confirmed"} | kwargs
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await _item(conn, owner, room, params["quantity"], params["volume"], params["status"])


async def test_needs_review_may_have_no_volume(engine):
    async with engine.begin() as conn:
        owner = await _user(conn)
        room = await _room(conn, owner, await _move(conn, owner))
        await _item(conn, owner, room, volume=None, status="needs_review")


# --- Borrado en cascada (RN-14) -----------------------------------------------------------------


_COUNT_SQL = {
    "moves": "SELECT count(*) FROM moveeasy.moves",
    "rooms": "SELECT count(*) FROM moveeasy.rooms",
    "room_items": "SELECT count(*) FROM moveeasy.room_items",
}


async def _counts(conn) -> tuple[int, int, int]:
    return tuple(  # type: ignore[return-value]
        [(await conn.execute(text(sql))).scalar_one() for sql in _COUNT_SQL.values()]
    )


async def _tree(conn):
    owner = await _user(conn)
    move = await _move(conn, owner)
    room = await _room(conn, owner, move)
    await _item(conn, owner, room)
    return owner, move, room


async def test_deleting_the_user_deletes_the_whole_inventory(engine):
    async with engine.begin() as conn:
        owner, _, _ = await _tree(conn)
        other, _, _ = await _tree(conn)
        await conn.execute(text("DELETE FROM moveeasy.users WHERE id = :i"), {"i": owner})
        assert await _counts(conn) == (1, 1, 1)  # solo queda el árbol del otro usuario


async def test_deleting_a_move_deletes_its_rooms_and_items(engine):
    async with engine.begin() as conn:
        _, move, _ = await _tree(conn)
        await conn.execute(text("DELETE FROM moveeasy.moves WHERE id = :i"), {"i": move})
        assert await _counts(conn) == (0, 0, 0)


async def test_deleting_a_room_deletes_its_items_only(engine):
    async with engine.begin() as conn:
        _, _, room = await _tree(conn)
        await conn.execute(text("DELETE FROM moveeasy.rooms WHERE id = :i"), {"i": room})
        assert await _counts(conn) == (1, 0, 0)
