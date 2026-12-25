import { useCallback } from 'react'
import { api } from '../api/client'
import type { Handoff, ShiftSessionPage } from '../types'
import { isRefused, isStarted } from '../utils/shift'
import { useResource } from './useResource'

/** Of a session, only what one handoff's page needs: no other patient's content. */
function slim(session: ShiftSessionPage, handoffId: string) {
  const { id, sender_id, receiver_id, started_at, ended_at, done, total } = session
  return {
    id,
    sender_id,
    receiver_id,
    started_at,
    ended_at,
    done,
    total,
    // False once it was taken out.
    holds: [...session.items, ...session.locked].some((h) => h.id === handoffId),
    items: session.items.map((h) => ({
      id: h.id,
      status: h.status,
      assigned_to: h.assigned_to,
      // Whether, not what or why.
      started: isStarted(h),
      refused: isRefused(h),
    })),
  }
}

export type Shift = ReturnType<typeof slim>

/** Where the arrow and the menu of a handoff in an open shift handover lead, else null. */
export const shiftPlace = (shift: Shift | null) =>
  shift?.holds && !shift.ended_at
    ? {
        section: '/shifts',
        back: { to: `/shifts/${shift.id}`, label: 'Shift handover' },
      }
    : null

/**
 * The shift handover of a handoff, or null: none, not yet read, or not for this user to
 * see. Read again when the status changes.
 */
export function useShift(handoff: Handoff | undefined): Shift | null {
  const id = handoff?.id
  const session = handoff?.session_id
  const status = handoff?.status
  const load = useCallback(async () => {
    if (!id || !session || !status) return null
    // Never away from the page: a draft may hold something typed.
    return slim(await api.getShiftSession(session, { keepPageOnLock: true }), id)
  }, [id, session, status])
  return useResource(load, { refresh: true }).data
}
