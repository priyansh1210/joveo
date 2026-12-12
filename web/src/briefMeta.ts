import type { Outlook } from './api'

export const OUTLOOK: Record<Outlook, { colour: string; meaning: string }> = {
  Favourable: { colour: 'text-favourable border-favourable', meaning: 'Plenty of talent relative to demand; standard pay is competitive.' },
  Competitive: { colour: 'text-competitive border-competitive', meaning: 'Many employers chase the same profile; pay and ad quality matter.' },
  'Hard to fill': { colour: 'text-hard border-hard', meaning: 'Scarce talent or high demand; expect a long time-to-hire or premium pay.' },
}
export const BRIEF_TABS = ['', 'market', 'evidence'] as const
export type BriefTab = (typeof BRIEF_TABS)[number]
