import type { Handoff, HandoffEntry, LockedHandoff, Severity } from '../types'

const RANK: Record<Severity, number> = { UNSTABLE: 0, WATCHER: 1, STABLE: 2 }

/** Unstable, watcher, stable, not recorded, then the nearest deadline. Completed ones come last. */
export function sickestFirst(a: Handoff, b: Handoff): number {
  const done = (h: Handoff) => (h.status === 'COMPLETED' ? 1 : 0)
  const rank = (h: Handoff) => (h.illness_severity ? RANK[h.illness_severity] : 3)
  const due = (h: Handoff) =>
    h.follow_up_deadline ? new Date(h.follow_up_deadline).getTime() : Number.MAX_SAFE_INTEGER
  return done(a) - done(b) || rank(a) - rank(b) || due(a) - due(b)
}

export const newestFirst = (a: Handoff, b: Handoff) => b.created_at.localeCompare(a.created_at)

/**
 * Handoffs hidden by an open check, apart from the rest. They always come first and are
 * never sorted, filtered, searched or counted: their place, or their absence, would say
 * something about the patient that the check may be asking.
 */
export function splitLocked(entries: HandoffEntry[]): { locked: LockedHandoff[]; open: Handoff[] } {
  const locked: LockedHandoff[] = []
  const open: Handoff[] = []
  for (const entry of entries) {
    if ('locked' in entry) locked.push(entry)
    else open.push(entry)
  }
  return { locked, open }
}
