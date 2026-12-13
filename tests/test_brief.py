"""Steps 4-5 through the graph: parallel batches, the validated brief, plan review and long-term memory."""

from __future__ import annotations

import re
from datetime import timedelta

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command

from conftest import FakeJobs, FakeLLM
from scout.graph import SERDE, build_graph
from scout.render import render_markdown
from scout.schemas import (
    BatchSkills,
    BriefDraft,
    ClarityAssessment,
    DraftInsight,
    HiringRequest,
    PostingSkills,
    SearchPlan,
    SkillCandidates,
)
from test_graph import CLEAR, plan, run

REQUEST = HiringRequest(role="Data Analyst", location="Bangalore", country_code="in")


def echo_skills(messages) -> BatchSkills:
    """Answer like the model: every posting id in the prompt gets SQL plus a spelling variant of Postgres."""
    ids = re.findall(r"^\[([^\]]+)\]", messages[-1].content, re.M)
    return BatchSkills(postings=[PostingSkills(posting_id=i, skills=["SQL", "Postgres", "PostgreSQL"]) for i in ids])


def good_draft(messages) -> BriefDraft:
    return BriefDraft(
        summary="Demand for data analysts in Bangalore is steady. Hiring outlook is as stated.",
        insights=[DraftInsight(fact_ids=["F1"], statement="There is broad demand across many employers.")],
        recommended_title="Data Analyst",
        outlook_reason="Many employers are hiring.",
    )


def responses(overrides: dict | None = None) -> dict:
    """Scripted answers for a full run; `overrides` replaces the answers for given schemas."""
    base = {
        HiringRequest: [REQUEST],
        ClarityAssessment: [CLEAR],
        SearchPlan: [plan()],
        BatchSkills: [echo_skills],
        BriefDraft: [good_draft],
    }
    return base | (overrides or {})


def test_clear_request_produces_a_complete_brief(make_context):
    llm = FakeLLM(responses())
    out = run(
        build_graph(InMemorySaver(serde=SERDE)), make_context(llm, FakeJobs(per_call=40)), {"raw_request": "x"}, "b1"
    )
    brief = out["brief"]
    assert brief.outlook.label in {"Favourable", "Competitive", "Hard to fill"}
    assert brief.insights and all(i.confidence and i.postings for i in brief.insights)
    assert brief.recommendations.top_skills == ["PostgreSQL", "SQL"]  # Postgres merged; ties sorted by name
    assert brief.stats.skills[1].count == 40  # once per posting, not twice
    assert brief.recommendations.salary_band is None  # FakeJobs postings disclose no pay: never invented
    assert brief.run_notes.postings_relevant == 40
    md = render_markdown(brief)
    for section in ("## Summary", "## Insights", "## Recommendations", "## Hiring outlook", "## Run notes"):
        assert section in md
    assert brief.model_validate_json(brief.model_dump_json()) == brief  # JSON round-trips
    assert SERDE.loads_typed(SERDE.dumps_typed(brief)) == brief  # nested models survive a checkpoint


def test_salary_evidence_links_to_exactly_the_salaries_used(make_context):
    out = run(
        build_graph(InMemorySaver(serde=SERDE)),
        make_context(FakeLLM(responses()), FakeJobs(per_call=12, pay=(600_000, 900_000))),
        {"raw_request": "x"},
        "pay",
    )
    brief = out["brief"]
    s = brief.stats.salary
    used = [pt.posting_id for pt in s.points]
    assert len(used) == s.n == brief.stats.relevant and set(used) <= {src.id for src in brief.sources}
    median = next(f for f in brief.facts if f.text.startswith("Median disclosed pay"))
    assert median.evidence == used[:25]  # a fact lists its first 25 ids; salary.points holds every one
    md = render_markdown(brief)
    assert f"Salaries behind these figures ({s.n})" in md
    # each salary row names its employer and opens its ad, so a reviewer can check any figure at the source
    first = next(src for src in brief.sources if src.id == used[0])
    assert f"| {first.title}, {first.company} |" in md and f"[open]({first.url})" in md


def test_a_broadened_brief_opens_with_the_market_asked_about(make_context):
    out = run(
        build_graph(InMemorySaver(serde=SERDE)),
        make_context(FakeLLM(responses()), FakeJobs(per_call=5, pay=(600_000, 900_000))),
        {"raw_request": "x"},
        "f0",
    )
    brief = out["brief"]
    assert out["fetch_attempts"] == 3
    f0 = brief.facts[0]
    assert f0.id == "F0" and f0.evidence == out["first_relevant_ids"]
    assert "As requested (Bangalore, last 30 days): 'Data Analyst'" in f0.text
    assert "median disclosed pay" in f0.text  # the first search alone had enough salaries for its own figure
    assert "> **Search widened.** As requested" in render_markdown(brief)


