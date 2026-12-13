"""LLM layer: fallback order across models x keys, readable quota errors, the dev cache."""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration
from langchain_core.runnables import RunnableLambda
from pydantic import SecretStr

from scout import llm as llm_module
from scout.llm import OVERLOAD_PAUSE_S, QUOTA_PAUSE_S, LLMError, ScoutLLM, SQLiteLLMCache, short_error

# Trimmed from a real free-tier response seen during development.
QUOTA_ERROR = (
    "Error calling model 'gemini-3.6-flash' (RESOURCE_EXHAUSTED): 429 RESOURCE_EXHAUSTED. Quota exceeded for metric: "
    "generativelanguage.googleapis.com/generate_content_free_tier_requests, limit: 20, model: gemini-3.6-flash, "
    "description: Generate content requests per day limit exceeded on Free Tier. Please retry in 11h24m48.362396494s."
)


def test_short_error_summarises_a_daily_quota_error():
    assert short_error(RuntimeError(QUOTA_ERROR)) == "quota exhausted (20 requests per day), resets in 11h24m48s"
    assert short_error(RuntimeError("503 UNAVAILABLE high demand")) == "model temporarily overloaded (503)"
    assert "overloaded" in short_error(RuntimeError("504 DEADLINE_EXCEEDED. Deadline expired"))
    paid_provider_busy = "Error code: 529 - {'type': 'error', 'error': {'type': 'overloaded_error'}}"
    assert short_error(RuntimeError(paid_provider_busy)) == "model temporarily overloaded (529)"


def test_chain_tries_every_model_on_every_key_in_order(settings):
    s = settings.model_copy(update={"google_api_key": SecretStr("k1,k2"), "llm_fallback_model": "m2"})
    llm = ScoutLLM(s.model_copy(update={"llm_model": "m1"}))
    assert llm.labels == ["m1 (key 1)", "m1 (key 2)", "m2 (key 1)", "m2 (key 2)"]


def test_a_paid_main_model_runs_once_then_gemini_on_every_key(settings):
    s = settings.model_copy(
        update={
            "google_api_key": SecretStr("k1,k2"),
            "anthropic_api_key": SecretStr("a1"),
            "llm_model": "anthropic:claude-haiku-5-5",
            "llm_fallback_model": "gemini-3.6-flash",
        }
    )
    llm = ScoutLLM(s)
    # one paid key (no per-key quota), then the free Gemini keys
    assert llm.labels == ["anthropic:claude-haiku-5-5 (key 1)", "gemini-3.6-flash (key 1)", "gemini-3.6-flash (key 2)"]
    assert [llm._keys(m)[k] for m, k in llm.slots] == ["a1", "k1", "k2"]
    assert s.missing_credentials() == []
    assert s.model_copy(update={"anthropic_api_key": SecretStr("")}).missing_credentials() == ["ANTHROPIC_API_KEY"]


def test_a_paid_model_is_built_with_its_own_key_and_no_sampling_parameters(settings, monkeypatch):
    seen = {}
    monkeypatch.setattr(llm_module, "init_chat_model", lambda model, **kw: seen.update(model=model, **kw))
    s = settings.model_copy(update={"anthropic_api_key": SecretStr("a1")})
    llm_module._chat_model(s, "anthropic:claude-haiku-5-5", "a1", None)
    assert seen["model"] == "claude-haiku-5-5" and seen["model_provider"] == "anthropic" and seen["api_key"] == "a1"
    assert not {"temperature", "top_p", "top_k", "rate_limiter", "google_api_key"} & seen.keys()


def _llm_with(settings, *behaviours, slots=None) -> ScoutLLM:
    llm = ScoutLLM(settings)
    llm.slots = slots or [(f"model {i}", 0) for i in range(len(behaviours))]
    llm.labels = [f"{m} (key {k + 1})" if slots else m for m, k in llm.slots]
    llm._clients = {i: RunnableLambda(b) for i, b in enumerate(behaviours)}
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


