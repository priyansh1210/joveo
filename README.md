# RoleRadar: a talent market scout agent

An agent that turns a hiring request like *"Data Analyst, Bangalore"* into a short market brief a customer success manager can hand to a client:
how many jobs are open, what they pay, which skills employers ask for, and how hard the role will be to fill.
Every number in the brief comes from real job postings and links back to them.

Built with **LangGraph** and **LangChain** on Python 3.11. It uses **Google Gemini** for language work and the **Adzuna jobs API** for postings.

- It **asks before guessing.** "Engineer, Texas" pauses with targeted questions ("Which engineering field?", "Which metro?"). It then resumes on the same thread with your answers.
- It **shows you its plan.** A second pause lets you approve the search plan or change it in plain words ("also search BI Analyst, last 90 days") before anything is fetched.
- **The model drives the search.** The jobs API is a LangChain `@tool` bound to the model, and the model decides which queries to run.
- **The numbers are computed, not written.** Python computes every statistic. The model writes prose around a numbered list of facts, and a validator rejects any number that is not in those facts.
- **There is a web UI and a CLI.** The UI shows the live agent graph (3D, with a flat fallback) and both pauses. The brief opens on its own page, with Overview, Market data and Evidence tabs, JSON and Markdown downloads, and print. Run notes sit on a separate page for the CSM.

Sample briefs: [`samples/`](samples/) holds one clear request and one ambiguous one, each as JSON and Markdown, with the questions asked.

---

## Quick start

