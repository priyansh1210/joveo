import { useState } from 'react'
import type { Pause, Plan } from '../api'
import { primary, secondary } from '../ui'

/** The human-in-the-loop moments. The marigold frame means "your turn". */
export default function PauseCard({ pause, onAnswer }: { pause: Pause; onAnswer: (answer: unknown) => void }) {
  return (
    <section className="rounded-[2rem] border-[5px] border-marigold bg-sheet p-6 text-ink sm:p-7" aria-live="assertive">
      {pause.type === 'clarification' ? <Clarify pause={pause} onAnswer={onAnswer} /> : <ReviewPlan plan={pause.plan} onAnswer={onAnswer} />}
    </section>
  )
}

function Clarify({ pause, onAnswer }: { pause: Extract<Pause, { type: 'clarification' }>; onAnswer: (a: unknown) => void }) {
  const [answers, setAnswers] = useState(() => pause.questions.map(() => ''))
  return (
    <form onSubmit={(e) => { e.preventDefault(); onAnswer(answers) }}>
      <h2 className="display inked text-3xl">A quick question before I search</h2>
      <p className="mt-2 text-sm text-ink-soft">
        {pause.round > 1 ? `Still unclear, so one more round (${pause.round} of ${pause.max_rounds}). ` : ''}
        {pause.ambiguities.map((a) => a.replace(/[.\s]*$/, '.')).join(' ')}
      </p>
      {pause.questions.map((q, i) => (
        <label key={q} className="mt-4 block">
          <span className="block font-bold">{q}</span>
          <input value={answers[i]} onChange={(e) => setAnswers(answers.map((a, j) => (j === i ? e.target.value : a)))} maxLength={500}
            autoFocus={i === 0} placeholder={pause.assumptions_if_unanswered[i] ? `If you leave it blank: ${pause.assumptions_if_unanswered[i]}` : ''}
            className="mt-2 w-full rounded-full border-2 border-rule bg-paper px-5 py-2.5 outline-none focus:border-ink" />
        </label>
      ))}
      <button type="submit" className={`mt-6 ${primary}`}>Send answers</button>
    </form>
  )
}

function ReviewPlan({ plan, onAnswer }: { plan: Plan; onAnswer: (a: unknown) => void }) {
  const [change, setChange] = useState('')
  const rows: [string, string][] = [
    ['Job titles', plan.title_variants.join(', ')],
    ['Where', `${plan.location || 'Whole country'} (${plan.country_code.toUpperCase()})`],
    ['Posted within', `${plan.max_days_old} days`],
    ['Aim for', `about ${plan.target_postings} postings`],
    ['Counts as relevant', plan.relevance_keywords.join(', ') || 'any title'],
    ['Leaves out', plan.exclude_keywords.join(', ') || 'nothing'],
  ]
  return (
    <div>
      <h2 className="display inked text-3xl">Check the search plan</h2>
      <p className="mt-2 text-sm text-ink-soft">Nothing has been fetched yet. {plan.rationale}</p>
      <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-5 gap-y-2">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-ink-soft">{k}</dt>
            <dd className="font-bold">{v}</dd>
          </div>
        ))}
      </dl>
      <button type="button" autoFocus onClick={() => onAnswer('approve')} className={`mt-6 ${primary}`}>
        Approve and search
      </button>
      <form className="mt-5" onSubmit={(e) => { e.preventDefault(); if (change.trim()) onAnswer(change.trim()) }}>
        <label htmlFor="change" className="block text-sm text-ink-soft">Or describe a change</label>
        <div className="mt-1.5 flex gap-2">
          <input id="change" value={change} onChange={(e) => setChange(e.target.value)} maxLength={500} placeholder="e.g. also search BI Analyst, last 90 days"
            className="min-w-0 flex-1 rounded-full border-2 border-rule bg-paper px-5 py-2.5 outline-none focus:border-ink" />
          <button type="submit" disabled={!change.trim()} className={secondary}>Apply change</button>
        </div>
      </form>
    </div>
  )
}
