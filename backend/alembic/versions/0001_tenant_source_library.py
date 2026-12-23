"""tenant source library

Revision ID: 0001
Revises:
Create Date: 2026-12-23 10:44:52.597900

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "organizations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("username", sa.String(), nullable=False),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("finance", sa.Boolean(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.CheckConstraint("role IN ('admin','analyst')"),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id"),
        sa.UniqueConstraint("username"),
    )
    op.create_table(
        "datasets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("access_group", sa.String(), nullable=False),
        sa.CheckConstraint("access_group IN ('staff','finance')"),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id"),
        sa.UniqueConstraint("tenant_id", "name"),
    )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "actor_id"],
            ["accounts.tenant_id", "accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_audit_tenant_time", "audit_events", ["tenant_id", "created_at"], unique=False
    )
    op.create_table(
        "source_files",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("sha256", sa.String(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column("warnings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("pages", sa.Integer(), nullable=False),
        sa.Column("passage_count", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "available_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("status IN ('queued','processing','ready','failed')"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "dataset_id"],
            ["datasets.tenant_id", "datasets.id"],
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "uploaded_by"],
            ["accounts.tenant_id", "accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "dataset_id", "sha256"),
        sa.UniqueConstraint("tenant_id", "dataset_id", "version"),
        sa.UniqueConstraint("tenant_id", "id"),
    )
    op.create_index("ix_jobs_due", "source_files", ["status", "available_at"], unique=False)
    op.create_table(
        "passages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("section", sa.String(), nullable=True),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("sheet", sa.String(), nullable=True),
        sa.Column("row", sa.Integer(), nullable=True),
        sa.Column("fields", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.ForeignKeyConstraint(
            ["tenant_id", "file_id"],
            ["source_files.tenant_id", "source_files.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_passage_file", "passages", ["tenant_id", "file_id"], unique=False)
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    for table in ("accounts", "datasets", "source_files", "passages", "audit_events"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")

    op.execute("GRANT SELECT ON accounts, datasets, passages TO esg_api")
    op.execute("""
        GRANT SELECT (id, tenant_id, dataset_id, uploaded_by, version, filename, sha256,
                      status, attempts, error, warnings, pages, passage_count,
                      created_at, available_at, request_id) ON source_files TO esg_api
    """)
    op.execute("GRANT INSERT ON source_files TO esg_api")
    op.execute("GRANT INSERT ON audit_events TO esg_api, esg_worker")
    op.execute("""
        CREATE POLICY identity ON accounts FOR SELECT TO esg_api USING (
            username = current_setting('app.login', true)
            OR id = nullif(current_setting('app.actor', true), '')::uuid
        )
    """)
    op.execute("""
        CREATE POLICY membership ON datasets FOR SELECT TO esg_api USING (
            EXISTS (SELECT 1 FROM accounts a
                WHERE a.id = nullif(current_setting('app.actor', true), '')::uuid
                AND a.active AND a.tenant_id = datasets.tenant_id
                AND (datasets.access_group = 'staff' OR a.finance))
        )
    """)
    op.execute("""
        CREATE POLICY visible_files ON source_files FOR SELECT TO esg_api USING (
            EXISTS (SELECT 1 FROM datasets d WHERE d.id = source_files.dataset_id)
            AND (status = 'ready' OR uploaded_by = nullif(current_setting('app.actor', true), '')::uuid)
        )
    """)
    op.execute("""
        CREATE POLICY admin_upload ON source_files FOR INSERT TO esg_api WITH CHECK (
            status = 'queued' AND attempts = 0
            AND EXISTS (SELECT 1 FROM datasets d WHERE d.id = source_files.dataset_id)
            AND EXISTS (SELECT 1 FROM accounts a WHERE a.id = source_files.uploaded_by
                AND a.id = nullif(current_setting('app.actor', true), '')::uuid
                AND a.active AND a.role = 'admin')
        )
    """)
    op.execute("""
        CREATE POLICY visible_passages ON passages FOR SELECT TO esg_api USING (
            EXISTS (SELECT 1 FROM source_files f WHERE f.id = passages.file_id AND f.status = 'ready')
        )
    """)
    op.execute("""
        CREATE POLICY actor_log ON audit_events FOR INSERT TO esg_api WITH CHECK (
            actor_id = nullif(current_setting('app.actor', true), '')::uuid
        )
    """)
    op.execute("GRANT SELECT ON datasets, source_files TO esg_worker")
    op.execute("""
        GRANT UPDATE (status, attempts, available_at, error, warnings, pages, passage_count)
        ON source_files TO esg_worker
    """)
    op.execute("GRANT INSERT ON passages TO esg_worker")
    for table in ("datasets", "source_files", "passages", "audit_events"):
        op.execute(
            f"CREATE POLICY processing ON {table} TO esg_worker USING (true) WITH CHECK (true)"
        )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_passage_file", table_name="passages")
    op.drop_table("passages")
    op.drop_index("ix_jobs_due", table_name="source_files")
    op.drop_table("source_files")
    op.drop_index("ix_audit_tenant_time", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_table("datasets")
    op.drop_table("accounts")
    op.drop_table("organizations")
