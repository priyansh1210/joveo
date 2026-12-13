import { useEffect, useRef, useState } from 'react'
import { primary } from '../ui'
import { batches, nodeStatuses, retries, type RunState } from '../useRun'
import GraphView from './GraphView'

const MAX_RETRIES = 2 // mirrors settings.max_fetch_retries on the server

/** The agent graph, opened from a button and kept out of the page itself. It reads the same run state as the
 * page, so a run in progress lights it up live, the pause included. The graph (and three.js) loads only when
 * opened. A native <dialog> gives focus trapping, Escape to close and a backdrop. */
export default function Architecture({ run }: { run: RunState }) {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    if (open) box.current?.showModal()
  }, [open])
  const live = run.phase === 'running' || run.phase === 'paused'

  return (
    <>
      <button type="button" onClick={() => setOpen(true)} aria-haspopup="dialog"
        className="flex items-center gap-2 rounded-full bg-chip px-3 py-2 font-semibold text-ink hover:bg-[#eadbc8] sm:px-4">
        {live && <span aria-hidden className="size-2 animate-pulse rounded-full bg-marigold" />}
        Architecture{live && <span className="sr-only"> (run in progress)</span>}
      </button>
      {open && (
        <dialog ref={box} onClose={() => setOpen(false)} aria-labelledby="architecture-title"
          className="m-auto h-[min(92vh,52rem)] w-[min(96vw,84rem)] max-w-none bg-ink p-0 text-sheet backdrop:bg-ink/70">
          <div className="flex h-full flex-col">
            <header className="flex flex-wrap items-center gap-x-5 gap-y-2 px-5 pt-5 pb-4 sm:px-8">
              <h2 id="architecture-title" className="display inked text-3xl sm:text-4xl">How the agent works</h2>
              <p role="status" className="text-sm text-[#d9cdbd]">
                {run.phase === 'paused' ? 'Paused: waiting for your answer on the research page.'
                  : run.phase === 'running' ? (run.message || 'Running…')
                  : run.steps.length ? 'The last run, step by step.' : 'Start a run and the steps light up here as they happen.'}
              </p>
              <button type="button" onClick={() => box.current?.close()} className={`ml-auto ${primary}`} autoFocus>Close</button>
            </header>
            <div className="min-h-0 flex-1">
              <GraphView status={nodeStatuses(run)} batches={batches(run)} retries={retries(run)} maxRetries={MAX_RETRIES} />
            </div>
          </div>
        </dialog>
      )}
    </>
  )
}
