import React, { useEffect, useState } from 'react'
import { Modal } from './Modal'

/**
 * Two keys for people at a keyboard: "/" goes to the page's search box, "?" shows this
 * list. Neither does anything while someone is typing or a dialog is open.
 */
export const ShortcutHelp: React.FC = () => {
  const [open, setOpen] = useState(false)

  useEffect(() => {
    const press = (event: KeyboardEvent) => {
      if (event.ctrlKey || event.metaKey || event.altKey) return
      const target = event.target as HTMLElement
      if (target.closest('input, textarea, select, dialog, [contenteditable]')) return
      if (event.key === '?') {
        event.preventDefault()
        setOpen(true)
      } else if (event.key === '/') {
        const search = document.querySelector<HTMLInputElement>('main input[type=search]')
        if (!search) return
        event.preventDefault()
        search.focus()
      }
    }
    document.addEventListener('keydown', press)
    return () => document.removeEventListener('keydown', press)
  }, [])

  return (
    <Modal isOpen={open} onClose={() => setOpen(false)} title="Keyboard shortcuts" size="sm">
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2">
        <dt className="font-semibold">/</dt>
        <dd>Go to the search box, on pages that have one</dd>
        <dt className="font-semibold">?</dt>
        <dd>Show this list</dd>
        <dt className="font-semibold">1 to 5</dt>
        <dd>Choose an option, on a receiver check question that lists options</dd>
        <dt className="font-semibold">Enter</dt>
        <dd>Submit your answer in the receiver check</dd>
      </dl>
    </Modal>
  )
}
