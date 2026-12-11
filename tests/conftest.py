"""Offline fakes: a scripted LLM and a scripted jobs API, so every graph path runs in milliseconds."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from langchain_core.messages import AIMessage

from scout.config import Settings
from scout.context import ScoutContext
from scout.llm import LLMError
from scout.schemas import Posting, SearchResult


class FakeLLM:
    """`responses[Schema]` is a list of answers, returned in order (the last one repeats).
    A schema with no entry, or `fail=True`, raises LLMError like a real outage."""

    def __init__(self, responses=None, fail: bool = False):
        self.responses = {k: list(v) for k, v in (responses or {}).items()}
        self.fail = fail
        self.calls: list[str] = []

    def structured(self, schema, messages):
        self.calls.append(schema.__name__)
        queue = self.responses.get(schema)
        if self.fail or not queue:
            raise LLMError(f"fake outage for {schema.__name__}")
        return queue.pop(0) if len(queue) > 1 else queue[0]

    def with_tools(self, tools, messages):
        self.calls.append("with_tools")
        if self.fail:
            raise LLMError("fake outage for tool calling")
        return AIMessage(content="", tool_calls=[])  # no calls: the node then searches each title variant


class FakeJobs:
    """Returns `per_call` postings titled like the query; `error` simulates an API failure."""

    def __init__(self, per_call: int = 40, error: str | None = None):
        self.per_call = per_call
        self.error = error
        self.calls: list[dict] = []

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
            )
            for i in range(self.per_call)
        ]
        return SearchResult(postings=postings, total_available=self.per_call, pages=1)


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, google_api_key="test", adzuna_app_id="test", adzuna_app_key="test")


@pytest.fixture
def make_context(settings):
    def _make(llm: FakeLLM, jobs: FakeJobs) -> ScoutContext:
        return ScoutContext(settings=settings, llm=llm, jobs=jobs)

    return _make
