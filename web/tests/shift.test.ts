import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { HandoffEntry } from '../src/types/index.ts'
import {
  leftText,
  leftToDo,
  minutesRunning,
  nextPatient,
  progressText,
  runningText,
  isRefused,
  stillNeeds,
  withText,
} from '../src/utils/shift.ts'

const entry = (id: string, more: Partial<HandoffEntry> = {}) =>
  ({ id, status: 'DRAFT', assigned_to: 'r', assigned_to_name: 'Rita', ...more }) as HandoffEntry
const returned = { reason: 'Wrong dose', at: '', by_email: null, by_name: null }
/** Sent, and then taken back by the sender: the receiver has decided nothing. */
const pulledBack = {
  created_by_email: 's@example.org',
  returned: { ...returned, by_email: 's@example.org' },
}
const session = (items: HandoffEntry[]) => ({ sender_id: 's', receiver_id: 'r', items })

test('the sender gets the first draft never sent, then the first returned one', () => {
  const items = [
    entry('a', { returned }),
    entry('b', { status: 'PENDING_REVIEW' }),
    entry('c'),
    entry('d'),
  ]
  assert.equal(nextPatient(session(items), 's'), 'c')
  assert.equal(nextPatient(session(items), 's', 'c'), 'd')
  assert.equal(nextPatient(session(items.slice(0, 2)), 's'), 'a')
  assert.equal(nextPatient(session(items.slice(0, 2)), 's', 'a'), null)
})

test('a draft its sender pulled back is not done, and comes with those to send', () => {
  const items = [entry('a', { returned }), entry('b', pulledBack)]
  assert.equal(isRefused(items[0]), true)
  assert.equal(isRefused(items[1]), false)
  assert.equal(nextPatient(session(items), 's'), 'b')
  assert.match(stillNeeds(items[1]), /^Still a draft: its sender took it back/)
  // Sent again after a refusal, it waits like any other.
  assert.equal(isRefused(entry('a', { status: 'PENDING_REVIEW' })), false)
})

test('a severity that moves the row does not change what is left', () => {
  // The open one was third; its severity put it first. Its old place says nothing.
  const items = [entry('c'), entry('a', { status: 'PENDING_REVIEW' }), entry('b')]
  assert.equal(nextPatient(session(items), 's', 'c'), 'b')
  assert.equal(nextPatient(session([entry('b'), entry('c')]), 's', 'c'), 'b')
})

test('the receiver gets the first one waiting for them', () => {
  const items = [
    entry('a'),
    entry('b', { status: 'ACCEPTED' }),
    entry('c', { status: 'PENDING_REVIEW', assigned_to: 'x' }),
    entry('d', { status: 'PENDING_REVIEW' }),
    entry('e', { status: 'PENDING_REVIEW' }),
  ]
  assert.equal(nextPatient(session(items), 'r'), 'd')
  assert.equal(nextPatient(session(items), 'r', 'd'), 'e')
  assert.equal(nextPatient(session(items.slice(0, 3)), 'r'), null)
})

test('nothing is next for anybody else, or when nothing is left', () => {
  assert.equal(nextPatient(session([entry('a')]), 'admin'), null)
  assert.equal(nextPatient(session([]), 's'), null)
})

test('the running time counts whole minutes and stops at the end', () => {
  const started_at = '2026-12-25T08:00:00Z'
  const now = Date.parse('2026-12-25T10:05:59Z')
  assert.equal(minutesRunning({ started_at, ended_at: null }, now), 125)
  assert.equal(minutesRunning({ started_at, ended_at: '2026-12-25T08:41:00Z' }, now), 41)
  // A clock that is behind the server's.
  assert.equal(minutesRunning({ started_at, ended_at: null }, Date.parse(started_at) - 5000), 0)
  assert.equal(runningText({ started_at, ended_at: null }, now), 'Running for 2 h 5 min')
  assert.equal(runningText({ started_at, ended_at: '2026-12-25T09:00:00Z' }, now), 'Took 1 h 0 min')
  assert.equal(runningText({ started_at, ended_at: '2026-12-25T08:41:00Z' }, now), 'Took 41 min')
  assert.equal(progressText({ done: 7, total: 20 }), '7 of 20 done')
})

