"""The committed samples recompute from their own evidence, and the check catches each kind of drift."""

from __future__ import annotations

from pathlib import Path

import pytest

from scout.schemas import MarketBrief
from scout.verify import main, verify_brief

SAMPLES = sorted((Path(__file__).parents[1] / "samples").glob("*/*.json"))


def load(path: Path) -> MarketBrief:
    return MarketBrief.model_validate_json(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", SAMPLES, ids=[p.parent.name for p in SAMPLES])
def test_sample_recomputes_from_its_evidence(path):
    brief = load(path)
    assert brief.stats.salary.points and brief.run_notes.fetch_attempts == 1  # the checks below are not vacuous
    assert verify_brief(brief) == []


def test_both_samples_are_checked():
    assert {p.parent.name for p in SAMPLES} == {"clear-data-analyst-bangalore", "ambiguous-engineer-texas"}


def tamper(change) -> list[str]:
    brief = load(next(p for p in SAMPLES if "texas" in str(p)))
    change(brief)
    return verify_brief(brief)


def _drop_source(b: MarketBrief) -> None:
    b.sources.pop()


def _drop_pay_point(b: MarketBrief) -> None:
    b.stats.salary.points.pop()


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (lambda b: setattr(b.stats.salary, "median", b.stats.salary.median + 1000), "do not recompute"),
        (_drop_pay_point, "pay values are listed"),
        (_drop_source, "sources are listed"),
        (lambda b: setattr(b.stats, "distinct_employers", b.stats.distinct_employers + 1), "distinct employers"),
        (lambda b: setattr(b.stats.top_employers[0], "count", b.stats.top_employers[0].count + 1), "top employers"),
        (lambda b: b.stats.recency.update(last_7_days=b.stats.recency["last_7_days"] + 1), "recency"),
        (lambda b: setattr(b.outlook, "label", "Favourable"), "recomputes to Competitive"),
        (lambda b: setattr(b.insights[0], "statement", b.insights[0].statement + " Pay rose 37.5%."), "insight 1"),
        (lambda b: setattr(b, "summary", b.summary + " About 9,999 more are coming."), "the summary"),
        (lambda b: b.facts[0].evidence.append("not-a-posting"), "not in the sources"),
    ],
    ids=[
        "median",
        "pay-point",
        "source",
        "employers",
        "top-employer",
        "recency",
        "outlook",
        "insight",
        "summary",
        "evidence",
    ],
)
def test_each_kind_of_drift_is_caught(change, expected):
    assert any(expected in p for p in tamper(change))


def test_command_line_reports_ok_and_fails_on_a_bad_brief(tmp_path, capsys):
    assert main([str(p) for p in SAMPLES]) == 0
    bad = load(SAMPLES[0])
    bad.stats.salary.p75 = 1.0
    (tmp_path / "bad.json").write_text(bad.model_dump_json(), encoding="utf-8")
    assert main([str(tmp_path / "bad.json")]) == 1
    assert "FAIL" in capsys.readouterr().out
