// What the shift handover pages say, worked out from what the server sent.
import type { HandoffEntry, ShiftSession } from '../types/index.ts'
import { personName } from './people.ts'

/** How many patients one handover takes. */
export const MAX_PATIENTS = 60

type Draft = Pick<HandoffEntry, 'status' | 'returned' | 'created_by_email'>
/** `started` and `refused` stand in for the content where only that much of it is kept. */
type Entry = Pick<HandoffEntry, 'id' | 'status' | 'assigned_to'> &
  (
    | { started: boolean; refused: boolean }
    | (Draft & Pick<HandoffEntry, 'diagnosis_summary' | 'illness_severity'>)
  )
type People = Pick<ShiftSession, 'sender_id' | 'receiver_id'>

/** A draft somebody has started has a summary or a severity. */
export const isStarted = (handoff: Entry) =>
  'started' in handoff
    ? handoff.started
    : !!(handoff.diagnosis_summary || handoff.illness_severity)

/**
 * A draft that somebody else returned: nobody has to do anything more in this handover. The
 * server counts it as done. One that its sender pulled back is not: nobody has decided yet.
 */
export const isRefused = ({ status, returned, created_by_email }: Draft) =>
  status === 'DRAFT' &&
  !!returned &&
  !(returned.by_email && returned.by_email === created_by_email)

const refused = (handoff: Entry) =>
  'refused' in handoff ? handoff.refused : isRefused(handoff)

/**
 * The handoff to open next, or null: the first one after the open one in the order of
 * `items`, and from the top again after the last. The caller reads `items` anew, because a
 * severity that is set moves the patient.
 *
 * The sender gets drafts in three groups: those nobody has started, then the others still to
 * be sent, then those the receiver returned. Without the first group, a row that moved
 * up would put drafts just written after the open one again.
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
    const unsent = drafts.filter((h) => !refused(h))
    next = unsent.find((h) => !isStarted(h)) ?? unsent[0] ?? drafts[0]
  } else if (userId === receiver_id) {
    // Reassigned by an admin, it is no longer theirs to open.
    next = others.find((h) => h.status === 'PENDING_REVIEW' && h.assigned_to === userId)
  }
  return next?.id ?? null
}

type Named = Pick<HandoffEntry, 'patient_name' | 'patient_mrn'>

/** As a list says who is meant: two patients of one ward can share a name. */
export const patientText = ({ patient_name, patient_mrn }: Named) =>
  `${patient_name ?? 'Unknown patient'}${patient_mrn ? `, MRN ${patient_mrn}` : ''}`

/** Whole minutes since the start, until the end once it ended. */
export function minutesRunning(
  { started_at, ended_at }: Pick<ShiftSession, 'started_at' | 'ended_at'>,
  now: number,
): number {
  const until = ended_at ? Date.parse(ended_at) : now
  return Math.max(0, Math.floor((until - Date.parse(started_at)) / 60_000))
}

export function runningText(
  session: Pick<ShiftSession, 'started_at' | 'ended_at'>,
  now: number,
) {
  const minutes = minutesRunning(session, now)
  const hours = Math.floor(minutes / 60)
  const length = hours ? `${hours} h ${minutes % 60} min` : `${minutes} min`
  return `${session.ended_at ? 'Took' : 'Running for'} ${length}`
}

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

type Left = Pick<
  HandoffEntry,
  'id' | 'patient_name' | 'patient_mrn' | 'assigned_to_name' | keyof Draft
>

/** What a patient still needs before the handover can end, or '' if nothing. */
export function stillNeeds(handoff: Omit<Left, 'id' | keyof Named>): string {
  switch (handoff.status) {
    case 'DRAFT':
      if (isRefused(handoff)) return ''
      return handoff.returned
        ? 'Still a draft: its sender took it back before it was accepted'
        : 'Still a draft: it has not been sent'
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
      name: handoff ? patientText(handoff) : 'A patient not listed here',
      // The page was older than the refusal: say no more than is known.
      need: (handoff && stillNeeds(handoff)) || 'Not done yet: load the page again',
    }
  })
}
