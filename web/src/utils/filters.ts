// Filtering, searching, sorting and paging of the handoff list, done in the browser.
// Locked entries never come here (utils/worklist.ts, splitLocked).
import type { Handoff } from '../types'
import { newestFirst, sickestFirst } from './worklist.ts'

export const FILTERS = [
  ['all', 'All'],
  ['waiting', 'Waiting for me'],
  ['sent', 'Sent by me'],
  ['escalated', 'Escalated'],
  ['completed', 'Completed'],
] as const

export type Filter = (typeof FILTERS)[number][0]
export type Sort = 'sickest' | 'newest'

// Both come from the address, where anything can be typed.
export const parseFilter = (value: string | null): Filter =>
  FILTERS.find(([filter]) => filter === value)?.[0] ?? 'all'

export const parseSort = (value: string | null): Sort =>
  value === 'newest' ? 'newest' : 'sickest'

const matches: Record<Filter, (h: Handoff, userId: string) => boolean> = {
  all: () => true,
  waiting: (h, userId) => h.status === 'PENDING_REVIEW' && h.assigned_to === userId,
  sent: (h, userId) => h.status !== 'DRAFT' && h.created_by === userId,
  escalated: (h) => h.status === 'ESCALATED',
  completed: (h) => h.status === 'COMPLETED',
}

export function filterHandoffs(
  handoffs: Handoff[],
  { filter, q, sort }: { filter: Filter; q: string; sort: Sort },
  userId: string,
): Handoff[] {
  const wanted = q.trim().toLowerCase()
  return handoffs
    .filter(
      (h) =>
        matches[filter](h, userId) &&
        (!wanted || (h.patient_name ?? '').toLowerCase().includes(wanted)),
    )
    .sort(sort === 'newest' ? newestFirst : sickestFirst)
}

/** The start of a page that exists: the list can shrink under an address. */
export function pageOffset(value: string | null, total: number, size: number): number {
  const asked = Math.max(0, Math.floor(Number(value) || 0))
  const last = Math.max(0, Math.ceil(total / size) - 1)
  return Math.min(Math.floor(asked / size), last) * size
}
