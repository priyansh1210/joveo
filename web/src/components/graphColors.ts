import type { NodeStatus } from '../useRun'

// Colours on the dark panel: cream while running, lavender when done, marigold only for "waiting for you".
export const NODE_FILL: Record<NodeStatus, string> = {
  idle: '#6e655b',
  active: '#fffaf3',
  done: '#a99bff',
  waiting: '#eba52b',
  error: '#ee6a55',
}
export const EDGE = '#6e655b'
export const EDGE_LIT = '#d9cdbd'
export const LABEL_IDLE = '#b8ada0'
export const LABEL_LIT = '#fffaf3'
