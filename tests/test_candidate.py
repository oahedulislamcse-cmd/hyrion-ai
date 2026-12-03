"""Candidate self-check tests (fake pipeline, temporary database, no LLM calls)."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.learning import learning_suggestions
from backend.app.main import create_app
from tests.test_api import JOB, SECRET, STRONG, FakePipeline, sign_up


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(pipeline=FakePipeline(), database_url=f"sqlite:///{tmp_path / 'test.db'}",
                                 secret_key=SECRET))


def run_check(client, headers):
    return client.post("/me/checks", files={"resume": ("cv.txt", STRONG, "text/plain")},
                       data={"job_description": JOB, "job_title": "QA Engineer"}, headers=headers)


def test_candidate_check_flow(client):
    me = sign_up(client, "cand@example.com", role="candidate")
    created = run_check(client, me)
    assert created.status_code == 200 and created.json()["score"] == 0.9
    check_id = created.json()["id"]

    listed = client.get("/me/checks", headers=me).json()
    assert len(listed) == 1 and listed[0]["job_title"] == "QA Engineer"

    detail = client.get(f"/me/checks/{check_id}", headers=me).json()
    assert detail["score"] == 0.9 and "learning" in detail

    assert client.delete(f"/me/checks/{check_id}", headers=me).status_code == 200
    assert client.get("/me/checks", headers=me).json() == []


def test_recruiters_cannot_use_self_checks(client):
    recruiter = sign_up(client, "rec@example.com", role="recruiter")
    assert run_check(client, recruiter).status_code == 403
    assert client.get("/me/checks", headers=recruiter).status_code == 403


def test_candidates_only_see_their_own_checks(client):
    first = sign_up(client, "a@example.com", role="candidate")
    check_id = run_check(client, first).json()["id"]
    second = sign_up(client, "b@example.com", role="candidate")
    assert client.get("/me/checks", headers=second).json() == []
    assert client.get(f"/me/checks/{check_id}", headers=second).status_code == 404
    assert client.delete(f"/me/checks/{check_id}", headers=second).status_code == 404


def test_learning_suggestions():
    tips = learning_suggestions({"missing_required": ["Python", {"name": "Kubernetes"}, "python"],
                                 "missing_preferred": ["React"]})
    assert [t["skill"] for t in tips] == ["Python", "Kubernetes", "React"]  # no duplicates, required first
    assert tips[0]["url"].startswith("https://docs.python.org") and tips[0]["kind"] == "curated"
    assert tips[1]["kind"] == "search" and tips[2]["priority"] == "preferred"