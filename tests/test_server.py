"""The web API: start, stream, pause, resume, and the guards around them."""

from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore
from pydantic import SecretStr

from conftest import FakeJobs, FakeLLM
from scout import server
from scout.graph import SERDE, build_graph
from scout.schemas import BatchSkills, BriefDraft, ClarityAssessment, HiringRequest, MarketBrief, SearchPlan
from test_brief import echo_skills, good_draft
from test_graph import CLEAR, UNCLEAR, plan


@pytest.fixture
def client(monkeypatch, settings, tmp_path):
    llm = FakeLLM(
        {
            HiringRequest: [
                HiringRequest(role="Engineer", location="Texas", country_code="us"),
                HiringRequest(role="Software Engineer", location="Austin", country_code="us"),
            ],
            ClarityAssessment: [UNCLEAR, CLEAR],
            SearchPlan: [
                plan(country="us", location="Austin", titles=["Software Engineer"], keywords=["software engineer"])
            ],
            BatchSkills: [echo_skills],
            BriefDraft: [good_draft],
        }
    )
    store = InMemoryStore()
    services = (settings, build_graph(InMemorySaver(serde=SERDE), store=store), store, llm, FakeJobs())
    monkeypatch.setattr(server, "USAGE_DB", tmp_path / "usage.sqlite")  # never the developer's own .data
    monkeypatch.setattr(server, "services", lambda: services)
    monkeypatch.setattr(server, "get_settings", lambda: settings)
    return TestClient(server.app)


def events(response) -> list[dict]:
    return [json.loads(line[6:]) for line in response.text.split("\n\n") if line.startswith("data: ")]


def test_ambiguous_run_pauses_twice_and_resumes_to_a_brief(client):
    ev = events(client.post("/api/runs", json={"request": "Engineer, Texas"}, headers={"X-User-Id": "u1"}))
    tid = ev[0]["thread_id"]
    assert ev[-1]["type"] == "paused" and ev[-1]["pause"]["type"] == "clarification"
    assert {"start", "end"} <= {e.get("status") for e in ev if e["type"] == "task"}

    ev = events(client.post(f"/api/runs/{tid}/resume", json={"answer": ["Software engineer", "Austin"]}))
    assert ev[-1]["type"] == "paused" and ev[-1]["pause"]["type"] == "plan_review"

    ev = events(client.post(f"/api/runs/{tid}/resume", json={"answer": "approve"}))
    done = ev[-1]
    assert done["type"] == "done" and done["brief"]["outlook"]["label"] and done["markdown"].startswith("# ")
    assert any(e.get("batch") == "1/1" for e in ev)  # the Send branch is labelled for the graph view
    assert client.get(f"/api/runs/{tid}").json()["type"] == "done"
    assert client.get(f"/api/runs/{tid}/brief.md").text.startswith("# Talent market brief")


def test_run_options_survive_between_calls(client):
    ev = events(client.post("/api/runs", json={"request": "Engineer, Texas", "review_plan": False}))
    tid = ev[0]["thread_id"]
    ev = events(client.post(f"/api/runs/{tid}/resume", json={"answer": ["Software engineer", "Austin"]}))
    assert ev[-1]["type"] == "done"  # no plan pause: the start call's option was remembered for the resume


def test_guards(client, monkeypatch, settings):
    assert client.get("/api/runs/nope").status_code == 404
    tid = events(client.post("/api/runs", json={"request": "Engineer, Texas"}))[0]["thread_id"]
    assert client.post(f"/api/runs/{tid}/resume", json={"answer": "x" * 6000}).status_code == 413
    assert client.post("/api/runs", json={"request": "x"}).status_code == 422  # too short

    server._active.acquire()  # simulate two runs already going
    server._active.acquire()
    try:
        ev = events(client.post(f"/api/runs/{tid}/resume", json={"answer": ["a", "b"]}))
        assert ev[-1]["type"] == "error" and "busy" in ev[-1]["message"]
    finally:
        server._active.release()
        server._active.release()

    monkeypatch.setattr(server, "get_settings", lambda: settings.model_copy(update={"adzuna_app_key": SecretStr("")}))
    assert client.post("/api/runs", json={"request": "Data Analyst, Pune"}).status_code == 503


