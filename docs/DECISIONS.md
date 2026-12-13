# Design decisions

Each entry gives the decision, the reason, and what was rejected. They're grouped by part of the system.

## Graph and state

**Every routing decision is a conditional edge in `routing.py`.** Nodes return state updates only; they never pick the next node. This keeps the flow readable from one file and testable without running nodes. *Rejected:* `Command(goto=...)` returned from nodes. It works, but it hides the flow inside the node bodies.

**Questions are generated in `assess_clarity`; `clarify` only pauses.** On resume, LangGraph re-runs the interrupted node from the top. If `clarify` called the LLM, the questions could come out different on resume, and the answers would no longer match them. With no side effects before `interrupt()`, re-running the node is harmless.

**After answers arrive, the graph goes back through `intake`.** The answers are merged into the request, and the clarity check runs again on the updated request. A vague answer ("idk") therefore gets one more round for free. After `MAX_CLARIFY_ROUNDS` (2), the agent proceeds on the assumptions it stated, and records them in the run notes. If there is still no role or no place, it stops: a brief for a guessed role would be worse than no brief.

**Counters live in state** (`clarification_rounds`, `fetch_attempts`). The limits are then visible in the checkpoint and tested at their boundaries. "At most 2 retries" means `fetch_attempts` ≤ 3.

**Run options go in the runtime context, not in state** (`ScoutContext.review_plan`, `user_id`, and the clients). They describe how a run is executed, not what it found. Keeping the clients out of state also keeps the checkpoints serialisable.

**Reducers only where a field has several writers.** `qa_log`, `search_log`, `assumptions` and `errors` append; `postings` merges by id; `skills` merges the parallel `Send` results. Every other field has a single writer, so it can simply be overwritten.

**Checkpoint deserialisation uses an explicit allowlist** (`graph.SERDE`). Every Pydantic model in `scout.schemas` is registered automatically. A test fails if a model is added without being allowed, because an unregistered model would come back from a checkpoint as a plain dict.

## Data and numbers

**The LLM never produces a number.** `aggregate` computes every statistic in Python and writes numbered facts. The writer cites fact ids, and `check_draft` rejects any number in the prose that isn't in a cited fact. A failed draft is retried with the problems fed back, then replaced part by part with text built from the facts. *Rejected:* asking the model to "be accurate". Models round numbers and invent precision.

**Skills are counted across the full ad text, using the jobs API's own counts.** Adzuna returns only the first 500 characters of an ad, and most skill lists come after that. A live check found "SQL" in the full text of 32 of the 63 ads titled Data Analyst, while snippet-only runs gave weak, noisy skill rankings. So 12 candidate skills are chosen (half reserved for the skills seen most in the snippets, so model guesses can't crowd them out; the rest proposed by the LLM), and the API counts each one as an exact phrase among postings with the requested title. *Exact phrase, not AND mode:* the two modes disagree, and Adzuna doesn't document why ("data quality": 18 by phrase, 49 by AND). The phrase count is the defensible lower bound.

**Market volume and recency come from the API's title counts, not the fetched sample.** Fetching stops near the target number of postings, so counting the fetched postings would understate a large market. The brief keeps the market figure and the sample figure separate.

**Adzuna's predicted salaries are excluded.** `salary_is_predicted = 1` is Adzuna's own model, not pay an employer published. Counting it would inflate the disclosure share and mix model output with evidence. The number excluded is reported.

**Pay periods are detected with currency-aware limits.** A range that tops out at 13.0 is hourly. In INR, 50,000 is monthly but 1,200,000 is annual, so the limits depend on the currency (`markets.PERIOD_LIMITS`). A range whose minimum and maximum fall in different periods is excluded, not averaged, because there is no safe way to read it.

**Pay outside a quarter to four times the median is dropped.** One US posting listed "USD 2,000" a year. Unfiltered, it pulled the lower quartile down. The band is wide enough to keep genuine senior or junior pay.

**A pay band needs 3 or more published salaries.** With fewer, a "middle 50%" is a single posting's number. Below 3, the brief says why there is no band.

**Confidence: High needs 30+ postings, Medium 10–29, Low under 10; a mixed signal lowers the tag by one.** About 30 is where a median and its quartiles stop moving much when a few postings change. Below 10, one employer's batch of ads can dominate. Pay insights count only postings with published pay.

**The outlook is a points rubric, and its confidence is never above Medium.** There are no candidate (supply) data, so a High-confidence "Hard to fill" would overclaim. The factors and their points are printed in the brief, so a reader can disagree with a specific step.