test('the other person is named', () => {
  const people = { sender_id: 's', receiver_id: 'r', sender_name: 'Sam', receiver_name: 'Rita' }
  assert.equal(withText(people, 's'), 'To Rita')
  assert.equal(withText(people, 'r'), 'From Sam')
  assert.equal(withText(people, 'admin'), 'From Sam to Rita')
})

test('what each patient still needs', () => {
  assert.equal(stillNeeds(entry('a')), 'Still a draft: it has not been sent')
  assert.equal(stillNeeds(entry('a', { returned })), '')
  assert.equal(
    stillNeeds(entry('a', { status: 'PENDING_REVIEW' })),
    'Waiting for Rita to accept or return it',
  )
  assert.match(stillNeeds(entry('a', { status: 'ESCALATED' })), /^Escalated/)
  assert.equal(stillNeeds(entry('a', { status: 'ACCEPTED' })), '')
  assert.equal(stillNeeds(entry('a', { status: 'COMPLETED' })), '')
})

test('the texts of what is left', () => {
  assert.equal(leftText(1), '1 patient is left.')
  assert.equal(leftText(3), '3 patients are left.')
  const items = [entry('a', { patient_name: 'Ann' })]
  assert.deepEqual(leftToDo(items, ['a', 'z']), [
    { id: 'a', name: 'Ann', need: 'Still a draft: it has not been sent' },
    { id: 'z', name: 'A patient not listed here', need: 'Not done yet: load the page again' },
  ])
})

test('going on without sending or accepting reaches everybody, not only the first two', () => {
  const drafts = [entry('a'), entry('b'), entry('c')]
  const waiting = drafts.map((h) => ({ ...h, status: 'PENDING_REVIEW' as const }))
  for (const [items, who] of [
    [drafts, 's'],
    [waiting, 'r'],
  ] as const) {
    assert.equal(nextPatient(session([...items]), who, 'a'), 'b')
    assert.equal(nextPatient(session([...items]), who, 'b'), 'c')
    assert.equal(nextPatient(session([...items]), who, 'c'), 'a')
  }
})

test('the sender reaches every draft once while severities move the rows', () => {
  const rank = { UNSTABLE: 0, WATCHER: 1, STABLE: 2 }
  let items = ['a', 'b', 'c', 'd', 'e'].map((id) =>
    entry(id, { diagnosis_summary: '', illness_severity: null }),
  )
  const visited = [nextPatient(session(items), 's')!]
  for (const severity of ['STABLE', 'WATCHER', 'UNSTABLE', 'STABLE'] as const) {
    const open = visited.at(-1)!
    items = items
      .map((h) => (h.id === open ? { ...h, illness_severity: severity } : h))
      .sort((x, y) => (rank[x.illness_severity!] ?? 3) - (rank[y.illness_severity!] ?? 3))
    visited.push(nextPatient(session(items), 's', open)!)
  }
  assert.equal(new Set(visited).size, 5, visited.join())
})

test('a draft nobody has started comes before one that has something in it', () => {
  const items = [
    entry('open', { diagnosis_summary: 'x' }),
    entry('severity', { illness_severity: 'STABLE' }),
    entry('summary', { diagnosis_summary: 'x' }),
    entry('empty', { diagnosis_summary: '', illness_severity: null }),
    entry('back', { returned, diagnosis_summary: 'x' }),
  ]
  assert.equal(nextPatient(session(items), 's', 'open'), 'empty')
  const written = items.filter((h) => h.id !== 'empty')
  assert.equal(nextPatient(session(written), 's', 'open'), 'severity')
})
