import Brief from './components/Brief'
import GraphView from './components/GraphView'
import PauseCard from './components/PauseCard'
import RequestForm from './components/RequestForm'
import StepLog from './components/StepLog'
import { batches, nodeStatuses, retries, useRun } from './useRun'

const MAX_RETRIES = 2 // mirrors settings.max_fetch_retries on the server

export default function App() {
  const { run, start, answer, reset } = useRun()
  const busy = run.phase === 'running' || run.phase === 'paused'

  return (
    <div className="mx-auto max-w-[88rem] px-5 pb-24 sm:px-10">
      <header className="no-print flex items-center justify-between py-6">
        <p className="flex items-center gap-2.5 text-[17px] font-bold">
          <img src="/favicon.svg" alt="" className="size-7" />
          Talent Market Scout
        </p>
        {run.phase !== 'idle' && !busy && (
          <button type="button" onClick={reset} className="text-[15px] font-medium underline underline-offset-4">Start a new brief</button>
        )}
      </header>

      <main>
        <section className="no-print pt-6 pb-10">
          <RequestForm busy={busy} onStart={start} />
          <p className="mt-6 max-w-2xl text-[15px] leading-relaxed text-ink-soft">
            The agent reads live job postings and tells you how many jobs are open, what they pay, which skills employers want,
            and how hard the role will be to fill. Every number links back to the postings behind it.
          </p>
        </section>

        <section className="no-print grid gap-6 lg:grid-cols-[minmax(0,1.6fr)_minmax(20rem,1fr)]">
          <div className="h-[22rem] sm:h-[30rem]">
            <GraphView status={nodeStatuses(run)} batches={batches(run)} retries={retries(run)} maxRetries={MAX_RETRIES} />
          </div>
          <aside className="space-y-5">
            {run.pause && <PauseCard pause={run.pause} onAnswer={answer} />}
            {(run.phase === 'error' || run.phase === 'stopped') && (
              <div role="alert" className="rounded-xl border-2 border-hard bg-sheet p-5">
                <p className="font-bold">{run.phase === 'error' ? 'The run could not finish' : 'No brief for this request'}</p>
                <p className="mt-1 text-[15px]">{run.message}</p>
                <button type="button" onClick={reset} className="mt-3 font-medium underline underline-offset-4">Try another request</button>
              </div>
            )}
            {run.steps.length ? <StepLog steps={run.steps} waiting={run.pause ? (run.pause.type === 'clarification' ? 'clarify' : 'review_plan') : undefined} /> : (
              <p className="text-[15px] leading-relaxed text-ink-soft">
                This is the agent itself. When you start, each step lights up as it runs. It stops to ask you when the request
                is unclear and to show you its search plan, and it widens the search (at most twice) when there are too few postings.
              </p>
            )}
          </aside>
        </section>

        {run.brief && run.markdown && (
          <section className="mt-16" aria-label="Market brief">
            <Brief brief={run.brief} markdown={run.markdown} />
          </section>
        )}
      </main>
    </div>
  )
}
