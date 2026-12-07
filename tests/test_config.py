"""Tests for environment-based settings."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.config import cors_origins, database_url, normalize_database_url  # noqa: E402


def test_postgres_urls_get_the_psycopg_driver():
    assert normalize_database_url("postgres://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_database_url("postgresql://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_database_url("sqlite:///x.db") == "sqlite:///x.db"


def test_default_database_is_local_sqlite(monkeypatch):
    monkeypatch.delenv("HYRION_DATABASE_URL", raising=False)
    assert database_url().startswith("sqlite:///") and database_url().endswith("hyrion.db")


def test_database_url_from_environment(monkeypatch):
    monkeypatch.setenv("HYRION_DATABASE_URL", "postgres://u:p@host/db")
    assert database_url() == "postgresql+psycopg://u:p@host/db"


def test_cors_origins_parsed(monkeypatch):
    monkeypatch.setenv("HYRION_CORS_ORIGINS", "https://hyrion.vercel.app/, http://localhost:5173")
    assert cors_origins() == ["https://hyrion.vercel.app", "http://localhost:5173"]