"""Steps 4-5: extract skills in parallel batches, compute the statistics, and write the validated brief."""

from __future__ import annotations

import logging
from typing import Any

from langgraph.runtime import Runtime

from scout import prompts
from scout.analysis import (
    build_stats_and_facts,
    demand_and_evidence,
    money,
    name_key,
    numbers_in,
    only,
    outlook,
    parse_skill,
    plural,
    requested_scope_fact,
    skill_counts,
    unsupported_numbers,
)
from scout.context import ScoutContext
from scout.llm import LLMError
from scout.markets import ANNUAL_ONLY, SUPPORTED_COUNTRIES, UNREADABLE_PAY, currency_for
from scout.schemas import (
    BatchSkills,
    BriefDraft,
    Confidence,
    Count,
    DraftInsight,
    Fact,
    HiringOutlook,
    Insight,
    MarketBrief,
    MarketCounts,
    MarketStats,
    Posting,
    Recommendations,
    RunNotes,
    SkillCandidates,
    Source,
)
from scout.state import ScoutState
from scout.tools.adzuna import AdzunaError

log = logging.getLogger(__name__)

BATCH_SIZE = 50  # postings per skill-extraction call: well inside the context window, few calls on a free quota
# shortcut: skills come from the 300 most recent relevant postings (6 calls) to protect the free LLM quota;
# demand and pay always use every relevant posting. Raise it on a paid quota.
MAX_ANALYSED = 300
MIN_BAND_POSTINGS = 3  # fewer disclosed salaries than this: no salary band is recommended
MIN_SKILL_BASE = 10  # fewer postings with the role in their title: count skills from snippets instead
MAX_MEASURED = 12  # skills counted across full ad texts: one jobs-API call each
# Slots kept for the skills seen most often in the postings, so a model's guesses can't crowd them out.
RESERVED_OBSERVED = MAX_MEASURED // 2
BRIEF_ATTEMPTS = 2  # the writer gets one retry with the validator's complaints, then templates fill the gaps


# --------------------------------------------------------------------------- analyse (parallel branches)


def analyse_batch(batch: dict[str, Any], runtime: Runtime[ScoutContext]) -> dict[str, Any]:
    """One parallel branch, started by a `Send` from routing.dispatch_batches: skills for one batch of postings.

    Its input is the Send payload (not the whole graph state); its output is merged into the state by the
    `skills` and `errors` reducers, so branches never overwrite each other.
    """
    postings, no, total = batch["postings"], batch["batch_no"], batch["batches"]
    try:
        out = runtime.context.llm.structured(BatchSkills, prompts.skills_messages(postings, batch["role"]))
    except LLMError as exc:
        return {"errors": [f"skills batch {no}/{total}: not extracted for {len(postings)} postings ({exc})"]}
    ids = {p.id for p in postings}
    skills = {e.posting_id.strip(): e.skills for e in out.postings if e.posting_id.strip() in ids}
    notes = []
    if missing := len(ids) - len(skills):
        notes.append(
            f"Skills batch {no}/{total}: the model skipped {plural(missing, 'posting')}; left out of skill counts."
        )
    return {"skills": skills, "assumptions": notes}


# --------------------------------------------------------------------------- measure skills (full text)


def _measurable(name: str) -> bool:
    """Keyword counts need a distinctive word: 'R', 'Go' or 'C++' would match unrelated text (or nothing)."""
    return name.replace(" ", "").isalnum() and len(name_key(name)) >= 3


