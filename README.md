<div align="center">

<img src="docs/assets/banner.png" alt="RoleRadar: type a role and a place, get the hiring market back, every number traced to real postings" width="100%">

### A hiring request goes in. A market brief a CSM can hand to a client comes out.

<p>
<img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-eba52b?style=for-the-badge&logo=python&logoColor=1e1e1e&labelColor=fffaf3">
<img alt="LangGraph" src="https://img.shields.io/badge/LangGraph-1.3-a99bff?style=for-the-badge&logo=langchain&logoColor=1e1e1e&labelColor=fffaf3">
<img alt="LangChain" src="https://img.shields.io/badge/LangChain-1.6-a99bff?style=for-the-badge&logo=langchain&logoColor=1e1e1e&labelColor=fffaf3">
<img alt="Gemini" src="https://img.shields.io/badge/LLM-Gemini-ee6a55?style=for-the-badge&logo=googlegemini&logoColor=1e1e1e&labelColor=fffaf3">
<img alt="Adzuna jobs API" src="https://img.shields.io/badge/Jobs-Adzuna%20API-ee6a55?style=for-the-badge&labelColor=fffaf3">
</p>
<p>
<img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-SSE-1e1e1e?style=for-the-badge&logo=fastapi&logoColor=fffaf3">
<img alt="React" src="https://img.shields.io/badge/React-19-1e1e1e?style=for-the-badge&logo=react&logoColor=fffaf3">
<img alt="three.js" src="https://img.shields.io/badge/three.js-live%20graph-1e1e1e?style=for-the-badge&logo=threedotjs&logoColor=fffaf3">
<a href="https://github.com/priyansh1210/roleradar/actions/workflows/ci.yml"><img alt="CI: ruff and pytest" src="https://img.shields.io/github/actions/workflow/status/priyansh1210/roleradar/ci.yml?branch=main&style=for-the-badge&logo=pytest&logoColor=fffaf3&label=tests&labelColor=1e1e1e"></a>
<img alt="Ruff" src="https://img.shields.io/badge/lint-ruff-1e1e1e?style=for-the-badge&logo=ruff&logoColor=fffaf3">
</p>

<a href="https://roleradar-qepy.onrender.com/"><img alt="Try the live app" src="https://img.shields.io/badge/%E2%96%B6%20Try%20it%20live-roleradar--qepy.onrender.com-eba52b?style=for-the-badge&labelColor=1e1e1e"></a>

