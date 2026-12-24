import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  askedOffset, FILTER_QUERY, pageAt, parseFilter, parseSearch, parseSort,
} from '../src/utils/filters.ts'

test('each filter asks for its own handoffs, and drafts are not sent', () => {
  assert.deepEqual(FILTER_QUERY.all, {})
  assert.deepEqual(FILTER_QUERY.waiting, { role: 'receiver', status: ['PENDING_REVIEW'] })
  assert.equal(FILTER_QUERY.sent.role, 'sender')
  assert.deepEqual(
    FILTER_QUERY.sent.status,
    ['PENDING_REVIEW', 'ACCEPTED', 'COMPLETED', 'ESCALATED'],
  )
  assert.deepEqual(FILTER_QUERY.escalated, { status: ['ESCALATED'] })
  assert.deepEqual(FILTER_QUERY.completed, { status: ['COMPLETED'] })
})

test('what the address says is checked', () => {
  assert.equal(parseFilter('sent'), 'sent')
  assert.equal(parseFilter('nonsense'), 'all')
  assert.equal(parseSort(null), 'sickest')
  assert.equal(parseSearch(null), '')
  assert.equal(parseSearch('x'.repeat(250)).length, 200)
  assert.equal(askedOffset('50', 25), 50)
  assert.equal(askedOffset('60', 25), 50)
  assert.equal(askedOffset('-5', 25), 0)
  assert.equal(askedOffset('abc', 25), 0)
  assert.equal(askedOffset('1e300', 25), 1_000_000_000)
})

test('an offset past the end goes to the last page that exists', async () => {
  const ask = async (offset: number, total: number) => {
    const asked: number[] = []
    const page = await pageAt(
      async (at) => {
        asked.push(at)
        return { total, limit: 25, offset: at, items: [] }
      },
      offset,
      25,
    )
    return [page.offset, asked]
  }
  assert.deepEqual(await ask(25, 60), [25, [25]])
  assert.deepEqual(await ask(100, 60), [50, [100, 50]])
  assert.deepEqual(await ask(50, 50), [25, [50, 25]])
  assert.deepEqual(await ask(25, 0), [0, [25, 0]])
  assert.deepEqual(await ask(0, 0), [0, [0]])
})
