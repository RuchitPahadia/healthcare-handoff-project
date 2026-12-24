import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Handoff, HandoffEntry, HandoffItem, HistoryEvent, User } from '../src/types/index.ts'
import { acceptedByOverride, custodyView } from '../src/utils/custody.ts'
import { historyText } from '../src/utils/history.ts'
import { itemPermissions } from '../src/utils/permissions.ts'
import { sickestFirst, splitLocked } from '../src/utils/worklist.ts'

const handoff = (id: string, rest: Partial<Handoff>) =>
  ({ id, status: 'PENDING_REVIEW', illness_severity: null, follow_up_deadline: null, ...rest }) as Handoff

test('sickest first, then the nearest deadline, completed ones last', () => {
  const list = [
    handoff('done', { status: 'COMPLETED', illness_severity: 'UNSTABLE' }),
    handoff('none', {}),
    handoff('stable', { illness_severity: 'STABLE' }),
    handoff('unstable later', { illness_severity: 'UNSTABLE', follow_up_deadline: '2026-12-26T00:00:00Z' }),
    handoff('unstable soon', { illness_severity: 'UNSTABLE', follow_up_deadline: '2026-12-25T00:00:00Z' }),
    handoff('unstable, no date', { illness_severity: 'UNSTABLE' }),
    handoff('watcher', { illness_severity: 'WATCHER' }),
  ]
  assert.deepEqual(
    list.sort(sickestFirst).map((h) => h.id),
    ['unstable soon', 'unstable later', 'unstable, no date', 'watcher', 'stable', 'none', 'done'],
  )
})

test('locked handoffs are kept apart, in the order they came', () => {
  const entries = [
    handoff('a', {}),
    { id: 'b', locked: true, check_id: 'c1' },
    { id: 'c', locked: true, check_id: 'c2' },
  ] as HandoffEntry[]
  const { locked, open } = splitLocked(entries)
  assert.deepEqual([locked.map((e) => e.id), open.map((e) => e.id)], [['b', 'c'], ['a']])
})

test('the custody bar fills the half of whoever is responsible', () => {
  const now = new Date(2026, 11, 24, 20, 0).getTime()
  const at = (hour: number, minute: number) => new Date(2026, 11, 24, hour, minute).toISOString()
  const base = {
    created_by: 's', assigned_to: 'r', responsible_id: 's',
    accepted_at: null, completed_at: null, override: null,
  }
  const view = (rest: object) => custodyView({ ...base, status: 'DRAFT', ...rest }, now)
  const override = { reason: 'x', at: at(18, 42), skipped: [] }

  assert.deepEqual(view({}), {
    kind: 'halves', holder: 'sender', sender: 'Responsible now', receiver: 'Will receive this',
  })
  assert.deepEqual(view({ status: 'PENDING_REVIEW' }), {
    kind: 'halves', holder: 'sender', sender: 'Responsible now', receiver: 'Takes over next',
  })
  assert.deepEqual(view({ status: 'ACCEPTED', responsible_id: 'r', accepted_at: at(18, 42) }), {
    kind: 'halves', holder: 'receiver', sender: 'Handed over',
    receiver: 'Responsible now, since today at 18:42',
  })
  assert.deepEqual(view({ status: 'ACCEPTED', responsible_id: 'r', accepted_at: at(18, 42), override }), {
    kind: 'halves', holder: 'receiver', sender: 'Handed over',
    receiver: 'Responsible now, by emergency override',
  })
  // Escalated while waiting: the sender still has the patient.
  assert.equal((view({ status: 'ESCALATED' }) as { holder: string }).holder, 'sender')
  assert.equal((view({ status: 'ESCALATED', responsible_id: 'r' }) as { holder: string }).holder, 'receiver')
  assert.deepEqual(view({ status: 'COMPLETED', responsible_id: 'r', completed_at: at(19, 10) }), {
    kind: 'halves', holder: 'receiver', sender: 'Handed over', receiver: 'Completed today at 19:10',
  })
  assert.deepEqual(view({ status: 'ACCEPTED', responsible_id: 'x' }), {
    kind: 'other', label: 'Responsible now, moved by an admin',
  })
})

test('an override from before an escalation is not the present acceptance', () => {
  const handoff = {
    accepted_at: '2026-12-24T10:00:00+00:00',
    override: { at: '2026-12-24T10:00:00+00:00' },
  } as Handoff

  assert.equal(acceptedByOverride(handoff), true)
  const again = { ...handoff, accepted_at: '2026-12-24T12:00:00+00:00' }
  assert.equal(acceptedByOverride(again), false)
  assert.equal(acceptedByOverride({ ...handoff, accepted_at: null }), false)
})

test('each event of the history has its own words', () => {
  const entry = (event: HistoryEvent, by: string | null = 'a', to: string | null = null) =>
    historyText({ at: '2026-12-24T08:00:00Z', event, by_name: by, to_name: to })

  assert.deepEqual(
    (
      [
        'CREATED',
        'SENT',
        'RETURNED',
        'CHECK_FAILED',
        'CHECK_PASSED',
        'ACCEPTED',
        'ACCEPTED_BY_OVERRIDE',
        'ESCALATED',
        'ESCALATION_RESOLVED',
        'COMPLETED',
      ] as const
    ).map((event) => entry(event)),
    [
      'Draft created by a',
      'Sent by a',
      'Returned to the sender by a',
      'Check not passed by a',
      'Check passed by a',
      'Accepted by a after passing the check',
      'Accepted by a with the emergency override',
      'Escalated by a',
      'Escalation resolved by a',
      'Completed by a',
    ],
  )
  assert.equal(entry('REASSIGNED', 'a', 'b'), 'Responsibility moved to b by a')
  assert.equal(entry('ESCALATED', null), 'Escalated automatically')
})

test('during review only the receiver decides a task', () => {
  const item = { proposed_to: 'sender', transfer_state: 'PROPOSED', owner_id: 'receiver' }
  const decide = (status: string) =>
    itemPermissions(
      item as HandoffItem,
      { status, assigned_to: 'receiver' } as Handoff,
      { id: 'sender', role: 'doctor' } as User,
    ).decide
  assert.equal(decide('PENDING_REVIEW'), false)
  assert.equal(decide('ACCEPTED'), true)
})
