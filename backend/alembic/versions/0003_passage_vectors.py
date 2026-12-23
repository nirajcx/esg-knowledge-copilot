"""Store optional pinned BGE vectors on the RLS-protected passage itself."""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = "0003"
down_revision = "0002"


def upgrade():
    op.add_column("passages", sa.Column("bge_small_v15", Vector(384), nullable=True))


def downgrade():
    op.drop_column("passages", "bge_small_v15")
