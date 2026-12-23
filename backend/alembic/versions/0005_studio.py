"""Group-scoped review drafts and immutable training inputs."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005"
down_revision = "0004"


def scope():
    return (
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id", "dataset_id"], ["datasets.tenant_id", "datasets.id"]),
        sa.ForeignKeyConstraint(["tenant_id", "owner_id"], ["accounts.tenant_id", "accounts.id"]),
    )


def upgrade():
    op.create_table(
        "studios",
        *scope(),
        sa.PrimaryKeyConstraint("dataset_id"),
        sa.Column("reserved", JSONB(), nullable=False),
        sa.Column("examples", JSONB(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
    )
    op.create_table(
        "training_runs",
        *scope(),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("snapshot", JSONB(), nullable=False),
        sa.Column("digest", sa.String(), nullable=False),
        sa.Column("settings", JSONB(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("report", JSONB()),
        sa.Column("events", JSONB(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("dataset_id", "version"),
        sa.CheckConstraint("status IN ('queued','exported','cancelled','candidate','retired')"),
    )
    for table, columns in (
        ("studios", "examples,revision"),
        ("training_runs", "events,status,report"),
    ):
        op.execute(f"GRANT SELECT, INSERT, UPDATE ({columns}) ON {table} TO esg_api")
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY studio_admin ON {table} TO esg_api USING (
                EXISTS (SELECT 1 FROM accounts a
                    WHERE a.id=nullif(current_setting('app.actor',true),'')::uuid
                    AND a.tenant_id={table}.tenant_id AND a.active AND a.role='admin')
                AND EXISTS (SELECT 1 FROM datasets d WHERE d.id={table}.dataset_id
                    AND d.tenant_id={table}.tenant_id)
            )
        """)


def downgrade():
    op.drop_table("training_runs")
    op.drop_table("studios")
