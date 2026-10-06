"""Comprobación de la BD, SOLO LECTURA (spec 05a RN-9, CA-6):
`python -m moveeasy.infrastructure.persistence.check`.

Informa de la conexión (con TLS), la versión del servidor, la extensión `vector`, la revisión
Alembic frente al *head*, las tablas sin RLS en `moveeasy` y `public` y si `moveeasy` está entre los
esquemas expuestos por la API de Supabase. No escribe nada. Sale con 1 si no conecta, si hay
tablas sin RLS en `moveeasy` o si `moveeasy` está expuesto. Nunca imprime la URL ni la contraseña.
"""

import asyncio
import sys
from dataclasses import dataclass, field
from pathlib import Path

import asyncpg
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.engine import make_url

from moveeasy.infrastructure.config import ConfigurationError, get_migration_settings
from moveeasy.infrastructure.persistence.db_errors import describe_failure
from moveeasy.infrastructure.persistence.models import SCHEMA

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def head_revision() -> str:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    head = ScriptDirectory.from_config(config).get_current_head()
    if head is None:  # pragma: no cover - el repo siempre tiene migraciones
        raise RuntimeError("sin revisiones de Alembic")
    return head


@dataclass
class Report:
    server_version: str = ""
    tls: bool = False
    vector_schema: str | None = None
    vector_version: str | None = None
    revision: str | None = None
    head: str = ""
    no_rls_app: list[str] = field(default_factory=list)
    no_rls_public: list[str] = field(default_factory=list)
    exposed: str = ""  # "no" | "yes" | "unknown" | "n/a"
    knowledge_documents: int | None = None  # None: la tabla aún no existe (sin migrar)
    knowledge_chunks: int = 0
    knowledge_models: list[str] = field(default_factory=list)  # «modelo/dimensión» distintos
    problems: list[str] = field(default_factory=list)


async def collect(conn: asyncpg.Connection) -> Report:
    report = Report(head=head_revision())
    report.server_version = await conn.fetchval("SHOW server_version")
    # TLS del lado del cliente (el que protege esta conexión). `pg_stat_ssl` NO sirve con un pooler:
    # describe el tramo pooler→BD, que puede ir sin TLS aunque el nuestro vaya cifrado.
    transport = getattr(conn, "_transport", None)
    report.tls = transport is not None and transport.get_extra_info("ssl_object") is not None
    ext = await conn.fetchrow(
        "SELECT n.nspname, e.extversion FROM pg_extension e "
        "JOIN pg_namespace n ON n.oid = e.extnamespace WHERE e.extname = 'vector'"
    )
    if ext:
        report.vector_schema, report.vector_version = ext["nspname"], ext["extversion"]
    if await conn.fetchval("SELECT to_regclass($1)", f"{SCHEMA}.alembic_version"):
        report.revision = await conn.fetchval(f'SELECT version_num FROM "{SCHEMA}".alembic_version')  # noqa: S608
    if await conn.fetchval("SELECT to_regclass($1)", f"{SCHEMA}.knowledge_chunks"):
        report.knowledge_documents = await conn.fetchval(
            f'SELECT count(*) FROM "{SCHEMA}".knowledge_documents'  # noqa: S608
        )
        report.knowledge_chunks = await conn.fetchval(
            f'SELECT count(*) FROM "{SCHEMA}".knowledge_chunks'  # noqa: S608
        )
        pairs = await conn.fetch(
            f'SELECT DISTINCT embedding_model, embedding_dim FROM "{SCHEMA}".knowledge_chunks'  # noqa: S608
            " ORDER BY 1, 2"
        )
        report.knowledge_models = [f"{r[0]}/{r[1]}" for r in pairs]
    rows = await conn.fetch(
        "SELECT n.nspname AS s, c.relname AS t FROM pg_class c "
        "JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname IN ($1, 'public') AND c.relkind IN ('r', 'p') AND NOT c.relrowsecurity "
        "ORDER BY 1, 2",
        SCHEMA,
    )
    report.no_rls_app = [r["t"] for r in rows if r["s"] == SCHEMA]
    report.no_rls_public = [r["t"] for r in rows if r["s"] == "public"]
    if not await conn.fetchval("SELECT 1 FROM pg_roles WHERE rolname = 'authenticator'"):
        config = None
    else:  # ajustes del rol, globales o de esta base (ALTER ROLE ... [IN DATABASE ...] SET)
        config = {
            "rolconfig": [
                item
                for row in await conn.fetch(
                    "SELECT s.setconfig FROM pg_db_role_setting s "
                    "JOIN pg_roles r ON r.oid = s.setrole WHERE r.rolname = 'authenticator' "
                    "AND s.setdatabase IN (0, (SELECT oid FROM pg_database "
                    "WHERE datname = current_database()))"
                )
                for item in (row["setconfig"] or [])
            ]
        }
    if config is None:
        report.exposed = "n/a"  # sin rol authenticator: no es Supabase (p. ej. el Postgres local)
    else:
        setting = next(
            (
                c.split("=", 1)[1]
                for c in (config["rolconfig"] or [])
                if c.startswith("pgrst.db_schemas=")
            ),
            None,
        )
        if setting is None:
            report.exposed = "unknown"
        else:
            exposed = {s.strip() for s in setting.split(",")}
            report.exposed = "yes" if SCHEMA in exposed else "no"
    if report.no_rls_app:
        report.problems.append(f"tablas sin RLS en {SCHEMA}: {', '.join(report.no_rls_app)}")
    if report.exposed == "yes":
        report.problems.append(f"el esquema {SCHEMA} está expuesto en la API de Supabase")
    return report