You need Python 3.11+, a free [Gemini API key](https://aistudio.google.com) and a free [Adzuna key](https://developer.adzuna.com).

```bash
python -m venv .venv
.venv/Scripts/activate            # Windows;  source .venv/bin/activate on macOS/Linux
pip install -e ".[dev]"
cp .env.example .env               # then fill in GOOGLE_API_KEY, ADZUNA_APP_ID, ADZUNA_APP_KEY
```

**CLI**

```bash
scout "Data Analyst, Bangalore"            # pauses for plan approval (press Enter to approve)
scout "Data Analyst, Bangalore" --yes      # approve the plan automatically
scout "Engineer, Texas"                    # asks clarifying questions first
```

The brief prints to the terminal and is saved as `out/<role>-<place>.json` and `.md`.

**Web UI**

```bash
cd web && npm ci && npm run build && cd ..   # one-off: builds web/dist
uvicorn scout.server:app --port 8000         # then open http://localhost:8000
```

For UI development, run `npm run dev` in `web/` (Vite proxies `/api` to port 8000).

**Docker** (what the deployment runs)

```bash
docker build -t scout .
docker run -p 7860:7860 -e GOOGLE_API_KEY=... -e ADZUNA_APP_ID=... -e ADZUNA_APP_KEY=... scout
```

**Tests** use fake LLM and jobs clients, so they need no keys and no network:

```bash
pytest           # 98 tests, about 4 seconds
ruff check src tests
```

---

## How it works

### The graph

Generated from the compiled graph with `graph.get_graph().draw_mermaid()`. Dashed edges are routing decisions.

```mermaid
graph TD;
	__start__([start]) --> load_preferences;
	load_preferences --> intake;
	intake --> assess_clarity;
	assess_clarity -. unclear .-> clarify;
	assess_clarity -. clear .-> plan_search;
	assess_clarity -. "nothing to research" .-> __end__([end]);
	clarify --> intake;
	plan_search -. review on .-> review_plan;
	plan_search -. review off .-> fetch_postings;
	plan_search -. "unsupported country" .-> __end__;
	review_plan -.-> fetch_postings;
	review_plan -. "unsupported country" .-> __end__;
	fetch_postings --> clean_postings;
	clean_postings -. "too few, retries left" .-> broaden_search;
	clean_postings -. "Send, one per batch" .-> analyse_batch;
	clean_postings -. "no postings" .-> aggregate;
	broaden_search --> fetch_postings;
	analyse_batch --> measure_market;
	measure_market --> aggregate;
	aggregate --> write_brief;
	write_brief --> save_preferences;
	save_preferences --> __end__;
```

| Node | Job |
|---|---|
| `load_preferences` | Reads saved preferences (currency, pay period) for this user from the long-term `Store`. |
| `intake` | LLM structured output: turns free text plus any answers so far into a typed `HiringRequest`. |
| `assess_clarity` | LLM structured output: is the request clear? If not, writes 1–3 targeted questions and what it would assume. |
| `clarify` | **Pause 1.** `interrupt()` with the questions; resumes with `Command(resume=answers)`. |
| `plan_search` | LLM structured output: title variants, location, country, date range, target count, relevance keywords. |
| `review_plan` | **Pause 2.** Approve, edit fields, or describe a change in words (applied by the LLM). |
| `fetch_postings` | The model is bound to the `search_jobs` tool and chooses its calls. The arguments are validated, then run, and every call is logged. |
| `clean_postings` | Removes duplicates (by id, then by title + company + location) and filters for relevance. |
| `broaden_search` | Wider titles, a wider area, then a longer window, never narrower. At most 2 retries. |
| `analyse_batch` | Runs in parallel through `Send`, one per 50 postings: the LLM extracts skills per posting. |
| `measure_market` | Uses the jobs API's own counts: market volume, recency, and each skill across full ad texts. |
| `aggregate` | Pure Python: every statistic and a numbered list of facts, each with its posting count. |
| `write_brief` | LLM structured output, checked against the facts. It retries with the problems fed back, then falls back to text built from the facts. |
| `save_preferences` | Remembers preferences for the next run. |

**Why this shape.** Each node does one job. Every decision about where to go next is a named conditional edge in `routing.py`, never an `if` hidden inside a node. The two decisions the brief asks for are `after_clarity` ("Request clear?") and `after_clean` ("Enough postings?"). The counters they use (`clarification_rounds`, `fetch_attempts`) live in state, so the limits are visible and tested.

### The state, field by field

`ScoutState` (`src/scout/state.py`) is a `TypedDict`. Fields marked *add* or *merge* have reducers, so parallel batches and repeated nodes append to them instead of overwriting.

| Field | Written by | Meaning |
|---|---|---|
| `raw_request` | caller | The request exactly as typed. |
| `preferences` | `load_preferences` | Saved defaults from earlier runs. |
| `request` | `intake` | `HiringRequest`: role, location, seniority, work mode, currency, pay period. |
| `clarity` | `assess_clarity` | Clear or not, the questions, and the assumptions if left unanswered. |
| `clarification_rounds` | `clarify` | Pauses so far (cap: `MAX_CLARIFY_ROUNDS`, default 2). |
| `qa_log` *(add)* | `clarify` | Every question and answer: these become the run notes. |
| `plan` | `plan_search`, `review_plan`, `broaden_search` | The current `SearchPlan`. |
| `fetch_attempts` | `fetch_postings` | 1 = first fetch; 2–3 = broadened retries. |
| `search_log` *(add)* | `fetch_postings` | An audit record of every tool call: query, place, count, error. |
| `postings` *(merge)* | `fetch_postings` | All postings, keyed by id, so duplicate ids collapse as they arrive. |
| `relevant_ids` | `clean_postings` | The postings that survived deduplication and the relevance filter. |
| `duplicates_removed` | `clean_postings` | Reposts dropped. |
| `skills` *(merge)* | `analyse_batch` | Posting id → skills; the fan-in from parallel batches. |
| `market_counts` | `measure_market` | Jobs-API counts across full ad texts. |
| `stats` | `aggregate` | `MarketStats`: every number in the brief. |
| `facts` | `aggregate` | Numbered facts (F1, F2, …) the writer may cite. |
| `brief` | `write_brief` | The final `MarketBrief`. |
| `assumptions`, `errors` *(add)* | any node | Run notes. Failures are recorded here and never raised. |

### Human in the loop

Both pauses use `interrupt()` inside their own node. The checkpointer (SQLite on the server, `InMemorySaver` in tests) stores the thread, and `Command(resume=...)` continues it from the same point.

- **The pause node has no side effects.** On resume, LangGraph re-runs the interrupted node from the top. So the questions are generated in `assess_clarity`, and `clarify` only pauses and records the answers.
- **A vague answer gets one more round.** After `clarify`, the graph goes back through `intake` and `assess_clarity`. If the answer was vague ("whatever", or a blank), the agent asks again. After `MAX_CLARIFY_ROUNDS` it proceeds on its stated assumptions and says so in the run notes. If there is still no role or no place, it stops rather than inventing one.
- **The plan pause accepts three kinds of answer:** approve (Enter, "ok", "yes"), structured edits (a JSON object of fields, validated by Pydantic), or free text applied by the LLM. A bad edit keeps the old plan and records why.
- **The web server streams node events over SSE.** It resumes a run with `POST /api/runs/{id}/resume` and keeps each paused thread in SQLite, so a restart doesn't lose it.

### Where the numbers come from

The rule: **the model never produces a number.** `aggregate` computes every statistic in Python and writes it as a numbered fact. `write_brief` must cite fact ids, and `check_draft` rejects any number in the prose that isn't in a cited fact (counts of 10 or less are allowed). A rejected draft is retried once with the problems listed. If it fails again, each part falls back to text built directly from the facts.

- **Demand.** `measure_market` asks the jobs API how many postings carry the requested title, in total and for the last 7 and 14 days. The fetched postings are a sample (up to 300 are analysed). The brief says which figure is the market and which is the sample.
- **Pay.** Adzuna's own estimates (`salary_is_predicted`) are **excluded**: only pay the employer published counts. The pay figure is the midpoint of each posting's range. The pay period is detected with currency-aware limits; hourly pay is multiplied by 2,080 and monthly by 12, and each conversion is recorded. A range whose minimum and maximum fall in different periods is excluded, not averaged. Values outside a quarter to four times the median are dropped as implausible. The brief reports the median and the middle 50% (P25–P75), in one currency and one period, with the n behind them. **A pay band needs at least 3 published salaries**; below that, the brief gives no band and says why.
- **Skills.** Adzuna returns only the first 500 characters of each ad, which badly undercounts skills. So the LLM proposes candidate skills from those snippets, and the jobs API counts each one as an exact phrase across the **full** ad text of every posting with the requested title. This gives a lower bound (Adzuna's AND mode counts more; exact phrase is the conservative choice). Each skill is counted once per posting, and spelling variants are merged (Postgres = PostgreSQL). If fewer than 10 postings carry the exact title, the count falls back to the snippets and the brief says so.
- **Employers and titles.** These are counted on normalised names ("Acme Ltd" = "ACME").

### Confidence tags

| Tag | Rule | Why |
|---|---|---|
| **High** | 30 or more supporting postings, consistent signal | About 30 is where a median and its quartiles stop jumping when a few postings change. |
| **Medium** | 10–29 postings, or a mixed signal | There's a pattern, but a handful of postings could move it. Share it with a caveat. |
| **Low** | fewer than 10 | Directional only. |

"Mixed" lowers the tag by one level. For pay, mixed means a middle 50% wider than 75% of the median. Pay insights count only postings with published pay, never all postings. An insight that cites several facts takes the weakest tag and the smallest posting count among them.

### Hiring outlook

The outlook is a transparent points rubric in `analysis.outlook`, and the factors are printed in the brief:

- About 150 or more postings per 30 days: +2. About 40 or more: +1.
- 10 or more distinct employers, and at least half as many employers as postings: +1.
- 40% or more posted in the last 7 days: +1.
- Score 0–1 = **Favourable**, 2–3 = **Competitive**, 4 = **Hard to fill**. A role with fewer than 10 postings even after broadening = **Hard to fill** (niche).

**Adzuna has no candidate data**, so this is a demand-side proxy. Its confidence is never above Medium, and the brief says so.

---

## Robustness

| Situation | What happens | Test |
|---|---|---|
| More than 200 postings | Batches of 50 through `Send`, run in parallel and merged by a reducer | `test_more_than_200_postings_are_analysed_in_parallel_batches` |
| Niche role or small place | Broadens at most twice, then continues with Low tags and says so | `test_too_few_postings_broadens_at_most_twice` |
| Vague request | Pauses with 1–3 questions | `test_ambiguous_request_pauses_then_resumes_on_same_thread` |
| Vague answer | Asks once more, then proceeds on stated assumptions | `test_vague_answers_stop_after_max_rounds_and_proceed_on_assumptions` |
| Hourly, monthly or mixed pay; no pay at all | Normalised and recorded; no band when there is too little data | `test_hourly_pay_is_annualised_and_recorded`, `test_min_and_max_in_different_periods_are_excluded_not_averaged`, `test_facts_with_no_postings_say_so_and_never_invent_pay` |
| Jobs API 429, 5xx or timeouts | Exponential backoff; partial results kept; errors in the run notes | `test_retries_rate_limit_then_succeeds`, `test_keeps_partial_results_when_a_later_page_keeps_failing`, `test_jobs_api_outage_ends_gracefully` |
| Malformed or invented LLM output | Retries with the error, then the next model (every model on every key), then a fallback built from the facts | `test_invented_numbers_are_rejected_then_replaced_from_facts`, `test_chain_tries_every_model_on_every_key_in_order`, `test_llm_outage_during_analysis_still_yields_a_brief` |
| Unsupported country | Stops before searching, with a clear message | `test_unsupported_country_stops_before_searching` |
| The model makes no tool calls | Runs the plan's searches directly and notes it | `test_model_making_no_tool_calls_is_noted_in_run_notes` |
| Tool arguments the model made up | Validated and clamped before they reach the API | `test_tool_args_from_the_model_are_validated` |
| Page reloaded or closed mid-run | The run carries on in a server worker; the page re-attaches and replays the steps it missed. The run's slot is always freed | `test_a_run_outlives_its_viewer_and_a_reload_can_reattach` |
| Server restarted mid-run | The page keeps reconnecting for about a minute, then continues the run from its last checkpoint | `test_reattaching_to_a_run_this_process_never_saw` |
| Double-click, or two answers to one pause | Only one start goes out; a second driver of the same run is refused | `test_guards` |

**Gemini's free tier** allows only a few requests per model per day. The LLM layer (`llm.py`) throttles requests and tries every model on every key in order (`GOOGLE_API_KEY` may hold several comma-separated keys from different projects). It also skips a model and key pair once its daily quota is gone.

---

## Configuration

All settings are read from `.env`; see [`.env.example`](.env.example).

| Variable | Default | Purpose |
|---|---|---|
| `GOOGLE_API_KEY` | | One key, or several comma-separated keys from different projects. |
| `LLM_PROVIDER` / `LLM_MODEL` | `google_genai` / `gemini-3.6-flash` | Loaded through LangChain's `init_chat_model`; the provider is set in configuration, not in code. |
| `LLM_FALLBACK_MODEL` | | Comma-separated list, tried in order. |
| `ADZUNA_APP_ID` / `ADZUNA_APP_KEY` | | Jobs API credentials. |
| `MAX_CLARIFY_ROUNDS`, `MAX_FETCH_RETRIES`, `MIN_RELEVANT_POSTINGS` | 2, 2, 30 | The limits behind the two routing decisions. |
| `LLM_CACHE` | false | Development only: reuses answers to identical prompts. |

---

## Known limitations

- **No supply-side data.** The jobs API lists jobs, not candidates, so "Hard to fill" means high demand, not proven scarcity.
- **Skill counts are a lower bound.** Exact-phrase matching misses wording variants ("Postgres" in an ad counted under "PostgreSQL" only if the ad says PostgreSQL). Skills the model never proposes are never counted.
- **Pay disclosure is low in some markets.** In India only about 1 in 10 postings publishes pay, so Bangalore bands rest on a handful of postings and carry Low or Medium tags.
- **The relevance filter is keyword-based.** It can keep an odd title or drop a relevant one with unusual wording. The brief lists the most common titles so you can judge.
- **No currency conversion.** Pay is reported in the currency of the country searched. If you ask for another currency, the brief says it would need an exchange rate the data does not include.
- **Adzuna coverage.** Only Adzuna's supported countries work. Postings that one employer reposts through several agencies can survive deduplication.
- **Free-tier speed.** When a key's daily quota is exhausted, failover adds seconds per call. A full run takes about 1–3 minutes.

---

## Project layout

```
src/scout/
  graph.py        the StateGraph: nodes, edges, checkpointer, store
  state.py        ScoutState and its reducers
  routing.py      every conditional edge
  nodes/          intake & clarify, search & review, analysis & brief, preferences
  tools/adzuna.py the jobs API client and the @tool the model calls
  analysis.py     deterministic statistics, confidence, outlook, number checks
  prompts.py      every prompt, in one place
  schemas.py      Pydantic models for state, LLM output and the brief
  llm.py          model chain, retries, throttling, dev cache
  render.py       brief -> Markdown
  cli.py          terminal interface
  server.py       FastAPI: SSE runs, resume, graph shape, serves the UI
web/              React + TypeScript + Tailwind UI (three.js graph view)
tests/            pytest suite with fake LLM and jobs clients
samples/          two real runs: clear and ambiguous
```
