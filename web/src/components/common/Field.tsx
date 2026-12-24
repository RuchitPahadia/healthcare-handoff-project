import React, { useId } from 'react'

interface FieldProps {
  label: string
  hint?: string
  children: (props: { id: string; 'aria-describedby'?: string }) => React.ReactNode
}

/** A label tied to its input, with an optional hint. */
export const Field: React.FC<FieldProps> = ({ label, hint, children }) => {
  const id = useId()
  const hintId = hint ? `${id}-hint` : undefined
  return (
    <div>
      <label htmlFor={id} className="mb-1 block font-semibold">
        {label}
      </label>
      {children({ id, 'aria-describedby': hintId })}
      {hint && (
        <p id={hintId} className="mt-1 text-sm text-muted">
          {hint}
        </p>
      )}
    </div>
  )
}
