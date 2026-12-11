// Where each node sits in the instrument (shared by the 3D and 2D views), and what to call it.
// Row 0 is the request-and-search half; row 2 is the analysis half, read right to left.
export const POSITIONS: Record<string, [number, number]> = {
  __start__: [-1, 0],
  load_preferences: [0, 0],
  intake: [1, 0],
  assess_clarity: [2, 0],
  clarify: [1.5, -1.3],
  plan_search: [3, 0],
  review_plan: [4, 0],
  fetch_postings: [5, 0],
  broaden_search: [5.5, -1.3],
  clean_postings: [6, 0],
  analyse_batch: [6, 2],
  measure_market: [5, 2],
  aggregate: [4, 2],
  write_brief: [3, 2],
  save_preferences: [2, 2],
  __end__: [1, 2],
}

export const LABELS: Record<string, string> = {
  __start__: 'Start',
  load_preferences: 'Load preferences',
  intake: 'Read request',
  assess_clarity: 'Request clear?',
  clarify: 'Ask you',
  plan_search: 'Plan search',
  review_plan: 'You check plan',
  fetch_postings: 'Fetch postings',
  broaden_search: 'Broaden search',
  clean_postings: 'Enough postings?',
  analyse_batch: 'Read skills (batches)',
  measure_market: 'Measure market',
  aggregate: 'Compute figures',
  write_brief: 'Write brief',
  save_preferences: 'Save preferences',
  __end__: 'Brief ready',
}

// The pauses where the agent waits for a person.
export const HUMAN_NODES = new Set(['clarify', 'review_plan'])

/** Edges worth drawing: both ends placed. Early exits to the end (unsupported country, nothing to
 *  research) are routing outcomes, listed in the legend rather than drawn across the whole picture. */
export function drawable(edges: { source: string; target: string; conditional: boolean }[]) {
  return edges.filter(
    (e) => POSITIONS[e.source] && POSITIONS[e.target] && !(e.target === '__end__' && e.source !== 'save_preferences'),
  )
}
