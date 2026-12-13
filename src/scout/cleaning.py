"""Deterministic post-fetch cleaning: near-duplicate removal and the relevance filter."""

from __future__ import annotations

import re
from datetime import UTC, datetime

from scout.schemas import Posting, SearchCall, SearchPlan, Seniority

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


# Levels on one ladder, and the title words that state them. Most titles state no level ("Data Analyst").
_LADDER = {"intern": 0, "junior": 1, "mid": 2, "senior": 3, "lead": 4}
_LEVEL_WORDS = {
    "intern": {"intern", "internship", "trainee", "apprentice"},
    "junior": {"junior", "jr", "graduate", "fresher"},  # not "entry": "Data Entry Operator" is a role
    "senior": {"senior", "sr"},
    "lead": {"lead", "principal", "head", "director"},
}


def title_levels(title: str) -> set[str]:
    words = _words(title)
    return {level for level, cues in _LEVEL_WORDS.items() if words & cues}


def conflicts_with_level(title: str, wanted: Seniority | None) -> bool:
    """True when the title states a level two or more steps from the one asked for: a Senior request drops
    Junior and Intern titles but keeps Lead ones. A title that states no level never conflicts, and a title
    that states several conflicts only if all of them do. An intern request keeps only titles that say intern."""
    if wanted is None or wanted == "any":
        return False
    levels = title_levels(title)
    if wanted == "intern":  # internships say so in the title; "SDE 2" (seen live for "SDE Intern") is a full job
        return "intern" not in levels
    return bool(levels) and all(abs(_LADDER[lv] - _LADDER[wanted]) >= 2 for lv in levels)


def is_relevant(title: str, plan: SearchPlan) -> bool:
    words = _words(title)
    if any(_words(k) and _words(k) <= words for k in plan.exclude_keywords):
        return False
    terms = relevance_terms(plan)
    return not terms or any(term <= words for term in terms)
