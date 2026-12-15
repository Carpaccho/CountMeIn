import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker


def test_postgres_migrations_and_transactions(postgres):
    with postgres.connect() as conn:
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