class RepostingJobs(FakeJobs):
    """Every search returns the same jobs (same title, employer and place), each call a newer copy with new ids:
    like a wider search finding fresh reposts of the city postings."""

    def search_postings(self, **kwargs):
        result = super().search_postings(**kwargs)
        calls = len(self.calls)
        for i, p in enumerate(result.postings):
            p.company, p.location = f"Employer {i}", "Bangalore"
            p.created = p.created + timedelta(minutes=calls)
        return result


def test_f0_counts_the_first_search_even_when_reposts_replace_its_postings(make_context):
    out = run(
        build_graph(InMemorySaver(serde=SERDE)),
        make_context(FakeLLM(responses()), RepostingJobs(per_call=5)),
        {"raw_request": "x"},
        "reposts",
    )
    brief = out["brief"]
    first = out["first_relevant_ids"]
    assert first and not set(first) & set(out["relevant_ids"])  # every city posting was replaced by a repost
    f0 = brief.facts[0]
    assert f0.postings == len(first) and f0.evidence == first  # still counted, as the city search found them
    assert set(first) <= {src.id for src in brief.sources}  # and each one can be opened in the brief


def test_skills_are_measured_across_full_ad_texts(make_context):
    proposed = SkillCandidates(skills=["SQL", "Python", "R", "Power BI", "Postgres"])
    jobs = FakeJobs(base=63, skill_counts={"SQL": 50, "Python": 35, "Power BI": 25})  # PostgreSQL count fails
    out = run(
        build_graph(InMemorySaver(serde=SERDE)),
        make_context(FakeLLM(responses({SkillCandidates: [proposed]})), jobs),
        {"raw_request": "x"},
        "fulltext",
    )
    brief = out["brief"]
    measured = [c["phrase"] for c in jobs.count_calls if c["phrase"]]
    assert "R" not in measured  # too short to count by keyword
    assert measured.count("PostgreSQL") == 1  # Postgres merged with the snippets' PostgreSQL: measured once
    assert [(s.name, s.count) for s in brief.stats.skills] == [("SQL", 50), ("Python", 35), ("Power BI", 25)]
    assert brief.recommendations.top_skills[:3] == ["SQL", "Python", "Power BI"]
    assert "full ad text" in brief.stats.skills_basis
    sql = next(f for f in brief.facts if f.text.startswith("SQL"))
    assert "50 of 63" in sql.text and sql.postings == 63 and sql.confidence == "High"
    assert any("PostgreSQL" in e for e in brief.run_notes.errors)  # a failed count is reported, not fatal
    assert "may be incomplete" not in brief.stats.skills_basis  # every batch and the proposal worked


def test_a_partial_skill_list_says_so_and_is_not_high_confidence(make_context):
    # seen live with Gemini overloaded: skill extraction failed and Python was never measured, yet skills read High
    proposed = SkillCandidates(skills=["SQL", "Power BI"])
    jobs = FakeJobs(base=63, skill_counts={"SQL": 50, "Power BI": 25})
    out = run(
        build_graph(InMemorySaver(serde=SERDE)),
        make_context(FakeLLM(responses({SkillCandidates: [proposed], BatchSkills: []})), jobs),  # every batch fails
        {"raw_request": "x"},
        "partial-skills",
    )
    brief = out["brief"]
    expected = brief.stats.relevant
    assert f"may be incomplete: skills could not be read from {expected} of {expected} postings" in (
        brief.stats.skills_basis
    )
    sql = next(f for f in brief.facts if f.text.startswith("SQL"))
    assert "50 of 63" in sql.text and sql.confidence == "Medium"  # the count is exact; the list is partial
    caveat = next(f for f in brief.facts if f.text.startswith("The skill list may be incomplete"))
    assert caveat.confidence == "Low"


def test_observed_skills_keep_their_slots_when_the_model_proposes_many(make_context):
    # Twelve model guesses used to fill every slot first, so skills seen in the postings were never measured.
    guesses = SkillCandidates(skills=[f"Guess Skill {i}" for i in range(12)])
    jobs = FakeJobs(base=63, skill_counts={"SQL": 50, "PostgreSQL": 30})
    run(
        build_graph(InMemorySaver(serde=SERDE)),
        make_context(FakeLLM(responses({SkillCandidates: [guesses]})), jobs),
        {"raw_request": "x"},
        "slots",
    )
    measured = [c["phrase"] for c in jobs.count_calls if c["phrase"]]
    assert {"SQL", "PostgreSQL"} <= set(measured)  # observed in every snippet: measured, not crowded out
    assert len(measured) == 12  # the slot budget is unchanged


