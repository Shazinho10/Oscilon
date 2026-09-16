from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from shared.config import Settings, get_settings

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None
_engine_url: str | None = None


def get_database_url(settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    return settings.database_url


def reset_engine() -> None:
    global _engine, _SessionLocal, _engine_url
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None
    _engine_url = None


def get_engine(settings: Settings | None = None) -> Engine:
    global _engine, _SessionLocal, _engine_url
    settings = settings or get_settings()
    url = settings.database_url
    if _engine is None or _engine_url != url:
        if _engine is not None:
            _engine.dispose()
        kwargs: dict = {"pool_pre_ping": True}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
        _engine = create_engine(url, **kwargs)
        _engine_url = url
        if url.startswith("sqlite"):

            @event.listens_for(_engine, "connect")
            def _set_sqlite_fkey(dbapi_connection, _connection_record) -> None:  # noqa: ANN001
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

        _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def get_session_factory(settings: Settings | None = None) -> sessionmaker[Session]:
    get_engine(settings)
    assert _SessionLocal is not None
    return _SessionLocal


@contextmanager
def session_scope(settings: Settings | None = None) -> Iterator[Session]:
    factory = get_session_factory(settings)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def ping_database(settings: Settings | None = None) -> None:
    engine = get_engine(settings)
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))


def create_all(settings: Settings | None = None) -> None:
    """Create all tables registered on Base.metadata.

    Callers must import their feature's model modules first (for their
    class-body side effect of registering on Base.metadata) — this stays
    feature-agnostic rather than importing a specific product's models.
    """
    from shared.database.base import Base

    engine = get_engine(settings)
    Base.metadata.create_all(engine)
