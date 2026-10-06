"""Cuota propia del asistente de chat (spec 07a RN-18): `users.assistant_quota_override`.

Expand-only y compatible con la revisión 0004: una columna nula (el código anterior no la conoce).
Independiente de `analysis_quota_override`. NULL = cuota por defecto; 0 = chat desactivado para el
usuario (`ASSISTANT_NOT_ENABLED`). Privilegio por `user_id`, nunca por email (spec 03b, RN-8).

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

SCHEMA = "moveeasy"


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("assistant_quota_override", sa.Integer(), nullable=True),
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "users_assistant_quota_override_non_negative",
        "users",
        "assistant_quota_override >= 0",
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_constraint(
        "users_assistant_quota_override_non_negative", "users", schema=SCHEMA, type_="check"
    )
    op.drop_column("users", "assistant_quota_override", schema=SCHEMA)
