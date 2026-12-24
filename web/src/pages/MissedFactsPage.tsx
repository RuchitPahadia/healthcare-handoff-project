import React from 'react'
import { api } from '../api/client'
import { ErrorMessage } from '../components/common/ErrorMessage'
import { Layout } from '../components/common/Layout'
import { PageHeading } from '../components/common/PageHeading'
import { useResource } from '../hooks/useResource'
import type { MissedFacts } from '../types'
import { medianText } from '../utils/time'

type Row = MissedFacts['by_kind'][number]

const words = (name: string) => {
  const text = name.replace(/_/g, ' ').toLowerCase()
  return text.charAt(0).toUpperCase() + text.slice(1)
}

const share = (row: Row) => (row.asked ? row.missed / row.asked : 0)

const KindRow: React.FC<{ row: Row }> = ({ row }) => (
  <tr className="border-t border-line align-top">
    <th scope="row" className="py-3 pr-2 sm:pr-3 font-semibold">
      {words(row.kind)}
    </th>
    <td className="py-3 pr-2 sm:pr-3">{words(row.field)}</td>
    <td className="py-3">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:gap-3">
        <div aria-hidden="true" className="mt-2 h-2 w-full bg-line sm:mt-0 sm:flex-1">
          <div className="h-full bg-accent" style={{ width: `${share(row) * 100}%` }} />
        </div>
        <span>
          missed {row.missed} of {row.asked}
        </span>
      </div>
    </td>
  </tr>
)

export const MissedFactsPage: React.FC = () => {
  const { data, error, isLoading } = useResource(api.missedFacts)

  return (
    <Layout title="Missed facts">
      <div className="max-w-3xl space-y-4">
        <PageHeading>Missed facts</PageHeading>
        <p>
          What receivers of your handoffs answered wrongly on the first try, by kind of fact.
          Receivers are not named. This shows recall of selected facts, not understanding.
        </p>
        <ErrorMessage message={error} />
        {!data && isLoading && <p>Loading...</p>}
        {data && <p>{medianText(data.time)}</p>}
        {data && data.by_kind.length === 0 && <p>No answered checks yet.</p>}
        {data && data.by_kind.length > 0 && (
          <div className="panel">
            {/* Fixed columns: on a phone the words wrap instead of scrolling sideways. */}
            <table className="w-full table-fixed text-left text-sm break-words sm:text-base">
              <caption className="mb-2 text-left">Checks taken: {data.total_checks}</caption>
              <colgroup>
                <col className="w-[36%]" />
                <col className="w-[30%]" />
                <col />
              </colgroup>
              <thead className="align-bottom text-sm text-muted">
                <tr>
                  <th scope="col" className="py-2 pr-2 sm:pr-3 font-semibold">
                    Kind of fact
                  </th>
                  <th scope="col" className="py-2 pr-2 sm:pr-3 font-semibold">
                    Part asked about
                  </th>
                  <th scope="col" className="py-2 font-semibold">
                    Times missed
                  </th>
                </tr>
              </thead>
              <tbody>
                {[...data.by_kind]
                  .sort((a, b) => share(b) - share(a))
                  .map((row) => (
                    <KindRow key={`${row.kind}|${row.field}`} row={row} />
                  ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Layout>
  )
}
