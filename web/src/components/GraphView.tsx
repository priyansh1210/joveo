import { lazy, Suspense, useEffect, useState } from 'react'
import { fetchGraph, type GraphShape } from '../api'
import { useSize } from '../useSize'
import Graph2D, { type GraphProps } from './Graph2D'

const Graph3D = lazy(() => import('./Graph3D')) // three.js loads only when the 3D view is used
// Below this frame width the 3D labels (fixed-size text) would run into each other, so only the flat view is offered.
const MIN_3D_WIDTH = 600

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
  const [area, { width }] = useSize<HTMLDivElement>()
  const fits3D = width >= MIN_3D_WIDTH
  useEffect(() => {
    fetchGraph().then(setShape, () => setFailed(true))
  }, [])

  return (
    <figure className="relative flex h-full flex-col bg-[#262320] text-sheet">
      <div ref={area} className="min-h-0 flex-1">
        {shape ? (
          use3D && fits3D ? (
            <Suspense fallback={<Graph2D shape={shape} {...props} />}>
              <Graph3D shape={shape} {...props} />
            </Suspense>
          ) : (
            <Graph2D shape={shape} {...props} />
          )
        ) : (
          <p className="p-6 text-sm text-[#b8ada0]">{failed ? 'The agent graph could not be loaded.' : 'Loading the agent graph…'}</p>
        )}
      </div>
      <figcaption className="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-white/10 px-6 py-3.5 text-sm text-[#d9cdbd]">
        <Key colour="bg-sheet" label="Running" />
        <Key colour="bg-lavender" label="Done" />
        <Key colour="bg-marigold" label="Waiting for you" />
        <span>Dashed lines are decisions the agent makes</span>
        {fits3D && (
          <button type="button" onClick={() => setUse3D((v) => !v)} className="no-print ml-auto rounded-full bg-white/10 px-3.5 py-1.5 font-semibold text-sheet hover:bg-white/20">
            {use3D ? 'Show flat view' : 'Show 3D view'}
          </button>
        )}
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
