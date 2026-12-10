"""Tests for browsing open jobs, checking a CV against them, applying, and CV file access.

Uses a fake pipeline (no LLM, no model) and a temporary database, so it runs fast and offline.
"""
import hashlib

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from hyrion.ingestion.readers import InvalidDocument

JOB_TEXT = ("We are hiring a Python developer with SQL, Git and REST API experience. "
            "You will build backend services, write tests and work with a small product team.")
CV_BYTES = b"Jane Doe. Python developer with SQL and Git. Built REST APIs for three years."


class FakePipeline:
    def info(self):
        return {"model": "fake"}

    def prepare_job(self, description):
        return {"job_title": "Python Developer", "required_skills": ["python", "sql"]}

    def _result(self, data):
        if data == b"bad":
            raise InvalidDocument("This file could not be read.")
        return {"score": 0.8, "recommendation": "Shortlist for review",
                "reasons": {"positive": [{"text": "Has Python"}], "negative": []},
                "skills": {"matched_required": ["Python"], "missing_required": [], "missing_preferred": []},
                "features": {"req_skill_coverage": 1.0},
                "meta": {"resume_hash": hashlib.sha256(data).hexdigest()}}

    def score_candidate(self, filename, data, profile):
        return self._result(data)

    def analyze(self, filename, data, job_description):
        return self._result(data)


@pytest.fixture()
def client(tmp_path):
    app = create_app(pipeline=FakePipeline(), database_url=f"sqlite:///{tmp_path / 'test.db'}",
                     secret_key="test-secret-key-that-is-long-enough-123456")
    with TestClient(app) as test_client:
        yield test_client


