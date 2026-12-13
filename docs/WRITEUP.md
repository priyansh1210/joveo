# RoleRadar (talent market scout agent): write-up

## Architecture

The agent is a LangGraph `StateGraph` with 14 nodes, each doing one job. Every choice of next step is a named conditional edge in `routing.py`. The two required decisions are explicit:

- **"Request clear?"** (`after_clarity`): clarify, plan, or stop.
- **"Enough postings?"** (`after_clean`): broaden and fetch again (at most twice; the counter lives in state), or fan out to analysis.

The analysis fans out with `Send`, one branch per 50 postings, merged by a reducer. The jobs API is a LangChain `@tool` bound to Gemini, which chooses the title variants to search; the code validates its arguments and keeps the approved country, place and window.

**The central design choice: the LLM never produces a number.** It reads (the request, the skills), plans and writes. `aggregate` computes every statistic in plain Python as numbered facts, each with its posting count and evidence. The writer must cite fact ids, and a validator rejects any number not in the cited facts; a rejected draft is retried with the errors, then each part falls back to text built from the facts. In the Austin sample the model wrote "USD 169,000" because fact F5 says 169,000. A saved brief can be re-checked without re-running it: `python -m scout.verify` recomputes its pay, employer and recency figures from the brief's own evidence, and CI runs it on both samples.

**A second choice came from measuring the data.** Adzuna returns only the first 500 characters of each ad, so skill counts taken from snippets were weak. Instead, 12 candidate skills are chosen (half the ones seen most in the snippets, half proposed by the LLM), and the jobs API counts each one as an exact phrase across the full ad text of every posting with that title. For Software Engineer in Austin, Python appears in 155 of 402 ads.

## Human in the loop

There are two pauses, both through `interrupt()` and resumed with `Command(resume=...)` on the same `thread_id`. The checkpointer is SQLite on the server and `InMemorySaver` in tests.

1. **Clarify.** "Engineer, Texas" pauses with two targeted questions, each showing the default it would assume. The answers go back through `intake`, so a vague answer triggers one more round. After 2 rounds the agent proceeds on stated assumptions. If there is still no role or place, it stops rather than inventing one. "Data Analyst, Bangalore" skips the pause.
2. **Review the plan.** Before anything is fetched, the user can approve, edit fields, or say "also search BI Analyst, last 90 days" in plain words.

The interrupted node is re-run on resume, so it has no side effects. The questions are generated in the previous node, so the same questions are shown and answered.

## Failure modes (honest)

- **The outlook is a demand proxy.** Adzuna has no candidate data, so "Competitive" for Austin means 402 postings a month from at least 88 employers, not a measured talent pool. Its confidence is therefore capped at Medium, and the brief says why.
- **Thin pay data in some markets.** Only 5 of 57 Bangalore postings published pay, so its band carries a Low tag. In Austin, 125 postings showed only Adzuna's *estimate*; these are excluded, which is correct but leaves 34 salaries.
- **Skill counts are a lower bound.** Exact-phrase matching misses synonyms, and only the 12 candidates are measured. The exact-phrase and AND modes disagree, and Adzuna doesn't document why. We use the conservative one.
- **The relevance filter is keyword-based.** It can keep an odd title or drop one with unusual wording. The run notes list every title it dropped, and why, so a reader can judge.
- **Pay periods are inferred.** Adzuna has no period field. Indian figures were checked against Adzuna's own pages and are always yearly; elsewhere the period comes from currency thresholds, which a rare odd figure can fool (outliers are then dropped).
- **Remote work is measured, not filtered.** Adzuna can't filter on it, so a "remote" request gets a count of ads that mention remote or hybrid, worded as mentions.
- **The free LLM tier is the operational risk.** About 20 requests per model per key per day, and on 13 December Google answered 503 or 504 on every model for hours, so runs took 5 to 11 minutes instead of about 2. The model × key chain rides out spent quotas; an overloaded chain waits 20 seconds and tries once more. With every model still down it falls back to plain parsing and fact-built text, or stops with a clear message, and never crashes. A skill list built while the model was down says it may be incomplete, and drops from High to Medium.
- **Live rehearsal found real bugs** ([REHEARSAL.md](REHEARSAL.md)): Adzuna's Singapore salaries (960 to 3,120) match no pay period, so Singapore pay is not reported; and two of my own bugs, now fixed and tested: Tokyo (not covered) was planned as Singapore, and a guard dropped the "which kind of engineer?" question.
- **A pay bug found live, after the samples were made.** An "SDE Intern, India" run put stipends near INR 15.8 lakh a year. Adzuna's page showed one ad as "12000 per month" while its API returned 144,000, already yearly; my rule read small rupee figures as monthly and multiplied them by 12 again. Indian pay is now never converted, and figures no real job pays (an ad reading "0.0000864 lacs/annum") are excluded and counted. The same postings now give a median of INR 13,500 a month. Both samples were unaffected, and `verify` still passes on them.

## What's next

**Fixing today's failure modes, most urgent first:**

1. **Survive outages.** A second model provider after Gemini, and a time limit per step, so a run stays near two minutes even when Google is overloaded. The code already takes a `provider:model-id` chain; only a key is missing.
2. **Firmer pay.** Read the pay period and work arrangement from the full ad text instead of inferring them (Adzuna has neither field), and add a second jobs source with more published pay.
3. **Fuller skill counts.** Query the API for every alias of a skill and take the union, so synonyms stop being missed.
4. **A better relevance filter.** Dropped titles are already listed by reason; add an LLM second opinion on the close calls.
5. **A real outlook.** Candidate-supply data, to turn the outlook from a demand proxy into a ratio.

**New:**

6. **Ask "out of how many?"** The validator checks that a number exists, not which group it describes, so a sample share (33% of 57) can sit beside a market count (63 a month).
7. **Trends.** Re-run each role and place weekly and report what changed, so a CSM can tell a client the market is heating up.
8. **A frozen benchmark.** Saved postings and expected facts, re-run after each prompt change, so brief quality is measured.
