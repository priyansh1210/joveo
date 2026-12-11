import type { NodeStatus } from '../useRun'

// Colours on the navy instrument. Yellow is reserved for "waiting for you".
export const NODE_FILL: Record<NodeStatus, string> = {
  idle: '#3a5781',
  active: '#f3f5f7',
  done: '#6fb3a6',
  waiting: '#f2c230',
  error: '#d0606d',
}
export const EDGE = '#46628a'
export const EDGE_LIT = '#9fb4cc'
