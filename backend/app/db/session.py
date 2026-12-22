import importlib.util
import logging
import os
from typing import Generator, Optional

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

logger = logging.getLogger(__name__)


def _normalize_database_url(database_url: str) -> str:
    if database_url.startswith("postgres://"):
        return "postgresql://" + database_url[len("postgres://") :]
    return database_url


def _build_engine(database_url: str) -> Optional[Engine]:
    normalized_url = _normalize_database_url(database_url)
    if normalized_url.startswith("sqlite"):
        return create_engine(
            normalized_url,
            connect_args={"check_same_thread": False},
        )
    if normalized_url.startswith("postgresql") and importlib.util.find_spec("psycopg2") is None:
        logger.warning(
            "psycopg2 driver is not installed; PostgreSQL engine unavailable until psycopg2-binary is installed."
        )
        return None
    return create_engine(
        normalized_url,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
    )


DATABASE_URL = _normalize_database_url(os.getenv("DATABASE_URL", settings.DATABASE_URL))
engine: Optional[Engine] = _build_engine(DATABASE_URL)
SessionLocal = (
    sessionmaker(autocommit=False, autoflush=False, bind=engine)
    if engine is not None
    else None
)


def init_database(target_engine: Optional[Engine] = None) -> None:
    """
    Safely ensures database tables and B-Tree indexes exist at startup (`checkfirst=True`).
    Creates standard tables (`schemes`, `applicants`) first so non-PostGIS PostgreSQL
    instances still initialize `schemes` cleanly, then runs `Base.metadata.create_all`.
    """
    db_engine = target_engine or engine
    if db_engine is None:
        logger.warning("Database engine unavailable; skipping startup table initialization.")
        return

    from app.db.base import Base
    import app.models.applicant  # noqa: F401
    import app.models.application  # noqa: F401
    import app.models.partner  # noqa: F401
    from app.models.scheme import Scheme
    from app.models.applicant import Applicant

    try:
        Scheme.__table__.create(bind=db_engine, checkfirst=True)
        Applicant.__table__.create(bind=db_engine, checkfirst=True)
    except SQLAlchemyError as exc:
        logger.error("Failed to create core schemes/applicants tables: %s", exc)
        return

    if db_engine.dialect.name == "postgresql":
        try:
            with db_engine.begin() as conn:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        except SQLAlchemyError as exc:
            logger.warning("Could not enable PostGIS extension automatically: %s", exc)

    try:
        Base.metadata.create_all(bind=db_engine, checkfirst=True)
        logger.info("Database schema verified/initialized via Base.metadata.create_all.")
    except SQLAlchemyError as exc:
        logger.warning(
            "Core `schemes` table is ready, but spatial/PostGIS table initialization was skipped: %s",
            exc,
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
