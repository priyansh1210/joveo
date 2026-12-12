"""LLM layer: fallback order across models x keys, readable quota errors, the dev cache."""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration
from langchain_core.runnables import RunnableLambda
from pydantic import SecretStr

from scout import llm as llm_module
from scout.llm import QUOTA_PAUSE_S, LLMError, ScoutLLM, SQLiteLLMCache, short_error

# Trimmed from a real free-tier response seen during development.
QUOTA_ERROR = (
    "Error calling model 'gemini-3.6-flash' (RESOURCE_EXHAUSTED): 429 RESOURCE_EXHAUSTED. Quota exceeded for metric: "
    "generativelanguage.googleapis.com/generate_content_free_tier_requests, limit: 20, model: gemini-3.6-flash, "
    "description: Generate content requests per day limit exceeded on Free Tier. Please retry in 11h24m48.362396494s."
)


def test_short_error_summarises_a_daily_quota_error():
    assert short_error(RuntimeError(QUOTA_ERROR)) == "quota exhausted (20 requests per day), resets in 11h24m48s"
    assert short_error(RuntimeError("503 UNAVAILABLE high demand")) == "model temporarily overloaded (503)"


def test_chain_tries_every_model_on_every_key_in_order(settings):
    s = settings.model_copy(update={"google_api_key": SecretStr("k1,k2"), "llm_fallback_model": "m2"})
    llm = ScoutLLM(s.model_copy(update={"llm_model": "m1"}))
    assert llm.labels == ["m1 (key 1)", "m1 (key 2)", "m2 (key 1)", "m2 (key 2)"]


def _llm_with(settings, *behaviours) -> ScoutLLM:
    llm = ScoutLLM(settings)
    llm._clients = {i: RunnableLambda(b) for i, b in enumerate(behaviours)}
    llm.labels = [f"model {i}" for i in range(len(behaviours))]
    return llm


def _fail(_):
    raise RuntimeError(QUOTA_ERROR)


def test_falls_through_to_the_first_model_that_answers(settings):
    llm = _llm_with(settings, _fail, lambda _: AIMessage(content="ok"))
    assert llm._invoke(lambda m: m, [HumanMessage("hi")], "test").content == "ok"


def test_all_models_failing_raises_one_readable_error(settings):
    llm = _llm_with(settings, _fail, _fail)
    with pytest.raises(LLMError) as err:
        llm._invoke(lambda m: m, [HumanMessage("hi")], "test")
    # identical failures are grouped into one readable line, not repeated per model
    assert str(err.value).count("quota exhausted (20 requests per day)") == 1
    assert "model 0, model 1" in str(err.value)


def test_daily_quota_failures_are_skipped_on_later_calls(settings):
    calls = []

    def first(_):
        calls.append("first")
        raise RuntimeError(QUOTA_ERROR)

    llm = _llm_with(settings, first, lambda _: AIMessage(content="ok"))
    for _ in range(3):
        llm._invoke(lambda m: m, [HumanMessage("hi")], "test")
    assert calls == ["first"]  # the exhausted model was tried once, then skipped


def test_a_quota_skip_expires_so_the_model_is_tried_again(settings, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(llm_module.time, "monotonic", lambda: now[0])
    calls = []

    def first(_):
        calls.append("first")
        raise RuntimeError(QUOTA_ERROR)

    llm = _llm_with(settings, first, lambda _: AIMessage(content="ok"))
    llm._invoke(lambda m: m, [HumanMessage("hi")], "test")
    now[0] += QUOTA_PAUSE_S + 1  # an hour later the quota may have reset: the server can run for weeks
    llm._invoke(lambda m: m, [HumanMessage("hi")], "test")
    assert calls == ["first", "first"]


def test_clients_are_built_lazily(settings):
    llm = ScoutLLM(settings.model_copy(update={"google_api_key": SecretStr("a,b,c")}))
    assert len(llm.labels) == 3 and llm._clients == {}


def test_dev_cache_round_trip(tmp_path):
    cache = SQLiteLLMCache(tmp_path / "llm.sqlite")
    gens = [ChatGeneration(message=AIMessage(content="", tool_calls=[{"name": "t", "args": {"a": 1}, "id": "1"}]))]
    cache.update("prompt", "model", gens)
    assert cache.lookup("prompt", "model")[0].message.tool_calls[0]["args"] == {"a": 1}
    assert cache.lookup("prompt", "other-model") is None
