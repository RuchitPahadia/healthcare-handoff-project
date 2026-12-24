import React, { useId } from 'react'

interface FieldProps {
  label: string
  hint?: string
  /** What is wrong with what was entered; said to screen readers with the field. */
  error?: string
  /** Ids of further text that describes the input. */
  describedBy?: string
  children: (props: {
    id: string
    'aria-describedby'?: string
    'aria-invalid'?: true
  }) => React.ReactNode
}

/** A label tied to its input, with an optional hint. */
export const Field: React.FC<FieldProps> = ({ label, hint, error, describedBy, children }) => {
  const id = useId()
  const hintId = hint ? `${id}-hint` : undefined
  const errorId = error ? `${id}-error` : undefined
  const described = [describedBy, hintId, errorId].filter(Boolean).join(' ')
  return (
    <div>
      <label htmlFor={id} className="mb-1 block font-semibold">
        {label}
      </label>
      {children({
        id,
        'aria-describedby': described || undefined,
        'aria-invalid': error ? true : undefined,
      })}
      {error && (
        <p id={errorId} role="alert" className="mt-1 font-semibold text-unstable">
          {error}
        </p>
      )}
      {hint && (
        <p id={hintId} className="mt-1 text-sm text-muted">
          {hint}
        </p>
      )}
    </div>
  )
}
