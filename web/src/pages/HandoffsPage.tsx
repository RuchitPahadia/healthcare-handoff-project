import React, { useCallback, useRef, useState } from 'react'
import { Check, Plus } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { Button } from '../components/common/Button'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Field } from '../components/common/Field'
import { Layout } from '../components/common/Layout'
import { LoadingLine } from '../components/common/LoadingLine'
import { PageHeading } from '../components/common/PageHeading'
import { Pager } from '../components/common/Pager'
import { HandoffRow, LockedRow } from '../components/handoffs/HandoffRow'
import { useAuth } from '../hooks/useAuth'
import { useDebounced } from '../hooks/useDebounced'
import { useNow } from '../hooks/useNow'
import { useReloadOnCheck } from '../hooks/useReloadOnCheck'
import { useResource } from '../hooks/useResource'
import { lockedChecks } from '../utils/home'
import {
  askedOffset,
  FILTER_QUERY,
  FILTERS,
  MAX_SEARCH,
  pageAt,
  parseFilter,
  parseSearch,
  parseSort,
  type Filter,
  type Sort,
} from '../utils/filters'
import { canCreateRecords } from '../utils/permissions'
import { buttonClass } from '../utils/ui'

const PAGE_SIZE = 25

async function load(filter: Filter, sort: Sort, search: string, offset: number) {
  const query = {
    ...FILTER_QUERY[filter],
    sort: sort === 'newest' ? ('newest' as const) : ('urgent' as const),
    q: search.trim() || undefined,
    limit: PAGE_SIZE,
  }
  const page = await pageAt((at) => api.listHandoffs({ ...query, offset: at }), offset, PAGE_SIZE)
  const narrowed = filter !== 'all' || !!query.q
  // "Nothing matches" and "No handoffs yet" need different words.
  let any = page.total > 0 || page.locked.length > 0
  if (!any && narrowed) {
    const all = await api.listHandoffs({ limit: 1 })
    any = all.total > 0 || all.locked.length > 0
  }
  return { page, narrowed, any }
}

export const HandoffsPage: React.FC = () => {
  useReloadOnCheck()
  const { user } = useAuth()
  const now = useNow()
  const [params, setParams] = useSearchParams()
  const filter = parseFilter(params.get('filter'))
  const sort = parseSort(params.get('sort'))
  const q = parseSearch(params.get('q'))
  const offset = askedOffset(params.get('offset'), PAGE_SIZE)
  // The address follows every key; the server is asked once the typing stops.
  const search = useDebounced(q)
  const { data, error, isLoading, reload } = useResource(
    useCallback(() => load(filter, sort, search, offset), [filter, sort, search, offset]),
    { refresh: true },
  )
  // The address changes a moment after a key press; an input bound to it loses the cursor.
  const [text, setText] = useState(q)
  const [seen, setSeen] = useState(q)
  if (q !== seen) {
    setSeen(q)
    setText(q)
  }

  const box = useRef<HTMLInputElement>(null)

  const change = (changes: Record<string, string>, replace = false) => {
    const next = new URLSearchParams(params)
    // Anything but turning the page starts again at the first one.
    next.delete('offset')
    // The box may be a key ahead of the address.
    for (const [key, value] of Object.entries({ q: text, ...changes })) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    setParams(next, { replace })
  }

  const mayCreate = canCreateRecords(user!)
  const locked = lockedChecks(data?.page.locked ?? [])
  const found = data?.page.items ?? []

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
              <LockedRow key={entry.check_id} entry={entry} />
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
          <Field label="Search by patient name or MRN">
            {(props) => (
              <input
                {...props}
                ref={box}
                maxLength={MAX_SEARCH}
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
        {/* Quiet: taking the focus would swallow what is being typed in the search. */}
        <ErrorMessage message={error} quiet />
        {!data && !isLoading && (
          <>
            <p>The handoffs could not be loaded.</p>
            <Button variant="secondary" onClick={() => void reload()}>
              Try again
            </Button>
          </>
        )}
        <LoadingLine show={isLoading} />

        {/* Not while another filter or search is on its way: these words are about this one. */}
        {data && !isLoading && !data.any && (
          <div className="panel">
            <p>
              No handoffs yet.{' '}
              {mayCreate
                ? 'Start one with "New handoff".'
                : 'One appears here when somebody sends it to you.'}
            </p>
          </div>
        )}
        {data && !isLoading && data.any && data.narrowed && data.page.total === 0 && (
          <div className="panel space-y-3">
            <p>No handoffs match this filter or search.</p>
            <Button
              variant="secondary"
              onClick={() => {
                // The button goes away with the message, and focus would be lost with it.
                box.current?.focus()
                change({ filter: '', q: '' })
              }}
            >
              Clear filter and search
            </Button>
          </div>
        )}

        {found.length > 0 && (
          <ul className={`rows ${isLoading ? 'opacity-50' : ''}`} inert={isLoading}>
            {found.map((handoff) => (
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
          total={data.page.total}
          limit={PAGE_SIZE}
          offset={data.page.offset}
          onChange={(next) => change({ offset: next ? String(next) : '' })}
        />
      )}
    </Layout>
  )
}
