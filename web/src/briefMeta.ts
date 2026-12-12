import type { Outlook } from './api'

// The colour marks the outlook as a border or a fill; the label itself is always ink, so it stays readable.
export const OUTLOOK: Record<Outlook, { border: string; fill: string; meaning: string }> = {
  Favourable: { border: 'border-favourable', fill: 'bg-favourable', meaning: 'Plenty of talent relative to demand; standard pay is competitive.' },
  Competitive: { border: 'border-competitive', fill: 'bg-competitive', meaning: 'Many employers chase the same profile; pay and ad quality matter.' },
  'Hard to fill': { border: 'border-hard', fill: 'bg-hard', meaning: 'Scarce talent or high demand; expect a long time-to-hire or premium pay.' },
}
export const BRIEF_TABS = ['', 'market', 'evidence'] as const
export type BriefTab = (typeof BRIEF_TABS)[number]
