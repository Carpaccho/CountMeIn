"""Configure the private Compose database before starting a container process."""

import os
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy import URL


def configure_database():
    password = os.environ.pop("POSTGRES_PASSWORD", "")
    if not password:
        raise SystemExit("Set POSTGRES_PASSWORD in .env.compose")
    url = URL.create("postgresql+psycopg", username="countmein", password=password,
                     host="db", port=5432, database="countmein")
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)


def main(args):
    configure_database()
    if args == ["migrate"]:
        try:
            command.upgrade(Config("alembic.ini"), "head")
        except Exception as exc:
            raise SystemExit(f"Migration failed ({type(exc).__name__}). Check database and revision.") from None
        print("Database upgraded to head")
    else:
        os.execvp(args[0], args)


if __name__ == "__main__":
    main(sys.argv[1:])
