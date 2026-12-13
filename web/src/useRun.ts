import { useCallback, useEffect, useRef, useState } from 'react'
import { type Brief, HttpError, type Pause, type RunEvent, streamRun } from './api'

export type Phase = 'idle' | 'running' | 'paused' | 'done' | 'stopped' | 'error'
export type NodeStatus = 'idle' | 'active' | 'done' | 'waiting' | 'error'
// t is seconds since the stream opened; started keeps the start time so the log can show each step's own duration.
export interface Step { id: string; node: string; status: 'start' | 'end' | 'error'; t: number; started?: number; summary?: string; batch?: string }

export interface RunState {
  phase: Phase
  threadId?: string
  steps: Step[] // one per task, in the order they started
  pause?: Pause
  message?: string // why a run stopped or failed, or that the page is reconnecting, in plain words
}

const initial: RunState = { phase: 'idle', steps: [] }

/** The last finished brief. Kept for the browser session, so the brief page survives a reload. */
export interface Finished { brief: Brief; markdown: string; example?: boolean } // example: a saved sample, not this visitor's run
const SAVED = 'roleradar-brief'
const CURRENT = 'roleradar-run' // the run this tab is following, so a reload can re-attach to it
const RECONNECTS = 6 // failed tries in a row, 2 s apart then doubling up to 15 s: about a minute, enough for a restart
const CONTINUES = 3 // times in a row a run cut off by a restart is continued, so a crash loop can't spin forever

// Session storage can be full or blocked (private mode): then nothing survives a reload, but nothing breaks.
function remember(key: string, value: string | null) {
  try {
    if (value == null) sessionStorage.removeItem(key)
    else sessionStorage.setItem(key, value)
  } catch {
    // see above
  }
}
function recall(key: string): string | null {
  try {
    return sessionStorage.getItem(key)
  } catch {
    return null
  }
}
function loadFinished(): Finished | undefined {
  try {
    return JSON.parse(recall(SAVED) ?? 'null') ?? undefined
  } catch {
    return undefined // an old, unreadable entry: start without one
  }
}
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))

/** Drives one run: start it, answer its pauses, and fold the streamed events into state.
 *  The run itself lives on the server, so this only follows it: after a reload or a dropped connection it
 *  re-attaches and replays what it missed, and a run cut off by a server restart is continued from its last step. */
