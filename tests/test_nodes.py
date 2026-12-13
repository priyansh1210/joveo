"""Node helpers that parse untrusted input: the user's answers and the model's tool arguments."""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage
from langgraph.runtime import Runtime

from conftest import FakeJobs, FakeLLM
from scout.nodes.analyse import _measurable
from scout.nodes.intake import _normalise_answers
from scout.nodes.search import _ensure_broader, _guard_args, fetch_postings
from scout.schemas import HiringRequest, SearchPlan

PLAN = SearchPlan(
    title_variants=["Data Analyst"],
    location="Bangalore",
    country_code="in",
    max_days_old=30,
    relevance_keywords=["analyst"],
    rationale="t",
)


@pytest.mark.parametrize(
    ("resume", "expected"),
    [
        (["Software", "Austin"], ["Software", "Austin"]),
        ({"answers": ["Software", "Austin"]}, ["Software", "Austin"]),  # web UI shape
        ({"0": "Software", "1": "Austin"}, ["Software", "Austin"]),  # JSON turns int keys into strings
        ({0: "Software"}, ["Software", "(no answer)"]),
        ("software engineers in Austin", ["software engineers in Austin", "(no answer)"]),
        (None, ["(no answer)", "(no answer)"]),
        (["a", "b", "extra"], ["a", "b"]),
    ],
)
def test_answers_are_normalised_to_one_per_question(resume, expected):
    assert _normalise_answers(resume, 2) == expected


def test_tool_args_from_the_model_are_validated():
    args = _guard_args({"what": "BI Analyst", "country": "us", "max_results": "about 100"}, PLAN, per_query=50)
    assert args["max_results"] == 50  # unparseable number falls back instead of crashing
    assert args["country"] == "in" and args["max_days_old"] == 30  # the plan stays authoritative
    assert args["where"] == "Bangalore"


def test_the_model_cannot_move_the_search_away_from_the_approved_location():
    # the plan approved Bangalore; a tool call for Mumbai (or for the whole country) still searches Bangalore
    for where in ("Mumbai", ""):
        assert _guard_args({"what": "Data Analyst", "where": where, "country": "in"}, PLAN, 50)["where"] == "Bangalore"


def test_an_approved_location_is_the_one_that_reaches_the_jobs_api(make_context):
    class MovesToMumbai(FakeLLM):
        def with_tools(self, tools, messages):
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "search_jobs",
                        "id": "1",
                        "args": {"what": "Data Analyst", "where": "Mumbai", "country": "in"},
                    }
                ],
            )

    jobs = FakeJobs(per_call=3)
    fetch_postings({"plan": PLAN}, Runtime(context=make_context(MovesToMumbai({}), jobs)))
    assert [c["where"] for c in jobs.calls] == ["Bangalore"]


def test_broadening_never_narrows_even_if_the_model_proposes_it():
    narrower = PLAN.model_copy(update={"title_variants": ["Data Analyst"], "max_days_old": 7, "country_code": "us"})
    plan = _ensure_broader(PLAN, narrower, retry_no=1)
    assert plan.max_days_old >= PLAN.max_days_old
    assert plan.country_code == "in"
    assert plan.max_days_old > PLAN.max_days_old or plan.location != PLAN.location  # it really is wider


@pytest.mark.parametrize(
    ("skill", "ok"),
    [
        ("SQL", True),
        ("Power BI", True),
        ("stakeholder management", True),
        ("R", False),
        ("Go", False),
        ("C++", False),
        ("Node.js", False),
    ],
)
def test_only_distinctive_skill_names_are_keyword_counted(skill, ok):
    assert _measurable(skill) is ok


@pytest.mark.parametrize(
    ("given", "kept"), [("usd", "USD"), (" INR ", "INR"), ("rupees", None), ("$", None), (None, None)]
)
def test_only_iso_currency_codes_are_kept(given, kept):
    assert HiringRequest(currency=given).currency == kept
