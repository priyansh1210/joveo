import type { Outlook } from './api'

// The colour marks the outlook as a border or a fill; the label itself is always ink, so it stays readable.
export const OUTLOOK: Record<Outlook, { border: string; fill: string }> = {
  Favourable: { border: 'border-favourable', fill: 'bg-favourable' },
  Competitive: { border: 'border-competitive', fill: 'bg-competitive' },
  'Hard to fill': { border: 'border-hard', fill: 'bg-hard' },
}
export const BRIEF_TABS = ['', 'market', 'evidence'] as const
export type BriefTab = (typeof BRIEF_TABS)[number]
