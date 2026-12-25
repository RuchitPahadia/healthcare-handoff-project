import type { HandoffEntry, Severity } from '../types'

const RANK: Record<Severity, number> = { UNSTABLE: 0, WATCHER: 1, STABLE: 2 }

/**
 * Unstable, watcher, stable, not recorded, then the nearest deadline. Completed ones come last.
 * The server's `sort=urgent` is this order; a test there compares the two.
 */
export function sickestFirst(a: HandoffEntry, b: HandoffEntry): number {
  const done = (h: HandoffEntry) => (h.status === 'COMPLETED' ? 1 : 0)
  const rank = (h: HandoffEntry) => (h.illness_severity ? RANK[h.illness_severity] : 3)
  const due = (h: HandoffEntry) =>
    h.follow_up_deadline ? new Date(h.follow_up_deadline).getTime() : Number.MAX_SAFE_INTEGER
  return done(a) - done(b) || rank(a) - rank(b) || due(a) - due(b)
}

export const newestFirst = (a: HandoffEntry, b: HandoffEntry) => b.created_at.localeCompare(a.created_at)