def _recorder(calls, name, error=None):
    def run(_):
        calls.append(name)
        if error:
            raise RuntimeError(error)
        return AIMessage(content=name)

    return run


OVERLOADED = "503 UNAVAILABLE. The model is overloaded. Please try again later."
TWO_MODELS_TWO_KEYS = [("m1", 0), ("m1", 1), ("m2", 0), ("m2", 1)]


def test_an_overloaded_model_skips_its_other_keys(settings):
    calls = []
    llm = _llm_with(
        settings,
        _recorder(calls, "m1k1", OVERLOADED),
        _recorder(calls, "m1k2", OVERLOADED),
        _recorder(calls, "m2k1"),
        _recorder(calls, "m2k2"),
        slots=TWO_MODELS_TWO_KEYS,
    )
    assert llm._invoke(lambda m: m, [HumanMessage("hi")], "test").content == "m2k1"
    assert calls == ["m1k1", "m2k1"]  # a 503 is about the model's capacity, so key 2 of m1 was not tried


def test_an_overloaded_model_goes_last_then_returns_to_first(settings, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(llm_module.time, "monotonic", lambda: now[0])
    calls, m1_down = [], [True]

    def m1(_):
        calls.append("m1")
        if m1_down[0]:
            raise RuntimeError(OVERLOADED)
        return AIMessage(content="m1")

    llm = _llm_with(settings, m1, _recorder(calls, "m2"), slots=[("m1", 0), ("m2", 0)])
    llm._invoke(lambda m: m, [HumanMessage("hi")], "test")
    llm._invoke(lambda m: m, [HumanMessage("hi")], "test")
    assert calls == ["m1", "m2", "m2"]  # the second call went straight to m2
    m1_down[0] = False
    now[0] += OVERLOAD_PAUSE_S + 1
    assert llm._invoke(lambda m: m, [HumanMessage("hi")], "test").content == "m1"


def test_overloaded_models_are_still_tried_when_nothing_else_is_left(settings):
    calls = []
    llm = _llm_with(settings, _recorder(calls, "m1", OVERLOADED), slots=[("m1", 0)])
    with pytest.raises(LLMError):
        llm._invoke(lambda m: m, [HumanMessage("hi")], "test")
    with pytest.raises(LLMError, match="overloaded"):
        llm._invoke(lambda m: m, [HumanMessage("hi")], "test")
    assert calls == ["m1"] * 4  # demoted, never skipped (a busy model may still answer); two passes per call


def test_an_overloaded_chain_is_tried_once_more_after_a_pause(settings, monkeypatch):
    # seen live: every model answered 503 for a moment, and calls that gave up at once lost 3 of 4 skill batches
    waits, calls, m1_down = [], [], [True]
    monkeypatch.setattr(llm_module.time, "sleep", waits.append)

    def m1(_):
        calls.append("m1")
        if m1_down[0]:
            m1_down[0] = False  # the overload clears during the pause
            raise RuntimeError(OVERLOADED)
        return AIMessage(content="m1")

    llm = _llm_with(settings, m1, slots=[("m1", 0)])
    assert llm._invoke(lambda m: m, [HumanMessage("hi")], "test").content == "m1"
    assert calls == ["m1", "m1"] and waits == [llm_module.OVERLOAD_RETRY_S]


def test_quota_failures_do_not_wait_for_a_second_pass(settings, monkeypatch):
    waits, calls = [], []
    monkeypatch.setattr(llm_module.time, "sleep", waits.append)
    llm = _llm_with(
        settings, _recorder(calls, "m1", "429 RESOURCE_EXHAUSTED GenerateRequestsPerDay limit: 20"), slots=[("m1", 0)]
    )
    with pytest.raises(LLMError):
        llm._invoke(lambda m: m, [HumanMessage("hi")], "test")
    assert calls == ["m1"] and waits == []  # waiting 20 s cannot bring back a daily quota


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
