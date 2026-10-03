import asyncio

from alembic import context
from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.pool import NullPool

from moveeasy.infrastructure.persistence.engine import create_engine
from moveeasy.infrastructure.persistence.models import SCHEMA, Base

target_metadata = Base.metadata


def _run(connection: Connection) -> None:
    # El esquema (y con él la tabla de versiones) debe existir antes de que Alembic la cree.
    connection.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{SCHEMA}"'))
    connection.commit()
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        version_table_schema=SCHEMA,
        include_schemas=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def _run_async(database_url: str) -> None:
    engine = create_engine(database_url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(_run)
    finally:
        await engine.dispose()


url = context.config.attributes["database_url"]
asyncio.run(_run_async(url))
