"""Render a MarketBrief as Markdown a CSM can paste or print. The JSON form is `brief.model_dump_json()`."""

from __future__ import annotations

from scout.analysis import money
from scout.schemas import MarketBrief

EVIDENCE_ROWS = 25


def _cell(text: object) -> str:
    return str(text if text is not None else "-").replace("|", "\\|").replace("\n", " ")


def _table(header: list[str], rows: list[list[object]]) -> list[str]:
    return [
        "| " + " | ".join(header) + " |",
        "|" + "---|" * len(header),
        *("| " + " | ".join(_cell(c) for c in row) + " |" for row in rows),
    ]


def render_markdown(b: MarketBrief) -> str:
    st, s, rn = b.stats, b.stats.salary, b.run_notes
    o = b.outlook
    readings = f" *Employer demand: {o.demand}. Evidence: {o.evidence}.*" if o.demand else ""
    out = [
        f"# Talent market brief: {b.role}, {b.location}",
        "",
        f"*Generated {b.generated_on} from {st.relevant} relevant live job postings (Adzuna jobs API).*",
        "",
        *([f"> **Search widened.** {b.facts[0].text} (F0)", ""] if b.facts and b.facts[0].id == "F0" else []),
        f"**Hiring outlook: {b.outlook.label}** ({b.outlook.confidence} confidence). {b.outlook.reason}{readings}",
        "",
        "## Summary",
        "",
        b.summary,
        "",
        "## Insights",
        "",
        *_table(
            ["#", "Insight", "Confidence", "Postings", "Facts"],
            [[n, i.statement, i.confidence, i.postings, ", ".join(i.fact_ids)] for n, i in enumerate(b.insights, 1)],
        ),
        "",
        "## Recommendations",
        "",
        f"- **Job title:** {b.recommendations.job_title}. {b.recommendations.title_reason}",
        f"- **Salary band:** {b.recommendations.salary_band or 'not recommended: too few postings disclose pay'}",
        f"- **Lead the job description with:** {', '.join(b.recommendations.top_skills) or 'no skills extracted'}",
        "",
        "## Hiring outlook",
        "",
        f"**{b.outlook.label}** ({b.outlook.confidence} confidence): {b.outlook.reason}",
        "",
        "Scored signals (demand side only; the jobs API has no candidate-supply data):",
        "",
        *(f"- {f}" for f in b.outlook.factors),
        "",
        "## Market data",
        "",
        f"**Demand.** About {st.market_postings} postings for this role in the last {st.window_days} days; "
        f"{st.relevant} relevant postings analysed, from {st.distinct_employers} employers. "
        "Published in the last 7 / 14 / 30 days: "
        f"{st.recency['last_7_days']} / {st.recency['last_14_days']} / {st.recency['last_30_days']}"
        + (f" ({st.recency['undated']} undated)." if st.recency["undated"] else "."),
        "",
    ]
    if st.top_employers:
        out += [*_table(["Employer", "Postings"], [[e.name, e.count] for e in st.top_employers]), ""]
    if s.n and s.median is not None:
        out.append(
            f"**Pay ({s.currency}, {s.period}).** Median {money(s.median, s)}; middle 50% {money(s.p25, s)} to "
            f"{money(s.p75, s)}; based on {s.n} postings. {s.disclosed} of {st.relevant} postings "
            f"({s.share_disclosed:.0%}) disclose pay."
        )
    else:
        usable = "none of it usable (see run notes)" if s.disclosed else "none"
        out.append(f"**Pay.** {s.disclosed} of {st.relevant} postings disclose pay, {usable}, so no pay statistics.")
    if s.predicted_excluded:
        out.append(f"{s.predicted_excluded} postings showing only an Adzuna salary estimate were excluded.")
    out.append("")
    if s.points:
        by_id = {src.id: src for src in b.sources}
        rows = []
        for pt in s.points:
            src = by_id.get(pt.posting_id)
            posting = f"{src.title}, {src.company}" if src and src.company else src.title if src else pt.posting_id
            link = f"[open]({src.url})" if src and src.url else "-"
            rows.append([posting, src.pay if src else "-", pt.read_as, money(pt.value, s), link])
        out += [
            f"Salaries behind these figures ({len(rows)}):",
            "",
            *_table(["Posting", "Published", "Read as", "Used", "Link"], rows),
            "",
        ]
    if st.skills:
        out += [
            f"**Skills** (each counted once per posting; source: {st.skills_basis}):",
            "",
            *_table(["Skill", "Postings", "Share"], [[k.name, k.count, f"{k.share:.0%}"] for k in st.skills]),
            "",
        ]
    out += [
        "## Facts behind the brief",
        "",
        *_table(
            ["Fact", "Finding", "Confidence", "Postings"], [[f.id, f.text, f.confidence, f.postings] for f in b.facts]
        ),
        "",
        f"## Evidence: newest {min(EVIDENCE_ROWS, len(b.sources))} of {len(b.sources)} postings",
        "",
        *_table(
            ["Posted", "Title", "Employer", "Location", "Pay", "Link"],
            [
                [x.posted, x.title, x.company, x.location, x.pay, f"[open]({x.url})" if x.url else "-"]
                for x in b.sources[:EVIDENCE_ROWS]
            ],
        ),
        "",
        "## Run notes",
        "",
    ]
    if rn.questions_and_answers:
        out += [
            "**Questions asked:**",
            "",
            *(f"- (round {q.round}) {q.question} **A:** {q.answer}" for q in rn.questions_and_answers),
            "",
        ]
    else:
        out += ["**Questions asked:** none, the request was clear.", ""]
    out += [
        f"**Postings:** {rn.postings_fetched} fetched in {rn.fetch_attempts} attempt(s), {rn.duplicates_removed} "
        f"duplicates removed, {rn.postings_relevant} relevant, {rn.postings_analysed} analysed for skills.",
        "",
        *_table(
            ["Attempt", "Search", "Where", "Days", "Fetched", "Available", "Error"],
            [
                [c.attempt, c.what, c.where or c.country.upper(), c.max_days_old, c.fetched, c.total_available, c.error]
                for c in rn.searches
            ],
        ),
        "",
        "**Assumptions:**",
        "",
        *(f"- {a}" for a in rn.assumptions),
        "",
    ]
    if rn.errors:
        out += ["**Errors (recovered):**", "", *(f"- {e}" for e in rn.errors), ""]
    return "\n".join(out)
