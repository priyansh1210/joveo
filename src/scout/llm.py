"""The LLM layer: one place that knows about providers, keys, retries, rate limits and fallbacks.

Nodes only ever call `ScoutLLM.structured(...)` or `ScoutLLM.with_tools(...)`, so switching provider or model
is a `.env` change, and tests can swap in a fake with the same two methods.

Free-tier quotas are per model *and* per Google project (a key), so the chain tries every model on every key
before giving up: model order first (best model wins), then keys.
"""

from __future__ import annotations

import logging
import re
import sqlite3
import threading
import time
import warnings
from pathlib import Path
from typing import Any, Protocol, TypeVar

from langchain.chat_models import init_chat_model
from langchain_core._api import LangChainBetaWarning
from langchain_core.caches import BaseCache
from langchain_core.exceptions import OutputParserException
from langchain_core.language_models import BaseChatModel
from langchain_core.load import dumps, loads
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from pydantic import BaseModel, ValidationError

from scout.config import PROJECT_ROOT, Settings, split_model

log = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# A model out of daily quota is skipped this long, then tried again: quotas reset daily, and the server can
# run for weeks, so a skip that never expired would leave the best model unused long after its reset.
QUOTA_PAUSE_S = 3600
# A 503 means the provider is short of capacity for that model, whichever key is used. Seen live: four 503s in a
# row (one per key) cost about a minute before the fallback model was reached. So a 503 skips the model's other
# keys for that call, and the model goes to the back of the chain for this long.
OVERLOAD_PAUSE_S = 300
OVERLOAD_RETRY_S = 20  # if a model answered 503, wait this long and run the whole chain once more


class LLMError(RuntimeError):
    """Raised when no model/key combination produced a usable answer."""


class LLMService(Protocol):
    def structured(self, schema: type[T], messages: list[BaseMessage]) -> T: ...

    def with_tools(self, tools: list[BaseTool], messages: list[BaseMessage]) -> AIMessage: ...


def short_error(exc: BaseException) -> str:
    """One readable line instead of a provider's multi-kilobyte error dump."""
    msg = str(exc)
    if "RESOURCE_EXHAUSTED" in msg or "429" in msg:
        per_day = "PerDay" in msg or "per day" in msg
        limit = re.search(r"limit: (\d+)", msg)
        wait = re.search(r"retry in ([\dhm]+)", msg)  # "retry in 11h24m48.36s" -> "11h24m48"
        detail = f"{limit[1]} requests per {'day' if per_day else 'minute'}" if limit else "rate limit"
        return f"quota exhausted ({detail})" + (f", resets in {wait[1]}s" if wait else "")
    if "503" in msg or "UNAVAILABLE" in msg:
        return "model temporarily overloaded (503)"
    if "529" in msg or "overloaded_error" in msg:  # the paid provider's overload status
        return "model temporarily overloaded (529)"
    if "504" in msg or "DEADLINE_EXCEEDED" in msg:  # the provider gave up on the request: also a capacity problem
        return "model overloaded, request timed out (504)"
    return f"{type(exc).__name__}: {msg[:200]}"


class SQLiteLLMCache(BaseCache):
    """Development-only response cache: identical prompts to the same model are answered from disk.

    shortcut: caches every successful call forever, so a prompt change is the only invalidation; enable it only
    while developing (LLM_CACHE=true), never for sample runs, the demo or the deployed app.
    """

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()  # one connection shared by parallel graph branches: serialise access
        self.db.execute("CREATE TABLE IF NOT EXISTS llm (prompt TEXT, llm TEXT, value TEXT, PRIMARY KEY (prompt, llm))")

    def lookup(self, prompt: str, llm_string: str) -> Any:
        with self.lock:
            row = self.db.execute("SELECT value FROM llm WHERE prompt = ? AND llm = ?", (prompt, llm_string)).fetchone()
        if not row:
            return None
        with warnings.catch_warnings():  # `loads` is marked beta; the allowlist below is what keeps it safe
            warnings.simplefilter("ignore", LangChainBetaWarning)
            return loads(row[0], allowed_objects=[ChatGeneration, AIMessage])

    def update(self, prompt: str, llm_string: str, return_val: Any) -> None:
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO llm VALUES (?, ?, ?)", (prompt, llm_string, dumps(return_val)))
            self.db.commit()

    def clear(self, **kwargs: Any) -> None:
        with self.lock:
            self.db.execute("DELETE FROM llm")
            self.db.commit()


def _chat_model(settings: Settings, spec: str, api_key: str, cache: BaseCache | None) -> BaseChatModel:
    provider, model = split_model(spec, settings.llm_provider)
    kwargs: dict[str, Any] = {
        "model_provider": provider,
        "timeout": 90,
        "max_retries": 1,  # one quick SDK retry for a blip; the model/key chain handles the rest
        "cache": cache,
    }  # no temperature anywhere: newer models reject sampling parameters
    if provider == "google_genai":
        kwargs["google_api_key"] = api_key
        # Client-side throttle: free-tier quotas are per minute, so we pace requests instead of hitting 429s.
        rpm = max(settings.llm_requests_per_minute, 1.0)
        kwargs["rate_limiter"] = InMemoryRateLimiter(requests_per_second=rpm / 60, max_bucket_size=3)
    elif provider == "anthropic":
        kwargs["api_key"] = api_key  # a paid key: no pacing; a 429 just moves the call to the next model
    return init_chat_model(model, **kwargs)


