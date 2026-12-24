import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { HistoryEntry } from '../src/types/index.ts'
import { historyText } from '../src/utils/history.ts'
import { durationText, medianText } from '../src/utils/time.ts'

test('a duration is written in seconds, then minutes', () => {
  assert.deepEqual([0, 1, 48, 60, 125, 3725].map(durationText), [
    '0 seconds',
    '1 second',
    '48 seconds',
    '1 min',
    '2 min 5 s',
    '62 min 5 s',
  ])
})

test('the history says how long a finished check took, and nothing without a time', () => {
  const entry = (seconds: number | null): HistoryEntry => ({
    at: '2026-12-25T08:00:00Z', event: 'CHECK_PASSED', by_name: 'Sunita Pawar', to_name: null,
    seconds,
  })
  assert.equal(historyText(entry(48)), 'Check passed by Sunita Pawar, took 48 seconds')
  assert.equal(historyText(entry(0)), 'Check passed by Sunita Pawar, took 0 seconds')
  assert.equal(historyText(entry(null)), 'Check passed by Sunita Pawar')
})

test('the median is a sentence, also without any check', () => {
  assert.equal(
    medianText({ checks: 12, median_seconds: 42 }),
    'Median time for a check: 42 seconds, over 12 checks.',
  )
  assert.equal(
    medianText({ checks: 1, median_seconds: 125 }),
    'Median time for a check: 2 min 5 s, over 1 check.',
  )
  assert.match(medianText({ checks: 0, median_seconds: null }), /^No check /)
})
