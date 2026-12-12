import { LABELS } from '../graphLayout'
import type { Step } from '../useRun'

/** What the agent has done so far, one line per step; `waiting` names the node paused for the user. */
export default function StepLog({ steps, waiting }: { steps: Step[]; waiting?: string }) {
  if (!steps.length) return null
  const lastOfWaiting = waiting ? steps.findLastIndex((s) => s.node === waiting) : -1
  return (
    <ol className="space-y-3 text-sheet" aria-live="polite" aria-label="What the agent has done">
      {steps.map((s, i) => {
        if (s.node.startsWith('__')) return null
        const state = i === lastOfWaiting ? 'waiting' : s.status
        const took = s.status !== 'start' && s.started != null ? `${(s.t - s.started).toFixed(1)}s` : ''
        return (
          <li key={s.id} className="grid grid-cols-[1.1rem_1fr_auto] items-baseline gap-x-2">
            <span aria-hidden className={{ start: 'animate-pulse text-sheet', waiting: 'text-marigold', error: 'text-coral', end: 'text-lavender' }[state]}>
              {{ start: '●', waiting: '●', error: '✕', end: '✓' }[state]}
            </span>
            <span>
              <span className="font-bold">{LABELS[s.node] ?? s.node}{s.batch ? ` ${s.batch}` : ''}</span>
              {state === 'waiting' && <span className="ml-2 rounded-full bg-marigold px-2.5 py-0.5 text-sm font-bold text-ink">waiting for you</span>}
              {s.summary && <span className="block text-sm leading-snug text-[#b8ada0]">{s.summary}</span>}
            </span>
            <span className="text-sm text-[#b8ada0] tabular-nums">{took}</span>
          </li>
        )
      })}
    </ol>
  )
}
