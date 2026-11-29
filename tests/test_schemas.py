"""Unit tests for the extraction schemas."""
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.extraction.schemas import CandidateProfile, JobProfile, Role

VALID_CANDIDATE = {
    "headline": "QA automation engineer",
    "skills": [{"name": "Selenium WebDriver", "evidence": "Hybrid driven framework in WebDriver"}],
    "education": [{
        "degree_level": "bachelor", "field_of_study": "Computer Science",
        "institution": "Example University", "graduation_year": 2018,
        "evidence": "B.Sc. in Computer Science",
    }],
    "experience": [{
        "title": "QA Engineer", "organization": "Example Ltd", "start": "2019-03",
        "end": "Present", "skills_used": ["Selenium"], "evidence": "QA Engineer, Example Ltd",
    }],
    "certifications": [],
    "projects": [],
}


def test_valid_candidate_parses():
    profile = CandidateProfile.model_validate(VALID_CANDIDATE)
    assert profile.experience[0].end == "present"  # 'Present' normalized


def test_degree_names_are_normalized():
    for raw, expected in [("associate", "diploma"), ("BSc", "bachelor"), ("Masters", "master"), ("something odd", "unknown")]:
        data = {**VALID_CANDIDATE, "education": [{**VALID_CANDIDATE["education"][0], "degree_level": raw}]}
        assert CandidateProfile.model_validate(data).education[0].degree_level == expected


def test_missing_list_field_is_filled():
    data = {key: value for key, value in VALID_CANDIDATE.items() if key != "projects"}
    assert CandidateProfile.model_validate(data).projects == []


def test_extra_field_rejected():
    with pytest.raises(ValidationError):
        CandidateProfile.model_validate({**VALID_CANDIDATE, "email": "someone@example.com"})


def test_unparseable_date_becomes_null():
    role = Role.model_validate({**VALID_CANDIDATE["experience"][0], "start": "March of 2019"})
    assert role.start is None


def test_negative_experience_rejected():
    with pytest.raises(ValidationError):
        JobProfile.model_validate({
            "job_title": "Data Analyst", "required_skills": [], "preferred_skills": [],
            "min_years_experience": -2, "required_degree_level": "bachelor",
            "preferred_fields_of_study": [], "required_certifications": [],
        })


def test_no_personal_fields_in_candidate_schema():
    fields = set(CandidateProfile.model_json_schema()["properties"])
    assert not fields & {"name", "email", "phone", "gender", "age", "address"}