"""Score the clarity check (intake -> assess_clarity) on labelled requests with the live model.

    python evals/clarity_eval.py            # about 2 LLM calls per case; writes docs/EVAL_CLARITY.md

Labels are a person's judgement of the rule in the prompt: clear means the role maps to one job family and
the location to one searchable area. Borderline cases are run and shown, but not scored, because a
reasonable person could label them either way.
"""

from __future__ import annotations

import sys
import time
from types import SimpleNamespace

from scout.config import PROJECT_ROOT, get_settings
from scout.context import ScoutContext
from scout.llm import ScoutLLM
from scout.nodes.intake import assess_clarity, intake

CLEAR, AMBIGUOUS, BORDERLINE = "clear", "ambiguous", "borderline"
CASES: list[tuple[str, str]] = [
    ("Data Analyst, Bangalore", CLEAR),
    ("Registered Nurse, Manchester", CLEAR),
    ("Senior Java Developer, Pune", CLEAR),
    ("Civil Engineer, Houston", CLEAR),
    ("Accountant, Sydney", CLEAR),
    ("Frontend Developer (React), Berlin", CLEAR),
    ("Product Manager, San Francisco", CLEAR),
    ("Pharmacist, Toronto", CLEAR),
    ("UX Designer, Amsterdam", CLEAR),
    ("Primary School Teacher, Leeds", CLEAR),
    ("Engineer, Texas", AMBIGUOUS),
    ("Engineer", AMBIGUOUS),
    ("Data Scientist", AMBIGUOUS),
    ("Manager, London", AMBIGUOUS),
    ("Analyst, New York", AMBIGUOUS),
    ("Designer, Berlin", AMBIGUOUS),
    ("Developer, Springfield", AMBIGUOUS),
    ("Technician, Ohio", AMBIGUOUS),
    ("Consultant, India", AMBIGUOUS),
    ("good jobs near me", AMBIGUOUS),
    ("Truck Driver, Ohio", BORDERLINE),
    ("Nurse, Paris", BORDERLINE),
    ("Software Engineer, remote", BORDERLINE),
]


def main() -> int:
    settings = get_settings().model_copy(update={"llm_cache": False})  # measure the model, not the disk cache
    if missing := settings.missing_credentials():
        print(f"Missing in .env: {', '.join(missing)}")
        return 2
    runtime = SimpleNamespace(context=ScoutContext(settings=settings, llm=ScoutLLM(settings), jobs=None))

    rows, correct, scored = [], 0, 0
    for raw, label in CASES:
        started = time.monotonic()
        state = {"raw_request": raw, "qa_log": [], "clarification_rounds": 0}
        state |= intake(state, runtime)
        result = assess_clarity(state, runtime)
        clarity, seconds = result["clarity"], time.monotonic() - started
        verdict = CLEAR if clarity.is_clear else AMBIGUOUS
        if result["errors"]:
            verdict = "error"
        mark = "—"
        if label != BORDERLINE:
            scored += 1
            correct += verdict == label
            mark = "✅" if verdict == label else "❌"
        first_q = clarity.questions[0] if clarity.questions else ""
        rows.append(f"| {raw} | {label} | {verdict} | {mark} | {first_q} | {seconds:.1f}s |")
        print(rows[-1], flush=True)

    table = "\n".join(
        [
            f"# Clarity check eval ({settings.llm_model})",
            "",
            f"**{correct}/{scored} correct** on labelled cases ({100 * correct / scored:.0f}%). "
            "Borderline cases are shown but not scored. Run: `python evals/clarity_eval.py`.",
            "",
            "| Request | Label | Agent said | | First question asked | Time |",
            "|---|---|---|---|---|---|",
            *rows,
            "",
        ]
    )
    out = PROJECT_ROOT / "docs" / "EVAL_CLARITY.md"
    out.write_text(table, encoding="utf-8")
    print(f"\n{correct}/{scored} correct. Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
