// Short, relative times for lists. The handoff page writes the full date
// (formatDateTime), because the receiver check asks for it in those words.
import type { MissedFacts } from '../types'

const MINUTE = 60_000
const HOUR = 60 * MINUTE
const DAY = 24 * HOUR

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

const two = (n: number) => String(n).padStart(2, '0')

const clock = (date: Date) => `${two(date.getHours())}:${two(date.getMinutes())}`

/** Calendar days from now to the date: 0 is today, 1 tomorrow, -1 yesterday. */
function daysAway(date: Date, now: Date) {
  const midnight = (d: Date) => Date.UTC(d.getFullYear(), d.getMonth(), d.getDate())
  return Math.round((midnight(date) - midnight(now)) / DAY)
}

function dayName(date: Date, now: Date) {
  const away = daysAway(date, now)
  if (away === 0) return 'today'
  if (away === 1) return 'tomorrow'
  if (away === -1) return 'yesterday'
  const year = date.getFullYear() === now.getFullYear() ? '' : ` ${date.getFullYear()}`
  return `${date.getDate()} ${MONTHS[date.getMonth()]}${year}`
}

/** "today at 18:05", "24 Dec at 18:05". */
export function whenText(value: string, now: number): string {
  const date = new Date(value)
  return `${dayName(date, new Date(now))} at ${clock(date)}`
}

/** "40 min", "5 h", "3 days". */
function span(ms: number) {
  if (ms < HOUR) return `${Math.max(1, Math.floor(ms / MINUTE))} min`
  if (ms < 2 * DAY) return `${Math.floor(ms / HOUR)} h`
  return `${Math.floor(ms / DAY)} days`
}

export const agoText = (value: string, now: number) => `${span(now - new Date(value).getTime())} ago`

export type DueTone = 'late' | 'soon' | 'later'

/** How near a deadline is, in words that make sense without the colour. */
export function dueView(value: string, now: number): { tone: DueTone; text: string } {
  const date = new Date(value)
  const left = date.getTime() - now
  if (left < 0) {
    const today = daysAway(date, new Date(now)) === 0
    const was = today ? `at ${clock(date)}` : whenText(value, now)
    return { tone: 'late', text: `${span(-left)} late, was due ${was}` }
  }
  if (left < HOUR) return { tone: 'soon', text: `Due in ${span(left)}, at ${clock(date)}` }
  return { tone: 'later', text: `Due ${whenText(value, now)}` }
}

/** Age from a date of birth, which has no time zone. Months below two years. */
export function ageText(birth: string | null, now: number): string {
  const match = birth && /^(\d{4})-(\d{2})-(\d{2})/.exec(birth)
  if (!match) return 'Age not recorded'
  const [year, month, day] = match.slice(1).map(Number)
  const today = new Date(now)
  const months =
    (today.getFullYear() - year) * 12 +
    (today.getMonth() + 1 - month) -
    (today.getDate() < day ? 1 : 0)
  if (months < 0) return 'Age not recorded'
  if (months < 24) return months === 1 ? '1 month' : `${months} months`
  return `${Math.floor(months / 12)} years`
}

/** "1 second", "48 seconds", "2 min 5 s". */
export function durationText(seconds: number): string {
  if (seconds < 60) return seconds === 1 ? '1 second' : `${seconds} seconds`
  const rest = seconds % 60
  return `${Math.floor(seconds / 60)} min${rest ? ` ${rest} s` : ''}`
}

/** How long checks take, for the sender. No one and no handoff is named. */
export function medianText({ checks, median_seconds: median }: MissedFacts['time']): string {
  if (median === null) return 'No check has been answered to the end yet, so there is no time to show.'
  const over = checks === 1 ? '1 check' : `${checks} checks`
  return `Median time for a check: ${durationText(median)}, over ${over}.`
}
