import { useCallback, useEffect, useRef, useState } from 'react'
import { errorMessage } from '../api/errors'

const REFRESH_MS = 60_000

interface State<T> {
  data: T | null
  error: string
  // The loader that produced this state, to tell when newer data is on the way.
  source: (() => Promise<T>) | null
}

/**
 * Load data and reload it on demand. `load` must be stable (useCallback): a new
 * function means a new request. Late answers to older requests are ignored.
 * `refresh` also reloads when the tab is looked at again, and every minute while it is.
 */
export function useResource<T>(load: () => Promise<T>, { refresh = false } = {}) {
  const [state, setState] = useState<State<T>>({ data: null, error: '', source: null })
  const latest = useRef(0)

  const reload = useCallback(() => {
    const request = ++latest.current
    return load().then(
      (data) => {
        if (request === latest.current) setState({ data, error: '', source: load })
      },
      (error: unknown) => {
        if (request === latest.current) {
          // Old data is kept only if the same request failed again: rows from
          // another filter or page must not appear under this one.
          setState((prev) => ({
            data: prev.source === load ? prev.data : null,
            error: errorMessage(error),
            source: load,
          }))
        }
      },
    )
  }, [load])

  useEffect(() => {
    void reload()
  }, [reload])

  useEffect(() => {
    if (!refresh) return
    const again = () => {
      if (document.visibilityState === 'visible') void reload()
    }
    const timer = setInterval(again, REFRESH_MS)
    document.addEventListener('visibilitychange', again)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', again)
    }
  }, [refresh, reload])

  return { data: state.data, error: state.error, isLoading: state.source !== load, reload }
}
