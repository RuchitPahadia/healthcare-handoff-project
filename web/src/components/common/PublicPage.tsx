// The frame of the pages without a shell: sign-in, sign-up and not found.
import React, { useEffect } from 'react'
import { Footer } from './Layout'

export const PublicPage: React.FC<{ title: string; children: React.ReactNode }> = ({
  title,
  children,
}) => {
  useEffect(() => {
    document.title = `${title}, HandoffPro`
  }, [title])

  return (
    <div className="flex min-h-dvh flex-col">
      <main className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center px-4 py-8">
        <p className="text-lg font-semibold">HandoffPro</p>
        <p className="mt-1 mb-5 text-muted">
          Shows who is responsible for a patient. A handoff moves that only after the receiver
          passes a short check, or uses a logged override.
        </p>
        <div className="panel">{children}</div>
      </main>
      <Footer />
    </div>
  )
}
