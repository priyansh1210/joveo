"""Pydantic models: what the LLM must return (structured output) and the data the graph carries.

Every model the LLM fills has field descriptions: they are sent to the model as part of the JSON schema,
so they double as precise, versioned instructions.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Seniority = Literal["intern", "junior", "mid", "senior", "lead", "any"]
WorkMode = Literal["onsite", "hybrid", "remote", "any"]


# --------------------------------------------------------------------------- intake / clarify


class HiringRequest(BaseModel):
    """The hiring request, normalised. Fields stay null when the user hasn't said."""

    role: str | None = Field(
        None, description="Job title or role as specific as the user stated it, e.g. 'Data Analyst'."
    )
    location: str | None = Field(
        None, description="City, region or country as the user stated it, e.g. 'Bangalore' or 'Texas'."
    )
    country_code: str | None = Field(
        None, description="Two-letter lowercase ISO country code the location is in, e.g. 'in' or 'us'."
    )
    seniority: Seniority | None = Field(None, description="Seniority level if stated or clearly implied.")
    work_mode: WorkMode | None = Field(None, description="On-site, hybrid or remote if stated.")
    currency: str | None = Field(None, description="ISO-4217 currency the user wants pay reported in, if stated.")
    notes: str | None = Field(None, description="Any other constraint the user gave (industry, skills, etc.).")

    @field_validator("country_code")
    @classmethod
    def _lower(cls, v: str | None) -> str | None:
        return v.strip().lower() if v else v


class ClarityAssessment(BaseModel):
    """Whether the request is specific enough to research, and what to ask if not."""

    is_clear: bool = Field(
        description="True only if the role maps to one job family and the location to one searchable area."
    )
    ambiguities: list[str] = Field(
        default_factory=list, description="Each concrete ambiguity, e.g. \"'Engineer' spans software, civil...\""
    )
    questions: list[str] = Field(
        default_factory=list,
        description="1-3 short, targeted questions that resolve the ambiguities. Empty when is_clear is true.",
    )
    assumptions_if_unanswered: list[str] = Field(
        default_factory=list,
        description="The sensible default you would assume for each ambiguity if the user cannot answer.",
    )

    @field_validator("questions")
    @classmethod
    def _at_most_three(cls, v: list[str]) -> list[str]:
        return [q.strip() for q in v if q and q.strip()][:3]


class QAPair(BaseModel):
    round: int
    question: str
    answer: str


# --------------------------------------------------------------------------- search


class SearchPlan(BaseModel):
    """How to search the jobs API for this request."""

    title_variants: list[str] = Field(
        description="2-5 job-title search strings employers actually use for this role, most common first."
    )
    location: str = Field(
        description="Location string for the jobs API 'where' field (city or region). Empty string = whole country."
    )
    country_code: str = Field(description="Two-letter lowercase country code of the jobs API endpoint to query.")
    max_days_old: int = Field(30, description="Only postings published within this many days (7-365).")
    target_postings: int = Field(200, description="How many postings to aim for in total (50-500).")
    relevance_keywords: list[str] = Field(
        description="Lowercase words; a posting title must contain at least one to count as relevant."
    )
    exclude_keywords: list[str] = Field(
        default_factory=list,
        description="Lowercase words that mark a title as a different job family (e.g. 'civil' for software).",
    )
    rationale: str = Field(description="One sentence on why this plan fits the request.")

    @field_validator("country_code")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("relevance_keywords", "exclude_keywords")
    @classmethod
    def _clean_keywords(cls, v: list[str]) -> list[str]:
        return sorted({k.strip().lower() for k in v if k and k.strip()})

    @field_validator("title_variants")
    @classmethod
    def _dedupe_titles(cls, v: list[str]) -> list[str]:
        seen: dict[str, str] = {}
        for t in v:
            if t and t.strip() and t.strip().lower() not in seen:
                seen[t.strip().lower()] = t.strip()
        return list(seen.values())[:6]


class Posting(BaseModel):
    """One job posting from the jobs API, normalised."""

    id: str
    title: str
    company: str | None = None
    location: str | None = None
    area: list[str] = Field(default_factory=list)
    created: datetime | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_is_predicted: bool = False  # Adzuna's own estimate, NOT pay disclosed by the employer
    contract_time: str | None = None
    contract_type: str | None = None
    category: str | None = None
    description: str = ""
    url: str | None = None
    query: str = ""  # the search string that found it


class SearchCall(BaseModel):
    """Audit record of one jobs-API tool call (feeds the run notes)."""

    attempt: int
    what: str
    where: str
    country: str
    max_days_old: int
    requested: int
    fetched: int = 0
    total_available: int | None = None
    pages: int = 0
    error: str | None = None


class SearchResult(BaseModel):
    postings: list[Posting] = Field(default_factory=list)
    total_available: int | None = None
    pages: int = 0
    error: str | None = None
