"""Aggregate-only, RLS-protected chat usage telemetry for tenant admin analytics."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade():
    op.create_table(
        "chat_usage_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("serving_mode", sa.String(), nullable=False),
        sa.Column("used_generator", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["tenant_id", "user_id"], ["accounts.tenant_id", "accounts.id"]),
        sa.CheckConstraint(
            "status IN ('answered','partial','not_found','needs_clarification','refused')",
            name="ck_chat_usage_events_status",
        ),
        sa.CheckConstraint("latency_ms >= 0", name="ck_chat_usage_events_latency"),
    )
    op.create_index(
        "ix_chat_usage_events_tenant_time",
        "chat_usage_events",
        ["tenant_id", "created_at"],
    )
    op.execute("GRANT SELECT, INSERT ON chat_usage_events TO esg_api")
    op.execute("ALTER TABLE chat_usage_events ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY usage_self_insert ON chat_usage_events FOR INSERT TO esg_api
        WITH CHECK (
            user_id = nullif(current_setting('app.actor', true), '')::uuid
            AND EXISTS (
                SELECT 1 FROM accounts a
                WHERE a.id = chat_usage_events.user_id
                  AND a.tenant_id = chat_usage_events.tenant_id
                  AND a.active
            )
        )
    """)
    op.execute("""
        CREATE POLICY usage_admin_select ON chat_usage_events FOR SELECT TO esg_api
        USING (
            EXISTS (
                SELECT 1 FROM accounts a
                WHERE a.id = nullif(current_setting('app.actor', true), '')::uuid
                  AND a.tenant_id = chat_usage_events.tenant_id
                  AND a.active
                  AND a.role = 'admin'
            )
        )
    """)
    # Backfill scalar-only telemetry from existing turns (never copies question/answer text).
    op.execute("""
        INSERT INTO chat_usage_events (
            id, tenant_id, user_id, status, serving_mode, used_generator, latency_ms, created_at
        )
        SELECT
            t.id,
            t.tenant_id,
            t.owner_id,
            CASE
                WHEN t.response->>'status' IN ('answered','partial','not_found','needs_clarification','refused')
                THEN t.response->>'status'
                ELSE 'not_found'
            END,
            COALESCE(NULLIF(t.response->>'serving_mode', ''), NULLIF(t.response->>'mode', ''), 'extractive_only'),
            (
                t.response->>'model_version' IS NOT NULL
                AND t.response->>'model_version' <> ''
            ) OR COALESCE(t.response->>'serving_mode', '') IN ('shared_model', 'tenant_adapter', 'lora_on_demand'),
            GREATEST(t.latency_ms, 0),
            t.created_at
        FROM chat_turns t
        ON CONFLICT (id) DO NOTHING
    """)


def downgrade():
    op.drop_table("chat_usage_events")
