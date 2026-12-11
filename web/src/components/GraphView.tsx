import { lazy, Suspense, useEffect, useState } from 'react'
import { fetchGraph, type GraphShape } from '../api'
import Graph2D, { type GraphProps } from './Graph2D'

const Graph3D = lazy(() => import('./Graph3D')) // three.js loads only when the 3D view is used

function canUse3D(): boolean {
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches || window.innerWidth < 768) return false
  try {
    return !!document.createElement('canvas').getContext('webgl2')
  } catch {
    return false
  }
}

export default function GraphView(props: Omit<GraphProps, 'shape'>) {
  const [shape, setShape] = useState<GraphShape>()
  const [failed, setFailed] = useState(false)
  const [use3D, setUse3D] = useState(canUse3D)
  useEffect(() => {
    fetchGraph().then(setShape, () => setFailed(true))
  }, [])

  return (
    <figure className="relative flex h-full flex-col rounded-xl bg-ink text-paper">
      <div className="min-h-0 flex-1">
        {shape ? (
          use3D ? (
            <Suspense fallback={<Graph2D shape={shape} {...props} />}>
              <Graph3D shape={shape} {...props} />
            </Suspense>
          ) : (
            <Graph2D shape={shape} {...props} />
          )
        ) : (
          <p className="p-6 text-sm text-[#8ea2bb]">{failed ? 'The agent graph could not be loaded.' : 'Loading the agent graph…'}</p>
        )}
      </div>
      <figcaption className="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-white/10 px-5 py-3 text-[13px] text-[#b9c6d6]">
        <Key colour="bg-paper" label="Running" />
        <Key colour="bg-[#6fb3a6]" label="Done" />
        <Key colour="bg-highlight" label="Waiting for you" />
        <span>Dashed lines are decisions the agent makes</span>
        <button type="button" onClick={() => setUse3D((v) => !v)} className="no-print ml-auto rounded px-2 py-1 font-medium text-paper underline decoration-white/30 underline-offset-4 hover:decoration-white">
          {use3D ? 'Show flat view' : 'Show 3D view'}
        </button>
      </figcaption>
    </figure>
  )
}

function Key({ colour, label }: { colour: string; label: string }) {
  return (
    <span className="flex items-center gap-2">
      <span className={`size-2.5 rounded-full ${colour}`} aria-hidden />
      {label}
    </span>
  )
}
