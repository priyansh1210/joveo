import { useEffect, useState } from 'react'
import { type ExampleInfo, fetchExample, fetchExamples } from '../api'
import type { Finished } from '../useRun'
import { chip } from '../ui'

/** Saved sample runs a visitor can open at once: a full brief without waiting for the model or spending quota. */
export default function Examples({ onOpen }: { onOpen: (f: Finished) => void }) {
  const [examples, setExamples] = useState<ExampleInfo[]>([])
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    fetchExamples().then(setExamples, () => setExamples([]))
  }, [])

  const open = async (id: string) => {
    try {
      onOpen({ ...(await fetchExample(id)), example: true })
      window.location.hash = '#/brief'
    } catch {
      setFailed(true)
    }
  }

  if (!examples.length) return null
  return (
    <div className="mt-7">
      <p className="font-semibold text-ink-soft">No time to wait? Open a finished example:</p>
      <div className="mt-2.5 flex flex-wrap gap-2">
        {examples.map((e) => (
          <button key={e.id} type="button" onClick={() => open(e.id)} className={chip}>
            {e.role}, {e.location}
            {e.questions > 0 && <span className="ml-1.5 text-sm font-medium text-ink-soft">(asked {e.questions} questions first)</span>}
          </button>
        ))}
      </div>
      {failed && <p role="alert" className="mt-2 text-sm font-semibold text-coral">That example could not be loaded. Try again in a moment.</p>}
    </div>
  )
}
