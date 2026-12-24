import React, { useCallback } from 'react'
import { api } from '../../api/client'
import { useResource } from '../../hooks/useResource'
import type { Handoff } from '../../types'
import { formatDateTime } from '../../utils/format'
import { historyText } from '../../utils/history'
import { Button } from '../common/Button'
import { ErrorMessage } from '../common/ErrorMessage'

/** Loaded on its own: the rest of the page does not wait for it or depend on it. */
export const HistoryList: React.FC<{ handoff: Handoff }> = ({ handoff }) => {
  // The page's handoff is a new object after every load, so an action reads this again.
  const load = useCallback(() => api.getHistory(handoff.id), [handoff])
  const { data, error, isLoading, reload } = useResource(load)

  return (
    <>
      {error && (
        <div className="space-y-2 print:hidden">
          <ErrorMessage message={`The history could not be loaded. ${error}`} quiet />
          <Button variant="secondary" onClick={() => void reload()}>
            Try again
          </Button>
        </div>
      )}
      {!data && isLoading && <p className="text-muted">Loading...</p>}
      <ol className="space-y-1">
        {data?.items.map((entry, place) => (
          // Two lines can read the same, so the place is the key.
          <li key={place} className="break-words">
            <span className="text-muted">{formatDateTime(entry.at)}</span> {historyText(entry)}
          </li>
        ))}
      </ol>
    </>
  )
}
