from typing import Any
from uuid import uuid4

from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.ext.asyncio import create_async_engine as _create_async_engine


def to_async_url(database_url: str) -> URL:
    """`postgresql://...` -> `postgresql+asyncpg://...`.

    asyncpg no entiende `sslmode` (Supabase exige TLS con `?sslmode=require`): se traduce a `ssl`.
    """
    url = make_url(database_url).set(drivername="postgresql+asyncpg")
    query = dict(url.query)
    sslmode = query.pop("sslmode", None)
    if sslmode is not None and "ssl" not in query:
        query["ssl"] = sslmode
    return url.set(query=query)


def create_engine(database_url: str, **kwargs: Any) -> AsyncEngine:
    """Motor async. Sin caché de sentencias preparadas (compatible con el pooler de Supabase en
    modo transacción, que reparte las sentencias entre conexiones)."""
    return _create_async_engine(
        to_async_url(database_url),
        connect_args={
            "statement_cache_size": 0,
            "prepared_statement_cache_size": 0,
            "prepared_statement_name_func": lambda: f"__asyncpg_{uuid4()}__",
        },
        pool_pre_ping=True,
        **kwargs,
    )
