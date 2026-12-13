"""The graph's routing decisions: pure functions of state + settings, so each is unit-tested on its own."""

from __future__ import annotations

from langgraph.runtime import Runtime
from langgraph.types import Send

from scout.cleaning import no_data_arrived
from scout.context import ScoutContext
from scout.markets import is_supported
from scout.nodes.analyse import BATCH_SIZE, MAX_ANALYSED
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
    """No jobs data for this country: stop instead of searching the wrong market. Else show the plan first."""
    if not is_supported(state["plan"].country_code):
        return "done"
    return "review_plan" if runtime.context.review_plan else "fetch_postings"


def after_review(state: ScoutState, runtime: Runtime[ScoutContext]) -> str:
    """The user may have edited the country: check it again before any API call."""
    return "fetch_postings" if is_supported(state["plan"].country_code) else "done"


def after_clean(state: ScoutState, runtime: Runtime[ScoutContext]) -> str | list[Send]:
    """Decision 2, 'Enough postings?': broaden and fetch again at most `max_fetch_retries` times,
    then analyse whatever we have (the brief says when data is limited). If no search ever returned data,
    the jobs API was down: stop instead of writing a brief about a market nobody measured."""
    settings = runtime.context.settings
    enough = len(state.get("relevant_ids", [])) >= settings.min_relevant_postings
    retries_left = state.get("fetch_attempts", 0) <= settings.max_fetch_retries  # 1 first fetch + N retries
    if not enough and retries_left:
        return "broaden_search"
    if no_data_arrived(state.get("search_log", [])):
        return "done"  # an outage, not an empty market: no brief rather than one that misleads (errors say why)
    return dispatch_batches(state)


def dispatch_batches(state: ScoutState) -> str | list[Send]:
    """Fan out: one `Send` per batch of postings, so skill extraction runs in parallel branches.
    With no postings there is nothing to extract: go straight to aggregate."""
    ids = state.get("relevant_ids", [])[:MAX_ANALYSED]  # relevant_ids are sorted newest first
    if not ids:
        return "aggregate"
    postings = state["postings"]
    batches = [ids[i : i + BATCH_SIZE] for i in range(0, len(ids), BATCH_SIZE)]
    return [
        Send(
            "analyse_batch",
            {
                "postings": [postings[i] for i in b],
                "batch_no": n,
                "batches": len(batches),
                "role": state["request"].role,
            },
        )
        for n, b in enumerate(batches, 1)
    ]
