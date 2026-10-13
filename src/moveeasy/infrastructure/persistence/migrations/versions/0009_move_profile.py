"""Datos compartidos de la mudanza (spec 13): columnas opcionales en `moves`.

Solo ADITIVA y compatible con la revisión 0008: ocho columnas NULLABLE nuevas en `moves`, sin tabla
nueva, sin relleno de datos y sin tocar las columnas antiguas de `budget_inputs` ni `planners`
(siguen como respaldo de lectura, D7). La fecha sigue en `moves.move_date`. El borrado en cascada,
la clave compuesta (id, owner_id) y la RLS de `moves` no cambian. El downgrade solo es seguro tras
retirar el código nuevo.

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

SCHEMA = "moveeasy"
TABLE = "moves"
COLUMNS = (
    ("origin_municipality", sa.String(5)),
    ("origin_floor", sa.Integer()),
    ("origin_elevator", sa.String(8)),
    ("destination_municipality", sa.String(5)),
    ("destination_floor", sa.Integer()),
    ("destination_elevator", sa.String(8)),
    ("chosen_scenario", sa.String(20)),
    ("moving_mode", sa.String(8)),
)
CHECKS = {
    "moves_ine_codes": (
        "(origin_municipality IS NULL OR origin_municipality ~ '^[0-9]{5}$') "
        "AND (destination_municipality IS NULL OR destination_municipality ~ '^[0-9]{5}$')"
    ),
    "moves_floors": (
        "(origin_floor IS NULL OR origin_floor BETWEEN 0 AND 30) "
        "AND (destination_floor IS NULL OR destination_floor BETWEEN 0 AND 30)"
    ),
    "moves_elevator_values": (
        "(origin_elevator IS NULL OR origin_elevator IN ('yes', 'no', 'unknown')) "
        "AND (destination_elevator IS NULL "
        "OR destination_elevator IN ('yes', 'no', 'unknown'))"
    ),
    "moves_chosen_scenario": (
        "chosen_scenario IS NULL OR chosen_scenario IN ('company_full', 'company_transport', 'diy')"
    ),
    "moves_moving_mode": "moving_mode IS NULL OR moving_mode IN ('company', 'self')",
}


def upgrade() -> None:
    for name, type_ in COLUMNS:
        op.add_column(TABLE, sa.Column(name, type_, nullable=True), schema=SCHEMA)
    for name, condition in CHECKS.items():
        op.create_check_constraint(name, TABLE, condition, schema=SCHEMA)


def downgrade() -> None:
    for name in CHECKS:
        op.drop_constraint(name, TABLE, schema=SCHEMA, type_="check")
    for name, _ in COLUMNS:
        op.drop_column(TABLE, name, schema=SCHEMA)
