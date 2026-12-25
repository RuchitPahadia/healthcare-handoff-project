import assert from 'node:assert/strict'
import { test } from 'node:test'
import { clock, puzzle } from '../src/study/puzzles.ts'

/** A repeatable source of numbers. */
function numbers(seed: number) {
  let state = seed
  return () => (state = (state * 16807) % 2147483647) / 2147483647
}

test('every puzzle has the answer that its text asks for', () => {
  const random = numbers(7)
  const kinds = new Set<string>()
  for (let i = 0; i < 500; i++) {
    const { text, answer } = puzzle(random)
    const given = text.match(/\d+/g)!.map(Number)
    if (text.startsWith('Which number')) {
      kinds.add('row')
      const steps = given.slice(1).map((n, j) => n - given[j])
      const last = steps[2] + (steps[2] - steps[1])
      assert.equal(answer, given[3] + last)
      assert.equal(steps[1] - steps[0], steps[2] - steps[1])
    } else {
      kinds.add('sum')
      assert.equal(answer, given[0] + given[1] - given[2])
    }
    assert.ok(answer > 0)
  }
  assert.equal(kinds.size, 2)
})

test('the time left is written in minutes and seconds', () => {
  assert.equal(clock(300), '5 min 00 s')
  assert.equal(clock(65), '1 min 05 s')
  assert.equal(clock(9), '0 min 09 s')
})