def wait_until_idle(client, tid: str) -> dict:
    for _ in range(200):
        status = client.get(f"/api/runs/{tid}").json()
        if status["type"] != "running":
            return status
        time.sleep(0.02)
    raise AssertionError("run never stopped")


def test_a_run_outlives_its_viewer_and_a_reload_can_reattach(client):
    with client.stream("POST", "/api/runs", json={"request": "Engineer, Texas"}) as response:
        tid = json.loads(next(response.iter_lines())[6:])["thread_id"]  # read one event, then "reload the page"

    assert wait_until_idle(client, tid)["type"] == "paused"  # the run carried on without anyone watching
    ev = events(client.get(f"/api/runs/{tid}/events"))  # the reloaded page re-attaches
    assert ev[0]["type"] == "run" and ev[-1]["type"] == "paused"
    assert {"intake", "assess_clarity"} <= {e["node"] for e in ev if e["type"] == "task"}  # step log replayed

    for _ in range(server.MAX_ACTIVE_RUNS + 1):  # abandoned viewers gave their run slots back
        assert events(client.post("/api/runs", json={"request": "Engineer, Texas"}))[-1]["type"] == "paused"


def test_reattaching_to_a_run_this_process_never_saw(client):
    assert client.get("/api/runs/nope/events").status_code == 404
    tid = events(client.post("/api/runs", json={"request": "Engineer, Texas"}))[0]["thread_id"]
    server._logs.clear()  # as after a restart: only the checkpointer remembers the run
    ev = events(client.get(f"/api/runs/{tid}/events"))
    assert [e["type"] for e in ev] == ["paused"]


def test_finished_run_cannot_be_resumed(client):
    tid = events(client.post("/api/runs", json={"request": "Engineer, Texas", "review_plan": False}))[0]["thread_id"]
    events(client.post(f"/api/runs/{tid}/resume", json={"answer": ["Software engineer", "Austin"]}))
    assert client.post(f"/api/runs/{tid}/resume", json={"answer": "again"}).status_code == 409


def test_graph_shape_for_the_live_view(client):
    shape = client.get("/api/graph").json()
    assert {"clarify", "review_plan", "analyse_batch", "broaden_search"} <= set(shape["nodes"])
    conditional = {(e["source"], e["target"]) for e in shape["edges"] if e["conditional"]}
    assert ("assess_clarity", "clarify") in conditional and ("clean_postings", "broaden_search") in conditional


def test_health_answers_uptime_monitors_that_use_head(client):
    assert client.get("/api/health").status_code == 200
    assert client.head("/api/health").status_code == 200


def test_saved_samples_are_served_as_example_briefs_without_a_run(client):
    listed = {e["id"]: e for e in client.get("/api/examples").json()}
    assert set(listed) == {"clear-data-analyst-bangalore", "ambiguous-engineer-texas"}
    assert listed["clear-data-analyst-bangalore"]["questions"] == 0  # went straight through
    assert listed["ambiguous-engineer-texas"]["questions"] > 0  # the pause is visible in its run notes
    for name in listed:
        ex = client.get(f"/api/examples/{name}").json()
        MarketBrief.model_validate(ex["brief"])  # the UI renders it like a fresh brief, so it must still fit the schema
        assert ex["markdown"].startswith("#")
    assert client.get("/api/examples/nope").status_code == 404


def test_new_runs_stop_at_the_daily_cap_but_paused_runs_can_still_finish(client, monkeypatch, settings):
    monkeypatch.setattr(server, "get_settings", lambda: settings.model_copy(update={"max_runs_per_day": 1}))
    tid = events(client.post("/api/runs", json={"request": "Engineer, Texas"}))[0]["thread_id"]
    refused = client.post("/api/runs", json={"request": "Data Analyst, Pune"})
    assert refused.status_code == 429 and "example briefs" in refused.json()["detail"]
    wait_until_idle(client, tid)
    assert client.post(f"/api/runs/{tid}/resume", json={"answer": ["Software", "Austin"]}).status_code == 200
