"""All prompts in one place. Each builder returns a message list for one LLM call.

Prompts state the job, the rules, and the output contract. The exact output *shape* is enforced separately
by the Pydantic schema (structured output), so prompts never ask for JSON by hand.
"""

from __future__ import annotations

from datetime import date

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage

from scout.markets import supported_list
from scout.schemas import Fact, HiringRequest, Posting, QAPair, SearchCall, SearchPlan

ROLE = (
    "You are the Talent Market Scout, an analyst at a recruitment-advertising company. "
    "You prepare evidence-backed hiring-market research for customer success managers."
)


def _qa_block(qa_log: list[QAPair]) -> str:
    if not qa_log:
        return "No clarifying questions have been asked yet."
    return "\n".join(f"- (round {qa.round}) Q: {qa.question}\n  A: {qa.answer}" for qa in qa_log)


def intake_messages(raw_request: str, qa_log: list[QAPair]) -> list[BaseMessage]:
    return [
        SystemMessage(
            f"{ROLE}\n\nExtract the hiring request into fields.\n"
            "Rules:\n"
            "- Use the user's own words; never invent details they did not give or clearly imply.\n"
            "- Later clarification answers override the original request.\n"
            "- If an answer is vague (e.g. 'whatever', 'not sure'), leave that field as it was.\n"
            "- country_code: the 2-letter code of the country the location is in, if it is unambiguous."
        ),
        HumanMessage(f"Original request: {raw_request!r}\n\nClarifications so far:\n{_qa_block(qa_log)}"),
    ]


def clarity_messages(
    raw_request: str, request: HiringRequest, qa_log: list[QAPair], rounds_left: int
) -> list[BaseMessage]:
    return [
        SystemMessage(
            f"{ROLE}\n\nDecide whether this request is specific enough to research job postings.\n"
            "It is CLEAR when BOTH hold:\n"
            "1. The role maps to one job family (e.g. 'Data Analyst' yes; 'Engineer' no: software, civil, "
            "mechanical and electrical engineers are different markets).\n"
            "2. The location is one searchable area whose scope is obvious (e.g. 'Bangalore' yes; 'Texas' is "
            "ambiguous: the whole state, or one city such as Austin, Houston or Dallas?).\n"
            "A missing role or location is always unclear: ask for it.\n"
            "Seniority, work mode and currency are optional: never ask about them unless the user raised them.\n"
            "If it is not clear: write 1-3 short, specific questions, one per ambiguity, each offering "
            "concrete options. Do not re-ask anything already answered. "
            "For each ambiguity, also give the default you would assume if the user cannot answer.\n"
            f"Clarification rounds left after this one: {rounds_left}."
        ),
        HumanMessage(
            f"Original request: {raw_request!r}\n"
            f"Parsed so far: {request.model_dump_json(exclude_none=True)}\n\n"
            f"Clarifications so far:\n{_qa_block(qa_log)}"
        ),
    ]


def plan_messages(request: HiringRequest, qa_log: list[QAPair], today: date) -> list[BaseMessage]:
    return [
        SystemMessage(
            f"{ROLE}\n\nDraft a search plan for the jobs API (Adzuna). Today is {today.isoformat()}.\n"
            "Rules:\n"
            "- title_variants: 2-5 search strings employers really use for this exact role; most common first. "
            "Keep them in the same job family; do not drift into adjacent roles.\n"
            "- location: the 'where' string for the API: the city or region the user means. "
            "Use an empty string only if the user wants the whole country.\n"
            "- country_code: the two-letter code of the country the location is in, even if it is not one the "
            f"jobs API covers ({supported_list()}). Never substitute a different country.\n"
            "- max_days_old: 30 by default (a current snapshot); longer only for niche roles.\n"
            "- target_postings: 200 by default.\n"
            "- relevance_keywords: 1-4 lowercase words or short phrases; a job title containing one should almost "
            "surely be this role (e.g. ['analyst', 'analytics'] for Data Analyst; ['software engineer', "
            "'developer', 'backend'] for Software Engineer). Never use generic words alone, such as 'data', "
            "'senior', 'manager', 'specialist' or 'engineer'.\n"
            "- exclude_keywords: lowercase title words of look-alike families to filter out "
            "(e.g. ['civil', 'mechanical'] when the user wants software engineers)."
        ),
        HumanMessage(f"Request: {request.model_dump_json(exclude_none=True)}\n\nClarifications:\n{_qa_block(qa_log)}"),
    ]


