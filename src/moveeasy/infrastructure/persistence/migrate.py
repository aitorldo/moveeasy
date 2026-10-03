"""Ejecuta las migraciones Alembic: `python -m moveeasy.infrastructure.persistence.migrate`.

Se usa la conexión DIRECTA (`MIGRATION_DATABASE_URL`, o `DATABASE_URL` si falta), nunca el pooler
de Supabase en modo transacción (spec 03 §7).
"""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config

from moveeasy.infrastructure.config import get_settings

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
logger = logging.getLogger("moveeasy.migrate")


def upgrade_to_head(database_url: str) -> None:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.attributes["database_url"] = database_url  # no pasa por .ini: la URL lleva secretos
    command.upgrade(config, "head")


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    url = settings.migration_database_url or settings.database_url
    if url is None:
        raise SystemExit("Configuración inválida: DATABASE_URL: falta (obligatoria)")
    upgrade_to_head(url.get_secret_value())
    logger.info("migrations_applied")


if __name__ == "__main__":
    main()
