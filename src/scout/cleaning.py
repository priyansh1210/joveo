"""Deterministic post-fetch cleaning: near-duplicate removal and the relevance filter."""

from __future__ import annotations

import re
from datetime import UTC, datetime

from scout.schemas import Posting, SearchCall, SearchPlan

_NON_WORD = re.compile(r"[^a-z0-9+#]+")
_OLDEST = datetime.min.replace(tzinfo=UTC)


def _norm(text: str | None) -> str:
    return " ".join(_NON_WORD.sub(" ", (text or "").lower()).split())


def no_data_arrived(search_log: list[SearchCall]) -> bool:
    """Every search of the run failed before any page arrived: the jobs API was down, not the market empty.
    A search that worked and found nothing has no error, so it never counts here."""
    return bool(search_log) and all(c.error and not c.fetched for c in search_log)


def dedupe_key(p: Posting) -> tuple[str, str, str]:
    """Same title + company + location = the same job re-posted (often under a new id)."""
    return _norm(p.title), _norm(p.company), _norm(p.location)


def remove_near_duplicates(postings: list[Posting]) -> tuple[list[Posting], int]:
    """Keep the most recent copy of each (title, company, location); return (kept, removed_count)."""
    best: dict[tuple[str, str, str], Posting] = {}
    for p in postings:
        key = dedupe_key(p)
        if key not in best or (p.created or _OLDEST) > (best[key].created or _OLDEST):
            best[key] = p
    return list(best.values()), len(postings) - len(best)


def _words(text: str) -> set[str]:
    return set(_norm(text).split())


# Words too generic to identify a role on their own ("Farm Data Specialist" is not a data analyst).
_GENERIC = set(
    "senior junior lead principal staff associate intern sr jr i ii iii "
    "data manager specialist executive head officer consultant remote hybrid".split()
)


def relevance_terms(plan: SearchPlan) -> list[frozenset[str]]:
    """Each term is a set of words that must ALL appear in a title ('data analyst' needs both words).

    Uses the plan's keywords; if the model gave none, falls back to the title variants' distinctive words.
    """
    terms = [frozenset(_words(k)) for k in plan.relevance_keywords]
    terms = [t for t in terms if t and not t <= _GENERIC]  # a lone generic word can't define relevance
    return terms or [frozenset({w}) for t in plan.title_variants for w in _words(t) - _GENERIC]


def is_relevant(title: str, plan: SearchPlan) -> bool:
    words = _words(title)
    if any(_words(k) and _words(k) <= words for k in plan.exclude_keywords):
        return False
    terms = relevance_terms(plan)
    return not terms or any(term <= words for term in terms)
