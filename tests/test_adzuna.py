"""Adzuna client: parsing, pagination, retry on rate limits, no retry on bad keys, cache."""

from __future__ import annotations

import httpx
import pytest
import respx
from tenacity import wait_none

from scout.tools.adzuna import BASE_URL, PAGE_SIZE, AdzunaClient, clean_url, parse_posting


@pytest.fixture(autouse=True)
def no_backoff(monkeypatch):
    monkeypatch.setattr(AdzunaClient._get.retry, "wait", wait_none())


def raw(i: int, **kw) -> dict:
    return {
        "id": str(i),
        "title": "<strong>Data</strong> Analyst",
        "company": {"display_name": "Acme"},
        "location": {"display_name": "Bangalore, Karnataka", "area": ["India", "Karnataka", "Bangalore"]},
        "created": "2026-12-01T07:05:49Z",
        "salary_min": 800000,
        "salary_max": 1000000,
        "salary_is_predicted": "0",
        "description": "SQL &amp; Python",
        **kw,
    }


def client(settings, tmp_path, ttl: float = 0) -> AdzunaClient:
    settings = settings.model_copy(update={"adzuna_cache_ttl_hours": ttl})
    return AdzunaClient(settings, cache_dir=tmp_path)


def search(c: AdzunaClient, max_results: int = 500):
    return c.search_postings(
        country="in", what="data analyst", where="Bangalore", max_days_old=30, max_results=max_results
    )


def test_parse_posting_cleans_html_and_flags_predicted_salary():
    p = parse_posting(raw(1, salary_is_predicted="1"), "data analyst")
    assert p.title == "Data Analyst"
    assert p.description == "SQL & Python"
    assert p.salary_is_predicted is True
    assert parse_posting({"id": "2"}, "q") is None  # no title: unusable


@respx.mock
def test_paginates_until_a_short_page(settings, tmp_path):
    route = respx.get(url__startswith=f"{BASE_URL}/in/search/").mock(
        side_effect=[
            httpx.Response(200, json={"count": 60, "results": [raw(i) for i in range(PAGE_SIZE)]}),
            httpx.Response(200, json={"count": 60, "results": [raw(i) for i in range(100, 110)]}),
        ]
    )
    result = search(client(settings, tmp_path))
    assert route.call_count == 2
    assert len(result.postings) == 60
    assert result.total_available == 60 and result.error is None


@respx.mock
def test_retries_rate_limit_then_succeeds(settings, tmp_path):
    route = respx.get(url__startswith=BASE_URL).mock(
        side_effect=[httpx.Response(429), httpx.Response(200, json={"count": 1, "results": [raw(1)]})]
    )
    result = search(client(settings, tmp_path))
    assert route.call_count == 2 and len(result.postings) == 1


@respx.mock
def test_bad_credentials_fail_fast_without_retry(settings, tmp_path):
    route = respx.get(url__startswith=BASE_URL).mock(return_value=httpx.Response(401))
    result = search(client(settings, tmp_path))
    assert route.call_count == 1
    assert "credentials" in result.error


@respx.mock
def test_keeps_partial_results_when_a_later_page_keeps_failing(settings, tmp_path):
    respx.get(url__startswith=BASE_URL).mock(
        side_effect=[httpx.Response(200, json={"count": 99, "results": [raw(i) for i in range(PAGE_SIZE)]})]
        + [httpx.Response(503)] * 4
    )
    result = search(client(settings, tmp_path))
    assert len(result.postings) == PAGE_SIZE
    assert "unavailable" in result.error


@respx.mock
def test_cache_serves_repeat_searches_without_network(settings, tmp_path):
    route = respx.get(url__startswith=BASE_URL).mock(
        return_value=httpx.Response(200, json={"count": 1, "results": [raw(1)]})
    )
    c = client(settings, tmp_path, ttl=1)
    search(c)
    search(c)
    assert route.call_count == 1


def test_posting_links_lose_tracking_params_that_carry_the_app_id():
    url = "https://www.adzuna.in/details/123?utm_medium=api&utm_source=our-app-id&se=abc"
    assert clean_url(url) == "https://www.adzuna.in/details/123?se=abc"
    assert clean_url("https://x.test/a?utm_source=id") == "https://x.test/a"
    assert clean_url(None) is None