def render(report: Report) -> list[str]:
    tls = "activo" if report.tls else "NO activo"
    lines = [f"conexión: OK (PostgreSQL {report.server_version}; TLS {tls})"]
    if report.vector_schema:
        lines.append(
            f"extensión vector: instalada v{report.vector_version} "
            f"en el esquema {report.vector_schema}"
        )
    else:
        lines.append("extensión vector: NO instalada (make migrate-supabase CONFIRM=yes)")
    if report.revision is None:
        lines.append(f"revisión Alembic: sin migrar (head {report.head})")
    elif report.revision == report.head:
        lines.append(f"revisión Alembic: {report.revision}, en la última revisión")
    else:
        lines.append(f"revisión Alembic: {report.revision}, atrasada (head {report.head})")
    if report.knowledge_documents is None:
        lines.append("conocimiento del asistente: sin migrar")
    else:
        models = ", ".join(report.knowledge_models) or "sin chunks"
        lines.append(
            f"conocimiento del asistente: {report.knowledge_documents} documentos, "
            f"{report.knowledge_chunks} chunks, embeddings {models}"
        )
    lines.append(f"tablas sin RLS en {SCHEMA}: {', '.join(report.no_rls_app) or 'ninguna'}")
    public = ", ".join(report.no_rls_public) or "ninguna"
    lines.append(f"tablas sin RLS en public (solo informativo): {public}")
    lines.append(
        {
            "no": f"API de Supabase: {SCHEMA} NO está en Exposed schemas",
            "yes": f"API de Supabase: {SCHEMA} ESTÁ en Exposed schemas (quítalo en Settings > API)",
            "unknown": "API de Supabase: no se puede leer pgrst.db_schemas; "
            "revisa Settings > API > Exposed schemas",
            "n/a": "API de Supabase: no aplica (no hay rol authenticator)",
        }[report.exposed]
    )
    return [*lines, *(f"PROBLEMA: {p}" for p in report.problems)]


def mask_host(host: str | None) -> str:
    """Enmascara el host de un servicio gestionado (`aws-***.pooler.supabase.com`); el Postgres
    local del compose se muestra tal cual."""
    from moveeasy.infrastructure.config.database_url import LOCAL_HOSTS

    if not host or host.lower() in LOCAL_HOSTS:
        return host or ""
    first, *rest = host.split(".")
    return ".".join([f"{first[:3]}***" if len(first) > 3 else "***", *rest])


def mask_user(user: str | None) -> str:
    """`postgres.<ref>` -> `postgres.***` (la referencia del proyecto identifica el proyecto)."""
    if not user:
        return ""
    head, dot, _ = user.partition(".")
    return f"{head}.***" if dot else user


def mask_target(url: str) -> str:
    """Destino sin contraseña y con host y referencia enmascarados (para confirmar a ciegas)."""
    parsed = make_url(url)
    return (
        f"host={mask_host(parsed.host)} port={parsed.port} db={parsed.database} "
        f"user={mask_user(parsed.username)}"
    )


def describe_target(url: str) -> str:
    parsed = make_url(url)
    return f"host={parsed.host} port={parsed.port} db={parsed.database} user={parsed.username}"


async def current_revision(url: str) -> str | None:
    conn = await asyncpg.connect(url, timeout=10, statement_cache_size=0)
    try:
        if not await conn.fetchval("SELECT to_regclass($1)", f"{SCHEMA}.alembic_version"):
            return None
        return await conn.fetchval(f'SELECT version_num FROM "{SCHEMA}".alembic_version')  # noqa: S608
    finally:
        await conn.close()


async def _run(url: str) -> Report:
    conn = await asyncpg.connect(url, timeout=10, statement_cache_size=0)
    try:
        async with conn.transaction(readonly=True):
            return await collect(conn)
    finally:
        await conn.close()


def main() -> None:
    try:
        url = get_migration_settings().url.get_secret_value()
    except ConfigurationError as exc:
        print(f"db_check_failed reason=CONFIG detail={exc}", file=sys.stderr)
        raise SystemExit(1) from None
    print(f"destino: {describe_target(url)}")
    try:
        report = asyncio.run(_run(url))
    except Exception as exc:
        category, hint = describe_failure(exc)
        print(
            f"db_check_failed reason={category} error={type(exc).__name__} hint={hint}",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
    for line in render(report):
        print(line)
    raise SystemExit(1 if report.problems else 0)


if __name__ == "__main__":
    main()
