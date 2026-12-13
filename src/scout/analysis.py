"""Step 4, the deterministic half. Every number in the brief is computed here, in Python, from postings.

The LLM only extracts skills per posting (nodes/analyse.py) and writes prose around these numbers;
it never computes a statistic, so every figure in the brief traces back to real postings.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import date

from scout.markets import ANNUAL_ONLY, HOURS_PER_YEAR, UNREADABLE_PAY, period_limits
from scout.schemas import (
    Confidence,
    Count,
    DemandLevel,
    EvidenceLevel,
    Fact,
    MarketCounts,
    MarketStats,
    OutlookLabel,
    PayPeriod,
    PayPoint,
    Posting,
    SalaryStats,
    SearchCall,
)


def plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def only(n: int) -> str:
    """'only 3', or 'no' for zero: 'only 0 postings' reads like a bug in a client-facing brief."""
    return f"only {n}" if n else "no"


# --------------------------------------------------------------------------- confidence

HIGH_N, MEDIUM_N = 30, 10  # supporting postings needed for High / Medium (README explains the choice)


def confidence(n: int, mixed: bool = False) -> Confidence:
    """High: n >= 30 and consistent. Medium: 10-29, or High evidence that is mixed. Low: n < 10."""
    level = 0 if n >= HIGH_N else 1 if n >= MEDIUM_N else 2
    if mixed:
        level = min(level + 1, 2)
    return ("High", "Medium", "Low")[level]


# --------------------------------------------------------------------------- name merging


def name_key(text: str) -> str:
    """Spelling-insensitive key: 'Power BI', 'PowerBI' and 'power-bi' all become 'powerbi'."""
    return re.sub(r"[^a-z0-9+#]", "", text.lower())


# Known variants whose key differs from the canonical name's key. Everything else merges by `_key`.
SKILL_ALIASES = {
    "postgres": "PostgreSQL",
    "psql": "PostgreSQL",
    "js": "JavaScript",
    "ts": "TypeScript",
    "golang": "Go",
    "k8s": "Kubernetes",
    "amazonwebservices": "AWS",
    "gcp": "Google Cloud",
    "googlecloudplatform": "Google Cloud",
    "microsoftazure": "Azure",
    "msazure": "Azure",
    "msexcel": "Excel",
    "microsoftexcel": "Excel",
    "advancedexcel": "Excel",
    "microsoftpowerbi": "Power BI",
    "mssql": "SQL Server",
    "microsoftsqlserver": "SQL Server",
    "reactjs": "React",
    "vuejs": "Vue",
    "node": "Node.js",
    "ml": "Machine Learning",
    "nlp": "Natural Language Processing",
    "naturallanguageprocessing": "Natural Language Processing",
    "restapi": "REST APIs",
    "restapis": "REST APIs",
    "restful": "REST APIs",
    "restfulapis": "REST APIs",
    "cicd": "CI/CD",
    "python3": "Python",
    "googlesheets": "Google Sheets",
    "gsheets": "Google Sheets",
    "dotnet": ".NET",
}


def _top(counter: Counter[str], names: dict[str, Counter[str]], total: int, k: int) -> list[Count]:
    """The k most common keys, each shown under its most frequent spelling, with its share of `total`."""
    return [
        Count(name=names[key].most_common(1)[0][0], count=n, share=round(n / total, 3) if total else 0.0)
        for key, n in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[:k]  # ties by name: reproducible
    ]


def parse_skill(raw: str) -> tuple[str, str] | None:
    """(merge key, display name) for one extracted skill; None for an empty string or a whole sentence."""
    raw = raw.strip()
    if not raw or len(raw) > 60:
        return None
    name = SKILL_ALIASES.get(name_key(raw), raw)
    return (name_key(name), name) if name_key(name) else None


def skill_keys(skills: list[str]) -> set[str]:
    return {s[0] for raw in skills if (s := parse_skill(raw))}


def skill_counts(skills_by_posting: dict[str, list[str]], k: int = 15) -> tuple[list[Count], int]:
    """Count each skill once per posting, merging spelling variants. Returns (top skills, postings with skills)."""
    counter: Counter[str] = Counter()
    names: dict[str, Counter[str]] = defaultdict(Counter)
    for skills in skills_by_posting.values():
        for raw in skills:
            if s := parse_skill(raw):
                names[s[0]][s[1]] += 1
        counter.update(skill_keys(skills))  # a set: a skill listed twice in one posting still counts once
    covered = sum(bool(skill_keys(v)) for v in skills_by_posting.values())
    return _top(counter, names, len(skills_by_posting), k), covered


_COMPANY_SUFFIX = re.compile(
    r"\b(private limited|pvt\.? ltd\.?|pvt|limited|ltd\.?|inc\.?|llc|llp|plc|gmbh|corp\.?|corporation|co\.?)$", re.I
)


def _company_key(name: str) -> str:
    return name_key(_COMPANY_SUFFIX.sub("", name.strip().rstrip(".,")).strip())


def count_by(values: Iterable[str | None], keyfn=name_key, k: int = 10) -> tuple[list[Count], int, int]:
    """Group values by a normalised key. Returns (top k, number of distinct keys, number counted)."""
    counter: Counter[str] = Counter()
    names: dict[str, Counter[str]] = defaultdict(Counter)
    for v in values:
        if v and v.strip() and (key := keyfn(v)):
            counter[key] += 1
            names[key][v.strip()] += 1
    total = sum(counter.values())
    return _top(counter, names, total, k), len(counter), total


# --------------------------------------------------------------------------- salary

FACTOR = {"hourly": HOURS_PER_YEAR, "monthly": 12, "annual": 1}  # to annual


def _period(value: float, currency: str) -> PayPeriod:
    hourly_max, monthly_max = period_limits(currency)
    return "hourly" if value < hourly_max else "monthly" if value < monthly_max else "annual"


def annual_pay(p: Posting, currency: str) -> tuple[float, PayPeriod] | None:
    """Midpoint of the posting's range, annualised. None if no usable pay; raises ValueError if inconsistent."""
    bounds = [b for b in (p.salary_min, p.salary_max) if b is not None and b > 0]
    if not bounds:
        return None
    if currency in ANNUAL_ONLY:
        return (min(bounds) + max(bounds)) / 2, "annual"
    periods = {_period(b, currency) for b in bounds}
    if len(periods) > 1:
        raise ValueError(f"min and max read as different pay periods: {bounds}")
    period = periods.pop()
    return (min(bounds) + max(bounds)) / 2 * FACTOR[period], period