def fetch_messages(plan: SearchPlan, attempt: int, max_calls: int) -> list[BaseMessage]:
    per_query = max(50, min(250, plan.target_postings // max(len(plan.title_variants), 1)))
    return [
        SystemMessage(
            f"{ROLE}\n\nUse the search_jobs tool to gather real job postings for this plan. "
            f"Make one call per title variant (at most {max_calls} calls), all in this single turn. "
            f"Use the plan's location, country and max_days_old; ask for about {per_query} results per call."
        ),
        HumanMessage(f"Search attempt {attempt}. Plan:\n{plan.model_dump_json(indent=2)}"),
    ]


def broaden_messages(
    plan: SearchPlan, relevant: int, needed: int, search_log: list[SearchCall], retry_no: int, max_retries: int
) -> list[BaseMessage]:
    calls = "\n".join(
        f"- '{c.what}' in '{c.where or c.country}' (last {c.max_days_old} days): fetched {c.fetched}"
        + (f", error: {c.error}" if c.error else "")
        for c in search_log
    )
    return [
        SystemMessage(
            f"{ROLE}\n\nThe search found too few relevant postings ({relevant}; we want at least {needed}). "
            f"Write a BROADER plan for retry {retry_no} of {max_retries}. Broaden in this order, one or two "
            "steps per retry:\n"
            "1. add more title variants still in the same job family;\n"
            "2. extend max_days_old (e.g. 30 -> 90 -> 180);\n"
            "3. widen the location (city -> metro area/state -> whole country, as an empty string).\n"
            "Keep the same country_code. Never change the job family. Say what you broadened in the rationale."
        ),
        HumanMessage(f"Current plan:\n{plan.model_dump_json(indent=2)}\n\nSearches so far:\n{calls}"),
    ]


def plan_edit_messages(plan: SearchPlan, instruction: str) -> list[BaseMessage]:
    return [
        SystemMessage(
            f"{ROLE}\n\nThe user reviewed this search plan and asked for changes. Apply exactly what they ask "
            "and keep every other field as it is. Update the rationale to mention the change."
        ),
        HumanMessage(f"Plan:\n{plan.model_dump_json(indent=2)}\n\nUser's changes: {instruction!r}"),
    ]


DESCRIPTION_CHARS = 700  # Adzuna descriptions are already truncated snippets; this caps prompt size


def skills_messages(postings: list[Posting], role: str) -> list[BaseMessage]:
    listing = "\n\n".join(
        f"[{p.id}] {p.title}\n{p.description[:DESCRIPTION_CHARS] or '(no description)'}" for p in postings
    )
    return [
        SystemMessage(
            f"{ROLE}\n\nFor each job posting below (role researched: {role!r}), list the skills, tools, "
            "technologies and qualifications the text explicitly asks for.\n"
            "Rules:\n"
            "- Only what the posting states. Never add skills that are merely typical for the role.\n"
            "- Standard names, 1-4 words each: 'PostgreSQL' not 'Postgres', 'JavaScript' not 'JS', "
            "'Excel' not 'advanced MS Excel skills'.\n"
            "- Include specific soft skills (e.g. 'stakeholder management'); skip generic traits "
            "('team player', 'hard-working') and years of experience or degrees.\n"
            "- Return one entry per posting, with its id copied exactly; an empty list if the snippet names "
            "no skills (descriptions are short snippets, so this is common)."
        ),
        HumanMessage(f"{len(postings)} postings:\n\n{listing}"),
    ]


def brief_messages(
    request: HiringRequest,
    place: str,
    facts: list[Fact],
    outlook: str,
    factors: list[str],
    titles: list[str],
    feedback: list[str],
) -> list[BaseMessage]:
    fact_lines = "\n".join(f"{f.id} [{f.confidence} confidence, {f.postings} postings]: {f.text}" for f in facts)
    retry = ""
    if feedback:
        retry = "\n\nYour previous draft was rejected. Fix these problems:\n" + "\n".join(f"- {x}" for x in feedback)
    return [
        SystemMessage(
            f"{ROLE}\n\nWrite a short market brief a customer success manager can hand to a hiring client, "
            "using ONLY the numbered FACTS. Every fact was computed from real job postings.\n"
            "Rules:\n"
            "- Use only numbers that appear in FACTS, copied exactly as written there (same digits, same "
            "formatting, same currency). No estimates, no rounding, no new arithmetic, no outside knowledge.\n"
            "- summary: 2-3 sentences covering demand, pay (only if FACTS include it) and the hiring outlook.\n"
            "- insights: 1-7 single sentences, each citing the 1-3 fact ids it rests on and each saying something "
            "new; never more insights than facts. The most useful for writing the job ad and setting pay first. "
            "Word Low-confidence facts as directional (e.g. 'early signs suggest'), but state a fact that "
            "nothing was found plainly.\n"
            "- recommended_title: the title to advertise, chosen from TOP TITLES or the requested role.\n"
            f"- outlook_reason: one line explaining why the hiring outlook is '{outlook}', using the factors.\n"
            "- If FACTS show few or no postings, say plainly that the evidence is limited.\n"
            "- If FACTS include F0, the search was widened: the summary must open with what F0 says about the "
            "area and window that were asked for, and the first insight must cite F0."
        ),
        HumanMessage(
            f"Requested role: {request.role!r} in {place!r}"
            + (f" (seniority: {request.seniority})" if request.seniority else "")
            + f"\n\nFACTS:\n{fact_lines}\n\nHIRING OUTLOOK: {outlook}\nFactors:\n"
            + "\n".join(f"- {x}" for x in factors)
            + f"\n\nTOP TITLES: {titles}{retry}"
        ),
    ]


def skill_candidate_messages(role: str, location: str, seen: list[str]) -> list[BaseMessage]:
    return [
        SystemMessage(
            f"{ROLE}\n\nList the skills worth measuring for this role. Each one will be COUNTED across the full "
            "text of real job ads, so your list only decides what gets measured, never the result.\n"
            "Rules:\n"
            "- Up to 12 skills, tools or qualifications employers most often ask for in this role; include the "
            "ones already seen in ad snippets when they fit.\n"
            "- Standard names exactly as a job ad would write them, 1-3 words each (e.g. 'SQL', 'Power BI', "
            "'stakeholder management'). No generic traits ('communication', 'team player')."
        ),
        HumanMessage(f"Role: {role!r} in {location!r}\nSeen in ad snippets so far: {seen or 'none'}"),
    ]
