"""Run migrations with the database owner, separately from application processes."""

from alembic import context

from backend.app.core.config import OwnerSettings
from backend.app.db.models import Base

engine = OwnerSettings().connect()
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
