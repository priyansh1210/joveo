"""Long-term memory (stretch goal): a LangGraph Store keeps each user's preferences across runs.

The checkpointer remembers one run (one thread); the Store remembers across threads. We keep only what a
user states explicitly, such as "pay per month" or "in USD", and apply it to later runs that don't say.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from langgraph.runtime import Runtime
from langgraph.store.sqlite import SqliteStore

from scout.context import ScoutContext
from scout.state import ScoutState

PREFERENCE_FIELDS = ("currency", "pay_period")


def open_store(path: Path) -> SqliteStore:
    """A Store on disk, so preferences survive between processes (each CLI run is a new process)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    store = SqliteStore(sqlite3.connect(path, check_same_thread=False, isolation_level=None))
    store.setup()
    return store


def _namespace(ctx: ScoutContext) -> tuple[str, ...]:
    return ("preferences", ctx.user_id)


def load_preferences(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict[str, Any]:
    """Read the user's saved preferences (empty when the graph runs without a store)."""
    if runtime.store is None:
        return {"preferences": {}}
    item = runtime.store.get(_namespace(runtime.context), "defaults")
    return {"preferences": dict(item.value) if item else {}}


def save_preferences(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict[str, Any]:
    """Remember preferences the user stated in this request, for their next run."""
    stated = {f: v for f in PREFERENCE_FIELDS if (v := getattr(state["request"], f))}
    if runtime.store is not None and stated:
        runtime.store.put(_namespace(runtime.context), "defaults", {**state.get("preferences", {}), **stated})
    return {}