def _round(value: float, period: PayPeriod) -> float:
    step = {"annual": 1000, "monthly": 100, "hourly": 0.5}[period]
    return round(value / step) * step


def salary_stats(postings: list[Posting], currency: str, period: PayPeriod = "annual") -> SalaryStats:
    """Median and middle 50% of employer-disclosed pay, in one currency and one period."""
    points: list[PayPoint] = []
    converted: Counter[str] = Counter()
    disclosed = predicted = inconsistent = unreadable = too_low = 0
    for p in postings:
        has_pay = p.salary_min is not None or p.salary_max is not None
        if not has_pay:
            continue
        if p.salary_is_predicted:  # Adzuna's own estimate, not what the employer published
            predicted += 1
            continue
        disclosed += 1
        if currency in UNREADABLE_PAY:
            unreadable += 1
            continue
        try:
            pay = annual_pay(p, currency)
        except ValueError:
            inconsistent += 1
            continue
        if not pay:
            continue
        if pay[0] < ANNUAL_ONLY.get(currency, 0):
            too_low += 1
            continue
        points.append(PayPoint(posting_id=p.id, read_as=pay[1], value=round(pay[0] / FACTOR[period], 2)))
        if pay[1] != "annual":
            converted[pay[1]] += 1
    stats = SalaryStats(
        currency=currency,
        period=period,
        disclosed=disclosed,
        share_disclosed=round(disclosed / len(postings), 3) if postings else 0.0,
        n=len(points),
        predicted_excluded=predicted,
        converted=dict(converted),
        inconsistent_excluded=inconsistent,
        unreadable_excluded=unreadable,
        too_low_excluded=too_low,
    )
    if points:  # drop implausible values (junk or equity-only roles) relative to the median of the rest
        mid = statistics.median(pt.value for pt in points)
        kept = [pt for pt in points if mid / 4 <= pt.value <= mid * 4]
        stats.outliers_excluded, stats.n, stats.points = len(points) - len(kept), len(kept), kept
    if stats.points:
        stats.median, stats.p25, stats.p75 = pay_summary([pt.value for pt in stats.points], period)
    return stats


