"""API tests with a fake pipeline, a temporary database and a test secret (no LLM calls, no tokens used)."""
import hashlib
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.main import create_app
from hyrion.ingestion.readers import InvalidDocument, read_document

SECRET = "test-secret-key-that-is-long-enough-for-hs256"
PASSWORD = "correct-horse-battery"
STRONG = ("QA Engineer at Example Ltd, 2019 - 2022. Selenium, Java and SQL test automation. " * 5).encode()
WEAK = ("Accountant at Example Ltd, 2015 - 2023. Bookkeeping, payroll and tax returns for clients. " * 5).encode()
JOB = "We are hiring a QA engineer with Selenium and Java experience. " * 4


class FakePipeline:
    def info(self):
        return {"model_loaded": True, "feature_version": "test"}

    def prepare_job(self, description):
        if len(description) < 100:
            raise InvalidDocument("Please paste the full job description (at least 100 characters).")
        return {"job_title": "QA Engineer", "required_skills": [], "preferred_skills": []}

    def score_candidate(self, filename, data, job_profile):
        text = read_document(filename, data)  # real file checks
        score = 0.9 if "Selenium" in text else 0.2
        return {"score": score, "recommendation": "test", "features": {"req_skill_coverage": score},
                "skills": {"missing_required": []}, "reasons": {"positive": [], "negative": []},
                "meta": {"resume_hash": hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]}}

    def analyze(self, filename, data, description):
        return self.score_candidate(filename, data, self.prepare_job(description))


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(pipeline=FakePipeline(), database_url=f"sqlite:///{tmp_path / 'test.db'}",
                                 secret_key=SECRET))


def sign_up(client, email, role="recruiter"):
    response = client.post("/auth/register", json={"name": "Test User", "email": email,
                                                   "password": PASSWORD, "role": role})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


@pytest.fixture
def recruiter(client):
    return sign_up(client, "recruiter@example.com")


def create_job(client, headers):
    response = client.post("/jobs", data={"title": "QA Engineer", "description": JOB}, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


# ---------- accounts ----------
def test_health_is_public(client):
    response = client.get("/health")
    assert response.status_code == 200 and response.json()["status"] == "ok"


def test_register_login_and_me(client):
    sign_up(client, "Ana@Example.com")
    login = client.post("/auth/login", json={"email": "ana@example.com", "password": PASSWORD})
    assert login.status_code == 200
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {login.json()['token']}"}).json()
    assert me["email"] == "ana@example.com" and me["role"] == "recruiter"
    assert set(me) == {"id", "name", "email", "role"}  # no password hash is ever returned


def test_wrong_password_is_rejected(client):
    sign_up(client, "ana@example.com")
    response = client.post("/auth/login", json={"email": "ana@example.com", "password": "wrong-password"})
    assert response.status_code == 401


def test_duplicate_email_is_rejected(client):
    sign_up(client, "ana@example.com")
    response = client.post("/auth/register", json={"name": "Ana", "email": "ANA@example.com",
                                                   "password": PASSWORD, "role": "candidate"})
    assert response.status_code == 409


def test_short_password_is_rejected(client):
    response = client.post("/auth/register", json={"name": "Ana", "email": "ana@example.com",
                                                   "password": "short", "role": "recruiter"})
    assert response.status_code == 422


def test_sign_in_is_required(client):
    assert client.get("/jobs").status_code == 401
    assert client.get("/jobs", headers={"Authorization": "Bearer not-a-real-token"}).status_code == 401
    assert client.post("/analyze", files={"resume": ("cv.txt", STRONG, "text/plain")},
                       data={"job_description": JOB}).status_code == 401


def test_candidates_cannot_use_recruiter_pages(client):
    candidate = sign_up(client, "candidate@example.com", role="candidate")
    assert client.get("/jobs", headers=candidate).status_code == 403
    assert client.post("/jobs", data={"title": "x", "description": JOB}, headers=candidate).status_code == 403


def test_recruiters_only_see_their_own_data(client, recruiter):
    job = create_job(client, recruiter)
    upload = client.post(f"/jobs/{job['id']}/candidates", files=[("files", ("cv.txt", STRONG, "text/plain"))],
                         headers=recruiter).json()
    candidate_id = upload["results"][0]["candidate_id"]

    other = sign_up(client, "other@example.com")
    assert client.get("/jobs", headers=other).json() == []
    assert client.get(f"/jobs/{job['id']}", headers=other).status_code == 404
    assert client.get(f"/jobs/{job['id']}/ranking", headers=other).status_code == 404
    assert client.get(f"/candidates/{candidate_id}", headers=other).status_code == 404
    assert client.delete(f"/candidates/{candidate_id}", headers=other).status_code == 404
    assert len(client.get("/jobs", headers=recruiter).json()) == 1


# ---------- analysis and recruiter workflow ----------
def test_analyze_returns_result(client, recruiter):
    response = client.post("/analyze", files={"resume": ("cv.txt", STRONG, "text/plain")},
                           data={"job_description": JOB}, headers=recruiter)
    assert response.status_code == 200 and response.json()["score"] == 0.9


def test_bad_file_type_returns_400(client, recruiter):
    response = client.post("/analyze", files={"resume": ("cv.exe", b"abc", "application/octet-stream")},
                           data={"job_description": JOB}, headers=recruiter)
    assert response.status_code == 400 and "Unsupported" in response.json()["detail"]


def test_missing_job_description_returns_422(client, recruiter):
    response = client.post("/analyze", files={"resume": ("cv.txt", STRONG, "text/plain")}, headers=recruiter)
    assert response.status_code == 422


def test_job_workflow_ranks_and_deletes(client, recruiter):
    job = create_job(client, recruiter)
    upload = client.post(f"/jobs/{job['id']}/candidates", files=[
        ("files", ("weak.txt", WEAK, "text/plain")),
        ("files", ("strong.txt", STRONG, "text/plain")),
        ("files", ("bad.exe", b"abc", "application/octet-stream")),
    ], headers=recruiter).json()
    assert upload["processed"] == 3 and upload["succeeded"] == 2

    ranking = client.get(f"/jobs/{job['id']}/ranking", headers=recruiter).json()["candidates"]
    assert [c["filename"] for c in ranking] == ["strong.txt", "weak.txt"] and ranking[0]["rank"] == 1

    candidate_id = ranking[0]["candidate_id"]
    assert client.get(f"/candidates/{candidate_id}", headers=recruiter).json()["filename"] == "strong.txt"
    assert client.delete(f"/candidates/{candidate_id}", headers=recruiter).status_code == 200
    assert len(client.get(f"/jobs/{job['id']}/ranking", headers=recruiter).json()["candidates"]) == 1


def test_duplicate_resume_is_skipped(client, recruiter):
    job = create_job(client, recruiter)
    first = client.post(f"/jobs/{job['id']}/candidates", files=[("files", ("cv.txt", STRONG, "text/plain"))],
                        headers=recruiter).json()
    second = client.post(f"/jobs/{job['id']}/candidates", files=[
        ("files", ("cv_copy.txt", STRONG, "text/plain")),
        ("files", ("other.txt", WEAK, "text/plain")),
    ], headers=recruiter).json()
    assert first["succeeded"] == 1
    assert second["succeeded"] == 1 and second["duplicates_skipped"] == 1
    assert second["results"][0]["duplicate_of"] == first["results"][0]["candidate_id"]


def test_unknown_job_returns_404(client, recruiter):
    assert client.get("/jobs/999/ranking", headers=recruiter).status_code == 404