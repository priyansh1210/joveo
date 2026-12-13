# Sample runs

Two real runs (the clear one from 2026-12-13, the ambiguous one from 2026-12-12), made with the CLI using live Gemini and Adzuna calls (the LLM cache was off). Each folder holds the brief as JSON and Markdown, plus `transcript.txt`, the console output of the run, including any questions asked and the answers given.

| Folder | Request | What it shows |
|---|---|---|
| [`clear-data-analyst-bangalore/`](clear-data-analyst-bangalore/) | `scout "Data Analyst, Bangalore" --yes` | A clear request goes straight through without a clarifying pause. **Competitive**: about 63 postings a month, from 51 employers in the 57 analysed. Only 5 postings publish pay, so the INR band carries a **Low** tag. Shows the newer fields: Employer demand and Evidence beside the outlook, and an "Advertise as" reason built from the title's own count. |
| [`ambiguous-engineer-texas/`](ambiguous-engineer-texas/) | `scout "Engineer, Texas" --yes`, answering *Software engineer* and *Austin* | An ambiguous request pauses with two targeted questions (which discipline, which metro) and resumes with the answers. **Hard to fill**: 394 postings titled Software Engineer in 30 days; Python is in 149 of them. |

`--yes` approves the search plan automatically, so these runs show only the clarifying pause. The plan-review pause is shown in the web UI and covered by `tests/test_brief.py` and `tests/test_cli.py`.

**Questions asked in the ambiguous run** (also in the brief's run notes):

1. *Which engineering discipline are you targeting? (e.g., Software, Civil, Mechanical, Electrical)*: **Software engineer**
2. *Which city or region in Texas are you focusing on? (e.g., Austin, Houston, Dallas)*: **Austin**

**About the transcripts:** lines like `HiringRequest failed on gemini-3.6-flash (key 1): quota exhausted` are the free-tier failover at work. Three of the four keys had used up their daily quota, so calls moved on to the next model or key. That is why the Texas run took 7 minutes instead of about 2. Adzuna responses were served from the 24-hour on-disk cache where the same query had already run that day.

**About the links:** Adzuna adds tracking parameters to posting links, and one of them carries the API app ID. These samples were generated just before the parser started removing them, so the same `clean_url` function was applied to the saved files afterwards. Every new run strips them at parse time.