def pay_summary(values: list[float], period: PayPeriod) -> tuple[float, float, float]:
    """Median, 25th and 75th percentile of pay values, rounded for the period. Shared with `scout.verify`."""
    q = statistics.quantiles(values, n=4, method="inclusive") if len(values) > 1 else [values[0]] * 3
    median, p25, p75 = (_round(v, period) for v in (statistics.median(values), q[0], q[2]))
    return median, p25, p75


def salary_is_mixed(s: SalaryStats) -> bool:
    """A middle 50% wider than 75% of the median means very different jobs (or seniorities) are mixed."""
    return bool(s.median and s.p25 is not None and s.p75 is not None and (s.p75 - s.p25) / s.median > 0.75)


# --------------------------------------------------------------------------- recency


def recency(postings: list[Posting], today: date) -> dict[str, int]:
    """Cumulative counts: postings published in the last 7 / 14 / 30 days, plus undated ones."""
    return recency_of([p.created.date() if p.created else None for p in postings], today)


def recency_of(posted: list[date | None], today: date) -> dict[str, int]:
    """`recency` on publication dates alone (a saved brief keeps only these). Shared with `scout.verify`."""
    ages = [(today - d).days for d in posted if d]
    return {
        "last_7_days": sum(a <= 7 for a in ages),
        "last_14_days": sum(a <= 14 for a in ages),
        "last_30_days": sum(a <= 30 for a in ages),
        "undated": len(posted) - len(ages),
    }


# --------------------------------------------------------------------------- outlook


def postings_per_30_days(stats: MarketStats) -> int:
    return round(stats.market_postings * 30 / max(stats.window_days, 1))


def demand_and_evidence(stats: MarketStats, broadened: bool) -> tuple[DemandLevel, EvidenceLevel]:
    """Two plain readings beside the outlook label: how many employers are hiring, and how much data says so."""
    per_30 = postings_per_30_days(stats)
    demand: DemandLevel = "High" if per_30 >= 150 else "Moderate" if per_30 >= 40 else "Low"
    n = stats.relevant
    evidence: EvidenceLevel = "Strong" if n >= HIGH_N else "Moderate" if n >= MEDIUM_N else "Limited"
    if broadened and evidence == "Strong":  # a wider search is not the market that was asked about
        evidence = "Moderate"
    return demand, evidence


