import { useEffect } from 'react'
import { BRIEF_TABS, type BriefTab, OUTLOOK } from './briefMeta'
import Brief, { RunNotes } from './components/Brief'
import GraphView from './components/GraphView'
import PauseCard from './components/PauseCard'
import RequestForm from './components/RequestForm'
import StepLog from './components/StepLog'
import { useRoute } from './route'
import { batches, type Finished, nodeStatuses, retries, type RunState, useRun } from './useRun'

const MAX_RETRIES = 2 // mirrors settings.max_fetch_retries on the server

export default function App() {
  const { run, finished, start, answer, reset } = useRun()
  const route = useRoute()
  const page = route[0] === 'brief' ? (route[1] === 'notes' ? 'notes' : 'brief') : 'research'
  const sub = route[1] ?? ''
  const tab = (BRIEF_TABS as readonly string[]).includes(sub) ? (sub as BriefTab) : ''
  const focus = tab === 'evidence' ? route[2] : undefined
  const path = route.join('/')
  const busy = run.phase === 'running' || run.phase === 'paused'

  // A new page starts at the top, unless it was opened to show one fact.
  useEffect(() => {
    if (!focus) window.scrollTo(0, 0)
  }, [path, focus])

  return (
    <div className="mx-auto max-w-[88rem] px-5 pb-24 sm:px-10">
      <header className="no-print flex items-center justify-between gap-6 py-6">
        <a href="#/" className="flex items-center gap-3">
          <img src="/favicon.svg" alt="" className="size-10" />
          <span>
            <span className="block text-lg font-bold leading-tight">RoleRadar</span>
            <span className="block text-sm leading-tight text-ink-soft">Talent market scout</span>
          </span>
        </a>
        <nav aria-label="Pages" className="flex gap-6 font-medium">
          <NavLink href="#/" current={page === 'research'}>Research</NavLink>
          {finished && <NavLink href="#/brief" current={page !== 'research'}>Brief</NavLink>}
        </nav>
      </header>

      <main>
        {page === 'research' ? (
          <Research run={run} finished={finished} start={start} answer={answer} reset={reset} />
        ) : !finished ? (
          <section className="mx-auto max-w-xl py-24 text-center">
            <h1 className="text-3xl font-bold tracking-tight">{busy ? 'Your brief is on its way' : 'No brief yet'}</h1>
            <p className="mt-3 text-ink-soft">
              {busy ? 'The agent is still working, or waiting for your answer. The brief opens here when it finishes.'
                : 'Research a role and a place first. The brief opens here when the agent finishes.'}
            </p>
            <a href="#/" className="mt-6 inline-flex rounded-lg bg-ink px-5 py-2.5 font-bold text-paper hover:bg-[#1f3657]">
              {busy ? 'Follow the run' : 'Start researching'}
            </a>
          </section>
        ) : page === 'notes' ? (
          <RunNotes brief={finished.brief} />
        ) : (
          <Brief key={finished.brief.generated_on + finished.brief.role} brief={finished.brief} markdown={finished.markdown} tab={tab} focus={focus} />
        )}
      </main>
    </div>
  )
}

function Research({ run, finished, start, answer, reset }: {
  run: RunState; finished?: Finished
  start: (request: string, reviewPlan: boolean) => void; answer: (a: unknown) => void; reset: () => void
}) {
  const busy = run.phase === 'running' || run.phase === 'paused'
  return (
    <>
      <section className="no-print pt-6 pb-10">
        <RequestForm busy={busy} onStart={start} />
        <p className="mt-6 max-w-2xl leading-relaxed text-ink-soft">
          RoleRadar reads live job postings and tells you how many jobs are open, what they pay, which skills employers want,
          and how hard the role will be to fill. Every number links back to the postings behind it.
        </p>
      </section>

      <section className="grid gap-6 lg:grid-cols-[minmax(0,1.6fr)_minmax(20rem,1fr)]">
        <div className="h-[22rem] sm:h-[30rem]">
          <GraphView status={nodeStatuses(run)} batches={batches(run)} retries={retries(run)} maxRetries={MAX_RETRIES} />
        </div>
        <aside className="space-y-5">
          {run.phase === 'running' && run.message && (
            <p role="status" className="flex items-center gap-3 rounded-xl border border-rule bg-sheet px-5 py-4">
              <span aria-hidden className="size-2.5 animate-pulse rounded-full bg-competitive" />
              {run.message}
            </p>
          )}
          {run.phase === 'done' && finished && <BriefReady finished={finished} />}
          {run.pause && <PauseCard pause={run.pause} onAnswer={answer} />}
          {(run.phase === 'error' || run.phase === 'stopped') && (
            <div role="alert" className="rounded-xl border-2 border-hard bg-sheet p-5">
              <p className="text-lg font-bold">{run.phase === 'error' ? 'The run could not finish' : 'No brief for this request'}</p>
              <p className="mt-1">{run.message}</p>
              <button type="button" onClick={reset} className="mt-3 font-medium underline underline-offset-4">Try another request</button>
            </div>
          )}
          {run.steps.length ? (
            <StepLog steps={run.steps} waiting={run.pause ? (run.pause.type === 'clarification' ? 'clarify' : 'review_plan') : undefined} />
          ) : (
            <p className="leading-relaxed text-ink-soft">
              This is the agent itself. When you start, each step lights up as it runs. It stops to ask you when the request
              is unclear and to show you its search plan, and it widens the search (at most twice) when there are too few postings.
            </p>
          )}
        </aside>
      </section>
    </>
  )
}

/** Shown on the research page when a run finishes: the headline, and the way into the full brief. */
function BriefReady({ finished: { brief } }: { finished: Finished }) {
  const out = OUTLOOK[brief.outlook.label]
  return (
    <section className="rounded-xl border border-rule bg-sheet p-5 shadow-[0_12px_40px_-24px_rgba(19,35,58,0.45)]" aria-live="polite">
      <p className="text-sm text-ink-soft">Your brief is ready</p>
      <h2 className="mt-1 text-lg font-bold leading-snug">{brief.role} in {brief.location}</h2>
      <p className={`mt-3 border-l-4 pl-3 font-bold ${out.colour}`}>{brief.outlook.label}</p>
      <p className="mt-1 pl-4 text-sm text-ink-soft">{brief.outlook.reason}</p>
      <a href="#/brief" className="mt-5 inline-flex rounded-lg bg-ink px-5 py-2.5 font-bold text-paper hover:bg-[#1f3657]">Open the brief</a>
    </section>
  )
}

function NavLink({ href, current, children }: { href: string; current: boolean; children: React.ReactNode }) {
  return (
    <a href={href} aria-current={current ? 'page' : undefined}
      className="border-b-2 border-transparent pb-0.5 text-ink-soft hover:text-ink aria-[current=page]:border-ink aria-[current=page]:text-ink">
      {children}
    </a>
  )
}
