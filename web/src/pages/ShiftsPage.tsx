import React from 'react'
import { Plus } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Layout } from '../components/common/Layout'
import { LoadingLine } from '../components/common/LoadingLine'
import { PageHeading } from '../components/common/PageHeading'
import { SessionRow } from '../components/shifts/SessionRow'
import { useAuth } from '../hooks/useAuth'
import { useNow } from '../hooks/useNow'
import { useResource } from '../hooks/useResource'
import type { ShiftSession } from '../types'
import { canStartShift } from '../utils/permissions'
import { buttonClass } from '../utils/ui'

const LIMIT = 100

async function load() {
  const [open, all] = await Promise.all([
    api.listShiftSessions({ open: true, limit: LIMIT }),
    api.listShiftSessions({ limit: LIMIT }),
  ])
  const ended = all.items.filter((session) => session.ended_at)
  return { open: open.items, ended, more: all.total > all.items.length || open.total > LIMIT }
}

export const ShiftsPage: React.FC = () => {
  const { user } = useAuth()
  const now = useNow()
  const { data, error, isLoading, reload } = useResource(load, { refresh: true })

  const list = (title: string, sessions: ShiftSession[]) =>
    sessions.length > 0 && (
      <section aria-label={title}>
        <h2 className="mb-2 text-lg">{title}</h2>
        <ul className="rows">
          {sessions.map((session) => (
            <SessionRow key={session.id} session={session} now={now} />
          ))}
        </ul>
      </section>
    )

  return (
    <Layout title="Shift handover" noPrint>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <PageHeading>Shift handover</PageHeading>
          {canStartShift(user!) && (
            <Link to="/shifts/new" className={buttonClass('primary')}>
              <Plus size={20} aria-hidden="true" /> Start a shift handover
            </Link>
          )}
        </div>
        {!canStartShift(user!) && (
          <p>You are not in a ward. An admin can add you to one, and then you can start one.</p>
        )}
        <ErrorMessage message={error} quiet />
        {!data && !isLoading && (
          <Button variant="secondary" onClick={() => void reload()}>
            Try again
          </Button>
        )}
        <LoadingLine show={isLoading} />
        {data && !data.open.length && !data.ended.length && (
          <p className="panel">
            No shift handovers yet.
            {canStartShift(user!) && ' Start one when your shift ends.'}
          </p>
        )}
        {data && list('Open', data.open)}
        {data && list('Ended', data.ended)}
        {data?.more && <p className="text-sm text-muted">Only the newest ones are listed here.</p>}
      </div>
    </Layout>
  )
}