def sign_up(client, email, role, name="Test User"):
    response = client.post("/auth/register", json={"name": name, "email": email,
                                                   "password": "password123", "role": role})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def post_job(client, headers, title="Python Developer"):
    response = client.post("/jobs", data={"title": title, "description": JOB_TEXT}, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["id"]


def cv(data=CV_BYTES, name="jane.txt"):
    return {"resume": (name, data, "text/plain")}


def apply(client, headers, job_id, consent="true", data=CV_BYTES):
    return client.post(f"/open-jobs/{job_id}/apply", files=cv(data), data={"consent": consent}, headers=headers)


@pytest.fixture()
def people(client):
    return {"recruiter": sign_up(client, "rec@example.com", "recruiter", "Rita Recruiter"),
            "other_recruiter": sign_up(client, "rec2@example.com", "recruiter"),
            "candidate": sign_up(client, "cand@example.com", "candidate", "Cara Candidate"),
            "other_candidate": sign_up(client, "cand2@example.com", "candidate")}


def test_new_jobs_are_open_and_listed_for_candidates(client, people):
    job_id = post_job(client, people["recruiter"])
    jobs = client.get("/open-jobs", headers=people["candidate"]).json()
    assert [j["id"] for j in jobs] == [job_id]
    assert jobs[0]["recruiter"] == "Rita Recruiter" and jobs[0]["applied"] is False
    detail = client.get(f"/open-jobs/{job_id}", headers=people["candidate"]).json()
    assert detail["is_open"] is True and detail["application"] is None


def test_recruiters_cannot_use_candidate_pages(client, people):
    assert client.get("/open-jobs", headers=people["recruiter"]).status_code == 403


def test_closed_jobs_are_hidden(client, people):
    job_id = post_job(client, people["recruiter"])
    response = client.patch(f"/jobs/{job_id}/status", json={"is_open": False}, headers=people["recruiter"])
    assert response.status_code == 200 and response.json()["is_open"] is False
    assert client.get("/open-jobs", headers=people["candidate"]).json() == []
    assert client.get(f"/open-jobs/{job_id}", headers=people["candidate"]).status_code == 404
    assert apply(client, people["candidate"], job_id).status_code == 404


def test_only_the_owner_can_open_or_close_a_job(client, people):
    job_id = post_job(client, people["recruiter"])
    response = client.patch(f"/jobs/{job_id}/status", json={"is_open": False}, headers=people["other_recruiter"])
    assert response.status_code == 404


def test_check_is_private_and_linked_to_the_job(client, people):
    job_id = post_job(client, people["recruiter"])
    response = client.post(f"/open-jobs/{job_id}/check", files=cv(), headers=people["candidate"])
    assert response.status_code == 200, response.text
    check = client.get(f"/me/checks/{response.json()['id']}", headers=people["candidate"]).json()
    assert check["job_id"] == job_id and check["job_title"] == "Python Developer"
    ranking = client.get(f"/jobs/{job_id}/ranking", headers=people["recruiter"]).json()
    assert ranking["candidates"] == []  # a check alone is never sent to the recruiter


def test_apply_needs_consent(client, people):
    job_id = post_job(client, people["recruiter"])
    response = apply(client, people["candidate"], job_id, consent="false")
    assert response.status_code == 400 and "agree" in response.json()["detail"]


def test_bad_file_is_rejected_and_not_stored(client, people):
    job_id = post_job(client, people["recruiter"])
    assert apply(client, people["candidate"], job_id, data=b"bad").status_code == 400
    assert client.get(f"/jobs/{job_id}/ranking", headers=people["recruiter"]).json()["candidates"] == []


def test_apply_once_and_recruiter_sees_the_applicant(client, people):
    job_id = post_job(client, people["recruiter"])
    response = apply(client, people["candidate"], job_id)
    assert response.status_code == 200, response.text
    assert apply(client, people["candidate"], job_id).status_code == 409  # only one application per job

    row = client.get(f"/jobs/{job_id}/ranking", headers=people["recruiter"]).json()["candidates"][0]
    assert row["source"] == "applied" and row["applicant_name"] == "Cara Candidate"
    detail = client.get(f"/candidates/{row['candidate_id']}", headers=people["recruiter"]).json()
    assert detail["applicant"] == {"name": "Cara Candidate", "email": "cand@example.com"}
    assert detail["has_file"] is True
    jobs = client.get("/jobs", headers=people["recruiter"]).json()
    assert jobs[0]["applicant_count"] == 1

    mine = client.get("/me/applications", headers=people["candidate"]).json()
    assert [a["job_id"] for a in mine] == [job_id]
    assert client.get("/open-jobs", headers=people["candidate"]).json()[0]["applied"] is True
    assert client.get("/me/applications", headers=people["other_candidate"]).json() == []


def test_applicant_can_still_see_a_job_after_it_closes(client, people):
    job_id = post_job(client, people["recruiter"])
    apply(client, people["candidate"], job_id)
    client.patch(f"/jobs/{job_id}/status", json={"is_open": False}, headers=people["recruiter"])
    detail = client.get(f"/open-jobs/{job_id}", headers=people["candidate"]).json()
    assert detail["is_open"] is False and detail["application"] is not None


def test_only_the_job_owner_can_download_the_cv(client, people):
    job_id = post_job(client, people["recruiter"])
    candidate_id = apply(client, people["candidate"], job_id).json()["application_id"]
    url = f"/candidates/{candidate_id}/file"
    response = client.get(url, headers=people["recruiter"])
    assert response.status_code == 200 and response.content == CV_BYTES
    assert "jane.txt" in response.headers["content-disposition"]
    assert client.get(url, headers=people["other_recruiter"]).status_code == 404
    assert client.get(url, headers=people["candidate"]).status_code == 403
    assert client.get(url).status_code == 401


def test_recruiter_uploads_never_store_the_file(client, people):
    job_id = post_job(client, people["recruiter"])
    upload = client.post(f"/jobs/{job_id}/candidates", files=[("files", ("cv.txt", CV_BYTES, "text/plain"))],
                         headers=people["recruiter"]).json()
    candidate_id = upload["results"][0]["candidate_id"]
    detail = client.get(f"/candidates/{candidate_id}", headers=people["recruiter"]).json()
    assert detail["source"] == "upload" and detail["has_file"] is False and detail["applicant"] is None
    assert client.get(f"/candidates/{candidate_id}/file", headers=people["recruiter"]).status_code == 404


def test_deleting_an_applicant_deletes_the_file(client, people):
    job_id = post_job(client, people["recruiter"])
    candidate_id = apply(client, people["candidate"], job_id).json()["application_id"]
    assert client.delete(f"/candidates/{candidate_id}", headers=people["recruiter"]).status_code == 200
    assert client.get(f"/candidates/{candidate_id}/file", headers=people["recruiter"]).status_code == 404
    assert client.get("/me/applications", headers=people["candidate"]).json() == []
