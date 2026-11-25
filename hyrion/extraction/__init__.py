"""Structured output schemas for LLM extraction (resume -> CandidateProfile, job -> JobProfile).

Rules:
- No personal identifiers (name, email, phone, gender, age) in these schemas.
- Every extracted item carries an 'evidence' quote copied from the source text.
- The LLM extracts dates; Python computes years of experience later.
"""
import re
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

SCHEMA_VERSION = "1.0"

DegreeLevel = Literal["none", "high_school", "diploma", "bachelor", "master", "phd", "unknown"]

_DATE_PATTERN = re.compile(r"^\d{4}(-(0[1-9]|1[0-2]))?$")
_PRESENT_WORDS = {"present", "current", "now", "till date", "to date", "ongoing"}


class _Strict(BaseModel):
    """Base class: reject any field that is not in the schema."""
    model_config = ConfigDict(extra="forbid")


class Skill(_Strict):
    name: str = Field(description="Skill exactly as written in the text, e.g. 'React.js'")
    evidence: str = Field(description="Short exact quote from the text that shows this skill")


class Education(_Strict):
    degree_level: DegreeLevel = Field(description="Highest level of this qualification")
    field_of_study: Optional[str] = Field(description="e.g. 'Computer Science', or null")
    institution: Optional[str] = Field(description="Kept for display only; never a model feature")
    graduation_year: Optional[int] = Field(description="Four-digit year, or null")
    evidence: str = Field(description="Short exact quote from the text")

    @field_validator("graduation_year")
    @classmethod
    def plausible_year(cls, year: Optional[int]) -> Optional[int]:
        return year if year is None or 1950 <= year <= 2035 else None


class Role(_Strict):
    title: str = Field(description="Job title as written")
    organization: Optional[str] = Field(description="Employer name, or null")
    start: Optional[str] = Field(description="'YYYY-MM' or 'YYYY', or null if unknown")
    end: Optional[str] = Field(description="'YYYY-MM', 'YYYY', 'present', or null if unknown")
    skills_used: List[str] = Field(description="Skills mentioned for this role; empty list if none")
    evidence: str = Field(description="Short exact quote from the text")

    @field_validator("start", "end")
    @classmethod
    def normalize_date(cls, value: Optional[str]) -> Optional[str]:
        """Accept 'YYYY', 'YYYY-MM' or 'present'; turn anything else into null."""
        if value is None:
            return None
        cleaned = value.strip().lower()
        if cleaned in _PRESENT_WORDS:
            return "present"
        return cleaned if _DATE_PATTERN.match(cleaned) else None


class Certification(_Strict):
    name: str
    issuer: Optional[str]
    year: Optional[int]
    evidence: str


class Project(_Strict):
    name: str
    technologies: List[str] = Field(description="Technologies used; empty list if none")
    evidence: str


class CandidateProfile(_Strict):
    """What the candidate HAS. Contains no personal identifiers by design."""
    headline: Optional[str] = Field(description="One-line professional summary, or null")
    skills: List[Skill]
    education: List[Education]
    experience: List[Role]
    certifications: List[Certification]
    projects: List[Project]


class JobProfile(_Strict):
    """What the job REQUIRES."""
    job_title: Optional[str]
    required_skills: List[Skill] = Field(description="Skills stated as required/must-have")
    preferred_skills: List[Skill] = Field(description="Skills stated as preferred/nice-to-have")
    min_years_experience: Optional[float] = Field(ge=0, le=40, description="Minimum years required, or null")
    required_degree_level: DegreeLevel
    preferred_fields_of_study: List[str]
    required_certifications: List[str]