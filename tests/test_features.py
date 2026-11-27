"""Unit tests for feature engineering, using a simple stand-in for the skill normalizer."""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.features.build_features import build_features, experience_years
from hyrion.features.feature_schema import FEATURE_NAMES


class FakeNormalizer:
    """Every skill maps to itself (lowercased); enough to test the feature logic."""
    def normalize(self, raw):
        key = raw.lower().strip()
        return [{"canonical_id": "x:" + key, "canonical_name": key, "method": "exact", "source": "x"}]


def role(title, start, end, skills=()):
    return {"title": title, "organization": None, "start": start, "end": end, "skills_used": list(skills), "evidence": "x"}


CANDIDATE = {
    "headline": "QA engineer",
    "skills": [{"name": "Python", "evidence": "x"}, {"name": "Selenium", "evidence": "x"}],
    "education": [{"degree_level": "bachelor", "field_of_study": "Computer Science", "institution": None,
                   "graduation_year": 2018, "evidence": "x"}],
    "experience": [role("QA Engineer", "2019-01", "2020-12", ["Selenium"]), role("Test Lead", "2020-06", "2021-06")],
    "certifications": [{"name": "ISTQB Foundation", "issuer": None, "year": None, "evidence": "x"}],
    "projects": [],
}
JOB = {
    "job_title": "QA Engineer",
    "required_skills": [{"name": n, "evidence": "x"} for n in ["Python", "Selenium", "Java"]],
    "preferred_skills": [],
    "min_years_experience": 5.0,
    "required_degree_level": "master",
    "preferred_fields_of_study": ["Computer Science"],
    "required_certifications": ["ISTQB"],
}


def test_overlapping_roles_are_merged():
    # Jan 2019 - Jun 2021 = 29 months, not 24 + 12
    assert experience_years(CANDIDATE["experience"]) == round(29 / 12, 2)


def test_present_uses_reference_date():
    assert experience_years([role("Dev", "2023-06", "present")], reference=(2024, 6)) == 1.0


def test_features_follow_schema_and_values():
    features, details = build_features(CANDIDATE, JOB, FakeNormalizer())
    assert list(features) == FEATURE_NAMES
    assert abs(features["req_skill_coverage"] - 2 / 3) < 1e-9
    assert details["missing_required"] == ["java"]
    assert features["exp_gap_years"] == round(5.0 - 29 / 12, 2) or abs(features["exp_gap_years"] - (5.0 - round(29 / 12, 2))) < 1e-9
    assert features["degree_gap"] == 1.0 and features["meets_degree_requirement"] == 0.0
    assert features["field_match"] == 1.0
    assert features["cert_match_count"] == 1.0
    assert features["title_similarity"] == 1.0


def test_missing_requirements_stay_nan():
    job = {**JOB, "min_years_experience": None, "preferred_fields_of_study": [], "required_certifications": []}
    features, _ = build_features(CANDIDATE, job, FakeNormalizer())
    for name in ["exp_gap_years", "meets_exp_requirement", "field_match", "cert_match_count"]:
        assert math.isnan(features[name]), name