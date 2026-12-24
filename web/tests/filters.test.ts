import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Handoff } from '../src/types/index.ts'
import {
  filterHandoffs, pageOffset, parseFilter, parseSort, type Filter,
} from '../src/utils/filters.ts'

const handoff = (id: string, rest: Partial<Handoff>) =>
  ({
    id, patient_name: id, status: 'PENDING_REVIEW', illness_severity: null,
    follow_up_deadline: null, created_by: 's', assigned_to: 'r', created_at: '2026-12-01', ...rest,
  }) as Handoff

const list = [
  handoff('Asha', { assigned_to: 'me', created_at: '2026-12-02' }),
  handoff('Ravi', { created_by: 'me', illness_severity: 'UNSTABLE' }),
  handoff('Meena', { created_by: 'me', status: 'DRAFT' }),
  handoff('Sunil', { status: 'ESCALATED', illness_severity: 'WATCHER' }),
  handoff('Kavita', { status: 'COMPLETED', created_at: '2026-12-03' }),
]

const ids = (filter: Filter, q = '', sort: 'sickest' | 'newest' = 'sickest') =>
  filterHandoffs(list, { filter, q, sort }, 'me').map((h) => h.id)

test('each filter keeps its own handoffs, and drafts are not sent', () => {
  assert.deepEqual(ids('waiting'), ['Asha'])
  assert.deepEqual(ids('sent'), ['Ravi'])
  assert.deepEqual(ids('escalated'), ['Sunil'])
  assert.deepEqual(ids('completed'), ['Kavita'])
})

test('sickest first or newest first, searched by patient name', () => {
  assert.deepEqual(ids('all'), ['Ravi', 'Sunil', 'Asha', 'Meena', 'Kavita'])
  assert.deepEqual(ids('all', '', 'newest').slice(0, 2), ['Kavita', 'Asha'])
  assert.deepEqual(ids('all', '  vi '), ['Ravi', 'Kavita'])
  assert.equal(list[0].id, 'Asha')
})

test('what the address says is checked', () => {
  assert.equal(parseFilter('sent'), 'sent')
  assert.equal(parseFilter('nonsense'), 'all')
  assert.equal(parseSort(null), 'sickest')
  assert.equal(pageOffset('50', 60, 25), 50)
  assert.equal(pageOffset('50', 30, 25), 25)
  assert.equal(pageOffset('-5', 30, 25), 0)
  assert.equal(pageOffset('abc', 0, 25), 0)
})
