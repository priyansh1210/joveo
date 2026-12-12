import { useCallback, useState } from 'react'
import { type Brief, type Pause, type RunEvent, streamRun } from './api'

export type Phase = 'idle' | 'running' | 'paused' | 'done' | 'stopped' | 'error'
export type NodeStatus = 'idle' | 'active' | 'done' | 'waiting' | 'error'
// t is seconds since the stream opened; started keeps the start time so the log can show each step's own duration.
export interface Step { id: string; node: string; status: 'start' | 'end' | 'error'; t: number; started?: number; summary?: string; batch?: string }

export interface RunState {
  phase: Phase
  threadId?: string
  steps: Step[] // one per task, in the order they started
  pause?: Pause
  message?: string // why a run stopped or failed, in plain words
}

const initial: RunState = { phase: 'idle', steps: [] }

/** The last finished brief. Kept for the browser session, so the brief page survives a reload. */
export interface Finished { brief: Brief; markdown: string }
const SAVED = 'roleradar-brief'
function loadFinished(): Finished | undefined {
  try {
    return JSON.parse(sessionStorage.getItem(SAVED) ?? 'null') ?? undefined
  } catch {
    return undefined // storage blocked or an old, unreadable entry: start without one
  }
}

/** Drives one run: start it, answer its pauses, and fold the streamed events into state. */
export function useRun() {
  const [run, setRun] = useState<RunState>(initial)
  const [finished, setFinished] = useState(loadFinished)

  const apply = useCallback((e: RunEvent) => {
    if (e.type === 'done') {
      const f = { brief: e.brief, markdown: e.markdown }
      setFinished(f)
      try {
        sessionStorage.setItem(SAVED, JSON.stringify(f))
      } catch {
        // storage full or blocked: the brief still shows, it just won't survive a reload
      }
    }
    setRun((r) => {
      switch (e.type) {
        case 'run':
          return { ...r, threadId: e.thread_id }
        case 'task': {
          const i = r.steps.findIndex((s) => s.id === e.id)
          const step: Step = { ...(i >= 0 ? r.steps[i] : {}), ...e }
          if (e.status === 'start') step.started = e.t
          const steps = i >= 0 ? r.steps.map((s, j) => (j === i ? step : s)) : [...r.steps, step]
          return { ...r, steps }
        }
        case 'paused':
          return { ...r, phase: 'paused', pause: e.pause }
        case 'done':
          return { ...r, phase: 'done', pause: undefined }
        case 'stopped':
          return { ...r, phase: 'stopped', pause: undefined, message: e.errors.at(-1) ?? 'The run stopped before a brief could be written.' }
        case 'interrupted':
          return { ...r, phase: 'stopped', message: 'The connection dropped mid-run. Resume to continue from the last finished step.' }
        case 'error':
          return { ...r, phase: 'error', message: e.message }
      }
    })
  }, [])

  const drive = useCallback(
    async (path: string, body: unknown) => {
      try {
        await streamRun(path, body, apply)
        // Every stream ends with paused, done, stopped, interrupted or error; if none came, say so instead of spinning forever.
        setRun((r) => (r.phase === 'running' ? { ...r, phase: 'error', message: 'The connection closed before the run finished. Try again.' } : r))
      } catch (err) {
        setRun((r) => ({ ...r, phase: 'error', message: err instanceof Error ? err.message : String(err) }))
      }
    },
    [apply],
  )

  const start = useCallback(
    (request: string, reviewPlan: boolean) => {
      setRun({ ...initial, phase: 'running' })
      return drive('/api/runs', { request, review_plan: reviewPlan })
    },
    [drive],
  )

  const answer = useCallback(
    (value: unknown) => {
      if (!run.threadId) return
      setRun((r) => ({ ...r, phase: 'running', pause: undefined }))
      return drive(`/api/runs/${run.threadId}/resume`, { answer: value })
    },
    [drive, run.threadId],
  )

  const reset = useCallback(() => setRun(initial), [])
  return { run, finished, start, answer, reset }
}

/** Status of each graph node, derived from the steps: what the graph view lights up. */
export function nodeStatuses(run: RunState): Record<string, NodeStatus> {
  const out: Record<string, NodeStatus> = {}
  for (const s of run.steps) {
    if (out[s.node] === 'active' && s.status !== 'start') continue // another parallel branch is still running
    out[s.node] = s.status === 'start' ? 'active' : s.status === 'error' ? 'error' : 'done'
  }
  if (run.phase === 'done') out.__end__ = 'done'
  if (run.pause) out[run.pause.type === 'clarification' ? 'clarify' : 'review_plan'] = 'waiting'
  return out
}

export function batches(run: RunState): Step[] {
  return run.steps.filter((s) => s.node === 'analyse_batch')
}

/** Broadened retries so far (the graph shows "retry 1 of 2"). */
export function retries(run: RunState): number {
  return run.steps.filter((s) => s.node === 'broaden_search' && s.status === 'end').length
}
