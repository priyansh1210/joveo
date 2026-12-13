"""Step 3: plan the search, fetch postings via tool calling, clean them, and broaden when too few."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from langgraph.runtime import Runtime
from langgraph.types import interrupt
from pydantic import ValidationError

from scout import prompts
from scout.analysis import count_by, name_key, only
from scout.cleaning import conflicts_with_level, is_relevant, no_data_arrived, remove_near_duplicates
from scout.context import ScoutContext
from scout.llm import LLMError
from scout.markets import SUPPORTED_COUNTRIES, is_supported
from scout.schemas import Count, HiringRequest, Posting, SearchCall, SearchPlan, SearchResult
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
    # The country is where the user's location is, settled at intake; the planner may not swap it (a user's
    # edit at plan review still can). Seen live: 'Tokyo' (jp, not covered) was planned as 'sg', and
    # broadening then searched all of Singapore.
    if request.country_code:
        plan = plan.model_copy(update={"country_code": request.country_code})
    plan = _sanitise(plan, request)

    if not plan.country_code:
        # Seen live: every model was down, so the plain parser could not place 'München' in Germany.
        errors.append(
            f"Could not tell which country '{request.location}' is in"
            + (" (the language model was unavailable)" if errors else "")
            + "; try again, or name the country, e.g. 'Data Analyst, Munich, Germany'."
        )
    elif not is_supported(plan.country_code):
        errors.append(
            f"No jobs data for '{request.location}': the jobs API covers only "
            f"{', '.join(name for name, _ in SUPPORTED_COUNTRIES.values())}."
        )
    return {"plan": plan, "assumptions": assumptions, "errors": errors}


# --------------------------------------------------------------------------- review (second pause)

_APPROVE = {"", "y", "yes", "ok", "approve", "approved", "go", "looks good"}
_EDITABLE = (
    "title_variants",
    "location",
    "country_code",
    "max_days_old",
    "target_postings",
    "relevance_keywords",
    "exclude_keywords",
)


def _plan_diff(old: SearchPlan, new: SearchPlan) -> str:
    changes = [
        f"{f}: {getattr(old, f)!r} -> {getattr(new, f)!r}" for f in _EDITABLE if getattr(old, f) != getattr(new, f)
    ]
    return "; ".join(changes) or "no change"


def review_plan(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict[str, Any]:
    """HUMAN-IN-THE-LOOP #2: show the plan before any API call; the user approves it or edits it.

    Resume with: 'approve' (or nothing), a dict of plan fields to change (from the web form), or free text
    such as 'also search BI Analyst and use 90 days', which the LLM applies to the plan.
    Like `clarify`, nothing before `interrupt()` has side effects, because the node re-runs on resume.
    """
    plan, request = state["plan"], state["request"]
    resume = interrupt({"type": "plan_review", "plan": plan.model_dump(), "editable": list(_EDITABLE)})

    if isinstance(resume, dict) and resume.get("action") == "approve":
        resume = None
    if isinstance(resume, dict):
        edits = {k: v for k, v in resume.get("plan", resume).items() if k in _EDITABLE}
        try:
            new = SearchPlan.model_validate({**plan.model_dump(), **edits})
        except ValidationError as exc:
            return {
                "errors": [f"review_plan: edits rejected, kept the original plan ({exc.error_count()} invalid fields)"]
            }
    elif resume is None or resume is True or str(resume).strip().lower() in _APPROVE:
        return {"assumptions": ["The user approved the search plan as proposed."]}
    else:
        try:
            new = runtime.context.llm.structured(SearchPlan, prompts.plan_edit_messages(plan, str(resume)))
        except LLMError as exc:
            return {"errors": [f"review_plan: could not apply the requested changes, kept the plan ({exc})"]}
    new = _sanitise(new, request)
    return {"plan": new, "assumptions": [f"The user edited the search plan: {_plan_diff(plan, new)}."]}


# --------------------------------------------------------------------------- fetch


def _guard_args(args: dict[str, Any], plan: SearchPlan, per_query: int) -> dict[str, Any]:
    """The model chooses *what* to search; the approved plan stays authoritative for where and when.
    Location changes go through review_plan (the user) or broaden_search (logged), never a tool argument."""
    for key, value in (("country", plan.country_code), ("where", plan.location)):
        if str(args.get(key, "")).strip().lower() != value.lower():
            log.info("tool call %s %r overridden to plan %s %r", key, args.get(key), key, value)
    try:
        max_results = int(args.get("max_results") or per_query)
    except (TypeError, ValueError):  # model output is untrusted: "about 100" must not crash the run
        max_results = per_query
    return {
        "what": str(args.get("what") or plan.title_variants[0]),
        "where": plan.location,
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


def _every_title(titles: list[str]) -> list[Count]:
    """Every title, grouped by spelling, not a top few: the run note must add up to what was fetched. A title
    with no Latin letters or digits keeps its own text as the key instead of being dropped."""
    return count_by(titles, keyfn=lambda t: name_key(t) or t.strip().lower(), k=len(titles))[0]


def clean_postings(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict[str, Any]:
    """Drop re-posts and off-target titles. The 'enough postings?' edge counts only what survives."""
    plan = state["plan"]
    kept, removed = remove_near_duplicates(list(state.get("postings", {}).values()))
    wanted = state["request"].seniority
    relevant, other_job, other_level = [], [], []
    for p in kept:
        if not is_relevant(p.title, plan):
            other_job.append(p.title)
        elif conflicts_with_level(p.title, wanted):
            other_level.append(p.title)
        else:
            relevant.append(p)
    relevant.sort(key=lambda p: (p.created is not None, p.created), reverse=True)
    ids = [p.id for p in relevant]
    # Frozen after the first pass, for fact F0: later passes may swap a posting for a newer repost of it, and
    # judge relevance with a broadened plan, so the market as requested must be counted now.
    attempt = state.get("fetch_attempts", 1)
    first = {"first_relevant_ids": ids} if attempt == 1 else {}
    errors = []
    calls = state.get("search_log", [])
    if attempt > runtime.context.settings.max_fetch_retries and no_data_arrived(calls):  # after_clean stops here
        errors.append(
            f"The jobs API returned no data in any of {len(calls)} searches over {attempt} attempts "
            f"(last error: {calls[-1].error}), so no brief was written: try again in a few minutes."
        )
    return {
        "relevant_ids": ids,
        "duplicates_removed": removed,
        "left_out": {"job": _every_title(other_job), "level": _every_title(other_level)},
        "errors": errors,
        **first,
    }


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
        f"{only(relevant).capitalize()} relevant postings found (target {ctx.settings.min_relevant_postings}); "
        f"broadened the search (retry {retry_no}/{ctx.settings.max_fetch_retries}): {_describe_change(old, plan)}."
    )
    return {"plan": plan, "assumptions": [note], "errors": errors}
