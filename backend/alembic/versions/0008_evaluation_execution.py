"""Allow the RLS-scoped API worker to complete queued comparisons."""

from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade():
    op.execute(
        "GRANT UPDATE (records, blind_packet, generator_calls) ON candidate_evaluations TO esg_api"
    )


def downgrade():
    op.execute(
        "REVOKE UPDATE (records, blind_packet, generator_calls) ON candidate_evaluations FROM esg_api"
    )
