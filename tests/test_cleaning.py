from __future__ import annotations

from datetime import UTC, datetime

import pytest

from scout.cleaning import conflicts_with_level, is_relevant, remove_near_duplicates
from scout.schemas import Posting, SearchPlan


def posting(id_: str, title: str, day: int, company: str = "Acme") -> Posting:
    return Posting(
        id=id_, title=title, company=company, location="Bangalore", created=datetime(2026, 12, day, tzinfo=UTC)
    )


def test_reposts_collapse_to_the_newest_copy():
    kept, removed = remove_near_duplicates(
        [
            posting("1", "Data Analyst", 1),
            posting("2", "data analyst ", 5),  # same job re-posted under a new id
            posting("3", "Data Analyst", 3, company="Other"),
        ]
    )
    assert removed == 1
    assert {p.id for p in kept} == {"2", "3"}


def test_relevance_needs_all_words_of_a_keyword_and_respects_exclusions():
    plan = SearchPlan(
        title_variants=["Software Engineer"],
        location="Austin",
        country_code="us",
        relevance_keywords=["software engineer", "developer"],
        exclude_keywords=["civil"],
        rationale="t",
    )
    assert is_relevant("Senior Software Engineer", plan)
    assert is_relevant("Backend Developer", plan)
    assert not is_relevant("Software Sales Manager", plan)  # 'software' alone is not enough
    assert not is_relevant("Civil Engineer - Software Tools", plan)


def test_generic_keywords_alone_do_not_make_a_title_relevant():
    # Real false positive from a live run: the model sent 'data' as a relevance keyword.
    plan = SearchPlan(
        title_variants=["Data Analyst"],
        location="Bangalore",
        country_code="in",
        relevance_keywords=["data", "analyst"],
        rationale="t",
    )
    assert is_relevant("Senior Data Analyst", plan)
    assert not is_relevant("Sr Product Performance Specialist, Farm Data", plan)


@pytest.mark.parametrize(
    ("title", "wanted", "dropped"),
    [
        ("Junior Data Analyst", "senior", True),  # two steps below
        ("Data Analyst Intern", "senior", True),
        ("Lead Data Analyst", "senior", False),  # one step: senior searches keep leads
        ("Data Analyst", "senior", False),  # no level stated: always kept
        ("Senior Data Analyst", "junior", True),
        ("Graduate Trainee Data Analyst", "intern", False),
        ("SDE 2 (Backend)", "intern", True),  # seen live for "SDE Intern": a full job stating no level we know
        ("Software Engineer", "intern", True),  # an intern request keeps only titles that say so
        ("SDE Internship", "intern", False),
        ("Head of Data", "mid", True),
        ("Senior / Junior Data Analyst", "junior", False),  # states several: kept if any fits
        ("Junior Data Analyst", None, False),  # no seniority asked for
        ("Junior Data Analyst", "any", False),
        ("Sr. Data Analyst", "junior", True),  # abbreviations count
        ("Data Entry Operator", "senior", False),  # "entry" names the job here, not a level
    ],
)
def test_seniority_drops_only_titles_that_state_a_level_far_from_the_one_asked(title, wanted, dropped):
    assert conflicts_with_level(title, wanted) is dropped
