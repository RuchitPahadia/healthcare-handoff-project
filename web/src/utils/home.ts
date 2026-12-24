// What the home page and the task page list, picked from what was loaded.
import type { Handoff, HandoffEntry, LockedHandoff, MyTask, MyTasks, User } from '../types'
import { newestFirst, sickestFirst, splitLocked } from './worklist.ts'

const SOON_MS = 12 * 60 * 60_000

export interface HomeData {
  pending: HandoffEntry[]
  escalated: HandoffEntry[]
  drafts: HandoffEntry[]
  tasks: MyTasks
}

/** One row for each locked handoff, however many lists named it. */
const once = (locked: LockedHandoff[]) => [...new Map(locked.map((e) => [e.id, e])).values()]

function splitTasks(entries: (MyTask | LockedHandoff)[]) {
  const locked: LockedHandoff[] = []
  const open: MyTask[] = []
  for (const entry of entries) {
    if ('locked' in entry) locked.push(entry)
    else if (entry.status !== 'COMPLETED') open.push(entry)
  }
  return { locked, open }
}

const due = (task: MyTask) =>
  task.due_date ? new Date(task.due_date).getTime() : Number.MAX_SAFE_INTEGER

const byDue = (a: MyTask, b: MyTask) => due(a) - due(b)

export function homeView(data: HomeData, user: Pick<User, 'id' | 'role'>, now: number) {
  const pending = splitLocked(data.pending)
  const escalated = splitLocked(data.escalated)
  const drafts = splitLocked(data.drafts)
  const owned = splitTasks(data.tasks.owned)
  const proposed = splitTasks(data.tasks.proposed)
  // No task can be worked on before its handoff is accepted.
  const notYet = new Set([...pending.open, ...drafts.open].map((h) => h.id))
  const mine = drafts.open.filter((h) => h.created_by === user.id)
  // The server's list also has handoffs where the user only owns a task.
  const involved = (h: Handoff) =>
    user.role === 'admin' || [h.created_by, h.assigned_to, h.responsible_id].includes(user.id)

  return {
    locked: once(
      [pending, escalated, drafts, owned, proposed].flatMap((list) => list.locked),
    ),
    waiting: pending.open.filter((h) => h.assigned_to === user.id).sort(sickestFirst),
    escalated: escalated.open.filter(involved).sort(sickestFirst),
    tasks: owned.open
      .filter((task) => due(task) <= now + SOON_MS)
      .sort(byDue)
      .map((task) => ({
        task,
        overdue: due(task) < now,
        workable: !notYet.has(task.handoff_id),
      })),
    returned: mine.filter((h) => h.returned).sort(sickestFirst),
    sent: pending.open.filter((h) => h.created_by === user.id).sort(sickestFirst),
    drafts: mine.filter((h) => !h.returned).sort(newestFirst),
  }
}

export type HomeView = ReturnType<typeof homeView>

export const isQuiet = (view: HomeView) => Object.values(view).every((list) => list.length === 0)

const counted = (n: number, one: string, many: string) =>
  n === 1 ? `one ${one} is` : `${n} ${many} are`

/**
 * The sentence under the title, or '' if there is nothing to say. Locked entries are
 * left out: a number that moved with them would say something about the patient.
 */
export function homeSummary({ waiting, escalated, tasks }: Omit<HomeView, 'locked'>): string {
  const parts: string[] = []
  const unstable = waiting.filter((h) => h.illness_severity === 'UNSTABLE').length
  if (unstable) {
    parts.push(`${counted(unstable, 'unstable patient', 'unstable patients')} waiting for you`)
  } else if (waiting.length) {
    parts.push(`${counted(waiting.length, 'handoff', 'handoffs')} waiting for you`)
  }
  if (escalated.length) {
    parts.push(`${counted(escalated.length, 'handoff', 'handoffs')} escalated`)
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
    locked: once([...proposed.locked, ...owned.locked]),
    offered: proposed.open,
    overdue,
    today: dueToday,
    later,
    noDate,
  }
}
