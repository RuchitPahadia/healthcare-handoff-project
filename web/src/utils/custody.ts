// Who is responsible, in the words of the custody bar (DESIGN.md).
import type { Handoff } from '../types'
import { whenText } from './time.ts'

export type CustodyView =
  | { kind: 'halves'; holder: 'sender' | 'receiver'; sender: string; receiver: string }
  /** An admin moved responsibility to someone who is neither sender nor receiver. */
  | { kind: 'other'; label: string }

type Custody = Pick<
  Handoff,
  | 'status'
  | 'created_by'
  | 'assigned_to'
  | 'responsible_id'
  | 'accepted_at'
  | 'completed_at'
  | 'override'
>

/**
 * The present acceptance was an override. An override from before an escalation stays on
 * record after the receiver has accepted again; the server compares the times too.
 */
export const acceptedByOverride = ({
  override,
  accepted_at: acceptedAt,
}: Pick<Handoff, 'override' | 'accepted_at'>) =>
  !!override && !!acceptedAt && new Date(override.at) >= new Date(acceptedAt)

export function custodyView(handoff: Custody, now: number): CustodyView {
  const { status, responsible_id: holderId } = handoff
  const completed =
    status === 'COMPLETED'
      ? `Completed${handoff.completed_at ? ` ${whenText(handoff.completed_at, now)}` : ''}`
      : null

  if (holderId !== handoff.created_by && holderId !== handoff.assigned_to) {
    return { kind: 'other', label: completed ?? 'Responsible now, moved by an admin' }
  }

  if (holderId === handoff.assigned_to) {
    const since = handoff.accepted_at ? `, since ${whenText(handoff.accepted_at, now)}` : ''
    return {
      kind: 'halves',
      holder: 'receiver',
      sender: 'Handed over',
      receiver:
        completed ?? `Responsible now${acceptedByOverride(handoff) ? ', by emergency override' : since}`,
    }
  }

  const next = {
    DRAFT: 'Will receive this',
    PENDING_REVIEW: 'Takes over next',
    ESCALATED: 'Has not taken over',
    ACCEPTED: 'Not responsible',
    COMPLETED: 'Not responsible',
  }[status]
  return {
    kind: 'halves',
    holder: 'sender',
    sender: completed ?? 'Responsible now',
    receiver: next,
  }
}
