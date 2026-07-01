"""
Canonical internal data model.

Every extractor (CSV, GitHub, ...) converts its raw source data into a
RawFieldValue for each field it can supply. The merge stage then combines
RawFieldValues from multiple sources into one CanonicalRecord per candidate.

Keeping "value" and "where it came from" bundled together from the very
start is what makes provenance and confidence possible later, without
having to reverse-engineer where a field came from after the fact.
"""

from dataclasses import dataclass, field
from typing import Any, Optional


# Priority order used by merge.py when two sources disagree on a field.
# Lower index = higher priority (wins conflicts).
SOURCE_PRIORITY = {
    "csv": 0,      # recruiter-verified contact info -> most trusted for contact fields
    "github": 1,   # candidate self-reported / derived -> most trusted for skills/bio
}

# Base confidence per source type, before any agreement bonus/penalty.
BASE_CONFIDENCE = {
    "csv": 0.75,
    "github": 0.65,
}


@dataclass
class RawFieldValue:
    """A single field value as reported by a single source."""
    value: Any
    source_type: str          # "csv" | "github"
    source_id: str            # e.g. filename+row, or github username
    method: str = "direct"    # how it was obtained, e.g. "direct", "derived", "api"


@dataclass
class CanonicalRecord:
    """
    One fully-merged candidate profile. This mirrors the assignment's
    default output schema. Extra internal-only fields (like the raw
    per-field source list) are kept alongside so provenance/confidence
    can be computed and later projected away if not requested.
    """
    candidate_id: str
    full_name: Optional[str] = None
    emails: list = field(default_factory=list)
    phones: list = field(default_factory=list)
    location: dict = field(default_factory=lambda: {"city": None, "region": None, "country": None})
    links: dict = field(default_factory=lambda: {"linkedin": None, "github": None, "portfolio": None, "other": []})
    headline: Optional[str] = None
    years_experience: Optional[float] = None
    skills: list = field(default_factory=list)        # [{name, confidence, sources[]}]
    experience: list = field(default_factory=list)     # [{company, title, start, end, summary}]
    education: list = field(default_factory=list)      # [{institution, degree, field, end_year}]
    provenance: list = field(default_factory=list)     # [{field, source, method}]
    overall_confidence: Optional[float] = None

    def to_dict(self) -> dict:
        return {
            "candidate_id": self.candidate_id,
            "full_name": self.full_name,
            "emails": self.emails,
            "phones": self.phones,
            "location": self.location,
            "links": self.links,
            "headline": self.headline,
            "years_experience": self.years_experience,
            "skills": self.skills,
            "experience": self.experience,
            "education": self.education,
            "provenance": self.provenance,
            "overall_confidence": self.overall_confidence,
        }
