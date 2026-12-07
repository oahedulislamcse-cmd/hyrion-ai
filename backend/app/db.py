"""Storage for users, jobs, candidates and candidate self-checks (SQLAlchemy 2.0).

Local default: SQLite file data/app/hyrion.db. Hosted: PostgreSQL via HYRION_DATABASE_URL.
Privacy: resume files and resume text are never stored, only the filename, a text fingerprint
(to detect duplicates) and the analysis result. Passwords are stored only as Argon2 hashes.
"""
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from sqlalchemy import Float, ForeignKey, String, Text, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from backend.app.config import database_url

DEFAULT_DB_URL = database_url()

# Columns added after the first version of the database, so older database files get them too.
_LATER_COLUMNS = {
    "candidates": {"content_hash": "VARCHAR(64)"},
    "jobs": {"owner_id": "INTEGER REFERENCES users(id)"},
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))  # "recruiter" or "candidate"
    created_at: Mapped[str] = mapped_column(String(32))


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)  # the recruiter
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
    content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)  # fingerprint of the resume text
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    result_json: Mapped[str] = mapped_column(Text)  # the full analysis
    created_at: Mapped[str] = mapped_column(String(32))
    job: Mapped[Job] = relationship(back_populates="candidates")


class SelfCheck(Base):
    """A candidate's private check of their own CV against a job description."""
    __tablename__ = "self_checks"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    job_title: Mapped[str] = mapped_column(String(200))
    filename: Mapped[str] = mapped_column(String(255))
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    result_json: Mapped[str] = mapped_column(Text)  # the analysis only, never the CV text
    created_at: Mapped[str] = mapped_column(String(32))


def make_session_factory(database_url: str = DEFAULT_DB_URL):
    """Create the database (file and tables) if needed; return a session factory."""
    if database_url.startswith("sqlite:///"):
        Path(database_url.replace("sqlite:///", "", 1)).parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(database_url, connect_args={"check_same_thread": False})
    else:
        engine = create_engine(database_url, pool_pre_ping=True)  # hosted databases drop idle connections
    Base.metadata.create_all(engine)
    inspector = inspect(engine)
    with engine.begin() as connection:
        for table, columns in _LATER_COLUMNS.items():
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, sql_type in columns.items():
                if name not in existing:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"))
    return sessionmaker(bind=engine, expire_on_commit=False)