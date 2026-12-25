// What the shift handover pages say, worked out from what the server sent.
import type { HandoffEntry, ShiftSession } from '../types/index.ts'
import { personName } from './people.ts'

/** How many patients one handover takes. */
export const MAX_PATIENTS = 60

type Entry = Pick<HandoffEntry, 'id' | 'status' | 'returned' | 'assigned_to'>
type People = Pick<ShiftSession, 'sender_id' | 'receiver_id'>

/**
 * The handoff to open next, or null: the first one after the open one in the order of
 * `items`, and from the top again after the last. The caller reads `items` anew, because a
 * severity that is set moves the patient. A draft that was never sent is one that was never
 * returned.
 */
export function nextPatient(
  { sender_id, receiver_id, items }: People & { items: Entry[] },
  userId: string,
  openId?: string,
): string | null {
  const open = items.findIndex((h) => h.id === openId)
  const others = [...items.slice(open + 1), ...items.slice(0, Math.max(open, 0))]
  let next: Entry | undefined
  if (userId === sender_id) {
    const drafts = others.filter((h) => h.status === 'DRAFT')
    next = drafts.find((h) => !h.returned) ?? drafts[0]
  } else if (userId === receiver_id) {
    // Reassigned by an admin, it is no longer theirs to open.
    next = others.find((h) => h.status === 'PENDING_REVIEW' && h.assigned_to === userId)
  }
  return next?.id ?? null
}

/** Whole minutes since the start, until the end once it ended. */
export function minutesRunning(
  { started_at, ended_at }: Pick<ShiftSession, 'started_at' | 'ended_at'>,
  now: number,
): number {
  const until = ended_at ? Date.parse(ended_at) : now
  return Math.max(0, Math.floor((until - Date.parse(started_at)) / 60_000))
}

export const runningText = (
  session: Pick<ShiftSession, 'started_at' | 'ended_at'>,
  now: number,
) => `${session.ended_at ? 'Took' : 'Running for'} ${minutesRunning(session, now)} min`

export const progressText = ({ done, total }: Pick<ShiftSession, 'done' | 'total'>) =>
  `${done} of ${total} done`

/** The people other than the user. */
export function withText(
  session: People & Pick<ShiftSession, 'sender_name' | 'receiver_name'>,
  userId: string,
): string {
  const from = personName(session.sender_name)
  const to = personName(session.receiver_name)
  if (userId === session.sender_id) return `To ${to}`
  if (userId === session.receiver_id) return `From ${from}`
  return `From ${from} to ${to}`
}

type Left = Pick<HandoffEntry, 'id' | 'patient_name' | 'status' | 'returned' | 'assigned_to_name'>

/** What a patient still needs before the handover can end, or '' if nothing. */
export function stillNeeds(handoff: Omit<Left, 'id' | 'patient_name'>): string {
  switch (handoff.status) {
    case 'DRAFT':
      return handoff.returned ? '' : 'Still a draft: it has not been sent'
    case 'PENDING_REVIEW':
      return `Waiting for ${personName(handoff.assigned_to_name)} to accept or return it`
    case 'ESCALATED':
      return 'Escalated: the escalation has to be resolved, or an override used'
    default:
      return ''
  }
}

export const leftText = (count: number) =>
  count === 1 ? '1 patient is left.' : `${count} patients are left.`

/** The patients the server named when it refused to end, and what each still needs. */
export function leftToDo(items: Left[], ids: string[]) {
  return ids.map((id) => {
    const handoff = items.find((h) => h.id === id)
    return {
      id,
      name: handoff ? (handoff.patient_name ?? 'Unknown patient') : 'A patient not listed here',
      // The page was older than the refusal: say no more than is known.
      need: (handoff && stillNeeds(handoff)) || 'Not done yet: load the page again',
    }
  })
}
