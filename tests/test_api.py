"""API tests with a fake pipeline (no LLM calls, no tokens used)."""
import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.main import create_app
from hyrion.ingestion.readers import read_document


class FakePipeline:
    def info(self):
        return {"model_loaded": True, "feature_version": "test"}

    def analyze(self, filename, data, job_description):
        text = read_document(filename, data)  # real file checks
        return {"score": 0.5, "resume_words": len(text.split())}


client = TestClient(create_app(pipeline=FakePipeline()))
RESUME = ("QA Engineer at Example Ltd, 2019 - 2022. Selenium, Java and SQL test automation. " * 5).encode()
JOB = "We are hiring a QA engineer with Selenium and Java experience. " * 4


def test_health():
    response = client.get("/health")
    assert response.status_code == 200 and response.json()["status"] == "ok"


def test_analyze_returns_result():
    response = client.post("/analyze", files={"resume": ("cv.txt", RESUME, "text/plain")},
                           data={"job_description": JOB})
    assert response.status_code == 200 and response.json()["score"] == 0.5


def test_bad_file_type_returns_400():
    response = client.post("/analyze", files={"resume": ("cv.exe", b"abc", "application/octet-stream")},
                           data={"job_description": JOB})
    assert response.status_code == 400 and "Unsupported" in response.json()["detail"]


def test_missing_job_description_returns_422():
    response = client.post("/analyze", files={"resume": ("cv.txt", RESUME, "text/plain")})
    assert response.status_code == 422