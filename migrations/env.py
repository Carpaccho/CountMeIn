from alembic import context

from app import models  # noqa: F401 - Register tables in Base.metadata for Alembic.
from app.db import Base, Settings, database_engine


def migrate(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


connection = context.config.attributes.get("connection")
if connection is not None:
    migrate(connection)
else:
    engine = database_engine(Settings().database_url)
    with engine.connect() as conn:
        migrate(conn)
    engine.dispose()