def test_skills_fall_back_to_snippets_when_too_few_titles_match(make_context):
    jobs = FakeJobs(base=4)
    out = run(
        build_graph(InMemorySaver(serde=SERDE)), make_context(FakeLLM(responses()), jobs), {"raw_request": "x"}, "fb"
    )
    assert "snippets" in out["brief"].stats.skills_basis
    assert any("too few to count skills" in a for a in out["brief"].run_notes.assumptions)


def test_more_than_200_postings_are_analysed_in_parallel_batches(make_context):
    llm = FakeLLM(responses({SearchPlan: [plan(titles=["Data Analyst", "BI Analyst", "Analytics Analyst"])]}))
    jobs = FakeJobs(per_call=80)  # 3 variants x 80 = 240 postings
    out = run(build_graph(InMemorySaver(serde=SERDE)), make_context(llm, jobs), {"raw_request": "x"}, "b2")
    assert len(out["relevant_ids"]) == 240
    assert llm.calls.count("BatchSkills") == 5  # 240 / 50 per batch, rounded up
    assert out["brief"].stats.analysed == 240  # every batch merged by the reducer


def test_invented_numbers_are_rejected_then_replaced_from_facts(make_context):
    bad = BriefDraft(
        summary="Salaries will rise 17% next year.",
        insights=[DraftInsight(fact_ids=["F1"], statement="Roughly 999 openings exist.")],
        recommended_title="Data Analyst",
        outlook_reason="x",
    )
    llm = FakeLLM(responses({BriefDraft: [bad]}))
    out = run(build_graph(InMemorySaver(serde=SERDE)), make_context(llm, FakeJobs()), {"raw_request": "x"}, "b3")
    brief = out["brief"]
    assert llm.calls.count("BriefDraft") == 2  # one retry with the validator's complaints
    assert "17" not in brief.summary and all("999" not in i.statement for i in brief.insights)
    assert any("number check" in a for a in brief.run_notes.assumptions)


def test_llm_outage_during_analysis_still_yields_a_brief(make_context):
    llm = FakeLLM({HiringRequest: [REQUEST], ClarityAssessment: [CLEAR], SearchPlan: [plan()]})  # no batch/brief
    out = run(build_graph(InMemorySaver(serde=SERDE)), make_context(llm, FakeJobs()), {"raw_request": "x"}, "b4")
    brief = out["brief"]
    assert brief.summary and brief.insights and brief.outlook.reason
    assert any("skills batch" in e for e in brief.run_notes.errors)
    assert brief.stats.analysed == 0 and brief.recommendations.top_skills == []


def padded_draft(messages) -> BriefDraft:
    """What the live model did with a single 'nothing found' fact: four rewordings of it."""
    return good_draft(messages).model_copy(
        update={"insights": [DraftInsight(fact_ids=["F1"], statement=f"Wording {i} of no postings.") for i in range(4)]}
    )


def test_no_relevant_postings_gives_an_honest_empty_brief(make_context):
    out = run(
        build_graph(InMemorySaver(serde=SERDE)),
        make_context(FakeLLM(responses({BriefDraft: [padded_draft]})), FakeJobs(per_call=0)),
        {"raw_request": "x"},
        "b5",
    )
    brief = out["brief"]
    assert out["fetch_attempts"] == 3  # broadened twice first
    assert brief.facts[0].id == "F0"  # broadened: the market asked about comes first
    assert "As requested (Bangalore, last 30 days): 'Data Analyst' no keyword matches" in brief.facts[0].text
    assert "No relevant postings" in brief.facts[1].text
    assert brief.recommendations.salary_band is None and brief.outlook.confidence == "Low"
    assert len(brief.insights) == len(brief.facts) == 2  # padding cut: never more insights than facts
    # the searches worked and found nothing: a brief, worded as an empty result rather than a measured verdict
    assert "no matching postings found in this search, even after broadening" in brief.outlook.factors[0]
    assert "only 0" not in render_markdown(brief)


# ---------------------------------------------------------------- plan review (pause #2)


@pytest.mark.parametrize(
    ("resume", "check"),
    [
        ("approve", lambda p: p.max_days_old == 30),
        ({"action": "approve"}, lambda p: p.max_days_old == 30),
        (
            {"plan": {"max_days_old": 90, "location": "Mumbai"}},
            lambda p: (p.max_days_old, p.location) == (90, "Mumbai"),
        ),
        ({"max_days_old": "not a number"}, lambda p: p.max_days_old == 30),  # invalid edit: original plan kept
    ],
)
def test_plan_review_pauses_then_applies_the_answer(make_context, resume, check):
    jobs = FakeJobs()
    ctx, graph = make_context(FakeLLM(responses()), jobs, review_plan=True), build_graph(InMemorySaver(serde=SERDE))
    out = run(graph, ctx, {"raw_request": "x"}, "r")
    assert out["__interrupt__"][0].value["type"] == "plan_review" and jobs.calls == []  # nothing fetched yet
    out = run(graph, ctx, Command(resume=resume), "r")
    assert check(out["plan"]) and "brief" in out


