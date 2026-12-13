"""End-to-end graph behaviour: both routing decisions, the pause/resume, and graceful failure."""

from __future__ import annotations

import uuid

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from conftest import FakeJobs, FakeLLM
from scout.graph import SERDE, build_graph
from scout.schemas import ClarityAssessment, HiringRequest, SearchPlan

CLEAR = ClarityAssessment(is_clear=True)
UNCLEAR = ClarityAssessment(
    is_clear=False,
    ambiguities=["'Engineer' spans several fields", "'Texas' is a whole state"],
    questions=["Which kind of engineer?", "Which city in Texas?"],
    assumptions_if_unanswered=["Software engineer", "Whole state of Texas"],
)


def plan(country: str = "in", **kw) -> SearchPlan:
    return SearchPlan(
        title_variants=kw.get("titles", ["Data Analyst"]),
        location=kw.get("location", "Bangalore"),
        country_code=country,
        relevance_keywords=kw.get("keywords", ["analyst"]),
        rationale="test",
    )


def run(graph, ctx, payload, thread):
    return graph.invoke(payload, {"configurable": {"thread_id": thread}}, context=ctx)


def test_clear_request_goes_straight_through(make_context):
    llm = FakeLLM(
        {
            HiringRequest: [HiringRequest(role="Data Analyst", location="Bangalore", country_code="in")],
            ClarityAssessment: [CLEAR],
            SearchPlan: [plan()],
        }
    )
    graph = build_graph(InMemorySaver(serde=SERDE))
    out = run(graph, make_context(llm, FakeJobs(per_call=40)), {"raw_request": "Data Analyst, Bangalore"}, "t")

    assert "__interrupt__" not in out
    assert out.get("qa_log", []) == []
    assert out["fetch_attempts"] == 1  # enough postings first time: no broadening
    assert len(out["relevant_ids"]) == 40


def test_ambiguous_request_pauses_then_resumes_on_same_thread(make_context):
    llm = FakeLLM(
        {
            HiringRequest: [
                HiringRequest(role="Engineer", location="Texas", country_code="us"),
                HiringRequest(role="Software Engineer", location="Austin, Texas", country_code="us"),
            ],
            ClarityAssessment: [UNCLEAR, CLEAR],
            SearchPlan: [plan("us", titles=["Software Engineer"], location="Austin")],
        }
    )
    ctx, thread = make_context(llm, FakeJobs()), str(uuid.uuid4())
    graph = build_graph(InMemorySaver(serde=SERDE))

    out = run(graph, ctx, {"raw_request": "Engineer, Texas"}, thread)
    pause = out["__interrupt__"][0].value
    assert pause["questions"] == UNCLEAR.questions
    assert graph.get_state({"configurable": {"thread_id": thread}}).next == ("clarify",)

    out = run(graph, ctx, Command(resume=["Software", "Austin"]), thread)
    assert "__interrupt__" not in out
    assert [(qa.question, qa.answer) for qa in out["qa_log"]] == list(
        zip(UNCLEAR.questions, ["Software", "Austin"], strict=True)
    )
    assert out["request"].role == "Software Engineer"  # answers were folded back into the request


def test_vague_answers_stop_after_max_rounds_and_proceed_on_assumptions(make_context):
    llm = FakeLLM(
        {
            HiringRequest: [HiringRequest(role="Engineer", location="Texas", country_code="us")],
            ClarityAssessment: [UNCLEAR],  # never becomes clear
            SearchPlan: [plan("us", titles=["Engineer"], location="Texas")],
        }
    )
    ctx, thread = make_context(llm, FakeJobs()), "vague"
    graph = build_graph(InMemorySaver(serde=SERDE))

    out = run(graph, ctx, {"raw_request": "Engineer, Texas"}, thread)
    for _ in range(ctx.settings.max_clarify_rounds):
        assert "__interrupt__" in out
        out = run(graph, ctx, Command(resume="not sure"), thread)

    assert "__interrupt__" not in out
    assert out["clarification_rounds"] == ctx.settings.max_clarify_rounds
    assert "Software engineer" in out["assumptions"]


def test_too_few_postings_broadens_at_most_twice(make_context, settings):
    llm = FakeLLM(
        {
            HiringRequest: [HiringRequest(role="Data Analyst", location="Bangalore", country_code="in")],
            ClarityAssessment: [CLEAR],
            SearchPlan: [plan()],  # broaden returns the same plan: the fixed ladder must still widen it
        }
    )
    out = run(
        build_graph(InMemorySaver(serde=SERDE)), make_context(llm, FakeJobs(per_call=5)), {"raw_request": "x"}, "few"
    )

    assert out["fetch_attempts"] == 1 + settings.max_fetch_retries
    broadened = [a for a in out["assumptions"] if "broadened the search" in a]
    assert len(broadened) == settings.max_fetch_retries
    assert all("no change" not in a for a in broadened)
    assert out["plan"].location == ""  # ladder step 2 widened to the whole country


