// What the handoff and patient lists ask the server for, read from the address.
import type { HandoffQuery, Page } from '../types'

export const FILTERS = [
  ['all', 'All'],
  ['waiting', 'Waiting for me'],
  ['sent', 'Sent by me'],
  ['escalated', 'Escalated'],
  ['completed', 'Completed'],
] as const

export type Filter = (typeof FILTERS)[number][0]
export type Sort = 'sickest' | 'newest'

export const FILTER_QUERY: Record<Filter, Pick<HandoffQuery, 'role' | 'status'>> = {
  all: {},
  waiting: { role: 'receiver', status: ['PENDING_REVIEW'] },
  // a draft has not been sent
  sent: { role: 'sender', status: ['PENDING_REVIEW', 'ACCEPTED', 'COMPLETED', 'ESCALATED'] },
  escalated: { status: ['ESCALATED'] },
  completed: { status: ['COMPLETED'] },
}

/** The server takes no longer search. */
export const MAX_SEARCH = 200

// All of these come from the address, where anything can be typed.
export const parseFilter = (value: string | null): Filter =>
  FILTERS.find(([filter]) => filter === value)?.[0] ?? 'all'

export const parseSort = (value: string | null): Sort =>
  value === 'newest' ? 'newest' : 'sickest'

export const parseSearch = (value: string | null) => (value ?? '').slice(0, MAX_SEARCH)

/** The start of the page asked for. It may be past the end of the list. */
export function askedOffset(value: string | null, size: number): number {
  const asked = Math.min(Math.max(0, Number(value) || 0), 1_000_000_000)
  return Math.floor(asked / size) * size
}

/** One page. Past the end, the last page there is: a list can shrink under an address. */
export async function pageAt<P extends Page<unknown>>(
  get: (offset: number) => Promise<P>,
  offset: number,
  size: number,
): Promise<P> {
  const page = await get(offset)
  if (offset === 0 || offset < page.total) return page
  return get(Math.max(0, Math.ceil(page.total / size) - 1) * size)
}
