"""Allow authorized admins to soft-delete sources and trigger dependent model retirement."""

from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade():
    op.drop_constraint("source_files_status_check", "source_files", type_="check")
    op.create_check_constraint(
        "source_files_status_check",
        "source_files",
        "status IN ('queued','processing','ready','failed','deleted')",
    )
    op.execute("GRANT UPDATE (status, error) ON source_files TO esg_api")
    op.execute("""
        CREATE POLICY admin_delete_source ON source_files FOR UPDATE TO esg_api USING (
            EXISTS (SELECT 1 FROM datasets d WHERE d.id = source_files.dataset_id)
            AND EXISTS (SELECT 1 FROM accounts a
                WHERE a.id = nullif(current_setting('app.actor', true), '')::uuid
                AND a.tenant_id = source_files.tenant_id AND a.active AND a.role = 'admin')
        ) WITH CHECK (
            status = 'deleted'
            AND EXISTS (SELECT 1 FROM datasets d WHERE d.id = source_files.dataset_id)
            AND EXISTS (SELECT 1 FROM accounts a
                WHERE a.id = nullif(current_setting('app.actor', true), '')::uuid
                AND a.tenant_id = source_files.tenant_id AND a.active AND a.role = 'admin')
        )
    """)


def downgrade():
    op.execute("DROP POLICY admin_delete_source ON source_files")
    op.execute("REVOKE UPDATE (status, error) ON source_files FROM esg_api")
    op.execute("UPDATE source_files SET status='failed' WHERE status='deleted'")
    op.drop_constraint("source_files_status_check", "source_files", type_="check")
    op.create_check_constraint(
        "source_files_status_check",
        "source_files",
        "status IN ('queued','processing','ready','failed')",
    )
