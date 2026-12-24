import React, { useId, useState } from 'react'
import { useBlockClose } from '../../hooks/useBlockClose'
import type { ButtonVariant } from '../../utils/ui'
import { Button } from '../common/Button'
import { ErrorMessage } from '../common/ErrorMessage'
import { Field } from '../common/Field'

interface NoteFormProps {
  label: string
  submitLabel: React.ReactNode
  /** Further controls, between the text and the button. */
  children?: React.ReactNode
  variant?: ButtonVariant
  minLength?: number
  maxLength?: number
  hint?: string
  disabled?: boolean
  /** Resolves to the error to show, or '' on success. */
  onSubmit: (text: string) => Promise<string>
}

/** One required piece of text and a button, shown in place. */
export const NoteForm: React.FC<NoteFormProps> = ({
  label,
  submitLabel,
  variant = 'primary',
  minLength = 1,
  maxLength = 1000,
  hint,
  disabled,
  onSubmit,
  children,
}) => {
  const errorId = useId()
  const [text, setText] = useState('')
  // In a dialog: keep it open while the request runs.
  useBlockClose(!!disabled)
  const [error, setError] = useState('')

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    const value = text.trim()
    if (value.length < minLength) {
      setError(
        minLength > 1 ? `Write at least ${minLength} characters.` : 'This field is required.',
      )
      return
    }
    setError('')
    const failure = await onSubmit(value)
    if (failure) setError(failure)
    else setText('')
  }

  return (
    <form onSubmit={submit} className="space-y-3" noValidate>
      <Field label={`${label} *`} hint={hint}>
        {(props) => (
          <textarea
            {...props}
            aria-describedby={
              [props['aria-describedby'], error && errorId].filter(Boolean).join(' ') || undefined
            }
            aria-invalid={error ? true : undefined}
            className="input-base"
            rows={2}
            required
            maxLength={maxLength}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        )}
      </Field>
      {children}
      <div id={errorId} className="empty:hidden">
        <ErrorMessage message={error} />
      </div>
      <Button type="submit" variant={variant} disabled={disabled}>
        {submitLabel}
      </Button>
    </form>
  )
}
