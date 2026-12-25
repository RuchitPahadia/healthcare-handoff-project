// Number puzzles for the break. They have nothing to do with a patient, and nothing of them
// is stored or sent: they only keep the head busy.

export interface Puzzle {
  text: string
  answer: number
}

const between = (random: () => number, low: number, high: number) =>
  low + Math.floor(random() * (high - low + 1))

function row(random: () => number): Puzzle {
  const first = between(random, 1, 20)
  const step = between(random, 2, 9)
  const growing = random() < 0.5 ? 0 : 1
  const numbers = [first]
  for (let i = 0; i < 4; i++) numbers.push(numbers[i] + step + growing * i)
  return { text: `Which number comes next? ${numbers.slice(0, 4).join(', ')}`, answer: numbers[4] }
}

function sum(random: () => number): Puzzle {
  const [a, b] = [between(random, 12, 60), between(random, 12, 60)]
  const c = between(random, 3, 11)
  return { text: `${a} plus ${b} minus ${c}`, answer: a + b - c }
}

export const puzzle = (random: () => number = Math.random): Puzzle =>
  random() < 0.5 ? row(random) : sum(random)

/** "4 min 05 s". */
export function clock(seconds: number): string {
  const minutes = Math.floor(seconds / 60)
  return `${minutes} min ${String(seconds % 60).padStart(2, '0')} s`
}
