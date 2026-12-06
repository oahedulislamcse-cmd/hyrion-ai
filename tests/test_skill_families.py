"""Tests for skill families and soft-skill detection."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyrion.features.build_features import _is_matched  # noqa: E402
from hyrion.features.skill_families import family_match, is_soft_skill  # noqa: E402


def test_general_requirement_met_by_specific_skill():
    assert family_match("Relational databases", ["PostgreSQL"])
    assert family_match("SQL", ["MySQL"])
    assert family_match("Version control", ["Git"])


def test_specific_requirement_not_met_by_sibling():
    assert not family_match("PostgreSQL", ["MySQL"])   # siblings are not equal
    assert not family_match("Java", ["Python"])        # not a family name at all


def test_soft_skills_detected():
    assert is_soft_skill("Excellent communication skills (verbal and in writing)")
    assert is_soft_skill("Strong problem-solving ability")
    assert not is_soft_skill("Python")
    assert not is_soft_skill("Kubernetes")


def test_is_matched_uses_families():
    candidate = {"esco:pg": "PostgreSQL", "esco:py": "Python"}
    assert _is_matched("raw:relational databases", "Relational databases", candidate)
    assert not _is_matched("raw:kubernetes", "Kubernetes", candidate)