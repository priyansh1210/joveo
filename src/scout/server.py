"""Web API around the graph. Run with: `uvicorn scout.server:app`.

Each call that drives the graph (start a run, or answer a pause) runs it until it pauses or ends and streams
progress as Server-Sent Events. Between calls the paused run lives in the checkpointer (SQLite, so a restart
doesn't lose it), keyed by its thread_id; answering a pause resumes it with Command(resume=answer).
The built web UI (web/dist) is served from the same app, so one container hosts everything.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
import uuid
from collections.abc import Iterator
from functools import lru_cache
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from pydantic import BaseModel, Field

from scout.config import PROJECT_ROOT, get_settings
from scout.context import ScoutContext
from scout.graph import SERDE, build_graph
from scout.llm import ScoutLLM
from scout.nodes.preferences import open_store
from scout.render import render_markdown
from scout.tools.adzuna import AdzunaClient

log = logging.getLogger(__name__)

DATA_DIR = PROJECT_ROOT / ".data"
WEB_DIST = PROJECT_ROOT / "web" / "dist"
MAX_PARALLEL_BATCHES = 3  # Send fan-out width: stays under free-tier per-minute LLM limits
MAX_ACTIVE_RUNS = 2  # a public demo must not let a crowd burn the free LLM quota at once

app = FastAPI(title="RoleRadar")
_active = threading.BoundedSemaphore(MAX_ACTIVE_RUNS)
_thread_locks: dict[str, threading.Lock] = {}  # one driver per run: a double-click can't resume twice


@lru_cache
def services():
    """Built once per process: the graph with a durable checkpointer and store, plus the API clients."""
    settings = get_settings()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    saver = SqliteSaver(sqlite3.connect(DATA_DIR / "checkpoints.sqlite", check_same_thread=False), serde=SERDE)
    saver.setup()
    store = open_store(DATA_DIR / "memory.sqlite")
    graph = build_graph(saver, store=store)
    return settings, graph, store, ScoutLLM(settings), AdzunaClient(settings)


# --------------------------------------------------------------------------- request bodies


class StartRun(BaseModel):
    request: str = Field(min_length=3, max_length=300, description="e.g. 'Data Analyst, Bangalore'")
    review_plan: bool = True


class Resume(BaseModel):
    # clarification: a list of answers (or one string); plan review: "approve", free text, or a dict of fields
    answer: str | list[str] | dict[str, Any] | None = None


# --------------------------------------------------------------------------- streaming


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, default=str)}\n\n"


def summarise(node: str, update: dict[str, Any] | None) -> str:
    """One line per finished node for the progress view."""
    u = update or {}
    if node == "intake" and (r := u.get("request")):
        return f"{r.role or '?'} in {r.location or '?'}"
    if node == "assess_clarity" and (c := u.get("clarity")):
        return "Request is clear, so no questions needed" if c.is_clear else f"Needs clarification ({len(c.questions)} questions)"
    if node == "plan_search" and (p := u.get("plan")):
        return f"{len(p.title_variants)} titles in {p.location or 'whole country'}, last {p.max_days_old} days"
    if node == "fetch_postings":
        return f"{len(u.get('postings', {}))} postings from {len(u.get('search_log', []))} searches"
    if node == "clean_postings":
        return f"{len(u.get('relevant_ids', []))} relevant, {u.get('duplicates_removed', 0)} duplicates removed"
    if node == "analyse_batch":
        return f"Skills extracted for {len(u.get('skills', {}))} postings"
    if node == "measure_market" and (m := u.get("market_counts")):
        return f"{m.base} postings titled '{m.title}', {len(m.skills)} skills measured"
    if node == "aggregate":
        return f"{len(u.get('facts', []))} facts computed"
    if node == "write_brief" and (b := u.get("brief")):
        return f"Outlook: {b.outlook.label}"
    notes = u.get("assumptions") or u.get("errors") or []
    return notes[0] if notes else ""


def _drive(thread_id: str, payload: Any, ctx: ScoutContext) -> Iterator[str]:
    """Run the graph until it pauses or ends, yielding SSE events. Never raises: failures become events."""
    _, graph, *_ = services()
    config = {"configurable": {"thread_id": thread_id}, "max_concurrency": MAX_PARALLEL_BATCHES}
    lock = _thread_locks.setdefault(thread_id, threading.Lock())
    if not lock.acquire(blocking=False):
        yield _sse({"type": "error", "message": "This run is already in progress."})
        return
    if not _active.acquire(blocking=False):
        lock.release()
        yield _sse({"type": "error", "message": "The agent is busy with other runs. Try again in a minute."})
        return
    started = time.monotonic()
    try:
        yield _sse({"type": "run", "thread_id": thread_id})
        for chunk in graph.stream(payload, config, context=ctx, stream_mode="tasks"):
            event = {
                "type": "task",
                "id": chunk["id"],
                "node": chunk["name"],
                "t": round(time.monotonic() - started, 1),
            }
            if "input" in chunk:
                event["status"] = "start"
                if chunk["name"] == "analyse_batch":  # a Send branch: say which batch it is
                    event["batch"] = f"{chunk['input']['batch_no']}/{chunk['input']['batches']}"
            elif chunk.get("error"):
                event.update(status="error", summary=str(chunk["error"])[:300])
            else:
                result = chunk.get("result")
                event.update(status="end", summary=summarise(chunk["name"], result if isinstance(result, dict) else {}))
            yield _sse(event)
        yield _sse(_snapshot(thread_id))
    except Exception as exc:  # a bug must not kill the server; the run stays resumable from its last checkpoint
        log.exception("run %s failed", thread_id)
        yield _sse({"type": "error", "message": f"{type(exc).__name__}: {exc}"[:300]})
    finally:
        _active.release()
        lock.release()


def _snapshot(thread_id: str) -> dict[str, Any]:
    """Where the run stands: paused (with the question), done (with the brief), or stopped early."""
    _, graph, *_ = services()
    state = graph.get_state({"configurable": {"thread_id": thread_id}})
    if not state.created_at:
        raise HTTPException(404, "No such run")
    values = state.values
    if state.interrupts:
        return {"type": "paused", "thread_id": thread_id, "pause": state.interrupts[0].value}
    if state.next:  # cut off mid-run (e.g. the browser disconnected): resumable from its last checkpoint
        return {"type": "interrupted", "thread_id": thread_id, "next": list(state.next)}
    if brief := values.get("brief"):
        return {
            "type": "done",
            "thread_id": thread_id,
            "brief": brief.model_dump(mode="json"),
            "markdown": render_markdown(brief),
        }
    return {"type": "stopped", "thread_id": thread_id, "errors": values.get("errors", [])}


def _context(thread_id: str, user_id: str | None, review_plan: bool | None = None) -> ScoutContext:
    """Run options live in the Store, so a resume (even after a restart) uses the options the run started with."""
    settings, _, store, llm, jobs = services()
    if review_plan is not None:
        store.put(("runs",), thread_id, {"user_id": user_id or "anonymous", "review_plan": review_plan})
    saved = store.get(("runs",), thread_id)
    opts = saved.value if saved else {"user_id": "anonymous", "review_plan": True}
    return ScoutContext(settings=settings, llm=llm, jobs=jobs, user_id=opts["user_id"], review_plan=opts["review_plan"])


def _stream(events: Iterator[str]) -> StreamingResponse:
    return StreamingResponse(events, media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


# --------------------------------------------------------------------------- routes


@app.get("/api/health")
def health() -> dict[str, Any]:
    missing = get_settings().missing_credentials()
    return {"ok": not missing, "missing_credentials": missing}


@app.post("/api/runs")
def start_run(body: StartRun, x_user_id: str | None = Header(None, max_length=64)) -> StreamingResponse:
    if missing := get_settings().missing_credentials():
        raise HTTPException(503, f"Server is missing credentials: {', '.join(missing)}")
    thread_id = str(uuid.uuid4())
    ctx = _context(thread_id, x_user_id, body.review_plan)
    return _stream(_drive(thread_id, {"raw_request": body.request.strip()}, ctx))


@app.post("/api/runs/{thread_id}/resume")
def resume_run(thread_id: str, body: Resume, x_user_id: str | None = Header(None, max_length=64)) -> StreamingResponse:
    if len(json.dumps(body.answer, default=str)) > 5000:
        raise HTTPException(413, "Answer too long")
    status = _snapshot(thread_id)["type"]
    if status == "paused":
        payload: Any = Command(resume=body.answer)
    elif status == "interrupted":
        payload = None  # no new input: continue from the last checkpoint
    else:
        raise HTTPException(409, "This run is not waiting for an answer")
    return _stream(_drive(thread_id, payload, _context(thread_id, x_user_id)))


@app.get("/api/runs/{thread_id}")
def get_run(thread_id: str) -> dict[str, Any]:
    return _snapshot(thread_id)


@app.get("/api/runs/{thread_id}/brief.md", response_class=PlainTextResponse)
def brief_markdown(thread_id: str) -> str:
    snap = _snapshot(thread_id)
    if snap["type"] != "done":
        raise HTTPException(404, "No brief yet")
    return snap["markdown"]


@app.get("/api/graph")
def graph_shape() -> dict[str, Any]:
    """Nodes and edges (conditional ones flagged) for the live graph view."""
    _, graph, *_ = services()
    g = graph.get_graph()
    return {
        "nodes": [n for n in g.nodes],
        "edges": [{"source": e.source, "target": e.target, "conditional": e.conditional} for e in g.edges],
    }


if WEB_DIST.exists():  # the built React app; absent in development (Vite serves it) and in tests
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        file = (WEB_DIST / path).resolve()
        if path and file.is_file() and file.is_relative_to(WEB_DIST.resolve()):
            return FileResponse(file)
        return FileResponse(WEB_DIST / "index.html")
