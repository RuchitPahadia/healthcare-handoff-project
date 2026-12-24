import React, { useRef, useState } from 'react'
import { Check, Plus } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { allHandoffs } from '../api/lists'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Field } from '../components/common/Field'
import { Layout } from '../components/common/Layout'
import { PageHeading } from '../components/common/PageHeading'
import { Pager } from '../components/common/Pager'
import { HandoffRow, LockedRow } from '../components/handoffs/HandoffRow'
import { useAuth } from '../hooks/useAuth'
import { useNow } from '../hooks/useNow'
import { useResource } from '../hooks/useResource'
import { filterHandoffs, FILTERS, pageOffset, parseFilter, parseSort } from '../utils/filters'
import { canCreateRecords } from '../utils/permissions'
import { buttonClass } from '../utils/ui'
import { splitLocked } from '../utils/worklist'

const PAGE_SIZE = 25

const load = () => allHandoffs()

export const HandoffsPage: React.FC = () => {
  const { user } = useAuth()
  const now = useNow()
  const { data, error, isLoading, reload } = useResource(load, { refresh: true })
  const [params, setParams] = useSearchParams()
  const filter = parseFilter(params.get('filter'))
  const sort = parseSort(params.get('sort'))
  const q = params.get('q') ?? ''
  // The address changes a moment after a key press; an input bound to it loses the cursor.
  const [text, setText] = useState(q)
  const [seen, setSeen] = useState(q)
  if (q !== seen) {
    setSeen(q)
    setText(q)
  }

  const search = useRef<HTMLInputElement>(null)

  const change = (changes: Record<string, string>, replace = false) => {
    const next = new URLSearchParams(params)
    // Anything but turning the page starts again at the first one.
    next.delete('offset')
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    setParams(next, { replace })
  }

  const mayCreate = canCreateRecords(user!)
  const { locked, open } = splitLocked(data?.items ?? [])
  const found = filterHandoffs(open, { filter, q, sort }, user!.id)
  const offset = pageOffset(params.get('offset'), found.length, PAGE_SIZE)
  const narrowed = filter !== 'all' || !!q.trim()

  return (
    <Layout title="Handoffs" noPrint>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PageHeading>Handoffs</PageHeading>
        {mayCreate && (
          <Link to="/handoffs/new" className={buttonClass('primary')}>
            <Plus size={20} aria-hidden="true" /> New handoff
          </Link>
        )}
      </div>

      {locked.length > 0 && (
        <section aria-label="Continue your check" className="mt-6">
          <h2 className="mb-2 text-lg">Continue your check</h2>
          <ul className="rows">
            {locked.map((entry) => (
              <LockedRow key={entry.id} entry={entry} />
            ))}
          </ul>
        </section>
      )}

      <div role="group" aria-label="Show" className="mt-6 flex flex-wrap gap-2">
        {FILTERS.map(([value, label]) => (
          <Button
            key={value}
            variant="secondary"
            aria-pressed={filter === value}
            className="aria-pressed:border-accent aria-pressed:text-accent"
            onClick={() => change({ filter: value === 'all' ? '' : value })}
          >
            {filter === value && <Check size={18} aria-hidden="true" />}
            {label}
          </Button>
        ))}
      </div>

      <div className="mt-4 flex flex-wrap gap-4">
        <div className="min-w-0 flex-1 basis-64 sm:max-w-sm">
          <Field label="Search by patient name">
            {(props) => (
              <input
                {...props}
                ref={search}
                type="search"
                className="input-base"
                value={text}
                onChange={(e) => {
                  setText(e.target.value)
                  change({ q: e.target.value }, true)
                }}
              />
            )}
          </Field>
        </div>
        <div className="basis-48">
          <Field label="Sort">
            {(props) => (
              <select
                {...props}
                className="input-base"
                value={sort}
                onChange={(e) => change({ sort: e.target.value === 'newest' ? 'newest' : '' })}
              >
                <option value="sickest">Sickest first</option>
                <option value="newest">Newest</option>
              </select>
            )}
          </Field>
        </div>
      </div>

      <div className="mt-4 space-y-3">
        <ErrorMessage message={error} quiet={!!data} />
        {!data && !isLoading && (
          <>
            <p>The handoffs could not be loaded.</p>
            <Button variant="secondary" onClick={() => void reload()}>
              Try again
            </Button>
          </>
        )}
        {!data && isLoading && <p>Loading handoffs...</p>}
        {data && !data.complete && (
          <p className="text-sm text-muted">Only the newest 1000 handoffs are searched.</p>
        )}

        {data && open.length === 0 && locked.length === 0 && (
          <div className="panel">
            <p>
              No handoffs yet.{' '}
              {mayCreate
                ? 'Start one with "New handoff".'
                : 'One appears here when a doctor sends it to you.'}
            </p>
          </div>
        )}
        {data && found.length === 0 && narrowed && (open.length > 0 || locked.length > 0) && (
          <div className="panel space-y-3">
            <p>No handoffs match this filter or search.</p>
            <Button
              variant="secondary"
              onClick={() => {
                // The button goes away with the message, and focus would be lost with it.
                search.current?.focus()
                change({ filter: '', q: '' })
              }}
            >
              Clear filter and search
            </Button>
          </div>
        )}

        {found.length > 0 && (
          <ul className="rows">
            {found.slice(offset, offset + PAGE_SIZE).map((handoff) => (
              <HandoffRow
                key={handoff.id}
                handoff={handoff}
                now={now}
                heading="h2"
                action={{ to: `/handoffs/${handoff.id}`, label: 'Open handoff' }}
              />
            ))}
          </ul>
        )}
      </div>

      {data && (
        <Pager
          total={found.length}
          limit={PAGE_SIZE}
          offset={offset}
          onChange={(next) => change({ offset: next ? String(next) : '' })}
        />
      )}
    </Layout>
  )
}