# Errors that mean "the model answered, but not in the shape we asked for": worth one more try.
_MALFORMED = (OutputParserException, ValidationError, ValueError, KeyError, TypeError)


def _split(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


class ScoutLLM:
    """A chain of chat models (every model on every key), with retry on malformed output."""

    def __init__(self, settings: Settings):
        self.settings = settings
        # Keys per provider: each Gemini key is its own free quota, so Gemini models run on every key.
        self.keys = {
            "google_genai": _split(settings.google_api_key.get_secret_value()) or [""],
            "anthropic": [settings.anthropic_api_key.get_secret_value()],
        }
        self.slots = [(m, k) for m in settings.models() for k in range(len(self._keys(m)))]  # model order, then keys
        self.labels = [f"{m} (key {k + 1})" for m, k in self.slots]
        self.cache = SQLiteLLMCache(PROJECT_ROOT / ".cache" / "llm.sqlite") if settings.llm_cache else None
        self._clients: dict[int, Runnable] = {}  # built on first use: most runs only ever need the first one
        self.exhausted: dict[int, float] = {}  # slot -> time.monotonic() until which it is skipped (daily quota)
        self.overloaded: dict[str, float] = {}  # model -> time.monotonic() until which it is tried last (503)
        self._build_lock = threading.Lock()  # parallel branches must not each build (and pace) the same client

    def _keys(self, spec: str) -> list[str]:
        return self.keys.get(split_model(spec, self.settings.llm_provider)[0], [""])

    def _client(self, i: int) -> Runnable:
        with self._build_lock:
            if i not in self._clients:
                model, key = self.slots[i]
                self._clients[i] = _chat_model(self.settings, model, self._keys(model)[key], self.cache)
            return self._clients[i]

    def _invoke(self, build: Any, messages: list[BaseMessage], what: str) -> Any:
        """Try each model/key in order; return the first success, or raise one readable LLMError.
        If a model was overloaded, the whole chain runs once more after a pause: a 503 usually clears within a
        minute, and seen live, calls that gave up at once lost 3 of 4 skill batches in one overloaded minute."""
        failures: dict[str, list[str]] = {}  # reason -> labels, so 12 identical quota errors read as one line
        for chain_pass in range(2):
            if chain_pass:
                log.warning("%s: models overloaded, trying the chain again in %ss", what, OVERLOAD_RETRY_S)
                time.sleep(OVERLOAD_RETRY_S)
            now = time.monotonic()
            busy: set[str] = set()  # models that answered 503 in this pass: their other keys would only 503 too
            # Recently overloaded models go to the back (stable sort), but are never skipped: they may be all we have.
            order = sorted(range(len(self.slots)), key=lambda i: self.overloaded.get(self.slots[i][0], 0.0) > now)
            for i in order:
                model, label = self.slots[i][0], self.labels[i]
                if self.exhausted.get(i, 0.0) > now or model in busy:
                    continue
                try:
                    return build(self._client(i)).invoke(messages)
                except Exception as exc:  # quota, overload, malformed output: move on to the next model/key
                    reason = short_error(exc)
                    if "per day" in reason:
                        self.exhausted[i] = time.monotonic() + QUOTA_PAUSE_S
                    elif "overloaded" in reason:
                        busy.add(model)
                        self.overloaded[model] = time.monotonic() + OVERLOAD_PAUSE_S
                    labels = failures.setdefault(reason.split(", resets")[0], [])
                    if label not in labels:  # the second pass repeats a label: list it once
                        labels.append(label)
                    log.warning("%s failed on %s: %s", what, label, reason)
            if not busy:  # only quota or malformed output: waiting would not help
                break
        detail = "; ".join(f"{reason}: {', '.join(labels)}" for reason, labels in failures.items())
        raise LLMError(f"{what}: every model failed ({detail or 'all are out of daily quota'})")

    def structured(self, schema: type[T], messages: list[BaseMessage]) -> T:
        def build(model: BaseChatModel) -> Runnable:
            # json_schema = the provider's native structured output (constrained decoding), not a forced tool call.
            return model.with_structured_output(schema, method="json_schema").with_retry(
                retry_if_exception_type=_MALFORMED, stop_after_attempt=2, wait_exponential_jitter=True
            )

        result = self._invoke(build, messages, schema.__name__)
        if not isinstance(result, schema):
            raise LLMError(f"{schema.__name__}: model returned {type(result).__name__}")
        return result

    def with_tools(self, tools: list[BaseTool], messages: list[BaseMessage]) -> AIMessage:
        # tool_choice stays "auto": the model decides which calls to make.
        return self._invoke(lambda model: model.bind_tools(tools), messages, "tool calling")
