import { useState } from 'react'
import { Rays } from './Doodles'

const EXAMPLES = ['Data Analyst, Bangalore', 'Engineer, Texas', 'Product Manager, London']

export default function RequestForm({ busy, onStart }: { busy: boolean; onStart: (request: string, reviewPlan: boolean) => void }) {
  const [request, setRequest] = useState('')
  const [reviewPlan, setReviewPlan] = useState(true)
  const submit = (text: string) => {
    if (text.trim().length >= 3 && !busy) onStart(text.trim(), reviewPlan)
  }
  return (
    <form onSubmit={(e) => { e.preventDefault(); submit(request) }}>
      <label htmlFor="request" className="display inked block text-5xl sm:text-7xl xl:text-8xl">
        Research the<br />hiring market for
        <Rays className="ml-3 hidden w-16 -translate-y-8 -rotate-6 align-top sm:inline-block" />
      </label>
      <div className="mt-8 flex flex-col gap-3 sm:flex-row">
        <input
          id="request" value={request} onChange={(e) => setRequest(e.target.value)} disabled={busy} maxLength={300}
          placeholder="a role and a place, like Data Analyst, Bangalore" autoComplete="off"
          className="min-w-0 flex-1 rounded-full border-[2.5px] border-ink bg-sheet px-7 py-4 text-xl font-semibold text-ink outline-none placeholder:font-medium placeholder:text-ink-soft/55 disabled:opacity-60"
        />
        <button type="submit" disabled={busy || request.trim().length < 3}
          className="rounded-full border-[2.5px] border-ink bg-marigold px-8 py-4 text-lg font-bold text-ink shadow-[0_4px_0_var(--color-ink)] transition hover:-translate-y-0.5 hover:shadow-[0_6px_0_var(--color-ink)] active:translate-y-0.5 active:shadow-none disabled:cursor-not-allowed disabled:opacity-45 disabled:hover:translate-y-0 disabled:hover:shadow-[0_4px_0_var(--color-ink)]">
          {busy ? 'Researching…' : 'Research market'}
        </button>
      </div>
      <div className="mt-5 flex flex-wrap items-center gap-2.5">
        <span className="mr-1 text-ink-soft">Try</span>
        {EXAMPLES.map((ex) => (
          <button key={ex} type="button" disabled={busy} onClick={() => { setRequest(ex); submit(ex) }}
            className="rounded-full bg-chip px-4 py-2 font-semibold hover:bg-[#eadbc8] disabled:opacity-50">
            {ex}
          </button>
        ))}
        <label className="flex items-center gap-2.5 font-semibold sm:ml-auto">
          <input type="checkbox" checked={reviewPlan} onChange={(e) => setReviewPlan(e.target.checked)} disabled={busy} className="size-5 accent-ink" />
          Let me check the search plan first
        </label>
      </div>
    </form>
  )
}
