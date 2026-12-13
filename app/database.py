import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

PLACEHOLDER_CREDENTIALS = {
    "USER",
    "PASSWORD",
    "USE_A_LONG_RANDOM_PASSWORD",
    "CHANGE_ME",
}


def validate_database_url(raw_url: str | None) -> str | None:
    """Reject example credentials before they produce a confusing auth traceback."""
    if not raw_url:
        return None

    url = make_url(raw_url)
    supplied_credentials = {url.username, url.password}
    if supplied_credentials & PLACEHOLDER_CREDENTIALS:
        raise RuntimeError(
            "DATABASE_URL still contains example credentials. "
            "Set it to the real PostgreSQL username and password, or run "
            "Docker Compose so it supplies DATABASE_URL."
        )
    return raw_url


DATABASE_URL = validate_database_url(os.environ.get("DATABASE_URL"))
engine = create_engine(DATABASE_URL, pool_pre_ping=True) if DATABASE_URL else None
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    if engine is None:
        raise RuntimeError(
            "DATABASE_URL is required when running the application directly."
        )
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
