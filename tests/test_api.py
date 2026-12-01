"""API tests with a fake pipeline and a temporary database (no LLM calls, no tokens used)."""
import hashlib
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.main import create_app
from hyrion.ingestion.readers import InvalidDocument, read_document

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
    return TestClient(create_app(pipeline=FakePipeline(), database_url=f"sqlite:///{tmp_path / 'test.db'}"))


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200 and response.json()["status"] == "ok"


def test_analyze_returns_result(client):
    response = client.post("/analyze", files={"resume": ("cv.txt", STRONG, "text/plain")},
                           data={"job_description": JOB})
    assert response.status_code == 200 and response.json()["score"] == 0.9


def test_bad_file_type_returns_400(client):
    response = client.post("/analyze", files={"resume": ("cv.exe", b"abc", "application/octet-stream")},
                           data={"job_description": JOB})
    assert response.status_code == 400 and "Unsupported" in response.json()["detail"]


def test_missing_job_description_returns_422(client):
    response = client.post("/analyze", files={"resume": ("cv.txt", STRONG, "text/plain")})
    assert response.status_code == 422


def test_job_workflow_ranks_and_deletes(client):
    job = client.post("/jobs", data={"title": "QA Engineer", "description": JOB}).json()
    upload = client.post(f"/jobs/{job['id']}/candidates", files=[
        ("files", ("weak.txt", WEAK, "text/plain")),
        ("files", ("strong.txt", STRONG, "text/plain")),
        ("files", ("bad.exe", b"abc", "application/octet-stream")),
    ]).json()
    assert upload["processed"] == 3 and upload["succeeded"] == 2

    ranking = client.get(f"/jobs/{job['id']}/ranking").json()["candidates"]
    assert [c["filename"] for c in ranking] == ["strong.txt", "weak.txt"] and ranking[0]["rank"] == 1

    candidate_id = ranking[0]["candidate_id"]
    assert client.get(f"/candidates/{candidate_id}").json()["filename"] == "strong.txt"
    assert client.delete(f"/candidates/{candidate_id}").status_code == 200
    assert len(client.get(f"/jobs/{job['id']}/ranking").json()["candidates"]) == 1


def test_duplicate_resume_is_skipped(client):
    job = client.post("/jobs", data={"title": "QA Engineer", "description": JOB}).json()
    first = client.post(f"/jobs/{job['id']}/candidates", files=[("files", ("cv.txt", STRONG, "text/plain"))]).json()
    second = client.post(f"/jobs/{job['id']}/candidates", files=[
        ("files", ("cv_copy.txt", STRONG, "text/plain")),  # same text, new file name
        ("files", ("other.txt", WEAK, "text/plain")),
    ]).json()
    assert first["succeeded"] == 1
    assert second["succeeded"] == 1 and second["duplicates_skipped"] == 1
    assert second["results"][0]["duplicate_of"] == first["results"][0]["candidate_id"]
    assert len(client.get(f"/jobs/{job['id']}/ranking").json()["candidates"]) == 2


def test_unknown_job_returns_404(client):
    assert client.get("/jobs/999/ranking").status_code == 404