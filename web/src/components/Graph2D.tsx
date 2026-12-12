import type { GraphShape } from '../api'
import { drawable, HUMAN_NODES, LABELS, POSITIONS } from '../graphLayout'
import type { NodeStatus, Step } from '../useRun'
import { useSize } from '../useSize'
import { EDGE, EDGE_LIT, LABEL_IDLE, LABEL_LIT, NODE_FILL } from './graphColors'

const S = 110 // px per layout unit
// Nodes sit about 110 px apart, so longer labels go on two lines to stay clear of their neighbours.
const twoLines = (label: string) => {
  const words = label.split(' ')
  const cut = Math.ceil(words.length / 2)
  return words.length > 1 ? [words.slice(0, cut).join(' '), words.slice(cut).join(' ')] : [label]
}

// Two drawings of the same layout, and the frame picks whichever comes out bigger, so the graph always fits
// without scrolling: wide frames get the rows, tall narrow ones (phones, a thin window) get it turned on its side.
// Turned, the rows become columns, labels move beside the nodes, and the text is drawn larger.
const WIDE = { w: 8.4 * S, h: 5.1 * S, font: 16, px: (n: string): [number, number] => [(POSITIONS[n][0] + 1.6) * S, (POSITIONS[n][1] + 2) * S] }
const TALL = { w: 5.5 * S, h: 8.3 * S, font: 22, px: (n: string): [number, number] => [(POSITIONS[n][1] + 1.95) * S, (POSITIONS[n][0] + 1.45) * S] }
const scale = (l: typeof WIDE, width: number, height: number) => Math.min(width / l.w, height / l.h)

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
  const [ref, { width, height }] = useSize<SVGSVGElement>()
  const tall = width > 0 && scale(TALL, width, height) > scale(WIDE, width, height)
  const { w, h, font, px } = tall ? TALL : WIDE
  // Turned on its side, labels sit to the right of the node, except the two side branches, which keep theirs below.
  const beside = (n: string) => tall && POSITIONS[n][1] >= 0
  return (
    <svg ref={ref} viewBox={`0 0 ${w} ${h}`} className="h-full w-full" role="img" aria-label="Agent graph: steps light up as the agent works">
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
            {(() => {
              const lines = twoLines(LABELS[n] ?? n)
              const [tx, ty] = beside(n) ? [x + 34, y + font * 0.35 - ((lines.length - 1) * font * 1.2) / 2] : [x, y + 25 + font * 1.2]
              return (
                <text x={tx} y={ty} textAnchor={beside(n) ? 'start' : 'middle'} fill={st === 'idle' ? LABEL_IDLE : LABEL_LIT} fontSize={font} fontWeight={st === 'active' ? 700 : 500}>
                  {lines.map((line, i) => <tspan key={i} x={tx} dy={i ? font * 1.2 : 0}>{line}</tspan>)}
                </text>
              )
            })()}
          </g>
        )
      })}
      {batches.map((b, i) => {
        const [x, y] = px('analyse_batch')
        const a = Math.PI * (0.15 + (0.7 * (i + 0.5)) / batches.length)
        return <circle key={b.id} cx={x + Math.cos(a) * 52} cy={y + 20 + Math.sin(a) * 52} r={7} fill={b.status === 'start' ? NODE_FILL.active : NODE_FILL.done} />
      })}
      {retries > 0 && (
        <text x={px('broaden_search')[0] + (tall ? 12 : 0)} y={px('broaden_search')[1] - 36} textAnchor="middle" fill={LABEL_LIT} fontSize={font}>
          retry {retries} of {maxRetries}
        </text>
      )}
    </svg>
  )
}