**[See it](#-see-it)** &nbsp;|&nbsp; **[Quick start](#-quick-start)** &nbsp;|&nbsp; **[The graph](#-the-graph)** &nbsp;|&nbsp; **[Human in the loop](#-human-in-the-loop)** &nbsp;|&nbsp; **[Where the numbers come from](#-where-the-numbers-come-from)** &nbsp;|&nbsp; **[Robustness](#-robustness)** &nbsp;|&nbsp; **[Limitations](#-known-limitations)**

</div>

---

## 🎯 What it does

A customer success manager gets three questions with every new hiring campaign: *how competitive is this role here, what should we pay, and which skills should the ad lead with?* Answering them by hand takes hours and rarely comes with evidence.

RoleRadar answers them in a couple of minutes. You type a role and a place, optionally with a seniority or remote / hybrid; it asks about anything unclear, shows you its search plan, pulls real postings from the Adzuna jobs API, and writes a short brief: **how many jobs are open, what they pay, which skills employers want, and how hard the role will be to fill.** Every number in the brief comes from the postings and links back to them.

<table>
<tr>
<td width="33%" valign="top">

### 🟧 Asks before guessing
*"Engineer, Texas"* pauses with targeted questions (*which field? which city?*) and resumes on the same thread with your answers. A clear request skips the pause.

</td>
<td width="33%" valign="top">

### 🟪 Shows its plan
A second pause lets you approve the search plan, or change it in plain words (*"also search BI Analyst, last 90 days"*), before anything is fetched.

</td>
<td width="33%" valign="top">

### 🟥 Never invents a number
Python computes every statistic as a numbered fact. The model writes prose around the facts, and a validator rejects any number that isn't in them.

</td>
</tr>
</table>

### Two real runs, side by side

Both from 2026-12-13, live Gemini and Adzuna, saved in [`samples/`](samples/) as JSON and Markdown with the full transcript. Both also open instantly in the [live app](https://roleradar-qepy.onrender.com/): press an example under the request box. That calls no model and no jobs API, so it works even when the free quota is out.

| | 🟢 Clear request | 🟠 Ambiguous request |
|---|---|---|
| **Typed** | `Data Analyst, Bangalore` | `Engineer, Texas` |
| **Questions asked** | None, straight through | 2: *which discipline?* → **Software**; *which city?* → **Austin** |
| **Hiring outlook** | **Competitive** (Medium) | **Competitive** (Medium) |
| **Demand** | About 63 postings in 30 days, 51 employers | 402 postings in 30 days, 88 employers in the sample |
| **Pay band** (middle 50%) | INR 1,100,000 to 1,600,000 a year, from 5 published salaries (**Low** confidence: few Indian ads publish pay) | USD 130,000 to 185,000 a year, from 34 published salaries |
| **Lead the ad with** | Analytics (52%), SQL (48%), Reporting (46%), Power BI (35%) | APIs (47%), Python (39%), Java (37%), AWS (31%) |
| **Brief** | [Markdown](samples/clear-data-analyst-bangalore/data-analyst-bangalore.md) / [JSON](samples/clear-data-analyst-bangalore/data-analyst-bangalore.json) | [Markdown](samples/ambiguous-engineer-texas/software-engineer-austin.md) / [JSON](samples/ambiguous-engineer-texas/software-engineer-austin.json) |

---

## 📸 See it

**The agent at work.** The **Architecture** button opens the whole graph at any time, even mid-run, and each step lights up as it runs. Here it has stopped at the first pause, asking which kind of engineer before it searches; the questions themselves wait on the research page, beside a log of every step.

<img src="docs/assets/architecture.jpg" alt="The Architecture view mid-run: the agent graph with the first three steps done and the Ask you step waiting for an answer" width="100%">

<table>
<tr>
<td width="50%" valign="top">

**The same graph in 3D.** React Three Fiber, lit by the real streamed node events: the pauses glow, the retry loop shows its counter, and one satellite orbits per parallel batch. Lazy-loaded, with the flat view as a fallback.

<img src="docs/assets/graph-3d.jpg" alt="The agent graph drawn in 3D, with done steps in lavender and the waiting pause in marigold">

</td>
<td width="50%" valign="top">

**The research page.** One input, one option (review the plan first), and finished examples to open instantly. The graph stays behind the Architecture button.

<img src="docs/assets/research.jpg" alt="The research page: a large headline, the search box and a radar illustration">

</td>
</tr>
</table>

**The brief.** It opens on its own page, with Overview, Market data and Evidence tabs. Downloads come as Markdown or JSON, and Print gives all three tabs on paper. Run notes (questions, searches, assumptions) sit on a separate page for the CSM.

<table>
<tr>
<td width="50%"><img src="docs/assets/brief-overview.jpg" alt="Brief overview: Software Engineer in Austin, Hard to fill outlook, summary, three recommendation cards and the insights list"></td>
<td width="50%"><img src="docs/assets/brief-market.jpg" alt="Brief market data: skill bars, pay quartiles with the median highlighted, and the top hiring employers"></td>
</tr>
</table>

**Any screen size, no sideways scrolling.** On a phone the graph turns on its side, and the evidence tables become stacked rows.

<img src="docs/assets/phones.jpg" alt="Three phone screens: the agent graph drawn top to bottom, the brief title and outlook, and the evidence facts list" width="100%">

---

## ✅ Requirements coverage

<table>
<tr><th>Requirement</th><th>How</th><th>Where</th></tr>
<tr><td colspan="3"><b>Must have</b></td></tr>
<tr><td>✅ <code>StateGraph</code> with a typed state</td><td>21-field <code>TypedDict</code>, reducers on every field that fans in</td><td><a href="src/scout/state.py"><code>state.py</code></a>, <a href="src/scout/graph.py"><code>graph.py</code></a></td></tr>
<tr><td>✅ Pause with <code>interrupt()</code>, resume with <code>Command(resume=...)</code></td><td>Clarifying questions, in their own side-effect-free node</td><td><a href="src/scout/nodes/intake.py"><code>nodes/intake.py</code></a></td></tr>
<tr><td>✅ Checkpointer, same-thread resume</td><td><code>SqliteSaver</code> on the server (survives restarts while its disk is kept), <code>InMemorySaver</code> in the CLI and tests</td><td><a href="src/scout/server.py"><code>server.py</code></a></td></tr>
<tr><td>✅ Conditional edges for both decisions</td><td><code>after_clarity</code> ("Request clear?") and <code>after_clean</code> ("Enough postings?", at most 2 retries)</td><td><a href="src/scout/routing.py"><code>routing.py</code></a></td></tr>
<tr><td>✅ Jobs API as a <code>@tool</code> bound to the model</td><td>The model chooses the queries; its arguments are validated before they reach the API</td><td><a href="src/scout/tools/search_jobs.py"><code>tools/search_jobs.py</code></a></td></tr>
<tr><td>✅ Brief from Pydantic models, not parsed text</td><td><code>with_structured_output(method="json_schema")</code> everywhere the model answers</td><td><a href="src/scout/schemas.py"><code>schemas.py</code></a>, <a href="src/scout/llm.py"><code>llm.py</code></a></td></tr>
<tr><td colspan="3"><b>Good to have</b></td></tr>
<tr><td>✅ Web UI that handles the pause</td><td>React + TypeScript + Tailwind, both pauses, survives reloads and server restarts</td><td><a href="web/src"><code>web/</code></a></td></tr>
<tr><td>✅ Deployable app</td><td>One Docker image: FastAPI serves the API and the built UI</td><td><a href="Dockerfile"><code>Dockerfile</code></a></td></tr>
<tr><td>✅ Second pause: approve or edit the plan</td><td>Approve, edit fields, or describe a change in words</td><td><a href="src/scout/nodes/search.py"><code>nodes/search.py</code></a></td></tr>
<tr><td>✅ Parallel batches with <code>Send</code></td><td>One branch per 50 postings, merged by a reducer</td><td><a href="src/scout/routing.py"><code>routing.py</code></a></td></tr>
<tr><td>✅ Retries and a fallback model</td><td>Retry with the error fed back, then every model on every key, then a brief built from the facts</td><td><a href="src/scout/llm.py"><code>llm.py</code></a></td></tr>
<tr><td colspan="3"><b>Stretch</b></td></tr>
<tr><td>✅ Long-term memory with a <code>Store</code></td><td>SQLite-backed <code>SqliteStore</code> remembers currency and pay period per user, across runs and restarts (on the free live app, until the next deploy)</td><td><a href="src/scout/nodes/preferences.py"><code>nodes/preferences.py</code></a></td></tr>
</table>

---

## 🚀 Quick start

You need Python 3.11+, a free [Gemini API key](https://aistudio.google.com) and a free [Adzuna key](https://developer.adzuna.com).

```bash
python -m venv .venv
.venv/Scripts/activate            # Windows;  source .venv/bin/activate on macOS/Linux
pip install -c constraints.txt -e ".[dev]"   # the exact versions the tests passed with
cp .env.example .env               # then fill in GOOGLE_API_KEY, ADZUNA_APP_ID, ADZUNA_APP_KEY
```

<table>
<tr>
<td width="50%" valign="top">

**🖥️ Web UI**

```bash
cd web && npm ci && npm run build && cd ..
uvicorn scout.server:app --port 8000
# open http://localhost:8000
```

For UI work, run `npm run dev` in `web/`; Vite proxies `/api` to port 8000.

</td>
<td width="50%" valign="top">

**⌨️ CLI**

```bash
scout "Data Analyst, Bangalore"        # pauses for plan approval (Enter approves)
scout "Data Analyst, Bangalore" --yes  # approves the plan for you
scout "Engineer, Texas"                # asks clarifying questions first
```

The brief prints to the terminal and is saved as `out/<role>-<place>.json` and `.md`.

</td>
</tr>
<tr>
<td width="50%" valign="top">

**🐳 Docker** (what the deployment runs)

```bash
docker build -t roleradar .
docker run -p 7860:7860 -e GOOGLE_API_KEY=... \
  -e ADZUNA_APP_ID=... -e ADZUNA_APP_KEY=... roleradar
```

**☁️ Render** ([live here](https://roleradar-qepy.onrender.com/)): a free Docker web service built from this repo, health check `/api/health`, keys set as environment variables. Each push to `main` redeploys.

</td>
<td width="50%" valign="top">

**🧪 Tests** use fake LLM and jobs clients: no keys, no network. [CI](.github/workflows/ci.yml) runs the same checks, plus the web build, on every push.

```bash
pytest                 # about 7 seconds
ruff check . && ruff format --check .
```

**Clarity eval** (live model, needs keys): labelled requests through the real "Request clear?" check. Latest run (14 Dec, gemini-3.6-flash alone, no fallback model): [27/28 correct](docs/EVAL_CLARITY.md) on labelled cases, with four borderline ones shown but not scored. All 20 standard requests were right, with the question asked for each ambiguous one. Of the eight scored hostile requests (a prompt injection, Hinglish, a script tag, C++, shouting with emoji, two roles at once, gibberish, typos), seven were right, and these also check what each request was read as. The miss: "dta analist, bangalor" was judged clear and read literally, as "Dta Analist" in "Bangalor", instead of being corrected or questioned.

```bash
python evals/clarity_eval.py
```

**Check a brief yourself** (no keys, no calls): recompute a saved brief from the evidence it carries. It checks that the pay median and middle 50% recompute from the listed salaries, that counts, employers, recency and the outlook recompute, and that every number in the prose is in a cited fact. CI runs it on both samples, and a test tampers with each figure to prove it is caught.

```bash
python -m scout.verify samples/*/*.json
```

</td>
</tr>
</table>

---

## 🧭 The graph

Every decision about where to go next is a named conditional edge in [`routing.py`](src/scout/routing.py), never an `if` hidden inside a node. The edges below match `graph.get_graph().draw_mermaid()`; dashed edges are routing decisions.

```mermaid
graph TD
    S([start]) --> LP[Load preferences<br>load_preferences]
    LP --> IN[Read request<br>intake]
    IN --> AC{{Request clear?<br>assess_clarity}}
    AC -. unclear .-> CL[/Ask you<br>clarify/]
    AC -. clear .-> PS[Plan search<br>plan_search]
    AC -. nothing to research .-> E([end])
    CL --> IN
    PS -. review on .-> RP[/You check plan<br>review_plan/]
    PS -. review off .-> FP[Fetch postings<br>fetch_postings]
    PS -. unsupported country .-> E
    RP -.-> FP
    RP -. unsupported country .-> E
    FP --> CP{{Enough postings?<br>clean_postings}}
    CP -. too few, retries left .-> BS[Broaden search<br>broaden_search]
    CP -. Send, one per batch .-> AB[Read skills, in batches<br>analyse_batch]
    CP -. no postings .-> AG[Compute figures<br>aggregate]
    CP -. jobs API down .-> E
    BS --> FP
    AB --> MM[Measure market<br>measure_market]
    MM --> AG
    AG --> WB[Write brief<br>write_brief]
    WB --> SP[Save preferences<br>save_preferences]
    SP --> E

    classDef pause fill:#eba52b,stroke:#1e1e1e,stroke-width:2px,color:#1e1e1e
    classDef llm fill:#a99bff,stroke:#1e1e1e,stroke-width:2px,color:#1e1e1e
    classDef api fill:#ee6a55,stroke:#1e1e1e,stroke-width:2px,color:#1e1e1e
    classDef py fill:#fffaf3,stroke:#1e1e1e,stroke-width:2px,color:#1e1e1e
    classDef ends fill:#1e1e1e,stroke:#1e1e1e,color:#fffaf3
    class CL,RP pause
    class IN,AC,PS,BS,AB,WB llm
    class FP,MM api
    class LP,CP,AG,SP py
    class S,E ends
```

<p align="center">🟧 <b>pauses for you</b> &nbsp;&nbsp; 🟪 <b>asks the model</b> (structured output) &nbsp;&nbsp; 🟥 <b>calls the jobs API</b> &nbsp;&nbsp; ⬜ <b>plain Python</b></p>

| | Node | Job |
|---|---|---|
| ⬜ | `load_preferences` | Reads saved preferences (currency, pay period) for this user from the long-term `Store`. |
| 🟪 | `intake` | Turns free text plus any answers so far into a typed `HiringRequest`. |
| 🟪 | `assess_clarity` | Is the request clear? If not, writes 1–3 targeted questions and what it would assume. |
| 🟧 | `clarify` | **Pause 1.** `interrupt()` with the questions; resumes with `Command(resume=answers)`. |
| 🟪 | `plan_search` | Title variants, location, country, date range, target count, relevance keywords. |
| 🟧 | `review_plan` | **Pause 2.** Approve, edit fields, or describe a change in words (applied by the model). |
| 🟥 | `fetch_postings` | The model is bound to the `search_jobs` tool and chooses its calls (which titles, how many results). Arguments are validated, then run, and every call is logged. Country, location and date range always come from the approved plan, so the model can't search somewhere you didn't approve. |
| ⬜ | `clean_postings` | Removes duplicates (by id, then by title + company + location) and filters for relevance. If no search returned any data after the last retry, the jobs API was down: the run stops with that message instead of writing a brief about a market nobody measured. |
| 🟪 | `broaden_search` | Wider titles, a wider area, then a longer window, never narrower. At most 2 retries. |
| 🟪 | `analyse_batch` | Runs in parallel through `Send`, one per 50 postings: extracts skills per posting. |
| 🟥 | `measure_market` | Uses the jobs API's own counts: market volume, recency, and each skill across full ad texts. |
| ⬜ | `aggregate` | Every statistic, plus a numbered list of facts with their posting counts. |
| 🟪 | `write_brief` | Structured output checked against the facts. Retries with the problems fed back, then falls back to text built from the facts. |
| ⬜ | `save_preferences` | Remembers preferences for the next run. |

**Why this shape.** Each node does one job. The two decisions the brief asks for are `after_clarity` ("Request clear?") and `after_clean` ("Enough postings?"). The counters they use (`clarification_rounds`, `fetch_attempts`) live in state, so the limits are visible and tested.

### The state, field by field

`ScoutState` ([`state.py`](src/scout/state.py)) is a `TypedDict`. Fields marked *add* or *merge* have reducers, so parallel batches and repeated nodes append to them instead of overwriting.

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
| `first_relevant_ids` | `clean_postings` (attempt 1) | The relevant postings of the search as requested, frozen before any broadening, so a broadened brief still reports that market first (fact F0). |
| `duplicates_removed` | `clean_postings` | Reposts dropped. |
| `left_out` | `clean_postings` | Every dropped title, by reason: a different job, or a level far from the one asked for. The run notes turn it into one line that adds up to what was fetched. |
| `skills` *(merge)* | `analyse_batch` | Posting id → skills; the fan-in from parallel batches. |
| `market_counts` | `measure_market` | Jobs-API counts across full ad texts. |
| `stats` | `aggregate` | `MarketStats`: every number in the brief. |
| `facts` | `aggregate` | Numbered facts (F1, F2, …) the writer may cite. |
| `brief` | `write_brief` | The final `MarketBrief`. |
| `assumptions`, `errors` *(add)* | any node | Run notes. Failures are recorded here and never raised. |

---

## 🙋 Human in the loop

```mermaid
sequenceDiagram
    autonumber
    actor You
    participant UI as Web UI
    participant API as FastAPI (worker thread)
    participant G as LangGraph + SqliteSaver
    You->>UI: "Engineer, Texas"
    UI->>API: POST /api/runs
    API->>G: invoke(thread_id)
    G-->>API: interrupt(questions)  ⏸ checkpoint saved
    API-->>UI: SSE "paused" with the questions
    You->>UI: "Software", "Austin"
    UI->>API: POST /api/runs/{id}/resume
    API->>G: Command(resume=answers), same thread_id
    G-->>API: plan_search → interrupt(plan)  ⏸
    API-->>UI: SSE "paused" with the plan
    You->>UI: Approve
    UI->>API: resume("approve")
    G-->>API: fetch → analyse → brief
    API-->>UI: SSE "done" with the brief
```

- **The pause node has no side effects.** On resume, LangGraph re-runs the interrupted node from the top. So the questions are generated in `assess_clarity`, and `clarify` only pauses and records the answers.
- **A vague answer gets one more round.** After `clarify`, the graph goes back through `intake` and `assess_clarity`. If the answer was vague ("whatever", or a blank), the agent asks again. After `MAX_CLARIFY_ROUNDS` it proceeds on its stated assumptions and says so in the run notes. If there is still no role or no place, it stops rather than inventing one.
- **The plan pause accepts three kinds of answer:** approve (Enter, "ok", "yes"), structured edits (a JSON object of fields, validated by Pydantic), or free text applied by the model. A bad edit keeps the old plan and records why.
- **A run doesn't depend on the browser.** Each run is driven by a server worker that writes its events to a log; the page only follows that log over SSE. Reload the page, close the tab or lose the connection, and the run carries on: the page reattaches and replays the steps it missed. Paused threads live in SQLite, so a server restart doesn't lose them, as long as the disk survives it: on the free Render app the disk is wiped on each deploy, which forgets saved runs and preferences.

---

## 🔢 Where the numbers come from

> **The rule: the model never produces a number.**
> `aggregate` computes every statistic in Python and writes it as a numbered fact. `write_brief` must cite fact ids, and `check_draft` rejects any number in the prose that isn't in a cited fact (counts of 10 or less are allowed). A rejected draft is retried once with the problems listed; if it fails again, each part falls back to text built directly from the facts. The "Advertise as" title must be the requested role or a title seen in the postings, and its reason is that title's own count ("Used by 25 of the 40 relevant postings").

- 📈 **Demand.** `measure_market` asks the jobs API how many postings carry the requested title, in total and for the last 7 and 14 days. The fetched postings are a sample (up to 300 are analysed). The brief says which figure is the market and which is the sample.
- 💰 **Pay.** Adzuna's own estimates (`salary_is_predicted`) are **excluded**: only pay the employer published counts. The pay figure is the midpoint of each posting's range. The period is detected with currency-aware limits; hourly pay is multiplied by 2,080 and monthly by 12, and each conversion is recorded. **Indian pay is never converted:** Adzuna India already gives every figure per year (an ad its page shows as "12000 per month" arrives as 144,000), so a yearly figure below INR 36,000 is an entry error and is excluded, not inflated. A range whose minimum and maximum fall in different periods is excluded, not averaged. Values outside a quarter to four times the median are dropped as implausible. The brief reports the median and the middle 50% (P25–P75), in one currency and one period, with the n behind them. **A pay band needs at least 3 published salaries**; below that, the brief gives no band and says why.
- 🛠️ **Skills.** Adzuna returns only the first 500 characters of each ad, which badly undercounts skills. So 12 candidate skills are chosen: half are the skills seen most often in the snippets, the rest are proposed by the model. The jobs API counts each one as an exact phrase across the **full** ad text of every posting with the requested title. That gives a lower bound (Adzuna's AND mode counts more; exact phrase is the conservative choice). Each skill is counted once per posting, and spelling variants are merged (Postgres = PostgreSQL). If fewer than 10 postings carry the exact title, the count falls back to the snippets and the brief says so.
- 🏢 **Employers and titles** are counted on normalised names ("Acme Ltd" = "ACME").

### Confidence tags

| Tag | Rule | Why |
|---|---|---|
| ▮▮▮ **High** | 30 or more supporting postings, consistent signal | About 30 is where a median and its quartiles stop jumping when a few postings change. |
| ▮▮▯ **Medium** | 10–29 postings, or a mixed signal | There's a pattern, but a handful of postings could move it. Share it with a caveat. |
| ▮▯▯ **Low** | fewer than 10 | Directional only. |

"Mixed" lowers the tag by one level. For pay, mixed means a middle 50% wider than 75% of the median. Pay insights count only postings with published pay, never all postings. An insight that cites several facts takes the weakest tag and the smallest posting count among them.

### Hiring outlook

A transparent points rubric in `analysis.outlook`, with the scored factors printed in the brief:

| Signal | Points |
|---|---|
| About 150 or more postings per 30 days | +2 |
| About 40 or more postings per 30 days | +1 |
| 10 or more distinct employers, and at least half as many employers as postings | +1 |
| 40% or more posted in the last 7 days (scored only for searches of 30 days or more: in a shorter window the share is high by construction) | +1 |

**0–1 = 🟪 Favourable &nbsp; 2–3 = 🟧 Competitive &nbsp; 4 = 🟥 Hard to fill.** A role with fewer than 10 postings even after broadening is **Hard to fill** (niche).

Beside the label the brief prints two plain readings, so the label is never read as more than the data supports: **Employer demand** (High / Moderate / Low, from postings per 30 days on the same thresholds) and **Evidence** (Strong at 30+ relevant postings, Moderate at 10+, otherwise Limited; never Strong after broadening, since a wider search is not the market asked about). A niche "Hard to fill" from 4 postings therefore reads "Employer demand: Low. Evidence: Limited".

Adzuna has **no candidate data**, so this is a demand-side proxy. Its confidence is never above Medium, and the brief says so.

---

## 🛡️ Robustness

Every row is covered by an offline test. The agent was also run live on inputs chosen to break it; what that found, and what was fixed, is in [docs/REHEARSAL.md](docs/REHEARSAL.md).

| Situation | What happens | Test |
|---|---|---|
| More than 200 postings | Batches of 50 through `Send`, run in parallel and merged by a reducer | `test_more_than_200_postings_are_analysed_in_parallel_batches` |
| Niche role or small place | Broadens at most twice, then continues with Low tags and says so | `test_too_few_postings_broadens_at_most_twice` |
| Vague request | Pauses with 1–3 questions | `test_ambiguous_request_pauses_then_resumes_on_same_thread` |
| Vague answer | Asks once more, then proceeds on stated assumptions | `test_vague_answers_stop_after_max_rounds_and_proceed_on_assumptions` |
| A seniority asked for ("Senior Data Analyst") | Titles that state a level two or more steps away are dropped (a senior search drops Junior and Intern, keeps Lead); titles with no level stay, except for an intern search, which keeps only titles that say intern ("SDE 2" came back for "SDE Intern"); the count is in the run notes | `test_a_seniority_asked_for_drops_titles_far_from_it_and_says_so` |
| Remote, hybrid or on-site asked for | The jobs API can't filter on it, so the brief **measures** it instead: how many full ads mention remote and hybrid, worded as mentions, and the run notes always say the search wasn't filtered, even when there were too few ads to measure | `test_a_work_arrangement_asked_for_is_measured_not_pretended`, `test_a_work_arrangement_asked_is_noted_even_when_too_few_ads_to_measure` |
| Hourly, monthly or mixed pay; no pay at all | Normalised and recorded; no band when there is too little data | `test_hourly_pay_is_annualised_and_recorded`, `test_inr_pay_is_always_yearly_as_the_jobs_api_gives_it`, `test_inr_yearly_pay_below_any_real_wage_is_excluded_not_inflated`, `test_min_and_max_in_different_periods_are_excluded_not_averaged`, `test_facts_with_no_postings_say_so_and_never_invent_pay` |
| Jobs API 429, 5xx or timeouts | Exponential backoff; partial results kept (a search cut off after page 1 still counts what arrived); errors in the run notes. If no search returns any data, the run stops with a clear message rather than a brief | `test_retries_rate_limit_then_succeeds`, `test_keeps_partial_results_when_a_later_page_keeps_failing`, `test_a_later_page_timeout_keeps_the_postings_that_arrived`, `test_jobs_api_outage_ends_gracefully` |
| Malformed or invented model output | Retries with the error, then the next model (every model on every key), then a fallback built from the facts | `test_invented_numbers_are_rejected_then_replaced_from_facts`, `test_chain_tries_every_model_on_every_key_in_order`, `test_llm_outage_during_analysis_still_yields_a_brief` |
| Unsupported country | Stops before searching, with a clear message | `test_unsupported_country_stops_before_searching` |
| The model makes no tool calls | Runs the plan's searches directly and notes it | `test_model_making_no_tool_calls_is_noted_in_run_notes` |
| Tool arguments the model made up | Validated and clamped before they reach the API | `test_tool_args_from_the_model_are_validated` |
| Page reloaded or closed mid-run | The run carries on in a server worker; the page reattaches and replays the steps it missed. The run's slot is always freed | `test_a_run_outlives_its_viewer_and_a_reload_can_reattach` |
| Server restarted mid-run | The page keeps reconnecting for about a minute, then continues the run from its last checkpoint | `test_reattaching_to_a_run_this_process_never_saw` |
| Double-click, or two answers to one pause | Only one start goes out; a second driver of the same run is refused | `test_guards` |
| A crowd on the public demo | At most 2 runs at once and 30 new runs a day; over the cap, a clear message points to the example briefs, and paused runs can still finish | `test_new_runs_stop_at_the_daily_cap_but_paused_runs_can_still_finish` |

**Gemini's free tier** allows only a few requests per model per day. The model layer ([`llm.py`](src/scout/llm.py)) throttles requests and tries every model on every key in order (`GOOGLE_API_KEY` may hold several comma-separated keys from different projects). It also skips a model and key pair once its daily quota is gone.

---

## ⚙️ Configuration

All settings are read from `.env`; see [`.env.example`](.env.example).

| Variable | Default | Purpose |
|---|---|---|
| `GOOGLE_API_KEY` | | One key, or several comma-separated keys from different projects. |
| `LLM_PROVIDER` / `LLM_MODEL` | `google_genai` / `gemini-3.6-flash` | Loaded through LangChain's `init_chat_model`; the provider is set in configuration, not in code. |
| `LLM_FALLBACK_MODEL` | | Comma-separated list, tried in order. |
| `ADZUNA_APP_ID` / `ADZUNA_APP_KEY` | | Jobs API credentials. |
| `MAX_CLARIFY_ROUNDS`, `MAX_FETCH_RETRIES`, `MIN_RELEVANT_POSTINGS` | 2, 2, 30 | The limits behind the two routing decisions. |
| `MAX_RUNS_PER_DAY` | 30 | New runs a day on the web server (0 = no limit), kept in SQLite so a sleeping host doesn't reset it. Protects the free model quota; the example briefs stay open. |
| `LLM_CACHE` | false | Development only: reuses answers to identical prompts. |

---

## ⚠️ Known limitations

- **No supply-side data.** The jobs API lists jobs, not candidates, so "Hard to fill" means high demand, not proven scarcity.
- **Skill counts are a lower bound.** Exact-phrase matching misses wording variants ("Postgres" in an ad is counted under "PostgreSQL" only if the ad says PostgreSQL). Only the 12 candidates are counted: a skill that is rare in the snippets and not proposed by the model is never measured.
- **Pay disclosure is low in some markets.** In India only about 1 in 10 postings publishes pay, so Bangalore bands rest on a handful of postings and carry Low or Medium tags.
- **The relevance filter is keyword-based.** It can keep an odd title or drop a relevant one with unusual wording. The run notes list every title it dropped and why, so you can judge.
- **Pay periods are inferred.** Adzuna has no period field. Indian figures are always yearly (checked against Adzuna's own pages); elsewhere the period comes from currency thresholds, which a rare odd figure can fool, and outliers are then dropped.
- **Remote work is measured, not filtered.** Adzuna can't filter on it, so a remote request gets a count of ads that mention remote or hybrid work, not a remote-only search.
- **No pay for Singapore.** Adzuna's Singapore salary figures (mostly 960 to 3,120, even for software engineers) match no pay period, while every other country checked returns mostly annual pay. The brief reports no band there and says why, rather than guess a conversion.
- **No currency conversion.** Pay is reported in the currency of the country searched. If you ask for another currency, the brief says it would need an exchange rate the data does not include.
- **Adzuna coverage.** Only Adzuna's supported countries work; any other (e.g. "Tokyo") stops with a clear message instead of searching a different country. Postings that one employer reposts through several agencies can survive deduplication.
- **Free-tier speed.** When a key's daily quota is exhausted, failover adds seconds per call. A full run takes about 1–3 minutes. When Gemini itself is overloaded (503/504 on every model, seen on 13 Dec), a run can take several minutes; it slows down but still finishes. An overloaded call waits 20 seconds and runs the chain once more, and if skills still could not be read, the brief says the skill list may be incomplete and tags those skills Medium, not High.

---

## 🗂️ Project layout

```
src/scout/
  graph.py            the StateGraph: nodes, edges, checkpointer, store
  state.py            ScoutState and its reducers
  routing.py          every conditional edge, including the Send fan-out
  nodes/              intake & clarify, search & review, analysis & brief, preferences
  tools/adzuna.py     the jobs API client: retries, timeouts, paging, on-disk cache
  tools/search_jobs.py  the @tool the model calls
  cleaning.py         duplicate removal and the relevance filter
  analysis.py         deterministic statistics, confidence, outlook, number checks
  markets.py          countries the jobs API covers, and their currencies
  prompts.py          every prompt, in one place
  schemas.py          Pydantic models for state, model output and the brief
  llm.py              model chain, retries, throttling, dev cache
  render.py           brief -> Markdown
  cli.py              terminal interface
  server.py           FastAPI: run workers, SSE, resume, reattach, serves the UI and the example briefs
  verify.py           recompute a saved brief from its own evidence
web/                  React + TypeScript + Tailwind UI, three.js graph view
tests/                pytest suite with fake model and jobs clients
evals/                live eval of the clarity check (results in docs/EVAL_CLARITY.md)
samples/              two real runs: clear and ambiguous
docs/                 write-up, decision log, rehearsal and eval results, README images
```

**Read more:** the one-page [write-up](docs/WRITEUP.md) (architecture, human in the loop, failure modes, what's next) and the [decision log](docs/DECISIONS.md), which records every design choice with its reason and what was rejected.

<div align="center">
<br>
<img src="web/public/favicon.svg" width="44" alt="">
<br>
<sub><b>RoleRadar</b>: every number traced to a real posting.</sub>
</div>
