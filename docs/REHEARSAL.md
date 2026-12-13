# Rehearsal sweep: unusual inputs, run live

Before the live demo, the CLI was run on inputs chosen to break things: real Gemini (free tier, 4 keys) and the
real Adzuna API, answers piped in. Each finding below was fixed and covered by a test. On the day of the run
(13 Dec 2026) Gemini was overloaded: 503 and 504 errors on every model, on top of exhausted daily quotas. That
explains the long run times, and was a useful stress test of the failover chain.

| # | Input | Outcome | Time | Finding → fix |
|---|---|---|---|---|
| 1 | `Underwater welder, Aberdeen` | Brief, 0 relevant postings, Low confidence | 516 s | Broadening (to all of the UK, 180 days, related titles) found 11 postings; the relevance filter rightly rejected all of them (pipefitters, project managers). The brief read "only 0 postings" and padded one fact into four insights → wording fixed; never more insights than facts. Each 503/504 retried every key of the same model → an overloaded model now skips its other keys and goes last for 5 minutes. |
| 2 | `Software Engineer, Tokyo` | Brief about **Singapore** | 118 s | Japan isn't covered; the planner swapped in a covered country and broadening searched all of Singapore → the country found at intake now wins, so the run stops with a clear message. Singapore pay came out at about SGD 17,000 a year: Adzuna's SG salary figures (960 to 3,120) match no pay period → Singapore pay is not reported, and the brief says why. |
| 3 | `Barista, Austin` | Brief, Competitive | 107 s | None. Hourly pay was annualised (× 2,080) and noted; median USD 36,000 (about $17/hour). |
| 4 | `Engineer` + answers "not sure", "anywhere" | Brief after 2 rounds, on stated assumptions | 654 s | Only "Which location?" was asked, never which kind of engineer: the missing-field guard replaced the model's questions → it now keeps them. The brief writer was down, so the brief was built from facts: "136024" → counts now carry thousands separators. |
| 5 | `Datenanalyst, München` | Stopped, no brief | 218 s | Every model on every key was out of quota or overloaded, so the plain parser could not place München in Germany, and the run said "No jobs data for 'München'" → it now says it could not tell the country, and suggests naming it. |
| 6–10 | plan edit, clear India request, nonsense input, hourly US state, remote role | Paused | | Stopped with the daily quota spent; to re-run after the reset. |
