import type { Handoff } from '../types'
import { acceptedByOverride } from './custody.ts'
import { personName } from './people.ts'

export interface Event {
  at: string
  text: string
}

/** What the server tells about the past of a handoff, oldest first. */
export function historyOf(handoff: Handoff): Event[] {
  const { returned, escalation, override } = handoff
  const receiver = personName(handoff.assigned_to_name)
  const events: (Event | null | undefined | false)[] = [
    { at: handoff.created_at, text: `Draft created by ${personName(handoff.created_by_name)}` },
    returned && { at: returned.at, text: `Returned to the sender by ${personName(returned.by_name)}` },
    escalation && {
      at: escalation.at,
      text: escalation.by_name
        ? `Escalated by ${personName(escalation.by_name)}`
        : 'Escalated automatically',
    },
    override && {
      at: override.at,
      text: `Accepted by ${receiver} with the emergency override`,
    },
    !!handoff.accepted_at &&
      !acceptedByOverride(handoff) && {
        at: handoff.accepted_at,
        text: `Accepted by ${receiver} after passing the check`,
      },
    !!handoff.completed_at && { at: handoff.completed_at, text: 'Completed' },
  ]
  return events.filter((e): e is Event => !!e).sort((a, b) => a.at.localeCompare(b.at))
}
