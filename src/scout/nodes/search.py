"""Step 3: plan the search, fetch postings via tool calling, clean them, and broaden when too few."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from langgraph.runtime import Runtime

from scout import prompts
from scout.cleaning import is_relevant, remove_near_duplicates
from scout.context import ScoutContext
from scout.llm import LLMError
from scout.markets import SUPPORTED_COUNTRIES, is_supported
from scout.schemas import HiringRequest, Posting, SearchCall, SearchPlan, SearchResult
from scout.state import ScoutState
from scout.tools.search_jobs import MAX_RESULTS_PER_QUERY, make_search_jobs_tool

MAX_TOOL_CALLS = 6  # per fetch attempt

log = logging.getLogger(__name__)


# --------------------------------------------------------------------------- plan


def _fallback_plan(request: HiringRequest) -> SearchPlan:
    role = request.role or "jobs"
    return SearchPlan(
        title_variants=[role],
        location=request.location or "",
        country_code=request.country_code or "",
        relevance_keywords=[],
        rationale="Deterministic fallback plan: the role exactly as given (LLM unavailable).",
    )


def _sanitise(plan: SearchPlan, request: HiringRequest) -> SearchPlan:
    """Clamp the model's numbers to sane ranges and make sure the user's own title is always searched."""
    variants = plan.title_variants or [request.role or "jobs"]
    if request.role and request.role.lower() not in {v.lower() for v in variants}:
        variants = [request.role, *variants]
    return plan.model_copy(
        update={
            "title_variants": variants[:6],
            "country_code": plan.country_code or (request.country_code or ""),
            "max_days_old": min(max(plan.max_days_old, 7), 365),
            "target_postings": min(max(plan.target_postings, 50), 500),
        }
    )


def plan_search(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict[str, Any]:
    """Draft the search plan (title variants, location, date range, target count)."""
    ctx = runtime.context
    request = state["request"]
    assumptions: list[str] = []
    errors: list[str] = []

    clarity = state.get("clarity")
    if clarity is not None and not clarity.is_clear:
        # We only get here unclear when the clarification cap was hit: proceed, but say so.
        rounds = state.get("clarification_rounds", 0)
        assumptions.append(
            f"The request was still ambiguous after {rounds} clarification round(s); proceeded on assumptions."
        )
        assumptions += clarity.assumptions_if_unanswered

    try:
        plan = ctx.llm.structured(SearchPlan, prompts.plan_messages(request, state.get("qa_log", []), ctx.today))
    except LLMError as exc:
        errors.append(f"plan_search: LLM unavailable, used a minimal plan ({exc})")
        plan = _fallback_plan(request)
    plan = _sanitise(plan, request)

    if not is_supported(plan.country_code):
        errors.append(
            f"No jobs data for '{request.location}': the jobs API covers only "
            f"{', '.join(name for name, _ in SUPPORTED_COUNTRIES.values())}."
        )
    return {"plan": plan, "assumptions": assumptions, "errors": errors}


# --------------------------------------------------------------------------- fetch


def _guard_args(args: dict[str, Any], plan: SearchPlan, per_query: int) -> dict[str, Any]:
    """The model chooses *what* to search; the plan stays authoritative for country and date range."""
    if str(args.get("country", "")).lower() != plan.country_code:
        log.info("tool call country %r overridden to plan country %r", args.get("country"), plan.country_code)
    try:
        max_results = int(args.get("max_results") or per_query)
    except (TypeError, ValueError):  # model output is untrusted: "about 100" must not crash the run
        max_results = per_query
    return {
        "what": str(args.get("what") or plan.title_variants[0]),
        "where": str(args.get("where", plan.location)),
        "country": plan.country_code,
        "max_days_old": plan.max_days_old,
        "max_results": max_results,
    }


def fetch_postings(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict[str, Any]:
    """Let the model call the search_jobs tool (it picks the queries), run the calls, and collect postings."""
    ctx = runtime.context
    plan = state["plan"]
    attempt = state.get("fetch_attempts", 0) + 1
    per_query = max(50, min(MAX_RESULTS_PER_QUERY, plan.target_postings // len(plan.title_variants)))
    tool = make_search_jobs_tool(ctx.jobs)
    errors: list[str] = []
    assumptions: list[str] = []

    try:
        ai = ctx.llm.with_tools([tool], prompts.fetch_messages(plan, attempt, MAX_TOOL_CALLS))
        calls = [c for c in ai.tool_calls if c["name"] == tool.name][:MAX_TOOL_CALLS]
    except LLMError as exc:
        errors.append(f"fetch_postings: LLM unavailable, searched each title variant directly ({exc})")
        calls = []
    if not calls:
        if not errors:
            assumptions.append(f"Fetch {attempt}: the model made no tool calls, so each title variant was searched.")
        calls = [{"args": {"what": v, "where": plan.location}} for v in plan.title_variants[:MAX_TOOL_CALLS]]

    found: dict[str, Posting] = {}
    search_log: list[SearchCall] = []
    for call in calls:
        args = _guard_args(call["args"], plan, per_query)
        try:
            msg = tool.invoke(
                {"type": "tool_call", "name": tool.name, "args": args, "id": call.get("id") or str(uuid.uuid4())}
            )
            result: SearchResult = msg.artifact
        except Exception as exc:  # a tool failure is recorded, never raised
            result = SearchResult(error=f"{type(exc).__name__}: {exc}")
        if result.error:
            errors.append(f"search '{args['what']}' in '{args['where'] or args['country']}': {result.error}")
        found.update({p.id: p for p in result.postings})
        search_log.append(
            SearchCall(
                attempt=attempt,
                what=args["what"],
                where=args["where"],
                country=args["country"],
                max_days_old=args["max_days_old"],
                requested=args["max_results"],
                fetched=len(result.postings),
                total_available=result.total_available,
                pages=result.pages,
                error=result.error,
            )
        )

    return {
        "postings": found,
        "search_log": search_log,
        "fetch_attempts": attempt,
        "errors": errors,
        "assumptions": assumptions,
    }


# --------------------------------------------------------------------------- clean


def clean_postings(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict[str, Any]:
    """Drop re-posts and off-target titles. The 'enough postings?' edge counts only what survives."""
    plan = state["plan"]
    kept, removed = remove_near_duplicates(list(state.get("postings", {}).values()))
    relevant = sorted(
        (p for p in kept if is_relevant(p.title, plan)),
        key=lambda p: (p.created is not None, p.created),
        reverse=True,
    )
    return {"relevant_ids": [p.id for p in relevant], "duplicates_removed": removed}


# --------------------------------------------------------------------------- broaden


def _describe_change(old: SearchPlan, new: SearchPlan) -> str:
    changes = []
    added = [v for v in new.title_variants if v.lower() not in {o.lower() for o in old.title_variants}]
    if added:
        changes.append(f"added titles {added}")
    if new.max_days_old != old.max_days_old:
        changes.append(f"date range {old.max_days_old} -> {new.max_days_old} days")
    if new.location != old.location:
        changes.append(f"location '{old.location or 'whole country'}' -> '{new.location or 'whole country'}'")
    return "; ".join(changes) or "no change"


def _ensure_broader(old: SearchPlan, new: SearchPlan | None, retry_no: int) -> SearchPlan:
    """Guarantee the retry really searches wider: never narrower, same country, and a fixed ladder as backup."""
    new = new or old
    variants = list(dict.fromkeys([*old.title_variants, *new.title_variants]))[:6]
    plan = old.model_copy(
        update={
            "title_variants": variants,
            "location": new.location,
            "max_days_old": min(max(new.max_days_old, old.max_days_old), 365),
            "relevance_keywords": sorted(set(old.relevance_keywords) | set(new.relevance_keywords)),
            "exclude_keywords": sorted(set(old.exclude_keywords) | set(new.exclude_keywords)),
            "rationale": new.rationale,
        }
    )
    if _describe_change(old, plan) == "no change":  # the model didn't broaden: apply the ladder
        if retry_no == 1:
            plan = plan.model_copy(update={"max_days_old": min(max(old.max_days_old * 3, 90), 365)})
        else:
            plan = plan.model_copy(update={"location": "", "max_days_old": min(max(old.max_days_old, 180), 365)})
    return plan


def broaden_search(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict[str, Any]:
    """Too few relevant postings: write a wider plan (more titles, longer window, wider area)."""
    ctx = runtime.context
    old = state["plan"]
    retry_no = state.get("fetch_attempts", 1)
    relevant = len(state.get("relevant_ids", []))
    errors: list[str] = []
    try:
        proposed: SearchPlan | None = ctx.llm.structured(
            SearchPlan,
            prompts.broaden_messages(
                old,
                relevant,
                ctx.settings.min_relevant_postings,
                state.get("search_log", []),
                retry_no,
                ctx.settings.max_fetch_retries,
            ),
        )
    except LLMError as exc:
        errors.append(f"broaden_search: LLM unavailable, applied the fixed broadening ladder ({exc})")
        proposed = None
    plan = _ensure_broader(old, proposed, retry_no)
    note = (
        f"Only {relevant} relevant postings found (target {ctx.settings.min_relevant_postings}); broadened the "
        f"search (retry {retry_no}/{ctx.settings.max_fetch_retries}): {_describe_change(old, plan)}."
    )
    return {"plan": plan, "assumptions": [note], "errors": errors}
