"""Command-line runner: `scout "Engineer, Texas"`. Answers both pauses at the prompt and saves the brief."""

from __future__ import annotations

import argparse
import re
import sys
import time
import uuid
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from rich.console import Console
from rich.markdown import Markdown
from rich.prompt import Prompt

from scout.config import PROJECT_ROOT, get_settings
from scout.context import ScoutContext
from scout.graph import SERDE, build_graph
from scout.llm import ScoutLLM
from scout.nodes.preferences import open_store
from scout.render import render_markdown
from scout.tools.adzuna import AdzunaClient

console = Console()
MEMORY_PATH = PROJECT_ROOT / ".data" / "memory.sqlite"
MAX_PARALLEL_BATCHES = 3  # Send fan-out width: stays under free-tier per-minute LLM limits


def _prompt(question: str, default: str = "") -> str:
    try:
        answer = Prompt.ask(question, default=default, show_default=False)
    except EOFError:  # piped input ran out: treat as unanswered, the agent proceeds on assumptions
        answer = default
    if not sys.stdin.isatty():  # piped answers are not echoed by the terminal: show them so transcripts read right
        console.print(answer or "[dim](no answer)[/]")
    return answer


def _ask_clarification(pause: dict) -> list[str]:
    console.print(f"\n[bold yellow]The agent needs more detail[/] (round {pause['round']} of {pause['max_rounds']})")
    for amb in pause["ambiguities"]:
        console.print(f"  [dim]- {amb}[/]")
    return [_prompt(f"[bold]{q}[/]") for q in pause["questions"]]


def _ask_plan_review(pause: dict) -> str:
    plan = pause["plan"]
    console.print("\n[bold yellow]Search plan[/] (nothing has been fetched yet)")
    console.print(f"  Titles:   {', '.join(plan['title_variants'])}")
    console.print(f"  Where:    {plan['location'] or 'whole country'} ({plan['country_code'].upper()})")
    console.print(f"  Window:   last {plan['max_days_old']} days, about {plan['target_postings']} postings")
    console.print(f"  Relevant: titles containing {plan['relevance_keywords']}; excluding {plan['exclude_keywords']}")
    console.print(f"  [dim]{plan['rationale']}[/]")
    return _prompt("[bold]Press Enter to approve, or describe changes[/]", default="approve")


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "brief"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scout", description="RoleRadar: a hiring-market brief from job postings")
    parser.add_argument("request", nargs="?", help="e.g. 'Data Analyst, Bangalore'")
    parser.add_argument("--yes", action="store_true", help="approve the search plan without pausing")
    parser.add_argument("--out", type=Path, default=Path("out"), help="folder for the brief (JSON + Markdown)")
    parser.add_argument("--user", default="local", help="whose saved preferences to use")
    args = parser.parse_args(argv)

    settings = get_settings()
    if missing := settings.missing_credentials():
        console.print(f"[red]Missing in .env:[/] {', '.join(missing)} (see .env.example)")
        return 2

    ctx = ScoutContext(
        settings=settings,
        llm=ScoutLLM(settings),
        jobs=AdzunaClient(settings),
        user_id=args.user,
        review_plan=not args.yes,
    )
    graph = build_graph(InMemorySaver(serde=SERDE), store=open_store(MEMORY_PATH))
    config = {"configurable": {"thread_id": str(uuid.uuid4())}, "max_concurrency": MAX_PARALLEL_BATCHES}

    raw = args.request or _prompt("Hiring request (role, location)")
    payload: dict | Command = {"raw_request": raw}
    while True:
        started = time.monotonic()
        for update in graph.stream(payload, config, context=ctx, stream_mode="updates"):
            for node in update:
                if node != "__interrupt__":
                    console.print(f"[green]✓[/] {node} [dim]{time.monotonic() - started:5.1f}s[/]")
        state = graph.get_state(config)
        if not state.interrupts:
            break
        pause = state.interrupts[0].value
        answer = _ask_plan_review(pause) if pause["type"] == "plan_review" else _ask_clarification(pause)
        payload = Command(resume=answer)

    values = state.values
    brief = values.get("brief")
    if brief is None:  # stopped early: unsupported country, nothing to research, ...
        console.print("[red]No brief was produced.[/]")
        for e in values.get("errors", []):
            console.print(f"[red]-[/] {e}")
        return 1

    markdown = render_markdown(brief)
    args.out.mkdir(parents=True, exist_ok=True)
    stem = args.out / _slug(f"{brief.role} {brief.location}")
    stem.with_suffix(".json").write_text(brief.model_dump_json(indent=2), encoding="utf-8")
    stem.with_suffix(".md").write_text(markdown, encoding="utf-8")
    console.print(Markdown(markdown.split("## Market data")[0]))
    console.print(f"\n[bold green]Saved[/] {stem}.json and {stem}.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
