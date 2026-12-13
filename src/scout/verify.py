"""Check a saved brief against its own evidence: recompute what can be recomputed, and flag any number with no source.

    python -m scout.verify samples/clear-data-analyst-bangalore/data-analyst-bangalore.json

A brief carries its evidence: every relevant posting (id, title, employer, date, published pay, link), every pay
value used, with its posting id, and the numbered facts. This recomputes from that evidence with the same functions
the agent used, so a hand-edited or drifted brief fails. It needs no keys and makes no calls.

shortcut: the full-text skill counts and the market total are jobs-API counts, and which postings were judged
relevant came from the run itself; a brief does not keep those inputs, so they are checked for consistency only.
Saving the raw inputs beside each run would allow a full recompute.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

from scout.analysis import (
    _company_key,
    count_by,
    numbers_in,
    outlook,
    pay_summary,
    recency_of,
    unsupported_numbers,
)
from scout.schemas import MarketBrief


def verify_brief(b: MarketBrief) -> list[str]:
    """Every mismatch between the brief and its evidence, in plain words. An empty list means it checks out."""
    problems: list[str] = []
    st, s, notes = b.stats, b.stats.salary, b.run_notes
    sources = {src.id: src for src in b.sources}
    broadened = notes.fetch_attempts > 1

    # 1. Every posting a fact points at is in the evidence, with a link to open it. The one exception is a skill
    #    counted across the jobs API's full index: its example postings are real Adzuna ids, but may lie outside
    #    the fetched sample (the brief says so beside them).
    full_index = tuple(f"{sk.name} appears in the full ad text of " for sk in st.skills)
    for f in b.facts:
        if f.text.startswith(full_index):
            continue
        if missing := [i for i in f.evidence if i not in sources]:
            problems.append(f"{f.id} cites postings that are not in the sources: {missing[:5]}")
    if no_link := [i for i, src in sources.items() if not src.url]:
        problems.append(f"{len(no_link)} sources have no link to open: {no_link[:5]}")

    # 2. Pay: the median and middle 50% recompute from the listed values, each from a posting that published pay.
    if s.n != len(s.points):
        problems.append(f"salary n is {s.n} but {len(s.points)} pay values are listed")
    for pt in s.points:
        src = sources.get(pt.posting_id)
        if src is None or src.pay is None:
            problems.append(f"pay value {pt.value:,} comes from posting {pt.posting_id}, which has no published pay")
    if s.points and (s.median, s.p25, s.p75) != pay_summary([pt.value for pt in s.points], s.period):
        problems.append(f"salary median/p25/p75 {s.median}/{s.p25}/{s.p75} do not recompute from the pay values")

    # 3. One search attempt: the sources are exactly the relevant postings, so counts recompute from them.
    #    (A broadened brief also lists postings the first search found, so its sources are a superset.)
    if not broadened:
        if st.relevant != len(sources):
            problems.append(f"{st.relevant} relevant postings, but {len(sources)} sources are listed")
        employers, distinct, _ = count_by((src.company for src in b.sources), keyfn=_company_key, k=10)
        if distinct != st.distinct_employers:
            problems.append(f"{st.distinct_employers} distinct employers, but the sources have {distinct}")
        if [(c.name, c.count) for c in employers] != [(c.name, c.count) for c in st.top_employers]:
            problems.append("top employers do not recompute from the sources")
        today = date.fromisoformat(b.generated_on)
        posted = [date.fromisoformat(src.posted) if src.posted else None for src in b.sources]
        if recency_of(posted, today) != st.recency:
            problems.append(f"recency {st.recency} does not recompute from the posting dates")

    # 4. The outlook follows from the stats by the published rubric.
    label, factors, conf = outlook(st, broadened)
    if (label, conf) != (b.outlook.label, b.outlook.confidence):
        problems.append(f"outlook is {b.outlook.label} ({b.outlook.confidence}) but recomputes to {label} ({conf})")

    # 5. Every number in the prose is in the facts (an insight: in the facts it cites), as the brief writer enforced.
    facts = {f.id: f for f in b.facts}
    titles = [t.name for t in st.top_titles]
    always_ok = numbers_in(" ".join([b.role, b.location, *titles, *factors, b.generated_on]))
    allowed = always_ok.union(*(numbers_in(f.text) for f in b.facts))
    for part, text in (("summary", b.summary), ("outlook reason", b.outlook.reason)):
        if bad := unsupported_numbers(text, allowed):
            problems.append(f"the {part} has numbers that are in no fact: {bad}")
    for n, ins in enumerate(b.insights, 1):
        if unknown := [i for i in ins.fact_ids if i not in facts]:
            problems.append(f"insight {n} cites unknown facts {unknown}")
            continue
        cited = always_ok.union(*(numbers_in(facts[i].text) for i in ins.fact_ids))
        if bad := unsupported_numbers(ins.statement, cited):
            problems.append(f"insight {n} has numbers that are not in the facts it cites: {bad}")
    return problems


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: python -m scout.verify <brief.json> [...]")
        return 2
    failed = 0
    for arg in argv:
        brief = MarketBrief.model_validate_json(Path(arg).read_text(encoding="utf-8"))
        problems = verify_brief(brief)
        failed += bool(problems)
        print(f"{'FAIL' if problems else 'OK  '} {arg}: {len(brief.sources)} sources, {len(brief.facts)} facts")
        for p in problems:
            print(f"     - {p}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
