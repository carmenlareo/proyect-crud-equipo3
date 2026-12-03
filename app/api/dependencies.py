# app/api/dependencies.py
from collections.abc import Generator

from sqlalchemy.orm import Session

from app.config.config import get_db


def get_session() -> Generator[Session, None, None]:
    """
    Dependencia estándar para inyección en routers.
    """
    yield from get_db()