**Duplicates are removed by id, then by normalised title + company + location, keeping the newest copy.** Reposts get new ids. Duplicates across agencies are a known gap (see the README limitations).

**The run notes account for every posting fetched.** A widened brief could say "'Software Development Intern' 203 listed" and then "17 relevant", which reads as lost data. The jobs API matches the words anywhere in an ad, so F0 now says "keyword matches", and one run note adds up the rest: "Of N postings fetched, K were kept. Left out: X as a different job ('…' 12, …); Y as not at the level asked for; Z as reposts." It is built from titles in Python, so it needs no sources and can't invent anything.

**Indian pay is read as yearly, always.** The first rule read any INR figure under 150,000 as monthly pay. A live "SDE Intern" search showed that was wrong: Adzuna's own page shows that ad as "12000 per month", while its API returns 144,000, already yearly, so we multiplied by 12 a second time (17,28,000). Ads with 10,000-20,000 are labelled "per year" on Adzuna itself. So INR figures are never converted, and a yearly midpoint below INR 36,000 (3,000 a month) is excluded as an entry error and counted in the run notes. Other countries keep the detection: UK care roles really do arrive as 13.0 an hour. On 72 real intern postings the median is now INR 2,10,000 a year (17,500 a month).

**Seniority filters by title, and only on conflict.** Levels sit on one ladder (intern, junior, mid, senior, lead). A posting is dropped only when its title states a level two or more steps from the one asked for, so a senior search keeps Lead titles and every title that states no level (most don't). The rule is in Python, not a model call, so it is the same every run, and the count goes in the run notes. "Entry" is not a cue: in "Data Entry Operator" it names the job.

**Remote and hybrid are measured, not filtered.** Adzuna has no work-arrangement filter, and adding the word to the search would keep only ads that say it (and "not remote" says it too). So when a request names a work arrangement, the brief adds one fact from two full-text phrase counts, worded as mentions rather than confirmed arrangements, with its confidence lowered one step; the run notes say the search itself was not filtered. No arrangement asked, no extra calls.

**A saved brief can be checked without re-running it** (`scout.verify`). A brief already carries its evidence: every relevant posting with its link, every salary value with its posting id, and the numbered facts. The checker recomputes the pay median and quartiles, counts, employers, recency and the outlook with the same functions the agent used, and re-applies the number check to the prose. It found on its first run that the full-text skill facts cite Adzuna ids outside the fetched sample. That is by design (the counts cover the whole index, and the brief says so beside them), so the checker exempts exactly those facts. Limit: the jobs-API counts and the relevance judgements are not stored in a brief, so they are checked for consistency, not recomputed.

**Broadening never narrows.** If the model proposes a broadened plan that drops a title or shortens the window, the code restores the wider value. Only a wider search counts as a retry.

**Tracking parameters are stripped from posting links at parse time** (`clean_url`). Adzuna's `utm_source` carries our app ID, and links reach briefs, checkpoints and every visitor of the web UI. A key scan of the first samples caught it before any commit.

**Tool arguments from the model are validated** (`_guard_args`). The country is fixed to the plan's country, the result count is clamped, and wrong types fall back to defaults. Anything the model writes is treated as untrusted input to a paid API.

## LLM

**Gemini only, on free keys, in a chain that runs every model on every key.** Free quotas are counted per project per model per day. So `GOOGLE_API_KEY` takes several keys, and the chain is `[3.6-flash, 3.5-flash, gemma]` × keys. A pair that reports a daily quota error is skipped for an hour, then tried again, because quotas reset daily and the server runs for weeks. An overloaded model (503, or a 504 timeout) is different: that is the provider's capacity, so another key would fail the same way. It skips the model's other keys for that call and sends the model to the back of the chain for 5 minutes, without skipping it. If every model in a pass was overloaded, the chain waits 20 seconds and runs once more: in one live run, calls that gave up at once lost 3 of 4 skill batches in a single overloaded minute. In a rehearsal run, four 503/504s in a row on one model (one per key) had cost over a minute before the fallback model was tried. The provider and models are set in configuration (`init_chat_model`), so a paid provider needs no code change.

**Structured output uses JSON schema everywhere.** Every LLM output is a Pydantic model (`with_structured_output(method="json_schema")`). There is no free-text parsing.

**`max_retries=1` in the SDK.** A daily quota error is not transient, so SDK retries only delayed the failover to the next model.

## Parallelism

**Batches of 50 through `Send`, at most 300 postings analysed, and `max_concurrency=3`.** 50 postings keep each prompt well within context and use few calls. The 300 cap and the concurrency limit keep a large market within free-tier rate limits. The analysed sample is reported, so the cap is visible.

## Persistence

**A SQLite checkpointer and a SQLite store on the server; in-memory versions in tests.** A paused run survives a server restart, and preferences persist across runs, which is the stretch goal. `InMemoryStore` would forget everything when the process ends, and the CLI is a new process each time. Preferences are namespaced by user: `("preferences", user_id)`.

**Only the currency and pay period are remembered.** These are the defaults a CSM would otherwise repeat on every request. Role and place change every run, so remembering them would only cause surprises.

## Web UI and deployment

**FastAPI with hand-written SSE; React, TypeScript and Tailwind; no Streamlit.** Streamlit would make the pauses easy but the result generic. SSE needs only a few lines here, and a dependency would add nothing.

**three.js in one place: the live agent graph.** It shows the real streamed node events: the pauses glow, the retry counter appears, and one satellite orbits per batch. It is lazy-loaded, about 250 kB gzipped, and loads only when used. There is a flat SVG fallback for small screens, reduced motion, or no WebGL. The brief itself stays a plain, printable page.

**Three pages, routed by the URL hash, with no router library.** Research (request, live graph, pauses), the brief, and run notes. The brief has three tabs: Overview for the client conversation, Market data, and Evidence (facts and postings). An insight's fact link opens the Evidence tab on that fact. Run notes get their own page, because they are for the CSM, not the client. Printing gives all three tabs, but not the run notes. The last brief is kept in session storage, so a reload does not lose it.

**A run does not depend on the browser.** Each start or resume runs the graph in a worker thread that writes events to an in-memory log; the HTTP response only follows that log. A reload or a closed tab therefore loses only the viewer: the run carries on to its next pause or the end, and frees its run slot when it stops. The page keeps the run id in session storage and re-attaches (`GET /api/runs/{id}/events`), replaying the steps it missed. After a server restart the log is gone but the checkpointer is not: the run reports where it stopped, and the page continues it from the last finished step. The first version tied the run to the response; a test that cut the connection showed the lock and the run slot were never released, so two reloads locked the server.

**One type scale.** Tailwind's default sizes, each with one job, listed in `web/src/index.css`. No hand-picked pixel sizes.

**Look: warm paper, black ink, three marker colours.** Heavy condensed headlines (Bricolage Grotesque) with edges roughened by one SVG filter, Raleway for reading text, big square cards tilted a degree or two, and a few hand-drawn marks (bursts, a star, a squiggle, the radar). Each colour has one meaning: marigold is "your turn" and Competitive, lavender is done and Favourable, coral is a problem and Hard to fill. Colour fills always carry ink text, so labels stay readable. One corner rule: round means you can press it or type in it (buttons, links, inputs); square means it holds content (panels, cards, tags, bars). Dots stay round because they stand for the graph's round nodes. Pages carry no explanatory filler: headings, data and controls only.

**Nothing scrolls sideways, at any width.** The flat graph has two drawings of the same layout, rows and the same turned on its side, and the frame picks whichever comes out bigger, so a phone gets a tall graph and a wide window a wide one. The 3D camera backs off in narrow frames so no step is cut off, and 3D is offered only when the frame is at least 600 px wide, because its labels are fixed-size text. The evidence tables are rows that stack on narrow screens. Checked at 320, 360, 390, 480, 540, 640, 700, 760, 800, 1000, 1024, 1300 and 1440 px. Printing drops the grain, the filter, the tilts and the doodles. The logo is the radar drawn as a doodle; the favicon and the header use the same drawing.

**One Docker container.** Node builds the UI, and Python serves the API and the UI on `$PORT`. It runs as a non-root user with writable `.data` and `.cache` directories, and the keys come from the platform's secrets at runtime.

**Deploy: a free Render web service, kept awake by a health ping.** Hugging Face Spaces that run a server now need a paid plan, so the app runs on Render's free tier, built from the Dockerfile and redeployed on every push to `main`. The free tier sleeps after 15 minutes without visitors and takes about a minute to wake, so an uptime monitor requests `/api/health` every 10 minutes; one always-on service fits inside the free 750 hours a month. Memory: the server uses well under the free 512 MB. Keys live in Render's environment settings. The free disk is wiped on each deploy or restart, so saved runs and preferences last only until then.
