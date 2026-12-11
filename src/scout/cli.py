"""Command-line runner: `python -m scout "Engineer, Texas"`. Answers pauses at the prompt."""

from __future__ import annotations

import argparse
import sys
import uuid

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from rich.console import Console
from rich.prompt import Prompt

from scout.config import get_settings
from scout.context import ScoutContext
from scout.graph import SERDE, build_graph
from scout.llm import ScoutLLM
from scout.tools.adzuna import AdzunaClient

console = Console()


def _ask(pause: dict) -> list[str]:
    console.print(f"\n[bold yellow]The agent needs more detail[/] (round {pause['round']} of {pause['max_rounds']})")
    for amb in pause["ambiguities"]:
        console.print(f"  [dim]- {amb}[/]")
    answers = []
    for q in pause["questions"]:
        try:
            answers.append(Prompt.ask(f"[bold]{q}[/]"))
        except EOFError:  # piped input ran out: treat as unanswered, the agent proceeds on assumptions
            answers.append("")
    return answers


def _summary(state: dict) -> None:
    plan, relevant = state.get("plan"), state.get("relevant_ids", [])
    console.rule("[bold]Run summary")
    if req := state.get("request"):
        console.print(f"Request: {req.model_dump(exclude_none=True)}")
    for qa in state.get("qa_log", []):
        console.print(f"Q{qa.round}: {qa.question} -> [cyan]{qa.answer}[/]")
    if plan:
        console.print(
            f"Plan: {plan.title_variants} in '{plan.location or plan.country_code.upper()}', "
            f"last {plan.max_days_old} days"
        )
    console.print(
        f"Fetch attempts: {state.get('fetch_attempts', 0)} | postings: {len(state.get('postings', {}))} | "
        f"duplicates removed: {state.get('duplicates_removed', 0)} | relevant: [bold]{len(relevant)}[/]"
    )
    for p in [state["postings"][i] for i in relevant[:5]]:
        posted = f"{p.created:%Y-%m-%d}" if p.created else "date unknown"
        console.print(f"  - {p.title} | {p.company} | {p.location} | {posted}")
    for a in state.get("assumptions", []):
        console.print(f"[yellow]Assumption:[/] {a}")
    for e in state.get("errors", []):
        console.print(f"[red]Error:[/] {e}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scout", description="Talent Market Scout")
    parser.add_argument("request", nargs="?", help="e.g. 'Data Analyst, Bangalore'")
    args = parser.parse_args(argv)

    settings = get_settings()
    if missing := settings.missing_credentials():
        console.print(f"[red]Missing in .env:[/] {', '.join(missing)} (see .env.example)")
        return 2

    ctx = ScoutContext(settings=settings, llm=ScoutLLM(settings), jobs=AdzunaClient(settings))
    graph = build_graph(InMemorySaver(serde=SERDE))
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}

    payload: dict | Command = {"raw_request": args.request or Prompt.ask("Hiring request")}
    while True:
        for update in graph.stream(payload, config, context=ctx, stream_mode="updates"):
            for node in update:
                if node != "__interrupt__":
                    console.print(f"[green]✓[/] {node}")
        state = graph.get_state(config)
        if not state.interrupts:
            break
        payload = Command(resume=_ask(state.interrupts[0].value))

    _summary(state.values)
    return 0


if __name__ == "__main__":
    sys.exit(main())
