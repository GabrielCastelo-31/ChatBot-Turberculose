import os
from alembic import context
from sqlalchemy import create_engine
from backend.adapters.persistence.schema import metadata

with create_engine(os.environ["DATABASE_URL"]).begin() as connection:
    context.configure(connection=connection, target_metadata=metadata)
    context.run_migrations()
