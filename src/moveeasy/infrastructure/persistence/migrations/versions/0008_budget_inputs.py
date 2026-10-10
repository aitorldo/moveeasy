"""Presupuesto orientativo de mudanza (spec 11): `budget_inputs`.

Solo ADITIVA y compatible con la revisión 0007: una tabla nueva, ninguna columna ni restricción
nuevas en las existentes. Una fila por mudanza (clave primaria = move_id) con las ENTRADAS del
presupuesto; el resultado no se guarda (D3). Borrado en cascada desde la mudanza (y, por ella,
desde el usuario: RGPD, spec 11 §12). RLS activado y SIN políticas (spec 03, RN-15). El downgrade
solo es seguro tras retirar el código nuevo.

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

SCHEMA = "moveeasy"
TABLE = "budget_inputs"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("move_id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("origin_municipality", sa.String(5), nullable=False),
        sa.Column("destination_municipality", sa.String(5), nullable=False),
        sa.Column("origin_floor", sa.Integer(), nullable=False),
        sa.Column("destination_floor", sa.Integer(), nullable=False),
        sa.Column("origin_elevator", sa.String(8), nullable=False),
        sa.Column("destination_elevator", sa.String(8), nullable=False),
        sa.Column("distance_km_override", sa.Integer(), nullable=True),
        sa.Column("needs_disassembly_assembly", sa.Boolean(), nullable=False),
        sa.Column("diy_helpers", sa.Integer(), nullable=False),
        sa.Column("diy_helpers_paid", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["move_id", "owner_id"],
            [f"{SCHEMA}.moves.id", f"{SCHEMA}.moves.owner_id"],
            ondelete="CASCADE",
            name="budget_inputs_move_owner_fkey",
        ),
        sa.CheckConstraint(
            "origin_municipality ~ '^[0-9]{5}$' AND destination_municipality ~ '^[0-9]{5}$'",
            name="budget_inputs_ine_codes",
        ),
        sa.CheckConstraint(
            "origin_floor BETWEEN 0 AND 30 AND destination_floor BETWEEN 0 AND 30",
            name="budget_inputs_floors",
        ),
        sa.CheckConstraint(
            "origin_elevator IN ('yes', 'no', 'unknown') "
            "AND destination_elevator IN ('yes', 'no', 'unknown')",
            name="budget_inputs_elevator_values",
        ),
        sa.CheckConstraint(
            "distance_km_override IS NULL OR distance_km_override BETWEEN 1 AND 3000",
            name="budget_inputs_distance",
        ),
        sa.CheckConstraint("diy_helpers BETWEEN 0 AND 6", name="budget_inputs_helpers"),
        schema=SCHEMA,
    )
    op.create_index("ix_budget_inputs_owner_id", TABLE, ["owner_id"], schema=SCHEMA)

    # RN-15 (spec 03): RLS activado y SIN políticas; los roles anon/authenticated de Supabase, si
    # existen, no pueden ver la tabla nueva.
    op.execute(f'ALTER TABLE "{SCHEMA}"."{TABLE}" ENABLE ROW LEVEL SECURITY')
    # Solo constantes del módulo (esquema y tabla fijos), nunca entrada de usuario
    op.execute(
        f"""
        DO $$
        DECLARE r text;
        BEGIN
            FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
                    EXECUTE format('REVOKE ALL ON "{SCHEMA}"."{TABLE}" FROM %I', r);
                END IF;
            END LOOP;
        END $$;
        """  # noqa: S608
    )


def downgrade() -> None:
    op.drop_table(TABLE, schema=SCHEMA)
