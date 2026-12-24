import assert from 'node:assert/strict'
import { test } from 'node:test'
import { ageText, agoText, dueView, whenText } from '../src/utils/time.ts'

const now = new Date(2026, 11, 24, 18, 30).getTime()
const at = (day: number, hour: number, minute = 0, year = 2026, month = 11) =>
  new Date(year, month, day, hour, minute).toISOString()

test('a deadline says how near it is', () => {
  assert.deepEqual(dueView(at(24, 18, 5), now), { tone: 'late', text: '25 min late, was due at 18:05' })
  assert.deepEqual(dueView(at(23, 8), now), { tone: 'late', text: '34 h late, was due yesterday at 08:00' })
  assert.deepEqual(dueView(at(20, 8), now), { tone: 'late', text: '4 days late, was due 20 Dec at 08:00' })
  assert.deepEqual(dueView(at(24, 19, 10), now), { tone: 'soon', text: 'Due in 40 min, at 19:10' })
  assert.deepEqual(dueView(at(24, 21), now), { tone: 'later', text: 'Due today at 21:00' })
  assert.deepEqual(dueView(at(25, 8), now), { tone: 'later', text: 'Due tomorrow at 08:00' })
  assert.deepEqual(dueView(at(27, 10), now), { tone: 'later', text: 'Due 27 Dec at 10:00' })
})

test('the year is written when it is another one', () => {
  assert.equal(whenText(at(3, 9, 0, 2027, 0), now), '3 Jan 2027 at 09:00')
})

test('a time just past is at least one minute ago', () => {
  assert.equal(agoText(at(24, 18, 30), now), '1 min ago')
  assert.equal(agoText(at(24, 15, 30), now), '3 h ago')
})

test('age counts birthdays, and months for small children', () => {
  assert.equal(ageText('1958-03-12', now), '68 years')
  assert.equal(ageText('1958-12-25', now), '67 years')
  assert.equal(ageText('1958-12-24T00:00:00', now), '68 years')
  assert.equal(ageText('2026-01-31', now), '10 months')
  assert.equal(ageText('2026-11-24', now), '1 month')
  assert.equal(ageText(null, now), 'Age not recorded')
  assert.equal(ageText('2030-01-01', now), 'Age not recorded')
})
