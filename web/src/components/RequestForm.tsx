import { useState } from 'react'

const EXAMPLES = ['Data Analyst, Bangalore', 'Engineer, Texas', 'Product Manager, London']

export default function RequestForm({ busy, onStart }: { busy: boolean; onStart: (request: string, reviewPlan: boolean) => void }) {
  const [request, setRequest] = useState('')
  const [reviewPlan, setReviewPlan] = useState(true)
  const submit = (text: string) => {
    if (text.trim().length >= 3 && !busy) onStart(text.trim(), reviewPlan)
  }
  return (
    <form className="max-w-4xl" onSubmit={(e) => { e.preventDefault(); submit(request) }}>
      <label htmlFor="request" className="block text-[clamp(1.9rem,4.2vw,3.4rem)] font-bold leading-[1.05] tracking-[-0.02em]">
        Research the hiring market for
      </label>
      <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-end">
        <input
          id="request" value={request} onChange={(e) => setRequest(e.target.value)} disabled={busy} maxLength={300}
          placeholder="a role and a place, like Data Analyst, Bangalore" autoComplete="off"
          className="min-w-0 flex-1 border-b-[3px] border-ink bg-transparent pb-2 text-[clamp(1.4rem,3vw,2.3rem)] font-medium text-ink outline-none placeholder:text-ink-soft/45 focus:border-ink focus-visible:outline-none focus:bg-highlight/15 disabled:opacity-60"
        />
        <button type="submit" disabled={busy || request.trim().length < 3}
          className="rounded-lg bg-ink px-6 py-3.5 text-lg font-bold text-paper transition-colors hover:bg-[#1f3657] disabled:cursor-not-allowed disabled:opacity-40">
          {busy ? 'Researching…' : 'Research market'}
        </button>
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 text-[15px] text-ink-soft">
        <span>Try</span>
        {EXAMPLES.map((ex) => (
          <button key={ex} type="button" disabled={busy} onClick={() => { setRequest(ex); submit(ex) }}
            className="font-medium text-ink underline decoration-rule decoration-2 underline-offset-4 hover:decoration-ink disabled:opacity-50">
            {ex}
          </button>
        ))}
        <label className="flex items-center gap-2 sm:ml-auto">
          <input type="checkbox" checked={reviewPlan} onChange={(e) => setReviewPlan(e.target.checked)} disabled={busy} className="size-4 accent-ink" />
          Let me check the search plan first
        </label>
      </div>
    </form>
  )
}
