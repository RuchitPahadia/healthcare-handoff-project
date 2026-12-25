import React, { useEffect, useRef } from 'react'
import { OctagonX } from 'lucide-react'

interface ErrorMessageProps {
  message: string
  /** For a failed background load: announce it, but leave focus where it is. */
  quiet?: boolean
  /** Under the message, inside the alert. */
  children?: React.ReactNode
}

/** A new error takes focus and is scrolled into view: it may be far from the button. */
export const ErrorMessage: React.FC<ErrorMessageProps> = ({
  message,
  quiet = false,
  children,
}) => {
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!message || quiet) return
    const show = () => {
      ref.current?.focus({ preventScroll: true })
      // Centred, so that the sticky navigation does not cover it.
      ref.current?.scrollIntoView({ block: 'center' })
    }
    show()
    // Submitting again with the same mistake leaves the message unchanged.
    const form = ref.current?.closest('form')
    const again = () => setTimeout(show)
    form?.addEventListener('submit', again)
    return () => form?.removeEventListener('submit', again)
  }, [message, quiet])

  return message ? (
    <div
      ref={ref}
      tabIndex={-1}
      role="alert"
      className="flex gap-3 rounded-control border border-unstable bg-unstable-tint px-4 py-3"
    >
      <OctagonX size={20} aria-hidden="true" className="mt-0.5 shrink-0 text-unstable" />
      <div className="min-w-0">
        <p className="break-words whitespace-pre-line">
          <strong>Error: </strong>
          {message}
        </p>
        {children}
      </div>
    </div>
  ) : null
}