def test_plan_review_free_text_is_applied_by_the_llm(make_context):
    edited = plan().model_copy(update={"title_variants": ["Data Analyst", "BI Analyst"]})
    llm = FakeLLM(responses({SearchPlan: [plan(), edited]}))
    ctx, graph = make_context(llm, FakeJobs(), review_plan=True), build_graph(InMemorySaver(serde=SERDE))
    run(graph, ctx, {"raw_request": "x"}, "r2")
    out = run(graph, ctx, Command(resume="also search BI Analyst"), "r2")
    assert "BI Analyst" in out["plan"].title_variants
    assert any("edited the search plan" in a for a in out["assumptions"])


def test_plan_review_free_text_with_the_llm_down_keeps_the_plan(make_context):
    llm = FakeLLM(responses({SearchPlan: [plan()]}))
    ctx, graph = make_context(llm, FakeJobs(), review_plan=True), build_graph(InMemorySaver(serde=SERDE))
    run(graph, ctx, {"raw_request": "x"}, "r4")
    llm.fail = True  # the outage starts while the user is reading the plan
    out = run(graph, ctx, Command(resume="add BI analyst"), "r4")
    assert out["plan"] == plan() and any("could not apply the requested changes" in e for e in out["errors"])


def test_plan_edited_to_an_unsupported_country_stops_before_fetching(make_context):
    jobs = FakeJobs()
    ctx, graph = make_context(FakeLLM(responses()), jobs, review_plan=True), build_graph(InMemorySaver(serde=SERDE))
    run(graph, ctx, {"raw_request": "x"}, "r3")
    out = run(graph, ctx, Command(resume={"country_code": "jp"}), "r3")
    assert jobs.calls == [] and "brief" not in out


# ---------------------------------------------------------------- long-term memory (Store)


def test_preferences_carry_over_to_the_next_run(make_context):
    store = InMemoryStore()
    graph = build_graph(InMemorySaver(serde=SERDE), store=store)
    monthly = REQUEST.model_copy(update={"pay_period": "monthly"})
    run(
        graph,
        make_context(FakeLLM(responses({HiringRequest: [monthly]})), FakeJobs()),
        {"raw_request": "x per month"},
        "p1",
    )
    assert store.get(("preferences", "local"), "defaults").value == {"pay_period": "monthly"}

    out = run(graph, make_context(FakeLLM(responses()), FakeJobs()), {"raw_request": "x"}, "p2")  # new thread
    assert out["preferences"] == {"pay_period": "monthly"}
    assert out["brief"].stats.salary.period == "monthly"
    assert any("saved preference" in a for a in out["brief"].run_notes.assumptions)


def test_advertised_title_must_be_the_role_or_a_title_seen_in_the_postings():
    from scout.nodes.analyse import _advertised_title
    from scout.schemas import Count, MarketStats

    stats = MarketStats.model_construct(
        relevant=40,
        top_titles=[Count(name="Data Analyst", count=25, share=0.62), Count(name="BI Analyst", count=6, share=0.15)],
    )
    # an invented title falls back to the most common one, and the reason is its own count
    assert _advertised_title("Data Ninja", "Data Analyst", stats) == (
        "Data Analyst",
        "Used by 25 of the 40 relevant postings (the most common title).",
    )
    assert _advertised_title("bi analyst", "Data Analyst", stats) == (
        "BI Analyst",
        "Used by 6 of the 40 relevant postings.",
    )
    assert _advertised_title("Analytics Lead", "Analytics Lead", stats)[1].startswith(
        "The requested role, kept as asked"
    )
    empty = MarketStats.model_construct(relevant=0, top_titles=[])
    assert _advertised_title("Data Ninja", "Data Analyst", empty)[0] == "Data Analyst"


def test_published_pay_keeps_cents_so_it_matches_the_value_used():
    from scout.nodes.analyse import _source
    from scout.schemas import Posting

    hourly = Posting(id="h", title="Barista", query="Barista", salary_min=22.5, salary_max=24.0)
    assert _source(hourly, "USD").pay == "USD 22.50-24"  # not "USD 22-24" beside a used value of 22.50
    annual = Posting(id="a", title="Data Analyst", query="Data Analyst", salary_min=700_000, salary_max=900_000)
    assert _source(annual, "INR").pay == "INR 700,000-900,000 a year"  # Adzuna India pay is always yearly
