from fastapi import Request
from collections.abc import Generator
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config.settings import settings


class Base(DeclarativeBase):
    pass


engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    # No registrar parámetros privados aunque DEBUG esté activo.
    echo=False,
    hide_parameters=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db(request: Request = None) -> Generator[Session, None, None]:
    db = SessionLocal()
    if request is not None:
        hub = getattr(request.app.state, 'events', None)
        if hub is not None and hub.enabled:
            from app.services.events import PUBLISHER_KEY
            db.info[PUBLISHER_KEY] = hub
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def check_db_connection() -> bool:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return True
