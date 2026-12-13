"""The deterministic statistics behind every number in the brief."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from scout.analysis import (
    _company_key,
    build_stats_and_facts,
    confidence,
    count_by,
    demand_and_evidence,
    numbers_in,
    outlook,
    recency,
    requested_scope_fact,
    salary_stats,
    skill_counts,
    unsupported_numbers,
)
from scout.schemas import Fact, Posting, SearchCall

TODAY = date(2026, 12, 12)


def post(i, lo=None, hi=None, predicted=False, company="Acme", title="Data Analyst", days=1) -> Posting:
    created = datetime(2026, 12, 12, tzinfo=UTC) - timedelta(days=days) if days is not None else None
    return Posting(
        id=str(i),
        title=title,
        company=company,
        salary_min=lo,
        salary_max=hi,
        salary_is_predicted=predicted,
        created=created,
    )


# ---------------------------------------------------------------- confidence thresholds


@pytest.mark.parametrize(
    ("n", "mixed", "level"),
    [
        (30, False, "High"),
        (29, False, "Medium"),
        (10, False, "Medium"),
        (9, False, "Low"),
        (30, True, "Medium"),
        (10, True, "Low"),
        (0, False, "Low"),
    ],
)
def test_confidence_thresholds(n, mixed, level):
    assert confidence(n, mixed) == level


# ---------------------------------------------------------------- salary


def test_salary_median_and_middle_50_in_one_period():
    postings = [post(i, v, v) for i, v in enumerate([600_000, 800_000, 1_000_000, 1_200_000, 1_400_000])]
    s = salary_stats(postings, "INR")
    assert (s.median, s.p25, s.p75, s.n) == (1_000_000, 800_000, 1_200_000, 5)
    monthly = salary_stats(postings, "INR", "monthly")
    assert monthly.median == pytest.approx(83_300)  # 1,000,000 / 12, rounded to the nearest 100


def test_adzuna_estimates_are_not_disclosed_pay():
    s = salary_stats([post(1, 50_000, 60_000), post(2, 90_000, 90_000, predicted=True), post(3)], "USD")
    assert s.disclosed == 1 and s.predicted_excluded == 1 and s.n == 1
    assert s.share_disclosed == pytest.approx(0.333, abs=0.001)
    assert s.median == 55_000


def test_hourly_pay_is_annualised_and_recorded():
    s = salary_stats([post(1, 13, 13), post(2, 30_000, 30_000)], "GBP")  # seen live: GB care roles at 13.0
    assert s.converted == {"hourly": 1}
    assert s.median == pytest.approx((13 * 2080 + 30_000) / 2, abs=500)


def test_min_and_max_in_different_periods_are_excluded_not_averaged():
    s = salary_stats([post(1, 37, 25_949), post(2, 28_000, 30_000)], "GBP")  # seen live: 37 .. 25,949
    assert s.inconsistent_excluded == 1 and s.n == 1 and s.median == 29_000


def test_inr_annual_salary_is_not_mistaken_for_monthly():
    assert salary_stats([post(1, 600_000, 600_000)], "INR").converted == {}


def test_inr_pay_is_always_yearly_as_the_jobs_api_gives_it():
    # Seen live on adzuna.in: an SDE Intern ad shown as "12000 per month" arrives as 144,000 (already yearly).
    # The old rule read it as monthly and multiplied by 12 again (1,728,000).
    s = salary_stats([post(1, 144_000, 144_000), post(2, 60_000, 100_000), post(3, 200_000, 300_000)], "INR")
    assert s.converted == {} and s.n == 3
    assert s.median == 144_000


def test_inr_yearly_pay_below_any_real_wage_is_excluded_not_inflated():
    # Seen live: 864 (an ad reading "0.0000864 lacs/annum") and 10,000-20,000 labelled "per year" by Adzuna.
    s = salary_stats([post(1, 864, 864), post(2, 10_000, 20_000), post(3, 144_000, 144_000)], "INR")
    assert s.too_low_excluded == 2 and s.n == 1 and s.median == 144_000


def test_salary_evidence_is_exactly_the_salaries_used():
    postings = [
        post("a", 50_000, 60_000),
        post("b", 30, 30),  # hourly: used, annualised
        post("c", 70_000, 70_000),
        post("d", 2_000_000, 2_000_000),  # outlier: shown pay, but excluded
        post("e", 37, 25_949),  # min and max in different periods: excluded
        post("f", 90_000, 90_000, predicted=True),  # Adzuna estimate: excluded
    ]
    stats, facts = build_stats_and_facts(
        postings,
        {},
        today=TODAY,
        window_days=30,
        currency="USD",
        period="annual",
        place="Austin",
        total_available=6,
    )
    s = stats.salary
    assert [(pt.posting_id, pt.read_as) for pt in s.points] == [("a", "annual"), ("b", "hourly"), ("c", "annual")]
    assert s.n == len(s.points) == 3 and s.points[1].value == 30 * 2080
    median_fact = next(f for f in facts if f.text.startswith("Median disclosed pay"))
    assert median_fact.evidence == ["a", "b", "c"]  # not d, e or f, which also show pay
    disclosure_fact = next(f for f in facts if "disclose pay" in f.text)
    assert set(disclosure_fact.evidence) == {"a", "b", "c", "d", "e"}  # disclosure is about every published figure


def test_requested_scope_fact_reports_the_market_asked_about():
    first = [post(i, 800_000 + 100_000 * i, 900_000 + 100_000 * i) for i in range(4)]
    call = SearchCall(
        attempt=1,
        what="Data Analyst",
        where="Bengaluru",
        country="in",
        max_days_old=30,
        requested=50,
        fetched=4,
        total_available=12,
    )
    f0 = requested_scope_fact(
        first,
        [call],
        country="India",
        needed=30,
        wider="'Data Analyst' in India, last 90 days",
        currency="INR",
        period="annual",
        min_band=3,
    )
    assert f0.id == "F0" and f0.postings == 4 and f0.evidence == ["0", "1", "2", "3"]
    assert f0.text.startswith(
        "As requested (Bengaluru, last 30 days): 'Data Analyst' 12 keyword matches. "
        "Together 4 unique relevant postings. "
        "That is below the 30 needed"
    )
    assert "In the requested area, median disclosed pay was INR 1,000,000 per year (4 postings)." in f0.text
    assert numbers_in(f0.text) >= {"12", "4", "30", "90", "1000000"}  # every number can be cited by the brief


def test_requested_scope_fact_when_the_first_search_failed():
    # an Adzuna timeout on the first attempt: no count to report, and nothing relevant from it
    call = SearchCall(
        attempt=1,
        what="Nurse",
        where="Leeds",
        country="gb",
        max_days_old=30,
        requested=50,
        fetched=0,
        total_available=None,
        error="timeout",
    )
    f0 = requested_scope_fact(
        [],
        [call],
        country="United Kingdom",
        needed=30,
        wider="'Nurse' in United Kingdom, last 90 days",
        currency="GBP",
        period="annual",
        min_band=3,
    )
    # a failure must never read as an empty local market
    assert f0.text.startswith(
        "As requested (Leeds, last 30 days), the search failed (timeout), so the requested market could not be measured"
    )
    assert "none relevant" not in f0.text and f0.postings == 0 and f0.confidence == "Low"


def test_requested_scope_fact_flags_a_partly_failed_search():
    ok = SearchCall(
        attempt=1,
        what="Nurse",
        where="Leeds",
        country="gb",
        max_days_old=30,
        requested=50,
        fetched=3,
        total_available=3,
    )
    bad = ok.model_copy(update={"what": "RN", "fetched": 0, "total_available": None, "error": "HTTP 503"})
    f0 = requested_scope_fact(
        [post(i) for i in range(3)],
        [ok, bad],
        country="United Kingdom",
        needed=30,
        wider="x",
        currency="GBP",
        period="annual",
        min_band=3,
    )
    assert "'Nurse' 3 keyword matches; 'RN' search failed. Together 3 unique relevant postings confirmed" in f0.text
    assert "there may be more" in f0.text


def _first_call(what: str, fetched: int, listed: int | None, error: str | None = None) -> SearchCall:
    return SearchCall(
        attempt=1,
        what=what,
        where="Bengaluru",
        country="in",
        max_days_old=30,
        requested=100,
        fetched=fetched,
        total_available=listed,
        error=error,
    )


def _f0(first: list[Posting], calls: list[SearchCall]) -> Fact:
    kw = {"country": "India", "needed": 30, "wider": "x", "currency": "INR", "period": "annual", "min_band": 3}
    return requested_scope_fact(first, calls, **kw)


def test_requested_scope_fact_keeps_each_count_with_its_own_title():
    # seen in review: 'Data Analyst' listed 5 and 'BI Analyst' 56, and F0 said 56 Data Analyst postings
    f0 = _f0([post(i) for i in range(8)], [_first_call("Data Analyst", 5, 5), _first_call("BI Analyst", 50, 56)])
    assert (
        "'Data Analyst' 5 keyword matches; 'BI Analyst' 56 keyword matches. Together 8 unique relevant postings."
        in f0.text
    )
    assert "there may be more" not in f0.text and f0.postings == 8


def test_a_later_page_timeout_keeps_the_postings_that_arrived():
    # page 1 brought 50 postings (8 relevant), then page 2 timed out: a partial result, not a failure
    f0 = _f0([post(i) for i in range(8)], [_first_call("Data Analyst", 50, 120, error="timeout")])
    assert "'Data Analyst' 120 keyword matches, ended early. Together 8 unique relevant postings confirmed" in f0.text
    assert "could not be measured" not in f0.text and f0.postings == 8 and len(f0.evidence) == 8


def test_unreadable_feed_reports_no_pay_rather_than_a_wrong_band():
    # seen live: Singapore software engineers at 960 .. 1,440; read as monthly that is SGD 17,000 a year
    s = salary_stats([post(i, 960 + 120 * i, 1_440 + 120 * i) for i in range(5)], "SGD")
    assert s.disclosed == 5 and s.unreadable_excluded == 5
    assert s.n == 0 and s.median is None  # never a band from figures we can't read


def test_swapped_min_max_and_no_salary_at_all():
    assert salary_stats([post(1, 90_000, 70_000)], "USD").median == 80_000
    none = salary_stats([post(1), post(2)], "USD")
    assert none.n == 0 and none.median is None and none.share_disclosed == 0


# ---------------------------------------------------------------- skills, employers, recency


def test_skills_counted_once_per_posting_with_variants_merged():
    skills, covered = skill_counts(
        {
            "a": ["Postgres", "PostgreSQL", "SQL"],  # same skill twice in one posting: counts once
            "b": ["postgresql", "Power BI"],
            "c": ["PowerBI", "power-bi"],
            "d": [],
        }
    )
    by_name = {s.name: s.count for s in skills}
    assert by_name["PostgreSQL"] == 2
    assert sum(v for k, v in by_name.items() if k.lower().replace(" ", "") == "powerbi") == 2
    assert covered == 3
    assert skills[0].share == 0.5  # 2 of 4 analysed postings


def test_employer_names_merge_legal_suffixes():
    top, distinct, _ = count_by(["Infosys Ltd", "Infosys Limited", "infosys", "TCS", None, ""], keyfn=_company_key)
    assert distinct == 2 and top[0].count == 3


def test_recency_is_cumulative_and_counts_undated():
    r = recency([post(1, days=2), post(2, days=10), post(3, days=40), post(4, days=None)], TODAY)
    assert r == {"last_7_days": 1, "last_14_days": 2, "last_30_days": 2, "undated": 1}


# ---------------------------------------------------------------- outlook and facts


def _stats(n, employers, fresh_days=1, window=30, broadened=False):
    postings = [post(i, company=f"Co {i % employers}", days=fresh_days) for i in range(n)]
    stats, facts = build_stats_and_facts(
        postings,
        {},
        today=TODAY,
        window_days=window,
        currency="INR",
        period="annual",
        place="Pune",
        total_available=n,
    )
    return outlook(stats, broadened), facts


def test_outlook_labels_follow_the_rubric():
    assert _stats(200, 150)[0][0] == "Hard to fill"  # high volume + many employers + fresh
    assert _stats(60, 40, fresh_days=20)[0][0] == "Competitive"  # moderate volume + many employers
    assert _stats(12, 3, fresh_days=20)[0][0] == "Favourable"  # low volume, concentrated, slow
    label, factors, conf = _stats(4, 4, broadened=True)[0]
    assert label == "Hard to fill" and conf == "Low" and "niche" in factors[0]


def test_recency_is_not_scored_in_a_window_shorter_than_30_days():
    # seen live: a plan edited to 7 days scored "100% posted in the last 7 days (+1)", true by construction
    _, factors, _ = _stats(100, 60, window=7)[0]
    assert "recency not scored: the search covers only 7 days (+0)" in factors
    assert not any("active hiring" in f for f in factors)


def _readings(n, employers, broadened=False):
    postings = [post(i, company=f"Co {i % employers}") for i in range(n)]
    stats, _ = build_stats_and_facts(
        postings, {}, today=TODAY, window_days=30, currency="INR", period="annual", place="Pune", total_available=n
    )
    return demand_and_evidence(stats, broadened)


def test_demand_and_evidence_are_read_separately_from_the_label():
    # the reviewer's case: "Hard to fill" from 4 ads after broadening reads as low demand on limited evidence
    assert _readings(4, 4, broadened=True) == ("Low", "Limited")
    assert _readings(200, 150) == ("High", "Strong")
    assert _readings(60, 40) == ("Moderate", "Strong")
    assert _readings(60, 40, broadened=True) == ("Moderate", "Moderate")  # a wider search isn't the market asked
    assert _readings(12, 3) == ("Low", "Moderate")


def test_outlook_confidence_never_high_without_supply_data():
    assert _stats(300, 200)[0][2] == "Medium"


def test_facts_with_no_postings_say_so_and_never_invent_pay():
    (label, _, conf), facts = _stats(0, 1)
    assert len(facts) == 1 and "No relevant postings" in facts[0].text and conf == "Low"
    assert label in {"Favourable", "Competitive", "Hard to fill"}  # always exactly one label


def test_every_fact_carries_its_posting_count_and_evidence():
    _, facts = _stats(40, 20)
    assert facts[0].postings == 40 and facts[0].confidence == "High" and len(facts[0].evidence) == 25


# ---------------------------------------------------------------- number check


def test_numbers_are_normalised_across_formats():
    assert numbers_in("INR 1,20,000 and 120000 and 45.0% and 3.5") == {"120000", "45", "3.5"}


def test_invented_numbers_are_caught_but_small_counts_pass():
    allowed = numbers_in("Median disclosed pay is INR 1,000,000 per year (based on 12 postings).")
    assert unsupported_numbers("Pay centres on INR 10,00,000 across 12 postings; top 3 skills.", allowed) == []
    assert unsupported_numbers("Expect about 15% more postings next quarter.", allowed) == ["15"]


def test_implausible_pay_is_excluded_as_an_outlier():
    postings = [post(i, v, v) for i, v in enumerate([150_000, 160_000, 170_000, 180_000])] + [post(9, 2_000, 2_000)]
    s = salary_stats(postings, "USD")  # seen live: a 'USD 2,000' founding-engineer posting
    assert s.outliers_excluded == 1 and s.n == 4 and s.median == 165_000


def test_market_volume_and_recency_use_api_counts_when_we_only_fetched_a_sample():
    from scout.schemas import MarketCounts

    postings = [post(i, company=f"Co {i}", days=1) for i in range(40)]  # the sample looks very fresh...
    counts = MarketCounts(title="Software Engineer", base=394, last_7_days=59, last_14_days=150)
    stats, facts = build_stats_and_facts(
        postings,
        {},
        today=TODAY,
        window_days=30,
        currency="USD",
        period="annual",
        place="Austin",
        total_available=1056,
        counts=counts,
    )
    assert stats.market_postings == 394 and stats.relevant == 40
    assert "lists 394 postings" in facts[0].text and "sample of 40" in facts[0].text
    assert "59 (15%)" in facts[1].text  # ...but the market is not: recency comes from the API counts
    label, factors, _ = outlook(stats, broadened=False)
    assert "high demand" in factors[0]  # volume scored on 394, not the sample of 40
    assert "steady hiring: 15%" in factors[2]
    assert label == "Competitive"  # the fresh-looking sample alone would have scored "Hard to fill"


def test_small_markets_keep_sample_recency():
    postings = [post(i, company=f"Co {i}", days=i) for i in range(20)]
    stats, facts = build_stats_and_facts(
        postings,
        {},
        today=TODAY,
        window_days=30,
        currency="USD",
        period="annual",
        place="Pune",
        total_available=20,
    )
    assert stats.share_last_7_days == 0.4 and "8 of 20 dated postings" in facts[1].text
