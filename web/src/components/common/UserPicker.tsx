import { useCallback, useState } from 'react'
import { api } from '../../api/client'
import { useResource } from '../../hooks/useResource'
import type { UserSummary } from '../../types'
import { Field } from './Field'
import { AS_TYPED } from '../../utils/answers'

// The role of a user already chosen may not be known.
export type PickedUser = Omit<UserSummary, 'role'> & Partial<UserSummary>

interface UserPickerProps {
  label: string
  value: PickedUser | null
  onChange: (user: PickedUser | null) => void
  excludeId?: string
  /** Offer only the people of this ward. */
  ward?: string
  /** What is wrong with the choice. */
  error?: string
  /** Ids of further text that describes both inputs. */
  describedBy?: string
}

export const UserPicker: React.FC<UserPickerProps> = ({
  label,
  value,
  onChange,
  excludeId,
  ward,
  error: refusal,
  describedBy,
}) => {
  const [query, setQuery] = useState('')
  const load = useCallback(
    () => api.listUsers({ q: query || undefined, ward, limit: 100 }),
    [query, ward],
  )
  const { data, error } = useResource(load)

  const found = (data?.items ?? []).filter((user) => user.id !== excludeId)
  // Keep the current choice listed even when the search no longer matches it.
  const options: PickedUser[] =
    value && !found.some((u) => u.id === value.id) ? [value, ...found] : found

  return (
    <div className="space-y-2">
      <Field label={`Search ${label.toLowerCase()} by name or email`} describedBy={describedBy}>
        {(props) => (
          <input
            {...props}
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            // Enter would submit the surrounding form.
            onKeyDown={(e) => {
              if (e.key === 'Enter') e.preventDefault()
            }}
            className="input-base"
            {...AS_TYPED}
          />
        )}
      </Field>
      <Field
        label={label}
        error={refusal}
        describedBy={describedBy}
        hint={
          error ||
          (data && data.total > data.items.length
            ? `Showing ${data.items.length} of ${data.total} users. Search to narrow the list.`
            : undefined)
        }
      >
        {(props) => (
          <select
            {...props}
            value={value?.id ?? ''}
            onChange={(e) => onChange(options.find((u) => u.id === e.target.value) ?? null)}
            className="input-base"
            autoComplete="off"
            required
          >
            <option value="">Select a user</option>
            {options.map((user) => (
              <option key={user.id} value={user.id}>
                {[user.name, user.role, user.email].filter(Boolean).join(', ')}
              </option>
            ))}
          </select>
        )}
      </Field>
    </div>
  )
}
