"""SQLite storage for jobs and candidates (SQLAlchemy 2.0).

Privacy: resume files and resume text are never stored, only the filename and the analysis result.
"""
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from sqlalchemy import Float, ForeignKey, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_URL = f"sqlite:///{PROJECT_ROOT / 'data' / 'app' / 'hyrion.db'}"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Base(DeclarativeBase):
    pass


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    profile_json: Mapped[str] = mapped_column(Text)  # extracted job requirements
    created_at: Mapped[str] = mapped_column(String(32))
    candidates: Mapped[List["Candidate"]] = relationship(back_populates="job", cascade="all, delete-orphan")


class Candidate(Base):
    __tablename__ = "candidates"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
    filename: Mapped[str] = mapped_column(String(255))
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    result_json: Mapped[str] = mapped_column(Text)  # the full analysis
    created_at: Mapped[str] = mapped_column(String(32))
    job: Mapped[Job] = relationship(back_populates="candidates")


def make_session_factory(database_url: str = DEFAULT_DB_URL):
    """Create the database file and tables if needed; return a session factory."""
    if database_url.startswith("sqlite:///"):
        Path(database_url.replace("sqlite:///", "", 1)).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)