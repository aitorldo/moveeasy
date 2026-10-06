"""Conocimiento y feedback del asistente (spec 07a §8 y §6.2, D8, D9, D12).

Solo ADITIVA. Tres tablas nuevas en el esquema `moveeasy`, con RLS activado y SIN políticas y sin
privilegios para `anon`/`authenticated` (D9):

- `knowledge_documents` y `knowledge_chunks`: documentación versionada, con el modelo y la dimensión
  de embeddings guardados en cada chunk. `embedding` es `extensions.vector(768)` (la extensión la
  crea la 0004 en el esquema `extensions`; sin `search_path`, el tipo va calificado). **Sin índice
  vectorial**: con unos cientos de chunks la búsqueda exacta basta (D12).
- `assistant_feedback`: solo metadatos (valoración, ruta, fecha, `user_id` y el id del mensaje,
  que no es contenido). Se borra en cascada con el usuario.

Cambiar de modelo con otra dimensión exige una migración nueva y reingesta completa.

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

SCHEMA = "moveeasy"
TABLES = ("knowledge_documents", "knowledge_chunks", "assistant_feedback")
EMBEDDING_DIM = 768


def upgrade() -> None:
    op.create_table(
        "knowledge_documents",
        sa.Column("document_id", sa.Text(), primary_key=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("source_ref", sa.Text(), nullable=False),
        sa.Column("license", sa.Text(), nullable=False),
        sa.Column("language", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("embedding_model", sa.Text(), nullable=False),
        sa.Column("embedding_dim", sa.Integer(), nullable=False),
        sa.Column("chunk_count", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("chunk_count >= 0", name="knowledge_documents_chunk_count_check"),
        schema=SCHEMA,
    )
    # El tipo vector va calificado (no hay `search_path`): DDL directo
    op.execute(
        f"""
        CREATE TABLE "{SCHEMA}"."knowledge_chunks" (
            document_id text NOT NULL
                REFERENCES "{SCHEMA}"."knowledge_documents" (document_id) ON DELETE CASCADE,
            chunk_index integer NOT NULL,
            section text NOT NULL,
            text text NOT NULL,
            embedding extensions.vector({EMBEDDING_DIM}) NOT NULL,
            embedding_model text NOT NULL,
            embedding_dim integer NOT NULL,
            PRIMARY KEY (document_id, chunk_index),
            CONSTRAINT knowledge_chunks_index_check CHECK (chunk_index >= 0)
        )
        """  # noqa: S608 - constantes del módulo
    )
    op.create_table(
        "assistant_feedback",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("rating", sa.String(8), nullable=False),
        sa.Column("route", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("rating IN ('up', 'down')", name="assistant_feedback_rating_check"),
        sa.UniqueConstraint("user_id", "message_id", name="assistant_feedback_user_message_key"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_assistant_feedback_user_id", "assistant_feedback", ["user_id"], schema=SCHEMA
    )

    # D9: RLS activado y SIN políticas; anon/authenticated (Supabase), si existen, sin privilegios
    for table in TABLES:
        op.execute(f'ALTER TABLE "{SCHEMA}"."{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(
            f"""
            DO $$
            DECLARE r text;
            BEGIN
                FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
                    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
                        EXECUTE format('REVOKE ALL ON "{SCHEMA}"."{table}" FROM %I', r);
                    END IF;
                END LOOP;
            END $$;
            """  # noqa: S608
        )


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table, schema=SCHEMA)
