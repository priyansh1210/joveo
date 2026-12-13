"""Offline fakes: a scripted LLM and a scripted jobs API, so every graph path runs in milliseconds."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from langchain_core.messages import AIMessage

from scout import llm as llm_module
from scout.config import Settings
from scout.context import ScoutContext
from scout.llm import LLMError
from scout.schemas import Posting, SearchResult
from scout.tools.adzuna import AdzunaError


@pytest.fixture(autouse=True)
def no_overload_pause(monkeypatch):
    """The LLM chain waits before retrying an overloaded pass; tests must not sleep through it."""
    monkeypatch.setattr(llm_module, "OVERLOAD_RETRY_S", 0)


class FakeLLM:
    """`responses[Schema]` is a list of answers, returned in order (the last one repeats). An answer may be a
    function of the messages (e.g. to echo posting ids). No entry, or `fail=True`, raises LLMError."""

    def __init__(self, responses=None, fail: bool = False):
        self.responses = {k: list(v) for k, v in (responses or {}).items()}
        self.fail = fail
        self.calls: list[str] = []

    def structured(self, schema, messages):
        self.calls.append(schema.__name__)
        queue = self.responses.get(schema)
        if self.fail or not queue:
            raise LLMError(f"fake outage for {schema.__name__}")
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        return answer(messages) if callable(answer) else answer

    def with_tools(self, tools, messages):
        self.calls.append("with_tools")
        if self.fail:
            raise LLMError("fake outage for tool calling")
        return AIMessage(content="", tool_calls=[])  # no calls: the node then searches each title variant


class FakeJobs:
    """Returns `per_call` postings titled like the query; `error` simulates an API failure.
    `count_postings` answers `base` for the title and `skill_counts[skill]` for title + skill."""

    def __init__(self, per_call: int = 40, error: str | None = None, base: int = 0, skill_counts=None, pay=None):
        self.pay = pay  # (min, max) for every posting, rising by 1,000 per posting; None = no pay disclosed
        self.per_call = per_call
        self.error = error
        self.base = base
        self.skill_counts = skill_counts or {}
        self.calls: list[dict] = []
        self.count_calls: list[dict] = []

    def count_postings(self, *, phrase=None, **kwargs):
        self.count_calls.append({"phrase": phrase, **kwargs})
        if self.error:
            raise AdzunaError(self.error)
        if phrase is None:
            return self.base, []
        if phrase not in self.skill_counts:
            raise AdzunaError("HTTP 503")  # like Adzuna's intermittent overloads
        return self.skill_counts[phrase], [f"evidence-{phrase}"]

    def search_postings(self, **kwargs) -> SearchResult:
        self.calls.append(kwargs)
        if self.error:
            return SearchResult(error=self.error)
        now = datetime.now(UTC)
        postings = [
            Posting(
                id=str(uuid.uuid4()),
                title=kwargs["what"],
                company=f"Company {len(self.calls)}-{i}",
                location=kwargs["where"] or "Anywhere",
                created=now - timedelta(days=i),
                query=kwargs["what"],
                url=f"https://example.org/job/{len(self.calls)}-{i}",
                salary_min=self.pay[0] + 1_000 * i if self.pay else None,
                salary_max=self.pay[1] + 1_000 * i if self.pay else None,
            )
            for i in range(self.per_call)
        ]
        return SearchResult(postings=postings, total_available=self.per_call, pages=1)


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, google_api_key="test", adzuna_app_id="test", adzuna_app_key="test")


@pytest.fixture
def make_context(settings):
    def _make(llm: FakeLLM, jobs: FakeJobs, review_plan: bool = False) -> ScoutContext:
        return ScoutContext(settings=settings, llm=llm, jobs=jobs, review_plan=review_plan)

    return _make
