// What the home page and the task page list, picked from what was loaded.
import type { HandoffList, LockedHandoff, MyTask, MyTasks, UnopenedTask, User } from '../types'
import { mayOpen } from './permissions.ts'
import { newestFirst, sickestFirst } from './worklist.ts'

const SOON_MS = 12 * 60 * 60_000

/** The home page's four answers. */
export interface HomeData {
  /** Sent to the user and not accepted, the most urgent first. */
  waiting: HandoffList
  escalated: HandoffList
  /** Written by the user: drafts, and sent ones not yet accepted. */
  mine: HandoffList
  tasks: MyTasks
}

/** A row for one open check, which may hide several handoffs of the patient. */
export type LockedCheck = LockedHandoff & { handoffs: number }

/** One row for each check, however many lists named each of its handoffs. */
export function lockedChecks(locked: LockedHandoff[]): LockedCheck[] {
  const rows = new Map<string, LockedCheck>()
  for (const entry of new Map(locked.map((e) => [e.id, e])).values()) {
    const row = rows.get(entry.check_id)
    if (row) row.handoffs++
    else rows.set(entry.check_id, { ...entry, handoffs: 1 })
  }
  return [...rows.values()]
}

/** The tasks of one handoff that the user has to open first. */
export type UnopenedTasks = UnopenedTask & { tasks: number }

function splitTasks(entries: (MyTask | LockedHandoff | UnopenedTask)[]) {
  const locked: LockedHandoff[] = []
  const unopened = new Map<string, UnopenedTasks>()
  const open: MyTask[] = []
  for (const entry of entries) {
    if ('locked' in entry) locked.push(entry)
    else if ('unopened' in entry) {
      const row = unopened.get(entry.handoff_id)
      if (row) row.tasks++
      else unopened.set(entry.handoff_id, { ...entry, tasks: 1 })
    } else if (entry.status !== 'COMPLETED') open.push(entry)
  }
  return { locked, unopened: [...unopened.values()], open }
}

const due = (task: MyTask) =>
  task.due_date ? new Date(task.due_date).getTime() : Number.MAX_SAFE_INTEGER

const byDue = (a: MyTask, b: MyTask) => due(a) - due(b)

/** How many there are, if not all of them came; 0 if they did. */
const cutOff = (list: HandoffList) => (list.total > list.items.length ? list.total : 0)

export function homeView(data: HomeData, user: Pick<User, 'id' | 'role'>, now: number) {
  const { waiting, escalated, mine } = data
  const owned = splitTasks(data.tasks.owned)
  const proposed = splitTasks(data.tasks.proposed)
  const drafts = mine.items.filter((h) => h.status === 'DRAFT')

  return {
    locked: lockedChecks(
      [waiting, escalated, mine, owned, proposed].flatMap((list) => list.locked),
    ),
    waiting: waiting.items.toSorted(sickestFirst),
    unopened: owned.unopened,
    // The server's list also has handoffs where the user only owns a task.
    escalated: escalated.items.filter((h) => mayOpen(h, user)).sort(sickestFirst),
    tasks: owned.open
      .filter((task) => due(task) <= now + SOON_MS)
      .sort(byDue)
      .map((task) => ({
        task,
        overdue: due(task) < now,
        // No task can be worked on before its handoff is accepted.
        workable: task.handoff_status === 'ACCEPTED' || task.handoff_status === 'ESCALATED',
      })),
    returned: drafts.filter((h) => h.returned).sort(sickestFirst),
    sent: mine.items.filter((h) => h.status === 'PENDING_REVIEW').sort(sickestFirst),
    drafts: drafts.filter((h) => !h.returned).sort(newestFirst),
    // Those about a locked handoff are left out by the server.
    questions: data.tasks.questions,
    more: { waiting: cutOff(waiting), escalated: cutOff(escalated), mine: cutOff(mine) },
  }
}

export type HomeView = ReturnType<typeof homeView>

export const isQuiet = ({ more, ...lists }: HomeView) =>
  // An escalated list can be cut off and still have nothing of the user's in what came.
  !more.escalated && Object.values(lists).every((list) => list.length === 0)

const counted = (n: number, one: string, many: string, atLeast = false) =>
  `${atLeast ? 'at least ' : ''}${n === 1 ? `one ${one} is` : `${n} ${many} are`}`

/**
 * The sentence under the title, or '' if there is nothing to say. Locked entries are
 * left out: a number that moved with them would say something about the patient.
 * Where not every handoff came, it says "at least" or takes the server's total.
 */
export function homeSummary({
  waiting,
  escalated,
  tasks,
  questions,
  more,
}: Omit<HomeView, 'locked'>): string {
  const parts: string[] = []
  const unstable = waiting.filter((h) => h.illness_severity === 'UNSTABLE').length
  if (unstable) {
    // The most urgent come first, so there are more only if all that came are unstable.
    const perhapsMore = !!more.waiting && unstable === waiting.length
    parts.push(
      `${counted(unstable, 'unstable patient', 'unstable patients', perhapsMore)} waiting for you`,
    )
  } else if (waiting.length) {
    const all = more.waiting || waiting.length
    parts.push(`${counted(all, 'handoff', 'handoffs')} waiting for you`)
  }
  if (questions.length) {
    parts.push(`${counted(questions.length, 'question', 'questions')} waiting for your answer`)
  }
  if (escalated.length) {
    parts.push(`${counted(escalated.length, 'handoff', 'handoffs', !!more.escalated)} escalated`)
  }
  const overdue = tasks.filter((t) => t.overdue).length
  if (overdue) parts.push(`${counted(overdue, 'task', 'tasks')} overdue`)

  const last = parts.pop()
  if (!last) return ''
  const text = parts.length ? `${parts.join(', ')}, and ${last}` : last
  return `${text[0].toUpperCase()}${text.slice(1)}.`
}

/** The sections of "My tasks". Offered tasks keep the server's order. */
export function groupTasks(tasks: MyTasks, now: number) {
  const owned = splitTasks(tasks.owned)
  const proposed = splitTasks(tasks.proposed)
  const today = new Date(now).toDateString()
  const overdue: MyTask[] = []
  const dueToday: MyTask[] = []
  const later: MyTask[] = []
  const noDate: MyTask[] = []

  for (const task of owned.open.sort(byDue)) {
    if (!task.due_date) noDate.push(task)
    else if (due(task) < now) overdue.push(task)
    else if (new Date(task.due_date).toDateString() === today) dueToday.push(task)
    else later.push(task)
  }

  return {
    locked: lockedChecks([...proposed.locked, ...owned.locked]),
    offered: proposed.open,
    unopened: owned.unopened,
    overdue,
    today: dueToday,
    later,
    noDate,
  }
}
