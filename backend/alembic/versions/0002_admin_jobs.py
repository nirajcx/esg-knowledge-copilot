"""Allow authorized co-admins to see pending versions for deduplication."""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.execute("""
        CREATE POLICY dataset_admin_jobs ON source_files FOR SELECT TO esg_api USING (
            EXISTS (SELECT 1 FROM datasets d WHERE d.id = source_files.dataset_id)
            AND EXISTS (SELECT 1 FROM accounts a WHERE a.role = 'admin' AND a.active
                AND a.id = nullif(current_setting('app.actor', true), '')::uuid)
        )
    """)


def downgrade():
    op.execute("DROP POLICY dataset_admin_jobs ON source_files")