def measure_market(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict[str, Any]:
    """Count the whole market with the jobs API's own index instead of our fetched sample:
    - volume: postings with the role in their title (we fetch a sample: 50 of 1,056 in one live run);
    - recency: the same count for the last 7 and 14 days (a sample's order is the API's ranking, not random);
    - skills: postings whose FULL ad text has the phrase. The API returns 500-character snippets (live:
      SQL visible in 2 of 10 snippets, but in 32 of 63 'Data Analyst' ads), so snippets under-report skills.
    Half the slots go to the skills seen most in the snippets, the rest to skills the LLM proposes; the jobs
    API's counts decide every number."""
    ctx = runtime.context
    request, plan = state["request"], state["plan"]
    title, where = request.role or plan.title_variants[0], plan.location
    seen = [s.name for s in skill_counts(state.get("skills", {}), k=MAX_MEASURED)[0]]
    errors: list[str] = []
    try:
        proposed = ctx.llm.structured(
            SkillCandidates, prompts.skill_candidate_messages(title, where or plan.country_code, seen)
        ).skills
    except LLMError as exc:
        errors.append(f"measure_market: LLM unavailable, measured only skills seen in snippets ({exc})")
        proposed = None
    candidates: dict[str, str] = {}  # merge key -> display name
    for raw in [*seen[:RESERVED_OBSERVED], *(proposed or []), *seen[RESERVED_OBSERVED:]]:
        if (sk := parse_skill(raw)) and sk[0] not in candidates and _measurable(sk[1]):
            candidates[sk[0]] = sk[1]

    query = {"country": plan.country_code, "title": title, "where": where, "max_days_old": plan.max_days_old}
    try:
        base, _ = ctx.jobs.count_postings(**query)
    except AdzunaError as exc:
        return {"errors": [*errors, f"measure_market: jobs API unavailable, skills come from snippets ({exc})"]}
    if base < MIN_SKILL_BASE:  # keep the count (it still measures volume) but don't measure skills on it
        note = (
            f"Only {base} postings have '{title}' in their title, too few to count skills across full ad texts; "
            "skill demand comes from the analysed snippets instead."
        )
        return {"market_counts": MarketCounts(title=title, base=base), "errors": errors, "assumptions": [note]}

    recent: dict[str, int | None] = {"last_7_days": None, "last_14_days": None}
    for key, days in (("last_7_days", 7), ("last_14_days", 14)):
        if plan.max_days_old > days:
            try:
                recent[key] = min(ctx.jobs.count_postings(**{**query, "max_days_old": days})[0], base)
            except AdzunaError as exc:
                errors.append(f"recency count ({days} days) failed; recency comes from the sample ({exc})")

    counts, evidence = [], {}
    for name in list(candidates.values())[:MAX_MEASURED]:
        try:
            n, ids = ctx.jobs.count_postings(**query, phrase=name)
        except AdzunaError as exc:
            errors.append(f"skill count for '{name}' failed, left out ({exc})")
            continue
        n = min(n, base)  # two calls moments apart can disagree slightly as ads go live
        if n:
            counts.append(Count(name=name, count=n, share=round(n / base, 3)))
            evidence[name] = ids
    counts.sort(key=lambda c: (-c.count, c.name))

    modes, mode_ids = [], []
    if request.work_mode and request.work_mode != "any":  # no API filter for it: measure instead (write_brief says so)
        for phrase in ("remote", "hybrid"):
            try:
                n, ids = ctx.jobs.count_postings(**query, phrase=phrase)
            except AdzunaError as exc:
                errors.append(f"work-arrangement count for '{phrase}' failed, left out ({exc})")
                continue
            n = min(n, base)
            modes.append(Count(name=phrase, count=n, share=round(n / base, 3)))
            mode_ids += ids
    market = MarketCounts(
        title=title,
        base=base,
        skills=counts,
        evidence=evidence,
        model_proposed=proposed is not None,
        work_mode=modes,
        work_mode_evidence=list(dict.fromkeys(mode_ids)),
        **recent,
    )
    return {"market_counts": market, "errors": errors}


# --------------------------------------------------------------------------- aggregate (deterministic)


def aggregate(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict[str, Any]:
    """Merge the batch results and compute every statistic in Python (no LLM)."""
    request, plan = state["request"], state["plan"]
    postings = state.get("postings", {})
    relevant = [postings[i] for i in state.get("relevant_ids", [])]
    prefs = state.get("preferences", {})
    currency = currency_for(plan.country_code)
    period = request.pay_period or prefs.get("pay_period") or "annual"
    country = SUPPORTED_COUNTRIES[plan.country_code][0]
    place = plan.location or country

    notes = ["Pay is the midpoint of each posting's published range; only employer-published pay is used."]
    if not request.pay_period and prefs.get("pay_period"):
        notes.append(f"Pay is shown {period}, your saved preference from an earlier run.")
    wanted = (request.currency or prefs.get("currency") or currency).upper()
    if wanted != currency:
        notes.append(
            f"Pay is reported in {currency}, the currency of the {country} postings: converting to {wanted} "
            "would need an exchange rate the data does not include."
        )
    if len(relevant) > MAX_ANALYSED:
        notes.append(
            f"Skills were extracted from the {MAX_ANALYSED} most recent relevant postings; "
            f"demand and pay use all {len(relevant)}."
        )

    totals = [c.total_available for c in state.get("search_log", []) if c.total_available is not None]
    counts = state.get("market_counts")
    # Seen live with Gemini overloaded: 3 of 4 batches and the skill proposal failed, Python was never measured,
    # yet the skills read "High". A partial list must say so where the skills are shown.
    expected = min(len(relevant), MAX_ANALYSED)
    unread = expected - len(state.get("skills", {}))
    gaps = []
    if unread and unread >= expected / 2:
        gaps.append(f"skills could not be read from {unread:,} of {expected:,} postings")
    if counts and counts.skills and not counts.model_proposed:
        gaps.append("the model could not suggest skills beyond those seen in the ad snippets")
    stats, facts = build_stats_and_facts(
        relevant,
        state.get("skills", {}),
        today=runtime.context.today,
        window_days=plan.max_days_old,
        currency=currency,
        period=period,
        place=place,
        total_available=max(totals) if totals else None,
        counts=counts,
        skill_gaps=" and ".join(gaps),
    )
    first_calls = [c for c in state.get("search_log", []) if c.attempt == 1]
    if state.get("fetch_attempts", 1) > 1 and first_calls:  # broadened: report the market asked about first
        titles = ", ".join(f"'{t}'" for t in plan.title_variants)
        f0 = requested_scope_fact(
            [postings[i] for i in state.get("first_relevant_ids", []) if i in postings],
            first_calls,
            country=country,
            needed=runtime.context.settings.min_relevant_postings,
            wider=f"{titles} in {place}, last {plan.max_days_old} days",
            currency=currency,
            period=period,
            min_band=MIN_BAND_POSTINGS,
        )
        facts = [f0, *facts]
    s = stats.salary
    for kind, k in s.converted.items():
        factor = "x 2,080 hours" if kind == "hourly" else "x 12 months"
        notes.append(f"{plural(k, 'posting')} quoted {kind} pay; converted to annual ({factor}) before computing.")
    if s.inconsistent_excluded:
        notes.append(
            f"{plural(s.inconsistent_excluded, 'posting')} had a min and max in different pay periods; excluded."
        )
    if s.too_low_excluded:
        notes.append(
            f"{plural(s.too_low_excluded, 'posting')} gave yearly pay below {s.currency} "
            f"{ANNUAL_ONLY[s.currency]:,.0f} (e.g. a monthly wage entered as yearly); excluded, not guessed."
        )
    if s.unreadable_excluded:
        notes.append(f"Pay not reported for {plural(s.unreadable_excluded, 'posting')}: {UNREADABLE_PAY[s.currency]}.")
    if s.outliers_excluded:
        notes.append(
            f"Excluded as implausible: {plural(s.outliers_excluded, 'posting')} with pay below a quarter "
            "or above 4x the median (e.g. junk or equity-only figures)."
        )
    return {"stats": stats, "facts": facts, "assumptions": notes}


# --------------------------------------------------------------------------- write the brief


_ORDER: dict[Confidence, int] = {"High": 0, "Medium": 1, "Low": 2}


def _insight_problem(ins: DraftInsight, facts: dict[str, Fact], always_ok: set[str]) -> str | None:
    """An insight must cite real facts and use only numbers from the facts it cites."""
    unknown = [f for f in ins.fact_ids if f not in facts]
    if not ins.fact_ids or unknown:
        return f"cites unknown or no fact ids: {unknown or '[]'}"
    cited = always_ok.union(*(numbers_in(facts[f].text) for f in ins.fact_ids))
    if bad := unsupported_numbers(ins.statement, cited):
        return f"uses numbers not in the facts it cites ({ins.fact_ids}): {bad}"
    return None


def check_draft(draft: BriefDraft, facts: dict[str, Fact], always_ok: set[str]) -> list[str]:
    """Every number the model wrote must come from the facts. Returns the problems (fed back on retry)."""
    allowed = always_ok.union(*(numbers_in(f.text) for f in facts.values()))
    problems = [
        f"{part} uses numbers not in FACTS: {bad}"
        for part, text in (("summary", draft.summary), ("outlook_reason", draft.outlook_reason))
        if (bad := unsupported_numbers(text, allowed))
    ]
    for i, ins in enumerate(draft.insights, 1):
        if p := _insight_problem(ins, facts, always_ok):
            problems.append(f"insight {i} {p}")
    if not draft.insights:
        problems.append("no insights were written")
    return problems


def _insight(statement: str, fact_ids: list[str], facts: dict[str, Fact]) -> Insight:
    """An insight is only as strong as its weakest fact: lowest confidence, smallest posting count."""
    cited = [facts[f] for f in fact_ids]
    return Insight(
        statement=statement,
        fact_ids=fact_ids,
        confidence=max((f.confidence for f in cited), key=_ORDER.__getitem__),
        postings=min(f.postings for f in cited),
    )


def _advertised_title(proposed: str, role: str, stats: MarketStats) -> tuple[str, str]:
    """'Advertise as': the model may pick only the requested role or a title seen in the postings, and the
    reason is built from that title's own count, so this card can't carry an unsupported claim."""
    seen = {name_key(t.name): t for t in stats.top_titles}
    key = name_key(proposed)
    if key in seen:
        title = seen[key].name  # the spelling the postings use
    elif key and key == name_key(role):
        title = role
    else:  # empty or invented: the most common title, else the role
        title = stats.top_titles[0].name if stats.top_titles else role
    if hit := seen.get(name_key(title)):
        most = " (the most common title)" if hit is stats.top_titles[0] else ""
        return title, f"Used by {hit.count:,} of the {stats.relevant:,} relevant postings{most}."
    if stats.top_titles:
        return title, "The requested role, kept as asked; it is not among the most common titles in the postings."
    return title, "The requested role: there were no relevant postings to compare titles against."


def _source(p: Posting, currency: str) -> Source:
    bounds = sorted({b for b in (p.salary_min, p.salary_max) if b})
    pay = None
    if bounds and not p.salary_is_predicted:
        # cents only when the ad has them: "USD 22.50-24" for hourly pay, "INR 700,000-900,000" stays whole
        pay = f"{currency} " + "-".join(f"{b:,.2f}" if b % 1 else f"{b:,.0f}" for b in bounds)
        if currency in ANNUAL_ONLY:  # say so: Adzuna's own page may show the same pay per month
            pay += " a year"
    return Source(
        id=p.id,
        title=p.title,
        company=p.company,
        location=p.location,
        posted=p.created.date().isoformat() if p.created else None,
        pay=pay,
        url=p.url,
    )


def _left_out(state: ScoutState) -> str | None:
    """Where the fetched postings went, adding up: a reader who sees '203 keyword matches' and '17 relevant'
    can tell the rest were other jobs, other levels or reposts. Titles only, so nothing here needs a source."""
    left = state.get("left_out", {})
    dups = state.get("duplicates_removed", 0)

    def part(key: str, why: str) -> str | None:
        titles = left.get(key, [])
        if not (n := sum(t.count for t in titles)):
            return None
        top = ", ".join(f"'{t.name}' {t.count}" for t in titles[:3]) + (", ..." if len(titles) > 3 else "")
        return f"{n:,} as {why} ({top})"

    level = state["request"].seniority
    parts = [
        part("job", "a different job"),
        part("level", f"not at the {level} level asked for"),
        f"{dups:,} as reposts" if dups else None,
    ]
    if not (parts := [p for p in parts if p]):
        return None
    kept = len(state.get("relevant_ids", []))
    return (
        f"Of {len(state.get('postings', {})):,} postings fetched, {kept:,} were kept. Left out: "
        + "; ".join(parts)
        + "."
    )


def write_brief(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict[str, Any]:
    """LLM writes the prose around the computed facts; a validator rejects any number not in them."""
    ctx = runtime.context
    request, plan, stats = state["request"], state["plan"], state["stats"]
    facts = {f.id: f for f in state["facts"]}
    place = plan.location or SUPPORTED_COUNTRIES[plan.country_code][0]
    broadened = state.get("fetch_attempts", 1) > 1
    label, factors, out_conf = outlook(stats, broadened)
    demand, evidence = demand_and_evidence(stats, broadened)
    titles = [t.name for t in stats.top_titles]
    # numbers that may appear without a fact: those in the role, titles, outlook factors and today's date
    always_ok = numbers_in(" ".join([request.role or "", place, *titles, *factors, ctx.today.isoformat()]))

    notes: list[str] = []
    errors: list[str] = []
    draft: BriefDraft | None = None
    problems: list[str] = []
    for _ in range(BRIEF_ATTEMPTS):
        try:
            draft = ctx.llm.structured(
                BriefDraft,
                prompts.brief_messages(request, place, list(facts.values()), label, factors, titles, problems),
            )
        except LLMError as exc:
            errors.append(f"write_brief: LLM unavailable, the brief text was built from templates ({exc})")
            draft = None
            break
        problems = check_draft(draft, facts, always_ok)
        if not problems:
            break
        log.info("brief draft rejected: %s", problems)

    if problems:
        notes.append(
            f"The brief writer's draft failed the number check twice ({'; '.join(problems)}); "
            "the failing parts were replaced with text built directly from the facts."
        )
    allowed = always_ok.union(*(numbers_in(f.text) for f in facts.values()))
    valid = [i for i in (draft.insights if draft else []) if _insight_problem(i, facts, always_ok) is None]
    valid = valid[: len(facts)]  # more insights than facts can only be rewordings (seen with a single fact)
    insights = [_insight(i.statement, i.fact_ids, facts) for i in valid] or [
        _insight(f.text, [f.id], facts) for f in facts.values()
    ]
    if draft and not unsupported_numbers(draft.summary, allowed):
        summary = draft.summary
    else:
        summary = " ".join(f.text for f in list(facts.values())[:2]) + f" Hiring outlook: {label}."
    reason = draft.outlook_reason if draft and not unsupported_numbers(draft.outlook_reason, allowed) else None
    if not reason:
        reason = "; ".join(factors)
        reason = reason[:1].upper() + reason[1:]  # built from the scored factors when the model's line failed
    title, title_reason = _advertised_title(draft.recommended_title if draft else "", request.role or "", stats)

    s = stats.salary
    band = None
    if s.n >= MIN_BAND_POSTINGS and s.p25 is not None and s.p75 is not None:
        band = f"{money(s.p25, s)} to {money(s.p75, s)} (middle 50% of {s.n} disclosed salaries)"
    else:
        notes.append(
            f"No salary band recommended: {only(s.n)} postings disclose usable pay (need {MIN_BAND_POSTINGS})."
        )
    if stats.relevant < 10:
        notes.append(f"Limited data: {only(stats.relevant)} relevant postings, so every finding is directional.")
    notes.append("The hiring outlook uses demand-side signals only: the jobs API has no candidate-supply data.")
    if request.work_mode and request.work_mode != "any":  # here, not in measure_market: every brief must say it
        measured = (mc := state.get("market_counts")) and mc.work_mode
        notes.append(
            f"You asked for {request.work_mode} roles. The jobs API cannot filter by work arrangement, so the "
            "search covers every posting for the role and place"
            + (", and the brief reports how many ads mention remote or hybrid work." if measured else ".")
        )
    if left := _left_out(state):
        notes.append(left)

    all_notes = [*state.get("assumptions", []), *notes]
    # The relevant postings, plus any that F0 cites but a newer repost replaced, so every evidence id resolves.
    f0_ids = facts["F0"].evidence if "F0" in facts else []
    source_ids = list(dict.fromkeys([*state.get("relevant_ids", []), *f0_ids]))
    brief = MarketBrief(
        role=request.role or "",
        location=place,
        generated_on=ctx.today.isoformat(),
        summary=summary,
        insights=insights,
        recommendations=Recommendations(
            job_title=title,
            title_reason=title_reason,
            salary_band=band,
            top_skills=[sk.name for sk in stats.skills[:5]],
        ),
        outlook=HiringOutlook(
            label=label, reason=reason, confidence=out_conf, factors=factors, demand=demand, evidence=evidence
        ),
        facts=list(facts.values()),
        stats=stats,
        run_notes=RunNotes(
            questions_and_answers=state.get("qa_log", []),
            fetch_attempts=state.get("fetch_attempts", 0),
            searches=state.get("search_log", []),
            postings_fetched=len(state.get("postings", {})),
            duplicates_removed=state.get("duplicates_removed", 0),
            postings_relevant=stats.relevant,
            postings_analysed=stats.analysed,
            assumptions=all_notes,
            errors=[*state.get("errors", []), *errors],
        ),
        sources=[_source(state["postings"][i], stats.salary.currency) for i in source_ids],
    )
    return {"brief": brief, "assumptions": notes, "errors": errors}
