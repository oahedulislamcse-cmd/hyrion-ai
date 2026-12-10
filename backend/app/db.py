"""Storage for users, jobs, candidates, applications and candidate self-checks (SQLAlchemy 2.0).

Local default: SQLite file data/app/hyrion.db. Hosted: PostgreSQL via HYRION_DATABASE_URL.

Privacy:
- CVs a recruiter uploads and CVs in a candidate's private self-check are never stored:
  only the filename, a text fingerprint (to detect duplicates) and the analysis result.
- A CV file IS stored when a candidate applies to a job and ticks the consent box.
  Only the recruiter who owns that job can download it. Deleting the candidate row deletes the file.
- Passwords are stored only as Argon2 hashes.
"""
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from sqlalchemy import (Boolean, Float, ForeignKey, LargeBinary, String, Text, create_engine, inspect, text,
                        true)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from backend.app.config import database_url

DEFAULT_DB_URL = database_url()

# Columns added after the first version of the database, so older database files get them too.
# "{BLOB}" becomes BLOB on SQLite and BYTEA on PostgreSQL.
_LATER_COLUMNS = {
    "candidates": {
        "content_hash": "VARCHAR(64)",
        "source": "VARCHAR(20) DEFAULT 'upload'",
        "applicant_id": "INTEGER REFERENCES users(id)",
        "file_type": "VARCHAR(100)",
        "file_data": "{BLOB}",
    },
    "jobs": {
        "owner_id": "INTEGER REFERENCES users(id)",
        "is_open": "BOOLEAN DEFAULT TRUE",
    },
    "self_checks": {
        "job_id": "INTEGER REFERENCES jobs(id)",
    },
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
    is_open: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())  # visible to candidates
    created_at: Mapped[str] = mapped_column(String(32))
    owner: Mapped[Optional[User]] = relationship()
    candidates: Mapped[List["Candidate"]] = relationship(back_populates="job", cascade="all, delete-orphan")


class Candidate(Base):
    """A CV scored for a job: uploaded by the recruiter ("upload") or sent by a candidate ("applied")."""
    __tablename__ = "candidates"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
    filename: Mapped[str] = mapped_column(String(255))
    content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)  # fingerprint of the resume text
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    result_json: Mapped[str] = mapped_column(Text)  # the full analysis
    source: Mapped[str] = mapped_column(String(20), default="upload", server_default="upload")
    applicant_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    file_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)  # set only when a file is stored
    # deferred: the file is loaded only when someone downloads it, never for rankings or lists
    file_data: Mapped[Optional[bytes]] = mapped_column(LargeBinary, nullable=True, deferred=True)
    created_at: Mapped[str] = mapped_column(String(32))
    job: Mapped[Job] = relationship(back_populates="candidates")
    applicant: Mapped[Optional[User]] = relationship()


class SelfCheck(Base):
    """A candidate's private check of their own CV against a pasted job description or an open job."""
    __tablename__ = "self_checks"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    job_id: Mapped[Optional[int]] = mapped_column(ForeignKey("jobs.id"), nullable=True)  # set for open jobs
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
    blob = "BYTEA" if engine.dialect.name == "postgresql" else "BLOB"
    inspector = inspect(engine)
    with engine.begin() as connection:
        for table, columns in _LATER_COLUMNS.items():
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, sql_type in columns.items():
                if name not in existing:
                    sql_type = sql_type.replace("{BLOB}", blob)
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"))
    return sessionmaker(bind=engine, expire_on_commit=False)