export function useRun() {
  const [run, setRun] = useState<RunState>(() => {
    const id = recall(CURRENT)
    return id ? { phase: 'running', threadId: id, steps: [], message: 'Reconnecting to your run…' } : initial
  })
  const [finished, setFinished] = useState(loadFinished)
  const thread = useRef(run.threadId) // read by the reconnect loop, which outlives any one render
  const streaming = useRef(false) // set at once, unlike state: a double-click can't start two runs

  const apply = useCallback((e: RunEvent) => {
    if (e.type === 'run') {
      thread.current = e.thread_id
      remember(CURRENT, e.thread_id)
    }
    if (e.type === 'done') {
      const f = { brief: e.brief, markdown: e.markdown }
      setFinished(f)
      remember(SAVED, JSON.stringify(f))
    }
    if (e.type === 'done' || e.type === 'stopped') remember(CURRENT, null) // nothing left to re-attach to
    setRun((r) => {
      switch (e.type) {
        case 'run':
          return { ...r, threadId: e.thread_id }
        case 'task': {
          const i = r.steps.findIndex((s) => s.id === e.id)
          const step: Step = { ...(i >= 0 ? r.steps[i] : {}), ...e }
          if (e.status === 'start') step.started = e.t
          const steps = i >= 0 ? r.steps.map((s, j) => (j === i ? step : s)) : [...r.steps, step]
          // A step running means the run is no longer paused: this matters when a re-attach replays old pauses.
          return { ...r, phase: 'running', pause: undefined, message: undefined, steps }
        }
        case 'paused':
          return { ...r, phase: 'paused', pause: e.pause }
        case 'done':
          return { ...r, phase: 'done', pause: undefined }
        case 'stopped':
          return { ...r, phase: 'stopped', pause: undefined, message: e.errors.at(-1) ?? 'The run stopped before a brief could be written.' }
        case 'interrupted': // cut off by a server restart: follow() continues it from the last finished step
          return { ...r, phase: 'running', message: 'Continuing from the last finished step…' }
        case 'error':
          return { ...r, phase: 'error', message: e.message }
      }
    })
  }, [])

  // Follow one stream to its end. If the connection breaks, re-attach to the same run; if the server says the
  // run was cut off, continue it. Gives up with a plain message after a few tries.
  const follow = useCallback(
    async (path: string, body?: unknown) => {
      let failed = 0 // tries in a row that reached no server; any event resets it
      let continued = 0
      for (;;) {
        let last: RunEvent['type'] | undefined
        let failure: unknown
        try {
          await streamRun(path, body, (e) => {
            last = e.type
            apply(e)
          })
        } catch (err) {
          failure = err
        }
        const id = thread.current
        if (failure instanceof HttpError && !(failure.status >= 500 && id)) { // a 5xx while following a run may be a restart: retry
          if (failure.status === 404 && path.endsWith('/events')) {
            remember(CURRENT, null) // the server no longer knows this run (its data was wiped): start fresh
            setRun(initial)
          } else setRun((r) => ({ ...r, phase: 'error', message: failure.message }))
          return
        }
        if (last) failed = 0
        if (last === 'interrupted' && id && continued++ < CONTINUES) {
          ;[path, body] = [`/api/runs/${id}/resume`, { answer: null }]
          continue
        }
        if (last && last !== 'run' && last !== 'task' && last !== 'interrupted') return // paused, done, stopped or error
        if (last !== 'interrupted' && id && failed < RECONNECTS) {
          setRun((r) => ({ ...r, phase: 'running', message: 'Connection lost. Reconnecting…' }))
          await sleep(Math.min(2000 * 2 ** failed++, 15000))
          ;[path, body] = [`/api/runs/${id}/events`, undefined]
          continue
        }
        setRun((r) => ({
          ...r,
          phase: 'error',
          message: last === 'interrupted' ? 'The run keeps stopping part-way, so it was left where it is. Try again in a few minutes.' : id ? 'Lost touch with the server. Check your connection, then reload the page to pick the run up again.' : 'Could not reach the server. Check your connection and try again.',
        }))
        return
      }
    },
    [apply],
  )

  const drive = useCallback(
    async (path: string, body?: unknown) => {
      streaming.current = true
      try {
        await follow(path, body)
      } finally {
        streaming.current = false
      }
    },
    [follow],
  )

  // After a reload: re-attach to the run this tab was following (the initial state already says "reconnecting").
  const reattached = useRef(false)
  useEffect(() => {
    if (reattached.current || !thread.current) return
    reattached.current = true
    void drive(`/api/runs/${thread.current}/events`)
  }, [drive])

  const start = useCallback(
    (request: string, reviewPlan: boolean) => {
      if (streaming.current) return
      thread.current = undefined
      remember(CURRENT, null)
      setRun({ ...initial, phase: 'running' })
      return drive('/api/runs', { request, review_plan: reviewPlan })
    },
    [drive],
  )

  const answer = useCallback(
    (value: unknown) => {
      if (!run.threadId || streaming.current) return
      setRun((r) => ({ ...r, phase: 'running', pause: undefined }))
      return drive(`/api/runs/${run.threadId}/resume`, { answer: value })
    },
    [drive, run.threadId],
  )

  /** Open a saved sample as the current brief. A run in progress carries on, and its brief replaces this when done. */
  const showExample = useCallback((f: Finished) => {
    setFinished(f)
    remember(SAVED, JSON.stringify(f))
  }, [])

  const reset = useCallback(() => {
    thread.current = undefined
    remember(CURRENT, null)
    setRun(initial)
  }, [])
  return { run, finished, start, answer, reset, showExample }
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
