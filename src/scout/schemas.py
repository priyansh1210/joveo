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
PayPeriod = Literal["annual", "monthly", "hourly"]


# --------------------------------------------------------------------------- intake / clarify


class HiringRequest(BaseModel):
    """The hiring request, normalised. Fields stay null when the user hasn't said."""

    role: str | None = Field(
        None, description="Job title or role as specific as the user stated it, in Title Case, e.g. 'Data Analyst'."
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
    pay_period: PayPeriod | None = Field(
        None, description="Pay period the user wants pay shown in, if stated (e.g. 'per month' -> monthly)."
    )
    notes: str | None = Field(None, description="Any other constraint the user gave (industry, skills, etc.).")

    @field_validator("country_code")
    @classmethod
    def _lower(cls, v: str | None) -> str | None:
        return v.strip().lower() if v else v

    @field_validator("currency")
    @classmethod
    def _iso_currency(cls, v: str | None) -> str | None:
        """Keep only ISO codes like 'USD': a word like 'rupees' would be saved as a preference and reused."""
        v = (v or "").strip().upper()
        return v if len(v) == 3 and v.isalpha() else None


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


# --------------------------------------------------------------------------- analysis (LLM output)


class PostingSkills(BaseModel):
    posting_id: str = Field(description="The id of the posting exactly as given.")
    skills: list[str] = Field(
        description="Skills, tools and qualifications the posting explicitly asks for, by their standard name "
        "(e.g. 'PostgreSQL', not 'Postgres'). Only what the text states; empty if it states none."
    )


class BatchSkills(BaseModel):
    """Skills extracted from one batch of postings."""

    postings: list[PostingSkills]


class SkillCandidates(BaseModel):
    """Skills worth measuring across the full text of every matching posting."""

    skills: list[str] = Field(
        description="Up to 12 skills, tools or qualifications employers most often require for this role, "
        "by standard name, 1-3 words each, as they would be written in a job ad (e.g. 'SQL', 'Power BI')."
    )


# --------------------------------------------------------------------------- analysis (computed in Python)

Confidence = Literal["High", "Medium", "Low"]
OutlookLabel = Literal["Favourable", "Competitive", "Hard to fill"]
DemandLevel = Literal["High", "Moderate", "Low"]
EvidenceLevel = Literal["Strong", "Moderate", "Limited"]


class Count(BaseModel):
    name: str
    count: int
    share: float  # of the postings it was counted over


class PayPoint(BaseModel):
    """One salary behind the pay statistics: which posting, how its figures were read, and the value used."""

    posting_id: str
    read_as: PayPeriod  # the period its published figures were read in; hourly and monthly are converted
    value: float  # the posting's midpoint, in the brief's currency and period


class SalaryStats(BaseModel):
    """Pay disclosed by employers, normalised to one currency and one period. Adzuna estimates are excluded."""

    currency: str
    period: PayPeriod = "annual"
    disclosed: int  # postings whose employer published pay
    share_disclosed: float  # disclosed / relevant postings
    n: int  # disclosed postings usable for the statistics (disclosed minus inconsistent)
    median: float | None = None
    p25: float | None = None
    p75: float | None = None
    predicted_excluded: int = 0  # postings with only an Adzuna-estimated salary: not counted as disclosed
    converted: dict[str, int] = Field(default_factory=dict)  # e.g. {"hourly": 12} postings read as hourly pay
    inconsistent_excluded: int = 0  # min and max read as different periods (e.g. 37 and 25,949): unusable
    outliers_excluded: int = 0  # below a quarter or above 4x the median (e.g. a 'USD 2,000' founding role)
    unreadable_excluded: int = 0  # disclosed, but in a feed whose figures match no pay period (markets.UNREADABLE_PAY)
    too_low_excluded: int = 0  # yearly figure below any real yearly pay (markets.ANNUAL_ONLY), e.g. 864 INR
    points: list[PayPoint] = Field(default_factory=list)  # exactly the n salaries behind median, p25 and p75


class MarketCounts(BaseModel):
    """Counts from the jobs API's full index, not from our fetched sample: volume, recency and skills."""

    title: str  # postings whose title contains these words form the base
    base: int  # postings matching the title (same location and date window)
    last_7_days: int | None = None  # of `base`, published in the last 7 days
    last_14_days: int | None = None
    skills: list[Count] = Field(default_factory=list)  # count = ads whose full text has the phrase; share = /base
    evidence: dict[str, list[str]] = Field(default_factory=dict)  # skill -> up to 20 matching posting ids
    model_proposed: bool = True  # False: the LLM could not suggest skills, so only snippet skills were measured
    # Asked only when the request names a work arrangement: ads whose full text mentions 'remote' / 'hybrid'
    work_mode: list[Count] = Field(default_factory=list)
    work_mode_evidence: list[str] = Field(default_factory=list)  # up to 20 matching posting ids per phrase


class MarketStats(BaseModel):
    market_postings: int  # demand volume: the larger of the jobs API's title count and our relevant sample
    relevant: int  # relevant postings in our sample (the plan fetches a sample, not every posting)
    analysed: int  # postings whose skills were extracted (most recent first; failed batches not counted)
    total_available: int | None  # the API's own count for the main query
    window_days: int
    recency: dict[str, int]  # in our sample: "last_7_days", "last_14_days", "last_30_days", "undated"
    share_last_7_days: float  # share of the market published in the last 7 days (API counts when available)
    distinct_employers: int
    top_employers: list[Count]
    top_titles: list[Count]
    salary: SalaryStats
    skills: list[Count]  # headline skill demand: full-text counts when available, else snippet counts
    skills_basis: str  # how `skills` was counted, stated in the brief
    snippet_skills: list[Count]  # skills extracted by the LLM from the snippets (counted once per posting)
    skill_coverage: int  # analysed postings with at least one extracted skill


class Fact(BaseModel):
    """One verified, numbered finding. Insights may only use numbers that appear in their facts."""

    id: str
    text: str
    postings: int  # how many postings this fact rests on
    confidence: Confidence
    evidence: list[str] = Field(default_factory=list)  # posting ids (first 25)


# --------------------------------------------------------------------------- brief


class DraftInsight(BaseModel):
    fact_ids: list[str] = Field(description="1-3 ids from FACTS that this insight is based on.")
    statement: str = Field(description="One sentence for a hiring client. Use only numbers from those facts.")


class BriefDraft(BaseModel):
    """What the model writes. Every number it uses must already be in FACTS."""

    summary: str = Field(description="2-3 sentences on this role's market in this location, numbers from FACTS only.")
    insights: list[DraftInsight] = Field(
        description="1-7 insights, never more than the number of facts, most decision-relevant first."
    )
    recommended_title: str = Field(description="The job title to advertise, chosen from TOP TITLES or the role.")
    outlook_reason: str = Field(description="One line explaining the given hiring outlook using the FACTS.")


class Insight(BaseModel):
    statement: str
    confidence: Confidence
    postings: int
    fact_ids: list[str]


class Recommendations(BaseModel):
    job_title: str
    title_reason: str
    salary_band: str | None  # middle 50% of disclosed pay, e.g. "INR 8,00,000 - 12,00,000 per year"
    top_skills: list[str]


class HiringOutlook(BaseModel):
    label: OutlookLabel
    reason: str
    confidence: Confidence
    factors: list[str]  # the scored signals behind the label
    # Shown beside the label, so "Hard to fill" from 5 ads reads as "Low demand, Limited evidence", not a verdict.
    # None only in briefs saved before these fields existed.
    demand: DemandLevel | None = None  # employer demand: postings per 30 days, same thresholds as the rubric
    evidence: EvidenceLevel | None = None  # how much the label rests on: relevant postings, and whether broadened


class RunNotes(BaseModel):
    questions_and_answers: list[QAPair]
    fetch_attempts: int
    searches: list[SearchCall]
    postings_fetched: int
    duplicates_removed: int
    postings_relevant: int
    postings_analysed: int
    assumptions: list[str]
    errors: list[str]
    data_source: str = "Adzuna jobs API (live postings)"


class Source(BaseModel):
    """One relevant posting behind the brief: the evidence a client can open and check."""

    id: str
    title: str
    company: str | None
    location: str | None
    posted: str | None  # YYYY-MM-DD
    pay: str | None  # as published, e.g. "INR 700,000-1,500,000"; None if not disclosed
    url: str | None


class MarketBrief(BaseModel):
    role: str
    location: str
    generated_on: str
    summary: str
    insights: list[Insight]
    recommendations: Recommendations
    outlook: HiringOutlook
    facts: list[Fact]
    stats: MarketStats
    run_notes: RunNotes
    sources: list[Source]  # every relevant posting (newest first): fact evidence ids point here
