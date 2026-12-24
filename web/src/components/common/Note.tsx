import React, { useId } from 'react'
import { Info, OctagonX, ShieldAlert, TriangleAlert } from 'lucide-react'

const kinds = {
  stop: { icon: OctagonX, box: 'border-unstable bg-unstable-tint', color: 'text-unstable' },
  warn: { icon: TriangleAlert, box: 'border-watcher bg-watcher-tint', color: 'text-watcher' },
  over: { icon: ShieldAlert, box: 'border-override bg-override-tint', color: 'text-override' },
  info: { icon: Info, box: 'border-control bg-surface', color: 'text-accent' },
}

interface NoteProps {
  kind: keyof typeof kinds
  title: React.ReactNode
  children?: React.ReactNode
}

/** A message: what is wrong, then how to fix it. */
export const Note: React.FC<NoteProps> = ({ kind, title, children }) => {
  const { icon: Icon, box, color } = kinds[kind]
  const id = useId()
  return (
    <section
      aria-labelledby={id}
      className={`flex gap-3 rounded-control border px-4 py-3 ${box}`}
    >
      <Icon size={20} aria-hidden="true" className={`mt-0.5 shrink-0 ${color}`} />
      <div className="min-w-0 flex-1 space-y-1 break-words">
        <h2 id={id}>{title}</h2>
        {children}
      </div>
    </section>
  )
}
