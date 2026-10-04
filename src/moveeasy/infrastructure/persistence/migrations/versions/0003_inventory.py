"""Inventario por habitación (spec 06 §5): mudanzas, habitaciones y objetos.

Solo ADITIVA y compatible con la revisión 0002: tres tablas nuevas y ninguna columna ni
restricción nuevas en las existentes (el código anterior ni las ve). Todas en el esquema
`moveeasy`, con RLS activado y SIN políticas (spec 03, RN-15) y borrado en cascada desde el
usuario (RN-14). El downgrade solo es seguro tras retirar el código nuevo.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

SCHEMA = "moveeasy"
TABLES = ("moves", "rooms", "room_items")


def upgrade() -> None:
    op.create_table(
        "moves",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "owner_id",
            sa.Uuid(),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("move_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("id", "owner_id", name="moves_id_owner_id_key"),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 80", name="moves_name_length"),
        schema=SCHEMA,
    )
    op.create_index("ix_moves_owner_id", "moves", ["owner_id"], schema=SCHEMA)

    op.create_table(
        "rooms",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("move_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("room_type", sa.String(16), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("id", "owner_id", name="rooms_id_owner_id_key"),
        sa.ForeignKeyConstraint(
            ["move_id", "owner_id"],
            [f"{SCHEMA}.moves.id", f"{SCHEMA}.moves.owner_id"],
            ondelete="CASCADE",
            name="rooms_move_owner_fkey",
        ),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 80", name="rooms_name_length"),
        sa.CheckConstraint("position >= 0", name="rooms_position_non_negative"),
        schema=SCHEMA,
    )
    op.create_index("ix_rooms_owner_id", "rooms", ["owner_id"], schema=SCHEMA)
    op.create_index("ix_rooms_move_id", "rooms", ["move_id"], schema=SCHEMA)

    op.create_table(
        "room_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("catalog_key", sa.String(50), nullable=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("approximate", sa.Boolean(), nullable=False),
        sa.Column("unit_volume_m3", sa.Numeric(10, 6), nullable=True),
        sa.Column("volume_source", sa.String(16), nullable=False),
        sa.Column("width_cm", sa.Numeric(6, 1), nullable=True),
        sa.Column("depth_cm", sa.Numeric(6, 1), nullable=True),
        sa.Column("height_cm", sa.Numeric(6, 1), nullable=True),
        sa.Column("fragile", sa.Boolean(), nullable=False),
        sa.Column("boxable", sa.Boolean(), nullable=False),
        sa.Column("source", sa.String(8), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("notes", sa.String(200), nullable=False),
        sa.Column("catalog_snapshot_version", sa.String(20), nullable=True),
        sa.Column("user_edited", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["room_id", "owner_id"],
            [f"{SCHEMA}.rooms.id", f"{SCHEMA}.rooms.owner_id"],
            ondelete="CASCADE",
            name="room_items_room_owner_fkey",
        ),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 80", name="room_items_name_length"),
        sa.CheckConstraint("char_length(notes) <= 200", name="room_items_notes_length"),
        sa.CheckConstraint("quantity BETWEEN 1 AND 1000", name="room_items_quantity_range"),
        sa.CheckConstraint(
            "unit_volume_m3 IS NULL OR unit_volume_m3 > 0", name="room_items_volume_positive"
        ),
        sa.CheckConstraint(
            "volume_source IN ('catalog', 'model_estimate', 'user')",
            name="room_items_volume_source_values",
        ),
        sa.CheckConstraint("source IN ('ai', 'manual')", name="room_items_source_values"),
        sa.CheckConstraint(
            "status IN ('confirmed', 'needs_review')", name="room_items_status_values"
        ),
        sa.CheckConstraint(
            "status <> 'confirmed' OR unit_volume_m3 IS NOT NULL",
            name="room_items_confirmed_has_volume",
        ),
        schema=SCHEMA,
    )
    op.create_index("ix_room_items_owner_id", "room_items", ["owner_id"], schema=SCHEMA)
    op.create_index("ix_room_items_room_id", "room_items", ["room_id"], schema=SCHEMA)

    # RN-15 (spec 03): RLS activado y SIN políticas; los roles anon/authenticated de Supabase, si
    # existen, no pueden ver las tablas nuevas.
    for table in TABLES:
        op.execute(f'ALTER TABLE "{SCHEMA}"."{table}" ENABLE ROW LEVEL SECURITY')
        # Solo constantes del módulo (esquema y tablas fijas), nunca entrada de usuario
        op.execute(
            f"""
            DO $$
            DECLARE r text;
            BEGIN
                FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
                    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
                        EXECUTE format('REVOKE ALL ON "{SCHEMA}"."{table}" FROM %I', r);
                    END IF;
                END LOOP;
            END $$;
            """  # noqa: S608
        )


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table, schema=SCHEMA)
