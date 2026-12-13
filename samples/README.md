# Sample runs

Two real runs from 2026-12-13, made with the CLI using live Gemini and Adzuna calls (the LLM cache was off). Each folder holds the brief as JSON and Markdown, plus `transcript.txt`, the console output of the run, including any questions asked and the answers given.

| Folder | Request | What it shows |
|---|---|---|
| [`clear-data-analyst-bangalore/`](clear-data-analyst-bangalore/) | `scout "Data Analyst, Bangalore" --yes` | A clear request goes straight through without a clarifying pause. **Competitive**: about 63 postings a month, from 51 employers in the 57 analysed. Only 5 postings publish pay, so the INR band carries a **Low** tag. Shows the newer fields: Employer demand and Evidence beside the outlook, and an "Advertise as" reason built from the title's own count. |
| [`ambiguous-engineer-texas/`](ambiguous-engineer-texas/) | `scout "Engineer, Texas" --yes`, answering *Software engineer* and *Austin* | An ambiguous request pauses with two targeted questions (which discipline, which metro) and resumes with the answers. **Competitive**: 402 postings titled Software Engineer in 30 days from 88 employers in the sample; Python is in 155 of them, and pay comes from 34 published salaries. |

`--yes` approves the search plan automatically, so these runs show only the clarifying pause. The plan-review pause is shown in the web UI and covered by `tests/test_brief.py` and `tests/test_cli.py`.

**Questions asked in the ambiguous run** (also in the brief's run notes):

1. *Which type of engineer are you looking for (e.g., Software, Civil, Mechanical)?*: **Software engineer**
2. *Which city in Texas are you targeting (e.g., Austin, Houston, Dallas)?*: **Austin**

**About the transcripts:** lines like `HiringRequest failed on gemini-3.6-flash (key 1): quota exhausted` are the free-tier failover at work. On 13 Dec most keys had used up their daily quota and Gemini was overloaded (503) for hours, so calls moved on to the next model or key, and a pass where every model was overloaded waited 20 seconds and ran again. That is why the Texas run took about 11 minutes instead of about 2. One call in it (the first reading of "Engineer, Texas") still failed on both passes and fell back to a plain 'role, location' parse, which the brief's run notes record. That parse still gave role 'Engineer' and location 'Texas', so the clarity check asked the same questions; the rest of the run used the model. Adzuna responses were served from the 24-hour on-disk cache where the same query had already run that day.

**About the links:** Adzuna adds tracking parameters to posting links, and one of them carries the API app ID. These samples were generated just before the parser started removing them, so the same `clean_url` function was applied to the saved files afterwards. Every new run strips them at parse time.
