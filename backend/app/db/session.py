import importlib.util
import logging
import os
from typing import Generator, Optional

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

logger = logging.getLogger(__name__)


def _build_engine(database_url: str) -> Optional[Engine]:
    if database_url.startswith("sqlite"):
        return create_engine(
            database_url,
            connect_args={"check_same_thread": False},
        )
    if database_url.startswith("postgresql") and importlib.util.find_spec("psycopg2") is None:
        logger.warning(
            "psycopg2 driver is not installed; PostgreSQL engine unavailable until psycopg2-binary is installed."
        )
        return None
    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
    )


DATABASE_URL = os.getenv("DATABASE_URL", settings.DATABASE_URL)
engine: Optional[Engine] = _build_engine(DATABASE_URL)
SessionLocal = (
    sessionmaker(autocommit=False, autoflush=False, bind=engine)
    if engine is not None
    else None
)


def get_db() -> Generator[Optional[Session], None, None]:
    if SessionLocal is None:
        yield None
        return
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
