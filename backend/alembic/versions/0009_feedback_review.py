"""Structured chat feedback reasons and RLS-protected admin feedback review queue."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0009"
down_revision = "0008"


def upgrade():
    op.add_column("chat_turns", sa.Column("feedback_category", sa.String(), nullable=True))
    op.add_column("chat_turns", sa.Column("feedback_correction", sa.String(), nullable=True))
    op.create_check_constraint(
        "ck_chat_turns_feedback_category",
        "chat_turns",
        "feedback_category IS NULL OR feedback_category IN ("
        "'inaccurate_answer','missing_information','incorrect_citation',"
        "'incomplete_answer','unsafe_response')",
    )
    op.execute("GRANT UPDATE (feedback_category, feedback_correction) ON chat_turns TO esg_api")

    op.create_table(
        "feedback_reviews",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=True),
        sa.Column("source_file_id", sa.Uuid(), nullable=True),
        sa.Column("source_passage_id", sa.Uuid(), nullable=True),
        sa.Column("source_sha256", sa.String(), nullable=True),
        sa.Column("source_location", JSONB(), nullable=True),
        sa.Column("question", sa.String(), nullable=False),
        sa.Column("assistant_answer", sa.String(), nullable=False),
        sa.Column("rating", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=True),
        sa.Column("reason", sa.String(), nullable=True),
        sa.Column("correction", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("converted_dataset_id", sa.Uuid(), nullable=True),
        sa.Column("converted_example_id", sa.Uuid(), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("review_note", sa.String(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["tenant_id", "owner_id"], ["accounts.tenant_id", "accounts.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "reviewed_by"], ["accounts.tenant_id", "accounts.id"]
        ),
        sa.ForeignKeyConstraint(["tenant_id", "dataset_id"], ["datasets.tenant_id", "datasets.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "converted_dataset_id"], ["datasets.tenant_id", "datasets.id"]
        ),
        sa.ForeignKeyConstraint(["message_id"], ["chat_turns.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("tenant_id", "message_id", name="uq_feedback_reviews_message"),
        sa.CheckConstraint("rating IN ('up','down')", name="ck_feedback_reviews_rating"),
        sa.CheckConstraint(
            "category IS NULL OR category IN ("
            "'inaccurate_answer','missing_information','incorrect_citation',"
            "'incomplete_answer','unsafe_response')",
            name="ck_feedback_reviews_category",
        ),
        sa.CheckConstraint(
            "status IN ('pending','converted','dismissed','rejected_unsafe','rating_only')",
            name="ck_feedback_reviews_status",
        ),
    )
    op.create_index(
        "ix_feedback_reviews_queue",
        "feedback_reviews",
        ["tenant_id", "status", "created_at"],
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ("
        "rating,category,reason,correction,status,question,assistant_answer,dataset_id,source_file_id,"
        "source_passage_id,source_sha256,source_location,converted_dataset_id,"
        "converted_example_id,reviewed_by,review_note,reviewed_at,updated_at"
        ") ON feedback_reviews TO esg_api"
    )
    op.execute("ALTER TABLE feedback_reviews ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY feedback_owner_write ON feedback_reviews FOR INSERT TO esg_api
        WITH CHECK (
            owner_id = nullif(current_setting('app.actor', true), '')::uuid
            AND EXISTS (
                SELECT 1 FROM accounts a
                WHERE a.id = feedback_reviews.owner_id
                  AND a.tenant_id = feedback_reviews.tenant_id
                  AND a.active
            )
        )
    """)
    op.execute("""
        CREATE POLICY feedback_select ON feedback_reviews FOR SELECT TO esg_api
        USING (
            (
                owner_id = nullif(current_setting('app.actor', true), '')::uuid
                AND EXISTS (
                    SELECT 1 FROM accounts a
                    WHERE a.id = feedback_reviews.owner_id
                      AND a.tenant_id = feedback_reviews.tenant_id
                      AND a.active
                )
            )
            OR (
                EXISTS (
                    SELECT 1 FROM accounts a
                    WHERE a.id = nullif(current_setting('app.actor', true), '')::uuid
                      AND a.tenant_id = feedback_reviews.tenant_id
                      AND a.active
                      AND a.role = 'admin'
                      AND (
                          feedback_reviews.dataset_id IS NULL
                          OR EXISTS (
                              SELECT 1 FROM datasets d
                              WHERE d.id = feedback_reviews.dataset_id
                                AND d.tenant_id = feedback_reviews.tenant_id
                                AND (d.access_group = 'staff' OR a.finance)
                          )
                      )
                )
            )
        )
    """)
    op.execute("""
        CREATE POLICY feedback_update ON feedback_reviews FOR UPDATE TO esg_api
        USING (
            (
                owner_id = nullif(current_setting('app.actor', true), '')::uuid
                AND EXISTS (
                    SELECT 1 FROM accounts a
                    WHERE a.id = feedback_reviews.owner_id
                      AND a.tenant_id = feedback_reviews.tenant_id
                      AND a.active
                )
            )
            OR (
                EXISTS (
                    SELECT 1 FROM accounts a
                    WHERE a.id = nullif(current_setting('app.actor', true), '')::uuid
                      AND a.tenant_id = feedback_reviews.tenant_id
                      AND a.active
                      AND a.role = 'admin'
                      AND (
                          feedback_reviews.dataset_id IS NULL
                          OR EXISTS (
                              SELECT 1 FROM datasets d
                              WHERE d.id = feedback_reviews.dataset_id
                                AND d.tenant_id = feedback_reviews.tenant_id
                                AND (d.access_group = 'staff' OR a.finance)
                          )
                      )
                )
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM accounts a
                WHERE a.id = nullif(current_setting('app.actor', true), '')::uuid
                  AND a.tenant_id = feedback_reviews.tenant_id
                  AND a.active
            )
        )
    """)


def downgrade():
    op.drop_table("feedback_reviews")
    op.execute("ALTER TABLE chat_turns DROP CONSTRAINT IF EXISTS ck_chat_turns_feedback_category")
    op.drop_column("chat_turns", "feedback_correction")
    op.drop_column("chat_turns", "feedback_category")
