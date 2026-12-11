"""The CLI end to end (the interview path), with the LLM and jobs API faked and the prompts scripted."""

from __future__ import annotations

import json

import pytest
from langgraph.store.memory import InMemoryStore
from rich.prompt import Prompt

from conftest import FakeJobs, FakeLLM
from scout import cli
from scout.schemas import BatchSkills, BriefDraft, ClarityAssessment, HiringRequest, SearchPlan
from test_brief import echo_skills, good_draft
from test_graph import CLEAR, UNCLEAR, plan


@pytest.fixture
def scripted(monkeypatch, settings):
    def _run(answers: list[str], argv: list[str]) -> int:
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
        monkeypatch.setattr(cli, "get_settings", lambda: settings)
        monkeypatch.setattr(cli, "ScoutLLM", lambda s: llm)
        monkeypatch.setattr(cli, "AdzunaClient", lambda s: FakeJobs())
        monkeypatch.setattr(cli, "open_store", lambda path: InMemoryStore())

        def ask(*args, **kwargs):
            if not answers:
                raise EOFError  # like piped input that ran out
            return answers.pop(0)

        monkeypatch.setattr(Prompt, "ask", ask)
        return cli.main(argv)

    return _run


def test_cli_answers_both_pauses_and_saves_json_and_markdown(scripted, tmp_path):
    code = scripted(["Software engineer", "Austin", "approve"], ["Engineer, Texas", "--out", str(tmp_path)])
    assert code == 0
    brief = json.loads((tmp_path / "software-engineer-austin.json").read_text(encoding="utf-8"))
    assert [qa["answer"] for qa in brief["run_notes"]["questions_and_answers"]] == ["Software engineer", "Austin"]
    assert "The user approved the search plan as proposed." in brief["run_notes"]["assumptions"]
    assert (tmp_path / "software-engineer-austin.md").read_text(encoding="utf-8").startswith("# Talent market brief")


def test_cli_survives_input_running_out_mid_pause(scripted, tmp_path):
    assert scripted([], ["Engineer, Texas", "--out", str(tmp_path)]) == 0  # no traceback, a brief is still saved
    assert list(tmp_path.glob("*.json"))
