import os

import pytest
from sqlalchemy.engine import make_url

from app import container


def test_compose_ignores_local_url(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "local")
    monkeypatch.setenv("POSTGRES_PASSWORD", "test@:/#%")
    container.configure_database()
    url = make_url(os.environ["DATABASE_URL"])
    assert (url.host, url.database, url.password) == ("db", "countmein", "test@:/#%")
    assert "POSTGRES_PASSWORD" not in os.environ


def test_migration_error_is_redacted(monkeypatch):
    def fail(config, revision):
        raise RuntimeError(os.environ["DATABASE_URL"])

    monkeypatch.setenv("POSTGRES_PASSWORD", "demo")
    monkeypatch.setenv("DATABASE_URL", "local")
    monkeypatch.setattr(container.command, "upgrade", fail)
    with pytest.raises(SystemExit, match="Migration failed") as error:
        container.main(["migrate"])
    assert "demo" not in str(error.value)
    assert "postgresql" not in str(error.value)
