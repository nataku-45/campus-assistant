"""Подключение к базе данных и сессии SQLAlchemy."""
from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


def _unicode_lower(value: object) -> object:
    """SQLite lower() не умеет кириллицу — подменяем на Python для поиска."""
    return value.lower() if isinstance(value, str) else value


connect_args = {"check_same_thread": False} if settings.is_sqlite else {}
engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    pool_pre_ping=True,
    future=True,
)

if settings.is_sqlite:

    @event.listens_for(engine, "connect")
    def _register_unicode_lower(dbapi_connection, _connection_record) -> None:
        dbapi_connection.create_function("lower", 1, _unicode_lower)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Создаёт схему. Полноценные миграции описаны в docs/deployment.md."""
    from . import models  # noqa: F401  (регистрация таблиц)

    Base.metadata.create_all(bind=engine)
