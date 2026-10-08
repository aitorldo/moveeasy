"""Planificador de mudanza (spec 09): `planners` y `checklist_items`.

Solo ADITIVA y compatible con la revisión 0006: dos tablas nuevas, ninguna columna ni
restricción nuevas en las existentes. Borrado en cascada desde la mudanza (y, por ella, desde el
usuario: RGPD, spec 09 D9). RLS activado y SIN políticas (spec 03, RN-15). El downgrade solo es
seguro tras retirar el código nuevo.

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

SCHEMA = "moveeasy"
TABLES = ("planners", "checklist_items")


def upgrade() -> None:
    op.create_table(
        "planners",
        sa.Column("move_id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("move_date", sa.Date(), nullable=False),
        sa.Column("moving_mode", sa.String(8), nullable=False),
        sa.Column("housing_origin", sa.String(8), nullable=False),
        sa.Column("elevator_origin", sa.String(8), nullable=False),
        sa.Column("elevator_destination", sa.String(8), nullable=False),
        sa.Column("change_municipality", sa.Boolean(), nullable=False),
        sa.Column("has_pets", sa.Boolean(), nullable=False),
        sa.Column("has_school_children", sa.Boolean(), nullable=False),
        sa.Column("needs_storage", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("catalog_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("move_id", "owner_id", name="planners_move_owner_key"),
        sa.ForeignKeyConstraint(
            ["move_id", "owner_id"],
            [f"{SCHEMA}.moves.id", f"{SCHEMA}.moves.owner_id"],
            ondelete="CASCADE",
            name="planners_move_owner_fkey",
        ),
        sa.CheckConstraint("version >= 1", name="planners_version_positive"),
        sa.CheckConstraint("catalog_version >= 1", name="planners_catalog_version_positive"),
        sa.CheckConstraint(
            "moving_mode IN ('company', 'self', 'mixed', 'unknown')", name="planners_moving_mode"
        ),
        sa.CheckConstraint(
            "housing_origin IN ('rented', 'owned', 'other', 'unknown')",
            name="planners_housing_origin",
        ),
        sa.CheckConstraint(
            "elevator_origin IN ('yes', 'no', 'unknown') "
            "AND elevator_destination IN ('yes', 'no', 'unknown')",
            name="planners_elevator_values",
        ),
        schema=SCHEMA,
    )
    op.create_index("ix_planners_owner_id", "planners", ["owner_id"], schema=SCHEMA)

    op.create_table(
        "checklist_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("move_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("template_id", sa.String(60), nullable=True),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("description", sa.String(400), nullable=False),
        sa.Column("phase", sa.String(8), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("priority", sa.String(8), nullable=False),
        sa.Column("category", sa.String(16), nullable=True),
        sa.Column("is_custom", sa.Boolean(), nullable=False),
        sa.Column("compressed", sa.Boolean(), nullable=False),
        sa.Column("due_date_overridden", sa.Boolean(), nullable=False),
        sa.Column("note", sa.String(280), nullable=False),
        sa.Column("guide_topic", sa.String(60), nullable=True),
        sa.Column("assistant_prompt", sa.String(200), nullable=True),
        sa.Column("app_link", sa.String(16), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["move_id", "owner_id"],
            [f"{SCHEMA}.planners.move_id", f"{SCHEMA}.planners.owner_id"],
            ondelete="CASCADE",
            name="checklist_items_planner_fkey",
        ),
        sa.UniqueConstraint("move_id", "template_id", name="checklist_items_move_template_key"),
        sa.CheckConstraint(
            "char_length(title) BETWEEN 1 AND 120", name="checklist_items_title_length"
        ),
        sa.CheckConstraint("char_length(note) <= 280", name="checklist_items_note_length"),
        sa.CheckConstraint(
            "phase IN ('2_months', '1_month', '1_week', 'd_day', 'after')",
            name="checklist_items_phase_values",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'done', 'skipped')", name="checklist_items_status_values"
        ),
        sa.CheckConstraint(
            "priority IN ('high', 'normal', 'low')", name="checklist_items_priority_values"
        ),
        sa.CheckConstraint(
            "is_custom = (template_id IS NULL)", name="checklist_items_custom_has_no_template"
        ),
        sa.CheckConstraint(
            "(status = 'done') = (completed_at IS NOT NULL)", name="checklist_items_completed_at"
        ),
        schema=SCHEMA,
    )
    op.create_index("ix_checklist_items_owner_id", "checklist_items", ["owner_id"], schema=SCHEMA)
    op.create_index(
        "ix_checklist_items_move_due", "checklist_items", ["move_id", "due_date"], schema=SCHEMA
    )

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
    op.drop_table("checklist_items", schema=SCHEMA)
    op.drop_table("planners", schema=SCHEMA)
