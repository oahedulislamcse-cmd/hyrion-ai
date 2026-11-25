"""Unit tests for the evidence (hallucination) check."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.extraction.evidence import check_evidence
from hyrion.extraction.schemas import JobProfile

SOURCE = "Expertise in the following:\n- JavaScript\n- HTML\n- Entity Framework\n- C#\nCloud experience is a plus."

def make_job(skills):
    return JobProfile.model_validate({
        "job_title": "Engineer",
        "required_skills": [{"name": name, "evidence": quote} for name, quote in skills],
        "preferred_skills": [], "min_years_experience": None, "required_degree_level": "unknown",
        "preferred_fields_of_study": [], "required_certifications": [],
    })


def test_exact_quote_is_kept():
    _, report = check_evidence(make_job([("JavaScript", "JavaScript")]), SOURCE)
    assert report["kept_by_quote"] == 1


def test_stitched_quote_kept_because_name_is_in_text():
    job = make_job([("Entity Framework", "Expertise in the following: JavaScript, Entity Framework")])
    _, report = check_evidence(job, SOURCE)
    assert report["kept_by_name"] == 1 and not report["dropped"]


def test_invented_skill_is_dropped():
    job, report = check_evidence(make_job([("Kubernetes", "Kubernetes")]), SOURCE)
    assert len(report["dropped"]) == 1 and job.required_skills == []


def test_short_name_needs_whole_word():
    _, report = check_evidence(make_job([("C", "C language")]), SOURCE)
    assert len(report["dropped"]) == 1  # 'C' must not match inside 'Cloud' or 'C#'