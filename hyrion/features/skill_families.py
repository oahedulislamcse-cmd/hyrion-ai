"""Skill families and soft-skill detection for fairer skill matching.

1. Families: a GENERAL requirement (e.g. "SQL", "relational databases", "version control") is met by
   any SPECIFIC skill of its family (e.g. PostgreSQL, MySQL, Git). Never the reverse: a job asking
   for PostgreSQL is not met by MySQL.
2. Soft skills: phrases such as "excellent communication skills" are rarely listed as skills on a CV,
   so they are left out of skill matching on both sides.

Family file: configs/skill_families.csv with columns parent,member (case-insensitive).
"""
import csv
from functools import lru_cache
from pathlib import Path

from hyrion.extraction.rag.normalizer import clean_skill_name

FAMILY_FILE = Path(__file__).resolve().parents[2] / "configs" / "skill_families.csv"

SOFT_SKILL_PHRASES = (
    "communication", "interpersonal", "team player", "teamwork", "collaboration", "leadership",
    "problem solving", "problem-solving", "critical thinking", "time management", "multitask",
    "multi-task", "organizational skills", "organisational skills", "attention to detail",
    "detail-oriented", "detail oriented", "work ethic", "self-motivated", "self motivated",
    "presentation skills", "adaptability", "positive attitude", "ability to work", "fast-paced",
)


def _key(name) -> str:
    cleaned = clean_skill_name(str(name or ""))
    return str(cleaned or name or "").strip().lower()


@lru_cache(maxsize=1)
def load_families(path: str = str(FAMILY_FILE)) -> dict:
    """parent key -> frozenset of member keys (each family also contains its parent)."""
    families: dict = {}
    with open(path, encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            parent, member = row["parent"].strip().lower(), row["member"].strip().lower()
            if parent and member:
                families.setdefault(parent, {parent}).add(member)
    return {parent: frozenset(members) for parent, members in families.items()}


def family_match(job_skill_name: str, candidate_names) -> bool:
    """True if the job skill is a general family name and the candidate has one of its members."""
    families = load_families()
    members = families.get(_key(job_skill_name)) or families.get(str(job_skill_name).strip().lower())
    if not members:
        return False
    return any(_key(name) in members or str(name).strip().lower() in members for name in candidate_names)


def is_soft_skill(name) -> bool:
    text = str(name or "").lower()
    return any(phrase in text for phrase in SOFT_SKILL_PHRASES)