# "sg": seen live, the planner swapped Japan (not covered) for a covered country, and the brief came out
# about Singapore. The country settled at intake must win.
@pytest.mark.parametrize("planned_country", ["jp", "sg"])
def test_unsupported_country_stops_before_searching(make_context, planned_country):
    jobs = FakeJobs()
    llm = FakeLLM(
        {
            HiringRequest: [HiringRequest(role="Data Analyst", location="Tokyo", country_code="jp")],
            ClarityAssessment: [CLEAR],
            SearchPlan: [plan(planned_country, location="Tokyo")],
        }
    )
    out = run(
        build_graph(InMemorySaver(serde=SERDE)), make_context(llm, jobs), {"raw_request": "Data Analyst, Tokyo"}, "jp"
    )

    assert jobs.calls == []
    assert any("No jobs data" in e for e in out["errors"])


def test_unknown_country_says_so_instead_of_no_jobs_data(make_context):
    jobs = FakeJobs()
    out = run(
        build_graph(InMemorySaver(serde=SERDE)),
        make_context(FakeLLM(fail=True), jobs),  # every model down: the plain parser has no country
        {"raw_request": "Datenanalyst, München"},
        "no-country",
    )
    assert jobs.calls == []
    assert any(e.startswith("Could not tell which country 'München'") for e in out["errors"])
    assert not any(e.startswith("No jobs data") for e in out["errors"])


def test_llm_outage_ends_gracefully(make_context):
    out = run(
        build_graph(InMemorySaver(serde=SERDE)),
        make_context(FakeLLM(fail=True), FakeJobs()),
        {"raw_request": "Data Analyst, Bangalore"},
        "llm-down",
    )
    assert out["request"].role == "Data Analyst"  # deterministic fallback parse
    assert out["errors"]  # every failure is reported, none raised


def test_jobs_api_outage_ends_gracefully(make_context, settings):
    llm = FakeLLM(
        {
            HiringRequest: [HiringRequest(role="Data Analyst", location="Bangalore", country_code="in")],
            ClarityAssessment: [CLEAR],
            SearchPlan: [plan()],
        }
    )
    out = run(
        build_graph(InMemorySaver(serde=SERDE)),
        make_context(llm, FakeJobs(error="Adzuna unavailable after retries")),
        {"raw_request": "Data Analyst, Bangalore"},
        "api-down",
    )
    assert out["fetch_attempts"] == 1 + settings.max_fetch_retries
    assert out.get("relevant_ids") == []
    # what the recruiter is told: no brief (never a "Hard to fill" verdict on a market nobody measured), and why
    assert out.get("brief") is None
    assert out["errors"][-1].startswith("The jobs API returned no data in any of")
    assert "Adzuna unavailable" in out["errors"][-1] and "no brief was written" in out["errors"][-1]


def test_no_role_after_max_rounds_stops_instead_of_guessing(make_context):
    jobs = FakeJobs()
    llm = FakeLLM({HiringRequest: [HiringRequest(location="Bangalore", country_code="in")], ClarityAssessment: [CLEAR]})
    ctx, graph = make_context(llm, jobs), build_graph(InMemorySaver(serde=SERDE))
    out = run(graph, ctx, {"raw_request": "Bangalore"}, "no-role")
    for _ in range(ctx.settings.max_clarify_rounds):
        out = run(graph, ctx, Command(resume="not sure"), "no-role")

    assert "__interrupt__" not in out and "plan" not in out
    assert jobs.calls == []  # nothing was researched
    assert any(e.startswith("Stopped: no role") for e in out["errors"])


def test_missing_location_keeps_the_models_own_questions(make_context):
    # seen live: for "Engineer" the guard replaced the model's questions and only "Which location?" was asked
    asks = ["Which kind of engineer: software, civil or mechanical?", "Which city or region?"]
    unclear = ClarityAssessment(is_clear=False, ambiguities=["role", "location"], questions=asks)
    llm = FakeLLM({HiringRequest: [HiringRequest(role="Engineer")], ClarityAssessment: [unclear]})
    out = run(build_graph(InMemorySaver(serde=SERDE)), make_context(llm, FakeJobs()), {"raw_request": "Engineer"}, "e")
    assert out["__interrupt__"][0].value["questions"] == asks


def test_missing_location_the_model_missed_is_asked_anyway(make_context):
    llm = FakeLLM({HiringRequest: [HiringRequest(role="Data Analyst")], ClarityAssessment: [CLEAR]})
    out = run(build_graph(InMemorySaver(serde=SERDE)), make_context(llm, FakeJobs()), {"raw_request": "x"}, "e2")
    assert out["__interrupt__"][0].value["questions"] == ["Which location should I research?"]


def test_model_making_no_tool_calls_is_noted_in_run_notes(make_context):
    llm = FakeLLM(
        {
            HiringRequest: [HiringRequest(role="Data Analyst", location="Bangalore", country_code="in")],
            ClarityAssessment: [CLEAR],
            SearchPlan: [plan()],
        }
    )
    out = run(build_graph(InMemorySaver(serde=SERDE)), make_context(llm, FakeJobs()), {"raw_request": "x"}, "nocalls")
    assert any("made no tool calls" in a for a in out["assumptions"])


