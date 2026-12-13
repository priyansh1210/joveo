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
| 6 | `Registered Nurse, Sydney` + plan edit "only the last 7 days, and add the title RN" | Brief, Competitive, 52 relevant | 731 s | The free-text edit became exactly two plan changes (window 30 → 7 days, title RN added), logged in the run notes. Run at the worst of the overload, before the retry pass existed: 5 steps fell back (plain clarity check, minimal plan, direct search, one skill batch, template text), all listed in the brief, and it still finished. |
| 7 | `Product Manager, Bangalore` | Brief, Competitive, 131 relevant, 0 errors | 119 s | None. Only 6 salaries usable, so the INR band is Low confidence and the summary says pay transparency is low. |
| 8 | `asdf qwerty` + empty answers | Stopped, no brief | 41 s | None. Asked for a role and a city twice, then stopped: "no role or location after 2 clarification rounds; nothing to research". |
| 9 | `Truck driver, Ohio, paid hourly in USD` | Brief, Competitive, 107 relevant, 0 errors | 133 s | None. Pay shown per hour as asked (median USD 34.00, from 61 salaries); "Advertise as" picked the most common observed title, "CDL A Driver" (40 of 107). |
| 10 | `Remote marketing manager, London` | Brief, Competitive, 129 relevant, 0 errors | 95 s | None, but worth knowing: pay came out **per hour**, because run 9 under the same user saved "hourly" as a preference (the long-term Store working as designed). The brief says so: "Pay is shown hourly, your saved preference from an earlier run." |
| 2b | `Software Engineer, Tokyo` (re-check of 2) | Stopped, no brief | 28 s | Fixed: "No jobs data for 'Tokyo'", with the list of covered countries, instead of a Singapore brief. |
| 5b | `Datenanalyst, München` (re-check of 5) | Brief, 6 relevant in München, widened to Germany | 116 s | Fixed: the brief opens with fact F0 (München as asked: 'Data Analyst' 26 listed, 6 unique relevant) before the national figures. Test-harness note: Git Bash passed "München" to Python as "M�nchen"; the model still read it as München, so only the quoted raw request shows the broken character. Typed in the web UI or PowerShell, it arrives intact. |

Cases 7–10 and the re-checks ran after the daily quota reset, with the 20-second overload retry in place: about 2 minutes each, with no recovered errors.
