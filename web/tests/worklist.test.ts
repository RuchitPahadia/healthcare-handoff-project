import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Handoff, HandoffEntry } from '../src/types/index.ts'
import { custodyView } from '../src/utils/custody.ts'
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
