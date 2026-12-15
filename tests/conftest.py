import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.db import Settings, database_engine


@pytest.fixture
def postgres():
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
        yield engine
    finally:
        engine.dispose()
