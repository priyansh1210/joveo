import type { GraphShape } from '../api'
import { drawable, HUMAN_NODES, LABELS, POSITIONS } from '../graphLayout'
import type { NodeStatus, Step } from '../useRun'
import { EDGE, EDGE_LIT, LABEL_IDLE, LABEL_LIT, NODE_FILL } from './graphColors'

const S = 110 // px per layout unit
// Nodes sit about 110 px apart, so longer labels go on two lines to stay clear of their neighbours.
const twoLines = (label: string) => {
  const words = label.split(' ')
  const cut = Math.ceil(words.length / 2)
  return words.length > 1 ? [words.slice(0, cut).join(' '), words.slice(cut).join(' ')] : [label]
}
const px = (n: string): [number, number] => [(POSITIONS[n][0] + 1.6) * S, (POSITIONS[n][1] + 2) * S]

export interface GraphProps {
  shape: GraphShape
  status: Record<string, NodeStatus>
  batches: Step[]
  retries: number
  maxRetries: number
}

/** Flat drawing of the same graph: used on small screens, with reduced motion, or without WebGL. */
export default function Graph2D({ shape, status, batches, retries, maxRetries }: GraphProps) {
  const lit = (n: string) => status[n] === 'done' || status[n] === 'active' || status[n] === 'waiting'
  return (
    <svg viewBox={`0 0 ${8.4 * S} ${5.1 * S}`} className="h-full w-full min-w-[38rem]" role="img" aria-label="Agent graph: steps light up as the agent works">
      {drawable(shape.edges).map((e) => {
        const [x1, y1] = px(e.source)
        const [x2, y2] = px(e.target)
        return (
          <path key={`${e.source}-${e.target}`} d={`M${x1},${y1} L${x2},${y2}`} fill="none" strokeWidth={2.5}
            stroke={lit(e.source) && lit(e.target) ? EDGE_LIT : EDGE} strokeDasharray={e.conditional ? '7 6' : undefined} />
        )
      })}
      {shape.nodes.filter((n) => POSITIONS[n]).map((n) => {
        const [x, y] = px(n)
        const st = status[n] ?? 'idle'
        return (
          <g key={n}>
            {HUMAN_NODES.has(n) && <circle cx={x} cy={y} r={27} fill="none" stroke={st === 'waiting' ? NODE_FILL.waiting : EDGE_LIT} strokeWidth={2} />}
            <circle cx={x} cy={y} r={n.startsWith('__') ? 10 : 19} fill={NODE_FILL[st]}>
              {st === 'active' && <animate attributeName="r" values="17;22;17" dur="1.4s" repeatCount="indefinite" />}
            </circle>
            <text x={x} y={y + 44} textAnchor="middle" fill={st === 'idle' ? LABEL_IDLE : LABEL_LIT} fontSize={16} fontWeight={st === 'active' ? 700 : 500}>
              {twoLines(LABELS[n] ?? n).map((line, i) => <tspan key={i} x={x} dy={i ? 19 : 0}>{line}</tspan>)}
            </text>
          </g>
        )
      })}
      {batches.map((b, i) => {
        const [x, y] = px('analyse_batch')
        const a = Math.PI * (0.15 + (0.7 * (i + 0.5)) / batches.length)
        return <circle key={b.id} cx={x + Math.cos(a) * 52} cy={y + 20 + Math.sin(a) * 52} r={7} fill={b.status === 'start' ? NODE_FILL.active : NODE_FILL.done} />
      })}
      {retries > 0 && (
        <text x={px('broaden_search')[0]} y={px('broaden_search')[1] - 34} textAnchor="middle" fill={LABEL_LIT} fontSize={16}>
          retry {retries} of {maxRetries}
        </text>
      )}
    </svg>
  )
}
