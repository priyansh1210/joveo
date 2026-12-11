"""The graph's routing decisions: pure functions of state + settings, so each is unit-tested on its own."""

from __future__ import annotations

from langgraph.runtime import Runtime

from scout.context import ScoutContext
from scout.markets import is_supported
from scout.state import ScoutState


def after_clarity(state: ScoutState, runtime: Runtime[ScoutContext]) -> str:
    """Decision 1, 'Request clear?': pause to ask, or go plan. Capped so a vague user can't loop forever."""
    if state["clarity"].is_clear:
        return "plan_search"
    if state.get("clarification_rounds", 0) < runtime.context.settings.max_clarify_rounds:
        return "clarify"
    request = state["request"]
    if not (request.role and request.location):
        return "done"  # out of questions and still nothing to research (assess_clarity recorded why)
    return "plan_search"  # plan_search records the assumptions we proceed on


def after_plan(state: ScoutState, runtime: Runtime[ScoutContext]) -> str:
    """No jobs data exists for this country: stop instead of searching the wrong market."""
    return "fetch_postings" if is_supported(state["plan"].country_code) else "done"


def after_clean(state: ScoutState, runtime: Runtime[ScoutContext]) -> str:
    """Decision 2, 'Enough postings?': broaden and fetch again at most `max_fetch_retries` times."""
    settings = runtime.context.settings
    if len(state.get("relevant_ids", [])) >= settings.min_relevant_postings:
        return "done"
    if state.get("fetch_attempts", 0) > settings.max_fetch_retries:  # 1 first fetch + N retries used up
        return "done"
    return "broaden_search"
