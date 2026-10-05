"""pgvector idempotente y RLS en toda tabla del esquema `moveeasy` (spec 05a RN-6, RN-7).

- Crea el esquema `extensions` si no existe e instala ahí `vector` (donde la deja Supabase; evita
  la extensión en `public`). `IF NOT EXISTS`: si ya está (p. ej. activada desde el panel) no hace
  nada. No se fija ningún `search_path`: el código que la use debe calificar `extensions.vector`.
- Activa RLS (sin políticas) en `alembic_version` y, de forma defensiva, en cualquier tabla de
  `moveeasy` que no lo tenga. El backend se conecta con un rol que ignora RLS; `anon` y
  `authenticated` (Supabase), si existen, no tienen privilegios aquí, ni por defecto en tablas
  futuras.
- `public` no se toca (spec 05a RN-9).

El `downgrade` no elimina la extensión ni el esquema (podrían tener datos o ser de otros).

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

SCHEMA = "moveeasy"


def upgrade() -> None:
    op.execute('CREATE SCHEMA IF NOT EXISTS "extensions"')
    op.execute(
        """
        DO $$
        BEGIN
            CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;
        EXCEPTION
            WHEN insufficient_privilege THEN
                RAISE EXCEPTION 'No se puede crear la extensión vector: habilítala en el panel'
                    USING ERRCODE = 'insufficient_privilege';
            WHEN undefined_file THEN
                RAISE EXCEPTION 'La extensión vector no está disponible en este servidor'
                    USING ERRCODE = 'undefined_file';
        END $$;
        """
    )
    # RLS en toda tabla de `moveeasy` (incluida `alembic_version`) que aún no lo tenga
    op.execute(
        f"""
        DO $$
        DECLARE t record;
        BEGIN
            FOR t IN
                SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = '{SCHEMA}' AND c.relkind IN ('r', 'p') AND NOT c.relrowsecurity
            LOOP
                EXECUTE format('ALTER TABLE "{SCHEMA}".%I ENABLE ROW LEVEL SECURITY', t.relname);
            END LOOP;
        END $$;
        """  # noqa: S608 - solo constantes del módulo
    )
    # anon/authenticated: sin privilegios hoy ni por defecto en las tablas que se creen después
    op.execute(
        f"""
        DO $$
        DECLARE r text;
        BEGIN
            FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
                    EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA "{SCHEMA}" FROM %I', r);
                    EXECUTE format(
                        'ALTER DEFAULT PRIVILEGES IN SCHEMA "{SCHEMA}" '
                        'REVOKE ALL ON TABLES FROM %I', r
                    );
                END IF;
            END LOOP;
        END $$;
        """  # noqa: S608
    )


def downgrade() -> None:
    op.execute(f'ALTER TABLE "{SCHEMA}"."alembic_version" DISABLE ROW LEVEL SECURITY')
