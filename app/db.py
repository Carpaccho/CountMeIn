from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Settings(BaseSettings):
    payment_ttl_seconds: int = Field(default=900, gt=0, le=31536000)
    cookie_secure: bool = False
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: SecretStr = SecretStr("postgresql+psycopg://localhost/countmein")
    test_database_url: SecretStr | None = None


class Base(DeclarativeBase):
    pass


def database_engine(dsn: SecretStr):
    url = make_url(dsn.get_secret_value())
    if url.drivername != "postgresql+psycopg" or not url.database:
        raise ValueError("Expected postgresql+psycopg URL with database name")
    return create_engine(url, pool_pre_ping=True, hide_parameters=True)


@lru_cache
def sessions():
    return sessionmaker(database_engine(Settings().database_url))


def get_session():
    with sessions().begin() as session:
        yield session
