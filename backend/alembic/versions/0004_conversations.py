"""Private conversation history with owner-only feedback and live citation permissions."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004"
down_revision = "0003"


def upgrade():
    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("turn_count", sa.Integer(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["tenant_id", "owner_id"], ["accounts.tenant_id", "accounts.id"]),
        sa.UniqueConstraint("tenant_id", "owner_id", "id"),
    )
    op.create_index(
        "ix_conversation_owner", "conversations", ["tenant_id", "owner_id", "updated_at"]
    )
    op.create_table(
        "chat_turns",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("question", sa.String(), nullable=False),
        sa.Column("scope", sa.String(), nullable=False),
        sa.Column("response", JSONB(), nullable=False),
        sa.Column("context", JSONB(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("rating", sa.String()),
        sa.Column("reason", sa.String()),
        sa.ForeignKeyConstraint(
            ["tenant_id", "owner_id", "conversation_id"],
            ["conversations.tenant_id", "conversations.owner_id", "conversations.id"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("conversation_id", "position"),
        sa.CheckConstraint("rating IN ('up','down')"),
    )
    op.execute(
        "GRANT SELECT, INSERT, DELETE, UPDATE (turn_count,updated_at) ON conversations TO esg_api"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE (rating,reason) ON chat_turns TO esg_api")
    for table in ("conversations", "chat_turns"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY private_history ON {table} TO esg_api USING (
                owner_id = nullif(current_setting('app.actor', true),'')::uuid
                AND EXISTS (SELECT 1 FROM accounts a WHERE a.id={table}.owner_id
                    AND a.tenant_id={table}.tenant_id AND a.active)
            )
        """)
    # Passage RLS also protects cached answers and feedback after a group change.
    op.execute("""
        CREATE POLICY current_sources ON chat_turns AS RESTRICTIVE TO esg_api USING (
            NOT EXISTS (
                SELECT 1 FROM jsonb_array_elements(response->'sources') AS src
                WHERE NOT (src->>'shared')::boolean AND NOT EXISTS (
                    SELECT 1 FROM passages p WHERE p.id=(src->>'passage_id')::uuid
                )
            )
        )
    """)


def downgrade():
    op.drop_table("chat_turns")
    op.drop_table("conversations")