def outlook(stats: MarketStats, broadened: bool) -> tuple[OutlookLabel, list[str], Confidence]:
    """A transparent, demand-side rubric. Adzuna has no candidate (supply) data, so this is a proxy:
    confidence is capped at Medium and the brief says so."""
    n, market = stats.relevant, stats.market_postings
    if broadened and market < MEDIUM_N:
        found = (
            "no matching postings found in this search, even after broadening, so this label is directional only"
            if market == 0
            else f"{only(market)} postings found even after broadening the search"
        )
        return "Hard to fill", [f"niche role: {found}"], "Low"
    per_30 = postings_per_30_days(stats)
    factors, score = [], 0
    if per_30 >= 150:
        score += 2
        factors.append(f"high demand: about {per_30:,} postings per 30 days (+2)")
    elif per_30 >= 40:
        score += 1
        factors.append(f"moderate demand: about {per_30:,} postings per 30 days (+1)")
    else:
        factors.append(f"low demand: about {per_30:,} postings per 30 days (+0)")
    if stats.distinct_employers >= 10 and stats.distinct_employers >= 0.5 * n:
        score += 1
        factors.append(f"many employers competing: {stats.distinct_employers:,} distinct employers (+1)")
    else:
        factors.append(f"demand concentrated: {stats.distinct_employers:,} distinct employers (+0)")
    fresh = stats.share_last_7_days
    if stats.window_days < 30:
        # The 40% bar assumes a 30-day window (an even spread puts about 23% in the last 7 days). In a shorter
        # window the share is high by construction: seen live, a 7-day plan scored "100% in the last 7 days".
        factors.append(f"recency not scored: the search covers only {stats.window_days} days (+0)")
    elif fresh >= 0.4:
        score += 1
        factors.append(f"active hiring: {fresh:.0%} posted in the last 7 days (+1)")
    else:
        factors.append(f"steady hiring: {fresh:.0%} posted in the last 7 days (+0)")
    label: OutlookLabel = "Favourable" if score <= 1 else "Competitive" if score <= 3 else "Hard to fill"
    conf: Confidence = "Low" if market < MEDIUM_N else "Medium"  # never High: no supply-side data
    return label, factors, conf


# --------------------------------------------------------------------------- facts


def money(value: float, s: SalaryStats) -> str:
    per = {"annual": "per year", "monthly": "per month", "hourly": "per hour"}[s.period]
    return f"{s.currency} {value:,.2f} {per}" if s.period == "hourly" else f"{s.currency} {value:,.0f} {per}"


