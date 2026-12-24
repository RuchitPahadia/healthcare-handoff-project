import { useEffect, useState } from 'react'

/** `value`, once it has stayed the same for `ms`. An emptied search applies at once. */
export function useDebounced(value: string, ms = 300): string {
  const [settled, setSettled] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), ms)
    return () => clearTimeout(timer)
  }, [value, ms])
  const empty = !value.trim()
  if (empty && settled !== value) setSettled(value)
  return empty ? value : settled
}
