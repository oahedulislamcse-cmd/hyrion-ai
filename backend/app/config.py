"""Settings from environment variables (.env locally, the host's settings panel when deployed).

HYRION_DATABASE_URL   database address; empty = local SQLite file data/app/hyrion.db
HYRION_CORS_ORIGINS   comma-separated website addresses allowed to call the API (default: http://localhost:5173)
GROQ_API_KEY and HYRION_SECRET_KEY are read where they are used.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

SQLITE_DEFAULT = f"sqlite:///{PROJECT_ROOT / 'data' / 'app' / 'hyrion.db'}"


def normalize_database_url(url: str) -> str:
    """Hosts often give 'postgres://...'; SQLAlchemy with psycopg 3 needs 'postgresql+psycopg://...'."""
    url = url.strip()
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def database_url() -> str:
    value = os.getenv("HYRION_DATABASE_URL", "").strip()
    return normalize_database_url(value) if value else SQLITE_DEFAULT


def cors_origins() -> list:
    raw = os.getenv("HYRION_CORS_ORIGINS", "http://localhost:5173")
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]