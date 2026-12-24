import React from 'react'
import { X, OctagonX, TriangleAlert, CircleCheck, Info } from 'lucide-react'
import type { Toast as ToastType } from '../../types'

const styles = {
  success: { color: 'text-stable', icon: CircleCheck, name: 'Done' },
  error: { color: 'text-unstable', icon: OctagonX, name: 'Error' },
  warning: { color: 'text-watcher', icon: TriangleAlert, name: 'Warning' },
  info: { color: 'text-accent', icon: Info, name: 'Note' },
}

/** Above the bar at the bottom of a phone's screen, so that it covers no button. */
export const ToastContainer: React.FC<{
  toasts: ToastType[]
  removeToast: (id: string) => void
}> = ({ toasts, removeToast }) => (
  <div
    role="status"
    aria-live="polite"
    className="fixed right-4 bottom-24 left-4 z-50 space-y-2 sm:left-auto sm:max-w-sm lg:bottom-4 print:hidden"
  >
    {toasts.map((toast) => {
      const { color, icon: Icon, name } = styles[toast.type]
      return (
        <div
          key={toast.id}
          className="flex items-center gap-3 rounded-control border border-control bg-surface py-1 pr-1 pl-4"
        >
          <Icon size={20} aria-hidden="true" className={`shrink-0 ${color}`} />
          <p className="min-w-0 flex-1 break-words">
            <span className="sr-only">{name}: </span>
            {toast.message}
          </p>
          <button
            type="button"
            onClick={() => removeToast(toast.id)}
            aria-label="Dismiss"
            className="inline-flex size-11 shrink-0 items-center justify-center rounded-control text-muted hover:text-text"
          >
            <X size={20} aria-hidden="true" />
          </button>
        </div>
      )
    })}
  </div>
)
