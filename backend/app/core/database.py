from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from .config import settings


engine = create_engine(
    settings.database_url,
    # SQLite needs this for multi-threaded FastAPI usage
    connect_args={"check_same_thread": False} if settings.database_url.startswith("sqlite") else {},
    # Neon closes idle connections; check before reusing one
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