def test_a_seniority_asked_for_drops_titles_far_from_it_and_says_so(make_context):
    llm = FakeLLM(
        {
            HiringRequest: [
                HiringRequest(role="Data Analyst", location="Bangalore", country_code="in", seniority="senior")
            ],
            ClarityAssessment: [CLEAR],
            SearchPlan: [plan(titles=["Senior Data Analyst", "Junior Data Analyst", "Data Analyst"])],
        }
    )
    graph = build_graph(InMemorySaver(serde=SERDE))
    out = run(graph, make_context(llm, FakeJobs(per_call=20)), {"raw_request": "Senior Data Analyst, Bangalore"}, "s")

    titles = {out["postings"][i].title for i in out["relevant_ids"]}
    assert titles == {"Senior Data Analyst", "Data Analyst"}  # junior gone; titles with no level stay
    assert [(c.name, c.count) for c in out["left_out"]["level"]] == [("Junior Data Analyst", 20)]
    note = next(a for a in out["brief"].run_notes.assumptions if a.startswith("Of 60 postings fetched"))
    assert note == (
        "Of 60 postings fetched, 40 were kept. Left out: 20 as not at the senior level asked for "
        "('Junior Data Analyst' 20)."
    )


def test_the_left_out_note_adds_up_to_every_posting_fetched(make_context):
    llm = FakeLLM(
        {
            HiringRequest: [HiringRequest(role="Data Analyst", location="Bangalore", country_code="in")],
            ClarityAssessment: [CLEAR],
            SearchPlan: [
                plan(titles=["Data Analyst", "Farm Manager", "Retail Manager", "Store Manager", "Data Entry Operator"])
            ],
        }
    )
    jobs = FakeJobs(per_call=10)
    out = run(build_graph(InMemorySaver(serde=SERDE)), make_context(llm, jobs), {"raw_request": "x"}, "l")
    jobs_left = sum(c.count for c in out["left_out"]["job"])
    assert len(out["relevant_ids"]) + jobs_left + out["duplicates_removed"] == len(out["postings"])
    note = next(a for a in out["brief"].run_notes.assumptions if a.startswith("Of "))
    assert f"Left out: {jobs_left} as a different job (" in note and ", ...)" in note  # 4 titles: top 3 shown


def test_a_work_arrangement_asked_for_is_measured_not_pretended(make_context):
    from scout.verify import verify_brief

    llm = FakeLLM(
        {
            HiringRequest: [
                HiringRequest(role="Data Analyst", location="Bangalore", country_code="in", work_mode="remote")
            ],
            ClarityAssessment: [CLEAR],
            SearchPlan: [plan()],
        }
    )
    jobs = FakeJobs(per_call=40, base=63, skill_counts={"SQL": 50, "remote": 20, "hybrid": 9})
    graph = build_graph(InMemorySaver(serde=SERDE))
    brief = run(graph, make_context(llm, jobs), {"raw_request": "Remote Data Analyst, Bangalore"}, "w")["brief"]

    fact = next(f for f in brief.facts if "mentions 'remote'" in f.text)
    assert "'remote' in 20 (32%) and 'hybrid' in 9 (14%)" in fact.text and "not a confirmed" in fact.text
    assert any("cannot filter by work arrangement" in a for a in brief.run_notes.assumptions)
    assert verify_brief(brief) == []  # a fresh brief, with the new fact, passes the same check as the samples


def test_a_work_arrangement_asked_is_noted_even_when_too_few_ads_to_measure(make_context):
    llm = FakeLLM(
        {
            HiringRequest: [
                HiringRequest(role="Data Analyst", location="Leeds", country_code="gb", work_mode="remote")
            ],
            ClarityAssessment: [CLEAR],
            SearchPlan: [plan("gb", location="Leeds")],
        }
    )
    jobs = FakeJobs(per_call=40, base=4)  # too few titled ads: measure_market returns before counting anything
    brief = run(build_graph(InMemorySaver(serde=SERDE)), make_context(llm, jobs), {"raw_request": "x"}, "r")["brief"]

    note = next(a for a in brief.run_notes.assumptions if "cannot filter by work arrangement" in a)
    assert note.endswith("for the role and place.")  # and no promise of a count that never happened
    assert not [f for f in brief.facts if "mentions 'remote'" in f.text]


def test_no_work_arrangement_asked_means_no_extra_calls(make_context):
    llm = FakeLLM(
        {
            HiringRequest: [HiringRequest(role="Data Analyst", location="Bangalore", country_code="in")],
            ClarityAssessment: [CLEAR],
            SearchPlan: [plan()],
        }
    )
    jobs = FakeJobs(per_call=40, base=63, skill_counts={"SQL": 50, "remote": 20})
    run(
        build_graph(InMemorySaver(serde=SERDE)),
        make_context(llm, jobs),
        {"raw_request": "Data Analyst, Bangalore"},
        "n",
    )
    assert not [c for c in jobs.count_calls if c["phrase"] in ("remote", "hybrid")]
