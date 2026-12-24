import React from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { allHandoffs } from '../api/lists'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Layout } from '../components/common/Layout'
import { PageHeading } from '../components/common/PageHeading'
import { LockedRow } from '../components/handoffs/HandoffRow'
import { TaskCard } from '../components/handoffs/TaskCard'
import { useAuth } from '../hooks/useAuth'
import { useResource } from '../hooks/useResource'
import { useRun } from '../hooks/useRun'
import type { Handoff, MyTask } from '../types'
import { groupTasks } from '../utils/home'
import { mayOpen } from '../utils/permissions'
import { splitLocked } from '../utils/worklist'

// The task list does not say what state each handoff is in; the handoff list does.
async function load() {
  const tasks = await api.myTasks()
  const list = await allHandoffs()
  const handoffs = new Map<string, Handoff>(splitLocked(list.items).open.map((h) => [h.id, h]))
  // Grouped by the time of loading, not by a running clock: a task that moved to another
  // section on its own would take a half-written answer with it.
  return { tasks, handoffs, loadedAt: Date.now() }
}

const Section: React.FC<{ title: string; intro?: string; children: React.ReactNode }> = ({
  title,
  intro,
  children,
}) => (
  <section aria-label={title}>
    <h2 className="mb-2 text-lg">{title}</h2>
    {intro && <p className="mb-2 text-muted">{intro}</p>}
    <ul className="rows">{children}</ul>
  </section>
)

export const MyTasksPage: React.FC = () => {
  const { user } = useAuth()
  // No refresh on a timer: forms are open here.
  const { data, error, isLoading, reload } = useResource(load)
  const { run, busy } = useRun(reload)
  const groups = data && groupTasks(data.tasks, data.loadedAt)
  const own = groups
    ? ([
        ['Overdue', groups.overdue],
        ['Due today', groups.today],
        ['Later', groups.later],
        ['No date', groups.noDate],
      ] as const).filter(([, tasks]) => tasks.length > 0)
    : []
  const nothing = groups && !own.length && !groups.locked.length && !groups.offered.length

  const card = (task: MyTask) => {
    const handoff = data?.handoffs.get(task.handoff_id)
    const names = new Map(
      handoff && [
        [handoff.created_by, handoff.created_by_email],
        [handoff.assigned_to, handoff.assigned_to_email],
        [handoff.responsible_id, handoff.responsible_email],
      ],
    )
    return (
      <TaskCard
        key={task.id}
        handoffId={task.handoff_id}
        handoff={handoff ?? null}
        item={task}
        user={user!}
        nameOf={(id) => names.get(id) ?? null}
        disabled={!!busy}
        run={run}
      >
        <p className="text-sm">
          Patient:{' '}
          {handoff && !mayOpen(handoff, user!) ? (
            (task.patient_name ?? 'Unknown')
          ) : (
            <Link to={`/handoffs/${task.handoff_id}`} className="link">
              {task.patient_name ?? 'Unknown'}
            </Link>
          )}
        </p>
      </TaskCard>
    )
  }

  return (
    <Layout title="My tasks" noPrint>
      <div className="space-y-7">
        <PageHeading>My tasks</PageHeading>
        <ErrorMessage message={error} quiet={!!data} />
        {!data && !isLoading && (
          <Button variant="secondary" onClick={() => void reload()}>
            Try again
          </Button>
        )}
        {!data && isLoading && <p>Loading...</p>}
        {nothing && <p>You have no open tasks, and none is offered to you.</p>}

        {groups && groups.locked.length > 0 && (
          <Section title="Continue your check">
            {groups.locked.map((entry) => (
              <LockedRow key={entry.id} entry={entry} />
            ))}
          </Section>
        )}
        {groups && groups.offered.length > 0 && (
          <Section
            title="Offered to you"
            intro="Not yours until you accept, and, during review, until you accept the handoff."
          >
            {groups.offered.map(card)}
          </Section>
        )}
        {own.map(([title, tasks], index) => (
          <Section
            key={title}
            title={title}
            intro={
              index === 0
                ? 'Open tasks you own. One you proposed to someone stays yours until they take it.'
                : undefined
            }
          >
            {tasks.map(card)}
          </Section>
        ))}
      </div>
    </Layout>
  )
}
