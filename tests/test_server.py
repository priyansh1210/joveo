"""The web API: start, stream, pause, resume, and the guards around them."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore
from pydantic import SecretStr

from conftest import FakeJobs, FakeLLM
from scout import server
from scout.graph import SERDE, build_graph
from scout.schemas import BatchSkills, BriefDraft, ClarityAssessment, HiringRequest, SearchPlan
from test_brief import echo_skills, good_draft
from test_graph import CLEAR, UNCLEAR, plan


@pytest.fixture
def client(monkeypatch, settings):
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


def test_finished_run_cannot_be_resumed(client):
    tid = events(client.post("/api/runs", json={"request": "Engineer, Texas", "review_plan": False}))[0]["thread_id"]
    events(client.post(f"/api/runs/{tid}/resume", json={"answer": ["Software engineer", "Austin"]}))
    assert client.post(f"/api/runs/{tid}/resume", json={"answer": "again"}).status_code == 409


def test_graph_shape_for_the_live_view(client):
    shape = client.get("/api/graph").json()
    assert {"clarify", "review_plan", "analyse_batch", "broaden_search"} <= set(shape["nodes"])
    conditional = {(e["source"], e["target"]) for e in shape["edges"] if e["conditional"]}
    assert ("assess_clarity", "clarify") in conditional and ("clean_postings", "broaden_search") in conditional