def build_stats_and_facts(
    relevant: list[Posting],
    skills_by_posting: dict[str, list[str]],
    *,
    today: date,
    window_days: int,
    currency: str,
    period: PayPeriod,
    place: str,
    total_available: int | None,
    counts: MarketCounts | None = None,
    skill_gaps: str = "",
) -> tuple[MarketStats, list[Fact]]:
    """All statistics, and the numbered facts the brief writer is allowed to use."""
    ids = [p.id for p in relevant]
    n = len(relevant)
    employers, distinct, _ = count_by((p.company for p in relevant), keyfn=_company_key, k=10)
    titles, _, _ = count_by((p.title for p in relevant), k=5)
    snippet_skills, covered = skill_counts(skills_by_posting)
    if counts and counts.skills:
        skills = counts.skills
        basis = (
            f"full ad text of the {counts.base:,} postings titled '{counts.title}' "
            "(jobs API exact-phrase counts, a lower bound)"
        )
    else:
        skills = snippet_skills
        basis = f"ad snippets of {len(skills_by_posting)} analysed postings (LLM extraction)"
    if skill_gaps:  # shown wherever the skills are: the brief must not present a partial list as complete
        basis += f"; the list may be incomplete: {skill_gaps}"
    market = max(n, counts.base) if counts else n
    sample_recency = recency(relevant, today)
    use_api_recency = bool(counts and counts.base > n and counts.last_7_days is not None)
    if use_api_recency:
        fresh = counts.last_7_days / counts.base
    else:
        dated = n - sample_recency["undated"]
        fresh = sample_recency["last_7_days"] / dated if dated else 0.0
    stats = MarketStats(
        market_postings=market,
        relevant=n,
        analysed=len(skills_by_posting),
        total_available=total_available,
        window_days=window_days,
        recency=sample_recency,
        share_last_7_days=round(fresh, 3),
        distinct_employers=distinct,
        top_employers=employers,
        top_titles=titles,
        salary=salary_stats(relevant, currency, period),
        skills=skills,
        skills_basis=basis,
        snippet_skills=snippet_skills,
        skill_coverage=covered,
    )

    facts: list[Fact] = []

    def add(text: str, postings: int, conf: Confidence, evidence: list[str]) -> None:
        facts.append(
            Fact(id=f"F{len(facts) + 1}", text=text, postings=postings, confidence=conf, evidence=evidence[:25])
        )

    if n == 0:
        add(f"No relevant postings were found for this role in {place} in the last {window_days} days.", 0, "Low", [])
        return stats, facts

    if counts and counts.base > n:  # we fetched a sample: the API's own count is the market volume
        add(
            f"The jobs API lists {counts.base:,} postings titled '{counts.title}' in {place} in the last "
            f"{window_days} days; this brief analyses a sample of {n:,} relevant postings from {distinct:,} employers.",
            counts.base,
            confidence(counts.base),
            ids,
        )
    else:
        add(
            f"{n:,} relevant postings in {place} in the last {window_days} days, from {distinct:,} distinct employers.",
            n,
            confidence(n),
            ids,
        )
    r = stats.recency
    dated = n - r["undated"]
    if use_api_recency:
        text = (
            f"Of the {counts.base:,} postings titled '{counts.title}', {counts.last_7_days:,} "
            f"({counts.last_7_days / counts.base:.0%}) were published in the last 7 days"
        )
        if counts.last_14_days is not None:
            text += f" and {counts.last_14_days:,} ({counts.last_14_days / counts.base:.0%}) in the last 14 days"
        add(text + ".", counts.base, confidence(counts.base), ids)
    elif dated:
        recent = [p.id for p in relevant if p.created and (today - p.created.date()).days <= 7]
        add(
            f"{r['last_7_days']:,} of {dated:,} dated postings ({r['last_7_days'] / dated:.0%}) were published in the "
            f"last 7 days and {r['last_14_days']:,} ({r['last_14_days'] / dated:.0%}) in the last 14 days.",
            dated,
            confidence(dated),
            recent,
        )
    if employers:
        top = ", ".join(f"{e.name} ({e.count})" for e in employers[:5])
        add(f"Top hiring employers by number of postings: {top}.", n, confidence(n), ids)

    s = stats.salary
    disclosing = [p.id for p in relevant if not p.salary_is_predicted and (p.salary_min or p.salary_max)]
    text = f"{s.disclosed:,} of {n:,} postings ({s.share_disclosed:.0%}) disclose pay."
    if s.predicted_excluded:
        text += f" {s.predicted_excluded:,} more show only an Adzuna salary estimate, which is excluded."
    add(text, n, confidence(n), disclosing)
    if s.n and s.median is not None:
        mixed = salary_is_mixed(s)
        add(
            f"Median disclosed pay is {money(s.median, s)}; the middle 50% earn {money(s.p25, s)} to "
            f"{money(s.p75, s)} (based on {s.n} postings{', a wide spread' if mixed else ''}).",
            s.n,
            confidence(s.n, mixed),
            [pt.posting_id for pt in s.points],  # exactly the salaries used, not every posting showing pay
        )
    analysed = stats.analysed
    if counts and counts.skills:
        for sk in skills[:6]:
            add(
                f"{sk.name} appears in the full ad text of {sk.count:,} of {counts.base:,} postings titled "
                f"'{counts.title}' ({sk.share:.0%}).",
                counts.base,
                confidence(counts.base, bool(skill_gaps)),  # each count is exact; the list around it is partial
                counts.evidence.get(sk.name, []),
            )
    elif skills and analysed:
        thin = covered < 0.5 * analysed  # most postings yielded no skills (e.g. very short descriptions)
        for sk in skills[:6]:
            key = name_key(sk.name)
            with_skill = [pid for pid, sks in skills_by_posting.items() if key in skill_keys(sks)]
            add(
                f"{sk.name} is requested in {sk.count:,} of {analysed:,} analysed postings ({sk.share:.0%}).",
                analysed,
                confidence(analysed, thin or bool(skill_gaps)),
                with_skill,
            )
    if skill_gaps and skills:
        add(f"The skill list may be incomplete: {skill_gaps}, so a common skill can be missing.", analysed, "Low", [])
    if counts and counts.work_mode:  # only when the request named a work arrangement
        said = " and ".join(f"'{c.name}' in {c.count:,} ({c.share:.0%})" for c in counts.work_mode)
        add(
            f"Of the {counts.base:,} postings titled '{counts.title}', the full ad text mentions {said}: "
            "a mention, not a confirmed work arrangement.",
            counts.base,
            confidence(counts.base, True),  # a mention is a mixed signal ("not remote" also mentions it)
            counts.work_mode_evidence,
        )
    if titles:
        top_t = ", ".join(f"'{t.name}' ({t.count})" for t in titles[:3])
        add(f"Most common job titles: {top_t}.", n, confidence(n), ids)
    return stats, facts


