import logging

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from config import settings
from app.models.base import Base

log = logging.getLogger("bfsi.database")

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if "sqlite" in settings.database_url else {},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_all() -> None:
    import app.models  # noqa: F401 — ensure all models are registered
    Base.metadata.create_all(bind=engine)
    log.info("Database tables created/verified")
