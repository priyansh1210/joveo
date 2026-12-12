import { Html, Line, OrbitControls } from '@react-three/drei'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { useEffect, useRef } from 'react'
import type { Group, Mesh } from 'three'
import { drawable, HUMAN_NODES, LABELS, POSITIONS } from '../graphLayout'
import type { NodeStatus } from '../useRun'
import type { GraphProps } from './Graph2D'
import { EDGE, EDGE_LIT, NODE_FILL } from './graphColors'

const U = 1.65 // world units per layout unit
// centred on the layout: x runs -1..6, y runs -1.3..2
const at = (n: string): [number, number, number] => [(POSITIONS[n][0] - 2.7) * U, 0, (POSITIONS[n][1] - 0.6) * U]

function Node({ name, status }: { name: string; status: NodeStatus }) {
  const mesh = useRef<Mesh>(null)
  useFrame(({ clock }) => {
    if (!mesh.current) return
    const pulse = status === 'active' || status === 'waiting' ? 1 + 0.12 * Math.sin(clock.elapsedTime * 4) : 1
    mesh.current.scale.set(pulse, 1, pulse)
  })
  const small = name.startsWith('__')
  const glow = status === 'idle' ? 0.12 : status === 'done' ? 0.3 : 0.9
  return (
    <group position={at(name)}>
      <mesh ref={mesh} position={[0, status === 'idle' ? 0 : 0.12, 0]}>
        <cylinderGeometry args={[small ? 0.16 : 0.34, small ? 0.16 : 0.34, status === 'idle' ? 0.1 : 0.34, 40]} />
        <meshStandardMaterial color={NODE_FILL[status]} emissive={NODE_FILL[status]} emissiveIntensity={glow} />
      </mesh>
      {HUMAN_NODES.has(name) && (
        <mesh rotation={[Math.PI / 2, 0, 0]} position={[0, 0.05, 0]}>
          <torusGeometry args={[0.5, 0.025, 12, 48]} />
          <meshStandardMaterial color={status === 'waiting' ? NODE_FILL.waiting : EDGE_LIT} emissive={status === 'waiting' ? NODE_FILL.waiting : '#000'} emissiveIntensity={0.8} />
        </mesh>
      )}
      <Html position={[0, -0.05, 0.78]} center zIndexRange={[10, 0]}>
        <span className={`pointer-events-none block w-[4.7rem] text-center text-xs leading-tight ${status === 'idle' ? 'text-[#b8ada0]' : 'font-bold text-sheet'}`}>
          {LABELS[name] ?? name}
        </span>
      </Html>
    </group>
  )
}

/** One satellite per Send branch, orbiting the batch node while any batch is running. */
function Batches({ batches }: Pick<GraphProps, 'batches'>) {
  const group = useRef<Group>(null)
  const running = batches.some((b) => b.status === 'start')
  useFrame((_, dt) => {
    if (group.current && running) group.current.rotation.y += dt * 1.2
  })
  return (
    <group ref={group} position={at('analyse_batch')}>
      {batches.map((b, i) => {
        const a = (2 * Math.PI * i) / batches.length
        return (
          <mesh key={b.id} position={[Math.cos(a) * 0.75, 0.25, Math.sin(a) * 0.75]}>
            <sphereGeometry args={[0.1, 20, 20]} />
            <meshStandardMaterial color={b.status === 'start' ? NODE_FILL.active : NODE_FILL.done} emissive={NODE_FILL.active} emissiveIntensity={b.status === 'start' ? 0.8 : 0.1} />
          </mesh>
        )
      })}
    </group>
  )
}

// The camera starts this far from the centre, which fits the graph in a frame at least 1.65 times as wide as it is tall.
const DISTANCE = Math.hypot(11.5, 7.2)
const FIT = 25 // the distance a 1:1 frame needs: the half-width it must show (about 7.4 units: the graph plus the labels on its nearer row) over tan(half the field of view)

/** Moves the camera back in narrow frames (a half-width window, a phone held sideways) so no step is cut off. */
function FitWidth() {
  const { camera, size } = useThree()
  useEffect(() => {
    camera.position.setLength(Math.max(DISTANCE, FIT / (size.width / size.height)))
  }, [camera, size.width, size.height])
  return null
}

/** The live agent graph in 3D: the one place this interface spends its boldness. */
export default function Graph3D({ shape, status, batches, retries, maxRetries }: GraphProps) {
  const lit = (n: string) => ['done', 'active', 'waiting'].includes(status[n] ?? 'idle')
  return (
    <Canvas camera={{ position: [0, 11.5, 7.2], fov: 33 }} dpr={[1, 2]} aria-label="Agent graph in 3D: steps light up as the agent works">
      <FitWidth />
      <ambientLight intensity={0.55} />
      <directionalLight position={[4, 8, 5]} intensity={1.1} />
      {drawable(shape.edges).map((e) => {
        const a = at(e.source)
        const b = at(e.target)
        return (
          <Line key={`${e.source}-${e.target}`} points={[a, b]} lineWidth={2} color={lit(e.source) && lit(e.target) ? EDGE_LIT : EDGE}
            dashed={e.conditional} dashSize={0.18} gapSize={0.14} />
        )
      })}
      {shape.nodes.filter((n) => POSITIONS[n]).map((n) => <Node key={n} name={n} status={status[n] ?? 'idle'} />)}
      <Batches batches={batches} />
      {retries > 0 && (
        <Html position={[at('broaden_search')[0], 0.6, at('broaden_search')[2] - 0.5]} center>
          <span className="whitespace-nowrap bg-marigold px-2.5 py-0.5 text-xs font-bold text-ink">retry {retries} of {maxRetries}</span>
        </Html>
      )}
      <OrbitControls enableZoom={false} enablePan={false} minPolarAngle={0.35} maxPolarAngle={1.15} minAzimuthAngle={-0.6} maxAzimuthAngle={0.6} />
    </Canvas>
  )
}
