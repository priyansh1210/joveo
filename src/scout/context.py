"""Dependencies injected into every node through LangGraph's runtime context.

Nodes receive `runtime: Runtime[ScoutContext]` and read `runtime.context.llm` / `.jobs` / `.settings`.
Nothing is global, so tests pass fakes and the API server passes real clients, with no code changes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from scout.config import Settings
from scout.llm import LLMService
from scout.tools.adzuna import JobSearch


@dataclass
class ScoutContext:
    settings: Settings
    llm: LLMService
    jobs: JobSearch
    today: date = field(default_factory=date.today)
    user_id: str = "local"  # namespace for long-term preferences in the Store
    review_plan: bool = True  # pause for plan approval (the CLI's --yes and the tests turn it off)
