"""Controles de coste (spec 03b §5): override de cuota por usuario y contador global diario.

Expand-only y compatible con la revisión 0001: una columna nula (el código anterior no la conoce
y sigue funcionando) y una tabla nueva. El downgrade solo es seguro tras retirar el código nuevo.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

SCHEMA = "moveeasy"


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("analysis_quota_override", sa.Integer(), nullable=True),
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "users_analysis_quota_override_non_negative",
        "users",
        "analysis_quota_override >= 0",
        schema=SCHEMA,
    )
    op.create_table(
        "global_usage_counters",
        sa.Column("usage_date", sa.Date(), primary_key=True),
        sa.Column("kind", sa.String(32), primary_key=True),
        sa.Column("count", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("count >= 0", name="global_usage_counters_count_non_negative"),
        schema=SCHEMA,
    )
    # RN-15 (spec 03): RLS activado y SIN políticas; los roles anon/authenticated de Supabase, si
    # existen, no pueden ver la tabla nueva.
    op.execute(f'ALTER TABLE "{SCHEMA}"."global_usage_counters" ENABLE ROW LEVEL SECURITY')
    op.execute(
        """
        DO $$
        DECLARE r text;
        BEGIN
            FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
                    EXECUTE format(
                        'REVOKE ALL ON "moveeasy"."global_usage_counters" FROM %I', r
                    );
                END IF;
            END LOOP;
        END $$;
        """
    )


def downgrade() -> None:
    op.drop_table("global_usage_counters", schema=SCHEMA)
    op.drop_constraint(
        "users_analysis_quota_override_non_negative", "users", schema=SCHEMA, type_="check"
    )
    op.drop_column("users", "analysis_quota_override", schema=SCHEMA)
