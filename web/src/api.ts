// Types mirror the Pydantic models in src/scout/schemas.py; the stream mirrors src/scout/server.py.

export type Confidence = 'High' | 'Medium' | 'Low'
export type Outlook = 'Favourable' | 'Competitive' | 'Hard to fill'
export interface Count { name: string; count: number; share: number }
export interface Fact { id: string; text: string; postings: number; confidence: Confidence; evidence: string[] }
export interface Insight { statement: string; confidence: Confidence; postings: number; fact_ids: string[] }
export interface SearchCall {
  attempt: number; what: string; where: string; country: string; max_days_old: number
  requested: number; fetched: number; total_available: number | null; error: string | null
}
export interface Source {
  id: string; title: string; company: string | null; location: string | null
  posted: string | null; pay: string | null; url: string | null
}
export interface Brief {
  role: string; location: string; generated_on: string; summary: string
  insights: Insight[]
  recommendations: { job_title: string; title_reason: string; salary_band: string | null; top_skills: string[] }
  outlook: {
    label: Outlook; reason: string; confidence: Confidence; factors: string[]
    demand?: 'High' | 'Moderate' | 'Low'; evidence?: 'Strong' | 'Moderate' | 'Limited' // absent in older briefs
  }
  facts: Fact[]
  stats: {
    market_postings: number; relevant: number; analysed: number; window_days: number
    recency: Record<string, number>; share_last_7_days: number; distinct_employers: number
    top_employers: Count[]; top_titles: Count[]; skills: Count[]; skills_basis: string
    salary: {
      currency: string; period: string; disclosed: number; share_disclosed: number; n: number
      median: number | null; p25: number | null; p75: number | null; predicted_excluded: number
      points?: { posting_id: string; read_as: string; value: number }[]  // absent in briefs saved before it existed
    }
  }
  run_notes: {
    questions_and_answers: { round: number; question: string; answer: string }[]
    fetch_attempts: number; searches: SearchCall[]; postings_fetched: number; duplicates_removed: number
    postings_relevant: number; postings_analysed: number; assumptions: string[]; errors: string[]
  }
  sources: Source[]
}

export interface Plan {
  title_variants: string[]; location: string; country_code: string; max_days_old: number
  target_postings: number; relevance_keywords: string[]; exclude_keywords: string[]; rationale: string
}
export type Pause =
  | { type: 'clarification'; round: number; max_rounds: number; questions: string[]; ambiguities: string[]; assumptions_if_unanswered: string[] }
  | { type: 'plan_review'; plan: Plan; editable: string[] }

export type RunEvent =
  | { type: 'run'; thread_id: string }
  | { type: 'task'; id: string; node: string; status: 'start' | 'end' | 'error'; t: number; summary?: string; batch?: string }
  | { type: 'paused'; thread_id: string; pause: Pause }
  | { type: 'done'; thread_id: string; brief: Brief; markdown: string }
  | { type: 'stopped'; thread_id: string; errors: string[] }
  | { type: 'interrupted'; thread_id: string; next: string[] }
  | { type: 'error'; message: string }

export interface GraphShape { nodes: string[]; edges: { source: string; target: string; conditional: boolean }[] }

/** Anonymous, per-browser id: the server keeps this browser's saved preferences under it. */
function userId(): string {
  let id = localStorage.getItem('scout-user')
  if (!id) {
    id = crypto.randomUUID()
    localStorage.setItem('scout-user', id)
  }
  return id
}

/** The server answered with an error status (as opposed to the network failing). */
export class HttpError extends Error {
  readonly status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

/** POST `body` (or GET when there is none), then read the Server-Sent Events off the response as they arrive. */
export async function streamRun(path: string, body: unknown, onEvent: (e: RunEvent) => void): Promise<void> {
  const res = await fetch(path, body === undefined ? { headers: { 'X-User-Id': userId() } } : {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-User-Id': userId() },
    body: JSON.stringify(body),
  })
  if (!res.ok || !res.body) {
    const detail = await res.json().then((j) => j.detail, () => res.statusText)
    throw new HttpError(typeof detail === 'string' ? detail : `Request failed (${res.status})`, res.status)
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += value
    const frames = buffer.split('\n\n')
    buffer = frames.pop() ?? ''
    for (const frame of frames) if (frame.startsWith('data: ')) onEvent(JSON.parse(frame.slice(6)))
  }
}

export async function fetchGraph(): Promise<GraphShape> {
  const res = await fetch('/api/graph')
  if (!res.ok) throw new Error('Could not load the agent graph')
  return res.json()
}

/** A saved sample run, opened as a finished brief: no model or jobs-API call. */
export interface ExampleInfo { id: string; role: string; location: string; questions: number }

export async function fetchExamples(): Promise<ExampleInfo[]> {
  const res = await fetch('/api/examples')
  return res.ok ? res.json() : []
}

export async function fetchExample(id: string): Promise<{ brief: Brief; markdown: string }> {
  const res = await fetch(`/api/examples/${encodeURIComponent(id)}`)
  if (!res.ok) throw new Error('Could not load the example')
  return res.json()
}
