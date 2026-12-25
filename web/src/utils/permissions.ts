// Which actions to offer. The server enforces the rules (app/domain/custody.py);
// this only hides buttons that would be refused.
import type { Handoff, HandoffItem, User } from '../types'

type Who = Pick<User, 'role' | 'ward'>

const anywhere = (user: Who) => user.role === 'doctor' || user.role === 'admin'

/** New patients and handoffs. A nurse or intern needs a ward for both. */
export const canCreateRecords = (user: Who) => anywhere(user) || !!user.ward

/** A nurse or intern may start a handoff only for a patient of their own ward. */
export const ownWardOnly = (user: Who) => !anywhere(user)

/** A shift handover is between two people of one ward, whatever their role. */
export const canStartShift = (user: Who) => !!user.ward

export const seesShifts = (user: Who) => !!user.ward || user.role === 'admin'

/** Only these may open a handoff; owning one of its tasks is not enough. */
export const mayOpen = (
  handoff: Pick<Handoff, 'created_by' | 'assigned_to' | 'responsible_id'>,
  user: Pick<User, 'id' | 'role'>,
) =>
  user.role === 'admin' ||
  [handoff.created_by, handoff.assigned_to, handoff.responsible_id].includes(user.id)

export function handoffPermissions(handoff: Handoff, user: User) {
  const sender = handoff.created_by === user.id
  const receiver = handoff.assigned_to === user.id
  const admin = user.role === 'admin'
  const participant = mayOpen(handoff, user)
  const { status } = handoff

  return {
    sender,
    receiver,
    admin,
    responsible: handoff.responsible_id === user.id,
    edit: sender && status === 'DRAFT',
    review: receiver && status === 'PENDING_REVIEW',
    override: receiver && (status === 'PENDING_REVIEW' || status === 'ESCALATED'),
    returnToSender: (sender || receiver) && status === 'PENDING_REVIEW',
    complete: participant && status === 'ACCEPTED',
    escalate: participant && (status === 'PENDING_REVIEW' || status === 'ACCEPTED'),
    resolve: participant && status === 'ESCALATED',
    // The sender does not ask themselves. A draft is not there to be asked about yet.
    ask: (receiver || handoff.responsible_id === user.id) && !sender && status !== 'DRAFT',
    // a receiver may not add to a draft: a replaced receiver must not keep access
    addItem: participant && ((status === 'DRAFT' && !receiver) || status === 'ACCEPTED'),
    reassign: admin && status !== 'COMPLETED',
  }
}

export type HandoffPermissions = ReturnType<typeof handoffPermissions>

export function itemPermissions(
  item: HandoffItem,
  /** The handoff of the task. */
  handoff: Pick<Handoff, 'status' | 'assigned_to'>,
  user: User,
) {
  const { status } = handoff
  const owner = item.owner_id === user.id
  const admin = user.role === 'admin'
  const done = item.status === 'COMPLETED'
  const is = (...allowed: Handoff['status'][]) => allowed.includes(status)

  return {
    work: (owner || admin) && is('ACCEPTED', 'ESCALATED'),
    decide:
      item.proposed_to === user.id &&
      item.transfer_state === 'PROPOSED' &&
      is('PENDING_REVIEW', 'ACCEPTED') &&
      // During review the decisions wait for the receiver's acceptance, so only they decide.
      (status !== 'PENDING_REVIEW' || handoff.assigned_to === user.id),
    reply: owner && item.transfer_state === 'QUERIED' && is('ACCEPTED'),
    propose:
      owner &&
      !done &&
      item.transfer_state !== 'PROPOSED' &&
      item.transfer_state !== 'QUERIED' &&
      is('ACCEPTED'),
    reassign: admin && !done && status !== 'COMPLETED',
  }
}
