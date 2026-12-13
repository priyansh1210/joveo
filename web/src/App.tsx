import { useEffect } from 'react'
import { BRIEF_TABS, type BriefTab, OUTLOOK } from './briefMeta'
import Brief, { RunNotes } from './components/Brief'
import Examples from './components/Examples'
import { Mark, RadarDoodle, Squiggle, Star } from './components/Doodles'
import GraphView from './components/GraphView'
import PauseCard from './components/PauseCard'
import RequestForm from './components/RequestForm'
import StepLog from './components/StepLog'
import { useRoute } from './route'
import { primary } from './ui'
import { batches, type Finished, nodeStatuses, retries, type RunState, useRun } from './useRun'

const MAX_RETRIES = 2 // mirrors settings.max_fetch_retries on the server

export default function App() {
  const { run, finished, start, answer, reset, showExample } = useRun()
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
    <div className="mx-auto max-w-[88rem] px-4 pb-24 sm:px-10">
      <header className="no-print flex items-center justify-between gap-3 py-5">
        <a href="#/" className="flex items-center gap-3" aria-label="RoleRadar, talent market scout: research page">
          <Mark className="size-10 -rotate-6 sm:size-12" />
          <span className="display inked text-2xl leading-[0.82]">Role<br />Radar</span>
        </a>
        <nav aria-label="Pages" className="flex gap-1.5 sm:gap-2">
          <NavLink href="#/" current={page === 'research'}>Research</NavLink>
          {finished && <NavLink href="#/brief" current={page !== 'research'}>Brief</NavLink>}
        </nav>
      </header>

      <main>
        {page === 'research' ? (
          <Research run={run} finished={finished} start={start} answer={answer} reset={reset} showExample={showExample} />
        ) : !finished ? (
          <section className="mx-auto max-w-xl py-24 text-center">
            <Star className="mx-auto mb-6 w-20" />
            <h1 className="display inked text-5xl">{busy ? 'Your brief is on its way' : 'No brief yet'}</h1>
            <a href="#/" className={`mt-8 ${primary}`}>
              {busy ? 'Follow the run' : 'Start researching'}
            </a>
          </section>
        ) : page === 'notes' ? (
          <RunNotes brief={finished.brief} />
        ) : (
          <Brief key={finished.brief.generated_on + finished.brief.role} brief={finished.brief} markdown={finished.markdown} tab={tab} focus={focus} example={finished.example} />
        )}
      </main>
    </div>
  )
}

function Research({ run, finished, start, answer, reset, showExample }: {
  run: RunState; finished?: Finished
  start: (request: string, reviewPlan: boolean) => void; answer: (a: unknown) => void; reset: () => void
  showExample: (f: Finished) => void
}) {
  const busy = run.phase === 'running' || run.phase === 'paused'
  const idle = run.phase === 'idle' && !run.steps.length // nothing to show beside the graph yet, so it takes the full width
  return (
    <>
      <section className="no-print grid items-center gap-10 pt-8 pb-14 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
        <div>
          <RequestForm busy={busy} onStart={start} />
          <Examples onOpen={showExample} />
        </div>
        <div className="relative mx-auto hidden w-full max-w-[26rem] lg:block">
          <RadarDoodle className="w-full rotate-3" />
          <Squiggle className="absolute -bottom-4 -left-10 w-36 -rotate-12" />
        </div>
      </section>

      <section className="bg-ink p-5 text-sheet sm:p-8 lg:p-10" aria-labelledby="agent-heading">
        <h2 id="agent-heading" className="display inked mb-7 text-4xl sm:text-5xl">Watch the agent work</h2>
        <div className={`grid gap-6 ${idle ? '' : 'xl:grid-cols-[minmax(0,1.6fr)_minmax(20rem,1fr)]'}`}>
          <div className="h-[38rem] min-w-0 sm:h-[30rem]">
            <GraphView status={nodeStatuses(run)} batches={batches(run)} retries={retries(run)} maxRetries={MAX_RETRIES} />
          </div>
          {!idle && <aside className="space-y-5">
            {run.phase === 'running' && run.message && (
              <p role="status" className="flex items-center gap-3 bg-sheet px-5 py-3 font-semibold text-ink">
                <span aria-hidden className="size-2.5 animate-pulse rounded-full bg-marigold" />
                {run.message}
              </p>
            )}
            {run.phase === 'done' && finished && !finished.example && <BriefReady finished={finished} />}
            {run.pause && <PauseCard pause={run.pause} onAnswer={answer} />}
            {(run.phase === 'error' || run.phase === 'stopped') && (
              <div role="alert" className="border-[5px] border-coral bg-sheet p-6 text-ink">
                <p className="display inked text-3xl">{run.phase === 'error' ? 'The run could not finish' : 'No brief for this request'}</p>
                <p className="mt-2">{run.message}</p>
                <button type="button" onClick={reset} className={`mt-5 ${primary}`}>Try another request</button>
              </div>
            )}
            {run.steps.length > 0 && (
              <StepLog steps={run.steps} waiting={run.pause ? (run.pause.type === 'clarification' ? 'clarify' : 'review_plan') : undefined} />
            )}
          </aside>}
        </div>
      </section>
    </>
  )
}

/** Shown on the research page when a run finishes: the headline, and the way into the full brief. */
function BriefReady({ finished: { brief } }: { finished: Finished }) {
  const out = OUTLOOK[brief.outlook.label]
  return (
    <section className="-rotate-1 bg-sheet p-6 text-ink" aria-live="polite">
      <p className="text-sm font-semibold text-ink-soft">Your brief is ready</p>
      <h2 className="display inked mt-2 text-3xl">{brief.role} in {brief.location}</h2>
      <p className={`mt-4 inline-block rotate-2 px-4 py-1.5 font-bold ${out.fill}`}>{brief.outlook.label}</p>
      <p className="mt-3 text-sm text-ink-soft">{brief.outlook.reason}</p>
      <a href="#/brief" className={`mt-5 ${primary}`}>Open the brief</a>
    </section>
  )
}

function NavLink({ href, current, children }: { href: string; current: boolean; children: React.ReactNode }) {
  return (
    <a href={href} aria-current={current ? 'page' : undefined}
      className="rounded-full bg-chip px-3 py-2 font-semibold text-ink hover:bg-[#eadbc8] sm:px-4 aria-[current=page]:bg-ink aria-[current=page]:text-sheet">
      {children}
    </a>
  )
}
