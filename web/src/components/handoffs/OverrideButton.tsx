import React, { useState } from 'react'
import { ShieldAlert } from 'lucide-react'
import { Button } from '../common/Button'
import { Modal } from '../common/Modal'
import { NoteForm } from './NoteForm'

interface OverrideButtonProps {
  disabled: boolean
  /** Resolves to the error to show, or '' on success. */
  onSubmit: (reason: string) => Promise<string>
  className?: string
}

/** Always there for the receiver: acceptance without the check, on the record. */
export const OverrideButton: React.FC<OverrideButtonProps> = ({
  disabled,
  onSubmit,
  className = '',
}) => {
  const [open, setOpen] = useState(false)

  return (
    <>
      <Button variant="override" className={className} onClick={() => setOpen(true)}>
        <ShieldAlert size={20} aria-hidden="true" /> Emergency override
      </Button>
      <Modal isOpen={open} onClose={() => setOpen(false)} title="Emergency override">
        <p className="mb-4">
          Accept now without the check and without deciding every task. This is recorded, with
          your reason, and shown to the sender. Undecided tasks stay with the sender.
        </p>
        <NoteForm
          label="Reason for the override"
          hint="At least 10 characters."
          submitLabel="Override and accept"
          variant="override"
          minLength={10}
          maxLength={255}
          disabled={disabled}
          onSubmit={async (reason) => {
            const failure = await onSubmit(reason)
            if (!failure) setOpen(false)
            return failure
          }}
        />
      </Modal>
    </>
  )
}