def requested_scope_fact(
    first: list[Posting],
    first_calls: list[SearchCall],
    *,
    country: str,
    needed: int,
    wider: str,
    currency: str,
    period: PayPeriod,
    min_band: int,
) -> Fact:
    """F0, for a broadened run: what the search as requested showed, before the brief moves to a wider one.
    A national salary band answers a different question from a city one, so the requested market comes first."""
    call = first_calls[0]
    scope = f"As requested ({call.where or country}, last {call.max_days_old} days)"
    lost = [c for c in first_calls if c.error and not c.fetched]  # failed before any page arrived
    if len(lost) == len(first_calls):  # no data at all: never let a failure read as an empty market
        text = (
            f"{scope}, the search failed ({lost[0].error}), so the requested market could not be measured; "
            f"this brief uses a wider search: {wider}."
        )
        return Fact(id="F0", text=text, postings=0, confidence="Low", evidence=[])

    def outcome(c: SearchCall) -> str:  # each count stays with its own title: they overlap, so never add them
        if c.error and not c.fetched:
            return f"'{c.what}' search failed"
        if c.total_available == 0:
            return f"'{c.what}' no keyword matches"
        # "matches", not "listed": the API matches the words anywhere in an ad, so most need not be this job
        listed = f"{c.total_available:,} keyword matches" if c.total_available is not None else f"{c.fetched:,} fetched"
        return f"'{c.what}' {listed}" + (", ended early" if c.error else "")

    per_query = "; ".join(outcome(c) for c in first_calls)
    together = f"{len(first):,} unique relevant postings" if first else "no relevant postings"
    text = f"{scope}: {per_query}. Together {together}"
    if any(c.error for c in first_calls):
        text += " confirmed; some searches failed or ended early, so there may be more"
    text += f". That is below the {needed} needed, so the rest of this brief uses a wider search: {wider}."
    pay = salary_stats(first, currency, period)
    if pay.n >= min_band and pay.median is not None:
        text += f" In the requested area, median disclosed pay was {money(pay.median, pay)} ({pay.n} postings)."
    return Fact(
        id="F0", text=text, postings=len(first), confidence=confidence(len(first)), evidence=[p.id for p in first][:25]
    )


# --------------------------------------------------------------------------- number check

_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_in(text: str) -> set[str]:
    """Every number in a text, normalised: '1,20,000' and '120000' are the same; '45.0' is '45'."""
    out = set()
    for m in _NUMBER.findall(text):
        v = m.replace(",", "").rstrip(".")
        out.add(v[:-2] if v.endswith(".0") else v)
    return out


def unsupported_numbers(text: str, allowed: set[str]) -> list[str]:
    """Numbers in `text` that are not in `allowed`. Small counting words (1-10) are always fine."""
    return sorted(v for v in numbers_in(text) if v not in allowed and not (v.isdigit() and int(v) <= 10))
