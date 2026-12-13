"""The graph's typed state: every field, who writes it and why.

Fields annotated with a reducer (`operator.add`, `merge_dicts`) are *accumulated* across node runs
instead of overwritten: e.g. each fetch attempt adds postings, and each pause adds Q&A pairs.
"""

from __future__ import annotations

import operator
from typing import Annotated, TypedDict

from scout.schemas import (
    ClarityAssessment,
    Count,
    Fact,
    HiringRequest,
    MarketBrief,
    MarketCounts,
    MarketStats,
    Posting,
    QAPair,
    SearchCall,
    SearchPlan,
)


def merge_dicts(left: dict | None, right: dict | None) -> dict:
    """Reducer: union of two dicts keyed by posting id. Re-fetching a posting never duplicates it, and each
    parallel analyse_batch branch adds its own postings' skills without overwriting the others."""
    return {**(left or {}), **(right or {})}


class ScoutState(TypedDict, total=False):
    # --- input ---
    raw_request: str  # the user's request exactly as typed, e.g. "Engineer, Texas"
    preferences: dict[str, str]  # load_preferences: saved from earlier runs (Store), e.g. {"pay_period": "monthly"}

    # --- intake & clarification (Steps 1-2) ---
    request: HiringRequest  # intake: the request normalised into fields
    clarity: ClarityAssessment  # assess_clarity: is it clear? what to ask?
    clarification_rounds: int  # clarify: how many times we paused (capped by settings.max_clarify_rounds)
    qa_log: Annotated[list[QAPair], operator.add]  # clarify: every question asked and the answer given

    # --- search (Step 3) ---
    plan: SearchPlan  # plan_search / broaden_search: the current search plan
    fetch_attempts: int  # fetch_postings: 1 = first fetch, 2-3 = broadened retries
    search_log: Annotated[list[SearchCall], operator.add]  # fetch_postings: audit of every tool call
    postings: Annotated[dict[str, Posting], merge_dicts]  # fetch_postings: all postings, deduped by id
    relevant_ids: list[str]  # clean_postings: ids that survived near-duplicate removal + relevance filter
    first_relevant_ids: list[str]  # clean_postings, attempt 1 only: relevant postings of the search as requested
    duplicates_removed: int  # clean_postings: reposts dropped (same title + company + location)
    left_out: dict[str, list[Count]]  # clean_postings (last pass): dropped titles by reason ('job', 'level')

    # --- analysis & brief (Steps 4-5) ---
    skills: Annotated[dict[str, list[str]], merge_dicts]  # analyse_batch (parallel): posting id -> skills
    market_counts: MarketCounts  # measure_market: skills counted by the jobs API across full ad texts
    stats: MarketStats  # aggregate: every number in the brief, computed in Python
    facts: list[Fact]  # aggregate: numbered findings the brief writer may cite, each with its posting count
    brief: MarketBrief  # write_brief: the final, validated brief

    # --- run notes (feed the brief) ---
    assumptions: Annotated[list[str], operator.add]  # any node: assumptions made on the user's behalf
    errors: Annotated[list[str], operator.add]  # any node: recoverable failures, reported, never raised
