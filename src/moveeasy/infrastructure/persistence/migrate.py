"""Ejecuta las migraciones Alembic: `python -m moveeasy.infrastructure.persistence.migrate`.

Se usa la conexión DIRECTA (`MIGRATION_DATABASE_URL`, o `DATABASE_URL` si falta), nunca el pooler
de Supabase en modo transacción (spec 03 §7).
"""

import logging
import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

from moveeasy.infrastructure.config import ConfigurationError, get_migration_settings
from moveeasy.infrastructure.persistence.db_errors import describe_failure

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
logger = logging.getLogger("moveeasy.migrate")


def upgrade_to_head(database_url: str) -> None:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.attributes["database_url"] = database_url  # no pasa por .ini: la URL lleva secretos
    command.upgrade(config, "head")


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    try:
        url = get_migration_settings().url.get_secret_value()
    except ConfigurationError as exc:  # el mensaje nombra variables, nunca valores
        print(f"migration_failed reason=CONFIG detail={exc}", file=sys.stderr)
        raise SystemExit(1) from None
    try:
        upgrade_to_head(url)
    except Exception as exc:
        if os.environ.get("MIGRATION_VERBOSE") == "1":
            raise  # depuración explícita: el traceback puede incluir host y nombres
        category, hint = describe_failure(exc)
        # Una línea, sin traceback ni mensaje del servidor: solo la categoría y el tipo de error
        print(
            f"migration_failed reason={category} error={type(exc).__name__} hint={hint}",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
    logger.info("migrations_applied")


if __name__ == "__main__":
    main()
