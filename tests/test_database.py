import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.db import Settings, database_engine


def test_postgres_migrations_and_transactions():
    settings = Settings()
    if not settings.test_database_url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL tests")
    db = make_url(settings.test_database_url.get_secret_value()).database
    assert db and db.endswith("_test")
    assert db != make_url(settings.database_url.get_secret_value()).database
    engine = database_engine(settings.test_database_url)
    try:
        with engine.connect() as conn:
            assert conn.scalar(text("select current_database()")) == db
            conn.rollback()
            config = Config("alembic.ini")
            config.attributes["connection"] = conn
            command.upgrade(config, "head")
            command.current(config, check_heads=True)
            conn.commit()
            sessions = sessionmaker(conn)
            with sessions.begin() as session:
                session.execute(text("create temporary table probe (id integer)"))
                session.execute(text("insert into probe values (1)"))
            with pytest.raises(RuntimeError):
                with sessions.begin() as session:
                    session.execute(text("insert into probe values (2)"))
                    raise RuntimeError
            with sessions.begin() as session:
                assert session.scalar(text("select count(*) from probe")) == 1
    finally:
        engine.dispose()
